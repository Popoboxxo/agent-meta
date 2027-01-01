# Canonical Section Schema for Role Templates (#1859)

- Status: Proposed (Entwurf)
- Date: 2026-12-31
- Refs: #1859, #1696
- Related: `docs/architecture/prompt-modernization.md`, `docs/guides/features/agent-composition.md`, `rules/2-platform/agent-meta-conventions.md`, `scripts/lib/consistency/template_rubric.py`, `config/template-rubric-baseline.yaml`

## Context

Issue #1859 asks for one binding, class-aware section-schema decision so
templates, docs, and the rubric lint stop contradicting each other. The
historical audit (#1696) reported 151 section-name findings against a single
markdown-heading schema; this spec defines the canonical model those findings
must be re-scanned against.

## Decisions

### D1 — Two structural classes + one semantic slot schema
- `xml-6block` = default for regular role templates (`prompt_mode: modern`).
  Canonical container order: `<persona> → <workflow> → <context> → <tools> → <output_contract> → <constraints>`.
- `markdown-se` = deliberate exception for `se-*.md` templates. They use
  markdown/prose and may carry individual XML blocks; they are exempt from the
  xml-6block migration until an explicit migration is decided. This is not a
  migration gap.
- `markdown-legacy` = transitional non-SE templates that do not satisfy the
  xml-6block signal. Convert opportunistically when a template is touched.

### D2 — 9 names are semantic slots; form is class-dependent
The 9 canonical names are semantic slots, not a second contradictory schema:

`Purpose`, `Boundaries`, `Parse input`, `Workflow`, `Output contract`,
`Don'ts`, `Escalation`, `Project context`, `Language`.

- `xml-6block`: slots map to XML containers / defined positions (no mandatory
  `##` headings for the slot names). `Boundaries` is expressed by a boundary
  marker in `<persona>` (e.g. `{{WORKER_ROLE_BLOCK}}`, "boundaries",
  "does not"/"do not"/"don't", or an explicit boundary statement such as
  "execute nothing directly"); `Output contract` maps to `<output_contract>`;
  `Don'ts`/guardrails map to `<constraints>` (or `<rules>`).
- `markdown-*`: slots map to markdown headings with the canonical names.

No second contradictory schema is introduced.

### D3 — Single source of truth
- `docs/architecture/prompt-modernization.md` = structural classes (normative).
- `docs/guides/features/agent-composition.md` = semantic slot mapping + patch
  anchors (normative mapping).
- `rules/2-platform/agent-meta-conventions.md` = short pointer (no third schema).
- `scripts/lib/consistency/template_rubric.py` = class-aware enforcement (R2/R4/R5).

### D4 — Extends/patch inheritance
- `extends:` patches inherit the base template class.
- Full replacements must satisfy the class of the role they replace.
- 3-project overrides follow the same rule.

### D5 — Rubric and baseline policy
- R2/R4/R5 become class-aware. R1/R9/R11 remain unchanged.
- Baseline remains shrink-only by outcome; only the `templates:` count is
  updated mechanically to the discovered role-template count. No manual entry
  churn. Any stale-entry removal must be measurement-derived (mechanically
  correct), not hand-crafted.

### D6 — Audit heuristic
Future section audits must classify by D2 (structural class first, then
semantic slot presence in the class-appropriate form). The 2026-09 audit
report remains a historical snapshot.

## Resolved Questions

- Q1 (xml signal, conservative): `"<persona>" in body and "<output_contract>" in body` → xml-6block; otherwise markdown checks.
- Q2: SE templates are not fully forced into xml-6block now (`markdown-se`).
- Q3: Persona boundary marker accepted (case-insensitive): `boundaries`, `does not`, `do not`, `don't`, `{{WORKER_ROLE_BLOCK}}`, or the explicit boundary statement `execute nothing directly`.
- Q4: No hand-shrink of entries; baseline changes are mechanical.
- Q5: Historical audit report is not rewritten.
- Q6: Cross-references follow D3 (no duplicated conflicting schema).

## Migration Strategy

1. Keep `markdown-se` exempt (no forced migration).
2. Treat `markdown-legacy` as transitional; convert to `xml-6block` when touched.
3. New worker templates default to `xml-6block` and must satisfy D2.
4. Re-scan the 151 historical section findings under D6 before treating them as
   current defects (separate follow-up).

## Evidence / Implementation Notes

- Rubric now detects xml-6block conservatively (Q1) and checks R2/R4/R5 by
  class: persona boundary marker, `<output_contract>` presence,
  `<constraints>`/`<rules>` presence.
- Baseline `templates:` count updated mechanically; stale entries removed only
  when measurement proves the violation no longer exists.
- Open follow-up (not in this change): re-scan the 151 section findings under
  D6; SE full migration remains a separate, explicitly approved package.
