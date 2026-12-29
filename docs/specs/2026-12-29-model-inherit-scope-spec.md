# Spec: model-inherit-main-chat Scope (off|all|orchestrator) (APPROVED)

- Spec-ID: SPEC-model-inherit-scope
- Status: APPROVED (2026-12-29) — explicit user approval ("go!")
- Date: 2026-12-29 (revised 2026-12-29: F1-F5 decisions + review M1-M4/minors incorporated)
- Class: L (Bounded, 9-20 files impact surface) / review-loop
- Owner: agent-meta
- Related: `model-resolution`, `model-routing`, admin-ui/admin-server, config schema/docs
- Review: `docs/reviews/2026-12-29-model-inherit-scope-spec-review.md` (CHANGES_REQUESTED) — M1-M4 + minors addressed in this revision

## 1. Summary

`model-inherit-main-chat` is currently boolean. This blocks the target setup: let the orchestrator inherit the main-chat model while workers follow `model-routing: orchestrator-decides` (tier-based). Boolean `true` currently means "all roles inherit main chat" and conflicts with `orchestrator-decides`.

Introduce **Option A (scoped enum)**:

- `model-inherit-main-chat: off | all | orchestrator` (canonical persisted/written values)
- Backward compatible bool read: `false -> off`, `true -> all`
- New target case: `orchestrator` + `model-routing: orchestrator-decides` is VALID.
- New writes persist enum string (`"off"|"all"|"orchestrator"`); read accepts bool + canonical strings (F1).
- No aliases (F2).

No implementation before explicit approval.

## 2. Problem

Current behavior:
- `true` (all roles inherit main chat model) + `model-routing: orchestrator-decides` = conflict/ERROR (and conceptually contradictory).
- Users want orchestrator to mirror the interactive main-chat model, but workers to be selected by orchestrator-decides/tier routing.

Gap: no way to express "inherit for orchestrator only".

## 3. Goals / Non-Goals

### Goals
- Add scoped inherit mode with BC for existing bool configs.
- Allow orchestrator-only inherit alongside `orchestrator-decides`.
- Allow orchestrator-only inherit alongside `static` (F3).
- Keep validation explicit and deterministic (conflict matrix, including `model-override-all`).
- Update schema, resolver, config validation, admin API/UI, consistency checks, docs, tests.
- Centralize normalization/scope predicates so no decision site uses raw truthiness for this key (M1/R1).

### Non-Goals
- No change to tier mapping semantics.
- No change to provider capability detection.
- No new routing modes beyond existing `static|orchestrator-decides`.
- No auto-migration that silently rewrites user config files on disk (except explicit admin API write semantics already used by project).
- No alias values (no `main`, no `orchestrator-only`, no `none`).
- No inclusion of `orchestrator-iteration` in scope `orchestrator` (default).

## 4. Decision (confirmed direction)

Option A (confirmed 2026-12-29): scoped enum `off|all|orchestrator` with bool backward compatibility. Spec+Plan via pipeline; no implementation before approval.

F1-F5 confirmed 2026-12-29 (see §10). Plan `docs/plans/2026-12-29-model-inherit-scope-plan.md` remains DRAFT/blocked and is NOT revised in this spec pass (planner rewrites after spec approval).

## 5. Semantics

### 5.1 Canonical values

- `off` (default): no main-chat inherit. Existing routing/model resolution applies.
- `all`: all roles inherit main chat model (current `true` behavior).
- `orchestrator`: only the `orchestrator` role inherits main chat model; all other roles resolve via configured routing/model selection (`static` or `orchestrator-decides`) as today.

Canonical persisted/written values are **only** `"off" | "all" | "orchestrator"` (enum strings). No aliases. Rejected examples (invalid): `"none"`, `"main"`, `"orchestrator-only"`, `"on"`, `"ALL"`, `"ORCHESTRATOR"`, `"Off"`, typos, empty string.

### 5.2 Normalization / scope-predicate helper (M1, central)

Define one canonical normalization helper (proposed location: `scripts/lib/model_resolution.py` or a shared helper imported by config/consistency/admin; exact module chosen in plan, but single source of truth required). All decision sites MUST use it; no raw truthiness checks on `model-inherit-main-chat` values.

**Proposed API (normative):**

```python
InheritScope = Literal["off", "all", "orchestrator"]

def normalize_inherit_scope(value: object) -> InheritScope:
    """Normalize stored/config/API value to canonical scope.

    Accepted inputs:
    - False -> "off"
    - True  -> "all"
    - "off" | "all" | "orchestrator" -> same (case-sensitive, exact match)

    Rejected (ValueError / validation error): any other bool-like, string alias,
    "none"/"main"/"orchestrator-only", wrong case, numbers, objects, lists.
    """

def inherit_scope_for_provider(config: dict, provider: str) -> InheritScope:
    """Read config['model-inherit-main-chat'][provider] normalized; missing -> 'off'."""

def is_inherit_active(scope: InheritScope) -> bool:
    return scope != "off"

def is_inherit_all(scope: InheritScope) -> bool:
    return scope == "all"

def is_inherit_orchestrator(scope: InheritScope) -> bool:
    return scope == "orchestrator"

def role_inherits_main_chat(scope: InheritScope, role: str) -> bool:
    """Single predicate for resolver/validation decisions."""
    return scope == "all" or (scope == "orchestrator" and role == "orchestrator")
```

Invalid-handling rule:
- Config validation / admin API validation: invalid value => ERROR/400 with clear message naming accepted values (`false,true,"off","all","orchestrator"` on read; canonical enum on write).
- Resolver/runtime on already-validated config: normalize defensively; invalid unexpected value must not be treated as active via truthiness (fail closed to `off` only if a defensive path is explicitly chosen in implementation; preferred: raise/validation prevents reaching runtime).

All affected decision sites MUST replace truthy checks (`bool(...)`, `is True`, `if inherit.get(provider):`) with scope predicates/normalized comparisons.

### 5.3 Read/write form and BC (F1)

- **Read accepts:** `false`, `true`, `"off"`, `"all"`, `"orchestrator"`.
- **New writes persist:** enum string `"off" | "all" | "orchestrator"` only.
- **Bool read-compat remains accepted forever** (schema + runtime validation + normalization). Existing configs with bool keep working without rewrite.
- **`off` = delete/disable:** writing `off` removes the provider entry; if the block becomes empty, remove the `model-inherit-main-chat` block (same semantics as existing delete-on-false). Read normalizes missing entry to `off`.
- **`false` write (legacy BC input):** treated as `off` (delete/disable).

### 5.4 Conflict matrix (complete, M2/F3/F4)

#### Routing matrix

| model-inherit-main-chat scope | model-routing | Result | Rationale |
|---|---|---|---|
| `off` (`false` / missing) | `static` | OK | default/static routing |
| `off` (`false` / missing) | `orchestrator-decides` | OK | decides routing, no inherit |
| `all` (`true`) | `static` | OK | current inherit-all behavior |
| `all` (`true`) | `orchestrator-decides` | ERROR | existing conflict: all inherit contradicts decides |
| `orchestrator` | `static` | OK (F3) | orchestrator mirrors main chat; workers static-resolved |
| `orchestrator` | `orchestrator-decides` | OK (TARGET) | orchestrator mirrors main chat; workers decided by orchestrator |

#### Mutual exclusivity / combination matrix

| Combination | Result | Rationale / precedence |
|---|---|---|
| `model-override-all` + inherit scope `off` | OK | no active inherit; existing override-all rules apply |
| `model-override-all` + inherit scope `all` | ERROR | existing mutual exclusivity / contradiction |
| `model-override-all` + inherit scope `orchestrator` | ERROR (F4) | override-all would also force the orchestrator model, contradicting "orchestrator inherits main chat"; mutually exclusive when scope is active (`all`/`orchestrator`) |
| `local-workers` + inherit scope `off` | OK | existing behavior |
| `local-workers` + inherit scope `all` | existing behavior unchanged | all roles inherit main chat (subject to existing precedence/validation rules) |
| `local-workers` + inherit scope `orchestrator` | OK (F4) | valid combination. Precedence/expected behavior per role: **orchestrator** inherits main chat (scope applies). **Non-orchestrator roles/workers** do NOT inherit main chat; they follow local-workers/static/orchestrator-decides resolution as applicable by existing rules. Local-workers does not grant main-chat inherit to workers. |
| `orchestrator-iteration` + inherit scope `orchestrator` | NOT inherited (explicit) | scope `orchestrator` applies only to role id `orchestrator`; `orchestrator-iteration` is out of scope and resolves normally (no main-chat inherit by this feature). |

Notes:
- "Active scope" for mutual-exclusivity with `model-override-all` means scope != `off` (`all` or `orchestrator`).
- The `all` + `orchestrator-decides` ERROR remains unchanged.
- `orchestrator` scope is role-id exact (`orchestrator` only). No prefix/wildcard matching.

### 5.5 Consistency shadow rule (M4)

`model-collector.inherit-shadow` (and equivalent consistency logic) applies only when effective inherit scope is **`all`** for the provider.

- `all` + configured collectors => WARNING (shadow as today), message must mention scope `all` / "all roles inherit main chat".
- `orchestrator` + configured collectors => NO shadow warning (collectors remain effective for worker roles).
- `off` + configured collectors => NO shadow warning.

This is a scope-aware condition, not a truthy check.

## Interface Contracts

Normative contracts (consolidated; details remain in referenced sections):

- **Canonical enum (persisted/written):** only `"off" | "all" | "orchestrator"` (§5.1, §5.3, F2).
- **Read-compat input:** bool `false/true` accepted on read/input and normalized to `off/all` (§5.2, §5.3, F1). No other aliases/values.
- **Normalization API (single source of truth):** `normalize_inherit_scope(...)`, `inherit_scope_for_provider(...)`, `role_inherits_main_chat(scope, role)` as defined in §5.2; all decision sites MUST use scope predicates (no raw truthiness).
- **Admin API contract:** request/response/write semantics per §10/F1 (legacy `{provider,enabled:bool}` + new `{provider,mode:"off"|"all"|"orchestrator"}`, mode wins, `off`=delete/disable, normalized effective response).
- **Read/serialization surface rule:** any GET/read endpoint or config read/serialization surface exposing `model-inherit-main-chat` MUST normalize legacy bool/missing to effective scope (`off|all|orchestrator`) the same way as POST read-back (no raw ambiguous value).

## Datenfluss

1. **Input**: config file / admin API / runtime read liefert bool, enum string oder missing.
2. **Normalize**: zentral auf kanonischen Scope `off|all|orchestrator` normalisieren (§5.2); invalide Werte -> Validation/400 (bzw. defensiv fail-closed, nie truthy).
3. **Validate conflict matrix**: normalisierten Scope gegen Routing/`model-override-all`/Kombinationen prüfen (§5.4).
4. **Persist/read-back normalized**: neue Writes persistieren kanonischen Enum-String bzw. löschen bei `off`; GET/read/config-Serialisierung liefert normalisierten effektiven Scope (wie POST read-back).
5. **Resolver**: `role_inherits_main_chat(scope, role)` entscheidet pro Rolle (nur `all` oder `orchestrator`+Role `orchestrator`).
6. **Scope-aware consistency checks**: z. B. `model-collector.inherit-shadow` nur bei Scope `all` (§5.5); keine false positives bei `orchestrator`.

## 6. Impacted Components / Affected Sites

- **IC-1 Schema:** `config/project-config.schema.json` — accept bool + canonical enum strings for `model-inherit-main-chat` values; update description/examples; keep bool BC.
- **IC-2 Resolver:** `scripts/lib/model_resolution.py` — central normalize + scope-aware inherit decision; gate by `role_inherits_main_chat(scope, role)` (`all` or (`orchestrator` and role==orchestrator)).
- **IC-3 Resolution stage wiring:** `scripts/lib/model_resolution.py` (and any caller) — ensure role-aware inherit stage; no worker inherits under `orchestrator` scope.
- **IC-4 Config validation/conflicts:** `scripts/lib/config.py` — normalize bool/enum; enforce conflict matrix (only `all` + `orchestrator-decides` is ERROR; `model-override-all` conflicts with active scope `all`/`orchestrator`, not `off`); `_static_local_token_path` uses scope predicate.
- **IC-5 Variables / static assignment detection:** `scripts/lib/variables.py` (`_has_static_local_assignment` and related) — treat only scope `all` as global-main-chat-inherit for the "suppress local static token" purpose; scope `orchestrator` must NOT suppress worker static-local assignment detection. Audit/flag semantics updated.
- **IC-6 Admin API:** `scripts/admin-server.py` — read/write new value shape, validation, BC (`enabled` bool + `mode` enum), mode-wins, off-delete, response shape. Any GET/read endpoint or config read/serialization surface exposing `model-inherit-main-chat` MUST normalize legacy bool/missing to effective scope (`off|all|orchestrator`) the same way as POST read-back (no raw ambiguous value).
- **IC-7 Admin UI:** `docs/ui/admin-ui.html` — expose 3-state control (Off | All roles | Orchestrator only) with clear labels/help; preserve BC display for legacy bool.
- **IC-8 Consistency/model routing checks:** `scripts/lib/consistency/model_routing.py` (`model-collector.inherit-shadow` and related) — shadow only for scope `all`; scope-aware message.
- **IC-9 Docs/templates:** `templates/configs/project.yaml.example`, `howto/configs/project.yaml.example`, `docs/guides/project.yaml.example` (and any schema-adjacent docs) — document enum + BC + matrix.
- **IC-10 Tests:** `tests/test_model_inherit.py` and any schema/consistency/admin handler tests covering this key.

### 6.1 Affected sites / grep audit targets (M1/minor)

Implementation (later, post-approval) and review must audit all truthy uses of `model-inherit-main-chat`. Known affected sites (minimum set):

| File | Site / function | Required change |
|---|---|---|
| `scripts/lib/model_resolution.py` | inherit gate ~1182-1189 (`inherit_main_chat.get(provider) is True` / truthy) | use `role_inherits_main_chat(scope, role)` |
| `scripts/lib/config.py` | `_static_local_token_path` ~3585-3587 (returns `None` on any truthy inherit) | scope-aware: only `all` suppresses local static token path as today; `orchestrator` does not suppress worker/static-local path selection (must align with variables/validation semantics) |
| `scripts/lib/config.py` | `_validate_model_inheritance` / mutual exclusivity ~2752-2834 (`bool(inherit.get(provider))`) | normalize; conflict only when active scope (`all`/`orchestrator`) vs override-all (per matrix) |
| `scripts/lib/config.py` | routing conflict validation ~3783-3812 (`inherit_active = ... bool(...)`) | normalize; ERROR only for `all` + `orchestrator-decides`; `orchestrator` allowed |
| `scripts/lib/config.py` | warnings around ~2845-2875 that assume active inherit means all-roles | scope-aware wording/condition where needed |
| `scripts/lib/variables.py` | `_has_static_local_assignment` ~707-792 (returns False on truthy inherit) | treat only `all` as global inherit suppression; `orchestrator` must not suppress worker assignment detection |
| `scripts/lib/consistency/model_routing.py` | `model-collector.inherit-shadow` ~1070-1082 (warns on any truthy inherit) | warn only when scope == `all` |
| `scripts/admin-server.py` | POST handler `/api/model-inherit` ~7336-7427 (accepts `{provider,enabled:bool}` only; stores True/deletes) | accept legacy `{provider,enabled:bool}` + new `{provider,mode:"off"|"all"|"orchestrator"}`; mode wins; persist enum string / delete on off |
| `scripts/admin-server.py` | GET/read endpoint or any config read/serialization surface exposing `model-inherit-main-chat` | normalize legacy bool/missing to effective scope (`off|all|orchestrator`) same as POST read-back; never expose raw ambiguous stored value |
| `scripts/admin-server.py` | `MODEL_EXCLUSIVE_BLOCKS` / guard ~8556-8603 | keep mutual-exclusivity guard but scope-aware: active scope `all`/`orchestrator` conflicts with override-all; `off` does not |
| `scripts/admin-server.py` | `_guard_model_block_write` bool enforcement ~8581-8592 (`expected mapping of provider -> bool`) | accept bool or canonical enum string values; reject invalid |
| `docs/ui/admin-ui.html` | inherit control/API wiring ~10591-10608,10644-10680 | 3-state UI (Off | All roles | Orchestrator only), BC display, sends `mode` |
| `config/project-config.schema.json` | `model-inherit-main-chat` property ~375-382 | allow bool or enum string values |
| `templates/configs/project.yaml.example` | ~405 | document enum + BC |
| `howto/configs/project.yaml.example` | ~454 | document enum + BC |
| `docs/guides/project.yaml.example` | ~78-93 | document enum + BC |
| tests (`tests/test_model_inherit.py`, schema/consistency/admin tests) | assertions for bool-only / truthy semantics | update/add cases listed in §7 |

**Grep audit acceptance step (R1 mitigation):** before implementation is considered done, run a grep/audit for `model-inherit-main-chat` truthy/boolean assumptions (`is True`, `=== true`, `bool(...get(provider))`, `if .*get(provider):` used as boolean) and confirm every decision site and every read/serialization surface uses the normalization/scope predicates (no raw ambiguous bool/legacy value exposed). The implementation report must state "grep audit: 0 remaining raw truthy decision sites" (or list justified non-decision-site matches).

## 7. Acceptance Criteria

- **AC-1 (schema):** Schema accepts `false`, `true`, `"off"`, `"all"`, `"orchestrator"` for `model-inherit-main-chat` provider values. Unknown strings/aliases rejected by schema.
- **AC-2 (normalization):** Runtime normalization maps `false->off`, `true->all`, accepts `"off"|"all"|"orchestrator"` exactly, rejects aliases/case variants/unknown values.
- **AC-3 (matrix unchanged):** `all` (or `true`) + `model-routing: orchestrator-decides` produces validation ERROR (unchanged).
- **AC-4 (target):** `orchestrator` + `model-routing: orchestrator-decides` is VALID.
- **AC-5 (F3):** `orchestrator` + `model-routing: static` is VALID.
- **AC-6 (resolver scope):** Under scope `orchestrator`, resolver returns main-chat inherit for role `orchestrator` only.
- **AC-7 (worker isolation):** Under scope `orchestrator`, non-orchestrator roles do NOT inherit main chat and follow normal routing/model resolution.
- **AC-8 (BC all):** Under scope `all`, behavior is identical to legacy `true`.
- **AC-9 (BC off):** Under scope `off`/missing/`false`, behavior is identical to legacy `false`.
- **AC-10 (admin API):** Admin API accepts legacy BC payload and new mode payload; validates; returns normalized effective value; enforces conflict matrix.
- **AC-11 (admin UI):** Admin UI allows selecting `Off | All roles | Orchestrator only` and shows resulting effective routing without contradiction; legacy bool config displays as corresponding state.
- **AC-12 (consistency shadow):** `model-collector.inherit-shadow` / consistency checks reflect scope-aware matrix (no false positive for `orchestrator` + decides/collectors; still flags `all` + configured collectors).
- **AC-13 (docs):** Templates/examples/docs updated and consistent with schema and F1-F5.
- **AC-14 (tests):** Tests cover BC, matrix, resolver role scoping, admin API validation/BC, consistency checks, and grep-audit expectation.

### 7.1 Concrete test cases (minimum)

**Normalization/schema/validation:**
- TC-N1: `false` normalizes to `off`; `true` normalizes to `all`.
- TC-N2: `"off"|"all"|"orchestrator"` accepted.
- TC-N3: invalid strings rejected: `"ORCHESTRATOR"`, `"All"`, `"off "`, `"main"`, `"orchestrator-only"`, `"none"`, `"on"`, `""`, typo.
- TC-N4: invalid types rejected where applicable: number, list, object.
- TC-N5: legacy bool config file passes schema + validation unchanged.
- TC-N6: schema accepts bool + enum strings; schema rejects unknown alias strings.

**Conflict matrix / routing:**
- TC-M1: `all` + `orchestrator-decides` => ERROR (unchanged).
- TC-M2: `orchestrator` + `orchestrator-decides` => VALID.
- TC-M3: `orchestrator` + `static` => VALID (F3).
- TC-M4: `off` + `orchestrator-decides` => VALID.
- TC-M5: `off` + `static` => VALID.

**Override-all / local-workers / iteration (M2/F4):**
- TC-C1: `model-override-all` + scope `all` => ERROR.
- TC-C2: `model-override-all` + scope `orchestrator` => ERROR (active scope conflicts).
- TC-C3: `model-override-all` + scope `off` => OK (no active inherit conflict).
- TC-C4: `local-workers` + scope `orchestrator` => VALID; orchestrator inherits main chat; worker does not inherit main chat and follows local-workers/static/decides path as applicable.
- TC-C5: scope `orchestrator` does NOT apply to `orchestrator-iteration` (role id exact) — no main-chat inherit for `orchestrator-iteration`.

**Resolver role scoping:**
- TC-R1: scope `all` => orchestrator and worker roles inherit main chat (legacy true behavior).
- TC-R2: scope `orchestrator` => only role `orchestrator` inherits main chat.
- TC-R3: scope `orchestrator` => non-orchestrator role (e.g. `developer`, `junior-developer`, `reviewer`) does not inherit main chat.
- TC-R4: scope `off` => no role inherits main chat.

**Consistency shadow (M4):**
- TC-S1: scope `all` + configured collectors => shadow warning emitted.
- TC-S2: scope `orchestrator` + configured collectors => NO shadow warning.
- TC-S3: scope `off` + configured collectors => NO shadow warning.
- TC-S4: shadow message for `all` mentions scope/all-roles (not misleading "active" without scope).

**Admin API (M3/F1):**
- TC-A1: legacy request `{provider, enabled: true}` accepted => effective scope `all` persisted as `"all"` (enum-string write).
- TC-A2: legacy request `{provider, enabled: false}` accepted => treated as `off` (delete/disable).
- TC-A3: new request `{provider, mode: "off"|"all"|"orchestrator"}` accepted.
- TC-A4: when both `enabled` and `mode` provided, `mode` wins.
- TC-A5: invalid mode (`"main"`, `"none"`, `"ORCHESTRATOR"`, empty) => 400/validation error.
- TC-A6: response returns normalized effective value (and is BC-readable by UI).
- TC-A7: GET/read normalizes legacy bool-stored state to effective scope.
- TC-A8: `off` write removes provider entry / empty block removal as specified.
- TC-A9: admin guard rejects writing active scope when `model-override-all` is active for same provider; allows `off`.

**UI (F5):**
- TC-U1: UI exposes 3 states `Off | All roles | Orchestrator only`.
- TC-U2: legacy bool true displays as `All roles`; false/missing as `Off`.
- TC-U3: selecting `Orchestrator only` sends `mode: "orchestrator"`.

## 8. Migration / Compatibility

- Existing configs with boolean keep working (no breaking change). Bool read-compat is permanent.
- Existing configs with `true` behave as `all`; `false` behaves as `off`.
- No forced file rewrite required.
- New writes persist canonical enum string `"off"|"all"|"orchestrator"` (F1). This means a config touched by admin API may change representation (`true` -> `"all"`, `false` -> key removed/off) but semantics remain identical.
- Admin API BC: old clients sending `{enabled: bool}` continue to work (F1).
- Rollback: revert to boolean handling (code) while keeping configs readable (bool still accepted; enum strings written by new version would need read support or manual back-conversion — rollback note: prefer forward-compatible read support in rollback build if needed).

## 9. Risks

- **R1:** Hidden code paths assume boolean (`is True`/truthiness) and mis-handle `"orchestrator"`. *Mitigation:* central normalize helper + scope predicates (§5.2) + grep/audit acceptance step (§6.1) + TC-N/R/C/S coverage.
- **R2:** Inherit-shadow/consistency checks drift from resolver logic. *Mitigation:* shared normalization/scope predicate function; shadow condition explicitly `scope == all` (§5.5).
- **R3:** Admin UI persists unexpected form (string vs bool) causing confusion. *Mitigation:* F1 decided (enum-string writes, bool read-compat); UI shows normalized effective state (F5); BC request/response contract specified (§10/F1, AC-10).
- **R4:** Role-id mismatch (`orchestrator` vs other orchestrator variants) leaves gaps. *Mitigation:* explicit exact role-id rule (`orchestrator` only; `orchestrator-iteration` excluded) + TC-C5/TC-R3.
- **R5 (new):** `_static_local_token_path` / `_has_static_local_assignment` treat any active inherit as "all roles", which would wrongly suppress worker static-local detection under `orchestrator` scope. *Mitigation:* scope-aware predicate (only `all` suppresses global/static-local path as before) + TC-C4/TC-R2.

## 10. Decisions (confirmed 2026-12-29)

Previous open questions F1-F5 are resolved by user confirmation:

- **F1 (DECIDED): Enum-String Writes `"off|all|orchestrator"`, read akzeptiert bool+string; API legacy `{provider,enabled:bool}` + neu `{provider,mode:"off|all|orchestrator"}`, mode gewinnt; `off`=delete/disable klar.**
  - **API request contract (normative):**
    - Legacy BC: `{ "provider": "<name>", "enabled": true|false }` accepted.
    - New: `{ "provider": "<name>", "mode": "off"|"all"|"orchestrator" }` accepted.
    - If both `enabled` and `mode` are present: `mode` wins.
    - `enabled: true` => scope `all`; `enabled: false` => scope `off`.
    - `mode: "off"` => disable/delete.
  - **API write semantics:** persist canonical enum string for `all`/`orchestrator`; for `off` delete provider entry (and delete block when empty), matching existing delete-on-false behavior.
  - **API response shape (normative minimum):** return normalized effective value per provider (e.g. `inherit_main_chat: { "<provider>": "off"|"all"|"orchestrator" }` or equivalent existing shape extended to enum), and/or `effective_mode`/`mode` field; legacy bool-stored values are normalized on read. Exact field names aligned to existing endpoint shape in implementation, but value MUST be normalized (not raw ambiguous truthy). BC clients that only understand bool can map `off->false`, `all/orchestrator->true` only as lossy fallback; preferred is enum-aware UI.
  - **Error cases:** unknown provider / missing required provider key => 400; invalid mode string / invalid bool => 400 with accepted-values message; conflict with active `model-override-all` when requested scope is `all` or `orchestrator` => 400/conflict error (same class as existing mutual-exclusivity); `off` is allowed even if override-all exists.
  - **Read normalization:** stored bool `true/false` and missing key normalized to `all/off`.

- **F2 (DECIDED): Nur kanonische Werte `off|all|orchestrator` (read-compat: bool `true/false`); keine Aliase.**
  - **Precise resolution (implementation rule):** canonical persisted/written values are only `"off"|"all"|"orchestrator"`. Read accepts bool (`true`/`false`) + those canonical strings (exact, case-sensitive). No aliases accepted. The tokens `"none"`, `"main"`, `"orchestrator-only"`, `"on"`, case variants, and typos are **invalid/rejected** (not normalized). `"none"` is explicitly not a supported/canonical value (only an explicitly rejected example).

- **F3 (DECIDED): scope `orchestrator` auch bei `static` gültig.**
  - See TC-M3 / matrix row `orchestrator + static = OK`.

- **F4 (DECIDED): `local-workers + orchestrator` erlaubt; `model-override-all` mutually exclusive mit aktivem Scope `all`/`orchestrator`, nicht `off`.**
  - See §5.4 combination matrix and TC-C1..TC-C4.

- **F5 (DECIDED): UI 3-State `Off | All roles | Orchestrator only`.**
  - Control: 3-state (dropdown/segmented/radio — implementation may choose existing admin-ui pattern; semantics/labels fixed). Labels: `Off`, `All roles`, `Orchestrator only`. Legacy bool display maps `false/missing -> Off`, `true -> All roles`.

## Offene Fragen

Keine offenen Fragen. F1–F5 wurden am 2026-12-29 entschieden (siehe §10).

## 11. Review Notes

- Approval: APPROVED (2026-12-29) — explicit user approval ("go!").
- Concept review was CHANGES_REQUESTED; this revision incorporates M1-M4, minors, and F1-F5.
- Plan `2026-12-29-model-inherit-scope-plan.md` is DRAFT and blocked on Spec APPROVED; not touched by this revision (planner will rewrite after approval).

## 12. Affected sites / grep audit targets

See §6.1 (normative list). Minimum expectation: all listed sites updated; grep audit shows 0 remaining raw truthy decision sites for `model-inherit-main-chat`.
