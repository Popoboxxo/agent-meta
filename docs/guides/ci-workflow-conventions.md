# CI Workflow Conventions

Issue #1562. A declarative naming convention for GitHub Actions workflows plus a
generated approval-gate table, so an operator can answer "which run do I have to
approve before something is published?" without opening YAML.

## The convention

Every workflow declares `name: <Prefix><separator><What>`:

| Prefix | Meaning |
|---|---|
| `Check` | validates or blocks; ships nothing |
| `Release` | tag-driven; ships artifacts automatically — these need deployment approval |
| `Publish` | manual; ships to external stores |
| `Ops` | deploy, monitoring, operations |
| `Docs` | documentation publishing |

GitHub sorts the Actions sidebar alphabetically, so the prefix groups the list
for free: "everything named `Release` needs my approval" becomes a one-glance
rule. Do not repeat a word inside the name (`Release - Android APK`, not
`Release - Android Release APK`).

## Configuration

The framework default lives in `config/conventions-presets.yaml`
(top-level `ci-workflow-naming`). A project opts in through the free-form
`conventions` block of `project.yaml`:

```yaml
conventions:
  ci:
    workflow_naming:
      enabled: true
      # optional overrides:
      separator: " - "
      prefixes: [Check, Release, Publish, Ops, Docs]
      allowlist:
        legacy-workflow.yml: "tracked in #123, rename after the next release"
```

A workflow that violates the pattern is only accepted through an allowlist
entry **with a reason**. A stale allowlist entry (no such workflow) and a
reason-less entry are errors: a workflow can never be silently unguarded.

## Guard and generated table

```bash
python3 scripts/ci_workflow_conventions.py --check   # names + table drift
python3 scripts/ci_workflow_conventions.py --write   # regenerate docs/CI_GATES.md
```

`--check` exits non-zero on a naming violation or a stale gate table, so it can
be wired into CI as a drift gate (agent-meta does this in
`.github/workflows/validate.yml`). The generated `docs/CI_GATES.md` lists per
workflow: declared triggers (`tag` vs `push` vs `workflow_dispatch` vs
`schedule`), the declared `environment:`, and where the approval timeout lives.

## Honest boundary

`environment:` is versioned in YAML, but approval reviewers, the wait timer and
branch rules are **Repository Settings**, not git. The gate table states that
explicitly instead of implying the YAML is the whole truth. A release approval
runbook therefore still belongs next to the repository settings, not only here.
