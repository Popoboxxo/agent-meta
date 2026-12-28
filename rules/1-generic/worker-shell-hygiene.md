# Worker Shell Hygiene

Shell probes in worker/dispatch contexts must be bounded and targeted (#1772).
This rule prevents hangs from unbounded scans and unbounded pipes. It is a
Convention boundary (fail-closed only against accidental misuse); the
harness/shell timeout is the external counterpart that enforces the bound when
prompt guidance is missed.

## Required

- **Targeted scope:** search/read only named paths or narrow globs (e.g.
  `rules/1-generic/worker-liveness.md`, `scripts/lib/*.py`). Never scan the
  repo root `.` recursively unless the task explicitly requires a full-repo
  audit and the scope is bounded.
- **Bounded matches:** use `rg -m <N>` / `rg --max-count <N>` or
  `grep -m <N>` / `grep --max-count <N>` for probes. Prefer `rg` when
  available.
- **Bounded time:** wrap shell probes in `timeout <N>` (or the harness
  equivalent) with a task-appropriate budget (small probe: 5-30s; larger bounded
  scan: explicit, justified value). A probe without a time bound is not
  allowed.
- **Prefer native tools:** when the runtime provides Read/Glob/Grep (or
  equivalent) tools, use them instead of shell probes; they are scoped and
  observable.
- **Bounded output:** when shell output may be large, cap it at the source
  (`-m`, targeted path, specific test/file) rather than piping into a
  truncating command.

## Forbidden patterns

- Recursive grep over repo root piped to a truncator:
  `grep -rn ... . | head`, `grep -R ... . | tail`, `rg ... . | head`.
- Unbounded repo-root scans with no match limit and no timeout
  (`grep -rn "x" .`, `rg "x" .` on a large tree as a "quick check").
- Pipelines that hide an unbounded producer behind a small consumer
  (`... | head`, `... | tail`, `... | sed -n '1,10p'`) instead of bounding the
  producer (`-m`/`--max-count`, targeted path, `timeout`).
- `find /` / repo-wide scans without a narrow path and timeout.

## Safe examples

```sh
timeout 15 rg -n -m 20 "worker-liveness" rules/1-generic agents/1-generic/orchestrator.md
timeout 10 grep -n -m 10 "HANDOFF_STATE" agents/1-generic/orchestrator.md
timeout 20 git status --short -- rules/1-generic/worker-liveness.md
```

## Relation to worker-liveness

Worker-liveness defines when a worker is considered stalled and how to recover.
This rule defines how to run shell probes so they do not become the stall.
The harness/shell timeout is the external counterpart to both.
