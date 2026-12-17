---
# F-5 artifact-locations check (2026-12-14): scripts/lib/artifact_locations.py and
# config/artifact-locations-presets.yaml govern the 23 docs/ artifact classes
# (docs/**, SE/**, scratch, state); they do not cover framework template sources.
# PR_TEMPLATE_SOURCE_ROOT in scripts/lib/issue_conventions.py is the single
# switch point for this source path.
name: default
version: "1.0.0"
description: Standard pull request template with summary, motivation, changes, test plan and DoD checklist.
required-sections:
  - Summary
  - Motivation
  - Changes
  - Test Plan
  - Definition of Done
  - Related Issues
---

<!-- fill: write the PR body in the language configured in {{DOCS_LANGUAGE}} -->

## Summary

Describe what this pull request changes in one or two sentences.

## Motivation

Explain why the change is needed and link the driving issue or discussion.

## Changes

- List the functional changes in this pull request.
- Mention touched modules or user-visible behavior.

## Test Plan

Describe how the change was verified.

{{#if DOD_REQ_TRACEABILITY}}
## Requirements Traceability

List the requirement IDs this pull request implements or updates, or write "none".
{{/if}}

{{#if DOD_TESTS_REQUIRED}}
## Automated Tests

Add or update tests for this change and list the commands you ran.
{{/if}}

## Definition of Done

{{DOD_CHECKLIST_BLOCK}}

## Related Issues

Closes #
