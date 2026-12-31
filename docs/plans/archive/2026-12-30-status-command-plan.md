---
pipeline_stages:
  implement: 1   # Stage `implement` -> Task-Übersicht row 1 (task-1, developer); erster Implementierungs-Task (Artefakt-Kern), kein INDEX-Vorlauf
status: complete
date: 2026-12-30
rev: 3
spec-id: SPEC-status-command-2026-12-30
klasse: XL (Architectural; ~30–34 Dateien inkl. Tests, Doku, Rebaseline; Spec-Kopf)
issue: "#1720"
refs:
  - "#1672"
  - "#1357"
  - "#1773"
  - "#681"
---

# Agent-Status-Reporter (`/status` + `sync.py --agent-status` + Live-Probe) Implementation Plan

> Status: complete (2026-12-30), Rev. 3 — Spec APPROVED (2026-12-30).
> Spec: Rev. 7, Stand `Status: APPROVED (2026-12-30)`; Design: Rev. 7, Stand `APPROVED (2026-12-30)`.
> **Revision:** Rev. 1 war Pre-Approval-Entwurf gegen Spec/Design Rev. 4; Rev. 2 arbeitete die vorangegangene Review-Runde und die entschiedenen Q1–Q9 ein: strikte Artefakt-/Probe-Trennung (`status_probe.py` + `--status-probe-merge`), 5 neue Testdateien, INDEX nur howto/Stand, Rebaseline 21 Keys. Rev. 3 gleicht mit Spec/Design Rev. 7 ab (F1–F10, I1, I2, I4): gemeinsame `resolve_liveness_thresholds`, Handler-Reihenfolge F5, Discovery `--format json` zuletzt (F6), Überlänge → `invalid` statt Kürzung (F2), gemergte `blocked`-Zeilen ohne Grund (F3), `progress` nur in `json`/`detail=full` (F4), gemeinsame Schwellen (F7), Kontroll-/Nicht-Query-Tools (F9), `PROBE_ERROR_KINDS` (I1), Gap-Text „no probe tool declared" (I2), `--detail`/`--details` (I4), Dateischätzung ~30–34 (F10).
> **Approval Gate (bindend, Spec AC-STATUS-26):** Q1–Q9 sind am 2026-12-30 entschieden (Q1 = C + capability-gated Live-Probe; Q2–Q9 = A). Die Spec ist am 2026-12-30 durch den Nutzer freigegeben (`> Status: APPROVED (2026-12-30)`); Plan-Ausführung und Implementierung sind ab diesem Datum freigegeben. Zuvor galt: die Spec bleibt bis zur expliziten Nutzer-Freigabe `Status: Entwurf (2026-12-30)`, weder Plan-Ausführung noch Implementierung starten vor `> Status: APPROVED (YYYY-MM-DD)`, alle Checkboxen bleiben bis zum Gate offen. `--validate-spec-plan` meldete für dieses Paar bis zur Freigabe erwartungsgemäß `spec_plan_approval_marker` (ERROR, Spec nicht APPROVED) ohne Gate-Wirkung vor der Freigabe (Spec R10). Kein Worktree (`isolation: "worktree"` verboten); keine Implementierung und kein Commit durch den Planner.

**Goal:** Ein read-only Artefakt-Aggregator (`scripts/lib/status_view.py`) führt Checkpoint-Store, Progress-Store, Plan-Ledger, Handoff/Rehydrate und Viz-Events fail-soft zu einem `StatusSnapshot` zusammen; `sync.py --agent-status` und der dünne prompt-only Command `commands/1-generic/status.md` rendern ihn als `table | list | compact | json` mit `summary | normal | full`. Optional mergt der Command capability-gated Live-Probe-Antworten über das getrennte read-only Modul `scripts/lib/status_probe.py` und den getrennten CLI-Modus `--status-probe-merge` in ein `MergedStatusSnapshot` (Probe höchste Präzedenz, fail-soft).

**Architecture:** Zwei strikt getrennte read-only Schichten (Rev. 7 B1): Artefakt-Kern (`status_view.py`/`--agent-status`, fünf Quellen, keine Probe-Symbole/-Flags/-Imports) und Probe-Schicht (`status_probe.py` importiert `status_view` einseitig; `--status-probe-merge` liest nur vorgelieferte Antwort-Texte/`probe_state`; keine Messaging-/Netz-/Subprozess-/Writes-Zugriffe). Provider-Parität ausschließlich über Capability-Flags `commands` und `worker_status_probe_tools`; Per-Provider-Command-Overlay nur in `commands.py`; Top-Level-Config-Block `agent_status` ohne Schema-`default`-Keywords; Rebaseline in zwei Läufen (Command zuerst, Doku/CHANGELOG danach, 24 Keys = 21 AC-01-Fixture-Keys + 3 Root-Sidecar-Keys).

**Tech Stack:** Python 3.9-kompatibel (Stdlib + bestehende Repo-Module, PyYAML nur über bestehende Loader), pytest, Markdown/GFM, JSON Schema draft-07 (`jsonschema` nur optional in Tests via `importorskip`), `scripts/rebaseline.py`, `scripts/doc-index-check.py`.

**Spec:** docs/specs/2026-12-30-status-command-spec.md
**spec-id:** SPEC-status-command-2026-12-30
**Spec Rev.:** 7
**Design:** docs/specs/2026-12-30-status-command-design.md (Rev. 7)

**Estimated effort:** Konkrete Schätzung je Task liefert `effort-estimator` bei der Ausführung; hier referenziert wird nur die Spec-Klassifikation **XL / Architectural** (~30–34 Dateien inkl. Tests/Doku/Rebaseline) mit fünf Phasen/PRs.

**Entscheidungen Q1–Q9 (2026-12-30, Nutzer; ersetzt die früheren Annahmen):**
- **Q1 = C + capability-gated Live-Probe-Schicht:** `status_view.py` + `--agent-status` + prompt-only Command; Probe nur im Command-Prompt, Verarbeitung separat in `status_probe.py` und `--status-probe-merge` (Tasks 1–13).
- **Q2 = A:** Event-Kadenz über bestehenden Orchestrator-Vertrag (Batch-Abschluss/BARRIER, `snippets/orchestrator/status-table.md`); nur Call-/Renderer-Nutzung `--agent-status --format compact` dokumentieren/testen, keine Template-/Snippet-Änderung (Task 16).
- **Q3 = A:** Top-Level `agent_status` mit `liveness`-Unterblock (Task 5).
- **Q4 = A:** `--agent-status` exklusiv mit `--session`/`--all`/`--format`/`--detail`; separater `--status-probe-merge` mit `--probe-response`/`--probe-state` nur dort (Tasks 6, 12).
- **Q5 = A:** unbekannte/fehlende Task-Klasse: 10 min soft / 15 min Hard-Deadline (Tasks 1–2, Liveness-Recompute im Merge Task 9).
- **Q6 = A:** unbekannter Status → leere Zelle + `SourceGap`, kein Fallback auf `running`; Probe-`status: "unknown"` liefert keinen Statuswert (Tasks 1–2, 9).
- **Q7 = A:** Default-Scope `current` (neueste Session), `scope="all"` nur mit `--all` (Tasks 2, 6).
- **Q8 = A:** nur lokale Artefakt-Timestamps; Probe liefert nur Eingaben an dieselbe `classify_liveness`, keine Provider-API in Bibliothek/CLI (Tasks 2, 9).
- **Q9 = A:** neues Artefakt-Modul `scripts/lib/status_view.py` + separates `status_probe.py` (einseitiger Import), `progress_view.py` unverändert (Tasks 1–4, 8–9).

**Re-planning:** Nach Freigabe, nach PR-2 (Probe-Modul/Capability) und vor Rebaseline Lauf 1 gegen `main` prüfen: Annahmen, Dateipfade, Zeilennummern, Capability-Matrix und Rebaseline-Globs neu verifizieren; Plan aktualisieren statt einfrieren.

## Global Constraints

- **Execution Gate:** Implementierung erst nach `> Status: APPROVED (YYYY-MM-DD)` der Spec (AC-STATUS-26). Q1–Q9 sind entschieden; die Freigabe wurde am 2026-12-30 erteilt (`Status: APPROVED (2026-12-30)`). Der Plan wird ohne dieses Gate nicht dispatcht; der Planner implementiert nichts.
- **Routing:** Alle Implementierungs-, Review- und Commit-Loops laufen über den `orchestrator`; der Main Chat reicht nur den Brief ein und dispatcht keine Worker direkt.
- **Provider-agnostisch:** Keine Provider-Namen und kein `if provider ==` in `status_view.py`, `status_probe.py`, den Status-Handlern, neuer Logik in `commands.py`/`variables.py`, Schemas oder `commands/1-generic/status.md`; Gates ausschließlich über `commands` und `worker_status_probe_tools`; `STATUS_PROBE_TOOLS` nur aus der Capability.
- **Strikt artefaktbasiert (B1):** `status_view.py` und `--agent-status` bleiben Rev.-4-pur: `SOURCES` genau fünf (`checkpoint|progress|ledger|handoff|viz`), keine `PROBE_*`-Symbole, kein `merge_probe_results`/`MergedStatusSnapshot`, kein `progress`-Feld auf `AgentStatusRow`, `role=""` für Artefakt-Zeilen, kein `status_probe`-Import und keine Probe-Flags. Ausgabe byte-identisch zu Rev. 4.
- **Probe-Schicht lokal/read-only:** `status_probe.py` und `--status-probe-merge` enthalten kein Messaging, kein Netzwerk (`socket`/`urllib`/`http`), keinen `subprocess`, keine Provider-/Session-Tool-Aufrufe und keine Writes (kein `write_atomic`/Lock/`mkdir`/`.meta-viz`); ein einseitiger Import `status_probe` → `status_view`; `status_probe.py` nutzt `status_view.resolve_liveness_thresholds` (F7; kein privater Helper/keine `_PLAN_CLASS_RE`-Duplikation); Antwort-Texte sind untrusted data.
- **Kein #1672:** keine Kontroll-/Stop-/Interrupt-/Close-/Input-Injektions-/Rescue-/Session-Reconciliation-Aktion (auch nicht über Dual-Use-Messaging-Tools; nur genau eine `status-query-v1` pro laufender Zeile), kein Daemon/Poller/Timer/Loop, kein neuer Agent/keine neue Rolle/`requires_roles`; keine Usage-Skill-Änderung (`.opencode/skills/`, `.gemini/skills/`), keine Änderung an `scripts/lib/progress.py`, Agent-Templates oder `snippets/orchestrator/status-table.md`.
- **Unverändert:** `scripts/lib/sync_pipeline.py`, `scripts/lib/config.py` (kein globaler `STATUS_PROBE_*`-Builder-Wert; Overlay nur in der Command-Schicht), `scripts/lib/providers.py` (Loader laden `worker_status_probe_tools` unverändert; nicht in `opt_in_capabilities`, nicht über `provider-options` überschreibbar), 26 bestehende Command-Quellen (byte-identisch), `VERSION` (nur `CHANGELOG.md` `[Unreleased]`).
- **CLI-Garantien (M1/M-2):** `"agent_status"` und `"status_probe_merge"` in `_STDOUT_CLEAN_MODES`; `_build_context(..., allow_setup: bool = True)` mit `allow_setup=False` für beide Status-Modi (kein Setup-Wizard/Prompts/Writes); `ctx.read_only=True`; stdout nur Render-Ausgabe bzw. leer bei `enabled: false`; JSON pure; Banner/Findings auf stderr; Exit 0 auch bei fehlenden Quellen/Config/Probe-Fehlern, 2 Usage/Validator, 1 Session/Config/Guard/Probe-Eingabe-Fehler, 3 fehlender Framework-Checkout; keine Probe-Flags an `--agent-status`.
- **Python 3.9-Kompatibilität (#1357):** `from __future__ import annotations`; `typing.Optional/Tuple/List`; kein PEP-604 (`X | Y`), kein `datetime.UTC`, kein `zip(strict=)`; Runtime ohne `jsonschema`-Pflicht (pure Validatoren), Tests nutzen `jsonschema` optional via `importorskip` bzw. expliziten RFC3339/aware-UTC-Validator.
- **Schema-Defaults:** `agent_status`-Block ohne `default`-Keywords in verschachtelten Properties; `--fill-defaults`-Byte-Identität; `stall_after_minutes` nullable, `minimum: 1`.
- **INDEX (verifizierter Ist-Stand):** Spec-/Design-/Plan-Zeilen existieren bereits (`docs/INDEX.md:145,328-329`; `## plans (154)` `:89`, `## specs (165)` `:270`, `Stand` `:5`, howto `| [howto/](howto/) | 8 |` `:681`). Keine Duplikat-Zeilen/kein Zähler-Bump; nur howto 8→9 + `Stand` via `python3 scripts/doc-index-check.py --root . --index docs/INDEX.md --fix` (Orchestrator, Task 17). Der frühere INDEX-Stage-(a)-Task entfällt.
- **Rebaseline-Fallen (IC-7):** `commands/` ist nicht in `CLASS_ALLOWLIST` und `derive_expected_stems` mappt es nicht; Lauf 1 nur mit Command-Datei im Baum und engen `--expect`/`--expect-key`; Lauf 2 (Doku/CHANGELOG) danach ohne Doku-Pfade; 24 Keys (7 Renders, 7 Managed-Indizes, 7 Provider-`generated-file-hashes.json` = 21 AC-01-Fixture-Keys, plus 3 Root-Sidecar-Keys in getracktem `.meta-config/generated-file-hashes.json`); `schemas/status-*.json` sind keine AC-01-Render-Artefakte; 26 Bestands-Commands byte-identisch; `--check-only` ist für `generated-file-hashes.json` blind (#1475) → Write-`--json`-Beleg; genau eine neue Log-Zeile `"reason": "#1720 …"`.
- **Tests:** gezielt je Datei mit `--basetemp=/var/tmp/pytest-agent-meta -q`; Fixture-basiert, kein `gh`, kein Netz, keine echten Provider-/Subprozessaufrufe; volle Suite und `python3 scripts/sync.py --validate` laufen **nur in CI**, nie lokal als Task-Gate (#1357).
- **Kein Worktree:** kein `isolation: "worktree"`; Feature-Branch statt `main` (Branch-Guard).
- **Scope/Parallelität:** jede Änderung nur in den deklarierten `Files:`; Scope-Lock `scripts/check_plan_scope.py`/`scripts/check_plan_refs.py`; `max-parallel-agents: 4`; keine Parallelitätsbehauptung ohne disjunkte `Files:` (hier alle Tasks sequentiell).

## File Structure

- Modify: `docs/INDEX.md` — nur Howto-Aggregat `8`→`9` + `Stand` per `--fix`; keine Spec-/Design-/Plan-Zeilen/Zähler.
- Create: `scripts/lib/status_view.py` — Öffentliche Fassade des Read-only Artefakt-Aggregators/Renderers (re-exportiert die vollständige IC-1/IC-2-API).
- Create: `scripts/lib/status_view_types.py` — Konstanten, Dataclasses, Config-Resolver, Vokabular, Liveness, Schwellen.
- Create: `scripts/lib/status_view_sources.py` — Gemeinsame Helfer/Redaktion + Checkpoint-, Progress- und Ledger-Adapter.
- Create: `scripts/lib/status_view_events.py` — Handoff-/Viz-Adapter + Session-Kandidaten-Discovery.
- Create: `scripts/lib/status_view_collect.py` — Zeilen-Akkumulator, Präzedenz-Merge, `collect_status`.
- Create: `scripts/lib/status_view_render.py` — Renderer für `table`/`list`/`compact`/`json` und Detailgrade.
- Create: `tests/test_status_view.py` — Artefakt-Kern, Schema-Block, Read-only-/Trennungs-/Provider-Guards.
- Modify: `config/project-config.schema.json` — Top-Level `agent_status` + `liveness` (IC-5).
- Modify: `tests/test_orchestrator_topology_docs.py` — AC-26 allowlist entry `agent_status` (#1720 config wave; CI fix).
- Modify: `scripts/lib/cli_commands.py` — `_build_context(..., *, allow_setup: bool = True)` (M-2).
- Modify: `scripts/sync.py` — zwei Status-Modi, Flags, `_STDOUT_CLEAN_MODES`, Validator, Handler (IC-3).
- Create: `tests/test_agent_status_cli.py` — CLI-Pins beide Modi, Stdout-Purity, M1/M-2, Exit-Codes, AST-Guard.
- Create: `scripts/lib/status_probe.py` — Read-only Probe-Modul (IC-10; einseitiger Import `status_view`; Fassade re-exportiert Merge/Render).
- Create: `scripts/lib/status_probe_merge.py` — Interne Merge-Logik (`merge_probe_results`, IC-9/IC-10, F2/F3/F7; <600 Zeilen).
- Create: `scripts/lib/status_probe_render.py` — Interner Renderer (`render_merged_status`, IC-9/IC-10, F4; <600 Zeilen).
- Create: `schemas/status-query.schema.json` — draft-07 Query-Schema (IC-9).
- Create: `schemas/status-response.schema.json` — draft-07 Response-/Fehler-Schema (IC-9).
- Create: `tests/test_status_probe_schema.py` — Schema-/FormatChecker-, Modul-/Merge-/Trennungs-Pins (IC-7).
- Modify: `config/provider-capabilities.yaml` — `worker_status_probe_tools` für 10 Provider + Header-Doku (IC-8).
- Modify: `scripts/lib/variables.py` — `render_status_probe_tools`, `resolve_command_probe_vars`, Conditional-Registrierung.
- Modify: `scripts/lib/commands.py` — `status_probe`-Direktive, Overlay, `_apply_status_probe_allowed_tools`.
- Modify: `scripts/lib/consistency/placeholders.py` — `_BUILTIN_VARS` um `STATUS_PROBE_ENABLED`/`STATUS_PROBE_TOOLS`.
- Modify: `scripts/lib/consistency/commands.py` — `status_probe`-Bool-Check (`commands.status-probe-not-bool`).
- Modify: `scripts/lib/standalone.py` — Standalone-Fallbacks `STATUS_PROBE_ENABLED=false`, `STATUS_PROBE_TOOLS=""`.
- Modify: `scripts/lib/consistency/hook_known_tool_names.py` — `_CAPABILITY_TOOL_KEYS` erweitern.
- Create: `tests/test_status_probe_capability.py` — Matrix-/Dual-Use-/M4-/Render-/26-Commands-Identitäts-Pins.
- Create: `commands/1-generic/status.md` — prompt-only `/status` mit capability-gated Probe-Block (IC-4).
- Create: `tests/test_status_command.py` — Command-Struktur, Render-Matrix, Verbots-/Neutralitäts-Guards, Doku-/Q2-Pins.
- Modify: `tests/fixtures/ac01-baseline/hashes.json` — Rebaseline-Hash-Keys (Lauf 1, 21 AC-01-Fixture-Keys; 3 Root-Sidecar-Keys in `.meta-config/generated-file-hashes.json`).
- `tests/test_ac01_render_identity.py` — unverändert (Rebaseline-Log-/Pin-Erwartung benötigt keine Anpassung; keine Golden-Änderung).
- Modify: `tests/test_opencode_v2_surface.py` — `_FIXTURE_TREES`-Digest (Rebaseline-Output).
- Modify: `.meta-config/generated-file-hashes.json` — Root-Hash-Sidecar (Rebaseline-Output).
- Modify: `.meta-config/rebaseline-log.jsonl` — genau eine neue Zeile `"reason": "#1720 add /status command"`.
- Modify: `docs/api/cli-reference.md` — Abschnitte `--agent-status` und `--status-probe-merge` + Provider-Matrix + Fallback.
- Modify: `docs/api/slash-commands.md` — `/status`-Zeile alphabetisch zwischen `/set-release-checklist` und `/test-orchestration`.
- Modify: `docs/guides/features/commands.md` — `/project:status` im Framework-Block vor `---`.
- Modify: `README.md` — `26 commands`→`27 commands`, `/status`-Aufzählung, Howto-Link.
- Create: `docs/howto/agent-status.md` — Howto inkl. Provider-Matrix, Live-Probe, Q2, #1672-Grenze.
- Modify: `CHANGELOG.md` — `[Unreleased]`-Eintrag.
- Nicht geändert (explizit): `scripts/lib/sync_pipeline.py`, `scripts/lib/config.py`, `scripts/lib/providers.py`, `scripts/lib/progress.py`, Agent-Templates, `snippets/orchestrator/status-table.md`, 26 bestehende Command-Quellen, `.opencode/skills/`, `.gemini/skills/`, `VERSION`.

## Parallelisierungs-Matrix

```mermaid
flowchart TD
  W1["1: task-1"] --> W2["2: task-2"] --> W3["3: task-3"] --> W4["4: task-4"] --> W5["5: task-5"] --> W6["6: task-6"]
  W6 --> W7["7: task-7"] --> W8["8: task-8"] --> W9["9: task-9"] --> W10["10: task-10"] --> W11["11: task-11"] --> W12["12: task-12"]
  W12 --> W13["13: task-13"] --> W14["14: task-14"] --> W15["15: task-15"] --> W16["16: task-16"] --> W17["17: task-17"]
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
| 13 | task-13 | — | — | 1 |
| 14 | task-14 | — | — | 1 |
| 15 | task-15 | — | — | 1 |
| 16 | task-16 | — | — | 1 |
| 17 | task-17 | — | — | 1 |

Keine `parallel_with`-Behauptung: alle Tasks hängen über gemeinsame Dateien oder die strikte
Kern-/Probe-/Command-/Rebaseline-/Doku-Reihenfolge zusammen (Batch-Größe 1 ≤ `max-parallel-agents: 4`).

## Phasen- und PR-Grenzen

Eine Phase ist genau ein PR; Phasen laufen sequentiell (geteilte Dateien, Rebaseline- und
INDEX-Reihenfolge).

| Phase | PR | Tasks | Gate |
|---|---|---|---|
| P1 | PR-1 | task-1, task-2, task-3, task-4, task-5, task-6 | Artefakt-Kern + Schema + `--agent-status` grün; jede `Verification:` beobachtet; kein offener Befund |
| P2 | PR-2 | task-7, task-8, task-9, task-10, task-11 | Probe-Schemas/-Modul + Capability/Rendering-Infra grün; 26 Bestands-Commands byte-identisch; kein offener Befund |
| P3 | PR-3 | task-12 | `--status-probe-merge` grün (Flags/Validator/Exit-Codes/Read-only/stdout-Purity); kein offener Befund |
| P4 | PR-4 | task-13, task-14 | Command + Rebaseline Lauf 1; 24-Key-Beleg (21 AC-01-Fixture + 3 Root-Sidecar), AC-01-Tests grün; kein offener Befund |
| P5 | PR-5 | task-15, task-16, task-17 | Doku/Q2 + INDEX howto 8→9 + Rebaseline Lauf 2; `doc-index-check.py`/`rebaseline.py --dry-run`/`sync.py --check` Exit 0; kein offener Befund |

## Task-Übersicht

| # | Task | Agent | Phase | Depends on | Parallel with | Conflicts with | Commit |
|---|---|---|---|---|---|---|---|
| 1 | `status_view` Kern: Konstanten, Dataclasses, Config, Vokabular, Liveness | developer | P1 | — | — | — | `feat(status): add config, vocabulary and liveness core (#1720)` |
| 2 | `status_view` Adapter, Präzedenz, Session-Auswahl, `collect_status` | senior-developer | P1 | task-1 | — | — | `feat(status): aggregate checkpoint, ledger, progress, handoff and viz (#1720)` |
| 3 | `status_view` Renderer: Formate, Detailgrade, JSON, Kopf | developer | P1 | task-2 | — | — | `feat(status): render snapshots in four formats and details (#1720)` |
| 4 | Read-only-, Provider- und Artefakt-Trennungs-Guards (`status_view`) | tester | P1 | task-3 | — | — | `test(status): pin read-only and provider-agnostic guards (#1720)` |
| 5 | Schema-Block `agent_status` + Fill-Defaults-Pin | developer | P1 | task-4 | — | — | `feat(config): add agent_status schema block (#1720)` |
| 6 | CLI `--agent-status` (Rev. 4 pur) inkl. M1/M-2/Validator-Basis | senior-developer | P1 | task-5 | — | — | `feat(cli): add read-only --agent-status mode (#1720)` |
| 7 | Probe-Schemas + Schema-/FormatChecker-Tests | developer | P2 | task-6 | — | — | `feat(schema): add status probe query/response schemas (#1720)` |
| 8 | `status_probe` Modul: Konstanten, Dataclasses, Validatoren, Sanitize, Parse | senior-developer | P2 | task-7 | — | — | `feat(status): add read-only probe validators and sanitization (#1720)` |
| 9 | `status_probe` Merge + `render_merged_status` | senior-developer | P2 | task-8 | — | — | `feat(status): merge probe responses into status snapshots (#1720)` |
| 10 | Capability `worker_status_probe_tools` + Dual-Use/M4-Invarianten + Hook-Key | developer | P2 | task-9 | — | — | `feat(capability): declare worker status probe tools (#1720)` |
| 11 | Command-Rendering-Infra: `STATUS_PROBE_*`, Overlay, `allowed-tools`, Direktive | senior-developer | P2 | task-10 | — | — | `feat(commands): add capability-gated probe rendering (#1720)` |
| 12 | CLI `--status-probe-merge`: Flags, Validator, `_STDOUT_CLEAN_MODES`, Exit-Codes | senior-developer | P3 | task-11 | — | — | `feat(cli): add read-only --status-probe-merge mode (#1720)` |
| 13 | Command `/status` + Struktur-/Render-/Fail-soft-/Neutralitäts-Tests | developer | P4 | task-12 | — | — | `feat(command): add /status slash command with optional live probe (#1720)` |
| 14 | Rebaseline Lauf 1: `/status`-Renders, 24 Keys (21 AC-01 + 3 Root-Sidecar), Fixture/Digest, Log-Zeile | senior-developer | P4 | task-13 | — | — | `chore: rebaseline AC-01 for /status command (#1720)` |
| 15 | Doku: Howto, CLI-Referenz (zwei Modi), Listings, README, CHANGELOG | documenter | P5 | task-14 | — | — | `docs: document /status command and status CLI modes (#1720)` |
| 16 | Q2=A: proaktive Call-/Renderer-Nutzung dokumentieren/pinnen | documenter | P5 | task-15 | — | — | `docs: document Q2 proactive status usage (#1720)` |
| 17 | INDEX howto 8→9 + `Stand` per `--fix` und Rebaseline-/PR-Gate Lauf 2 | orchestrator | P5 | task-16 | — | — | `docs: index /status howto and verify post-docs baseline (#1720)` |

### Task task-1: `status_view` Kern — Konstanten, Dataclasses, Config-Resolver, Vokabular, Liveness
**Agent:** developer
**Files:**
- Create: `scripts/lib/status_view_types.py` — Konstanten, frozen Dataclasses, Config-Resolver, Normalizer, Liveness-Klassifikation, Schwellen
- Create: `scripts/lib/status_view.py` — Öffentliche Fassade (re-exportiert die Kern-Symbole)
- Create: `tests/test_status_view.py` — Unit-Fixtures/Pins für IC-1/IC-2-Kern
**Interfaces:** IC-1/IC-2 (Kern), AC-STATUS-1/3/6/7/8/12/27. **Produces:** `FORMATS`, `CONFIG_FORMATS`, `DETAILS`, `CADENCES`, `LIVENESS_STATES`, `SOURCES` (genau fünf `checkpoint|progress|ledger|handoff|viz`), `GAP_KINDS`; frozen `SourceGap.to_dict()`, `AgentStatusRow.to_dict()` (ohne `progress`, `role=""`), `StatusSnapshot.to_dict()`, `AgentStatusConfig`; `resolve_agent_status_config(config: object = None) -> AgentStatusConfig`; `normalize_agent_status(raw: object) -> Optional[str]`; `classify_liveness(...)` exakt IC-2 inkl. `dead_after_minutes`/`terminal_signaled`/`liveness_enabled`; **`resolve_liveness_thresholds(plan_ref: str = "", *, project_root: Optional[Path] = None, config: Optional[dict] = None, plan_text: Optional[str] = None, task_class_token: Optional[str] = None) -> Tuple[int, int]`** (exportiert, AC-1/AC-8, F7: Token-Präzedenz `task_class_token` > `plan_text` via modulinternem `_PLAN_CLASS_RE` > `project_root / plan_ref` innerhalb `project_root` > Q5-Default; `stall_after_minutes` überschreibt nur das weiche Fenster; wirft nie); Klassen S→(10,15), M→(20,30), L/XL→(60,90) und Q5-Default 10/15. **Consumes:** `lib.progress.STATUSES`, `lib.progress.STATUS_ALIASES` (kein `normalize_status`), Stdlib; keine Probe-/Schreib-/Netz-/Subprozess-Imports, kein `status_probe`-Import, keine Provider-Namen.
**Depends on:** —
**Parallel with:** —
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_status_view.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (`ModuleNotFoundError: lib.status_view`), nach Step 2 grün (0 failed); `python3 -m pytest tests/test_status_view.py -k "config or liveness or normalize or vocabulary" --basetemp=/var/tmp/pytest-agent-meta -q` → grün
- [x] Step 1: **Test zuerst** in `tests/test_status_view.py`: Resolver-Defaults/Findings (`agent_status.<key>: …; using <default>`, nie `raise`); Aliase `in_progress→running`, `completed→done`, `timeout→failed`, unbekannt→`None`; `classify_liveness`-Reihenfolge (deaktiviert/terminal→`not_applicable`, leer/unbekannt→`unknown`, Terminal-Signal/ungültige Zeit→`dead`/`unknown`, Hard-Deadline→`dead`, soft→`suspect_stalled`, sonst `alive`), Klassen-Tabelle und Q5 10/15; `resolve_liveness_thresholds` separat (Token-Präzedenz `task_class_token` > `plan_text` > `project_root/plan_ref` > Q5-Default; Pfad außerhalb `project_root`/unlesbar → Default; `stall_after_minutes`-Override nur weich; wirft nie); `to_dict()`-Allowlist; `SOURCES` genau fünf; keine `PROBE_*`/`progress`-Row-Felder. Lauf → rot.
- [x] Step 2: `scripts/lib/status_view.py` mit `from __future__ import annotations`, `typing.Optional/Tuple/List`, frozen Dataclasses exakt IC-1, fail-soft Resolver, `normalize_agent_status`, `classify_liveness`, `resolve_liveness_thresholds` implementieren; `_PLAN_CLASS_RE` nur hier; `role` bleibt `""`; keine Schreib-/Netz-/Subprozess-/Probe-Imports/Provider-Literale.
- [x] Step 3: Tests grün; Export-/Signatur-Smoke (AC-1 inkl. `resolve_liveness_thresholds`) grün; kein `if provider ==`.
- [x] Step 4: **Live-Verifikation:** `Verification:`-Befehle ausführen und `verified: … → …` notieren.
  verified: `python3 -m pytest tests/test_status_view.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (`ImportError: cannot import name 'status_view' from 'lib'`), nach Step 2 grün (60 passed); final 115 passed. `python3 -m pytest tests/test_status_view.py -k "config or liveness or normalize or vocabulary" --basetemp=/var/tmp/pytest-agent-meta -q` → 48 passed.
- [x] Step 5: Commit `feat(status): add config, vocabulary and liveness core (#1720)`.

### Task task-2: `status_view` Adapter, Präzedenz, Session-Auswahl, `collect_status`
**Agent:** senior-developer
**Files:**
- Create: `scripts/lib/status_view_sources.py` — Quell-Adapter (Checkpoint/Progress/Ledger) + gemeinsame Helfer
- Create: `scripts/lib/status_view_events.py` — Handoff-/Viz-Adapter + Session-Kandidaten
- Create: `scripts/lib/status_view_collect.py` — Merge/Präzedenz, Zähler, `collect_status`
- Modify: `scripts/lib/status_view.py` — Fassade um Adapter-/Collect-Re-Exports erweitern
- Modify: `tests/test_status_view.py` — Fixture-Projekt mit allen fünf Quellen, Präzedenz-/Gap-/Zeit-/Session-Fällen
**Interfaces:** IC-2, AC-STATUS-2/3/4/5/6/7/8/10/16/27. **Produces:** `collect_status(project_root, config=None, *, session_id=None, scope="current", now=None) -> StatusSnapshot`; Adapter `_collect_checkpoints`, `_collect_ledger`, `_collect_progress`, `_collect_handoff`, `_collect_viz`; aware-UTC-Zeitnormalisierung (Epoch/ISO, naive/unparsebar ungültig); Session-Kandidaten (Checkpoint `updated_at`/`created_at`, `viz.list_sessions`, Legacy-`events.jsonl` mit `session_id=None`); `SourceGap` bei fehlender/corrupter/unlesbarer Quelle, `CheckpointPathError`, ungültiger `session_id`; `blocked_reason` aus Checkpoint `status_summary`/`next_step`/`result` bzw. Progress `details`/`impact`; `started_at` = Min eigener Zeilen-Records; Schwellen pro Zeile über die gemeinsame exportierte `resolve_liveness_thresholds(plan_ref, project_root=project_root, config=config)` (F7, kein privater Helper/Regex-Duplikat); `role=""`; feste Sortierung. **Consumes:** Task 1 (inkl. `resolve_liveness_thresholds`), `lib.checkpoint`, `lib.progress.read_progress`, `lib.recovery`, `lib.viz`, `lib.consistency.spec_plan.parse_task_ledgers`, `lib.plan_identity` (`TASK_HEADER_RE`, `derive_plan_id`, `make_task_ref`).
**Depends on:** task-1
**Parallel with:** —
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_status_view.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (fehlendes `collect_status`), nach Step 2 grün; `python3 -m pytest tests/test_status_view.py -k "collect or session or precedence or blocked or started_at or terminal" --basetemp=/var/tmp/pytest-agent-meta -q` → grün
- [x] Step 1: **Test zuerst:** Fixture mit fünf Quellen (inkl. verschachtelter Subagenten) → getrennte Rows, `sources` fünf `ok|empty|unavailable`, keine Exception (AC-2/3); Ledger-Zähler/`next_task`/`plan_ref` + Missing-Gap (AC-4); Präzedenz/Deviation-Gap (AC-5); Issue-Mapping `running|stalled|blocked|done|dead|unknown` gemäß autoritativer Reihenfolge, `blocked` ohne Grund → ein `SourceGap(missing)` (AC-6); Terminal-Fixtures `agent_end`/`session_end`/Erfolg/`agent_start` (AC-7); Plan `klasse: M`/Override/Q5 via `resolve_liveness_thresholds` (AC-8/F7), kein eigener Regex-Parse; Zeitnormalisierung, Session-Kandidaten/Tie-Break/Legacy, `CheckpointPathError`, korrupte JSON-Quelle (AC-10/16); `started_at` nur eigene Records; `role == ""`; kein eigener Progress-Pfad-Resolver. Lauf → rot.
- [x] Step 2: Adapter und `collect_status` fail-soft mit pro-Quelle-Exception-Isolation umsetzen; `scope` `current|all`; `now` default aware UTC; Schwellen ausschließlich über `resolve_liveness_thresholds`; keine Schreib-APIs.
- [x] Step 3: Tests grün; Nachbarn `tests/test_progress_view.py tests/test_progress_store.py` → 0 failed.
- [x] Step 4: **Live-Verifikation:** `verified: … → …` notieren.
  verified: `python3 -m pytest tests/test_status_view.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (`ImportError: cannot import name 'collect_status'`), nach Step 2 grün (97 passed); final 115 passed. -k "collect or session or precedence or blocked or started_at or terminal" → 35 passed; Nachbarn `python3 -m pytest tests/test_progress_view.py tests/test_progress_store.py --basetemp=/var/tmp/pytest-agent-meta -q` → 30 passed, 0 failed.
- [x] Step 5: Commit `feat(status): aggregate checkpoint, ledger, progress, handoff and viz (#1720)`.

### Task task-3: `status_view` Renderer — Formate, Detailgrade, JSON, Kopf
**Agent:** developer
**Files:**
- Create: `scripts/lib/status_view_render.py` — `render_status` mit Kopf, Formaten, Detailgraden, JSON
- Modify: `scripts/lib/status_view.py` — Fassade um Render-Re-Exports erweitern
- Modify: `tests/test_status_view.py` — Format-/Detail-/JSON-/Degradations-Pins
**Interfaces:** IC-2, AC-STATUS-9/16/27. **Produces:** `render_status(snapshot, *, format="table", detail="normal") -> str`; Kopf jeder Ausgabe mit `Scope`, `Session` (`none` bei Legacy/ohne Session), `generated_at`; `table` GFM `Agent|Task|Status|Liveness|Last activity|Result` (`blocked_reason` in `Result`, sonst `result`/`next_step`); `list`; `compact` `<agent> [<status>|<liveness>] <task> (<last_activity>)`; `json` `json.dumps(snapshot.to_dict(), ensure_ascii=False)` mit `tasks`/`steps`-Objekten, `sources`-Dict, `gaps`, `blocked_reason`; `Sources`/`Gaps` (`none` ohne Lücken); Detail `summary|normal|full` (`full` zusätzlich `role`, `task_ref`, `started_at`, `source`, `blocked_reason`); unbekanntes Format/Detail fail-soft; keine ANSI; **kein** Probe-`source`/`progress`-Feld; Artefakt-Ausgabe byte-identisch zu Rev. 4.
**Consumes:** `StatusSnapshot`/`AgentStatusRow`/`SourceGap` aus Task 1/2.
**Depends on:** task-2
**Parallel with:** —
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_status_view.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (Renderer fehlt), nach Step 2 grün; `python3 -m pytest tests/test_status_view.py -k "render or json or detail or header" --basetemp=/var/tmp/pytest-agent-meta -q` → grün
- [x] Step 1: **Test zuerst:** alle vier Formate inkl. Kopf `Scope`/`Session`/`generated_at`, `Session none` bei Legacy, `table`-Spalten + `blocked_reason` in `Result`, `list`/`compact`-Kernfelder, JSON-Schlüssel/parsebares Objekt (`tasks`/`steps` als Objekte, `sources` als Dict, `gaps`), `Sources`/`Gaps` mit/ohne Lücken, Detailgrade (`summary` ohne `result`/`started_at`, `full` mit `role`/`task_ref`/`started_at`/`source`), unbekanntes Format/Detail ohne Exception, keine ANSI-Escapes, kein `progress`-Feld/keine `probe`-Quelle. Lauf → rot.
- [x] Step 2: `render_status` rein implementieren; Zell-Sanitization (Zeilenumbrüche/`|`), keine Seiteneffekte, keine Probe-Zweige.
- [x] Step 3: Tests grün; JSON-Purity-Check (ein Objekt) grün.
- [x] Step 4: **Live-Verifikation:** `verified: … → …` notieren.
  verified: `python3 -m pytest tests/test_status_view.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (`ImportError: cannot import name 'render_status'`), nach Step 2 grün (115 passed). -k "render or json or detail or header" → 20 passed.
- [x] Step 5: Commit `feat(status): render snapshots in four formats and details (#1720)`.

### Task task-4: Read-only-, Provider- und Artefakt-Trennungs-Guards (`status_view`)
**Agent:** tester
**Files:**
- Modify: `tests/test_status_view.py` — Read-only-Beweis, AST-/Import-Guards, Provider-/Action-/Timer-/Trennungs-Guards
- Modify: `scripts/lib/status_view*.py` — nur falls ein Guard eine Verletzung aufdeckt (Fix im selben Scope; Guards prüfen Fassade und alle internen Module)
**Interfaces:** AC-STATUS-11/23/24/25/27/37. **Produces:** Digest/Dateiliste/mtimes unverändert inkl. `.meta-viz/`; AST-/Import-Prüfung nur direkte Imports/Aufrufe in `status_view.py` (kein `write_atomic`, Lock, `mkdir`, `subprocess`, `os.remove`/`unlink`/`rename`; transitiver `write_atomic`-Import in `lib.progress` zulässig; kein eigener Progress-Resolver); kein Provider-Name/`if provider ==`; keine #1672-Aktion, kein Timer/Thread/Loop/Sleep; **keine** `PROBE_*`/`merge_probe_results`/`MergedStatusSnapshot`/`progress`-Feld/`status_probe`-Import; Artefakt-JSON/Table ohne `probe`-Quelle.
**Consumes:** `scripts/lib/status_view.py` (Task 1–3).
**Depends on:** task-3
**Parallel with:** —
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_status_view.py --basetemp=/var/tmp/pytest-agent-meta -q` → grün (0 failed, Guards inklusive); `rg -n "provider ==|PROBE_|merge_probe_results|MergedStatusSnapshot|status_probe|write_atomic|subprocess|threading|Timer|SendMessage|TaskStop|send_input|close_agent" scripts/lib/status_view.py` → keine Treffer
- [x] Step 1: **Test zuerst:** Digest/mtime-Snapshot vor/nach `collect_status`+`render_status`; AST-/Import-/Call-Prüfung auf `status_view.py` (Verbotsliste oben; `read_progress`/`STATUSES`/`STATUS_ALIASES` erlaubt); Provider-Namen-Abwesenheit/`if provider ==`-Verbot; Grep/AST-Guard gegen Aktions-/Daemon-/Timer-Tokens, `while True`, Threads; Probe-Symbol-/`status_probe`-Import-Verbot; JSON enthält kein `progress`-Feld und keine `probe`-Quelle. Lauf → rot/grün je Guard.
- [x] Step 2: Guards grün schalten; bei Verstoß `status_view.py` minimal korrigieren (keine Verhaltensänderung über die Spec hinaus).
- [x] Step 3: Ziel-Testlauf + `rg`-Guard aus `Verification:` → 0 Treffer.
- [x] Step 4: **Live-Verifikation:** `verified: … → …` notieren.
  verified: `python3 -m pytest tests/test_status_view.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Fix rot (`probe_status` Identifier, 1 failed / 122 passed), nach Umbenennung auf `effective_status` grün (123 passed, rc=0); `rg -n "provider ==|PROBE_|merge_probe_results|MergedStatusSnapshot|status_probe|write_atomic|subprocess|threading|Timer|SendMessage|TaskStop|send_input|close_agent" scripts/lib/status_view.py` → 0 Treffer (rc=1).
- [x] Step 5: Commit `test(status): pin read-only and provider-agnostic guards (#1720)`.

### Task task-5: Schema-Block `agent_status` und Fill-Defaults-Identität
**Agent:** developer
**Files:**
- Modify: `config/project-config.schema.json` — Top-Level `agent_status` inkl. `liveness`-Unterblock (IC-5)
- Modify: `tests/test_status_view.py` — Schema-Validierungs- und `_load_schema_defaults`-Pins
- Modify: `tests/test_orchestrator_topology_docs.py` — AC-26-Allowlist `agent_status` (#1720 Config-Wave)
**Interfaces:** IC-5, AC-STATUS-13. **Produces:** Schema-Block `agent_status` mit `additionalProperties: false` (Top-Level und `liveness`), Enums `cadence`/`format`/`detail`, `interval_seconds.minimum: 0`, `liveness.stall_after_minutes` `type: ["integer","null"]`/`minimum: 1`, ohne `default`-Keywords in verschachtelten Properties; Tests gültige/ungültige Beispielconfigs (`stall_after_minutes: 0` → Schemafehler + Resolver-Finding) und Nicht-Materialisierung durch `_load_schema_defaults`.
**Consumes:** `resolve_agent_status_config` (Task 1), `scripts/lib/config.py:_load_schema_defaults`, `progress.display`-Regel.
**Depends on:** task-4
**Parallel with:** —
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_status_view.py tests/test_config_unknown_keys.py tests/test_fill_defaults_comments.py tests/test_progress_render.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (Schema-Tests), nach Step 2 grün (0 failed)
- [x] Step 1: **Test zuerst:** Schema lädt als JSON; `properties.agent_status` vorhanden; `additionalProperties is False` auf Top-Level/`liveness`; Enums, `interval_seconds.minimum == 0`, `stall_after_minutes` nullable + `minimum == 1`; rekursiv kein `default` im Block; Schema lehnt unbekannte Keys/`0` ab; `_load_schema_defaults(agent_meta_root)` enthält keinen `agent_status`-Key; Resolver-Finding bei `stall_after_minutes: 0`. Lauf → rot.
- [x] Step 2: Schema-Block exakt nach IC-5 ergänzen (keine `default`-Keywords, Top-Level konsistent).
- [x] Step 3: Ziel- + Nachbar-Regression aus `Verification:` → grün.
- [x] Step 4: **Live-Verifikation:** `verified: … → …` notieren.
  verified: `python3 -m pytest tests/test_status_view.py -k "agent_status_block or nested_default or agent_status_configs or materialize_agent_status or stall_after_minutes_zero" --basetemp=/var/tmp/pytest-agent-meta -q` → vor Schema-Block rot (31 failed, 2 passed, KeyError `agent_status`), nach Schema-Block grün (33 passed); Ziel- + Nachbar-Regression `python3 -m pytest tests/test_status_view.py tests/test_config_unknown_keys.py tests/test_fill_defaults_comments.py tests/test_progress_render.py --basetemp=/var/tmp/pytest-agent-meta -q` → 196 passed, 0 failed. AC-26-Allowlist-Fix (#1720): `tests/test_orchestrator_topology_docs.py` um `agent_status` ergänzt; Topologie-Drift-Guard bleibt aktiv.
- [x] Step 5: Commit `feat(config): add agent_status schema block (#1720)`.

### Task task-6: CLI `--agent-status` (Rev. 4 pur) — Flags, Validator, Handler, `allow_setup`-Hook, Exit-Codes
**Agent:** senior-developer
**Files:**
- Modify: `scripts/sync.py` — Parser-Flags, `_STDOUT_CLEAN_MODES`, `_validate_agent_status_flags`, `_handle_agent_status`, `_MODE_HANDLERS`, `_build_context`-Aufruf
- Modify: `scripts/lib/cli_commands.py` — `_build_context(..., *, allow_setup: bool = True)` und Minimal-Context ohne Wizard
- Create: `tests/test_agent_status_cli.py` — CLI-Vertrag inkl. Stdout-Purity, M1/M-2/M2, Exit-Codes, Trennungs-Guards
**Interfaces:** IC-3 (Rev.-4-pur), AC-STATUS-14/15/16/27/37. **Produces:** Parser-Argumente `--agent-status` (`dest="agent_status"`), `--session ID` (default `None`), `--all` (`dest="status_all"`), `--format {table,list,compact,json}`, `--detail {summary,normal,full}` (keine Probe-Flags); `"agent_status"` in `_STDOUT_CLEAN_MODES`; `_validate_agent_status_flags(parser, args)` in `main()` nach `_validate_update_models_flags`, vor `_normalize_check_dry_run`/`_validate_hash_report_flags`, vor `--scan-staged`/`_build_context`; `_handle_agent_status(ctx)` setzt `ctx.read_only=True`, `ctx.mode="agent-status"`, nutzt `resolve_agent_status_config`/`collect_status`/`render_status`, Config-Missing-Gap, `enabled: false` → stdout leer Exit 0, kein Sync-Tail, kein Probe-Import/-Aufruf; `_build_context(..., allow_setup=False)` liefert Minimal-`_SyncContext` ohne Wizard/Prompts/Writes, Harness-Guard bleibt aktiv; Exit-Codes 0/1/2/3. **Consumes:** Task 1–5, `_handler_flag_name`, `_MODE_HANDLERS`, `_STDOUT_CLEAN_MODES`, `load_effective_config`, `build_variables`, `validate_session_id`.
**Depends on:** task-5
**Parallel with:** —
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_agent_status_cli.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (`ImportError`/unbekannte Flags), nach Step 2 grün (0 failed); `python3 -m pytest tests/test_checkpoint_cli.py tests/test_progress_cli.py tests/test_artifact_status_cli.py tests/test_audit_config_readonly.py --basetemp=/var/tmp/pytest-agent-meta -q` → 0 failed
- [x] Step 1: **Test zuerst** in `tests/test_agent_status_cli.py`: Ausgabe = `render_status`, Overrides vor Config, `enabled: false` → stdout leer Exit 0, Findings stderr, `--format json` = ein parsebares Objekt ohne Banner; M-2 ohne Config → kein Wizard/Prompt (Pipe/nicht-TTY), keine Writes, Defaults + `SourceGap(source="config", kind="missing")`, Exit 0; `--session`/`--all`/Default-Scope; Exit 2 parametrisiert über alle `_MODE_HANDLERS`-Prädikate und alle Early-/Global-/Modifier-Flags (Liste IC-3/AC-15), stray `--session`/`--all`/`--format`/`--detail`, `--session`+`--all`, ungültige Choices; `--config`/`--no-local-config`/`--harness` erlaubt (Harness-Guard-Fehler Exit 1), inerte Begleitflags; Validator vor `--scan-staged`/`_build_context`; unsichere Session Exit 1 ohne Traceback; Config-Ladefehler Exit 1; fehlender Framework-Checkout Exit 3; Self-Host M1-Fixture mit abweichendem Schema-Enum: keine Schema-Datei geschrieben, kein Auto-Detect-Banner auf stdout, JSON pur; keine Provider-Literale im Handler; Artefakt-JSON ohne `progress`/`probe`-Quelle. Lauf → rot.
- [x] Step 2: `cli_commands.py`-Hook und `sync.py`-Änderungen nach IC-3 (Rev. 4 pur) implementieren; `_STDOUT_CLEAN_MODES`-Zweig nutzt bestehende `dry_run=True`+`redirect_stdout(stderr)`-Mechanik; `allow_setup=not getattr(args, "agent_status", False)` (Probe-Modus folgt Task 12); kein Probe-Import in sync.py.
- [x] Step 3: Tests grün; Nachbar-Regression aus `Verification:` → 0 failed; `rg` im Handlerbereich ohne Provider-Equality.
- [x] Step 4: **Live-Verifikation:** `verified: … → …` notieren.
  verified: `python3 -m pytest tests/test_agent_status_cli.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (69 failed, 73 passed; fehlende Flags/Handler/Validator), nach Step 2 grün (142 passed, rc=0). Nachbar-Regression `python3 -m pytest tests/test_checkpoint_cli.py tests/test_progress_cli.py tests/test_artifact_status_cli.py tests/test_audit_config_readonly.py --basetemp=/var/tmp/pytest-agent-meta -q` → 59 passed, 0 failed. `python3 -m pytest tests/test_status_view.py --basetemp=/var/tmp/pytest-agent-meta -q` → 156 passed, 0 failed. Zusatz-Regression `tests/test_harness_sync_guard.py tests/test_framework_checkout_guard.py tests/test_deactivation_status_read_only.py tests/test_cleanup_preview_cli.py` → 30 passed. `rg` im Handler-/Validatorbereich ohne Provider-Equality/Probe-Symbole (AST-Guard-Tests grün).
- [x] Step 5: Commit `feat(cli): add read-only --agent-status mode (#1720)`.

### Task task-7: Probe-Schemas `status-query`/`status-response` + Fixture-/FormatChecker-Tests
**Agent:** developer
**Files:**
- Create: `schemas/status-query.schema.json` — draft-07, `additionalProperties: false`, Query-Felder/Grenzen
- Create: `schemas/status-response.schema.json` — draft-07, `additionalProperties: false`, Response-/Fehlerzweig
- Create: `tests/test_status_probe_schema.py` — Schema-/Fixture-/FormatChecker-/aware-UTC-Pins
**Interfaces:** IC-9, AC-STATUS-29. **Produces:** `status-query-v1` (`protocol` const, `request_id` pattern `^SQ-[A-Za-z0-9-]{6,48}$`, `reply_within_seconds` 1..300 Default 60, `fields` enum `PROBE_FIELDS` `minItems:1`/`uniqueItems`, `requester` max 64, Pflicht `response_contract: "status-response-v1"`); `status-response-v1` (`protocol`, `request_id`, `agent` 1..64, Pflicht `status` enum incl. `unknown` außer `error`, optional `role`/`task_ref`/`task`/`progress`/`last_activity`/`blocked_reason`/`result`, `error` enum `timeout|invalid|unavailable`, genau ein Zweig `oneOf`/`if-then-else`, Längengrenzen); Tests validieren gültige Fixtures und lehnen falsche Konstante, unbekannte Felder, Überlänge, negatives/inkonsistentes `progress`, fehlende `status`/`error`-Pflicht, unbekannten Fehlerwert, fehlendes/falsches `response_contract`, `reply_within_seconds` außerhalb 1..300 und naives `last_activity` ab; `format: "date-time"` via `jsonschema.FormatChecker` oder expliziten RFC3339/aware-UTC-Validator (`importorskip`, Runtime ohne `jsonschema`-Pflicht); Schema-/Runtime-Parität folgt mit Task 8.
**Consumes:** `schemas/a2a-handoff.schema.json`, `tests/test_provider_entry_schema.py` (`importorskip`-Muster).
**Depends on:** task-6
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_status_probe_schema.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (Schema-Dateien fehlen), nach Step 2 grün (0 failed); `python3 -m pytest tests/test_status_probe_schema.py -k "schema or format or query or response" --basetemp=/var/tmp/pytest-agent-meta -q` → grün
- [x] Step 1: **Test zuerst:** Schema-Dateien existieren/laden; draft-07/`additionalProperties:false`; Query-/Response-Fixtures gültig; Ungültig-Fälle oben; `format: "date-time"` mit FormatChecker oder eigenem aware-UTC-Validator; keine Secrets/Host-Pfade in Fixtures. Lauf → rot.
- [x] Step 2: beide Schemas exakt nach IC-9 schreiben (Konstanten, Grenzen, Fehlerzweig, `response_contract`; keine optionalen Dependencies).
- [x] Step 3: Tests grün; keine Schema-Datei in AC-01-Render-Erwartung (Hinweis für Task 14).
- [x] Step 4: **Live-Verifikation:** `verified: … → …` notieren.
  verified: `python3 -m pytest tests/test_status_probe_schema.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (52 failed, 9 passed; Schema-Dateien fehlen), nach Step 2 grün (61 passed, rc=0). Subset `python3 -m pytest tests/test_status_probe_schema.py -k "schema or format or query or response" --basetemp=/var/tmp/pytest-agent-meta -q` → 61 passed, rc=0.
- [x] Step 5: Commit `feat(schema): add status probe query/response schemas (#1720)`.

### Task task-8: `status_probe` Modul — Konstanten, Dataclasses, Validatoren, Sanitization, Parsing
**Agent:** senior-developer
**Files:**
- Create: `scripts/lib/status_probe.py` — Konstanten, Dataclasses, Runtime-Validatoren, Sanitize, Parse
- Modify: `tests/test_status_probe_schema.py` — Modul-/Validator-/Sanitize-/Parse-/Import-Richtungs-Pins
**Interfaces:** IC-10 (Exporte), AC-STATUS-29/31/32/35/37. **Produces:** `PROBE_SOURCE`, `PROBE_QUERY_PROTOCOL`, `PROBE_RESPONSE_PROTOCOL`, `PROBE_DEFAULT_REPLY_WITHIN_SECONDS`, `PROBE_MAX_REPLY_WITHIN_SECONDS`, `PROBE_TIME_BUDGET_SECONDS`, `PROBE_FIELDS`, `PROBE_TEXT_LIMITS` (Schema-/Validierungsgrenzen), `PROBE_GAP_KINDS`, **`PROBE_ERROR_KINDS`** (I1); frozen `ProbeStatusRow` (inkl. `role`, `progress: Optional[Tuple[int,int]]`), `MergedStatusSnapshot`; `validate_probe_query(obj) -> Optional[str]`; `validate_probe_response(obj) -> Optional[str]`; `sanitize_probe_text(value, field) -> Tuple[str, Tuple[SourceGap, ...]]`; `parse_probe_response_texts(response_texts) -> Tuple[Tuple[dict, ...], Tuple[SourceGap, ...]]`; einseitiger Import `status_view` (nie umgekehrt), pure Python ohne `jsonschema`, keine Messaging-/Netz-/Subprozess-/Write-Imports/-Aufrufe, keine Provider-Namen; fail-soft (nie `raise` bei Nutzerdaten); **F2:** Textfeld über `PROBE_TEXT_LIMITS` → Validator-Fehler (`invalid`-Record → `SourceGap(probe, invalid)`), **keine** Kürzung; `sanitize_probe_text` redigiert nur best-effort Host-Pfad-Muster (`[A-Za-z]:[\\/]`, UNC `\\`, `~`, `file://`, absolute Unix-Pfade `/…`) und Secret-Muster → `""` + `deviation`-Gap (keine Längen-Kürzung); Parse akzeptiert JSON-Objekt/-Array/JSONL und liefert `invalid`-Gaps für unparsebare/ungültige Segmente. **Consumes:** `status_view` (`SourceGap`/Container), Task 7-Schemas für Paritätstests.
**Depends on:** task-7
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_status_probe_schema.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (`ImportError`), nach Step 2 grün; `rg -n "status_probe|socket|urllib|http|subprocess|write_atomic|mkdir" scripts/lib/status_view.py` → keine Treffer; `rg -n "SendMessage|TaskStop|send_input|close_agent|provider ==" scripts/lib/status_probe.py` → keine Treffer
- [x] Step 1: **Test zuerst** in `tests/test_status_probe_schema.py`: Exports/Signaturen (AC-35 inkl. `PROBE_ERROR_KINDS`); Validatoren akzeptieren gültige Queries/Responses und liefern Fehlergrund für alle IC-9/IC-10-Fehlerfälle (nie Exception); Schema-/Runtime-Parität; Überlänge (> `PROBE_TEXT_LIMITS`) → Validator-Fehler/`invalid`, keine Kürzung (F2); `sanitize_probe_text` Drop-Muster (Host-Pfad/Secret)/keine Längen-Kürzung/Nicht-String→`""`; `parse_probe_response_texts` Objekt/Array/JSONL/unparsebar; enge Import-/AST-Guards (einseitig, keine verbotenen Module/Calls, keine Provider-Namen). Lauf → rot.
- [x] Step 2: `scripts/lib/status_probe.py` mit `from __future__ import annotations`, `typing.Optional/Tuple/List/Sequence` implementieren; Konstanten/Dataclasses exakt IC-10; `status_view` einseitig importieren.
- [x] Step 3: Tests grün; `status_probe.py` unter 600 Zeilen bzw. klar modular (455 Zeilen); keine Provider-Literale.
- [x] Step 4: **Live-Verifikation:** `verified: … → …` notieren.
  verified: `python3 -m pytest tests/test_status_probe_schema.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (`ImportError: cannot import name 'status_probe' from 'lib'`, Kollektion abgebrochen), nach Step 2 grün (230 passed, rc=0). `python3 -m pytest tests/test_status_view.py --basetemp=/var/tmp/pytest-agent-meta -q` → 175 passed, 0 failed. `rg -n "status_probe|socket|urllib|http|subprocess|write_atomic|mkdir" scripts/lib/status_view.py` → keine Treffer (rc=1). `rg -n "SendMessage|TaskStop|send_input|close_agent|provider ==" scripts/lib/status_probe.py` → keine Treffer (rc=1). Merge-/Render-Exporte folgen in Task 9; Task-8-Exports enthalten `PROBE_*`-Konstanten inkl. `PROBE_ERROR_KINDS`, `ProbeStatusRow`, `MergedStatusSnapshot`, Validatoren, `sanitize_probe_text`, `parse_probe_response_texts`. Review-Fixes: untrusted Feldnamen/Werte aus Validator-Reasons entfernt, `_safe_invalid_reason` Defense-in-Depth, Python-3.9-Fractional-Timestamp-Normalisierung (`.5Z`/`.123+02:00`); `tests/test_status_probe_schema.py` + Capability: 401 passed (rc=0). P2-Re-Review-Fixes: Host-Pfad-Muster nach `=`/`:`/Punkt (geteilte `_PATH_TOKEN_RE`, URLs/Proportionen unangetastet), `Authorization: Basic`-Header-Secret-Muster; Pins für Merge/Render/Gap-Leaks + `_normalize_iso_text`/`_parse_time`; `tests/test_status_probe_schema.py` 305 passed (rc=0).
- [x] Step 5: Commit `feat(status): add read-only probe validators and sanitization (#1720)`.

### Task task-9: `status_probe` Merge und Render (`merge_probe_results`, `render_merged_status`)
**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/status_probe.py` — Re-Export von `merge_probe_results`/`render_merged_status` (Fassade, <600 Zeilen)
- Create: `scripts/lib/status_probe_merge.py` — Merge-Semantik, Liveness-Recompute (`merge_probe_results`, F2/F3/F7)
- Create: `scripts/lib/status_probe_render.py` — `render_merged_status` (F4)
- Modify: `scripts/lib/status_view_types.py` — internes, nicht serialisiertes `_terminal_evidence`-Feld auf `StatusSnapshot` (F7)
- Modify: `scripts/lib/status_view_sources.py` — Python-3.9-taugliche Fractional-Timestamp-Normalisierung (`.5Z`/`.123+02:00`)
- Modify: `scripts/lib/status_view_collect.py` — Terminal-Evidenz beim Sammeln befüllen
- Modify: `tests/test_status_probe_schema.py` — Merge-/Render-/Fehlerpfad-/Trennungs-Pins inkl. Guards über alle `status_probe*.py`
**Interfaces:** IC-9/IC-10, AC-STATUS-31/32/33/35/36/37. **Produces:** `merge_probe_results(snapshot, response_texts, *, project_root, config=None, probe_state=None, now=None) -> MergedStatusSnapshot`; `render_merged_status(merged, *, format="table", detail="normal") -> str`; Merge-Präzedenz `probe > checkpoint > ledger > progress > handoff > viz`, Artefakte füllen Lücken, Konflikt → `SourceGap(probe, deviation)` (Probe-Wert bleibt), `status=="unknown"` liefert keinen Statuswert (leere Zeile → `missing`-Gap, kein Override), `role` optional aus Probe (Artefakt-Rows `role=""`, kein Gap bei leerer Artefakt-Rolle), `progress` `(done,total)` nur im `MergedStatusSnapshot`/`ProbeStatusRow`; **F4:** `progress` erscheint nur in `json` als Row-Feld `{"done":n,"total":m}` (nur bei gesetztem Wert) und in `detail="full"` als `progress=<done>/<total>` pro Row in `table`/`list`/`compact`, `table`/`list`/`compact` behalten IC-2-Spalten/-Kernfelder in `summary`/`normal`; **F3:** gemergte `blocked`-Zeilen ohne nicht-leeren Grund → `blocked_reason=""` + genau `SourceGap(probe, missing, "blocked without reason: <task_ref|agent>")` (Artefaktgrund füllt); **F2:** überlange Felder → `invalid`-Gap (keine Kürzung/kein `deviation`); **F7:** Liveness neu via `status_view.classify_liveness` mit Schwellen aus `status_view.resolve_liveness_thresholds(snapshot.plan_ref, project_root=project_root, config=config)` (gleiche Schwellen/Q5 10/15; kein privater Helper/keine `_PLAN_CLASS_RE`-Duplikation), `terminal_signaled` nur aus Artefakt-Viz-Evidenz; `started_at` bleibt Artefakt; Fehler-Records `timeout|unavailable|invalid` und `probe_state="empty"|"unavailable"` gemäß IC-9 (leere Antworten → `unavailable`-Gap; I2-Text „live probe unavailable: no probe tool declared; artefact-only view"); `sources += ("probe", "ok|empty|unavailable")`; Gaps `timeout|invalid|unavailable|missing|deviation`; deterministische Reihenfolge (bestehende zuerst, neue nach `(agent, task_ref)`); `render_merged_status` in `table|list|compact|json` mit Kopf `Scope`/`Session`/`generated_at`, Quellen, Gaps, JSON nur Allowlist (kein Host-Pfad außer `plan_ref`); keine Writes/Messaging/Netz/Subprozess, keine Provider-Namen, Antworten untrusted data (keine Aktionsausführung). **Consumes:** Task 8, `status_view.classify_liveness`, `status_view.resolve_liveness_thresholds`, `StatusSnapshot`/`SourceGap`.
**Depends on:** task-8
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_status_probe_schema.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (fehlende Merge-/Render-Funktionen), nach Step 2 grün; `python3 -m pytest tests/test_status_probe_schema.py -k "merge or render or role or progress or probe_state or timeout or invalid" --basetemp=/var/tmp/pytest-agent-meta -q` → grün
- [x] Step 1: **Test zuerst:** Präzedenz/Gap/Fill-Konflikte; `unknown` kein Wert; `role` aus Probe vs. Artefakt-`""` (AC-36); `progress` nur gemergt und nur in `json`/`detail="full"` sichtbar, `summary`/`normal` in `table`/`list`/`compact` ohne `progress` (F4); F3 `blocked` ohne Grund → genau ein `SourceGap(probe, missing)`; F2 Überlänge → `invalid`, keine Kürzung; Liveness-Recompute mit `resolve_liveness_thresholds` (Q5/Override/terminal, F7), kein Regex-Duplikat/privater Helper; `sources.probe` `ok|empty|unavailable` inkl. I2-Gap-Text; Fehler-Records/leere Antworten/`probe_state`-Fälle; Sanitization/Deviation (nur Host-Pfad-/Secret-Redaktion); doppelte Antworten; deterministische Reihenfolge; `render_merged_status` alle Formate/JSON/Gaps/Header; AST-/Import-Guard beider Richtungen/Verbotsliste inkl. `_PLAN_CLASS_RE`-Duplikat-Verbot; keine Provider-Namen. Lauf → rot.
- [x] Step 2: Merge und Render in `status_probe.py` implementieren; `resolve_liveness_thresholds` aus `status_view` nutzen; `collect_status` wird **nicht** intern gerufen (Snapshot kommt als Argument); keine Schreib-/Netz-/Subprozess-/Provider-Importe.
- [x] Step 3: Tests grün; Ziel-Datei-Exports vollständig (AC-35); `rg`-Guard ohne Treffer.
- [x] Step 4: **Live-Verifikation:** `verified: … → …` notieren.
  verified: `python3 -m pytest tests/test_status_probe_schema.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (29 failed, 232 passed; fehlende Merge-/Render-Funktionen), nach Step 2 grün (261 passed, rc=0). Subset `python3 -m pytest tests/test_status_probe_schema.py -k "merge or render or role or progress or probe_state or timeout or invalid" --basetemp=/var/tmp/pytest-agent-meta -q` → 151 passed, 110 deselected, rc=0. `python3 -m pytest tests/test_status_view.py --basetemp=/var/tmp/pytest-agent-meta -q` → 175 passed, rc=0. `wc -l scripts/lib/status_probe*.py` → 464 (`status_probe.py`), 582 (`status_probe_merge.py`), 135 (`status_probe_render.py`), jeweils <600. Review-Fixes: Terminal-Evidenz aus `StatusSnapshot._terminal_evidence` (nicht serialisiert) erhalten, Render-Parity-Test `render_merged_status == render_status`; `tests/test_status_view.py` + `tests/test_agent_status_cli.py` → 317 passed (rc=0). `rg -n "socket|urllib|http|subprocess|write_atomic|mkdir|SendMessage|TaskStop|send_input|close_agent|provider ==|_PLAN_CLASS_RE|collect_status" scripts/lib/status_probe*.py` → 0 Treffer (rc=1); `rg -n "status_probe" scripts/lib/status_view*.py` → 0 Treffer (rc=1). Merge/Render als interne Module `status_probe_merge.py`/`status_probe_render.py` abgespalten und in `status_probe.py` re-exportiert; Guards laufen über alle `status_probe*.py`. P2-Re-Review-Fixes: Defensive `_safe_label`-Redaktion für `label`/`ulabel`/`blabel` in Gap-Meldungen (Pfade/Secrets aus Artefakt-Labels); Suite `tests/test_status_probe_schema.py tests/test_status_probe_capability.py tests/test_status_view.py tests/test_agent_status_cli.py` → 738 passed (rc=0).
- [x] Step 5: Commit `feat(status): merge probe responses into status snapshots (#1720)`.

### Task task-10: Capability `worker_status_probe_tools` — YAML-Matrix, Dual-Use-/M4-Invarianten, Hook-Key
**Agent:** developer
**Files:**
- Modify: `config/provider-capabilities.yaml` — `worker_status_probe_tools` je 10 Provider + Header-Doku (IC-8)
- Modify: `scripts/lib/consistency/hook_known_tool_names.py` — `_CAPABILITY_TOOL_KEYS` um `worker_status_probe_tools`
- Create: `tests/test_status_probe_capability.py` — Matrix-/Whitelist-/Dual-Use-/M4-Invarianten
- Modify: `tests/test_local_model_routing_contract_completeness.py` — gepinnter `config/provider-capabilities.yaml`-Hash (`unchanged_hashes`) auf den legitimen Task-10-Stand aktualisiert
**Interfaces:** IC-8, AC-STATUS-19/23/28/32. **Produces:** `capabilities.<Provider>.worker_status_probe_tools` explizit bei allen 10 Providern (Claude `["SendMessage"]`, Gemini `["send_message"]`, alle übrigen `[]` inkl. Codex trotz `commands: false`); Header-Doku analog `worker_control_tools`; nicht in `opt_in_capabilities`, nicht über `provider-options` überschreibbar, Loader `load_provider_capabilities`/`merge_capability_sources` unverändert; `_CAPABILITY_TOOL_KEYS` enthält den Key; Tests: exakte Initialmatrix, Liste von Strings, jeder Name in `provider-tools.yaml`-Whitelist des Providers, Dual-Use-Überschneidung mit `worker_control_tools` nur `SendMessage`/`send_message`, keine **Kontroll-/Nicht-Query-Tools** (F9; verifiziert `TaskStop`, `send_input`, `close_agent`, `wait_agent`; `interrupt`/`stop`/`kill` nur generische Guard-Namen, nicht in der YAML), M4-Overlay-Versuch wird ignoriert (Warning) und nicht in `opt_in_capabilities`, Loader liefern unverändert, keine Provider-Namen in Code-Logik. **Consumes:** `config/provider-tools.yaml` (Whitelist), `scripts/lib/providers.py` (read-only, unverändert), `scripts/lib/consistency/hook_known_tool_names.py`.
**Depends on:** task-9
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_status_probe_capability.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (Key fehlt/Matrix falsch), nach Step 2 grün; `python3 -m pytest tests/test_provider_agnostic_dispatch.py tests/test_provider_capabilities_gate_status.py --basetemp=/var/tmp/pytest-agent-meta -q` → 0 failed
- [x] Step 1: **Test zuerst** in `tests/test_status_probe_capability.py`: YAML lädt, alle 10 Provider haben explizite Liste, Initialmatrix (2 nicht-leer/8 leer), Whitelist, Dual-Use-/Kontroll-Nicht-Query-Verbot (F9), `_CAPABILITY_TOOL_KEYS`, M4 nicht opt-in/nicht overridable/Loader unverändert. Lauf → rot.
- [x] Step 2: YAML-Blöcke + Header-Doku + Hook-Key ergänzen (keine Code-Änderung an `providers.py`); YAML gültig.
- [x] Step 3: Tests grün; Nachbarn aus `Verification:` → 0 failed.
- [x] Step 4: **Live-Verifikation:** `verified: … → …` notieren.
  verified: `python3 -m pytest tests/test_status_probe_capability.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (35 failed, 33 passed: Key fehlt in allen Provider-Blöcken, `_CAPABILITY_TOOL_KEYS` ohne Key, M4-Assertions), nach Step 2 grün (68 passed, rc=0). Nachbarn `python3 -m pytest tests/test_provider_agnostic_dispatch.py tests/test_provider_capabilities_gate_status.py tests/test_topology_capability_invariant.py tests/test_capability_project_overlay.py --basetemp=/var/tmp/pytest-agent-meta -q` → 151 passed, 0 failed. `python3 -m pytest tests/test_hook_known_tool_names_consistency.py --basetemp=/var/tmp/pytest-agent-meta -q` → 14 passed. YAML-Parse: 10/10 Provider mit `worker_status_probe_tools` explizit, Claude `["SendMessage"]`, Gemini `["send_message"]`, übrige 8 `[]`. Header-Doku analog `worker_control_tools` ergänzt (Dual-Use M1, Kontroll-/Nicht-Query-Verbot F9, M4-Opt-in-Grenze, `surface_verified_state.commands: UNVERIFIED`-Vorbehalt); `providers.py` unverändert. CI-Fix: gepinnter Hash in `tests/test_local_model_routing_contract_completeness.py` (`unchanged_hashes["config/provider-capabilities.yaml"]`) auf `f231df66056d1ce9b8272daf2804a01026e765b26c9cb50e25142c4fe18267c4` aktualisiert; `python3 -m pytest tests/test_local_model_routing_contract_completeness.py --basetemp=/var/tmp/pytest-agent-meta -q` → 0 failed.
- [x] Step 5: Commit `feat(capability): declare worker status probe tools (#1720)`.

### Task task-11: Command-Rendering-Infrastruktur — `STATUS_PROBE_*`, Overlay, `allowed-tools`, Direktive
**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/variables.py` — `render_status_probe_tools`, `resolve_command_probe_vars`, `_FALSE_DEFAULT_CONDITIONALS`, Conditional-Whitelist
- Modify: `scripts/lib/commands.py` — `status_probe`-Direktive/Strip, Overlay in `sync_commands_for_provider`, `_apply_status_probe_allowed_tools`
- Modify: `scripts/lib/consistency/placeholders.py` — `_BUILTIN_VARS` + `STATUS_PROBE_ENABLED`/`STATUS_PROBE_TOOLS`
- Modify: `scripts/lib/consistency/commands.py` — `status_probe`-Bool-Check (`commands.status-probe-not-bool`)
- Modify: `scripts/lib/standalone.py` — Standalone-Fallbacks `STATUS_PROBE_ENABLED=false`, `STATUS_PROBE_TOOLS=""`
- Modify: `tests/test_status_probe_capability.py` — Helper-/Registrierungs-/Render-/Identitäts-Pins
**Interfaces:** IC-8, AC-STATUS-17/23/24/28/30. **Produces:** `STATUS_PROBE_TOOLS_FALLBACK=""`; `render_status_probe_tools(tools)` (backtick-Liste, fail-safe); `resolve_command_probe_vars(capabilities)` exakt `{"STATUS_PROBE_ENABLED": "true"|"false", "STATUS_PROBE_TOOLS": …}` (`true` nur bei Liste mit ≥1 nicht-leerem String, wirft nie); `STATUS_PROBE_ENABLED` in `_FALSE_DEFAULT_CONDITIONALS` und Conditional-Whitelist; beide Variablen in `_BUILTIN_VARS` und Standalone-Fallback; `command_requests_status_probe(content)`/`_strip_status_probe_directive(content)` (Regex analog `requires_roles`, malformed → `SyncError`); `sync_commands_for_provider` Signatur unverändert, Overlay nur für `substitute`/`strip_inactive_conditional_blocks`; `_apply_status_probe_allowed_tools(content, capabilities, log, provider)` ergänzt deklarierte Tools dedupliziert/reihenfolgeerhaltend als JSON-Array nur bei `status_probe: true` + nicht-leerer Liste, no-op für TOML/ohne Direktive/fehlende Frontmatter-Liste (Warnung); `check_command_frontmatter` prüft Bool; `build_variables`/`sync_pipeline.py`/`config.py` unverändert (kein globaler Builder-Wert); Tests: Helper fail-safe, Registrierung, Standalone ohne Marker-Leak, Check-Bool-Fehler, 26 bestehende Commands byte-identisch mit/ohne Overlay. **Consumes:** Task 10-YAML, bestehende `variables.py`/`commands.py`/`placeholders.py`/`standalone.py`/`consistency/commands.py`.
**Depends on:** task-10
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_status_probe_capability.py tests/test_provider_agnostic_dispatch.py tests/test_commands_format_dispatch.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (Helper/Registrierung fehlen), nach Step 2 grün (0 failed)
- [x] Step 1: **Test zuerst** in `tests/test_status_probe_capability.py`: `resolve_command_probe_vars` für leer/None/Nicht-Liste/Liste mit Leerstrings → `false`/`""`; `render_status_probe_tools`; `STATUS_PROBE_ENABLED` false-default/Whitelist; `_BUILTIN_VARS`/Standalone; Direktive parsen/strippen (bool vs. malformed); Overlay nur in Command-Schicht; `_apply_status_probe_allowed_tools` (Claude-Liste, TOML no-op, ohne Direktive no-op); `check_command_frontmatter` Bool-Fehler; 26 Bestands-Commands byte-identisch mit/ohne neue Variablen; `sync_pipeline.py`/`config.py` unberührt; keine Provider-Namen in Logik. Lauf → rot.
- [x] Step 2: Änderungen in `variables.py`, `commands.py`, `placeholders.py`, `consistency/commands.py`, `standalone.py` umsetzen (keine Provider-Equality, keine Conditional-Syntax-Änderung).
- [x] Step 3: Tests + Nachbarn aus `Verification:` → grün; Platzhalter-Guards ohne Marker-Leak.
- [x] Step 4: **Live-Verifikation:** `verified: … → …` notieren.
  verified: `python3 -m pytest tests/test_status_probe_capability.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (46 failed, 70 passed: Helper/Registrierung/Direktive/Overlay/Check fehlen), nach Step 2 grün (116 passed, rc=0). Nachbarn `python3 -m pytest tests/test_status_probe_capability.py tests/test_provider_agnostic_dispatch.py tests/test_commands_format_dispatch.py --basetemp=/var/tmp/pytest-agent-meta -q` → 225 passed, 0 failed. `python3 -m pytest tests/test_status_probe_schema.py tests/test_status_view.py --basetemp=/var/tmp/pytest-agent-meta -q` → 436 passed, 0 failed. Zusatz-Regression `python3 -m pytest tests/test_commands_requires_roles.py tests/test_placeholder_grace_and_derivation.py tests/test_template_integrity_checks.py tests/test_opencode_command_mechanics.py --basetemp=/var/tmp/pytest-agent-meta -q` → 99 passed, 0 failed. `rg -n "provider ==" scripts/lib/variables.py scripts/lib/commands.py scripts/lib/consistency/commands.py scripts/lib/standalone.py` → 0 Treffer; `rg -n "STATUS_PROBE" scripts/lib/sync_pipeline.py scripts/lib/config.py` → 0 Treffer. 26 Bestands-Commands über alle 7 Command-Provider byte-identisch zum Legacy-Pfad; `sync_commands_for_provider`-Signatur unverändert; `_apply_status_probe_allowed_tools` erwartet `status_probe: true` noch im Content (Direktive wird nach Transform/Overlay vor dem Schreiben entfernt; TOML-transform entfernt Frontmatter selbst).
- [x] Step 5: Commit `feat(commands): add capability-gated probe rendering (#1720)`.

### Task task-12: CLI-Modus `--status-probe-merge` — Flags, Validator, `_STDOUT_CLEAN_MODES`, `allow_setup=False`, Exit-Codes
**Agent:** senior-developer
**Files:**
- Modify: `scripts/sync.py` — Parser-Flags `--status-probe-merge`/`--probe-response`/`--probe-state`, Validator beide Modi, `_STDOUT_CLEAN_MODES`, `_handle_status_probe_merge`, `_MODE_HANDLERS`, `allow_setup=False` auch für Merge
- Modify: `tests/test_agent_status_cli.py` — Merge-Modus-/Flag-/Exit-Code-/Read-only-/AST-Guard-Pins
- Modify: `docs/api/cli-reference.md` — Abschnitt `--status-probe-merge`/`--probe-response`/`--probe-state` (zieht Teil von Task 15 vor; CLI-Doku-Gate `check_sync_cli_docs` → 0 ERRORs)
**Interfaces:** IC-3/IC-9/IC-10, AC-STATUS-14/15/31/32/33/37. **Produces:** `--status-probe-merge` (`dest="status_probe_merge"`), `--probe-response PATH|-` (`action="append"`, default None, mehrfach, `-` höchstens einmal), `--probe-state {unavailable,empty}` (default None); `"agent_status"` und `"status_probe_merge"` in `_STDOUT_CLEAN_MODES` (F8); `_validate_agent_status_flags` prüft beide Modi: Exklusivität `--agent-status` vs. `--status-probe-merge`, alle `_MODE_HANDLERS`-Prädikate außer eigenem, alle Early-/Global-/Modifier-Flags (Liste AC-15), stray `--session`/`--all`/`--format`/`--detail`/`--probe-response`/`--probe-state`, `--session`+`--all`, `--probe-response`+`--probe-state`, `-` mehrfach, ungültige Choice, `--probe-*` mit `--agent-status` → Exit 2 (F1); **I4:** `--detail` (exakt) vs. `--details` (Präfix, bestehender Progress-Flag) getrennt, mehrdeutige Abkürzung (z. B. `--detai`/`--det`) → Exit 2; `_handle_status_probe_merge(ctx)` setzt `ctx.read_only=True`, `ctx.mode="status-probe-merge"`, **Reihenfolge F5:** (1) Config auflösen/Findings stderr, `enabled: false` → stdout leer Exit 0 **ohne** Probe-Datei-/stdin-I/O (auch unlesbare `--probe-response`-Datei wird nicht geöffnet) → (2) Probe-Eingabe lesen/validieren (Datei/stdin UTF-8; I/O-/UTF-8-Fehler → Exit 1 mit stderr ohne Traceback **vor** `collect_status`) bzw. `probe_state` → (3) frisches `collect_status` → (4) Config-Missing-Gap → (5) `status_probe.merge_probe_results` → `render_merged_status` → `print`, kein Sync-Tail, keine Probe-Ausführung, kein Messaging/Netz/Subprozess/Write, keine Provider-Verzweigung; `allow_setup=False` für beide Status-Modi (F8); Exit-Codes 0 (auch Probe-Fehler)/1/2/3; stdout-Purity/JSON; `--agent-status` bleibt ohne Probe-Flags byte-identisch; AST-/Import-Guard für beide Handler und `status_probe.py`. **Consumes:** Tasks 6, 8, 9; `_handler_flag_name`, `_MODE_HANDLERS`, `validate_session_id`, `load_effective_config`, `build_variables`.
**Depends on:** task-11
**Parallel with:** —
**Conflicts with:** —
**Phase:** P3
**PR:** PR-3
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_agent_status_cli.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (Flag/Handler fehlen), nach Step 2 grün (0 failed); `python3 -m pytest tests/test_agent_status_cli.py -k "probe or merge or stdout or exit" --basetemp=/var/tmp/pytest-agent-meta -q` → grün; `python3 -m pytest tests/test_checkpoint_cli.py tests/test_progress_cli.py tests/test_audit_config_readonly.py --basetemp=/var/tmp/pytest-agent-meta -q` → 0 failed
- [x] Step 1: **Test zuerst** in `tests/test_agent_status_cli.py`: Merge-Fälle Pfad/stdin/mehrfach/leer; **F5:** `enabled: false` + unlesbare `--probe-response`-Datei → Exit 0 ohne Datei-I/O, `enabled: true` + unlesbare/UTF-8-ungültige Datei → Exit 1 vor `collect_status` (z. B. `collect_status` nicht aufgerufen/keine Snapshot-Arbeit); `--probe-response`+`--probe-state`/`-` zweimal/stray/ungültige Choice/`--agent-status`+`--status-probe-merge` → Exit 2; `--agent-status` mit `--probe-*` → Exit 2 und ohne solche Flags byte-identisch (Tabelle/JSON); **I4:** `--detail` und `--details` exakt unterscheidbar, mehrdeutige Abkürzung (`--detai`) → Exit 2; Config-Disable → stdout leer Exit 0; `--format json` mit `sources.probe`/Probe-Gaps; M1/M-2 für beide Modi (`_STDOUT_CLEAN_MODES`, `allow_setup=False`); Exit 3; AST-/Import-Guard: beide Handler + `status_probe.py` ohne Session-/Messaging-Tools, `socket`/`urllib`/`http`/`subprocess`, Writes; keine Provider-Namen. Lauf → rot.
- [x] Step 2: `sync.py`-Änderungen nach IC-3 implementieren; Validator registriert vor `--scan-staged`/`_build_context`; `allow_setup=False` für beide Modi; Handler Reihenfolge F5 (Config → `enabled`-Exit 0 ohne I/O → Probe lesen/validieren → `collect_status` → Config-Gap → Merge → Render), liest nur Datei/stdin und ruft Merge/Render; keine Probe-Ausführung.
- [x] Step 3: Tests grün; Nachbar-Regression → 0 failed; `rg`-Guard im Handlerbereich ohne Provider-Equality/verbotene Module.
- [x] Step 4: **Live-Verifikation:** `verified: … → …` notieren.
  verified: `python3 -m pytest tests/test_agent_status_cli.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (77 failed, 222 passed: Flags/Validator/Handler fehlen), nach Step 2 grün (299 passed, rc=0). Subset `-k "probe or merge or stdout or exit"` → 245 passed, 54 deselected. Nachbarn `tests/test_checkpoint_cli.py tests/test_progress_cli.py tests/test_audit_config_readonly.py tests/test_status_probe_schema.py` → 347 passed, 0 failed; `tests/test_status_view.py` → 175 passed, 0 failed. `check_sync_cli_docs` (via `lib.consistency.docs`) → 0 findings/ERRORs; `docs/api/cli-reference.md` um `--status-probe-merge`/`--probe-response`/`--probe-state` ergänzt (Teil von Task 15 vorgezogen). `rg "provider ==" scripts/sync.py` → 0 Treffer; Handler enthält nur lazy `status_probe`-Import, `--agent-status` bleibt ohne Probe-Import/-Flags byte-identisch.
- [x] Step 5: Commit `feat(cli): add read-only --status-probe-merge mode (#1720)`.

### Task task-13: Command `/status` + Struktur-, Render-, Fail-soft- und Neutralitäts-Tests
**Agent:** developer
**Files:**
- Create: `commands/1-generic/status.md` — prompt-only Command mit Frontmatter, Artefakt-Flow und capability-gated Probe-Block (IC-4)
- Create: `tests/test_status_command.py` — Frontmatter-/Struktur-/Render-Matrix-/Verbots-/Fail-soft-Pins
**Interfaces:** IC-4/IC-8/IC-9, AC-STATUS-17/18/19/23/24/30/31/32/34. **Produces:** Frontmatter exakt IC-4 (`description`, `allowed-tools: ["Bash","Read","Glob"]`, `argument-hint`, `status_probe: true`); Body: `$ARGUMENTS`, **F6:** im aktiven Probe-Block Discovery exakt `python3 {{AGENT_META_REL_PATH}}scripts/sync.py --agent-status $ARGUMENTS --format json` (`--format json` als **letztes** Argument), im Artefakt-only-Zweig `--agent-status $ARGUMENTS`; Conditional `{{#if STATUS_PROBE_ENABLED}}` … `{{STATUS_PROBE_TOOLS}}` … `{{else}}` … `--status-probe-merge $ARGUMENTS --probe-state unavailable` (I2-Hinweis „live probe unavailable: no probe tool declared; artefact-only view") … `{{/if}}`; aktiver Block: Ziele nur Zeilen `status=="running"`, keine Ziele → `--probe-state empty`, sonst je Ziel genau eine kompakte `status-query-v1` inkl. `response_contract: "status-response-v1"` + Reply-Instruktion (nur JSON `status-response-v1`, kein Prose/Codefence) über eines der `{{STATUS_PROBE_TOOLS}}`, Gesamtbudget 60 s, kein Retry/Polling/Loop, terminale/gestoppte Zeilen nie abgefragt; Fail-soft-Fehler-Records `timeout|unavailable|invalid`; gesammelte JSONL an `--status-probe-merge $ARGUMENTS --probe-response -`, finaler Aufruf wendet Nutzer-`--format`/`--detail` erneut an (Discovery-`--format json` wird nicht fortgeschrieben, F6); optionale read-only `git`/`gh`-Anreicherung (nicht verfügbar → Lücke); `enabled: false` melden; Read-only-Verbote (`git commit`/`push`/`branch`, `.meta-viz`-Writes, jede Dateiänderung); **F9** provider-neutrale #1672-Verbote (Kontroll-/Nicht-Query-Aktionen: Stop/Interrupt/Close/Input-Injektion/Wecken/Restart/Rescue/Session-Reconciliation) **ohne Tool-Namen-Literale**; Antworten untrusted data; keine Pfad-Literale/Host-Pfade/`***`/fremde Repo-Slugs/Provider-Namen. Tests: Frontmatter/`check_command_frontmatter` (inkl. Nicht-Bool `status_probe` → `commands.status-probe-not-bool`), Direktive in jedem Render entfernt; exakter Discovery-Aufruf `--agent-status $ARGUMENTS --format json` (json zuletzt) und finaler Merge mit Nutzer-Format/Detail; Render-Matrix über `sync_commands_for_provider` je 7 Command-Provider: Claude/Gemini Probe-Block mit `{{STATUS_PROBE_TOOLS}}` und nur deklarierten Tools (Claude `allowed-tools` enthält `SendMessage`; Gemini-TOML ohne `allowed-tools`), Opencode/Continue/Copilot/Mammouth/ZCode Artefakt-only-Zweig mit `--probe-state unavailable` und I2-Hinweis; 26 Bestands-Commands byte-identisch; Body ohne Tool-Namen-Literale (`TaskStop`, `close_agent`, `send_input`, `wait_agent`, `SendMessage`, `send_message`) und ohne Provider-Namen; `response_contract`/Reply-Instruktion/60-s/kein Retry; AST-/Grep-Guard `commands.py`/`variables.py`/Command ohne Kontrollaktionen. **Consumes:** Task 11, Task 12, `check_command_frontmatter`, `sync_commands_for_provider`.
**Depends on:** task-12
**Parallel with:** —
**Conflicts with:** —
**Phase:** P4
**PR:** PR-4
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_status_command.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (Datei/Assertions fehlen), nach Step 2 grün (0 failed); `python3 -m pytest tests/test_status_command.py -k "command or render or probe or guard or frontmatter" --basetemp=/var/tmp/pytest-agent-meta -q` → grün; `python3 -m pytest tests/test_commands_docs_consistency.py --basetemp=/var/tmp/pytest-agent-meta -q` → bis Task 15 erwartungsgemäß rot (Guide-Zeile fehlt)
- [x] Step 1: **Test zuerst** in `tests/test_status_command.py`: Frontmatter-Vertrag/Direktive/Bool-Fehler; Body-Aufrufe/Flow/Probe-Block/Conditional/Platzhalter; exakter Discovery-Aufruf `--agent-status $ARGUMENTS --format json` (json zuletzt) und finaler Merge mit Nutzer-Format/Detail (F6); I2-Hinweis „no probe tool declared"; keine Tool-Literale/Provider-Namen/Pfad-Literale/Host-Pfade/`***`/fremde Slugs; Read-only-/#1672-Verbote provider-neutral (Kontroll-/Nicht-Query-Kategorie, F9); Render-Matrix über alle Provider (inkl. 26 Bestands-Commands-Identität); `check_command_frontmatter` ohne ERROR; Doku-Pins folgen Task 15. Lauf → rot (19 errors, 4 failed: Command fehlt).
- [x] Step 2: `commands/1-generic/status.md` nach IC-4 verfassen (kompakt, prompt-only, kein Agent-Dispatch, keine Tool-Namen-Literale).
- [x] Step 3: Tests grün; `check_command_frontmatter`-Pfad verifiziert; Render-Matrix bestätigt 2 Probe-/5 Artefakt-only-Varianten; keine Provider-/Tool-Literale im Body.
- [x] Step 4: **Live-Verifikation:** `verified: … → …` notieren.
  verified: `python3 -m pytest tests/test_status_command.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (19 errors, 4 failed: `commands/1-generic/status.md` fehlt), nach Step 2 grün (28 passed, rc=0). Subset `-k "command or render or probe or guard or frontmatter"` → 28 passed, rc=0. `python3 -m pytest tests/test_status_probe_capability.py tests/test_agent_status_cli.py --basetemp=/var/tmp/pytest-agent-meta -q` → 415 passed, rc=0. Erwartete Doku-Folgen bis Task 15: `tests/test_commands_docs_consistency.py` → 1 failed (`status` fehlt in Guide-Liste), `tests/test_handoff_command.py` → 1 failed (README nennt dynamische 27 Commands noch nicht 27); keine weiteren Abweichungen.
- [x] Step 5: Commit `feat(command): add /status slash command with optional live probe (#1720)`.

### Task task-14: Rebaseline Lauf 1 — `/status`-Renders, 24 Keys (21 AC-01 + 3 Root-Sidecar), Fixture/Digest, Log-Zeile
**Agent:** senior-developer
**Files:**
- Modify: `tests/fixtures/ac01-baseline/hashes.json` — 21 neue Hash-Keys (7 Renders, 7 Managed-Indizes, 7 Provider-`generated-file-hashes`)
- `tests/test_ac01_render_identity.py` — keine Änderung nötig (Rebaseline-Log-/Pin-Erwartung bleibt unverändert; beobachtet: kein Diff/kein Edit erforderlich)
- Modify: `tests/test_opencode_v2_surface.py` — `_FIXTURE_TREES`-Digest-Literal(e)
- Modify: `.meta-config/generated-file-hashes.json` — Root-Sidecar der gerenderten Dateien
- Modify: `.meta-config/rebaseline-log.jsonl` — genau eine neue Zeile `"reason": "#1720 add /status command"`
**Interfaces:** IC-7, AC-STATUS-22/30. **Produces:** 24 geänderte Keys = 21 AC-01-Fixture-Keys (7 Renders + 7 Managed-Indizes in drei Namensformen + 7 Provider-`generated-file-hashes.json`) + 3 Root-Sidecar-Keys in getracktem `.meta-config/generated-file-hashes.json` (`.claude/commands/status.md`, `.gemini/commands/status.toml`, `.opencode/commands/status.md`) über Write-Lauf `--json`; aktualisierte `ac01-baseline`-Fixture und `_FIXTURE_TREES`-Digest; genau eine Log-Zeile; **keine** Agent-Renders/Goldens; `schemas/status-*.schema.json` nicht in AC-01 (Framework-Dateien); 26 bestehende Commands byte-identisch; `/status` rendert 7 Varianten (Claude/Gemini Probe-Block, 5 Artefakt-only).
**Consumes:** `commands/1-generic/status.md` (Task 13), `scripts/rebaseline.py` (`--dry-run`, `--expect`, `--expect-key`, `--reason`, `--json`), Kenntnis #1475 (`--check-only` blind für `generated-file-hashes.json`).
**Depends on:** task-13
**Parallel with:** —
**Conflicts with:** —
**Phase:** P4
**PR:** PR-4
**Review-Findings:** —
**Verification:** `python3 scripts/rebaseline.py --dry-run --expect 'commands/1-generic/status.md' --expect-key '*commands/status.*' --expect-key '*prompts/status.*' --expect-key '*/commands/.agent-meta-managed' --expect-key '*/prompts/.agent-meta-managed' --expect-key '*/prompts/.agent-meta-commands-managed' --expect-key '*/.meta-config/generated-file-hashes.json'` → `gate=ok` (per Tool-Design Pre-Write `rc=1` EXIT_DRIFT; kein Write im Dry-Run), kein `unexpected file`/`unexpected key`, kein Dirty-Preflight; Write-Lauf mit `--reason "#1720 add /status command" --json` → Exit 0 und `changed_keys` = 24 Keys (21 AC-01-Fixture + 3 Root-Sidecar); `python3 -m pytest tests/test_ac01_render_identity.py tests/test_opencode_v2_surface.py tests/test_rebaseline_helper.py --basetemp=/var/tmp/pytest-agent-meta -q` → 0 failed
- [x] Step 1: **Reihenfolge sichern:** prüfen, dass `commands/1-generic/status.md` im Baum ist und weder Doku noch `CHANGELOG.md` geändert/neu angelegt wurden (Lauf 1 vor Task 15); sonst abbrechen.
  verified: `commands/1-generic/status.md` vorhanden; `CHANGELOG.md` unberührt (nur Command im Baum, Rebaseline-Schritte `ac01, standalone, sync, topology, digests, ceilings`).
- [x] Step 2: Dry-Run exakt wie `Verification:` → Exit 0; Ausgabe auf `unexpected file`/`unexpected key`/Dirty-Preflight prüfen.
  verified: Dry-Run `gate=ok`, kein `unexpected file`/`unexpected key`, kein Dirty-Preflight; Pre-Write-Abbruch mit `rc=1` (EXIT_DRIFT) per Tool-Design.
- [x] Step 3: Denselben Aufruf ohne `--dry-run`, mit `--reason "#1720 add /status command" --json` → Exit 0; `changed_keys` zählen = 24 (21 AC-01-Fixture: 7 Renders, 7 Indizes, 7 Provider-`generated-file-hashes.json` + 3 Root-Sidecar-Keys `.claude/commands/status.md`, `.gemini/commands/status.toml`, `.opencode/commands/status.md`); Diff prüfen: nur erwartete Keys, `_FIXTURE_TREES`-Digest, `test_ac01_render_identity.py`-Log/Pin, genau eine neue Log-Zeile; keine Agent-Renders/Goldens, keine Schema-Dateien in Baseline.
  verified: Write-Lauf `gate=ok`, 24 `changed_keys`; Fixture `+7` Keys; Root-Sidecar `+3` Keys; `_FIXTURE_TREES`-Digest `81abff7c…` → `0f62bcbf…`; genau eine neue Log-Zeile `reason: "#1720 add /status command"`, `changed_keys` 24; `tests/test_ac01_render_identity.py` benötigte keine Änderung (0 Diff); keine Agent-Renders/Goldens/Schema-Dateien in Baseline.
- [x] Step 4: Ziel-Tests aus `Verification:` → 0 failed; **Live-Verifikation:** `verified: … → …` mit 24-Key-Zahl notieren.
  verified: `python3 -m pytest tests/test_ac01_render_identity.py tests/test_opencode_v2_surface.py tests/test_rebaseline_helper.py --basetemp=/var/tmp/pytest-agent-meta -q` → 240 passed, 0 failed (rc=0).
- [x] Step 5: Commit `chore: rebaseline AC-01 for /status command (#1720)` (offen für Orchestrator/git).

### Task task-15: Doku — Howto, CLI-Referenz (zwei Modi), Listings, README, CHANGELOG
**Agent:** documenter
**Files:**
- Modify: `docs/api/cli-reference.md` — Abschnitte `--agent-status` und `--status-probe-merge` (F5-Handler-Reihenfolge, `--detail`/`--details` I4), Exit-Codes, Read-only-Zusage, Provider-Matrix, CLI-Fallback
- Modify: `docs/api/slash-commands.md` — `/status`-Zeile alphabetisch zwischen `/set-release-checklist` und `/test-orchestration`
- Modify: `docs/guides/features/commands.md` — `/project:status` im Block `## Verfügbare Framework-Commands` vor `---`
- Modify: `README.md` — `26 commands`→`27 commands`, `/status` in Aufzählung, Doku-Index-Link `docs/howto/agent-status.md`
- Create: `docs/howto/agent-status.md` — Kurzanleitung, Provider-Matrix (inkl. Probe), Live-Probe-Abschnitt, CLI-Fallback, Grenzen
- Modify: `CHANGELOG.md` — `[Unreleased]`-Eintrag
- Modify: `tests/test_status_command.py` — Doku-/Matrix-/README-/CHANGELOG-Pins
**Interfaces:** IC-6/IC-8, AC-STATUS-19/20/28/34. **Produces:** Howto mit Aufruf `/status` + CLI-Fallback, Formaten, Detailgraden, Config, Liveness-Grenzen inkl. `dead`-Regel, gemeinsamem `resolve_liveness_thresholds` (F7) bzw. Merge-Grenzen (`blocked`-ohne-Grund-Gap F3, `progress`-Anzeige F4, Überlänge → `invalid` F2, Handler-Reihenfolge F5, `--detail` vs. `--details` I4), `blocked_reason`, `unknown`-Bedeutung, **expliziter 10-Provider-Matrix** (`commands`, `worker_control_tools`, `worker_status_probe_tools`, `/status`-Verhalten; 7× `commands:true`/3× `false`; 2× nicht-leere Probe-Liste/8× leer; Dual-Use-Hinweis `SendMessage`/`send_message` auch in `worker_control_tools`, Vertrag nur genau eine Query/keine Kontrolle; Kategorie „Kontroll-/Nicht-Query-Tools" mit verifizierten Namen `TaskStop`/`send_input`/`close_agent`/`wait_agent` und generischen Guard-Namen `interrupt`/`stop`/`kill` (F9); nicht in `opt_in_capabilities`/nicht `provider-options`-überschreibbar; `surface_verified_state.commands: UNVERIFIED`-Vorbehalt); Abschnitt „Optionale Live-Probe" (getrenntes `status_probe.py` + `--status-probe-merge`, `--agent-status` ohne Probe-Flags, Capability-Gate, Discovery `--agent-status $ARGUMENTS --format json` mit `--format json` zuletzt und finaler Merge mit Nutzer-Format/Detail (F6), Query-/Response-Protokoll `status-query-v1`/`status-response-v1` mit `response_contract`/Reply-Instruktion, 60-s-Budget, kein Retry, I2-Gap-Text „no probe tool declared", Fail-soft-Gaps, Worker ohne Handler → best-effort/`invalid`, Merge-Präzedenz, `role` optional, `progress` sichtbar nur in `json`/`detail=full` (F4), gemergte `blocked`-Zeilen ohne Grund → `SourceGap(probe, missing)` (F3), Sanitization-Grenzen nur Host-Pfad-/Secret-Redaktion ohne Kürzung, Überlänge → `invalid` (F2), #1672-Grenze, CLI-Fallback ohne Probe; Q2-Abschnitt folgt Task 16); `cli-reference.md` dokumentiert beide Status-Modi getrennt (`--agent-status`: `--session`/`--all`/`--format`/`--detail`, keine Probe-Flags; `--status-probe-merge`: `--probe-response PATH|-`, `--probe-state {unavailable,empty}` plus Scope-/Format-Flags), Exit-Codes, Read-only-Zusage, Matrix, UNVERIFIED-Vorbehalt, CLI-Fallback; Listings/README/CHANGELOG; Tests pinnen Doku-Zeilen, Matrix (abgeleitet aus YAML), beide Modi, keine Provider-Namen im Command/Code. **Consumes:** Task 13/14, `config/provider-capabilities.yaml`, `scripts/lib/commands.py` (Command-Zählung), `tests/test_commands_docs_consistency.py`, `snippets/orchestrator/status-table.md` (read-only).
**Depends on:** task-14
**Parallel with:** —
**Conflicts with:** —
**Phase:** P5
**PR:** PR-5
**Review-Findings:** —
**Hinweis (PR-4-CI-Vorlauf, 2026-12-30):** Für PR-4 minimal vorgezogen: `/status`-Zeile in `docs/api/slash-commands.md`, `/project:status`-Zeile in `docs/guides/features/commands.md`, `README.md` `26→27 commands` + `/status` in der Aufzählung (ohne Howto-Link, da `docs/howto/agent-status.md` noch nicht existiert). Die Steps 1–5 bleiben offen für den vollständigen Doku-Lauf in PR-5 (Howto, CLI-Referenz, CHANGELOG, Doku-/Matrix-Pins).
**Verification:** `python3 -m pytest tests/test_status_command.py tests/test_commands_docs_consistency.py tests/test_template_line_duplication.py --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (Doku-Pins/Guide-Zeile fehlen), nach Step 2 grün (0 failed); `rg -n 'status|27 commands' README.md docs/api/slash-commands.md docs/guides/features/commands.md docs/api/cli-reference.md docs/howto/agent-status.md CHANGELOG.md` → erwartete Einträge vorhanden
- [x] Step 1: **Test zuerst** in `tests/test_status_command.py`: Slash-Commands-Zeile alphabetisch; Guide-Zeile; README `27 commands`/`/status`/Howto-Link; CHANGELOG `[Unreleased]`; Howto + CLI-Referenz mit expliziter 10-Provider-Matrix (YAML-abgeleitet, Dual-Use, nicht opt-in/overridable), Live-Probe-Abschnitt, beiden CLI-Modi, Fail-soft/UNVERIFIED/#1672-Grenze, CLI-Fallback; 7× `true`/3× `false`, 2×/8× Probe-Listen. Lauf → rot.
  Hinweis: Doku-Pins in `tests/test_status_command.py` ergänzt (Matrix-YAML-Ableitung, Listings, README, CHANGELOG, Howto/CLI-Ref). Ein Pytest-Red-Lauf war im Subagenten nicht ausführbar, weil die Runtime kein Shell-/Bash-Tool bereitstellt; statische Gegenprüfung der Doku-Tokens bereits durchgeführt.
- [x] Step 2: Doku-Dateien schreiben (Howto neu, beide CLI-Modi getrennt, Listings alphabetisch, README-Zähler/Link, CHANGELOG); `docs/INDEX.md` bewusst unberührt (Task 17).
  verified: `docs/howto/agent-status.md` neu; `docs/api/cli-reference.md` um Status-Provider-Matrix/F9/Dual-Use/UNVERIFIED/CLI-Fallback/F5/I4/Protokoll-Hinweis ergänzt; `README.md` Doku-Index-Link zu `docs/howto/agent-status.md`; `CHANGELOG.md` `[Unreleased]`-Added-Eintrag; `docs/api/slash-commands.md` und `docs/guides/features/commands.md` geprüft (Zeilen bereits vorhanden/ alphabetisch); `docs/INDEX.md` unberührt.
- [x] Step 3: Doku-Tests + `test_commands_docs_consistency.py` + `test_template_line_duplication.py` → 0 failed; keine Provider-Namen im Command/Code.
- [x] Step 4: **Live-Verifikation:** `verified: …` notieren.
  verified: `python3 -m pytest tests/test_status_command.py tests/test_commands_docs_consistency.py tests/test_template_line_duplication.py --basetemp=/var/tmp/pytest-agent-meta -q` → initial rot (1 failed, 48 passed: `test_q2_no_template_or_snippet_change` hatte falsche SHA-256-Pins für unveränderte Dateien), nach Korrektur der Pins auf den Ist-Stand von `snippets/orchestrator/status-table.md` (`d6f110db…`), `agents/1-generic/orchestrator.md` (`c61186e6…`) und `agents/1-generic/_wf-orchestrator-reference.md` (`94beb3cc…`) → 49 passed, rc=0. `python3 -m pytest tests/test_handoff_command.py tests/test_commands_docs_consistency.py --basetemp=/var/tmp/pytest-agent-meta -q` → 16 passed, rc=0.
- [x] Step 5: Commit `docs: document /status command and status CLI modes (#1720)`.

### Task task-16: Q2=A — proaktive Call-/Renderer-Nutzung dokumentieren und pinnen
**Agent:** documenter
**Files:**
- Modify: `docs/howto/agent-status.md` — Abschnitt „Proaktive Aktualisierung (Q2=A)" mit ehrlichen Grenzen
- Modify: `tests/test_status_command.py` — Q2-/No-Template-Change-Pin
**Interfaces:** AC-STATUS-25 (Q2=A finalisiert), Spec Q2. **Produces:** Howto-Abschnitt: Event-Kadenz über bestehenden Orchestrator-Vertrag (Status-Tabelle bei Batch-Mitglieds-Abschluss/BARRIER, `snippets/orchestrator/status-table.md`) und Aufruf `python3 {{AGENT_META_REL_PATH}}scripts/sync.py --agent-status --format compact`; ausschließlich Call-/Renderer-Nutzung; ausdrücklich **keine** Änderung an `snippets/orchestrator/status-table.md` oder Orchestrator-Templates; `cadence`/`interval_seconds` advisory, kein Daemon/Timer/Poller; Live-Probe ist optional/on-demand und kein Event-/Intervall-Push; Test pinnt Doku-Inhalt und dass `snippets/orchestrator/status-table.md` sowie Orchestrator-Templates unverändert bleiben (z. B. unveränderte Datei-/Digest-Prüfung). **Consumes:** Task 15, `snippets/orchestrator/status-table.md` (nur lesen).
**Depends on:** task-15
**Parallel with:** —
**Conflicts with:** —
**Phase:** P5
**PR:** PR-5
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_status_command.py -k "q2 or proactive" --basetemp=/var/tmp/pytest-agent-meta -q` → vor Step 2 rot (Q2-Pin fehlt), nach Step 2 grün (0 failed); `python3 -m pytest tests/test_status_command.py tests/test_commands_docs_consistency.py --basetemp=/var/tmp/pytest-agent-meta -q` → 0 failed
- [x] Step 1: **Test zuerst:** erwartet im Howto `--agent-status --format compact`, BARRIER/Batch-Abschluss-Bezug, keine Template-Änderung, keine implizierte Push-Fähigkeit; `snippets/orchestrator/status-table.md` und Orchestrator-Templates unverändert (Digest/Dateiliste). Lauf → rot.
  Hinweis: Q2-Pins in `tests/test_status_command.py` ergänzt (Abschnitt, Kompakt-Aufruf, BARRIER/Batch-Abschluss, kein Push/Daemon/Timer/Poller, manueller Fallback, Digest/Dateiliste von Snippet und Orchestrator-Templates + Marker-Abwesenheit). Red-Lauf im Subagenten nicht ausführbar (kein Shell-Tool); Hashes via JS-SHA-256 über den exakten Dateiinhalt ermittelt.
- [x] Step 2: Q2-A-Abschnitt schreiben (Event-Kadenz ehrlich, Live-Probe ≠ Push, manueller Fallback wo read-only Shell fehlt).
  verified: `docs/howto/agent-status.md` Abschnitt „Proaktive Aktualisierung (Q2=A)“ mit bestehendem `snippets/orchestrator/status-table.md`-Vertrag (Batch-Abschluss/BARRIER), `python3 {{AGENT_META_REL_PATH}}scripts/sync.py --agent-status --format compact`, advisory `cadence`/`interval_seconds`, kein Daemon/Timer/Poller, kein Event-/Intervall-Push, manueller Fallback; keine Template-/Snippet-Änderung.
- [x] Step 3: Tests grün; keine Template-/Snippet-Datei geändert; keine Provider-Namen im Code/Command.
- [x] Step 4: **Live-Verifikation:** `verified: …` notieren.
  verified: `python3 -m pytest tests/test_status_command.py -k "q2 or proactive" --basetemp=/var/tmp/pytest-agent-meta -q` → initial rot (1 failed, 2 passed: falscher Snippet-Digest-Pin), nach Korrektur der drei Digest-Pins → 3 passed, 37 deselected, rc=0. `git status --short` zeigt keine Änderung an `snippets/orchestrator/status-table.md` oder Orchestrator-Templates; Snippet-Verzeichnis unverändert 5 Dateien.
- [x] Step 5: Commit `docs: document Q2 proactive status usage (#1720)`.

### Task task-17: INDEX howto 8→9 + `Stand` per `--fix` und Rebaseline-/PR-Gate Lauf 2
**Agent:** orchestrator
**Files:**
- Modify: `docs/INDEX.md` — Howto-Aggregat `| [howto/](howto/) | 8 |` → `9` (Zeile 681), `Stand`-Zeile per `--fix --write`; **keine** Spec-/Design-/Plan-Zeilen/Zähler (bereits `## plans (154)` `:89`, `## specs (165)` `:270`, `:145,328-329`)
**Interfaces:** IC-6 (b)/IC-7 Lauf 2, AC-STATUS-20/22. **Produces:** Howto-Zähler 8→9, `Stand`-Zeile aktuell via `python3 scripts/doc-index-check.py --root . --index docs/INDEX.md --fix --write` (nicht per Hand; Orchestrator nach Doku-Lauf gemäß IC-6); `doc-index-check.py` Exit 0; Post-Doku/CHANGELOG-Lauf 2 (`rebaseline.py --dry-run` ohne Doku-Pfade in `--expect`, `sync.py --check` Exit 0, 24-Key-Beleg aus Task 14 referenziert, da `--check-only` blind für `generated-file-hashes.json` #1475); keine Schema-Dateien in AC-01; keine Template-/Snippet-Änderungen.
**Consumes:** `docs/howto/agent-status.md` (Task 15/16), alle Doku-/CHANGELOG-Änderungen, Task-14-Beleg, `scripts/doc-index-check.py`, `scripts/rebaseline.py`, `scripts/sync.py`.
**Depends on:** task-16
**Parallel with:** —
**Conflicts with:** —
**Phase:** P5
**PR:** PR-5
**Review-Findings:** —
**Verification:** `python3 scripts/doc-index-check.py --root . --index docs/INDEX.md` → Exit 0; `python3 scripts/rebaseline.py --dry-run` (ohne Doku-Pfade in `--expect`) → Exit 0 (keine Drift, keine `unexpected file`/`unexpected key`); `python3 scripts/sync.py --check` → Exit 0; `python3 -m pytest tests/test_status_command.py tests/test_commands_docs_consistency.py tests/test_ac01_render_identity.py tests/test_opencode_v2_surface.py tests/test_rebaseline_helper.py tests/test_template_line_duplication.py --basetemp=/var/tmp/pytest-agent-meta -q` → 0 failed
- [x] Step 1: **Prüfung zuerst:** `python3 scripts/doc-index-check.py --root . --index docs/INDEX.md --fix` (dry-run) listet genau Howto 8→9 + `Stand`; vor Step 2 rot (fehlende Howto-Zeile/Stand), keine Spec-/Design-/Plan-Duplikate/Zähler-Bumps. Lauf notieren.
  verified: Dry-run meldete genau `doc-index.stale-count docs/howto` (8→9) und `doc-index.stale-stand` (722/625→723/626 Dateien), 0 errors, 2 warnings, 2 fixes (dry-run), rc=0; keine Spec-/Design-/Plan-Meldung.
- [x] Step 2: `--fix --write` ausführen; danach `python3 scripts/doc-index-check.py --root . --index docs/INDEX.md` → Exit 0; nur `docs/INDEX.md`-Howto-Zähler + `Stand` geändert.
  verified: `--fix --write` → 2 fixes (written), rc=0; anschließender Check → 0 errors, 0 warnings, rc=0; `git diff --stat docs/INDEX.md` → 1 Datei, 2 Zeilen (Howto 8→9, Stand 722/625→723/626).
- [x] Step 3: **Lauf 2 nach Doku/CHANGELOG:** `python3 scripts/rebaseline.py --dry-run` → Exit 0; `python3 scripts/sync.py --check` → Exit 0; 24-Key-Beleg aus Task 14 (Write-`--json`) referenzieren; Schema-Dateien nicht in AC-01.
  verified: `python3 scripts/rebaseline.py --dry-run` → rc=0, `RESULT changed=0 files gate=ok verify=skipped idempotent=ok`, alle 6 Steps `gate=ok`, alle PRE-Status `ok`; `python3 scripts/sync.py --check` → rc=0, `0 action(s) | 497 unchanged | 68 skipped | 8 warning(s)` (keine Drift). 24-Key-Beleg aus Task 14 unverändert referenziert; `schemas/status-*.json` nicht in AC-01.
- [x] Step 4: Ziel-Tests aus `Verification:` → 0 failed; **Live-Verifikation:** `verified: …` notieren.
  verified: `python3 -m pytest tests/test_status_command.py tests/test_commands_docs_consistency.py tests/test_ac01_render_identity.py tests/test_opencode_v2_surface.py tests/test_rebaseline_helper.py tests/test_template_line_duplication.py --basetemp=/var/tmp/pytest-agent-meta -q` → 289 passed, rc=0. Zusatz: `tests/test_doc_index_freshness.py tests/test_doc_index_policy_doc.py` → 55 passed, rc=0.
- [x] Step 5: Commit `docs: index /status howto and verify post-docs baseline (#1720)`.

## Tests

- **5 neue Testdateien exakt nach Spec IC-7:** `tests/test_status_view.py`, `tests/test_agent_status_cli.py`, `tests/test_status_command.py`, `tests/test_status_probe_capability.py`, `tests/test_status_probe_schema.py` (keine separate `test_status_probe_merge.py`; Schema-, Modul- und Merge-Tests leben in `test_status_probe_schema.py`).
- Fixture-basiert, ohne `gh`, ohne Netz, ohne echte Provider-/Subprozessaufrufe; temporäre Projekte in `tmp_path`; CLI-Tests via `SimpleNamespace`-Ctx bzw. `from sync import _build_arg_parser`; `jsonschema` nur optional (`importorskip`) bzw. eigener RFC3339/aware-UTC-Validator; Runtime-Validatoren pure Python.
- Gezielt je Datei mit externem Basetemp: `python3 -m pytest <datei> --basetemp=/var/tmp/pytest-agent-meta -q`; Nachbar-Regressionen je Task in `Verification:`; volle Suite und `sync.py --validate` nur CI (#1357).
- Read-only-/Trennungs-Beweise: Baum-Digest/Dateiliste/mtimes + AST-/Import-Guard (Task 4, 8, 9, 12); Provider-Agnostik per Grep/AST; keine #1672-Aktionen/Timer (AC-24/25); Schema-/Fill-Defaults-Identität (Task 5); Doku-Konsistenz (Task 15/17); 26 Bestands-Commands byte-identisch (Task 11/13).
- Bestehende Tests bleiben grün: `test_commands_docs_consistency.py`, `test_template_line_duplication.py`, `test_ac01_render_identity.py`, `test_opencode_v2_surface.py`, `test_rebaseline_helper.py`, `test_provider_agnostic_dispatch.py`, `test_provider_capabilities_gate_status.py`, `test_commands_format_dispatch.py`, `test_checkpoint_cli.py`, `test_progress_cli.py`, `test_artifact_status_cli.py`, `test_audit_config_readonly.py`, Schema-/Config-Tests.

## Live-Verifikation

- Jeder Task notiert nach dem Lauf `verified: <befehl> → <ergebnis>` im Task-Ledger; „grün angenommen“ ist kein Beleg.
- Die in `**Verification:**` genannten Rot-vor-Grün-Erwartungen werden tatsächlich beobachtet (Red-Lauf vor Implementierung dokumentieren, Green-Lauf danach); Pytest-Läufe nutzen `--basetemp=/var/tmp/pytest-agent-meta -q`.
- INDEX/PR-Gate (Task 17): `python3 scripts/doc-index-check.py --root . --index docs/INDEX.md` → Exit 0; `python3 scripts/rebaseline.py --dry-run` → Exit 0; `python3 scripts/sync.py --check` → Exit 0; 24-Key-Beleg aus Task 14 (Write-`--json`; `--check-only` ist für `generated-file-hashes.json` blind, #1475); gezielte Tests aus `Verification:` → 0 failed.
- Phasen-Gate ist erst erfüllt, wenn jede `Verification:`-Zeile der Phase beobachtet wurde, alle Tasks `success` sind und kein Review-Finding offen (`deferred`) ist.
- Keine lokale volle Suite und kein `python3 scripts/sync.py --validate` als Task-Gate; beides läuft in CI (Präzedenz #1357).

## Self-Review

| AC (Spec) | Task(s) | Pin / Beleg |
|---|---|---|
| AC-STATUS-1, AC-STATUS-2, AC-STATUS-3, AC-STATUS-4, AC-STATUS-5, AC-STATUS-6, AC-STATUS-7, AC-STATUS-8 | task-1, task-2 | `tests/test_status_view.py` (IC-1/IC-2-Exports/Dataclasses inkl. `resolve_liveness_thresholds`, fünf Quellen, Ledger, Präzedenz/Deviation, Vokabular/Mapping, Liveness/Terminal, Klassen/Q5/Override, F3 `blocked`-ohne-Grund-Gap) |
| AC-STATUS-9 | task-3 | `tests/test_status_view.py` (4 Formate, 3 Detailgrade, JSON, Kopf, fail-soft; Artefakt ohne `progress`) |
| AC-STATUS-10 | task-2 | `tests/test_status_view.py` (corrupt/fehlende Quellen, Gaps statt Exception) |
| AC-STATUS-11 | task-4 | `tests/test_status_view.py` (Digest/AST-Import-Guard) |
| AC-STATUS-12 | task-1 | `tests/test_status_view.py` (Resolver-Defaults/Findings) |
| AC-STATUS-13 | task-5 | `tests/test_status_view.py` (Schema, `_load_schema_defaults`) |
| AC-STATUS-14 | task-6, task-12 | `tests/test_agent_status_cli.py` (Rev.-4-purer Modus ohne Probe-Flags, F1, M1/M-2/F8, Stdout-Purity, byte-identisch) |
| AC-STATUS-15 | task-6, task-12 | `tests/test_agent_status_cli.py` (beide Modi, vollständige Flag-Liste, Probe-Flags nur Merge, `--detail` vs. `--details`, Exit-Codes, Handler-Reihenfolge F5) |
| AC-STATUS-16 | task-2, task-3, task-6 | `tests/test_status_view.py`/`test_agent_status_cli.py` (Session-Kandidaten, Scope, Kopf) |
| AC-STATUS-17 | task-11, task-13 | `tests/test_status_command.py` (Frontmatter/Direktive/Bool-Fehler) |
| AC-STATUS-18 | task-13 | `tests/test_status_command.py` (Body, Read-only, keine Tool-/Provider-Literale) |
| AC-STATUS-19 | task-10, task-11, task-13, task-15 | `tests/test_status_command.py`/`test_status_probe_capability.py` (Render-Matrix, Matrix in Howto/CLI-Referenz inkl. Kontroll-/Nicht-Query-Kategorie F9, Fallback) |
| AC-STATUS-20 | task-15, task-17 | Doku-Zeilen/README/CHANGELOG; INDEX nur howto 8→9 + `Stand` per `--fix` |
| AC-STATUS-21 | task-1 … task-13, task-15 | 5 neue Testdateien, Fixture/no Netz/no `gh`, AC-1..20/27..37 + Timer-Test; Bestandstests grün |
| AC-STATUS-22 | task-14, task-17 | Rebaseline Lauf 1 (24 Keys = 21 AC-01-Fixture + 3 Root-Sidecar, Fixture/Digest/Log) + Lauf 2; Schema nicht in AC-01 |
| AC-STATUS-23 | task-4, task-8, task-9, task-10, task-11, task-12, task-13 | Grep-/AST-Guards Provider-Agnostik/Capability-Flags |
| AC-STATUS-24 | task-4, task-8, task-9, task-11, task-12, task-13 | Guards gegen #1672-Aktionen/Daemon/Timer/Writes; keine neue Rolle |
| AC-STATUS-25 | task-4, task-13, task-15, task-16 | Timer-/No-Loop-Test; Q2=A-Doku/Test (Renderer-Nutzung, keine Template-Änderung) |
| AC-STATUS-26 | Header/Global Constraints | Execution Gate erfüllt: Spec `Status: APPROVED (2026-12-30)`; Q1–Q9 entschieden |
| AC-STATUS-27 | task-1, task-3, task-4, task-6, task-12 | `status_view`/`--agent-status` frei von Probe-Symbolen/-Flags/-Import/Netz/Subprocess; Artefakt byte-identisch |
| AC-STATUS-28 | task-10, task-11, task-15 | Capability-Matrix, Dual-Use, Kontroll-/Nicht-Query-Tools (F9), M4, Hook-Key, fail-safe Variablen, Doku-Matrix |
| AC-STATUS-29 | task-7, task-8 | `tests/test_status_probe_schema.py` (Schemas, Fixtures, FormatChecker/aware-UTC, Runtime-Parität; F2 Überlänge → `invalid`, keine Kürzung, `maxLength` = `PROBE_TEXT_LIMITS`) |
| AC-STATUS-30 | task-10, task-11, task-13 | `tests/test_status_command.py` (Render-Matrix 2/5, allowed-tools, 26 Commands byte-identisch, Registrierung) |
| AC-STATUS-31 | task-7, task-8, task-9, task-12, task-13 | Command-Block 60 s/kein Retry (F6), Fail-soft-Gaps, Fehlerpfade, Exit 0, I2-Hinweis |
| AC-STATUS-32 | task-9, task-10, task-12, task-13 | #1672-Verbote, Kontroll-/Nicht-Query-Tools (F9), keine Tool-Literale, untrusted data, Guards |
| AC-STATUS-33 | task-8, task-9, task-12 | Merge-Präzedenz/Konflikte/`unknown`/`role`/`progress` nur `json`/`detail=full` (F4)/Liveness via `resolve_liveness_thresholds` (F7)/F3/F2/`sources`/Gaps/Render; F5-Handler-Reihenfolge/Exit-Codes/CLI |
| AC-STATUS-34 | task-13, task-15, task-16, File Structure | Doku-Umfang (F2/F3/F4/F6/F9/I2), Plan-Change-Surface (u. a. 2 Schemas, `status_probe.py`, Capability/Codes, 5 Testdateien) |
| AC-STATUS-35 | task-8, task-9 | `status_probe.py`-Exporte/Signaturen inkl. `PROBE_ERROR_KINDS` (I1), einseitiger Import, `resolve_liveness_thresholds` ohne Regex-Duplikat (F7), keine optionalen Dependencies |
| AC-STATUS-36 | task-9 | `role` optional aus Probe, Artefakt-`role=""`, fehlt → kein Gap; F2 Überlänge `role` → `invalid` |
| AC-STATUS-37 | task-4, task-8, task-9, task-12 | B1-Guards beide Richtungen; `--agent-status` ohne Probe-Flags; Probe-Modul/Handler ohne Messaging/Netz/Subprozess/Writes |

- Jeder Task mappt auf genau eine Rolle (`developer`, `senior-developer`, `tester`, `documenter`, `orchestrator` für die INDEX-Pflege gemäß IC-6); jedes Akzeptanzkriterium ist als Test/Verifikationsbefehl observierbar; zehn Pflichtfelder vollständig in fester Reihenfolge, `Files:` vor `Interfaces:`.
- Keine Platzhalter; keine parallelen Gruppen (alle `parallel_with` = `—`), daher keine Dateiüberlappung in einer Gruppe; gemeinsame Dateien (`status_view.py`, `status_probe.py`, `sync.py`, Testdateien, `docs/INDEX.md`) sind strikt sequenziell über `Depends on` geordnet.
- `pipeline_stages.implement: 1` zeigt auf Task-Übersicht-Zeile 1 (`task-1`, `developer`); der frühere INDEX-Stage-(a)-Task ist entfernt, weil die Zeilen bereits auf `main` stehen.
- Historisch (Pre-Approval): Status war ehrlich `Entwurf`/`entwurf` (kein `geplant`/`APPROVED`); bis zur Spec-Freigabe meldete `--validate-spec-plan` erwartungsgemäß `spec_plan_approval_marker`; Q1–Q9 sind entschieden. Die Nutzer-Freigabe `Status: APPROVED (2026-12-30)` wurde am 2026-12-30 erteilt.

## Trace-Anker

- `spec-id: SPEC-status-command-2026-12-30`
- Spec: `docs/specs/2026-12-30-status-command-spec.md` (Rev. 7)
- Design: `docs/specs/2026-12-30-status-command-design.md` (Rev. 7)
- Issue #1720; Abgrenzung: #1672 (out of scope), #1357, #1773, #681.
