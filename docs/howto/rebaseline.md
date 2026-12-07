# Rebaseline Helper

`scripts/rebaseline.py` performs a deterministic, ordered rebaseline of the
generated artifacts and their pin fixtures after a source change (agent
templates, rules, hooks or config). It replaces a sequence of manual commands
with one auditable run: measure the impact first, write only expected changes,
roll back on an unexpected change, verify the result and record why it happened.

The helper is provider-agnostic and stdlib-only. It never dispatches on a
provider or model name; provider differences stay in the config registries.
No template, rule or config source is edited by the helper itself.

> The root is derived from the helper location (`scripts/..`), not from the
> current working directory. Every `sync.py` subprocess runs with
> `cwd=<ROOT>` and an explicit `--config <ROOT>/.meta-config/project.yaml`.
> Use `--root DIR` to target a different checkout (e.g. a worktree).

## Quick start

Report drift without touching the repository (scratch only):

```bash
python3 scripts/rebaseline.py --check-only --root .
```

Apply a rebaseline after an intentional source change:

```bash
python3 scripts/rebaseline.py --reason "regenerate after role rename" --root .
```

A second write run with no source change is a no-op (exit 0, no new log line).

## CLI flags

| Flag | Semantics |
|---|---|
| `--reason TEXT` | Required in write mode (at least 10 non-empty characters). Free text recorded in the log; optional with `--check-only`. |
| `--expect GLOB` | Repeatable. Additional repo-relative path (POSIX, `fnmatch`) the diff gate may accept. |
| `--expect-key GLOB` | Repeatable. Additional key in `hashes.json` / `generated-file-hashes.json` / `context-hashes.json` the gate may accept. |
| `--base REF` | Diff base, default `origin/main`. Falls back to local `main` with a warning when no remote base is reachable. |
| `--check-only` / `--dry-run` | Synonyms. Measure and report only; no repository writes outside the scratch sink. |
| `--root DIR` | Override the repo root (default: parent of the helper's `scripts/` directory). |
| `--steps LIST` | Comma-separated subset of `ac01,standalone,sync,topology,digests,ceilings`. The fixed order is preserved. |
| `--skip-verify` | Skip the targeted pin-test verification (diagnosis only; noted in the log). |
| `--json` | Additionally emit the report as one JSON object (`pre`, `steps`, `post`, `result`). |

## Fixed step order

1. `ac01` — render the provider matrix into scratch and patch only differing
   keys in `tests/fixtures/ac01-baseline/hashes.json`.
2. `standalone` — `sync.py --render-standalone`, gate on `standalone/**`.
3. `sync` — normal `sync.py`, gate on generated hash files and tracked sync
   outputs. In check-only it runs `sync.py --dry-run --hash-report
   <tmp-sink file>` and diffs the reported sidecars against the stored
   baseline (issue #1475).
4. `topology` — regenerate the a2a delegation fixtures.
5. `digests` — patch only the `_FIXTURE_TREES` digest literals in
   `tests/test_opencode_v2_surface.py`; the surrounding log comments are never
   touched.
6. `ceilings` — measure context ceilings and print an exact re-pin block on
   overshoot; no file is changed.

After the steps, a second check-only pass proves idempotency, targeted pin
tests verify the pins, and the log is written only when files actually changed.

`--check-only` runs the PRE report and steps 1-6 only (no idempotency pass,
no verification, no log). `standalone` uses `sync.py --render-standalone
--dry-run`, so standalone drift is drift (exit 1), not a subprocess failure.
No artifact is written or restored, and no `POST` lines are printed (nothing
is verified). Drift means a step would write or a PRE pin is `betroffen`. A
PRE pin can be red for a reason a write run cannot fix (report-only goldens
such as slimming/compact): check-only then exits 1 and the write run exits 5.
The write mode's idempotency pass uses the same dry-run, so standalone drift
left after the write is residual drift (exit 6). The `--json` result lists the
would-be delta as `changed_files` / `changed_keys` for every step
(`ac01` keys, standalone files, a2a fixtures, `_FIXTURE_TREES`, and — since
issue #1475 — the keys of `generated-file-hashes.json` /
`context-hashes.json`). The sync step measures the two hash sinks by running
`sync.py --dry-run --hash-report <tmp-sink file>`: the dry run reports the
payload it *would* have written into the sink. For the measured cases below
check-only therefore reports the same key set a write run reports for the same
edit, and nothing lands in the project. Each case is pinned by a
real-subprocess test in `tests/test_rebaseline_measure_overlay.py`:

- **all context files** — the hash store is a read-modify-write loop per
  provider. The dry-run overlay models the *would-be file state* (writes and
  removals), so a second provider's hash is not lost to the first one's
  pending write: a project with `CLAUDE.md` + `AGENTS.md` reports both (B1).
- **created files** — `write_managed_index` records its would-be content and
  the baseline unions the pending writes with the on-disk managed index, so a
  file the run would create is measured (B2).
- **deleted files** — a would-be removal is recorded and leaves the would-be
  baseline, so the removed key is reported (B4).
- **absent gitignored trees** — a stored key whose target is absent *and*
  gitignored is UNKNOWN, not removed (fresh `git archive` clone, CI runner,
  submodule checkout — the #752 situation). Such a checkout reports zero
  changed keys instead of hundreds of phantom deletions (B3). Two cases are
  deliberately *not* unknown because the measurement does know: a key the run
  recorded a removal for (B4), and a key that vanished from the payload while
  its provider is no longer active (C7).
- **no stale report** — the report file is unlinked before the run; a report
  still missing afterwards makes the step `failed` instead of being read from
  an earlier run (B6).

Residual limitation: the overlay sees what the sync pipeline's own writers
would write or remove. A generated path produced by a writer that bypasses both
`write_checked` and `record_pending*` **and** logs no write/remove action remains
invisible to the measurement. Every writer that logs an action is covered even
when it bypasses `write_checked` — see the coverage invariant below.

### The coverage invariant (complete or loud)

The report also carries the measuring run's *coverage facts*: the managed output
trees and registered single files the baseline hashes, every would-write/
would-remove log line inside that population, and the overlay's captured paths.
The `sync` step compares them and fails instead of returning a short delta:

| Mismatch | Meaning | Result |
|---|---|---|
| A logged would-write/would-remove path was not captured | the path would change, the measurement cannot see it | `gate="failed"`, detail `cannot measure: <paths>`, exit 4 |
| A captured write is not in the would-be baseline | the file would be written, then omitted from the baseline | same |
| The coverage facts are missing/unresolvable | completeness cannot be claimed | same (`<coverage facts unavailable>`) |

The invariant covers both directions per measured path, so a new writer cannot
silently under-report: either it records (or writes through `write_checked`), or
its action line is detected. What it cannot cover: a writer that writes a
generated file with no write/remove action line **and** no overlay record — such
a write leaves no trace on either side. `context-hashes.json` is derived from
computed content rather than written files, so its chokepoint is pinned by the
`B1` tests instead. Implementation: `scripts/lib/measure_coverage.py` (producer)
and `rebaseline_sync_measure._coverage_gaps` (verdict).

The seven writers named by the second review are measured: the shared skills
index is read overlay-aware and unions with earlier pending writes (C1), a
created skill *directory* is enumerated by its pending writes (C2), `hooks/lib/`
records its index and its stale-file unlink (C3), `docs/issue-labels.md` and the
tracker templates record their computed content (C4), a created
`rules/speech-mode.md` enters the would-be index (C5), a skill deactivation
records one removal per file including `additional_files` (C6). A stored key
that vanished from the payload because its provider is no longer **active**
counts as CHANGED, not UNKNOWN (C7): a tree-less checkout with a git-visible
provider deactivation reports those keys instead of swallowing them.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | OK. Write mode: changes applied and gate-conformant. Check-only: no drift. |
| 1 | Check-only only: drift present (listed in the report). |
| 2 | Usage / preflight error: missing `--reason`, missing config, dirty rebaseline artifacts, unknown step, or disabled tmp sink. No write. |
| 3 | Diff-gate violation (unexpected file or key). All touched files restored byte-exact. |
| 4 | A step subprocess failed (non-zero from render / `sync.py`). Restored byte-exact. |
| 5 | Post-verification red (a targeted pin test failed). Changes remain; log records `verify: failed`. |
| 6 | Residual drift in the second check-only pass (idempotency broken). Changes remain; report lists `RESIDUAL`, log records `idempotency: failed`. Verification and logging still run. |

When both 5 and 6 apply, 5 wins.

## Diff gate

The gate is a **convention boundary against accidental mis-writes, not a
security boundary**. It compares against the preflight dirty set:

- Uncommitted source changes (templates, rules, config) are the baseline and
  are **not** violations — they define the rebaseline scope.
- The expected set is the union of the artifact allowlist, the stems derived
  from sources changed against `--base`, and explicit `--expect` /
  `--expect-key` globs.
- Sources without a stem mapping (e.g. `config/**`, `scripts/lib/**`) allow no
  keys automatically: pass `--expect-key` explicitly (fail-closed).
- Any changed file or changed JSON hash key outside the expected set is a
  violation: exit 3 and byte-exact rollback of everything the helper touched.
  `tests/test_opencode_v2_surface.py` is checked linewise — only edits to the
  `_FIXTURE_TREES` lines are accepted.

Hand-maintained golden files (slimming/compact goldens,
`topology-golden/schema-property-paths.json`, ceiling tables) are never written
by the helper. They are report-only and may remain dirty as input.

## Log

`python3 scripts/rebaseline.py --reason ...` appends exactly one JSON line per
changing run to `.meta-config/rebaseline-log.jsonl` (tracked, append-only,
outside `tests/fixtures/` so the AC-T4 digests are unaffected):

```json
{"ts": "...", "reason": "...", "base": "origin/main", "head": "...", "steps": ["ac01"], "changed_files": ["..."], "changed_keys": ["..."], "gate": "ok", "verify": "ok", "idempotency": "ok"}
```

No log line is written for check-only runs or write runs with zero changes.

## Scratch and tmp sink

Snapshots and scratch artifacts live in the repository tmp sink (`.tmp/`,
resolved via `resolve_tmp_paths`), never in the system temp directory
(repo containment). If the sink is disabled, the helper exits 2 instead of
falling back to an uncontrolled location. The scratch directory
(`.tmp/rebaseline`) is removed after a run without error (exit 0, or exit 1
in check-only mode); error exits keep it for diagnosis.

pytest detectors run with `-p no:cacheprovider` and an explicit
`--basetemp=<resolved pytest basetemp>-rebaseline`, a sibling of the
project's pytest basetemp (never below it: pytest wipes a basetemp before each
run). It lies outside the repository only while
`repo_containment.tmp-sink.system-temp-exception` covers pytest; otherwise it
sits next to `<sink>/pytest`. Without a loadable config or resolvable
location the detectors keep pytest's default and the report carries a
`WARNING`.

## Notes

- To document the command in the `conventions` skill, add a reference in the
  howto/docs only. The skill source is generated; editing a template source
  would itself require a rebaseline. That reference is deferred to a follow-up
  change with the released helper (spec OF-7).
