---
pipeline_stages:
  implement: 2   # Stage `implement` (plan-driven) -> Step 2 (command file); Tasks 2/4/5 sind Implementierungs-Tasks
status: geplant
date: 2026-12-06
rev: 1
spec-id: SPEC-handoff-command-2026-12-06
klasse: M (9 Dateien, inkl. 2 Rebaseline-Artefakte)
base-commit: 2c595183
branches:
  - feat/handoff-command-2026-12-06
closes:
  - "#1405"
refs:
  - "#1237"
  - "#1475"
---

# `/handoff` Command (2026-12-06) — Implementation Plan

> Status: **geplant**, Rev. 1. Spec `APPROVED` Rev. 1.2.
> **Ein PR**: `feat/handoff-command-2026-12-06`. **Einziger PR des Batches mit
> Rebaseline** (ac01 + AC-T4).
> **Precondition (bindend):** der Branch wird auf **post-PR-2 `main`** rebased,
> bevor der Rebaseline läuft — der Preflight prüft
> `tests/test_opencode_v2_surface.py` zeilenweise
> (`scripts/lib/rebaseline_pipeline.py:99-116`), und PR-2 schreibt dort
> Test-Bodies um.

**Goal:** Ein generischer Slash-Command `/handoff`, der read-only den echten
Arbeitszustand in **einen** kopierbaren Markdown-Block serialisiert, mit sechs
Sektionen, Referenzierung statt Duplikation der Regeln, und expliziten Gaps.

**Architecture:** Prompt-only Command (`allowed-tools` ohne `Agent`, kein
`requires_roles`). Alle Pfade über `ARTIFACT_*`-Variablen, nie als Literal.
Eine Datei-Wirkung: `{{ARTIFACT_SCRATCH_DIR}}/handoff-<date>.md`. Der
Rebaseline ist nötig, weil ein neuer Command in sieben Provider-Command-Ablagen
rendert und die Managed-Indizes plus `generated-file-hashes.json` bewegt.

**Tech Stack:** Markdown-Command mit YAML-Frontmatter; `scripts/rebaseline.py`
(#1237); pytest.

**Spec:** docs/specs/2026-12-06-handoff-command-spec.md

## Global Constraints

- **Naiver Rebaseline-Aufruf scheitert** (Exit 3 + Rollback):
  `derive_expected_stems` (`scripts/lib/rebaseline.py:191-208`) hat keinen
  Stem für `commands/`, und `CLASS_ALLOWLIST` (`:178-189`) deckt den Pfad
  nicht ab.
- **Zwei Läufe:** Lauf 1 (nur Command-Datei im Baum) mit
  `--expect`/`--expect-key`; Lauf 2 (Doku/CHANGELOG) danach.
- **Drei Index-Ebenen-Globs** nötig: `*/commands/.agent-meta-managed` (5×),
  `*/prompts/.agent-meta-managed` (Copilot, `hashes.json:541`),
  `*/prompts/.agent-meta-commands-managed` (Continue,
  `ai-providers.yaml:674`, `hashes.json:372`).
- **`--check-only` ist für die `generated-file-hashes.json`-Keys blind**
  (#1475: `rebaseline_pipeline.py:218`, `:190-194`). AC-1405.10 stützt sich
  deshalb zusätzlich auf die `--json`-Ausgabe des **Write**-Laufs.
- **Erst Schreiblauf, dann Kommentarblock** über `_FIXTURE_TREES` (der
  Preflight prüft diese Datei zeilenweise).
- **Kein Pfad-Literal** im Command-Body (`rules/1-generic/artifact-locations.md:66-67`).
- Kein `isolation: "worktree"`.

## File Structure

- **Create:** `commands/1-generic/handoff.md` — der Command.
- **Create:** `tests/test_handoff_command.py` — Struktur/Snapshot-Test.
- **Create:** `docs/howto/handoff.md` — Kurzanleitung.
- **Modify:** `docs/api/slash-commands.md` — Tabellenzeile.
- **Modify:** `docs/guides/features/commands.md` — Tabellenzeile im
  Framework-Commands-Block.
- **Modify:** `README.md` — `:682` Zähler + `:684-688` Aufzählung + Doku-Index.
- **Modify:** `CHANGELOG.md` — `[Unreleased]`-Eintrag (Pflicht:
  `crossrefs.changelog-missing-entry`).
- **Modify:** `tests/fixtures/ac01-baseline/hashes.json` — Rebaseline-Output
  (1232 → 1239 Keys).
- **Modify:** `tests/test_opencode_v2_surface.py` — `_FIXTURE_TREES`-Digest
  (Rebaseline-Output).

---

### Task 1: Struktur-Test als Vertrag (fail)

**Files:** Create: `tests/test_handoff_command.py`
**Interfaces:** Consumes: `commands/1-generic/handoff.md` (existiert noch
nicht), `check_command_frontmatter` (`scripts/lib/consistency/commands.py`).
Produces: der Struktur-Vertrag.
- [ ] Step 1: Frontmatter-Assertions: `description` nicht leer;
  `allowed-tools` ist eine Liste; **kein** `Agent` darin; **kein**
  `requires_roles`; `argument-hint` vorhanden.
- [ ] Step 2: Body enthält `$ARGUMENTS` und alle sechs Überschriften in
  Soll-Reihenfolge (`## Repo state`, `## Work state`, `## Plan state`,
  `## Framework obligations`, `## Next steps`, `## Gaps`).
- [ ] Step 3: Body nutzt `{{ARTIFACT_SCRATCH_DIR}}`, `{{ARTIFACT_PLANS_DIR}}`,
  `{{ARTIFACT_SPECS_DIR}}`; enthält **kein** Literal `.tmp/`, `docs/plans/`,
  `docs/specs/`.
- [ ] Step 4: Body verbietet `git commit` / `git push` / `git branch` und
  Schreiben nach `.meta-viz/`; referenziert `AGENTS.md` und `rules/`.
- [ ] Step 5: Keine absoluten Host-Pfade (`/home/`, `C:\\`, `/Users/`), kein
  `***`, kein fremder Repo-Slug.
- [ ] Step 6: Listing in `docs/api/slash-commands.md`,
  `docs/guides/features/commands.md`, `README.md`, `CHANGELOG.md`.
- [ ] Step 7: `python3 -m pytest tests/test_handoff_command.py -q` ⇒ rot.
- [ ] Step 8: Commit `test: pin the handoff command contract (#1405)`.

### Task 2: Command schreiben (pass)

**Files:** Create: `commands/1-generic/handoff.md`
**Interfaces:** Consumes: `ARTIFACT_*`-Variablen
(`scripts/lib/standalone.py:337-348`, `scripts/lib/config.py:3128-3132`);
Template-Substitution (`scripts/lib/commands.py:384-386`).
Produces: der Command.
- [ ] Step 1: Frontmatter mit `description`, `allowed-tools: ["Bash", "Read",
  "Glob", "Grep", "Write"]`, `argument-hint: "[focus area or empty for full state]"`.
- [ ] Step 2: Sechs Sektionen; `## Framework obligations` nennt Pfade
  (`AGENTS.md`, `rules/1-generic/*.md`) und die `commit.trailers` **wörtlich**;
  Plan-/Spec-Pfade als `{{ARTIFACT_PLANS_DIR}}`/`{{ARTIFACT_SPECS_DIR}}`.
- [ ] Step 3: Eine Schreibwirkung: `{{ARTIFACT_SCRATCH_DIR}}/handoff-<YYYY-MM-DD>.md`;
  explizite Verbote (`git commit`, `git push`, `git branch`, `.meta-viz/`).
- [ ] Step 4: `## Gaps`-Regel: fehlende Daten benennen, nie schätzen.
- [ ] Step 5: `python3 -m pytest tests/test_handoff_command.py -q` ⇒ grün
  (Listing-Assertions noch rot — die kommen in Task 3).
- [ ] Step 6: Commit `feat: add /handoff command (#1405)`.

### Task 3: Doku-Listings

**Files:** Modify: `docs/api/slash-commands.md`,
`docs/guides/features/commands.md`, `README.md`, `CHANGELOG.md`
**Interfaces:** Consumes: nichts. Produces: vollständige Listings.
- [ ] Step 1: `docs/api/slash-commands.md` — Zeile zwischen `/feedback`
  (`:18`) und `/merge` (`:19`).
- [ ] Step 2: `docs/guides/features/commands.md` — Zeile im Block
  `## Verfügbare Framework-Commands`, **vor** dem schließenden `---`.
- [ ] Step 3: `README.md:682` „24 commands" → „25"; `:684-688` Aufzählung;
  `:692-702` Doku-Index um `docs/howto/handoff.md` ergänzen.
- [ ] Step 4: `CHANGELOG.md` `[Unreleased]` — Eintrag, der `handoff` nennt.
- [ ] Step 5: `docs/howto/handoff.md` anlegen (Workflow, Gap-Semantik,
  Abgrenzung zu `/checkpoint`).
- [ ] Step 6: `python3 -m pytest tests/test_handoff_command.py
  tests/test_commands_docs_consistency.py tests/test_release_checklist_texts.py
  tests/test_template_line_duplication.py -q` ⇒ grün.
- [ ] Step 7: Commit `docs: list and document /handoff (#1405)`.

### Task 4: Rebaseline Lauf 1 (Command-Renders)

**Files:** Modify: `tests/fixtures/ac01-baseline/hashes.json`,
`tests/test_opencode_v2_surface.py`, `.meta-config/rebaseline-log.jsonl`
**Interfaces:** Consumes: `scripts/rebaseline.py` (CLI), die
`--expect`/`--expect-key`-Flags (`:33`, `:36`, `:127`).
Produces: 21 bewegte Hash-Keys + neuer AC-T4-Digest.
- [ ] Step 1: Sicherstellen, dass **nur** `commands/1-generic/handoff.md`
  uncommitted ist (Doku/CHANGELOG sind schon committet — kein Dirty-File im
  Gate).
- [ ] Step 2: `python3 scripts/rebaseline.py --dry-run
  --expect 'commands/1-generic/handoff.md'
  --expect-key '*commands/handoff.*'
  --expect-key '*prompts/handoff.*'
  --expect-key '*/commands/.agent-meta-managed'
  --expect-key '*/prompts/.agent-meta-managed'
  --expect-key '*/prompts/.agent-meta-commands-managed'
  --expect-key '*/.meta-config/generated-file-hashes.json'`
  ⇒ Exit 0, kein `unexpected file`/`unexpected key`, kein Dirty-Preflight.
- [ ] Step 3: Derselbe Aufruf ohne `--dry-run`, plus
  `--reason "#1405 add /handoff command"` ⇒ Exit 0.
- [ ] Step 4: `--json`-Ausgabe des Write-Laufs prüfen: genau **21** Keys
  (7 Renders + 7 Index + 7 `generated-file-hashes.json`).
- [ ] Step 5: `git diff -- tests/fixtures/ac01-baseline/hashes.json` prüfen:
  nur `*/commands/handoff.*`, `*/prompts/handoff.*`, die drei
  Index-Namensformen, `*/.meta-config/generated-file-hashes.json`; **keine**
  Agenten-Renders, kein `slimming-golden`/`compact-golden`.
- [ ] Step 6: `python3 -m pytest tests/test_ac01_render_identity.py
  tests/test_opencode_v2_surface.py -q` ⇒ grün.
- [ ] Step 7: Commit `chore: rebaseline AC-01/AC-T4 for /handoff (#1405)`.

### Task 5: Kommentarblock + Abschluss

**Files:** Modify: `tests/test_opencode_v2_surface.py` (nur Kommentar),
keine weiteren.
**Interfaces:** Consumes: nichts. Produces: dokumentierter Rebaseline-Grund.
- [ ] Step 1: Kommentarzeile über `_FIXTURE_TREES` (`:5624`) mit
  `# #1405 (2026-12-06): +1 command in 7 providers (7 new renders, 3 index
  shapes, 7 generated-file-hashes keys); ac01-baseline re-pinned` —
  **nach** dem Schreiblauf.
- [ ] Step 2: `python3 -m pytest tests/test_opencode_v2_surface.py -q` ⇒ grün
  (der Kommentar ist digest-irrelevant, die Datei wird nicht gehasht).
- [ ] Step 3: `python3 scripts/sync.py --check` ⇒ Exit 0.
- [ ] Step 4: `python3 scripts/sync.py --validate` ⇒ Exit 0.
- [ ] Step 5: `python3 scripts/rebaseline.py --check-only` ⇒ Exit 0
  (**plus** die 21-Key-Evidenz aus Task 4 Step 4, weil `--check-only` die
  `generated-file-hashes.json`-Keys nicht messen kann — #1475).
- [ ] Step 6: `python3 -m pytest tests/test_handoff_command.py
  tests/test_commands_docs_consistency.py tests/test_ac01_render_identity.py
  tests/test_opencode_v2_surface.py tests/test_rebaseline_helper.py
  tests/test_template_line_duplication.py -q` ⇒ grün.
- [ ] Step 7: Commit `chore: document the /handoff rebaseline (#1405)`.
- [ ] Step 8: PR-Body: `Closes #1405`; Deviation-Absätze (R6: `--check-only`
  blind für gfh-Keys, #1475; R7: sieben nicht acht Provider; R5: zwei
  Wildcard-Literale aus PR-1, hier nicht relevant).

## Self-Review

- **AC-Abdeckung:** AC-1405.1 → Task 2; .2 → Task 2+1; .3 → Task 1 Step 2;
  .4 → Task 1 Step 4; .5 → Task 1 Step 5; .6 → Task 3; .7 → Task 3 Step 6;
  .8 → Task 3 Step 3+5; .9 → Task 3 Step 6; .10 → Task 4; .11 → Task 4 Step 3;
  .12 → Task 3 Step 6 (`test_template_line_duplication.py`).
- **Jeder Task hat einen Test**; Task 4/5 messen gegen AC-01/AC-T4.
- **Traceability:** `SPEC-handoff-command-2026-12-06` ↔ Tasks 1-5 ↔ ACs.
- **Kein Placeholder.**

## Trace-Anker

spec-id: SPEC-handoff-command-2026-12-06
