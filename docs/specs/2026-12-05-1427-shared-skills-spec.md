# Shared `.agents/skills` Between Gemini and Codex (#1427) — Spec

> Status: APPROVED (2026-12-05, user gate: Option A + C)
> spec-id: SPEC-shared-skills-1427
> Issue: #1427
> Date: 2026-12-05
> Revision: 3 (review rounds 1 and 2 applied; see `## Review Response (Round 1)` and
> `## Review Response (Round 2)`)
> Classification: **L** (Bounded with review loop) — **14 files changed**, plus **8 files
> re-verified with no expected edit** and one optional comment-only touch
> (`tests/test_runtime_gate_wiring.py`); no public contract change beyond one new `--validate`
> finding label (`shared-skills-conflict`). Measured lists for all groups in Blast Radius.
> Branch: `fix/shared-skills-1427-2026-12-05` (worktree `.tmp/worktrees/1427`, base `06360472`)
> Input analysis: `.tmp/1427-shared-skills-analysis.md` (232 lines, read-only, measured)
> Language: English (external doc per `rules/1-generic/language.md`)
> Scope of this document: specification only — no code, no test code, no plan, no commits,
> no issue edits, no approval.

---

## Problem (Context)

### The defect

`config/ai-providers.yaml` → `providers.Codex.skills_dir` (`.agents/skills`) and the Gemini
`antigravity` surface profile (`config/ai-providers.yaml:200`, `:279`, resolved by
`scripts/lib/sync_pipeline.py:437-466` `resolve_discovery_paths`) resolve to the **same
physical directory**. Both providers write their lazy rules there through
`scripts/lib/rules.py:491` `sync_embedded_rule_files` (23 stems, plus `tool-graphify` via
`scripts/lib/external_tools.py`). The bodies are not identical, so the directory is
last-writer-wins and, in the asymmetric case, silently read across providers.

Measured evidence (analysis §3.2/§3.3, verified against the worktree ledger):

| Evidence | Value | Source |
|---|---|---|
| Lazy-rule stems per provider | 23 | `.meta-config/generated-file-hashes.json` |
| Byte-identical stems across the three active private dirs | 19 | same |
| Divergent stems across the three active private dirs | 4 | same |
| Divergent stems in the **actual** Codex + Gemini(`antigravity`) collision | **2** (`a2a-delegation-gates`, `lifecycle-tasks`) | analysis §3.2 |
| Hash anchors (Claude) | `:4` (a2a), `:7` (artifact-locations), `:11` (lifecycle), `:25` (tool-graphify) | verified in worktree |
| Hash anchors (Gemini) | `:163`, `:166`, `:170`, `:184` | verified |
| Hash anchors (Opencode) | `:311`, `:314`, `:318`, `:332` | verified |

`artifact-locations` and `tool-graphify` converge in the collision pair because both render
the **resolved** `skills_dir` (`.agents/skills` for both) — `rules/1-generic/artifact-locations.md:3`
and `scripts/lib/external_tools.py:173` (`_resolve_injection_rel`; the compact variant is
`:149`). The two real divergences are:

- `a2a-delegation-gates`: Codex `runtime_gate: advisory` (`config/provider-capabilities.yaml:632`)
  vs. Gemini/antigravity `runtime-gate-by-surface.antigravity: hook` (`:320`), via
  `scripts/lib/providers.py:1180` `effective_runtime_gate_tier`.
- `lifecycle-tasks`: `.codex/pending-tasks.md` (`config/ai-providers.yaml:1000`) vs.
  `.gemini/pending-tasks.md` (`:365`), substituted at `rules/1-generic/lifecycle-tasks.md:3`.

### Why the failure is asymmetric (analysis §3.3)

Gemini CLI always reads `.agents/skills` and gives that alias **precedence** over
`.gemini/skills` within the same tier (vendor doc, analysis §2). Codex reads only
`.agents/skills`. Consequences:

1. **Read-time drift** (default profile, no surface selection): Gemini writes
   `.gemini/skills`, Codex writes `.agents/skills`; a Gemini session silently loads the
   Codex body — including `.codex/pending-tasks.md` instructions. No write collision, no
   `--check` diff, no warning.
2. **Write-time last-writer-wins** (`antigravity` profile): both write `.agents/skills`;
   two stems get whichever sync ran last. The `.agent-meta-managed` index survives
   (merge mode, `scripts/lib/skills.py:57-87`); the content does not.

### Root cause

Provider-scoped **placeholder values** are computed per provider and substituted into a
physically shared path: `scripts/lib/rules.py:239` `_merged_rule_vars` injects `SKILLS_DIR`,
`PENDING_TASKS_FILE`, `EXTENSION_DIR`, `SNIPPETS_DIR`, the orchestrator/topology flags, the
repo-containment flags and the subagent-permission flags; `sync_rules`/`sync_embedded_rule_files`
write into `pc["skills_dir"]`. With the shipped configuration, the provider-scoped keys that
still differ between the two co-owners are the runtime-gate bundle (`ENFORCEMENT_TIER`,
`GATE_*`) and `PENDING_TASKS_FILE`. `ENFORCEMENT_TIER`/`GATE_*` are **not** produced by
`_merged_rule_vars`; they arrive only through the caller bundle
(`scripts/lib/sync_pipeline.py:1639-1640` → `:1716-1719`) — a fact that matters for the gate
(see Design §A2.2 and §C1.3). Nothing compares two providers' anticipated output for the same
target.

### The guard test cannot see it (analysis §4.2)

`tests/test_provider_hooks_config.py:148-165` `_collect_sweep_paths` sweeps the **raw**
registry (`_load_providers()`, `:18-20`). It never applies `apply_surface_profiles`
(`scripts/lib/surface_view.py:130`) or `resolve_discovery_paths`, so Gemini is always seen
as `.gemini/skills`. Meanwhile `tests/test_gemini_profiles.py:180` **asserts** that the
`antigravity` profile resolves to `.agents/skills`, and
`test_codex_cross_tool_skills_dir_is_codex_only` (`tests/test_provider_hooks_config.py:205-213`)
asserts `claimants == ["Codex"]`. Two green tests encode contradictory expectations, each
blind to the other's resolution layer — that is why this shipped.

### What is already correct (do not rebuild)

`.agent-meta-managed` is merge-mode and universe-scoped: `scripts/lib/skills.py:57-87`,
writer call `scripts/lib/rules.py:591-593` (`universe=all_rule_stems`), union
`scripts/lib/sync_pipeline.py:1308-1342` `_skill_channel_universe`, orphan sweep
`scripts/lib/skill_channel.py:150-197`. Ownership exists but is undocumented — AC-4 is a
documentation gap, not a machinery gap.

### Precedent for the fix (analysis §4.5)

When the core context file is physically shared, `scripts/lib/context.py:2886-2902` already
sets `GATE_NEUTRAL=true` and drops provider-specific gate promises; the neutral prose exists
at `rules/1-generic/a2a-delegation-gates.md:97-103`. This spec reuses that branch instead of
inventing text — same rule, same variables, different seam.

---

## Ziel (Goal)

1. **A — neutral bodies for the shipped configuration.** `a2a-delegation-gates` and
   `lifecycle-tasks` render **byte-identically** for every pair of active providers that share
   one resolved skills directory, *given the shipped configuration and the currently
   enumerable provider-scoped keys*. The guarantee is scoped, not universal: it covers the
   keys enumerated in §A2.3 (project-scoped-equal, neutralised `GATE_*`, and the removed
   `PENDING_TASKS_FILE`). A **provider-scoped override** on a shared directory (subagent
   permissions, repo containment, orchestrator overrides) is an **unsupported configuration**
   that the gate fails closed on — see §C1.4 and §A2.4.
2. **C — conflict gate:** `--validate` gains a check that renders every co-located provider's
   **rule-channel** skill bodies (see §C1.6 for the scope) and fails on any divergence, so a
   future regression cannot ship silently.
3. **C2 — guard repair:** the path-collision sweep resolves surface profiles and discovery
   paths, so it sees the live target; the Codex exclusivity test becomes the documented
   shared-path test with a stale-exemption guard.
4. **AC-4 — ownership documented:** the merge-mode `.agent-meta-managed` ownership model of
   a shared skills directory is written down (`docs/providers/multi-provider.md`,
   `docs/providers/codex.md`), including the default-profile caveat.
5. **Ordering:** this change lands **before** #1432 (the Gemini default-profile flip), so the
   flip cannot ship a known last-writer-wins default.
6. **Self-contained rule variables:** the provider-scoped runtime-gate bundle moves into
   `_merged_rule_vars`, so the rule renderer's output is a pure function of
   `(provider, config, provider entry, capabilities)` and no caller bundle is load-bearing
   (§A2.2). This is what makes the gate's comparison trustworthy.

User decision (binding, 2026-12-05): **Option A + C only**. Option B (shared-render
convergence with `_shared` / "bzw." joins, analysis §6.2) is documented as **rejected**.

---

## Nicht-Ziele (Non-Goals)

- **No change to `provider_variables` in `sync_pipeline`.** The per-provider bundle at
  `scripts/lib/sync_pipeline.py:1640` stays as-is (it also feeds the context/agent render).
  The gate bundle additionally becomes self-contained **inside** `_merged_rule_vars`; that is
  not a `provider_variables` change and does not alter the values the pipeline supplies.
- **No Option B.** No `.codex/pending-tasks.md bzw. .gemini/pending-tasks.md` joins, no
  reuse of `shared_pcs` / `_resolve_injection_rel` for skills.
- **No separate directories or namespaced subdirectories.** Antigravity's documented
  workspace path *is* `.agents/skills`; a `<provider>/` sublevel would be parsed as a skill
  (analysis §6.4).
- **No sync-time WARNING** for the shared write (documented scope cut, §C1.5).
- **No exemption config key** in `config/provider-capabilities.yaml` (documented deviation
  from analysis §6.3, §C1.4).
- **No fix for the read-time drift mode** (analysis §3.3 mode 1): with the Gemini *default*
  profile, `.gemini/skills` and `.agents/skills` are different write targets and there is no
  write collision, yet Gemini CLI still loads the Codex bodies from the alias. A cannot reach
  it (`GATE_*` is irrelevant — the bodies differ in `SKILLS_DIR`/`PENDING_TASKS_FILE` per
  provider) and the gate cannot see it (no shared target). Closed by #1432's default-profile
  flip, which is why #1427 must land first. Recorded as a known, sequenced gap (R11).
- **No `skills_discovery_dirs` correction** for Gemini (analysis §4.4).
  `config/provider-capabilities.yaml:355` still lists only `.gemini/skills`; the read-time
  model stays incomplete. Separate ticket.
- **No cleanup of the self-referential `artifact-locations.md:3`** (analysis §6.1 optional
  cleanup, deliberately dropped).
- **No routing of `sync_rules`' native `channel: skill` branch through the shared renderer**
  (§C1.2): narrower blast radius, and that branch has no shared target today; the residual is
  stated and the gate fails closed on it rather than silently skipping it.
- **No new `if provider == ...` / `provider in (...)` / provider-literal argument** anywhere
  (`tests/test_provider_agnostic_dispatch.py:276,363` already enforce this).
- **No rebaseline of stems other than the ones this change provably touches.**

---

## Design

### A1 — Shared-target predicate (`scripts/lib/shared_skills.py`, new)

Provider-neutral module, zero provider-name literals, keyed purely on resolved path
equality.

```python
def resolve_skills_targets(
    config: dict, provider_config: dict, agent_meta_root: Path
) -> dict[str, str]: ...

def shared_skills_dirs(targets: Mapping[str, str]) -> dict[str, list[str]]: ...

def skills_dir_is_shared(targets: Mapping[str, str], provider: str) -> bool: ...
```

Rules:

1. **Effective provider set** = the writers of this run, i.e.
   `resolve_providers(config, provider_config)` (`scripts/lib/providers.py:904`, whose
   `filter_deactivated=True` default already applies `deactivation.is_provider_active`,
   `scripts/lib/deactivation.py:67`). Rationale + in-repo precedent:
   `scripts/lib/external_tools_drift.py:333-342` documents that `is_provider_active()`
   **alone** is wrong — it only tests deactivation, so every provider merely *defined* in
   `ai-providers.yaml` (Codex, ZCode, ...) would count as a writer. Using the defined set
   instead would neutralise a Codex-only project's `a2a` body for a Gemini that never
   writes. Fallback on `TypeError`/`ValueError`: `[]` (mirrors
   `scripts/lib/consistency/foreign_frontmatter_keys.py:100-105`).
2. **Target resolution — ORDERING INVARIANT (normative).** The function must resolve **every**
   entry itself through `resolve_discovery_paths` and must **never** treat the caller's
   already-migrated path keys as authoritative. Reason: `apply_discovery_migration`
   (`scripts/lib/sync_pipeline.py:542-571`) mutates **only the current provider's** entry in
   the shared registry at `:861-862`, so the caller's `provider_config` is a partially-migrated
   map whose content depends on loop position — trusting it would reintroduce the
   last-writer-wins hole one layer up. `resolve_discovery_paths` is idempotent, so re-resolving
   an already-resolved entry is safe and converges. The **surface-profile** part of the caller's
   entry *is* authoritative and is read as given (the caller applied it via
   `load_providers_config(agent_meta_root, config)`, `scripts/lib/providers.py:348`, docstring
   `:362-367`); this function re-derives only the discovery overlay, never the profile.
   Import `resolve_discovery_paths` **lazily inside the function** (accepted pattern:
   `scripts/lib/surface_view.py:154-163` `_resolved_paths`; avoids the
   `surface_view` → `sync_pipeline` → `rules` import cycle).
   *Order-independence is asserted by test (T10), which feeds a **partially migrated** registry
   (one entry resolved, one not) — see T10.*
   **One seam, one name.** Both target resolution (§A1) and the renderer's effective entry
   (§C1.2) go through a single helper, `_effective_entry_for_render(pc)` (IC-9), so the two
   cannot resolve differently and a test can patch exactly one thing (T12).
3. Skip entries whose resolved `skills_dir` is missing or not a non-empty string.
4. `shared_skills_dirs` returns only paths claimed by **≥ 2 distinct providers**, with the
   provider list sorted; a provider claiming the same path twice counts once.
5. `skills_dir_is_shared` returns `False` for an unknown/omitted provider.
6. **Never raises** on malformed input (`None`, non-mapping, non-dict entries).
7. No module-level caching: the sync loop and `--validate` each call once per provider;
   the cost is O(providers²) over a nine-entry registry.

### A2 — Neutral render seam and self-contained rule variables (`scripts/lib/rules.py`)

#### A2.1 The overlay

The overlay lands **after** `_merged_rule_vars(...)` returns (`scripts/lib/rules.py:540-543`)
and **inside** the pure renderer required by C1 (`render_skill_channel_bodies`, §C1.2),
never inside `_merged_rule_vars` and never in `provider_variables`:

```
if skills_dir_is_shared(targets, provider):
    merged_vars.update({
        "GATE_NEUTRAL":   "true",
        "GATE_ENFORCED":  "false",
        "GATE_PARTIAL":   "false",
        "GATE_ADVISORY":  "false",
    })
```

Why after `_merged_rule_vars`: that function ends with
`{**variables, **provider_vars}` (`scripts/lib/rules.py:358`), i.e. provider values win over
project variables; the overlay must win over both.

Why this is the right lever: the neutral branch already exists
(`rules/1-generic/a2a-delegation-gates.md:97-103`) and interpolates no tier value, so two
providers with different tiers produce the same bytes there. `ENFORCEMENT_TIER` stays in the
dict, but the neutral branch never references it. The context renderer made exactly this
decision at `scripts/lib/context.py:2886-2902`.

`GATE_NEUTRAL` is already registered as a false-default conditional
(`scripts/lib/variables.py:80-82`, `_FALSE_DEFAULT_CONDITIONALS`) and as a known placeholder
(`scripts/lib/consistency/placeholders.py:121-122`); setting it to `"true"` is the existing
opt-in mechanism, not a new flag.

#### A2.2 The tier bundle becomes self-contained (required by the gate's correctness)

Today `ENFORCEMENT_TIER`/`GATE_*` do **not** come from `_merged_rule_vars`; they exist only in
the caller's `variables` bundle (`scripts/lib/sync_pipeline.py:1639-1640`, consumed at
`:1716-1719`). A gate that calls the renderer without that bundle would therefore render
`GATE_NEUTRAL` as false-default (`scripts/lib/variables.py:80-82`, `:632-642`), take the
`{{else}}` branch for both providers and leave the literal `{{ENFORCEMENT_TIER}}` in both —
byte-identical, gate green, bug undetected. That is a false negative on the exact bug class.

**Change:** move the bundle into `_merged_rule_vars`.

```python
# inside _merged_rule_vars, after the existing provider-scoped blocks.
# ``load_provider_capabilities``/``load_providers_config`` are ALREADY imported
# function-locally at rules.py:280 — only the two gate helpers are added.
from .providers import (
    effective_runtime_gate_tier, runtime_gate_vars,
)

registry = load_provider_capabilities(agent_meta_root)
_gate_provider_config = (
    provider_config if provider_config is not None
    else load_providers_config(agent_meta_root, config)
)
tier = effective_runtime_gate_tier(provider, config, _gate_provider_config, registry)
provider_vars.update(runtime_gate_vars(pc, registry.get(provider, {}), config, tier=tier))
```

with the signature gaining a keyword-only `provider_config: dict | None = None`; both call
sites (`scripts/lib/rules.py:540-543` in `sync_embedded_rule_files`, `:631` in `sync_rules`)
pass the registry they already hold. The **provider entry** (`pc`) is what
`resolve_runtime_gate` needs (`scripts/lib/surface_view.py:274-297`), and the **profile-applied
registry** is what `selected_surface_profile` needs — hence the fallback load is
`load_providers_config(agent_meta_root, config)`, not the profile-less variant used at
`:292` for topology (that call is deliberately left untouched; changing it would alter
unrelated output). The fallback fires only for `None`; an **empty mapping** is a caller saying
"no registry", and the tier then resolves capability-only (IC-4, R15).

Justification (each point verified):

- **(a) Restores the invariant the module already states.** The topology and
  subagent-permission blocks are built here explicitly "so `variables=None` callers get the
  same contract" (`scripts/lib/rules.py:278-279`, `:340-344`). The gate bundle was the one
  provider-scoped group that broke that rule; this closes it.
- **(b) Byte-identical output for the real sync.** The bundle is a pure function of
  `(provider, config, provider entry, capabilities)` — the same inputs the pipeline uses at
  `scripts/lib/sync_pipeline.py:1637-1640` — and `provider_vars` wins in
  `{**variables, **provider_vars}` (`:358`), so the value the pipeline supplied is simply
  overwritten with the identical value. Only callers that supplied **no** bundle (tests with
  `variables=None`/`{}`) change, and they change from "unresolved placeholder" to "real tier"
  (verification list in Blast Radius).
- **(c) Import-safe.** `providers` is already imported function-locally at `:280` inside this
  very function; the added imports join that statement.
- **(d) The context/AGENTS.md render is unaffected.** `_merged_rule_vars` has exactly two
  callers, both in `rules.py` (`:540`, `:631`); `context.py` has its own `local_vars` and its
  own shared-fold (`shared_runtime_gate_vars`, `scripts/lib/context.py:2765-2805`).
  `grep _merged_rule_vars scripts/` returns only `rules.py:239/540/631` plus two comments in
  `config.py`. Note the two seams intentionally differ in *semantics*: the context fold uses
  the **weakest** tier across sharers, the rule renderer's A2.1 overlay forces the **neutral**
  state. That asymmetry is pre-existing (`context.py:2893-2902`) and stays.
  `tests/test_context_file_modes.py:470-494` is the context-side analogue of T14 and keeps
  passing untouched.
- **(e) The provider entry is required** and is already the `pc` parameter.
- **(f) Discovery does not affect the tier.** `effective_runtime_gate_tier` reads the
  **profile-applied** entry (`selected_surface_profile`,
  `scripts/lib/surface_view.py:290`) plus `runtime-gate-by-surface` from the capability
  registry; `resolve_discovery_paths` never touches a tier key. The writer's
  partially-migrated entry and the gate's freshly loaded entry therefore yield the same tier —
  which is why the gate may load its own registry (§C1.3) without re-deriving the writer's
  migration state.

#### A2.3 Not a one-dimensional neutralisation — what actually differs

Forcing only `GATE_*` is not sufficient in general, so the guarantee is stated precisely.
Provider-scoped keys reachable from the lazy stems, with their status for the shipped pair:

| Key | Source | Status for Codex + Gemini(`antigravity`) |
|---|---|---|
| `ENFORCEMENT_TIER`, `GATE_ENFORCED/PARTIAL/ADVISORY` | now `_merged_rule_vars` (§A2.2) | differ (`advisory` vs `hook`) → neutralised by A2.1 |
| `GATE_NEUTRAL` | A2.1 overlay | forced equal |
| `PENDING_TASKS_FILE` | `_merged_rule_vars:263` | differ → removed from the rule by A3 |
| `SKILLS_DIR` | `_merged_rule_vars:264` | equal: both resolve `.agents/skills` |
| `ORCH_TOPOLOGY*`, `ORCH_MAX_INSTANCES`, `ORCH_SINGLETON_DECLARED` | `_merged_rule_vars:296-333` | **equal**: both declare `topology_support {primary:false, subagent:true}` and `orchestrator_instances.multiple: true` (`config/provider-capabilities.yaml:359-362`, `:661-664`), same project config |
| `ROLE_*_ACTIVE` conditionals (`a2a-delegation-gates.md:30`, `:76`) | `active_set` (provider-independent) | equal |
| `SUBAGENT_PERMISSIONS_STRICT/WARN` (`a2a-delegation-gates.md:79`, `:89`) | `_merged_rule_vars:344` | equal **unless** `subagent_permissions.provider-overrides` differs |
| `REPO_CONTAINMENT_*`, `TMP_SINK_PATH` (`plan-ledger.md:67`, `:69`) | `_merged_rule_vars:338` | equal **unless** repo-containment overrides differ |
| `A2A_MAX_DEPTH`, `A2A_T_SIZE_LIMIT` | project `variables` | equal (project-scoped) |
| `PIPELINE_DETAILS_DIR`, `ROUTING_DETAILS_PATH` | caller bundle only (`sync_pipeline.py:1654-1655`, `:1681`) | provider-scoped, **not** in `_merged_rule_vars`; used only by `use-orchestrator.md:71-72`, which is **not** a `channel: skill` stem → out of the skill render |

**Bounded residual:** `PIPELINE_DETAILS_DIR` / `ROUTING_DETAILS_PATH` stay caller-supplied.
They are not lazy-skill content today; a future preset that routes `use-orchestrator` to
`channel: skill` would need them moved too. Cheap guard: T11 asserts that no `channel: skill`
stem in the shipped presets references either placeholder (reads
`config/rules-presets.yaml` + greps the rule sources), so the residual cannot silently widen.

#### A2.4 Consequence for the guarantee

The gate (§C1) fails closed on any **provider-scoped override** that makes two co-owners
differ: `subagent_permissions.provider-overrides`, repo-containment overrides, per-provider
orchestrator overrides, or a future provider-scoped key. Such a configuration is not supported
on a shared skills directory and is reported as an ERROR, not silently tolerated (§C1.4).

### A3 — `lifecycle-tasks` body and its description bug

**A3.1 Body.** `rules/1-generic/lifecycle-tasks.md:3` currently reads
``Beim Start prüfen: existiert `{{PENDING_TASKS_FILE}}`?``. Replace it with a
provider-neutral formulation in the rule's language (German), for example:

```
Beim Start prüfen: existiert die in diesem Provider-Kontext genannte pending-tasks-Datei?
```

The concrete path stays discoverable per provider: the shared core `AGENTS.md` renders
`PENDING_TASKS_FILE` through `_shared("pending_tasks_file", ...)`
(`scripts/lib/context.py:2906`, helper `:2736-2752`), which for a physically shared context
file joins the per-provider values, and the native-rules channel keeps the provider's own
path. No provider loses the information; the shared *skill* body loses only the misleading
single-provider path.

> **Correction (post-implementation, review finding):** the justification above does not
> hold. `scripts/lib/context.py:2906` *assigns* `PENDING_TASKS_FILE`, but no `.md` template
> in the tree consumes the `{{PENDING_TASKS_FILE}}` token (grep over `agents/`, `rules/`,
> `snippets/`, `commands/` returns zero), so after this change no generated artifact names
> a provider's pending-tasks path — the only generated mention is the generic lazy-skill
> table row. The surviving channel is the `{{EXTENSION_DIR}}/{{PREFIX}}-<role>-ext.md`
> pointer the agent templates render, resolved with the per-provider variables in
> `scripts/lib/agent_sync.py:738` (the same mapping that carries `EXTENSION_DIR`, `:736`);
> the variable itself stays registered (`scripts/lib/consistency/placeholders.py:42`).
> The A3.1 decision (neutral wording) stands; only its reasoning is wrong.
>
> **Follow-up (#1476):** the variable is now additionally classified as
> *consumer-only* (`scripts/lib/consistency/placeholders.py::_CONSUMER_ONLY_VARS`) and
> `--validate` enforces both directions of that contract, so the "no rendered consumer"
> state above is pinned rather than merely observed.

**A3.2 Description bug (pre-existing, fixed in the same change).**
`config/rules-presets.yaml:134` hardcodes `.claude/pending-tasks.md` in
`lifecycle-tasks.skill-description` for **every** provider (it is emitted into the
`SKILL.md` frontmatter, `scripts/lib/skill_channel.py:85-89`). Replace with a neutral
sentence, e.g.:

```
"Use at session start or when a pending-tasks file exists — covers pending-task handling."
```

This also reaches the native rule frontmatter of `Continue` (`rules-always-apply`,
`scripts/lib/rules.py:765-768`) and `Copilot` (`rules_required_suffix`, `:774-781`) through
`resolve_skill_description` — both files are already inside the predicted rebaseline set.

**A3.3 Consequence — verified.** `{{PENDING_TASKS_FILE}}` disappears from this rule.
The variable stays registered (`scripts/lib/consistency/placeholders.py:42`) and stays in
use in the context render (`scripts/lib/context.py:2906`, `:3697`,
`scripts/lib/agent_sync.py:738`) and in `_merged_rule_vars`
(`scripts/lib/rules.py:263`), so nothing else breaks. **One test does assert the
placeholder in this rule:** `tests/test_rule_variables.py:38`
(`"lifecycle-tasks.md": ["{{PENDING_TASKS_FILE}}"]`). It must be **inverted**, not deleted:
assert that the rule contains **no** provider-scoped pending-tasks placeholder (T8).

> **Correction (post-implementation, review finding #1476):** "stays in use" above means
> *is assigned*, not *is rendered*. After #1427 the variable has **no template consumer
> at all** (grep over `agents/`, `rules/`, `snippets/`, `commands/`, `templates/`,
> `standalone/` and the generated provider trees returns zero), so the sentence reads like
> an unproven capability. The variable is now classified explicitly:
> `scripts/lib/consistency/placeholders.py::_CONSUMER_ONLY_VARS` lists it with its
> producers, and `check_consumer_only_vars` (run by `--validate`, bidirectional and
> shrink-only) reports an ERROR if a template starts consuming it — that would re-insert a
> provider-scoped path into a shared artifact — and an ERROR if all its producers vanish.
> The provider path stays discoverable through the per-provider extension pointer
> (`.claude/3-project/am-<role>-ext.md`), not through a rendered placeholder.

### C1 — Conflict gate (`scripts/lib/consistency/shared_skills.py`, new)

**C1.1 Stable label.**

```python
CHECK_SHARED_SKILLS = "shared-skills-conflict"   # CI greps for it
```

The label is part of the contract: it is the grep anchor for CI and for `--validate` output
consumers. Two message shapes share it (divergent stem, non-renderable claimant, §C1.2). Do
not rename without a deprecation window.

**C1.2 Single render source — scoped claim (corrected).**

`sync_embedded_rule_files` (`scripts/lib/rules.py:491-593`) is *one of two* SKILL.md writers.
The other is `sync_rules`' `channel: skill` branch (`:746-752`, for providers with
`has_rules` true — Claude, Continue, Copilot), which additionally applies
`substitute_platform` (`:727-728`) and has no A2 overlay. The claim is therefore narrowed and
the residual is closed fail-closed:

- **Extract** a pure renderer from `sync_embedded_rule_files` into `scripts/lib/rules.py`:

```python
def render_skill_channel_bodies(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    provider: str,
    provider_config: dict | None,
    variables: dict | None,
    log: SyncLog,
    *,
    active_set,
) -> dict[str, str]: ...
```

- Returns `{rule_stem: skill_md_text}` where the value is the **exact final file content**
  including the YAML frontmatter (`name`, `description`) — what lands on disk.
- **Effective entry (normative).** The renderer obtains the provider's entry from
  `_effective_entry_for_render(pc)` (IC-9) — the same helper the target resolution uses — and
  renders against a registry copy in which that entry is resolved, exactly as the sync loop
  hands the writer (`scripts/lib/sync_pipeline.py:861-862`). Both the gate and the writer
  therefore see a single effective entry. The tier resolution is unaffected either way
  (§A2.2 (f)); this rule exists for `SKILLS_DIR` / `PENDING_TASKS_FILE` and for
  `artifact-locations.md:3`, which the un-resolved entry would render differently.
  Import the helper **lazily** inside the renderer (`from .shared_skills import
  _effective_entry_for_render`), mirroring the existing lazy-import convention in this module
  (`scripts/lib/rules.py:280`), so `rules` → `shared_skills` does not become a module-level edge.
- Applies, in this order: the `lazy_skill_channel` gate and the `skills_dir` guard
  (`scripts/lib/rules.py:526-536`), `_merged_rule_vars` (`:540-543`, now including the tier
  bundle), **the A2.1 overlay**, `collect_rule_sources` (`:546`), `provider_opts_skip`
  (`:562`), `rule_opts_lazy_channel` (`:568`), `substitute` +
  `strip_inactive_conditional_blocks` (`:576-577`), then the frontmatter via
  `build_skill_frontmatter(rule_stem, resolve_skill_description(opts, body), body)`
  (`scripts/lib/skill_channel.py:85-89`).
- Returns `{}` when the provider has no **lazy** skills channel or no resolved `skills_dir`.
  A provider whose skill bodies come from `sync_rules` (i.e. `reads_native_rules(caps)` true)
  is **not renderable** here — the gate treats that as a finding, never as "equal" (below).
- **Writes nothing**, emits no `action`, no `skip`, no `note_unchanged`. `log` is passed so
  `substitute`'s missing-variable warnings behave identically to the writer.
- `sync_embedded_rule_files` becomes a thin writer over the dict. So the writer does not
  re-wrap the already-complete text, add a thin sibling in `scripts/lib/skill_channel.py`:

  ```python
  def write_skill_channel_text(
      rule_stem: str, text: str, skills_target_dir: Path, project_root: Path,
      log: SyncLog, dry_run: bool, src_label: str,
  ) -> None: ...
  ```

  It extracts the write / `log.action("WRITE", ...)` / `log.note_unchanged(...)` body of
  `write_skill_channel_rule` (`scripts/lib/skill_channel.py:92-116`) verbatim, with
  `safe_path(skills_target_dir, rule_stem, "SKILL.md")`. `write_skill_channel_rule` stays
  unchanged for its other callers (`scripts/lib/mcp.py:431,474`,
  `scripts/lib/external_tools.py:322,366`, `scripts/lib/context.py:2602`), so their output
  and log lines are byte-identical.
- `sync_embedded_rule_files` keeps its cleanup/index tail (`:585-593`) unchanged.

**Residual (documented, fail-closed):** the `sync_rules` skill branch is **not** routed
through the renderer. Rationale: it is the native-rules channel, it applies
`substitute_platform` and the lazy-skill-table filter (`:727-739`), and no provider using it
shares a skills directory today (`Claude` `.claude/skills`, `Continue` `.continue/skills`,
`Copilot` `.github/skills` — all private). Routing it would put native rule output at risk for
zero present benefit. Instead, **the gate reports an ERROR** when a shared path has a claimant
it cannot render (see C1.3, "unrenderable claimant"). A future provider that shares a path
through that channel therefore breaks `--validate` loudly instead of silently escaping
comparison. This is recorded as R2.

**C1.3 Finding rule.**

```python
def check_shared_skills_conflict(
    agent_meta_root: Path,
    provider_config: dict,
    config: dict,
    variables: dict | None,
    active_set,
) -> list[Finding]: ...
```

- `provider_config` is the **profile-applied** registry
  (`load_providers_config(agent_meta_root, config)`), not the raw one.
- `variables` is the **same `build_variables` bundle the writer receives** — wired from
  `ctx.variables` (`scripts/lib/cli_commands.py:723`, stored on the context at `:756`).
  `None` is **not** permitted for the gate call: the colliding stems render project-scoped
  placeholders that exist only in that bundle — `{{A2A_MAX_DEPTH}}` and `{{A2A_T_SIZE_LIMIT}}`
  at `rules/1-generic/a2a-delegation-gates.md:43,45,47,51,60`, set by `_build_orch_variables`
  (`scripts/lib/config.py:2904-2916`). With `None` the gate would render literal `{{...}}`
  while the writer renders `10` / `300`, so T14 could never pass; and from
  `_UNRESOLVED_PLACEHOLDER_GRACE_UNTIL = (2, 1, 0)`
  (`scripts/lib/variables.py:175`; `VERSION` today `2.0.0-beta.10`) a literal token raises
  `SyncError` (`:262-263`) instead of warning, which would abort `--validate`. Both failure
  modes are designed out by passing the real bundle.
- `active_set` is **required** and must be the `--validate` context's `ctx.active_set`
  (`scripts/lib/cli_commands.py:760` sets it; `_handle_validate` reads it at `:1782-1795`).
  With `active_set=None`, `_derive` collapses to `subagent` for every provider
  (`scripts/lib/topology.py:128-143`), which would mask a primary-vs-subagent divergence and
  could report a false ERROR against a real sync.
- **Discovery resolution is normative (false-positive guard).**
  `load_providers_config` applies surface profiles only
  (`scripts/lib/providers.py:451-460`); it never calls `resolve_discovery_paths`. The writer
  sees the discovery-resolved entry (`scripts/lib/sync_pipeline.py:861-862`). A gate that
  rendered the un-migrated entry would give `artifact-locations.md:3`
  `SKILLS_DIR=.gemini/skills` vs `.agents/skills` and report ERROR on the exact **supported**
  configuration. Therefore: **the gate renders the same effective entry the sync loop hands
  the writer** — both paths obtain it from the single helper `_effective_entry_for_render(pc)`
  (`scripts/lib/shared_skills.py`, IC-9), so there is no second resolution site to get wrong.
  T12 asserts gate-green for Codex + Gemini(`antigravity`) *because of* this resolution, and
  patches exactly that helper to prove the counterfactual.
- **`variables` is required** (see the parameter note above): the gate passes `ctx.variables`,
  the same `build_variables` bundle the writer receives. Omitting it would leave
  `{{A2A_MAX_DEPTH}}` / `{{A2A_T_SIZE_LIMIT}}` literal in the gate render and break T14.
- For every path in `shared_skills_dirs(resolve_skills_targets(...))`: render each provider's
  bodies and compare **stem by stem over the intersection** of stems both providers render.
- **One `Severity.ERROR` finding per `(path, stem)`** for a byte difference; `file` =
  `config/ai-providers.yaml`; message names the resolved path, the stem (or the phrase
  "claimant not renderable"), and the sorted provider group. The message text states
  explicitly that the comparison covers **rule-channel stems** (§C1.6).
- **Unrenderable claimant (fail-closed):** if a path's provider set includes a provider that
  `render_skill_channel_bodies` cannot render (native-rules `channel: skill`, §C1.2), emit
  **one ERROR** for that `(path, provider)` instead of silently excluding it from the
  intersection. Silent exclusion would recreate the blind spot this ticket fixes.
- A stem rendered by only **one** provider of a group is **not** a finding — different files,
  no collision; the universe-scoped managed-index merge protects them
  (`scripts/lib/skills.py:57-87`).
- **Never raises on malformed input:** malformed registry → `[]`; an unreadable rule source
  (`OSError`, `UnicodeDecodeError`) skips that stem for that provider (the gate must not abort
  `--validate`). This contract covers *input* defects only. An unresolved-placeholder
  `SyncError` from the render layer is inherited from the writer and is intentionally **not**
  swallowed — fail-loud, same rationale as `UnknownSurfaceProfile` (a silent fallback would hide
  a sync error). Passing the real `variables` bundle (above) is what keeps that path
  unreachable in practice.
- Provider-agnostic: no provider or profile name appears; only path equality and rendered
  bytes are compared.

**C1.4 Severity: ERROR, no exemption key, unsupported overrides fail closed.** Analysis §6.3
proposed a config exemption key and a sync-time WARNING. Neither is implemented:

- **No exemption key.** After A the shipped pair is byte-identical, so the gate has no
  legitimate "expected to differ" case to exempt. An exemption key would be dead config that
  invites allowlisting instead of fixing.
- **ERROR, fail closed.** A WARNING would preserve the silent-drift class this issue removes.
- **Which configurations the ERROR legitimately catches on upgrade:** a consumer that shares
  a skills directory **and** sets a provider-scoped override that makes the two renders differ
  (`subagent_permissions.provider-overrides`, repo-containment overrides, per-provider
  orchestrator settings — §A2.3). That configuration is unsupported: the directory cannot hold
  two truths. The upgrade path is to remove the override or stop sharing the directory (see
  R12 and the release note).

**C1.5 Scope cut — no sync-time WARNING.** After A the shared write is *legitimate* (identical
bodies), so a pre-write warning would fire on the correct state or need the exemption
mechanism C1.4 rejects. Detection lives in `--validate` (the cheap, CI-facing path).

**C1.6 Gate scope — rule-channel stems only (explicit).** The gate compares the stems
rendered by the rule-channel renderer (`sync_embedded_rule_files`, §C1.2). `mcp-<server>`
stems (`scripts/lib/mcp.py:372-393`) and `tool-<name>` stems
(`scripts/lib/external_tools.py:255-294`) are written to the same shared directory by both
providers but are **not compared** in this version; they already resolve the shared
`skills_dir` for target and injected path (`external_tools.py:88`, `:261-263`), so they
converge by construction today. AC-1 and the finding text are scoped to rule-channel stems,
and the `--validate` documentation (D1 point 6) must say so. Widening the gate is a follow-up
(R2).

**C1.7 Wiring.** `scripts/lib/cli_commands.py`, next to the other `_strict_findings` checks
(block `:1919-2033`; insert after `check_surface_tool_names`, `:1949-1950`):

```python
from lib.consistency.shared_skills import check_shared_skills_conflict
from lib.providers import load_providers_config as _load_shared_registry
try:
    _shared_provider_config = _load_shared_registry(agent_meta_root, config)
except Exception:  # noqa: BLE001 - registry/profile errors are reported above
    _shared_provider_config = {}
_strict_findings += check_shared_skills_conflict(
    agent_meta_root, _shared_provider_config, config, ctx.variables, ctx.active_set)
```

**Two registries, two names.** This handler already holds `_provider_config`
(`:1894`, profile-less). Name the new one `_shared_provider_config` exactly as above so a
future reader cannot pick the wrong one: using `_provider_config` here would render
`.gemini/skills` and reproduce the blind spot. Loading the registry twice per `--validate` run
is harmless (both loads are cheap and read-only); the naming, not the count, is the contract.

**Do not reuse** the existing `_provider_config` at `scripts/lib/cli_commands.py:1894`: it is
loaded **without** `config` (`_load_pc(agent_meta_root)`), so no surface profile is applied.
Also do not pass `None` for `variables` or `active_set` (see the parameter notes above).
Precedent for the defensive `try/except`: `:1944-1948`.

### C2 — Guard-test blind spot (`tests/test_provider_hooks_config.py`)

**C2.1 Resolve instead of reading raw.** `_collect_sweep_paths` (`:148-165`) keeps its name
and return shape but sweeps **resolved** paths over the **cross product** of
`(provider × its declared surface profiles + the unprofiled default)`:

- helpers to add: `_surface_variants(entry) -> list[str | None]`
  (`[None] + sorted(declared_surface_profiles(entry))`, `scripts/lib/surface_view.py:68-73`)
  and `_resolved_entry(entry, variant) -> dict` = deep copy → `apply_surface_profiles({p: entry},
  {"provider-options": {p: {"surface-profile": variant}}})`
  (`scripts/lib/surface_view.py:130-151`) → `resolve_discovery_paths(entry)`
  (`scripts/lib/sync_pipeline.py:437-466`).
- The unprofiled default variant is mandatory: a profile-less project keeps the block values
  (`scripts/lib/providers.py:362-367`).
- A provider claiming the same path in two variants counts **once**.
- `_COLLISION_PATH_KEYS` (`:138-141`) and the `hooks_dir` default (`:160-161`) stay
  unchanged (the tuple has no `rules_dir`; that is intentional).

**C2.2 Allowlist — path AND provider set.** Add a documented constant next to the other
intentional-share constants (`:143-145`):

```python
#: Resolved (surface-profile aware) path -> exact provider set that may claim it.
#: Both dimensions are asserted: a path shared by a DIFFERENT provider set is a new
#: decision, not an inherited one. Adding an entry needs a documented reason here.
_DOCUMENTED_SHARED_PATHS = {".agents/skills": {"Codex", "Gemini"}}
```

The sweep fails in **three** directions:

- a collision whose path is not a key → failure naming `path -> claimants`;
- a collision whose provider set is **not equal** to the allowlisted set (not a subset — a new
  co-claimant must be re-argued) → failure;
- an allowlisted entry that no longer collides, or collides with a different set → failure
  ("stale exemption").

Rationale for the set dimension: the provider set *is* the fact under test. A subset rule
would silently accept a third claimant; path-only would accept a swapped claimant. The set is
stable because both sides are derived from the same resolved registry the sync uses.

**C2.3 Compute first, allowlist second (mandatory).** Measured at base `06360472` over all
nine providers with Gemini variants `None`/`gemini-cli`/`antigravity`: the only cross-provider
collision is `.agents/skills → {Codex, Gemini}`. Gemini's `.agents/hooks` and
`.agents/hooks.json` are top-level single claims (`config/ai-providers.yaml:319-320`), Codex's
`hooks_dir` is `.codex/hooks` (`:961`), and `_COLLISION_PATH_KEYS` has no `rules_dir`. The
implementer re-computes; any additional collision gets its own entry **with a reason** — never
widen an entry, never edit `_COLLISION_PATH_KEYS` to hide one.

**C2.4 Exception test.** `test_codex_cross_tool_skills_dir_is_codex_only` (`:205-213`)
becomes `test_codex_cross_tool_skills_dir_is_a_documented_shared_path`: assert
`Codex.skills_dir == ".agents/skills"`; assert the **resolved** claimants are exactly
`["Codex", "Gemini"]` (Gemini only via `antigravity`); assert
`_DOCUMENTED_SHARED_PATHS == {".agents/skills": {"Codex", "Gemini"}}`. Every other assertion
in the file stays — sweep `:168-180`, AGENTS.md sharers `:183-192`, `.meta-viz` `:195-202`.

### D1 — Documentation of the shared-directory ownership (AC-4)

`docs/providers/multi-provider.md`, Stale-Tracking section (`:523-555`): add a subsection for
a **shared** skills directory (the existing text is per-provider only). It must state:

1. one `.agent-meta-managed` index per physical directory, not per provider;
2. every writer merges only within its own stem namespace (`scripts/lib/skills.py:57-87`
   merge mode + `universe`);
3. the union of all writers protects a live entry
   (`scripts/lib/sync_pipeline.py:1308-1342`);
4. an entry is removed only when no writer claims it (`scripts/lib/skill_channel.py:150-197`);
5. `.agents/skills` is claimed by `Codex` and by `Gemini` **only** under the `antigravity`
   profile (`config/ai-providers.yaml` → `providers.Codex.skills_dir`, `:200`, `:279`), and their **rule-channel** bodies
   are byte-identical by design (AC-1427-1) — so "Codex writes, Gemini reads the same bytes"
   holds **for that surface**;
6. **the default-profile caveat, stated here and not only in the Non-Goals:** with the Gemini
   *default* profile (no `surface-profile` selection) Gemini writes `.gemini/skills`, Codex
   writes `.agents/skills`, and the Gemini CLI still loads the `.agents/skills` **alias** —
   i.e. it reads Codex's bodies, which are *not* byte-identical in that configuration. The
   alias read is vendor behaviour and cannot be switched off per provider; #1432 (default
   flip) is the sequenced closure;
7. the detection path is `--validate` (`shared-skills-conflict`), scoped to rule-channel
   stems, and the guard test's `_DOCUMENTED_SHARED_PATHS` is the machine-readable copy of
   point 5.

`docs/providers/codex.md`: cross-reference from the skills row (`:57`) and the skills section
(`:127`, `:237`), naming `Gemini`/`antigravity` as the co-claimant plus the default-profile
caveat in one sentence. Keep it short — the model lives in one place.

### ADRs (recorded inline; one file per ADR is the implementer's call, MADR minimal)

**ADR-1 — Neutral bodies instead of convergence.** Two providers write one vendor-mandated
directory; bodies differ only in provider-scoped placeholder values. Decision: neutralise the
colliding stems for the shared target, reusing `GATE_NEUTRAL` and a neutral prose rewrite.
Consequences: the body loses one tier token and one file path per stem, both discoverable in
the provider's own channel; Option B would leak unusable cross-provider instructions into both
sessions.

**ADR-2 — Fail-closed gate, no exemption key.** Analysis §6.3 proposed WARNING plus a config
exemption. Decision: `Severity.ERROR`, no exemption key; an unsupported provider-scoped
override on a shared directory fails loudly. Consequences: a legitimate future divergence
needs a design change, which is the intent.

**ADR-3 — Single documented writer/reader model.** Q2 (analysis §10): no per-provider skill
set. One `.agent-meta-managed` index per directory, per-writer universes, union protection,
orphan sweep (§D1). Consequences: "Codex writes, Gemini reads the same bytes" is the supported
model **for `.agents/skills` under `antigravity`**; a per-provider set would need a directory
the Agent-Skills layout cannot carry.

**ADR-4 — Gate renders, never reads consumer trees.** `--validate` compares freshly rendered
bytes. Consequences: no false positives from stale on-disk trees, no dependence on `--check`,
deterministic in CI.

**ADR-5 — Self-contained rule variables over a caller-bundle contract.** Decision: the
provider-scoped runtime-gate bundle is produced inside `_merged_rule_vars` (§A2.2). Context:
the gate cannot reconstruct the caller's bundle, and the module already states the
`variables=None` contract for its other provider-scoped groups. Consequences: rule output is a
pure function of `(provider, config, entry, capabilities)`; the pipeline keeps supplying the
same values (overwritten by identical ones); the blast radius includes test callers that
previously passed no bundle.

---

## Interface Contracts

| # | File:Symbol | Signature | Error paths |
|---|---|---|---|
| IC-1 | `scripts/lib/shared_skills.py::resolve_skills_targets` | `(config: dict, provider_config: dict, agent_meta_root: Path) -> dict[str, str]` | returns `{}` on non-mapping input, unknown providers (`ValueError`/`TypeError` swallowed → `[]`), missing `skills_dir`; **resolves every entry itself** (§A1 rule 2) and never trusts the caller's migrated entry; never raises |
| IC-2 | `scripts/lib/shared_skills.py::shared_skills_dirs` | `(targets: Mapping[str, str]) -> dict[str, list[str]]` | non-mapping → `{}`; only entries with ≥ 2 distinct providers; provider lists sorted |
| IC-3 | `scripts/lib/shared_skills.py::skills_dir_is_shared` | `(targets: Mapping[str, str], provider: str) -> bool` | unknown provider / `None` target → `False`; never raises |
| IC-4 | `scripts/lib/rules.py::_merged_rule_vars` (extended) | `(agent_meta_root: Path, project_root: Path, config: dict, provider: str, pc: dict, variables: dict \| None, *, active_set, provider_config: dict \| None = None) -> dict` | adds `ENFORCEMENT_TIER`, `GATE_ENFORCED`, `GATE_PARTIAL`, `GATE_ADVISORY`, `RUNTIME_GATE_PLUGIN_MODE` (§A2.2); `provider_config=None` → `load_providers_config(agent_meta_root, config)`, while an **empty mapping** (`{}`) means "no registry": the tier then resolves capability-only (registry-shape sensitive, R15) and no fallback load occurs; never raises on a missing capability entry (advisory fail-safe) |
| IC-5 | `scripts/lib/rules.py::render_skill_channel_bodies` | `(agent_meta_root: Path, project_root: Path, config: dict, provider: str, provider_config: dict \| None, variables: dict \| None, log: SyncLog, *, active_set) -> dict[str, str]` | `{}` for no lazy skills channel / no resolved `skills_dir` (including native-rules `channel: skill` providers); unreadable source propagates `OSError` to the writer; pure — no filesystem writes, no `action`/`skip`/`note_unchanged`; obtains the effective entry from `_effective_entry_for_render` (IC-9). `variables=None` is legal for the *writer/test* signature but produces literal placeholders — the gate must never pass it (§C1.3) |
| IC-6 | `scripts/lib/skill_channel.py::write_skill_channel_text` | `(rule_stem: str, text: str, skills_target_dir: Path, project_root: Path, log: SyncLog, dry_run: bool, src_label: str) -> None` | `safe_path` rejects a stem escaping the target dir (`ValueError`, unchanged semantics); log lines byte-identical to `write_skill_channel_rule` |
| IC-7 | `scripts/lib/consistency/shared_skills.py::CHECK_SHARED_SKILLS` | `str = "shared-skills-conflict"` | stable label; two message shapes (divergent stem, unrenderable claimant); rename needs a deprecation window |
| IC-8 | `scripts/lib/consistency/shared_skills.py::check_shared_skills_conflict` | `(agent_meta_root: Path, provider_config: dict, config: dict, variables: dict \| None, active_set) -> list[Finding]` | **Input defects never raise:** malformed registry → `[]`; unreadable rule source skips that stem. One ERROR per `(path, stem)` **or** per `(path, provider)` for an unrenderable claimant; `file="config/ai-providers.yaml"`; messages name the rule-channel scope. **Not** swallowed: an unresolved-placeholder `SyncError` from the render layer (inherited from the writer, fail-loud like `UnknownSurfaceProfile`); passing the real `variables` bundle keeps it unreachable |
| IC-9 | `scripts/lib/shared_skills.py::_effective_entry_for_render` | `(pc: dict) -> dict` | the single discovery-resolution seam shared by gate and writer; resolves `agents_dir`/`rules_dir`/`skills_dir` via `resolve_discovery_paths`, idempotent, returns `pc` unchanged for a non-mapping; this is the name T12 patches |
| IC-10 | `tests/test_provider_hooks_config.py::_DOCUMENTED_SHARED_PATHS` | `dict[str, set[str]]` | test-time constant; path **and** exact provider set asserted; stale-exemption guard |

No new public CLI flag. The only observable CLI change is one new finding label in
`--validate` output (scoped to rule-channel stems) and a non-zero exit when two co-owners
would write different bytes. The gate additionally consumes `ctx.variables` and
`ctx.active_set`, which `--validate` already builds; nothing new is loaded for them.

---

## Datenfluss (Data Flow)

**Writer path (sync, per active provider):**

```
project.yaml (provider-options.<P>.surface-profile)
  -> load_providers_config(root, config)          # profiles applied, discovery NOT
  -> per provider: apply_discovery_migration      # resolves + mutates ONLY this entry (:861-862)
  -> sync_embedded_rule_files(pc, variables)
       -> _merged_rule_vars                       # incl. tier bundle now (A2.2)
       -> render_skill_channel_bodies             # NEW pure step
            -> resolve_skills_targets             # resolves ALL entries itself (A1 rule 2)
            -> if skills_dir_is_shared: overlay GATE_NEUTRAL=true, GATE_* false
            -> substitute + strip conditionals
            -> build_skill_frontmatter            # final SKILL.md text
       -> write_skill_channel_text (per stem)     # NEW thin writer
       -> cleanup_stale_skill_channel_rules       # unchanged
       -> write_skill_channel_managed_index       # merge mode, universe-scoped
  -> .agents/skills/<stem>/SKILL.md              # byte-identical for shared providers
```

**Gate path (`--validate`):**

```
--validate
  -> load_providers_config(root, config)          # profile-applied → _shared_provider_config
  -> check_shared_skills_conflict(..., ctx.variables, ctx.active_set)
       -> resolve_skills_targets -> shared_skills_dirs
       -> per provider: _effective_entry_for_render(pc)   # discovery-resolved, writer-equal
       -> render_skill_channel_bodies             # same pure function, same vars bundle
       -> unrenderable claimant? -> ERROR
       -> compare intersection of stems byte-for-byte
       -> divergent stem? -> ERROR
  -> print_report -> exit code from Severity.ERROR
```

The gate passes **the same `build_variables` bundle the writer receives** (`ctx.variables`,
`scripts/lib/cli_commands.py:723`/`:756`), so project-scoped placeholders resolve identically on
both paths. `variables=None` is not a valid gate call.

No writes during the gate path. No caching between the paths; both call the same renderer, so
they cannot drift.

---

## Acceptance Criteria

Given/When/Then; each names its verification. `AC-1427-1..5` are the issue's ACs (analysis §7).

**AC-1427-1 — identical bodies for the shipped configuration, or a `--validate` conflict.**
Given a project with `ai-providers: [Codex, Gemini]` and
`provider-options.Gemini.surface-profile: antigravity`;
when `sync.py --init` runs;
then every **rule-channel** stem both providers write to `.agents/skills` has identical
`SKILL.md` bytes — for the shipped configuration and the provider-scoped keys enumerated in
§A2.3 — and when any future configuration (including a provider-scoped override) makes two
co-owners render different bytes to one path, `--validate` prints a `shared-skills-conflict`
ERROR naming path, stem (or claimant) and providers and exits non-zero.
*Scope:* rule-channel stems only (§C1.6); the read-time drift under the Gemini default profile
is out of A's reach and sequenced onto #1432 (Non-Goals, R11).
*Verified by:* T2 (real render), T1 (divergent pair), T13 (override case).

**AC-1427-2 — tests for Gemini+Codex and Antigravity.**
Given the repo's own registry;
when the suite runs;
then a test proves the Codex + Gemini(`antigravity`) pair writes byte-identical shared
rule-channel bodies, the sweep asserts the shared path and the exact provider set, and the gate
is green **because** the entry is discovery-resolved (T12).
*Verified by:* T2, T12, `test_provider_hooks_config.py::test_codex_cross_tool_skills_dir_is_a_documented_shared_path`.

**AC-1427-3 — sweep and Codex-exclusivity updated to the documented exception; nothing else
weakened.**
Given the resolved, profile-aware sweep;
when it runs over all nine providers and all profile variants;
then it fails on every collision outside the allowlist, on a provider-set mismatch, and on a
stale entry, while every other assertion in the file stays.
*Verified by:* rewritten sweep + `::test_documented_shared_paths_have_no_stale_entries` (T6).

**AC-1427-4 — `.agent-meta-managed` ownership documented.**
Given a shared skills directory;
when a maintainer reads the provider docs;
then the merge-mode ownership model, the supported model, **and the default-profile caveat**
are documented with file:line references.
*Verified by:* manual read of `docs/providers/multi-provider.md` (Stale-Tracking, `:523-555`)
and `docs/providers/codex.md` (`:57`, `:127`, `:237`); D1 points 1-7.

**AC-1427-5 — no new `if provider == ...`.**
Given the new and changed modules;
when `test_no_provider_name_dispatch_branches_in_lib` and
`test_no_provider_literal_usage_in_lib` (`tests/test_provider_agnostic_dispatch.py:276,363`)
run;
then they pass, and a code read confirms both new modules key only on resolved path equality
and rendered bytes.
*Verified by:* the two existing AST guards (unchanged).

**AC-1427-6 — gate and writer cannot drift (new, required by round 1).**
Given any provider;
when `render_skill_channel_bodies` is called and the writer then writes the same provider;
then the rendered dict equals the on-disk files byte for byte, and no body contains a literal
`{{` (the `variables` bundle was passed, not omitted).
*Verified by:* T14 (parity + placeholder-resolution test).

---

## Tests

| # | Test | Kind | Path used |
|---|---|---|---|
| T1 | two configured providers on one `skills_dir`, divergent bodies → exactly one `Finding(ERROR, "shared-skills-conflict")` | unit | synthetic registry + fixture rule dirs |
| T2 | Codex + Gemini(`antigravity`) → no finding; the two collision stems byte-identical | integration | real `sync.py --init` in `tmp_path` (`tests/test_gemini_profiles.py:190-207`, `tests/test_ac01_render_identity.py:1285`) |
| T3 | two providers on disjoint `skills_dir`s → no finding | unit | `shared_skills_dirs` returns `{}` |
| T4 | single configured provider → `skills_dir_is_shared` False | unit | `resolve_skills_targets(config={"ai-providers": ["Codex"]}, ...)` |
| T5 | stem rendered by only one provider of a shared group → not a finding | unit | synthetic source set |
| T6 | stale-exemption guard: allowlisted path no longer colliding, or colliding with a different provider set → failure | unit | `_DOCUMENTED_SHARED_PATHS` + synthetic owners map |
| T7 | no `skill-description` value in any preset contains a provider path literal (`config/rules-presets.yaml:134`); comment lines `:8`, `:100`, `:103` are not values | unit | load `config/rules-presets.yaml`, walk `presets.*.*['skill-description']` |
| T8 | `lifecycle-tasks` rule contains no `{{PENDING_TASKS_FILE}}` and no provider path literal | unit | `tests/test_rule_variables.py` (inverted `:38`) |
| T9 | `--validate` exits non-zero when the gate reports an ERROR | integration | CLI pattern (may assert the finding list if no deterministic divergent fixture exists) |
| T10 | **order independence, partially migrated:** feed a `provider_config` where ONE entry is already discovery-resolved and the other is not; assert `resolve_skills_targets` + the rendered bodies are identical to the fully-resolved input, and identical under reversed provider order. (Reversing an all-resolved dict alone is near-vacuous — the real hazard is the partially-migrated map `apply_discovery_migration` produces at `sync_pipeline.py:861-862`.) | unit | `resolve_skills_targets` + `render_skill_channel_bodies` on `{Codex: resolved, Gemini: raw}` vs `{Codex: resolved, Gemini: resolved}` |
| T11 | **residual guard:** no `channel: skill` stem in the shipped presets references `PIPELINE_DETAILS_DIR` or `ROUTING_DETAILS_PATH` | unit | `config/rules-presets.yaml` + rule-source grep |
| T12 | **discovery resolution (seam-targeted):** targets come from the REAL, unpatched resolution, so the pair stays shared; patch ONLY the render seam `_effective_entry_for_render` (IC-9) to identity → the renderer now sees Gemini's raw `.gemini/skills` while the target set still says `.agents/skills`, so the gate reports the `artifact-locations` stem. Two assertions: unpatched → zero findings (green *because* of the seam); patched seam only → that one finding. Patching `resolve_discovery_paths` itself is WRONG (it feeds `resolve_skills_targets` too, collapsing the target set to `{}` and making the finding unreachable). | unit | gate with `monkeypatch.setattr(shared_skills, "_effective_entry_for_render", lambda pc: pc)` |
| T13 | **override case:** a provider-scoped override (e.g. `subagent_permissions.provider-overrides`) on a shared dir → ERROR naming path, stem, providers | unit | synthetic registry |
| T14 | **parity + placeholder resolution:** gate render == writer files byte for byte, for every provider of a shared path, AND the rendered dict contains no literal `{{` (proves the `variables` bundle was passed — a `variables=None` regression would leave `{{A2A_MAX_DEPTH}}`/`{{A2A_T_SIZE_LIMIT}}` and fail this assertion). | integration | renderer output vs files after `sync.py --init`; plus `assert "{{" not in body` for every body |
| T15 | **regression:** with the A2.1 overlay removed (monkeypatched to a no-op), the gate reports `a2a-delegation-gates` for the shipped pair — proving the tier bundle + overlay are what make it green | unit | real registry, overlay patched |
| T16 | unrenderable claimant: a shared path whose claimant is a native-rules `channel: skill` provider → one ERROR, not a silent skip | unit | synthetic caps + registry |

T2/T14/T12 must use the real render path. T1/T3/T5/T13/T16 may use the pure helper, because a
synthetic divergent pair is not expressible through the shipped registry without editing data.
T9 may assert on the finding list if a deterministic divergent fixture is unavailable — state
which in the test docstring. T15 is the regression the review asked for: it fails if the tier
bundle or the overlay regresses. T12 grades the render seam (`_effective_entry_for_render`), not
`resolve_discovery_paths`; T14 grades the `variables` plumbing as well as byte parity.

New/changed test files: `tests/test_shared_skills_conflict.py` (new — T1-T6, T10-T16),
`tests/test_rule_variables.py` (T8), `tests/test_provider_hooks_config.py` (C2, T6), and
`tests/test_gemini_profiles.py` only if T9 needs the CLI exit-code path.

---

## Blast Radius

### Files that change (14)

| File | Change |
|---|---|
| `scripts/lib/shared_skills.py` | **new** — IC-1..IC-3 + IC-9 (`_effective_entry_for_render`), ~110 lines, stdlib only |
| `scripts/lib/rules.py` | tier bundle into `_merged_rule_vars` (§A2.2); A2.1 overlay; extract `render_skill_channel_bodies`; `sync_embedded_rule_files` becomes a thin writer (`:491-593`) |
| `scripts/lib/skill_channel.py` | add `write_skill_channel_text` (extracted from `:92-116`); existing function unchanged |
| `rules/1-generic/lifecycle-tasks.md` | `:3` neutral wording (A3.1) |
| `config/rules-presets.yaml` | `:134` neutral `skill-description` (A3.2) |
| `scripts/lib/consistency/shared_skills.py` | **new** — IC-7/IC-8 (~120 lines) |
| `scripts/lib/cli_commands.py` | `--validate` wiring incl. `ctx.variables` + `ctx.active_set` (C1.7) |
| `tests/test_provider_hooks_config.py` | resolved cross-product sweep, `_DOCUMENTED_SHARED_PATHS` (path + set), exception test rewrite, stale-exemption test (C2) |
| `tests/test_shared_skills_conflict.py` | **new** — T1-T6, T10-T16 |
| `tests/test_rule_variables.py` | `:38` inverted (T8) |
| `docs/providers/multi-provider.md` | AC-4 incl. default-profile caveat (D1) |
| `docs/providers/codex.md` | AC-4 cross-reference (D1) |
| `.meta-config/generated-file-hashes.json` | rebaseline of exactly 3 entries (below) |
| `tests/fixtures/ac01-baseline/hashes.json` | rebaseline of exactly 9 entries (below) |

### Files that must be re-verified, no edit expected (8)

The tier move (§A2.2) changes the output of every caller that passes `variables=None`/`{}` **if
that caller renders a GATE-dependent stem**. These files exercise `_merged_rule_vars` or the
rule writers directly; each is listed with the expected outcome and the reason no edit is
expected:

| File | Query | Why no edit is expected |
|---|---|---|
| `tests/test_orchestrator_topology_render_parity.py:67-111` | assertion-only | passes `provider_config={}` (an empty mapping, **not** `None`) → no fallback load; the entry (`pc={}`) carries no machine flags, so the tier is capability-only: Claude/Gemini → `advisory`, Opencode → `permission` (its `runtime_gate` cell, `provider-capabilities.yaml:226`). Assertions never read `GATE_*`. Recorded because tier resolution is registry-shape sensitive: a `pc`/`provider_config` shape mismatch silently yields a weaker tier than `hook` (R15) |
| `tests/test_a2a_instance_wording.py:154-161` | assertion-only | asserts `ORCH_MAX_INSTANCES` / `ORCH_TOPOLOGY_EXPLICIT` keys only; the new gate keys are unasserted |
| `tests/test_orchestrator_topology_global_flags.py:103-126` | assertion-only | asserts topology keys + a conditional-strip probe; `:126` stays true (a missing `variables` still resolves every topology flag to its fail-closed value) |
| `tests/test_repo_containment_resolve.py:261` | assertion-only | asserts `REPO_CONTAINMENT_ENABLED` only |
| `tests/test_rules_skill_channel.py` | tier unchanged | renders `sync-interface`, which has no GATE placeholder; asserts frontmatter |
| `tests/test_embed_rules_channel.py` | tier unchanged | asserts file existence / frontmatter / managed index; `use-orchestrator` appears only in a "must NOT be a skill" assertion (`:116-117`) |
| `tests/test_compact_rule_channels.py` | tier unchanged | asserts `branch-guard`-class markers and reachability (`check_rule_unreachable`, size-independent) |
| `tests/test_continue_rule_frontmatter.py` | tier unchanged | asserts rule frontmatter (`alwaysApply` / `description`), not gate sections |

"tier unchanged" = the rendered content has no GATE-dependent section, so a real tier value
cannot change the output. "assertion-only" = the file does render GATE-bearing content, but its
assertions never look at it; a failure there would mean a byte change beyond the added keys.

Additional verification duty (same class, found while re-deriving the set — the reviewer's list
is not exhaustive): `tests/test_runtime_gate_wiring.py:182` (`test_tier_vars_reach_rule_render`)
asserts that the **caller** bundle reaches the rule seam. It still passes (the pipeline is
unchanged), but its premise — that the rules seam depends on the caller bundle — is now
weakened by §A2.2. Repurpose it as (or alongside) T14, or add a comment pointing at the new
invariant. No behaviour assertion changes.

Further callers of the two writers, checked and needing **no** edit (they pass `variables` or
assert no gate content): `tests/test_platform_hacs_preset.py:1167-1299`,
`tests/test_managed_index_alignment.py:54`, `tests/test_rules_required_suffix.py:59-99`,
`tests/test_context_compact_mode.py:816-880`, `tests/test_embed_rules_channel.py:353`. Verified
by grepping each for `ENFORCEMENT_TIER` / `GATE_` / `Runtime-Enforcement` — no match.

**If any of these fails**, it is evidence that §A2.2 is *not* byte-identical for that path.
Stop and report — do not adjust the test to match.

### Rebaseline — 12 hash keys total

- **This repo**, `.meta-config/generated-file-hashes.json` — exactly **3** entries, because the
  project runs `rules-preset: lazy` (`.meta-config/project.yaml:17`) and `lifecycle-tasks` is
  `channel: skill` (`config/rules-presets.yaml:132-134`): `:11`
  (`.claude/skills/lifecycle-tasks/SKILL.md`), `:170` (`.gemini/...`), `:318`
  (`.opencode/...`). No `a2a-delegation-gates` entry changes here: this repo has no shared
  target (`.meta-config/project.yaml:6-9` lists Claude, Opencode, Gemini; no `surface-profile`,
  no Codex).
- **`tests/fixtures/ac01-baseline/hashes.json`** — exactly **9** entries. The AC-01 matrix
  resolves to the **default** preset (`tests/test_ac01_render_identity.py:1292-1309`; `--init`
  may materialize `rules-preset: default` via `fill_defaults(..., materialize_presets=...)`,
  `scripts/lib/sync_pipeline.py:189-190`), so `lifecycle-tasks` is **embedded**:
  `:156` (`Claude/.claude/rules/lifecycle-tasks.md`), `:408`
  (`Continue/.continue/rules/lifecycle-tasks.md`), `:524`
  (`Copilot/.github/instructions/lifecycle-tasks.instructions.md`), and six `AGENTS.md`
  entries — `:282` Codex, `:743` Gemini, `:843` KimiCode, `:968` Mammouth, `:1096` Opencode,
  `:1224` ZCode.
  - **Not** the nine per-provider `<P>/.meta-config/generated-file-hashes.json` entries: the
    AC-01 hasher replaces a derived-hash file's values with
    `sorted(doc["hashes"])` — key names only (`tests/test_ac01_render_identity.py:1324-1327`)
    — and no key is added or removed, so those nine hashes cannot change.
  - The A3.2 description change reaches Continue's native rule frontmatter through
    `resolve_skill_description` (`scripts/lib/rules.py:765-768`) and Copilot's through
    `:774-781`; both files are already in the set above.
  - No `skills/` key exists in the fixture (verified), so the A2.1 overlay has no target there
    and `a2a-delegation-gates` keeps its per-provider tier in the embedded form. Do **not**
    expect an `a2a` hash change in the AC-01 baseline.
  - Run `scripts/rebaseline.py` (`docs/howto/rebaseline.md`) and compare; the measured diff
    must be exactly these 9 keys. A diff beyond the set means an unintended render change —
    stop and investigate, never widen the baseline.

### Context hashes

`.meta-config/context-hashes.json` **exists** in this checkout (2 keys: `CLAUDE.md`,
`AGENTS.md`) and is **not touched**: under the `lazy` preset `lifecycle-tasks` is not embedded
in either managed block, so neither key's content changes; the A2.1 overlay never reaches the
context render (`_merged_rule_vars` has no `context.py` caller). The `compact` and `slimming`
goldens are not touched either — no golden carries the `Lifecycle-Tasks` body (verified).

---

## Rollback

Single-PR change set, no data migration, no schema change:

1. Revert the commit set — the gate disappears from `--validate`, `render_skill_channel_bodies`
   collapses back into `sync_embedded_rule_files`, the tier bundle returns to the caller
   contract, and both hash baselines revert with the code.
2. **Do not** try to fix a regression by reverting only one half of the pair (overlay without
   the tier bundle, or vice versa). Reverting the A2.1 overlay while keeping §A2.2 is safe and
   *visible*: the gate then reports `a2a-delegation-gates` for the shipped pair (that is
   exactly T15), which is the intended fail-closed behaviour. Reverting §A2.2 while keeping the
   overlay is **not** safe: the gate would render the literal `{{ENFORCEMENT_TIER}}` for both
   providers and go green while the writer still writes `advisory` vs `hook` — the false
   negative round 1 found. Revert both or neither.
3. Consumer projects: revert the submodule pointer; the next sync rewrites the two skill bodies
   back to their provider-scoped form (drift reported once by `--check`).

No rollback requires touching `.agent-meta-managed` by hand; the merge-mode index is
self-healing on the next sync.

---

## Risks

| # | Risk | Mitigation / note |
|---|---|---|
| R1 | A2.1 neutralises the tier; a **provider-scoped override** in another family (`subagent_permissions.provider-overrides`, repo-containment overrides, per-provider orchestrator settings) can still make two co-owners differ. | §A2.3 enumerates every key; T2 proves the shipped pair, T13 proves the override case; the gate fails closed. Do **not** allowlist the stem. |
| R2 | Gate scope is rule-channel stems only; `mcp-<server>` / `tool-<name>` bodies are not compared (§C1.6), and `sync_rules`' native `channel: skill` branch is not routed through the renderer (§C1.2). | Documented boundary; those writers already resolve the shared `skills_dir` (`scripts/lib/external_tools.py:88`, `:261-263`), and a native-channel claimant on a shared path produces an ERROR instead of a silent skip (T16). |
| R3 | `--validate` cost grows by a full rule render per provider, plus one registry load per `_merged_rule_vars` call when `provider_config` is not passed. | Measure and state both in the PR; nine providers × ~23 stems is expected well under 1 s. |
| R4 | A provider *defined* but not in the project's `ai-providers` list must not count as a writer, or a Codex-only project's `a2a` body would flip. | A1 rule 1 (`resolve_providers`), T4, precedent `scripts/lib/external_tools_drift.py:333-342`. |
| R5 | **Migration:** an existing Codex + Gemini(`antigravity`) consumer sees two rewritten skill bodies on the next sync (plus one `--check` drift report). | Expected, one-time. Nothing is lost: the tier is stated in the provider's own rules/adapter channel (`scripts/lib/context.py:2886-2902` precedent) and the pending-tasks path stays in the provider's context file (`:2906`). Release note required. |
| R6 | The stale-exemption guard will fail a future change that unshares `.agents/skills` or adds a claimant. | Intentional: the allowlist is a claim that must be re-argued. |
| R7 | Renaming `CHECK_SHARED_SKILLS` later breaks CI greps. | Part of IC-7; rename needs a deprecation window. |
| R8 | ERROR on introduction could break existing consumers. | It cannot fire on a stale on-disk tree (the gate renders, ADR-4) and the shipped pair is byte-identical (T2). It **can** fire on a provider-scoped override — see R12. |
| R9 | `config/provider-capabilities.yaml:355` still omits the `.agents/skills` alias, so `context.unread-channel` (`scripts/lib/consistency/context_budget.py:145-152`) models the read surface incompletely. | Explicit non-goal (analysis §4.4); follow-up ticket. |
| R10 | Context budget ceilings (`tests/test_context_budgets.py`) shift by a few dozen bytes. | Tolerance 4,096 B (`:374-382`); verify, do not re-pin unless measured above. |
| R11 | **Residual gap:** read-time drift under the Gemini *default* profile persists (analysis §3.3 mode 1). | Sequenced onto #1432 (Goal 5). If #1432 is dropped, this needs its own ticket. Documented in D1 point 6. |
| R12 | **Upgrade failure for overrides:** a consumer with a provider-scoped override on a shared skills directory upgrades from "silently wrong" to "`--validate` ERROR". | Intended (§C1.4). Release note must name the three override families and the two remedies (drop the override, or stop sharing the directory). Detection is render-only, so nothing breaks at sync time. |
| R13 | The tier move changes output for `variables=None` test callers, which could hide a real regression behind test churn. | The 8-file verification table names each expectation and its reason; a failure there is treated as evidence against byte-identity, not as a test to update. |
| R14 | `PIPELINE_DETAILS_DIR` / `ROUTING_DETAILS_PATH` remain caller-supplied (bounded residual, §A2.3). | T11 asserts no `channel: skill` stem in the shipped presets uses them; a future preset routing `use-orchestrator` to the skill channel must move them. |
| R15 | The gate never compares tiers directly; tier correctness rests entirely on §A2.2's single seam. A `pc`/`provider_config` shape mismatch (e.g. an empty mapping vs `None`) silently yields a weaker tier than `hook`, and the gate would then compare two identical-but-wrong bodies. | Mitigated by T15 (overlay-removal regression) and by the blast-radius note on registry-shape sensitivity; the invariant is "the gate must reuse the writer's tier source", not "the gate re-checks the tier". |
| R16 | `--validate` now loads the provider registry **twice** in one process: the profile-less `_provider_config` (`scripts/lib/cli_commands.py:1894`) and the new profile-applied `_shared_provider_config` (§C1.7). | Harmless (both read-only, cheap). The risk is a future reader picking the wrong one, so §C1.7 fixes the two names explicitly. |

---

## Sequencing vs Adjacent Issues

| Issue | Shared surface | Constraint |
|---|---|---|
| **#1432** (Gemini default-profile flip) | Same `surface-profiles` block; the flip makes the write collision the **default** and closes the read-time gap | **#1427 lands first** (binding, analysis §9). |
| **#1430** (`gemini-cli` hook target) | Same block (`config/ai-providers.yaml:217-300`), same test file (`tests/test_gemini_profiles.py`), same `--validate` wiring area | Independent semantics; mechanical rebase conflict only. Either order; combine if scheduled together. |
| **#1429 / #1464** (frontmatter allowlists, OpenCode V2 shape) | `config/ai-providers.yaml` + `--validate` checks; **no** skills-path overlap | No ordering constraint. If both land in one window, run #1464's rebaseline **after** A's body change. |
| **#1461** (doctor skipped detectors / manager handover) | None functional | No constraint. |
| **#1419** (opt-in harness mechanics) | Capability-flag pattern only | None. |

Adjacent, deliberately **not** decided here (analysis §9): Copilot declares `.agents/skills` in
`skills_discovery_dirs` (`config/provider-capabilities.yaml:495`), i.e. a third *reader*.
Documented read-sharing; separate ticket decides whether it is supported or flagged.

---

## Offene Fragen (Open Questions — resolved)

| Q | Question | Decision | Reason |
|---|---|---|---|
| Q1 | Byte-identical body enough for `lifecycle-tasks`, or is the concrete path load-bearing? | **A3** — neutral wording, no join | The path stays in the provider's context file (`scripts/lib/context.py:2906`) and native channel; a join would put `.codex/pending-tasks.md` into a Gemini session. |
| Q2 | Does `antigravity` need its own skill *set*? | **One documented writer/reader model** (ADR-3) | Vendor-mandated directory; merge-mode ownership already covers it; a per-provider set needs a subdirectory the Agent-Skills layout cannot carry (analysis §6.4). |
| Q3 | `ERROR` or `WARNING` on first introduction? | **ERROR**, no exemption key (§C1.4) | The shipped pair is byte-identical; a real divergence is broken by definition. Override users get a documented upgrade path (R12). |
| Q4 (new) | How does the gate obtain the provider-scoped tier and the topology ActiveSet? | **Tier inside `_merged_rule_vars`; `active_set` passed from `ctx.active_set`** | Round 1 BLOCKING 1: without both, the gate is blind to exactly the bug class. |

Residual open point for the implementer (verification, not design): the exact cross-product
collision set under `_COLLISION_PATH_KEYS` after C2.1 — compute it, then allowlist only what
genuinely collides (C2.3).

---

## Self-Review

| AC | Covered by | Test / evidence |
|---|---|---|
| AC-1427-1 | A1, A2.1-A2.4, A3, C1 | T2, T1, T13; scoped wording |
| AC-1427-2 | C1/T2, C2, T12 | T2, T12, C2.4 |
| AC-1427-3 | C2.1-C2.4 | rewritten sweep, T6; other assertions named |
| AC-1427-4 | ADR-3, D1 (1-7) | `multi-provider.md:523-555`, `codex.md:57/127/237` |
| AC-1427-5 | A1, C1, C2 | `test_provider_agnostic_dispatch.py:276,363` unchanged |
| AC-1427-6 | §C1.2 single renderer, §A2.2 | T14 parity |

Completeness checks:

- Every interface is fully typed; no unresolved type, no placeholder, no undecided field.
- Every AC is testable and names an observable result (byte equality, one finding per
  `(path, stem)` or `(path, provider)`, exit code, specific assertions).
- Every claim points at a file:line in this worktree or at a numbered analysis section. Line
  numbers that differ from the analysis were re-verified: `_merged_rule_vars` starts at
  `scripts/lib/rules.py:239` (analysis said 240; body ends `:358`); `_collect_sweep_paths` is
  `:148-165` (unchanged); the tool-injection resolution is `external_tools.py:88`/`:261-263`
  (analysis cited `:149`, the compact injection pointer).
- `{{PENDING_TASKS_FILE}}` consequence is stated with the one test that asserted it
  (`tests/test_rule_variables.py:38`) and its three remaining consumers
  (`scripts/lib/context.py:2906`, `:3697`, `scripts/lib/agent_sync.py:738`) plus registration
  (`scripts/lib/consistency/placeholders.py:42`).
- Deviations from the analysis are explicit and reasoned: no exemption key (§C1.4), no
  sync-time WARNING (§C1.5), rule-channel gate scope (§C1.6), native-channel residual
  (§C1.2), sequenced read-time gap (Non-Goals, R11), `PIPELINE_DETAILS_DIR` residual (§A2.3).
- Round-1 review items are all reflected in the body (not in an appendix): the tier bundle
  (§A2.2), the real `active_set` (§C1.3), the discovery-resolved entry (§A1 rule 2, §C1.3,
  IC-5), the narrowed single-source claim (§C1.2), the key inventory (§A2.3), the ordering
  invariant (§A1 rule 2), the path+set allowlist (§C2.2), the override migration case (§C1.4,
  R12), the rule-channel scope (AC-1, §C1.6), the D1 caveat (D1 point 6), and the corrected
  rebaseline (Blast Radius). `## Review Response (Round 1)` records each one; the one item I
  did not apply as stated is L12, where the evidence contradicts the finding.
- Round-2 items are likewise in the body: the gate's `variables` parameter and source
  (§C1.3, IC-8, data-flow, §C1.7 wiring, T14), the seam-targeted T12, the corrected blast-radius
  row for `provider_config={}`, the partially-migrated T10, and the two new residual rows
  R15/R16. `## Review Response (Round 2)` records each one.
- No provider-name literal appears in any specified code; the only test-time provider sets are
  the documented exception constants (C2.4), which is the point of AC-3.
- Non-goals are exhaustive: no `provider_variables` change, no Option B, no directory split, no
  namespace subdir, no sync warning, no exemption key, no `skills_discovery_dirs` change, no
  `artifact-locations` cleanup, no `sync_rules` rerouting.
- Rebaseline is stated as 12 keys total with the per-key derivation, and the derived-hashes
  normalisation is cited so the nine per-provider ledgers are excluded with evidence.
- The two items that cannot be measured in a read-only track (exact collision set after C2.1,
  exact rebaseline diff) are stated as verification duties with a predicted value.
- No empty `Interfaces:` field, no bare ellipsis line, no placeholder token that trips
  `spec_plan_no_placeholder` (`scripts/lib/consistency/spec_plan.py:94-103`).
- The approval marker is `Status: Entwurf`; no line matches the pattern
  `Status:` followed by `APPROVED` (the only mentions of that word are inside
  `## Review Response (Round 1)` prose, not in a status line), so `_APPROVED_RE`
  (`scripts/lib/consistency/spec_plan.py:91-93`) cannot match before the parent approves.

### Residual risks I could not eliminate by construction

- `_merged_rule_vars`' fallback registry load (`load_providers_config(agent_meta_root, config)`)
  runs once per call when `provider_config` is `None`; both production callers pass the registry,
  so the cost only lands on test and helper callers (R3). An empty mapping does **not** trigger
  it (IC-4).
- The gate never compares tiers directly; a shape mismatch between `pc` and `provider_config`
  degrades the tier silently instead of failing (R15).
- `--validate` holds two provider registries at once (`_provider_config` profile-less,
  `_shared_provider_config` profile-applied); the contract is the naming in §C1.7 (R16).
- The A2.1 overlay forces `GATE_*` for **any** shared target, including a hypothetical future
  pair whose bodies differ only in a gate-unrelated key — the gate catches that as an ERROR, not
  as a silent pass (§A2.3, T13).
- A native-rules provider that later shares a skills directory produces an ERROR rather than a
  comparison (§C1.2, T16). That is deliberate: an uncomparable claimant is a design gap, not an
  equality.

---

## Review Response (Round 1)

| # | Finding | Applied | Evidence / note |
|---|---|---|---|
| B1.1 | Move `effective_runtime_gate_tier` + `runtime_gate_vars` into `_merged_rule_vars` | Yes | §A2.2 with justifications (a)-(f); IC-4 |
| B1.2 | `active_set` real parameter; exact call site | Yes | IC-5, IC-8; §C1.7 uses `ctx.active_set` (`cli_commands.py:760`, handler `:1782-1795`) |
| B1.3 | Parity test + overlay-removal regression | Yes | T14, T15; AC-1427-6 |
| B1.4 | Blast radius lists `variables=None` callers, measured | Yes | 8-file verification table with an "assertion-only / tier unchanged" column, plus `test_runtime_gate_wiring.py:182` and a further five callers checked (no GATE assertion). Each row names the query it was checked against; no edit expected, and a failure is treated as evidence, not churn (R13) |
| B1.5 | `PIPELINE_DETAILS_DIR` / `ROUTING_DETAILS_PATH` residual | Yes | §A2.3 row + bounded residual; T11 guard |
| B2 | Gate must render the discovery-resolved entry | Yes | §C1.3 normative paragraph, §A1 rule 2, data-flow gate path, T12 (gate green *because of* resolution + patched-resolver failure mode) |
| H3 | "one source for writer and gate" false | Yes | §C1.2 narrowed to `sync_embedded_rule_files`; residual stated; unrenderable-claimant ERROR (T16) instead of silent skip; R2 |
| H4 | A's neutralisation one-dimensional; R1 named wrong keys | Yes | §A2.3 full key table (`ORCH_*` marked equal via `provider-capabilities.yaml:359-362`/`:661-664`); Goal 1 and AC-1 rescoped; §C1.4 unsupported-override rule; T13 |
| M5 | Ordering invariant normative + order test | Yes | §A1 rule 2 ("must resolve every entry itself, never trust the caller's migrated entry") with the `:861-862` evidence; T10 |
| M6 | Allowlist needs provider-set dimension | Yes | §C2.2 asserts path **and** exact set (three failure directions) + rationale; stale guard kept |
| M7 | "No migration breakage" incomplete | Yes | §C1.4 upgrade paragraph, R12, release-note requirement in R5/R12 |
| M8 | AC-1 / C1.6 over-promise for `mcp-*` / `tool-*` | Yes | AC-1 and §C1.6 scoped to rule-channel stems; finding text and D1 point 7 say so |
| M9 | D1 false general claim | Yes | D1 point 6 states the default-profile caveat; ADR-3 scoped to `antigravity` |
| L10 | Root cause says `_merged_rule_vars` injects `ENFORCEMENT_TIER` | Yes | Root-cause paragraph rewritten: it does **not**; the bundle arrives via `sync_pipeline.py:1639-1640` → `:1716-1719` |
| L11 | Approval marker must be `Status: Entwurf` | Yes | Header line 3 is `> Status: Entwurf`; `_APPROVED_RE` (`spec_plan.py:91-93`) only accepts `APPROVED`, which appears nowhere as a status line |
| L12 | `context-hashes.json` claim vacuous | **Partly — disagreement on the evidence** | The file **does** exist here (2 keys: `CLAUDE.md`, `AGENTS.md`) — verified by reading `.meta-config/context-hashes.json:1-7`. The substance holds and is restated with the real reason (not embedded under `lazy`), not as "does not exist" |
| RB | Rebaseline over-count by 9; total 12 keys | Yes | Blast Radius "Rebaseline — 12 hash keys total"; derived-hash normalisation cited (`test_ac01_render_identity.py:1324-1327`); A3.2→Continue frontmatter noted (`rules.py:765-768`) |

### Round 2

| # | Finding | Applied | Evidence / note |
|---|---|---|---|
| 2.1 [HIGH] | Gate's `variables` source unnamed → T14 unsatisfiable and future `--validate` abort | Yes | `variables: dict \| None` added to C1.3 signature and IC-8; source stated as `ctx.variables` (the `build_variables` bundle, `cli_commands.py:723`/`:756`), wired in §C1.7 and the data-flow gate path; `None` explicitly not permitted, with the two failure modes named (`a2a-delegation-gates.md:43,45,47,51,60`; `config.py:2904-2916`; `variables.py:175`, `:262-263`, VERSION `2.0.0-beta.10`); IC-8 never-raises contract split (input defects vs render-layer `SyncError`, fail-loud like `UnknownSurfaceProfile`); T14 + AC-1427-6 now assert no literal `{{` |
| 2.2 [MEDIUM] | T12's patched failure mode cannot fire (identity also collapses `resolve_skills_targets`) | Yes | New single seam `_effective_entry_for_render(pc)` (IC-9) is the only discovery-resolution site; §A1 rule 2, §C1.2 and §C1.3 name it; T12 patches that helper only, targets stay unpatched, and the row states explicitly that patching `resolve_discovery_paths` is wrong and why |
| 2.3 [LOW] | Blast-radius row 1 wrongly said the tier comes from a fallback load | Yes | Row rewritten: "`provider_config={}` → capability-only tier; assertions never read `GATE_*`", plus the registry-shape-sensitivity note (now also R15) |
| 2.4 [LOW] | T10 (reversed dict order) did not exercise the partially-migrated hazard | Yes | T10 feeds `{Codex: resolved, Gemini: raw}` vs `{Codex: resolved, Gemini: resolved}` and asserts identical targets and bodies, plus the reversed-order case |
| 2.5 [LOW] | Residual-risk additions (tier seam, double registry load) | Yes | R15 (tier correctness rests on the §A2.2 seam; a shape mismatch silently yields a *weaker* tier than `hook`), R16 (double registry load; `_provider_config` vs `_shared_provider_config` named in §C1.7), plus the two matching bullets in "Residual risks I could not eliminate by construction" |

---

## Trace-Anker

spec-id: SPEC-shared-skills-1427
