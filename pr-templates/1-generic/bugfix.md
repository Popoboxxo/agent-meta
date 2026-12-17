---
name: bugfix
version: "1.0.0"
description: Bugfix pull request template with reproduction, root cause, fix, regression test and rollback.
required-sections:
  - Reproduction
  - Root Cause
  - Fix
  - Regression Test
  - Rollback
---

<!-- fill: write the PR body in the language configured in {{DOCS_LANGUAGE}} -->

## Reproduction

Describe the bug and the minimal steps to reproduce it.

## Root Cause

Explain why the bug happens.

## Fix

Describe the code change and why it addresses the root cause.

{{#if DOD_REQ_TRACEABILITY}}
## Requirements Traceability

List the requirement IDs this pull request implements or updates, or write "none".
{{/if}}

## Regression Test

Describe the automated test that fails before the fix and passes after it.

{{#if DOD_TESTS_REQUIRED}}
Add or update the regression test and list the commands you ran.
{{/if}}

## Rollback

Explain how to revert this change safely.

## Definition of Done

{{DOD_CHECKLIST_BLOCK}}

## Related Issues

Closes #
