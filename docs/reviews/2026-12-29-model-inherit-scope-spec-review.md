# Concept Review: model-inherit-main-chat Scope (orchestrator-only)

- **Date:** 2026-12-29
- **Reviewer role:** concept-reviewer
- **Scope:** Review DRAFT spec (primary) + short sanity check of DRAFT plan. No code changes.
- **Reviewed artifacts:**
  - `docs/specs/2026-12-29-model-inherit-scope-spec.md` (Status: DRAFT, 2026-12-29)
  - `docs/plans/2026-12-29-model-inherit-scope-plan.md` (Status: DRAFT, blocked on Spec APPROVED)
- **Context anchors checked (read-only):** `scripts/lib/model_resolution.py:1182-1189`, `scripts/lib/config.py:2752-2834,3562-3588,3734-3812`, `scripts/lib/variables.py:707-792`, `scripts/lib/consistency/model_routing.py:1070-1082`, `scripts/admin-server.py:155,7336-7427,8556-8603`, `docs/ui/admin-ui.html:10591-10608,10644-10680` (region), `config/project-config.schema.json:375-382`, `templates/configs/project.yaml.example:405`, `howto/configs/project.yaml.example:454`, `docs/guides/project.yaml.example:78-93`, `tests/test_model_inherit.py`.

## Scope

Review dimensions (7): Completeness, Logic gaps, Unchecked assumptions, Missing alternatives, Risks, Feasibility, Consistency. Threat-model 4 questions: not applicable as primary driver (internal config/CLI feature, not public/customer-facing surface); security impact noted only where config validation/conflict can cause wrong model routing.

## Findings by severity

### Major

1. **[CONCEPT-02 / CONCEPT-06] Normalization + role-scope semantics are underspecified; current truthy checks would misimplement the target case.**
   - **Evidence:** Spec §5.2/AC-2 defines `false->off`, `true->all`, but §5.1/AC-6/AC-7 require role-aware behavior for `orchestrator`. Current code treats any truthy provider entry as "inherit ALL roles": resolver returns `""` for every role (`scripts/lib/model_resolution.py:1182-1189`); config conflict check uses `inherit_active = isinstance(inherit, dict) and bool(inherit.get(provider))` and errors on `orchestrator-decides` when truthy (`scripts/lib/config.py:3790-3811`); `_static_local_token_path` returns `None` on any truthy inherit (`scripts/lib/config.py:3585-3587`); `_has_static_local_assignment` returns `False` on any truthy inherit (`scripts/lib/variables.py:734-736`); consistency inherit-shadow fires on any truthy inherit (`scripts/lib/consistency/model_routing.py:1070-1082`).
   - **Impact:** A naive implementation that only "accepts string" without scope-aware predicates would either keep breaking the target `orchestrator + orchestrator-decides` case (AC-4 fail) or silently make `"orchestrator"` behave like `"all"` (AC-6/AC-7/R1 regression).
   - **Improvement:** Define one canonical normalization/helper API (location, return type: `off|all|orchestrator`, invalid handling) and require all decision sites to use scope predicates (`is_all`, `is_orchestrator_scope_for_role(role)`) instead of truthiness. Spec/plan should list all affected sites including `config.py:_static_local_token_path` and admin guard/handler validation.

2. **[CONCEPT-01 / CONCEPT-03] Conflict matrix is incomplete for `model-override-all` and local-worker interactions.**
   - **Evidence:** Spec §5.3 defines only inherit × routing. Existing system enforces mutual exclusivity inherit vs `model-override-all` per provider (`config.project-config.schema.json:377`, `scripts/lib/config.py:2762-2831`, `scripts/admin-server.py:7390-7405,8556-8603`, `tests/test_model_inherit.py`). F4 asks about `local-workers + orchestrator` but §5.3/ACs give no decision. §5.3 note excludes `orchestrator-iteration` but no AC/test requires it.
   - **Impact:** Implementation can drift: is `orchestrator` scope mutually exclusive with `model-override-all`? (should be: override-all would override orchestrator, contradicting inherit). Is `off` the only non-conflicting value? Also unresolved F4 leaves resolver/validation behavior ambiguous for local-worker paths.
   - **Improvement:** Extend matrix/notes to cover: `override-all` × inherit-scope (`off` OK/no conflict by existing rule; `all` conflict as today; `orchestrator` conflict, explicitly). Add AC for `orchestrator-iteration` not inheriting under scope `orchestrator`. Resolve F4 with explicit expected behavior and test.

3. **[CONCEPT-01 / CONCEPT-05] Admin API contract change is under-specified (BC risk).**
   - **Evidence:** Current endpoint `/api/model-inherit` accepts `{provider, enabled: bool}` and rejects non-bool (`scripts/admin-server.py:7366-7368`); stores `True`/deletes key (`7406-7417`); returns `inherit_main_chat` dict (`7423`). UI posts bool and assumes boolean state (`docs/ui/admin-ui.html:10605-10608`, toggle flow around 10649+). Spec AC-10 says "accepts/writes/returns the scoped value (and BC inputs)" and F1 asks persistence form, but no request/response schema is defined.
   - **Impact:** Breaking existing UI/client payloads or creating ambiguous mixed-form state. F1 decision also affects whether old bool-reading clients remain compatible.
   - **Improvement:** Specify API contract: accept BC `{enabled: bool}` and new `{value: "off"|"all"|"orchestrator"}` (or one canonical field with both accepted); define response shape; define delete/`off` semantics; define normalization of legacy stored bools on read. Add AC for BC payload.

4. **[CONCEPT-02 / CONCEPT-06] Consistency-check semantics for `inherit-shadow` are ambiguous under orchestrator scope.**
   - **Evidence:** Spec AC-12 says "no false positive for orchestrator+decides; still flags all+decides". Current check `model-collector.inherit-shadow` warns whenever inherit is active and collector lists are configured (`scripts/lib/consistency/model_routing.py:1070-1082`), with message "model-inherit-main-chat is active..." implying all roles. For scope `orchestrator`, collectors remain effective for workers, so shadow warning as currently phrased is a false positive.
   - **Impact:** Either noisy false positives (violates AC-12 intent) or missed real shadow for `all` scope if weakened incorrectly.
   - **Improvement:** Define shadow condition as "inherit scope is `all` (effective for all roles)" and adjust message to mention scope. Add explicit test for `orchestrator` scope + configured collectors (no shadow) and `all` scope + configured collectors (shadow).

### Minor

5. **[CONCEPT-01] Plan misses concrete touched sites/consumers.**
   - **Evidence:** Plan MI-01..MI-07 lists primary files but omits `scripts/lib/config.py:_static_local_token_path` (mirror of inherit precedence), `scripts/admin-server.py:_guard_model_block_write` bool enforcement (`8581-8592`) and `MODEL_EXCLUSIVE_BLOCKS` semantics, and `docs/guides/project.yaml.example` (grep hit). MI-03 mentions only `variables.py` but config has a parallel static-local path used by validation.
   - **Impact:** Easy to ship partial migration with one path still treating `"orchestrator"` as "all inherit".
   - **Improvement:** Add these files/functions to MI-01/MI-03/MI-05/MI-07 checklists and add a "grep for truthy `model-inherit-main-chat`" acceptance step (matches R1 mitigation).

6. **[CONCEPT-06] Test plan lacks explicit regression/edge cases.**
   - **Evidence:** AC-14 is broad; plan MI-07 names categories but not cases. Missing explicit cases: invalid string (`"ORCHESTRATOR"`, `"main"`, typo) rejected; unknown role names unaffected; `orchestrator-iteration` not inherited; override-all + orchestrator-scope rejected; legacy bool config file passes schema+validation unchanged; admin BC payload with `enabled`; admin 3-state payload; `inherit-shadow` no-warning for orchestrator scope.
   - **Impact:** Regressions in config validation or admin API likely to slip.
   - **Improvement:** Add named test cases per AC and per F-decision; include schema-validation tests (jsonschema) and admin-server handler tests.

7. **[CONCEPT-07] Schema/description/documentation consistency not fully enumerated.**
   - **Evidence:** `config/project-config.schema.json:375-382` describes bool-only/`true` semantics and mutual exclusivity text; templates/guides show commented bool (`templates/configs/project.yaml.example:405`, `howto/configs/project.yaml.example:454`, `docs/guides/project.yaml.example:78-93`). Spec IC-1/IC-9 mentions update but not the exact BC wording and migration examples.
   - **Impact:** Users/admin UI/docs can disagree on accepted values and persistence form.
   - **Improvement:** In MI-04/MI-01 specify canonical example snippets for both legacy bool and new enum, and state whether bool remains accepted in schema forever.

### Info

8. **[CONCEPT-07] Direction is clear and bounded.**
   - **Evidence:** Spec §1-§5 clearly states target case (`orchestrator` + `orchestrator-decides` VALID) and preserves existing conflict (`all/true` + decides ERROR). BC mapping is simple. Non-goals are explicit (§3).
   - **Improvement:** Keep this matrix as the single source of truth in code (shared helper) to prevent drift (R2).

## Short plan sanity check

- **Aligned:** MI-01 as foundation before MI-02/03/05/07 is correct (normalization/matrix is a dependency). MI-06 after API semantics and MI-04 after stable semantics is reasonable. Plan respects "no implementation before approval" and open questions gate (§0).
- **Gaps / misalignment:**
  - MI-01 says "schema accept bool + enum" but does not include admin `_guard_model_block_write` bool-only rejection (`scripts/admin-server.py:8581-8592`) or the handler's `enabled must be true or false` contract (`7366-7368`) — these will block AC-1/AC-10 unless changed.
  - MI-03 omits `scripts/lib/config.py:_static_local_token_path` (same truthy-inherit assumption as variables; used by config validation path).
  - MI-05 does not define BC request/response shape for existing UI (`{provider, enabled}`) vs new 3-state value; this is required for AC-10/AC-11 and F1.
  - MI-07 names consistency "inherit-shadow" but not the needed scope condition change (shadow should apply to `all`, not `orchestrator`-only) to satisfy AC-12 intent without false positives.
  - No explicit task for "grep/audit all truthy checks of model-inherit-main-chat" (R1 mitigation) and for updating tests that currently assert bool-only validation (`tests/test_model_inherit.py`, schema tests if any).
  - MI-04 file list misses `docs/guides/project.yaml.example` (contains model-inherit-main-chat).

## Recommendation

**REVISE** (then APPROVE WITH CHANGES possible in one pass).

**Why:** The core direction is correct and bounded, but the spec/plan are not yet implementation-safe. The main blockers are unresolved scope-normalization semantics across all truthy check sites (would break AC-4/AC-7 or regress to "all"), incomplete conflict/mutual-exclusivity definition (override-all + F4 + orchestrator-iteration), and under-specified admin API BC contract. These are spec/plan fixes, not code work.

## Remaining approval questions (must be answered by user)

- **F1 (persistence form / API contract):** For new writes, persist enum string (`"off"|"all"|"orchestrator"`) or keep bool for off/all? Also: should `/api/model-inherit` keep accepting legacy `{enabled: bool}` for BC, and what is the canonical new request/response shape?
- **F2 (naming/aliases):** Accept aliases like `"main"` / `"orchestrator-only"`? (Recommendation: no, canonical `off|all|orchestrator` only.)
- **F3 (static usefulness):** Is scope `orchestrator` meaningful/valid with `model-routing: static`? (Spec proposes yes; confirm.)
- **F4 (local-workers combo):** Is `local-workers` + scope `orchestrator` valid? If yes, define precedence/expected behavior per role (orchestrator inherits main chat; workers follow local-workers/static/decides rules as applicable). Also confirm whether `model-override-all` remains mutually exclusive with `orchestrator` scope.
- **F5 (UI form, relevant):** 3-option dropdown/segmented/radio — confirm preferred control and label text. (Dropdown is consistent with existing admin-ui; needs BC display for legacy bool configs.)

## Verdict

**CHANGES_REQUESTED** — viable direction, but resolve F1-F4/F5 decisions and tighten spec/plan on normalization, conflict matrix, API contract, and affected code sites before approval/implementation.
