---
pipeline_stages:
  implement: 2   # Stage `implement` -> Task-Übersicht row 2 (task-2, developer); erster Implementierungs-Task nach dem INDEX-Schritt
status: entwurf
date: 2026-12-30
rev: 1
spec-id: SPEC-status-command-2026-12-30
klasse: XL (Architectural; ~24–30 Dateien inkl. Tests, Doku, Rebaseline; Spec-Kopf)
issue: "#1720"
refs:
  - "#1672"
  - "#1357"
  - "#1773"
  - "#681"
---

# Agent-Status-Reporter (`/status` + `sync.py --agent-status`) Implementation Plan

> Status: Entwurf (2026-12-30), Rev. 1 — **Pre-Approval-Entwurf, nicht ausführbar.**
> Spec: Rev. 4, Stand `Status: Entwurf (2026-12-30)`; Design: Rev. 4, Stand `Entwurf`.
> **Approval Gate (bindend, Spec AC-STATUS-26):** Dieser Plan ist ein Planungsentwurf für die
> Nutzer-Entscheidung. Weder Plan-Ausführung noch Implementierung starten, bevor (1) der Nutzer
> die Spec explizit freigibt (`> Status: APPROVED (YYYY-MM-DD)`) und (2) **Q1–Q9** entschieden sind;
> **Q2 ist bindende Freigabebedingung** und AC-STATUS-25 bleibt bis dahin bedingt. Alle
> Checkboxen bleiben bis zum Gate offen. `--validate-spec-plan` meldet für dieses Paar bis zur
> Freigabe erwartungsgemäß `spec_plan_approval_marker` (ERROR, Spec nicht APPROVED) ohne Gate-
> Wirkung vor der Freigabe (Spec R10).
> Kein Worktree (`isolation: "worktree"` verboten); keine Implementierung und kein Commit durch
> den Planner.

**Goal:** Ein read-only Aggregator (`scripts/lib/status_view.py`) führt Checkpoint-Store,
Progress-Store, Plan-Ledger, Handoff/Rehydrate und Viz-Events fail-soft zu einem
`StatusSnapshot` zusammen; ein CLI-Modus (`sync.py --agent-status`) und ein dünner prompt-only
Command (`commands/1-generic/status.md`) rendern ihn als `table | list | compact | json` mit
`summary | normal | full`.

**Architecture:** Neue reine Read-only-Bibliothek ohne Provider- oder Schreiblogik; CLI-Fassade
über `_build_context` mit `_STDOUT_CLEAN_MODES` und `allow_setup=False`; Top-Level-Config-Block
`agent_status` ohne Schema-`default`-Keywords; Provider-Parität allein über das Capability-Flag
`commands`; Rebaseline in zwei Läufen (Command zuerst, Doku/CHANGELOG danach).

**Tech Stack:** Python 3.9-kompatibel (Stdlib + bestehende Repo-Module, PyYAML nur über
bestehende Loader), pytest, Markdown/GFM, JSON Schema, `scripts/rebaseline.py`.

**Spec:** docs/specs/2026-12-30-status-command-spec.md
**spec-id:** `SPEC-status-command-2026-12-30`
**Design:** docs/specs/2026-12-30-status-command-design.md

**Estimated effort:** Die konkrete Schätzung je Task liefert `effort-estimator` bei der
Ausführung; hier referenziert wird nur die Spec-Klassifikation **XL / Architectural**
(~24–30 Dateien, Spec-Kopf) mit vier Phasen/PRs.

**Annahmen bis User-Entscheidung (Q1–Q9, empfohlene Defaults aus der Spec):**
- Q1 = **C** (geteilte read-only Bibliothek + CLI + Command) — trägt Tasks 2–8; Option A/B
  würde die Aufgabenliste ungültig machen.
- Q2 = **A** (Event-Kadenz über bestehenden Orchestrator-Vertrag, nur Call-/Renderer-Nutzung
  `--agent-status --format compact` dokumentieren/testen, keine Template-/Snippet-Änderung) —
  hängt an Task 11; Q2=B/C ändert nur Task 11 (Abweichungsdoku + Verweis an #1672). **Ohne
  Q2-Entscheidung keine Freigabe.**
- Q3 = **A** (Top-Level `agent_status` mit `liveness`-Unterblock) — Task 6/7.
- Q4 = **A** (`--agent-status` exklusiv mit `--session`/`--all`/`--format`/`--detail`) — Task 7.
- Q5 = **A** (unbekannte/fehlende Task-Klasse: 10 min soft / 15 min hard) — Task 2/3.
- Q6 = **A** (unbekannter Status → leere Zelle + `SourceGap`, kein Fallback auf `running`) —
  Task 2/3.
- Q7 = **A** (Default-Scope `current`, neueste Session) — Task 3/7.
- Q8 = **A** (nur lokale Artefakt-Timestamps, keine Provider-API) — Task 3/5.
- Q9 = **A** (neues Modul `scripts/lib/status_view.py`, `collect_status` ohne Aktionen) —
  Task 2–5.

**Re-planning:** Nach Freigabe/Entscheidung Q1–Q9, nach PR-2 (Bibliothek) und vor dem Rebaseline
gegen `main` prüfen: Annahmen, Dateipfade, Zeilennummern und Rebaseline-Globs erneut verifizieren;
Plan aktualisieren statt einfrieren.

## Global Constraints

- **Execution Gate:** Implementierung erst nach `Status: APPROVED (YYYY-MM-DD)` der Spec und
  Entscheidung von Q1–Q9 inklusive Q2 (AC-STATUS-26). Der Plan wird ohne dieses Gate nicht
  dispatcht; der Planner implementiert nichts.
- **Routing:** Alle Implementierungs-, Review- und Commit-Loops laufen über den `orchestrator`;
  der Main Chat reicht nur den Brief ein und dispatcht keine Worker direkt.
- **Provider-agnostisch:** Kein Provider-Name und kein `if provider ==` in
  `scripts/lib/status_view.py`, im `--agent-status`-Handler und in `commands/1-generic/status.md`;
  Command-Rendering hängt allein am Capability-Flag `commands` (`config/provider-capabilities.yaml`).
- **Kein #1672:** keine Aktion (kein Interrupt/SendMessage/TaskStop/send_input/close_agent), kein
  Rescue, kein Daemon/Poller/Timer; kein neuer Agent, keine neue Rolle, kein `requires_roles`;
  keine Usage-Skill-Änderung (`.opencode/skills/`, `.gemini/skills/`); keine Änderung an
  `scripts/lib/progress.py`, Agent-Templates oder `snippets/orchestrator/status-table.md`.
- **Read-only:** `status_view` schreibt nie (keine direkten Write-/Lock-/mkdir-/Subprocess-APIs;
  transitiver `write_atomic`-Import in `lib.progress` ist zulässig); `--agent-status` setzt
  `ctx.read_only=True`, keine Schema-Writes, kein Setup-Wizard, keine `.meta-viz/`-Writes.
- **Python 3.9-Kompatibilität (Präzedenz #1357):** `from __future__ import annotations` in
  `status_view.py`; `typing.Optional/Tuple/List`; kein PEP-604 (`X | Y`), kein `datetime.UTC`,
  kein `zip(strict=)`; nur Stdlib und bestehende Repo-Module, keine externen Dependencies.
- **`VERSION` bleibt unverändert;** `CHANGELOG.md` erhält nur den `[Unreleased]`-Eintrag.
- **Tests:** gezielt je Datei mit externem Basetemp:
  `python3 -m pytest <testdatei> --basetemp=/var/tmp/pytest-agent-meta -q`; Fixture-basiert,
  kein `gh`, kein Netz, keine echten Provider-/Subprozessaufrufe. Volle Suite und
  `python3 scripts/sync.py --validate` laufen **nur in CI**, nie lokal als Task-Gate (#1357).
- **Kein Worktree:** kein `isolation: "worktree"`; Feature-Branch statt `main` (Branch-Guard).
- **Scope/Parallelität:** jede Änderung nur in den deklarierten `Files:`; Scope-Lock
  `scripts/check_plan_scope.py`/`scripts/check_plan_refs.py`; `max-parallel-agents: 4` laut
  `.meta-config/project.yaml`; keine Parallelitätsbehauptung ohne disjunkte `Files:`-Mengen.
- **Rebaseline-Fallen (Spec IC-7):** `commands/` ist nicht in `CLASS_ALLOWLIST` und
  `derive_expected_stems` mappt es nicht; Lauf 1 nur mit Command-Datei im Baum und engen
  `--expect`/`--expect-key`; Lauf 2 (Doku/CHANGELOG) danach ohne Doku-Pfade in `--expect`;
  `--check-only` ist für `generated-file-hashes.json`-Keys blind (#1475), Beweis zusätzlich
  über Write-`--json`; genau eine neue Log-Zeile mit `"reason": "#1720 …"`.

## File Structure

- Modify: `docs/INDEX.md` — Stage (a) in PR-1 (Spec-/Design-/Plan-Zeilen, Zähler, `Stand`) und Stage (b) in PR-4 (Howto 8→9, `Stand`).
- Create: `scripts/lib/status_view.py` — Read-only Aggregator/Renderer (IC-1, IC-2).
- Create: `tests/test_status_view.py` — Pins für IC-1/IC-2, Schema-Block, Read-only-/Scope-/Provider-Guards.
- Modify: `config/project-config.schema.json` — Top-Level-Block `agent_status` (IC-5).
- Modify: `scripts/lib/cli_commands.py` — `_build_context(..., *, allow_setup=True)`-Hook (M-2).
- Modify: `scripts/sync.py` — Flags, `_STDOUT_CLEAN_MODES`, Validator, Handler, `_MODE_HANDLERS` (IC-3).
- Create: `tests/test_agent_status_cli.py` — CLI-Pins inkl. Stdout-Purity, M1/M2, Exit-Codes.
- Create: `commands/1-generic/status.md` — Prompt-only Command `/status` (IC-4).
- Create: `tests/test_status_command.py` — Command-Struktur, Doku-Pins, Provider-Matrix, Q2-Pin.
- Modify: `tests/fixtures/ac01-baseline/hashes.json` — Rebaseline-Hash-Keys (Lauf 1).
- Modify: `tests/test_opencode_v2_surface.py` — `_FIXTURE_TREES`-Digest (Rebaseline-Output).
- Modify: `.meta-config/generated-file-hashes.json` — Root-Hash-Sidecar (Rebaseline-Output).
- Modify: `.meta-config/rebaseline-log.jsonl` — genau eine neue Zeile mit `"reason": "#1720 …"`.
- Modify: `docs/api/slash-commands.md` — Zeile `/status` alphabetisch.
- Modify: `docs/guides/features/commands.md` — Zeile `/project:status` im Framework-Block.
- Modify: `README.md` — Command-Zähler 26→27, `/status` in Aufzählung, Howto-Link.
- Modify: `docs/api/cli-reference.md` — Abschnitt `--agent-status` inkl. Provider-×-`commands`-Matrix.
- Create: `docs/howto/agent-status.md` — Kurzanleitung, CLI-Fallback, Matrix, Liveness-Grenzen, Q2-Abschnitt.
- Modify: `CHANGELOG.md` — Eintrag unter `[Unreleased]`.

## Parallelisierungs-Matrix

```mermaid
flowchart TD
  W1["Welle 1 — 1 Task"] --> W2["Welle 2 — 1 Task"]
  W2 --> W3["Welle 3 — 1 Task"]
  W3 --> W4["Welle 4 — 1 Task"]
  W4 --> W5["Welle 5 — 1 Task"]
  W5 --> W6["Welle 6 — 1 Task"]
  W6 --> W7["Welle 7 — 1 Task"]
  W7 --> W8["Welle 8 — 1 Task"]
  W8 --> W9["Welle 9 — 1 Task"]
  W9 --> W10["Welle 10 — 1 Task"]
  W10 --> W11["Welle 11 — 1 Task"]
  W11 --> W12["Welle 12 — 1 Task"]
```

| Welle | Tasks | parallel_with | conflicts_with | Batch-Größe |
|---|---|---|---|---|
| 1 | task-1 | — | — | 1 |
| 2 | task-2 | — | — | 1 |
| 3 | task-3 | — | — | 1 |
| 4 | task-4 | — | — | 1 |
| 5 | task-5 | — | — | 1 |
| 6 | task-6 | — | — | 1 |
| 7 | task-7 | — | — | 1 |
| 8 | task-8 | — | — | 1 |
| 9 | task-9 | — | — | 1 |
| 10 | task-10 | — | — | 1 |
| 11 | task-11 | — | — | 1 |
| 12 | task-12 | — | — | 1 |

Keine `parallel_with`-Behauptung: alle Tasks hängen über gemeinsame Dateien oder die strikte
Doku-/Rebaseline-Reihenfolge zusammen (Batch-Größe 1 ≤ `max-parallel-agents: 4`).

## Phasen- und PR-Grenzen

Eine Phase ist genau ein PR; Phasen laufen hier sequentiell (geteilte Dateien und
Rebaseline-/INDEX-Reihenfolge).

| Phase | PR | Tasks | Gate |
|---|---|---|---|
| P1 | PR-1 | task-1 | Spec/Design/Plan-PR; `task-1` success, `doc-index-check.py` Exit 0, `Verification:` beobachtet, kein offener Befund |
| P2 | PR-2 | task-2, task-3, task-4, task-5 | Bibliothek read-only grün; alle Tasks success, jede `Verification:` beobachtet, kein offener Befund |
| P3 | PR-3 | task-6, task-7 | Schema + CLI grün; alle Tasks success, jede `Verification:` beobachtet, kein offener Befund |
| P4 | PR-4 | task-8, task-9, task-10, task-11, task-12 | Command + Rebaseline Lauf 1 + Doku + INDEX Stage (b) + Lauf 2; alle Tasks success, `doc-index-check.py`/`sync.py --check`/`rebaseline.py --dry-run` Exit 0, 21-Key-Beleg, kein offener Befund |

## Task-Übersicht

| # | Task | Agent | Phase | Depends on | Parallel with | Conflicts with | Commit |
|---|---|---|---|---|---|---|---|
| 1 | INDEX Stage (a): Spec/Design/Plan-Zeilen | documenter | P1 | — | — | — | `docs: index status workflow artifacts (#1720)` |
| 2 | `status_view` Kern: Config, Vokabular, Liveness | developer | P2 | task-1 | — | — | `feat(status): add config, vocabulary and liveness core (#1720)` |
| 3 | `status_view` Adapter, Präzedenz, Session-Wahl | senior-developer | P2 | task-2 | — | — | `feat(status): aggregate checkpoint, ledger, progress, handoff and viz (#1720)` |
| 4 | `status_view` Renderer (Formate, Detail, JSON) | developer | P2 | task-3 | — | — | `feat(status): render snapshots in four formats and details (#1720)` |
| 5 | Read-only-/Scope-/Provider-Guards | tester | P2 | task-4 | — | — | `test(status): pin read-only and provider-agnostic guards (#1720)` |
| 6 | Schema-Block `agent_status` + Fill-Defaults-Pin | developer | P3 | task-5 | — | — | `feat(config): add agent_status schema block (#1720)` |
| 7 | CLI `--agent-status` inkl. M1/M-2/M2 | senior-developer | P3 | task-6 | — | — | `feat(cli): add read-only --agent-status mode (#1720)` |
| 8 | Command `/status` + Struktur-Tests | developer | P4 | task-7 | — | — | `feat(command): add /status slash command (#1720)` |
| 9 | Rebaseline Lauf 1 (Command, 21 Keys) | senior-developer | P4 | task-8 | — | — | `chore: rebaseline AC-01 for /status command (#1720)` |
| 10 | Doku-Listings, Howto, CLI-Referenz, CHANGELOG | documenter | P4 | task-9 | — | — | `docs: document /status command and --agent-status CLI (#1720)` |
| 11 | Q2-Proaktivität bedingt (Annahme Q2=A) | documenter | P4 | task-10 | — | — | `docs: document Q2 proactive status usage (#1720)` |
| 12 | INDEX Stage (b) + Rebaseline-/PR-Gate Lauf 2 | documenter | P4 | task-11 | — | — | `docs: index /status howto and verify post-docs baseline (#1720)` |

### Task task-1: INDEX Stage (a) — Spec, Design und Plan registrieren

**Agent:** documenter
**Files:**
- Modify: `docs/INDEX.md` — zwei Spec-/Design-Zeilen nach der letzten 2026-12-Zeile, Plan-Zeile, Zähler und `Stand`
**Interfaces:** IC-6 (a). **Produces:** `## specs (163)` → `(165)`, `## plans (153)` → `(154)`, drei Index-Zeilen für `docs/specs/2026-12-30-status-command-design.md`, `docs/specs/2026-12-30-status-command-spec.md`, `docs/plans/2026-12-30-status-command-plan.md`, `Stand`-Zeile per `--fix --write`. **Consumes:** bestehende Index-Struktur (`docs/INDEX.md:1-9,89,269,326`), `scripts/doc-index-check.py`.
**Depends on:** —
**Parallel with:** —
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Verification:** `python3 scripts/doc-index-check.py` → Exit 0; `rg -n '## specs \(165\)|## plans \(154\)|2026-12-30-status-command-(design|spec|plan)' docs/INDEX.md` → Zähler und drei Zeilen gefunden; `git status --short docs/INDEX.md` → nur diese Datei geändert
- [ ] Step 1: **Gate zuerst:** prüfen, dass die Spec `Status: APPROVED (YYYY-MM-DD)` trägt und Q1–Q9 inklusive Q2 entschieden sind; sonst Task nicht starten (Global Constraint Execution Gate).
- [ ] Step 2: **Index-Zeilen ergänzen:** im 2026-12-Block nach der letzten Zeile (`docs/INDEX.md:326`) Design und Spec mit Status `Entwurf` (später `APPROVED (YYYY-MM-DD)` gemäß Dateikopf) und Datum `2026-12-30` eintragen; Plan-Zeile im `plans`-Block ergänzen; Zähler `## specs (163)` → `(165)`, `## plans (153)` → `(154)`.
- [ ] Step 3: **Stand neu berechnen:** `python3 scripts/doc-index-check.py --fix` (Plan) → dry-run keine offenen Punkte; dann `python3 scripts/doc-index-check.py --fix --write`; danach `python3 scripts/doc-index-check.py` → Exit 0.
- [ ] Step 4: **Live-Verifikation:** `rg`/`git status`-Befehle aus `Verification:` ausführen; Ergebnis als `verified: … → …` im Ledger notieren.
- [ ] Step 5: Commit `docs: index status workflow artifacts (#1720)`.

### Task task-2: `status_view` Kern — Konstanten, Dataclasses, Config-Resolver, Vokabular, Liveness

**Agent:** developer
**Files:**
- Create: `scripts/lib/status_view.py` — Konstanten, frozen Dataclasses, Config-Resolver, Normalizer, Liveness-Klassifikation
- Create: `tests/test_status_view.py` — Unit-Fixtures/Pins für IC-1/IC-2-Kern
**Interfaces:** IC-1/IC-2 (Kern). **Produces:** `FORMATS`, `CONFIG_FORMATS`, `DETAILS`, `CADENCES`, `LIVENESS_STATES`, `SOURCES`, `GAP_KINDS`; frozen `SourceGap.to_dict()`, `AgentStatusRow.to_dict()`, `StatusSnapshot.to_dict()`, `AgentStatusConfig`; `resolve_agent_status_config(config: object = None) -> AgentStatusConfig`; `normalize_agent_status(raw: object) -> Optional[str]`; `classify_liveness(status: Optional[str], last_activity: Optional[datetime], *, now: datetime, threshold_minutes: int, dead_after_minutes: Optional[int] = None, terminal_signaled: bool = False, liveness_enabled: bool = True) -> str`; Klassen-Tabelle S→(10,15), M→(20,30), L/XL→(60,90) und Q5-Default 10/15. **Consumes:** `lib.progress.STATUSES`, `lib.progress.STATUS_ALIASES` (kein `normalize_status`), Stdlib `dataclasses/typing/datetime/time`; keine Provider-Namen, keine Schreib-/Subprocess-Imports.
**Depends on:** task-1
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_status_view.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Implementierung rot (Collection-Error `ModuleNotFoundError: lib.status_view`), nach Step 2 grün (0 failed); `python3 -m pytest tests/test_status_view.py -k "config or liveness or normalize" --basetemp=/var/tmp/pytest-agent-meta -q` → grün
- [ ] Step 1: **Test zuerst** in `tests/test_status_view.py`: `resolve_agent_status_config`-Defaults (`enabled=True`, `on_demand`, `60`, `table`, `normal`, `liveness_enabled=True`, `stall_after_minutes=None`, `findings=()`), ungültige Werte/`bool` statt `int`/`format="json"`/Nicht-Mapping mit Findings `agent_status.<key>: …; using <default>` und nie `raise`; `normalize_agent_status` Aliase `in_progress`→`running`, `completed`→`done`, `timeout`→`failed`, `-`→`_`, unbekannt→`None`; `classify_liveness`-Reihenfolge (deaktiviert/terminal→`not_applicable`, leer/unbekannt→`unknown`, `running`+Terminal-Signal→`dead`, ohne/naive Zeit oder ungültige Schwelle→`unknown`, > Hard-Deadline→`dead`, > soft→`suspect_stalled`, sonst `alive`); Klassen-Tabelle direkt über `classify_liveness(threshold_minutes=…, dead_after_minutes=…)`; frozen `to_dict()`-Allowlist. Lauf → rot.
- [ ] Step 2: `scripts/lib/status_view.py` mit `from __future__ import annotations`, `typing.Optional/Tuple/List`, Konstanten/Dataclasses exakt nach IC-1, Resolver mit fail-soft Findings, `normalize_agent_status`, `classify_liveness` in der autoritativen Reihenfolge (M-3) und Klassen-Schwellen (M-4) implementieren; `role` bleibt regelbasiert `""`.
- [ ] Step 3: Tests laufen lassen → grün; keine Provider-Literale, keine Schreib-/Lock-/Subprocess-Imports (wird in Task 5 zusätzlich gepinnt).
- [ ] Step 4: **Live-Verifikation:** `Verification:`-Befehle ausführen und `verified: … → …` notieren.
- [ ] Step 5: Commit `feat(status): add config, vocabulary and liveness core (#1720)`.

### Task task-3: `status_view` Adapter, Präzedenz, Session-Auswahl, `collect_status`

**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/status_view.py` — Quell-Adapter, Merge/Präzedenz, Session-Kandidaten, Zähler, `collect_status`
- Modify: `tests/test_status_view.py` — Fixture-Projekt mit allen fünf Quellen, Präzedenz-/Gap-/Zeit-/Session-Fälle
**Interfaces:** IC-2. **Produces:** `collect_status(project_root: Path, config: Optional[dict] = None, *, session_id: Optional[str] = None, scope: str = "current", now: Optional[datetime] = None) -> StatusSnapshot`; interne Adapter `_collect_checkpoints`, `_collect_ledger`, `_collect_progress`, `_collect_handoff`, `_collect_viz`; aware-UTC-Zeitnormalisierung (Epoch/ISO, naive/unparsebar ungültig); Session-Kandidaten (Checkpoint `updated_at`/`created_at`, `viz.list_sessions`, Legacy-`events.jsonl` mit `session_id=None`); `SourceGap` bei fehlender/corrupter/unlesbarer Quelle, `CheckpointPathError`, ungültiger `session_id`; `blocked_reason` aus Checkpoint `status_summary`/`next_step`/`result` bzw. Progress `details`/`impact`; `started_at` als Minimum eigener Zeilen-Records; Plan-Frontmatter-Klasse `_PLAN_CLASS_RE` (`klasse:`/`class:`) für Schwellen; feste Zeilen-Identität/Sortierung. **Consumes:** Kern aus Task 2, `lib.checkpoint` (`CheckpointStore`, `validate_session_id`, `CheckpointPathError`), `lib.progress.read_progress`, `lib.recovery`, `lib.viz` (`read_events`, `list_sessions`), `lib.consistency.spec_plan.parse_task_ledgers`, `lib.plan_identity` (`TASK_HEADER_RE`, `derive_plan_id`, `make_task_ref`).
**Depends on:** task-2
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_status_view.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (`ImportError`/fehlende `collect_status`-Fälle), nach Step 2 grün (0 failed); `python3 -m pytest tests/test_status_view.py -k "collect or session or precedence or blocked or started_at" --basetemp=/var/tmp/pytest-agent-meta -q` → grün
- [ ] Step 1: **Test zuerst** in `tests/test_status_view.py`: Fixture-Projekt mit Checkpoint-, Progress-, Plan-Ledger-, Handoff- und Viz-Dateien (inkl. verschachtelter Subagenten) → getrennte Rows, `sources` alle fünf `ok|empty|unavailable`, keine Exception (AC-2/3); Plan-Ledger-Zähler/`next_task`/`plan_ref` und fehlender Plan → Gap + 0-Zähler (AC-4); Präzedenz Checkpoint > Ledger > Progress > Handoff > Viz + Deviaton-Gap (AC-5); Issue-Vokabular-Mapping und `blocked` ohne Grund → ein `SourceGap(missing)` (AC-6); `classify_liveness`-Fixture-Fälle inkl. `agent_end`/`session_end`-Terminalsignale (AC-7); Fixture-Plan `klasse: M` und `stall_after_minutes`-Override (AC-8); Zeitnormalisierung (Epoch-Float ↔ aware UTC, naive/unparsebar ungültig); Session-Kandidaten/Tie-Break/Legacy `session_id=None` (AC-16); `CheckpointPathError` → `SourceGap(unavailable)`; kein Kandidat → leer + Gaps; ungültige Session-ID → Gap; korrupte JSON-Quelle → Gap statt Crash (AC-10); `role == ""`; `started_at` min eigener Records/keine session-weiten Events. Lauf → rot.
- [ ] Step 2: Adapter und `collect_status` fail-soft implementieren; pro-Quelle-Exception-Isolation; `scope` `current|all`; `now` default aware UTC; kein eigener Progress-Pfad-Resolver (`read_progress` nutzen); keine Schreib-APIs.
- [ ] Step 3: Tests grün; Nachbar-Guard `python3 -m pytest tests/test_progress_view.py tests/test_progress_store.py --basetemp=/var/tmp/pytest-agent-meta -q` → 0 failed.
- [ ] Step 4: **Live-Verifikation:** `Verification:`-Befehle ausführen und `verified: … → …` notieren.
- [ ] Step 5: Commit `feat(status): aggregate checkpoint, ledger, progress, handoff and viz (#1720)`.

### Task task-4: `status_view` Renderer — Formate, Detailgrade, JSON, Kopf

**Agent:** developer
**Files:**
- Modify: `scripts/lib/status_view.py` — `render_status` mit Kopf, Formaten, Detailgraden, JSON
- Modify: `tests/test_status_view.py` — Format-/Detail-/JSON-/Degradations-Pins
**Interfaces:** IC-2. **Produces:** `render_status(snapshot: StatusSnapshot, *, format: str = "table", detail: str = "normal") -> str`; Kopf jeder Ausgabe mit `Scope`, `Session`/`none`, `generated_at`; `table` GFM `Agent | Task | Status | Liveness | Last activity | Result` (`blocked_reason` in `Result`, sonst `result`/`next_step`); `list`; `compact` `<agent> [<status>|<liveness>] <task> (<last_activity>)`; `json` gültiges JSON (`json.dumps(snapshot.to_dict(), ensure_ascii=False)`) mit `scope`, `session_id`, `generated_at`, `plan_ref`, `next_task`, `tasks`, `steps`, `rows` (inkl. `blocked_reason`), `sources`, `gaps`; `Sources`- und `Gaps`-Abschnitt (`none` ohne Lücken); Detail `summary|normal|full` (full zusätzlich `role`, `task_ref`, `started_at`, `source`, `blocked_reason`, Abweichungsquellwerte); unbekanntes Format/Detail fail-soft; keine ANSI-Sequenzen. **Consumes:** `StatusSnapshot`/`AgentStatusRow`/`SourceGap` aus Task 2/3, `to_dict()`.
**Depends on:** task-3
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_status_view.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (Renderer fehlt), nach Step 2 grün (0 failed); `python3 -m pytest tests/test_status_view.py -k "render or json or detail or header" --basetemp=/var/tmp/pytest-agent-meta -q` → grün
- [ ] Step 1: **Test zuerst** in `tests/test_status_view.py`: alle vier Formate inkl. Kopf `Scope`/`Session`/`generated_at`, `Session none` bei Legacy, `table`-Spalten + `blocked_reason` in `Result`, `list`/`compact`-Kernfelder, JSON-Schlüssel und parsebares Objekt (`json.loads`), `Sources`/`Gaps` (mit/ohne Lücken), Detailgrade Unterschiede (`summary` ohne `result`/`started_at`, `normal`, `full` mit `role`/`task_ref`/`started_at`/`source`), unbekanntes Format/Detail ohne Exception (AC-9); keine ANSI-Escapes. Lauf → rot.
- [ ] Step 2: `render_status` rein implementieren; Zell-Sanitization (Zeilenumbrüche/`|`), keine Seiteneffekte.
- [ ] Step 3: Tests grün.
- [ ] Step 4: **Live-Verifikation:** `Verification:`-Befehle ausführen und `verified: … → …` notieren.
- [ ] Step 5: Commit `feat(status): render snapshots in four formats and details (#1720)`.

### Task task-5: Read-only-, Scope- und Provider-Agnostik-Guards

**Agent:** tester
**Files:**
- Modify: `tests/test_status_view.py` — Read-only-Beweis, AST-/Import-Guards, Provider-/Action-/Timer-Guards
- Modify: `scripts/lib/status_view.py` — nur falls ein Guard eine Verletzung aufdeckt (Fix im selben Scope)
**Interfaces:** AC-STATUS-11/23/24/25/21. **Produces:** Beweis-Tests: `collect_status`+`render_status` lassen Baum-Digest/Dateiliste/mtimes unverändert (inkl. `.meta-viz/`); AST-/Import-Prüfung nur für `status_view.py` (kein direkter Write-/Lock-/`mkdir`-/Subprocess-Import/-Aufruf; transitiver `write_atomic`-Import in `lib.progress` zulässig; kein eigener Progress-Pfad-Resolver); keine Provider-Namen/`if provider ==` in `status_view.py`; keine #1672-Aktionen, kein Timer/Thread/Loop/Sleep. **Consumes:** `scripts/lib/status_view.py` (Task 2–4).
**Depends on:** task-4
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_status_view.py --basetemp=/var/tmp/pytest-agent-meta -q` → grün (0 failed, Guards inklusive); `rg -n "provider ==|write_atomic|subprocess|threading|Timer|SendMessage|TaskStop|send_input|close_agent" scripts/lib/status_view.py` → keine Treffer
- [ ] Step 1: **Test zuerst** in `tests/test_status_view.py`: Digest/mtime-Snapshot vor/nach `collect_status`+`render_status`; AST-basierte Import-/Call-Prüfung auf `status_view.py` (Verbotsliste: `write_atomic`, Lock-APIs, `mkdir`, `subprocess`, `os.remove`/`unlink`/`rename`; `read_progress`/`STATUSES`/`STATUS_ALIASES` erlaubt); Provider-Namen-Abwesenheit und `if provider ==`-Verbot; Grep/AST-Guard gegen Aktions-/Daemon-/Timer-Tokens und `while True`/Threads. Lauf → rot oder grün je Guard.
- [ ] Step 2: Guards grün schalten; bei Verstoß `scripts/lib/status_view.py` minimal korrigieren (keine Verhaltensänderung über die Spec hinaus).
- [ ] Step 3: Voller Ziel-Testlauf `python3 -m pytest tests/test_status_view.py --basetemp=/var/tmp/pytest-agent-meta -q` → grün; `rg`-Guard aus `Verification:` → keine Treffer.
- [ ] Step 4: **Live-Verifikation:** `verified: … → …` notieren.
- [ ] Step 5: Commit `test(status): pin read-only and provider-agnostic guards (#1720)`.

### Task task-6: Schema-Block `agent_status` und Fill-Defaults-Identität

**Agent:** developer
**Files:**
- Modify: `config/project-config.schema.json` — Top-Level `agent_status` inkl. `liveness`-Unterblock
- Modify: `tests/test_status_view.py` — Schema-Validierungs- und `_load_schema_defaults`-Pins
**Interfaces:** IC-5, AC-STATUS-13. **Produces:** Schema-Block `agent_status` mit `additionalProperties: false` (Top-Level und `liveness`), `cadence`/`format`/`detail`-Enums, `interval_seconds.minimum: 0`, `liveness.stall_after_minutes` `type: ["integer","null"]`/`minimum: 1`, ohne `default`-Keywords in verschachtelten Properties; Tests für gültige/ungültige Beispielconfigs (`stall_after_minutes: 0` → Schemafehler und Resolver-Finding) und Nicht-Materialisierung durch `_load_schema_defaults`. **Consumes:** `resolve_agent_status_config` (Task 2), `scripts/lib/config.py:_load_schema_defaults`, bestehende `progress.display`-Regel (keine `default`-Materialisierung).
**Depends on:** task-5
**Parallel with:** —
**Conflicts with:** —
**Phase:** P3
**PR:** PR-3
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_status_view.py tests/test_config_unknown_keys.py tests/test_fill_defaults_comments.py tests/test_progress_render.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (Schema-Tests), nach Step 2 grün (0 failed)
- [ ] Step 1: **Test zuerst** in `tests/test_status_view.py`: Schema lädt als JSON; `properties.agent_status` vorhanden, `additionalProperties is False` auf Top-Level und `liveness`; Enums, `interval_seconds.minimum == 0`, `stall_after_minutes` nullable + `minimum == 1`; kein `default`-Key im Block (rekursiv); Schema lehnt unbekannte Keys und `0` ab; `_load_schema_defaults(agent_meta_root)` enthält keinen `agent_status`-Key; Resolver-Finding bei `stall_after_minutes: 0`. Lauf → rot.
- [ ] Step 2: Schema-Block exakt nach IC-5 in `config/project-config.schema.json` ergänzen (Top-Level-Reihenfolge konsistent, keine `default`-Keywords).
- [ ] Step 3: Ziel- und Nachbar-Regression aus `Verification:` laufen lassen → grün.
- [ ] Step 4: **Live-Verifikation:** `verified: … → …` notieren.
- [ ] Step 5: Commit `feat(config): add agent_status schema block (#1720)`.

### Task task-7: CLI `--agent-status` — Flags, Validator, Handler, `allow_setup`-Hook, Exit-Codes

**Agent:** senior-developer
**Files:**
- Modify: `scripts/sync.py` — Parser-Flags, `_STDOUT_CLEAN_MODES`, `_validate_agent_status_flags`, `_handle_agent_status`, `_MODE_HANDLERS`, `_build_context`-Aufruf
- Modify: `scripts/lib/cli_commands.py` — `_build_context(..., *, allow_setup: bool = True)` und Minimal-Context ohne Wizard
- Create: `tests/test_agent_status_cli.py` — CLI-Vertrag inkl. Stdout-Purity, M1/M-2/M2, Exit-Codes, Read-only
**Interfaces:** IC-3, AC-STATUS-14/15/21/23. **Produces:** Parser-Argumente `--agent-status` (`dest="agent_status"`), `--session ID` (default `None`), `--all` (`dest="status_all"`), `--format {table,list,compact,json}`, `--detail {summary,normal,full}`; `"agent_status"` in `_STDOUT_CLEAN_MODES`; `_validate_agent_status_flags(parser, args)` in `main()` nach `_validate_update_models_flags` vor `_normalize_check_dry_run`/`_validate_hash_report_flags` und vor `--scan-staged`/`_build_context`; `_handle_agent_status(ctx)` setzt `ctx.read_only=True`, `ctx.mode="agent-status"`, nutzt `resolve_agent_status_config`/`collect_status`/`render_status`, Config-Missing-Gap, `enabled: false` → stdout leer Exit 0; `_build_context(..., allow_setup=False)` liefert Minimal-`_SyncContext` ohne `run_setup_wizard`/Prompts/Writes, Harness-Guard bleibt aktiv; Exit-Codes 0/1/2/3 wie IC-3. **Consumes:** `status_view.py` (Task 2–4), Schema (Task 6), `_handler_flag_name`, `_STDOUT_CLEAN_MODES`, `_build_context`, `validate_session_id`, `load_effective_config`, `build_variables`.
**Depends on:** task-6
**Parallel with:** —
**Conflicts with:** —
**Phase:** P3
**PR:** PR-3
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_agent_status_cli.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (`ImportError`/unbekannte Flags), nach Step 2 grün (0 failed); `python3 -m pytest tests/test_checkpoint_cli.py tests/test_progress_cli.py tests/test_artifact_status_cli.py tests/test_audit_config_readonly.py --basetemp=/var/tmp/pytest-agent-meta -q` → 0 failed
- [ ] Step 1: **Test zuerst** in `tests/test_agent_status_cli.py` (tmp_path-Fixture-Projekt, `SimpleNamespace`-Ctx bzw. Parser via `from sync import _build_arg_parser`): Ausgabe entspricht `render_status`; `--format`/`--detail`-Override vor Config; `enabled: false` → stdout leer Exit 0; Findings auf stderr; `--format json` → ein einziges parsebares JSON-Objekt ohne Banner; M-2 ohne Config → kein Wizard/Prompt (nicht-TTY, Pipe), keine Writes, Defaults + `SourceGap(source="config", kind="missing")`, Exit 0; `--session`/`--all`/Default-Scope; Exit 2 parametrisiert über **alle** `_MODE_HANDLERS`-Prädikate und alle Early-/Global-/Modifier-Flags (`--clear-cache`, `--test-plugin`, `--update-models`, `--adopt-upstream`, `--render-standalone`, `--admin-only`, `--admin`, `--add-skill`, `--setup`, `--scan-staged`, `--hash-report`, `--init`, `--check`, `--dry-run`, `--json`, `--fail-on-p0`, `--viz`, `--viz-mode`, `--doctor`, `--health`); stray `--session`/`--all`/`--format`/`--detail`; `--session`+`--all`; ungültige Choices; erlaubte Flags `--config`/`--no-local-config`/`--harness` (Guard-Fehler Exit 1), inerte Begleitflags; Validator vor `--scan-staged`/`_build_context`; unsichere Session (`..`, `/`, `\`, absolut) Exit 1 ohne Traceback; Config-Ladefehler Exit 1; fehlender Framework-Checkout Exit 3; self-host M1-Fixture mit abweichendem Schema-Enum: keine Schema-Datei geschrieben, kein Auto-Detect-Banner auf stdout, JSON pur; keine Provider-Literale im Handler. Lauf → rot.
- [ ] Step 2: `cli_commands.py`-Hook und `sync.py`-Änderungen nach IC-3 implementieren (`_STDOUT_CLEAN_MODES`-Zweig nutzt die bestehende `dry_run=True`+`redirect_stdout(stderr)`-Mechanik; `allow_setup=not getattr(args, "agent_status", False)`).
- [ ] Step 3: Tests grün; Nachbar-Regression aus `Verification:` → 0 failed; `rg -n "provider" scripts/sync.py` im neuen Handlerbereich → keine Provider-Equality/Provider-Literale.
- [ ] Step 4: **Live-Verifikation:** `verified: … → …` notieren.
- [ ] Step 5: Commit `feat(cli): add read-only --agent-status mode (#1720)`.

### Task task-8: Command `/status` + Struktur-Tests

**Agent:** developer
**Files:**
- Create: `commands/1-generic/status.md` — Prompt-only Command mit Frontmatter und Read-only-Body
- Create: `tests/test_status_command.py` — Frontmatter-/Struktur-/Verbots-Pins (Doku-Pins folgen in Task 10)
**Interfaces:** IC-4, AC-STATUS-17/18. **Produces:** Command mit Frontmatter `description`, `allowed-tools: ["Bash", "Read", "Glob"]`, `argument-hint: "[--all | --session <id>] [--format table|list|compact|json] [--detail summary|normal|full]"`; Body mit `$ARGUMENTS`, Aufruf `python3 {{AGENT_META_REL_PATH}}scripts/sync.py --agent-status $ARGUMENTS`, prompt-only (kein `Agent`, kein `requires_roles`, kein `Write`/`Edit`), Read-only-Verboten (`git commit`, `git push`, `git branch`, `.meta-viz/`-Writes, jede Dateiänderung), optionaler read-only-Anreicherung (`git status --porcelain`, `git log -1`, `gh pr list` nur wenn vorhanden, sonst Lücke), Meldung bei `enabled: false`; keine Pfad-Literale/Host-Pfade/Drei-Stern-Marker/fremden Repo-Slugs/Provider-Namen. **Consumes:** CLI-Vertrag Task 7, `{{AGENT_META_REL_PATH}}`, `check_command_frontmatter` (`scripts/lib/consistency/commands.py`).
**Depends on:** task-7
**Parallel with:** —
**Conflicts with:** —
**Phase:** P4
**PR:** PR-4
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_status_command.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (Datei fehlt/Assertions), nach Step 3 grün (0 failed); `python3 -m pytest tests/test_commands_docs_consistency.py --basetemp=/var/tmp/pytest-agent-meta -q` → bis Task 10 erwartungsgemäß rot (Guide-Tabelle fehlt noch), danach grün
- [ ] Step 1: **Test zuerst** in `tests/test_status_command.py`: Frontmatter-Vertrag (`description` nicht leer, `allowed-tools == ["Bash","Read","Glob"]`, kein `Agent`/`Write`/`Edit`, kein `requires_roles`, `argument-hint`), Body enthält `$ARGUMENTS` + CLI-Aufruf mit `{{AGENT_META_REL_PATH}}` + Verbots-/Lückenregeln; keine Pfad-Literale (`.agent-meta/`, `docs/specs/`, `docs/plans/`, `.tmp/`), keine Host-Pfade (`/home/`, `C:\`, `/Users/`), kein Drei-Stern-Marker, kein fremder Repo-Slug, keine Provider-Namen; `check_command_frontmatter` ≥ keine ERRORs. Lauf → rot.
- [ ] Step 2: `commands/1-generic/status.md` nach IC-4 verfassen (Body kurz, prompt-only, keine Agent-Dispatch-Anweisung).
- [ ] Step 3: `tests/test_status_command.py` grün; `check_command_frontmatter`-Pfad verifizieren; Doku-Zeilen-Prüfungen folgen Task 10.
- [ ] Step 4: **Live-Verifikation:** `verified: … → …` notieren.
- [ ] Step 5: Commit `feat(command): add /status slash command (#1720)`.

### Task task-9: Rebaseline Lauf 1 — Command-Renders, 21 Keys, Fixture/Digest

**Agent:** senior-developer
**Files:**
- Modify: `tests/fixtures/ac01-baseline/hashes.json` — Rebaseline-Hash-Manifest (7 Renders, 7 Managed-Indizes, 7 `generated-file-hashes`)
- Modify: `tests/test_opencode_v2_surface.py` — nur `_FIXTURE_TREES`-Digest-Literal(e)
- Modify: `.meta-config/generated-file-hashes.json` — Root-Sidecar der gerenderten Dateien
- Modify: `.meta-config/rebaseline-log.jsonl` — genau eine neue Zeile mit `"reason": "#1720 add /status command"`
**Interfaces:** IC-7, AC-STATUS-22. **Produces:** 21 geänderte Hash-Keys gemäß Spec (7 Renders + 7 Managed-Indizes in drei Namensformen + 7 `generated-file-hashes`) über den Write-Lauf mit `--json`; aktualisierte `ac01-baseline`-Fixture und `_FIXTURE_TREES`-Digest; genau eine Log-Zeile. **Consumes:** `commands/1-generic/status.md` (Task 8), `scripts/rebaseline.py` (`--dry-run`, `--expect`, `--expect-key`, `--reason`, `--json`), Kenntnis #1475 (`--check-only` blind für `generated-file-hashes.json`).
**Depends on:** task-8
**Parallel with:** —
**Conflicts with:** —
**Phase:** P4
**PR:** PR-4
**Review-Findings:** —
**Verification:** `python3 scripts/rebaseline.py --dry-run --expect 'commands/1-generic/status.md' --expect-key '*commands/status.*' --expect-key '*prompts/status.*' --expect-key '*/commands/.agent-meta-managed' --expect-key '*/prompts/.agent-meta-managed' --expect-key '*/prompts/.agent-meta-commands-managed' --expect-key '*/.meta-config/generated-file-hashes.json'` → Exit 0, kein `unexpected file`/`unexpected key`, kein Dirty-Preflight; Write-Lauf mit `--reason "#1720 add /status command" --json` → Exit 0 und `changed_keys` = 21 Keys (7/7/7); `python3 -m pytest tests/test_ac01_render_identity.py tests/test_opencode_v2_surface.py tests/test_rebaseline_helper.py --basetemp=/var/tmp/pytest-agent-meta -q` → 0 failed
- [ ] Step 1: **Reihenfolge sichern:** prüfen, dass `commands/1-generic/status.md` im Baum ist und weder Doku noch `CHANGELOG.md` geändert/neu angelegt wurden (Lauf 1 vor Task 10); sonst abbrechen (`--expect`-Gate würde Doku nicht freischalten).
- [ ] Step 2: Dry-Run-Befehl exakt wie in `Verification:` ausführen → Exit 0; Ausgabe auf `unexpected file`/`unexpected key`/Dirty-Preflight prüfen.
- [ ] Step 3: Denselben Aufruf ohne `--dry-run`, mit `--reason "#1720 add /status command" --json` ausführen → Exit 0; JSON-`changed_keys` zählen und gegen 21 Keys (7 Renders, 7 Managed-Indizes, 7 `generated-file-hashes`) prüfen; `git diff` gegen `tests/fixtures/ac01-baseline/hashes.json` und `tests/test_opencode_v2_surface.py` prüfen: nur erwartete Keys bzw. `_FIXTURE_TREES`-Digest, keine Agent-Renders/Goldens; `.meta-config/rebaseline-log.jsonl` hat genau eine neue Zeile mit `"reason": "#1720 add /status command"`.
- [ ] Step 4: Ziel-Tests aus `Verification:` → 0 failed.
- [ ] Step 5: **Live-Verifikation:** `verified: … → …` mit 21-Key-Zahl notieren.
- [ ] Step 6: Commit `chore: rebaseline AC-01 for /status command (#1720)`.

### Task task-10: Doku — Listings, Howto, CLI-Referenz, CHANGELOG

**Agent:** documenter
**Files:**
- Modify: `docs/api/slash-commands.md` — `/status`-Zeile alphabetisch zwischen `/set-release-checklist` und `/test-orchestration`
- Modify: `docs/guides/features/commands.md` — `/project:status` im Block `## Verfügbare Framework-Commands` vor `---`
- Modify: `README.md` — `26 commands` → `27 commands`, `/status` in Aufzählung, Doku-Index-Link `docs/howto/agent-status.md`
- Modify: `docs/api/cli-reference.md` — Abschnitt `--agent-status` inkl. Flags, Exit-Codes, Read-only-Zusage, Provider-×-`commands`-Matrix und CLI-Fallback
- Create: `docs/howto/agent-status.md` — Kurzanleitung `/status` + CLI-Fallback, Formate, Detailgrade, Config, Liveness-Grenzen inkl. `dead`-Regel, `blocked_reason`, `unknown`-Bedeutung, Provider-×-`commands`-Matrix
- Modify: `CHANGELOG.md` — `[Unreleased]`-Eintrag
- Modify: `tests/test_status_command.py` — Doku-/Matrix-/README-/CHANGELOG-Pins
**Interfaces:** IC-6, AC-STATUS-19/20. **Produces:** Listings, Howto mit vollständiger Provider-×-`commands`-Matrix (7× `true` / 3× `false`, abgeleitet aus `config/provider-capabilities.yaml`), CLI-Fallback `python3 {{AGENT_META_REL_PATH}}scripts/sync.py --agent-status` für Provider ohne Command, CLI-Referenzabschnitt, Changelog-Eintrag, Doku-Tests. **Consumes:** CLI-Vertrag Task 7, Command Task 8, `config/provider-capabilities.yaml:486-1700`, `scripts/lib/commands.py` (Command-Zählung), `tests/test_commands_docs_consistency.py`.
**Depends on:** task-9
**Parallel with:** —
**Conflicts with:** —
**Phase:** P4
**PR:** PR-4
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_status_command.py tests/test_commands_docs_consistency.py tests/test_template_line_duplication.py --basetemp=/var/tmp/pytest-agent-meta -q` → nach Step 2 grün (0 failed); `rg -n 'status|27 commands' README.md docs/api/slash-commands.md docs/guides/features/commands.md docs/api/cli-reference.md docs/howto/agent-status.md CHANGELOG.md` → erwartete Einträge vorhanden
- [ ] Step 1: **Test zuerst** in `tests/test_status_command.py`: `/status`-Zeile in `slash-commands.md` alphabetisch; `/project:status` in Guide-Block; README `27 commands`, `/status`-Listing, Howto-Link; `CHANGELOG.md` `[Unreleased]`-Eintrag; Howto + `cli-reference.md` enthalten explizite Provider-×-`commands`-Matrix (alle 10 Provider, Flag-Wert, Command vs. CLI-Fallback) und CLI-Fallback; keine Provider-Namen im Command/Code (Capability-Flag `commands`); Command-Rendering-Zahl 7× `true`/3× `false` aus der YAML-Capability abgeleitet. Lauf → rot.
- [ ] Step 2: Doku-Dateien schreiben: alphabetische Slash-Command-Zeile, Guide-Zeile, README-Zähler/Aufzählung/Howto-Link, CLI-Referenzabschnitt (Flags/Exit-Codes/Read-only/Matrix/CLI-Fallback), neues `docs/howto/agent-status.md` (Aufruf, CLI-Fallback für Provider ohne Command, Formate, Detailgrade, Config-Keys/Defaults, Liveness-Grenzen inkl. `dead`-Regel und `unknown`, `blocked_reason`, explizite Matrix aus `config/provider-capabilities.yaml`, Q2-Abschnitt folgt Task 11), `CHANGELOG.md`-`[Unreleased]`-Eintrag.
- [ ] Step 3: Doku-Tests + `tests/test_commands_docs_consistency.py` + `tests/test_template_line_duplication.py` → 0 failed; `docs/INDEX.md`-Howto-Zeile folgt bewusst erst Task 12 (Stage (b)).
- [ ] Step 4: **Live-Verifikation:** `verified: … → …` notieren.
- [ ] Step 5: Commit `docs: document /status command and --agent-status CLI (#1720)`.

### Task task-11: Q2-Proaktivität — bedingter Doku-/Test-Task (Annahme Q2=A)

**Agent:** documenter
**Files:**
- Modify: `docs/howto/agent-status.md` — Q2-Abschnitt (Event-Kadenz/BARRIER-Nutzung, ehrliche Grenzen)
- Modify: `tests/test_status_command.py` — Q2-Pin
**Interfaces:** AC-STATUS-25, Spec Q2 (bindende Freigabebedingung). **Produces:** Bei **Q2=A** (Annahme bis User-Entscheidung): Howto-Abschnitt „Proaktive Aktualisierung": `python3 {{AGENT_META_REL_PATH}}scripts/sync.py --agent-status --format compact` am bestehenden Orchestrator-Vertrag (Batch-Mitglieds-Abschluss/BARRIER, `snippets/orchestrator/status-table.md`) als reine Call-/Renderer-Nutzung; ausdrücklich **keine** Änderung an `snippets/orchestrator/status-table.md` oder Orchestrator-Templates; Test prüft Doku-Inhalt und dass die Datei-/Template-Liste unverändert bleibt. Bei **Q2=B/C**: stattdessen Abschnitt „Abweichung" mit Verweis auf #1672 bzw. Push-Grenze, Test prüft Abweichungstext und #1672-Verweis; `cadence`/`interval_seconds` bleiben advisory ohne Timer/Poller. **Consumes:** Task 10, Q2-Entscheidung des Nutzers, `snippets/orchestrator/status-table.md` (nur lesen).
**Depends on:** task-10
**Parallel with:** —
**Conflicts with:** —
**Phase:** P4
**PR:** PR-4
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_status_command.py -k "q2 or proactive" --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (Q2-Pin fehlt), nach Step 2 grün (0 failed); `python3 -m pytest tests/test_status_command.py tests/test_commands_docs_consistency.py --basetemp=/var/tmp/pytest-agent-meta -q` → 0 failed
- [ ] Step 1: **Gate prüfen:** Q2-Entscheidung liegt dokumentiert vor (Q2 ist Freigabebedingung); ohne Q2-Entscheidung Task nicht starten. Annahme Q2=A explizit mit `effort-estimator`-unabhängigem Scope: nur Doku/Test, keine Template-Änderung.
- [ ] Step 2: **Test zuerst** in `tests/test_status_command.py`: bei Q2=A erwartet Howto Event-Pfad-/`--format compact`-/BARRIER-Nennung, keine Erwähnung einer Template-Änderung, `snippets/orchestrator/status-table.md` unverändert (Byte-/Listen-Check); bei Q2=B/C erwartet Abweichung + `#1672`-Verweis. Lauf → rot.
- [ ] Step 3: Q2-Abschnitt in `docs/howto/agent-status.md` schreiben (Q2=A oder B/C gemäß Entscheidung).
- [ ] Step 4: Tests grün; **Live-Verifikation:** `verified: … → …` notieren.
- [ ] Step 5: Commit `docs: document Q2 proactive status usage (#1720)`.

### Task task-12: INDEX Stage (b) + Rebaseline Lauf 2 / PR-Gate

**Agent:** documenter
**Files:**
- Modify: `docs/INDEX.md` — Howto-Aggregat `| [howto/](howto/) | 8 |` → `9`, `Stand`-Zeile per `--fix --write`
**Interfaces:** IC-6 (b), IC-7 Lauf 2, AC-STATUS-20/22. **Produces:** Howto-Zähler 8→9 (nur weil `docs/howto/agent-status.md` existiert), `Stand`-Zeile aktuell, `doc-index-check.py` Exit 0; Post-Doku-Lauf 2 ohne Doku-Pfade in `--expect` mit `rebaseline.py --dry-run`/`sync.py --check` Exit 0 und 21-Key-Beleg aus Task 9. **Consumes:** `docs/howto/agent-status.md` (Task 10/11), alle Doku-/CHANGELOG-Änderungen, `scripts/doc-index-check.py`, `scripts/rebaseline.py`, `scripts/sync.py`.
**Depends on:** task-11
**Parallel with:** —
**Conflicts with:** —
**Phase:** P4
**PR:** PR-4
**Review-Findings:** —
**Verification:** `python3 scripts/doc-index-check.py` → Exit 0; `python3 scripts/rebaseline.py --dry-run` (ohne Doku-Pfade in `--expect`) → Exit 0 (keine Drift, keine `unexpected file`/`unexpected key`); `python3 scripts/sync.py --check` → Exit 0; `python3 -m pytest tests/test_status_command.py tests/test_commands_docs_consistency.py tests/test_ac01_render_identity.py tests/test_opencode_v2_surface.py tests/test_rebaseline_helper.py tests/test_template_line_duplication.py --basetemp=/var/tmp/pytest-agent-meta -q` → 0 failed
- [ ] Step 1: **Test zuerst / Prüfung:** `python3 scripts/doc-index-check.py --fix` → Plan listet Howto-Zähler 8→9 und `Stand`-Aktualisierung; vor der Änderung ist der Check rot (fehlende Howto-Zeile), nach Step 2 grün.
- [ ] Step 2: `docs/INDEX.md` Howto-Aggregat `8` → `9`; `python3 scripts/doc-index-check.py --fix --write`; danach `python3 scripts/doc-index-check.py` → Exit 0.
- [ ] Step 3: **Lauf 2 nach Doku/CHANGELOG (nicht über `--expect` freigeschaltet):** `python3 scripts/rebaseline.py --dry-run` → Exit 0; `python3 scripts/sync.py --check` → Exit 0; zusätzlich den 21-Key-Beleg aus Task 9 (Write-`--json`) referenzieren, weil `--check-only` für `generated-file-hashes.json`-Keys blind ist (#1475).
- [ ] Step 4: Alle Ziel-Tests aus `Verification:` → 0 failed; **Live-Verifikation:** `verified: … → …` notieren.
- [ ] Step 5: Commit `docs: index /status howto and verify post-docs baseline (#1720)`.

## Tests

- Fixture-basiert, ohne `gh`, ohne Netz, ohne echte Provider-/Subprozessaufrufe (`tests/test_status_view.py`, `tests/test_agent_status_cli.py`, `tests/test_status_command.py`); temporäre Projekte in `tmp_path`; CLI-Tests mit `SimpleNamespace`-Ctx bzw. `from sync import _build_arg_parser`.
- Immer gezielt mit externem Basetemp: `python3 -m pytest <datei> --basetemp=/var/tmp/pytest-agent-meta -q`; Nachbar-Regressionen je Task in `Verification:`; volle Suite + `sync.py --validate` nur CI.
- Read-only-Beweise: Baum-Digest/Dateiliste/mtimes + AST-/Import-Guard (`task-5`, `task-7`); Provider-Agnostik per Grep/AST; keine #1672-Aktionen/Timer (AC-STATUS-24/25); Schema-/Fill-Defaults-Identität (`task-6`); Doku-Konsistenz (`task-10`, `task-12`).
- Bestehende Tests bleiben grün: `test_commands_docs_consistency.py`, `test_template_line_duplication.py`, `test_ac01_render_identity.py`, `test_opencode_v2_surface.py`, `test_rebaseline_helper.py`, Schema-/Config-Tests.

## Live-Verifikation

- Jeder Task notiert nach dem Lauf `verified: <befehl> → <ergebnis>` im Task-Ledger; „grün angenommen“ ist kein Beleg.
- Die in `**Verification:**` genannten Rot-vor-Grün-Erwartungen werden tatsächlich beobachtet (Red-Lauf vor Implementierung dokumentieren, Green-Lauf danach); Pytest-Läufe nutzen `--basetemp=/var/tmp/pytest-agent-meta -q`.
- Phasen-Gate ist erst erfüllt, wenn jede `Verification:`-Zeile der Phase beobachtet wurde, alle Tasks `success` sind und kein Review-Finding offen (`deferred`) ist.

## Self-Review

| AC (Spec) | Task(s) | Pin / Beleg |
|---|---|---|
| AC-STATUS-1, 2, 3, 4, 5, 6, 7, 8, 10, 16 | task-2, task-3 | `tests/test_status_view.py` (Konstanten/Dataclasses, fünf Quellen, Präzedenz/Deviation, Vokabular/Mapping, Liveness-Reihenfolge, Klassen-Schwellen, Zeit-/Session-/Gap-Fälle) |
| AC-STATUS-9 | task-4 | `tests/test_status_view.py` (4 Formate, 3 Detailgrade, JSON, Kopf, fail-soft) |
| AC-STATUS-11, 23, 24, 25 | task-5 | `tests/test_status_view.py` (Read-only-Digest/AST, Provider-/Action-/Timer-Guards) |
| AC-STATUS-12, 13 | task-2, task-6 | `tests/test_status_view.py` (Resolver-Findings, Schema, `_load_schema_defaults`) |
| AC-STATUS-14, 15 | task-7 | `tests/test_agent_status_cli.py` (Modus-Validator vollständig, M1/M-2/M2, Exit 0/1/2/3, stdout-Purity) |
| AC-STATUS-17, 18 | task-8 | `tests/test_status_command.py` (Frontmatter, Body, Verbote) |
| AC-STATUS-19, 20 | task-5, task-8, task-10, task-12 | Matrix in Howto/CLI-Referenz, Capability-Flag, Doku-Zeilen, zweistufige INDEX-Pflege |
| AC-STATUS-21 | task-5, task-7, task-8, task-10 | Fixture-Tests ohne Netz/`gh`/Subprozess; AC-STATUS-25-Timer-Test |
| AC-STATUS-22 | task-9, task-12 | Rebaseline Lauf 1 (21 Keys, Fixture/Digest, Log-Zeile) + Lauf 2 (Doku danach) |
| AC-STATUS-25 (Q2) | task-5, task-11 | Kein Timer/Loop/Write; Q2-bedingter Doku-/Test-Task (Annahme Q2=A) |
| AC-STATUS-26 | Header/Global Constraints | Execution Gate: Spec APPROVED + Q1–Q9 inkl. Q2 vor jedem Task |

- Jeder Task mappt auf genau eine Rolle (`developer`, `senior-developer`, `tester`, `documenter`); jedes Akzeptanzkriterium ist als Test/Verifikationsbefehl observierbar; zehn Pflichtfelder vollständig in fester Reihenfolge, `Files:` vor `Interfaces:`.
- Keine Platzhalter; keine parallelen Gruppen (alle `parallel_with` = `—`), daher keine Dateiüberlappung in einer Gruppe; gemeinsame Dateien (`status_view.py`, `test_status_view.py`, `docs/INDEX.md`) sind strikt sequenziell über `Depends on` geordnet.
- `pipeline_stages.implement: 2` zeigt auf die Task-Übersicht-Zeile 2 (`task-2`, `developer`); Task 1 ist der INDEX-Schritt der Spec/Plan-PR, ab Task 2 beginnt die Implementierung.
- Pre-Approval-Status ist ehrlich `Entwurf`/`entwurf` (kein `geplant`/`APPROVED`); bis zur Spec-Freigabe meldet `--validate-spec-plan` erwartungsgemäß `spec_plan_approval_marker`; nach Freigabe (Spec `APPROVED (YYYY-MM-DD)`) erneut prüfen.
- Annahmen zu Q1–Q9 sind als empfohlene Spec-Defaults markiert; Task 11 ist der einzige explizit Q2-abhängige Task und wird ohne Q2-Entscheidung nicht gestartet.

## Trace-Anker

- `spec-id: SPEC-status-command-2026-12-30`
- Spec: `docs/specs/2026-12-30-status-command-spec.md`
- Design: `docs/specs/2026-12-30-status-command-design.md`
- Issue #1720; Abgrenzung: #1672 (out of scope), #1357, #1773, #681.
