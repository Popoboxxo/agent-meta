---
name: release
version: "1.0.0"
description: Release pull request template for HACS distributed projects.
required-sections:
  - Version
  - Distribution
  - Breaking Changes
  - Migration
  - Release Gates
distribution: hacs
---

<!-- fill: write the PR body in the language configured in {{DOCS_LANGUAGE}} -->

## Version

State the release version and summarize the included changes.

## Distribution

Confirm the target distribution (hacs) and the release artifacts.

## Breaking Changes

List every breaking change, or write "none".

{{#if DOD_REQ_TRACEABILITY}}
## Requirements Traceability

List the requirement IDs this release implements or updates, or write "none".
{{/if}}

## Migration

Describe the steps existing users need to take, or write "none".

## Release Gates

{{DOD_CHECKLIST_BLOCK}}

{{#if DOD_TESTS_REQUIRED}}
Confirm that the release test run passed and list the commands you ran.
{{/if}}

## Related Issues

Closes #
