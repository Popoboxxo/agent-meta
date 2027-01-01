---
pipeline_stages:
  implement: 3   # Stage `implement` -> Task-Übersicht Zeile 3 (erster Implementierungs-Task)
status: draft
date: 2026-12-31
spec-id: SPEC-strict-bash-exceptions-2026-12-31
klasse: XL (Architectural; ca. 21 Dateien zuzüglich Goldens)
issue: "#1832"
refs:
  - "#1834"
  - "#1835"
  - "#1722"
---

# Enge Ausnahmen vom Strict-Bash-Block Implementation Plan

> Status: DRAFT
> Der Nutzer hat das Schreiben des Plans freigegeben, nicht die Umsetzung. Kein Task startet ohne ausdrückliches Go.

**Goal:** Deklarative, enge Ausnahmen vom Strict-Bash-Block mit sicheren Defaults, sodass `/status` im Strict-Main-Chat auf Stufe `hook` funktioniert.
**Architecture:** Regelquelle und Matcher liegen in `hooks/1-generic/lib/hook_guard_policy.py`; der Guard hebt bei Match nur den Strict-Block auf und fällt in alle späteren Gates durch; `/status` rendert bei `STATUS_GUARD_STRICT` ohne Live-Probe.
**Tech Stack:** Bash (Guard), Python 3.9 (Stdlib, PyYAML im Hook nur wie bisher), JSON Schema, pytest.

**Spec:** `docs/specs/2026-12-31-strict-bash-exceptions-spec.md`
**spec-id:** SPEC-strict-bash-exceptions-2026-12-31
**Design:** `docs/specs/2026-12-31-strict-bash-exceptions-design.md`
**Aufwand:** Zahlen liefert bei Bedarf der `effort-estimator`; hier nur Größe und Tier je Task.

## Global Constraints

- **Routing:** Alle Implementierungs-, Review- und Commit-Loops laufen über den `orchestrator`; der Main Chat reicht nur den Brief ein und dispatcht keine Worker direkt.
- **Gate G0, Reihenfolge aus der Spec (Rollout):** ADR freigegeben, dann ADR 0026 auf `main`, dann Implementierung. Stand 2026-12-31: ADR 0026 (`Status: Accepted`, PR #1827, Commit `25dfca18`, 02:49 UTC gemergt) liegt auf `origin/main` (`f1712b79`). Der lokale `main` steht noch auf `e37c8a12` und enthält ihn **nicht**.
  - Vor task-3: `git merge-base --is-ancestor 25dfca18 HEAD` → Exit 0.
  - Vor task-3: die neue ADR trägt `Status: Accepted` durch den Nutzer und task-2 ist ohne offenen Blocker.
  - Der Implementierungs-Branch entsteht aus aktuellem `origin/main` (Rolle `git`).
- **Stop-Regel AC-12:** Eine Default-Regel wird nur ausgeliefert, wenn ihre Schreibprobe im selben PR grün ist (task-4, Wiederholung in task-13).
- **Security-Gate:** task-10 blockiert den Merge von PR-2.
- **Kein Sync in diesem Repo vor dem Security-Verdikt:** agent-meta läuft selbst `orchestrator.mode: strict`; ein Sync aktiviert die Lockerung sofort. Vorher nur Fixture-Projekte unter `tmp_path`.
- **Generierte Dateien** (`.claude/`, `.gemini/`, `.agents/`, `.opencode/`, `AGENTS.md`, `CLAUDE.md`, Goldens, Hashes) nie von Hand ändern. Verweigert die Harness-Prüfung das Schreiben durch `sync.py` oder `rebaseline.py`: anhalten und melden, nicht umgehen.
- **Kein Worktree:** kein `isolation`-Argument `worktree`. In parallelen Wellen committet jeder Task nur seine eigenen Pfade (kein `git add -A`).
- **Provider-agnostisch:** kein Vergleich mit einem Providernamen.
- **Nicht in v1:** F4 Admin-UI, F6 weitere Defaults, Opencode v2 (Folge-Issue #1834), Nebenbefunde O1 (#1835), O2, O3.
- **Tests:** gezielt je Datei mit `--basetemp=/var/tmp/pytest-agent-meta -q`; die volle Suite läuft nur in der CI. Zwischen task-3 und task-13 dürfen die Golden-Tests rot sein; PR-2 ist erst nach task-13 merge-fähig.
- **Spec ist bindend:** Widerspruch zwischen Spec und Code beim Umsetzen wird gemeldet, nicht selbst entschieden.

## File Structure

- Create: `docs/adr/0027-strict-bash-exceptions.md` — Abweichung von ADR 0026
- Modify: `docs/INDEX.md` — Zeilen für ADR, Spec, Design, Plan, Howto
- Create: `tests/test_strict_exceptions_readonly.py` — AC-12
- Modify: `scripts/sync.py` — kein Bytecode in beiden Status-Modi, `--probe-state skipped`
- Modify: `scripts/lib/status_probe_merge.py` — Gap-Text für `skipped`
- Modify: `tests/test_agent_status_cli.py` — `skipped`
- Modify: `hooks/1-generic/lib/hook_guard_policy.py` — Defaults, Validierung, Subcommand `strict-exception`
- Create: `tests/test_strict_exceptions.py` — Matcher und Config
- Modify: `config/project-config.schema.json` — `orchestrator.strict-bash-exceptions`
- Modify: `scripts/lib/cli_commands.py` — `--validate`-Check
- Create: `tests/test_strict_exceptions_config.py` — Schema, `--validate`, Erhalt beim Admin-Speichern
- Modify: `hooks/1-generic/orchestrator-guard-impl.sh` — Ausnahme, Audit, Meldung, Version 1.19.0
- Modify: `scripts/lib/hooks.py` — Platzhalter `AGENT_META_HOOK_META_REL`
- Modify: `scripts/lib/config.py` — gemeinsamer Helfer für `AGENT_META_REL_PATH`
- Create: `tests/test_strict_exceptions_guard.py` — Guard Ende-zu-Ende
- Modify: `commands/1-generic/status.md` — Strict-Zweig, Verbatim-Regel
- Modify: `scripts/lib/commands.py` — `STATUS_GUARD_STRICT` je Provider
- Modify: `scripts/lib/variables.py` — Conditional-Registrierung
- Modify: `scripts/lib/consistency/placeholders.py` — Built-in-Variable
- Modify: `scripts/lib/standalone.py` — Fallback `false`
- Modify: `tests/test_status_command.py` — äußerer Strict-Zweig, Übereinstimmungstest
- Create: `tests/test_strict_exceptions_e2e.py` — AC-9 über beide Layouts
- Modify: `rules/1-generic/use-orchestrator.md` — Ausnahme benennen
- Create: `docs/howto/strict-bash-exceptions.md` — Howto zu IC-1
- Modify: `docs/api/cli-reference.md` — Wert `skipped`
- Modify: `CHANGELOG.md` — `[Unreleased]`
- Modify: Goldens, Hashes, Context-Pins (nur durch Werkzeuge bzw. Pin-Pflege, siehe task-13)

## Parallelisierungs-Matrix

```mermaid
flowchart TD
  W1["task-1"] --> W2["task-2"] --> W3["task-3"] --> W4["task-4"]
  W4 --> W5["task-5 und task-8"]
  W5 --> W6["task-6 und task-7"]
  W6 --> W7["task-9"] --> W8["task-10"] --> W9["task-11"] --> W10["task-12"] --> W11["task-13"]
```

| Welle | Tasks | parallel_with | conflicts_with | Batch-Größe |
|---|---|---|---|---|
| 1 | task-1 | — | — | 1 |
| 2 | task-2 | — | — | 1 |
| 3 | task-3 | — | — | 1 |
| 4 | task-4 | — | — | 1 |
| 5 | task-5, task-8 | task-5, task-8 | — | 2 |
| 6 | task-6, task-7 | task-6, task-7 | — | 2 |
| 7 | task-9 | — | — | 1 |
| 8 | task-10 | — | — | 1 |
| 9 | task-11 | — | — | 1 |
| 10 | task-12 | — | — | 1 |
| 11 | task-13 | — | — | 1 |

## Phasen- und PR-Grenzen

| Phase | PR | Tasks | Gate |
|---|---|---|---|
| P1 | PR-1 | task-1, task-2 | ADR `Accepted` durch den Nutzer; IC-6-Prüfung ohne offenen Blocker; Spec, Design, Plan committet |
| P2 | PR-2 | task-3, task-4, task-5, task-6, task-7, task-8, task-9, task-10, task-11, task-12, task-13 | Gate G0; AC-1 bis AC-12 grün beobachtet; Security-Verdikt APPROVED; CI grün; kein offener Befund |

## Task-Übersicht

| # | Task | Agent | Phase | Depends on | Parallel with | Conflicts with | Commit |
|---|---|---|---|---|---|---|---|
| 1 | ADR zur Abweichung von ADR 0026 [S] | documenter | P1 | — | — | — | `docs: add ADR 0027 and spec for strict bash exceptions (#1832)` |
| 2 | IC-6-Korrektur prüfen [S] | concept-reviewer | P1 | — | — | — | — |
| 3 | Kein Bytecode und `--probe-state skipped` [S] | developer | P2 | task-1, task-2 | — | — | `feat(status): add skipped probe state without bytecode writes (#1832)` |
| 4 | AC-12 Schreibprobe [M] | tester | P2 | task-3 | — | — | `test(status): prove status modes are write free (#1832)` |
| 5 | Matcher, Defaults, Validierung [L] | senior-developer | P2 | task-4 | task-8 | — | `feat(guard): add strict bash exception matcher (#1832)` |
| 6 | Schema und `--validate` [M] | developer | P2 | task-5 | task-7 | — | `feat(config): add strict-bash-exceptions schema and check (#1832)` |
| 7 | Guard-Integration und Audit [L] | senior-developer | P2 | task-5 | task-6 | — | `feat(guard): honor strict bash exceptions (#1832)` |
| 8 | `/status` mit `STATUS_GUARD_STRICT` [M] | developer | P2 | task-2, task-3 | task-5 | — | `feat(command): render artefact-only status in strict mode (#1832)` |
| 9 | Abnahme über beide Layouts [M] | tester | P2 | task-6, task-7, task-8 | — | — | `test(guard): add strict exception acceptance tests (#1832)` |
| 10 | Security-Review Guard und Matcher [M] | code-reviewer | P2 | task-9 | — | — | — |
| 11 | Regeltext `use-orchestrator` [S] | developer | P2 | task-10 | — | — | `docs(rules): name strict bash exceptions (#1832)` |
| 12 | Howto, CLI-Referenz, CHANGELOG [S] | documenter | P2 | task-11 | — | — | `docs: document strict bash exceptions (#1832)` |
| 13 | Regeneration und Schlussprüfung [M] | developer | P2 | task-12 | — | — | `chore: rebaseline strict bash exception renders (#1832)` |

**Kritischer Pfad:** task-1, task-3, task-4, task-5, task-7, task-9, task-10, task-11, task-12, task-13.

### Task task-1: ADR zur Abweichung von ADR 0026 [S]

**Agent:** documenter
**Files:**
- Create: `docs/adr/0027-strict-bash-exceptions.md` — neue ADR
- Modify: `docs/INDEX.md` — Zeilen für ADR, Spec, Design, Plan
- Create: `docs/specs/2026-12-31-strict-bash-exceptions-spec.md` — bereits vorhanden, untracked; nur committen
- Create: `docs/specs/2026-12-31-strict-bash-exceptions-design.md` — bereits vorhanden, untracked; nur committen
**Interfaces:** Design Abschnitt „Verhältnis zu ADR 0026“, D1 bis D8. **Produces:** ADR mit `Status: Proposed`, nach Nutzerfreigabe `Accepted`. **Consumes:** `docs/adr/0026-user-approved-release-command-main-chat.md` auf `origin/main`.
**Depends on:** —
**Parallel with:** —
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Verification:** `python3 scripts/doc-index-check.py --root . --index docs/INDEX.md` → Exit 0

- [ ] Step 1: Nummer neu prüfen: `git log --all --diff-filter=A --name-only --format=%h -- 'docs/adr/0027*'` → leer (Stand 2026-12-31 frei, höchste Nummer 0026 auf allen Branches und in `.tmp/wt-routing-1a`). Sonst nächste freie Nummer nehmen und in diesem Plan nachziehen.
- [ ] Step 2: ADR schreiben. Inhalt: hebt für konfigurierte Befehle die zwei Sätze aus 0026 auf („keine Lockerung der `strict`- oder Git-Mutations-Gates“ nur hinsichtlich `strict`; „keinen automatischen Main-Chat-Ausführungspfad“); Git-Mutations- und Destructive-Gate unverändert; `add` kann schreibende Befehle freigeben; Opencode v2 außen vor (#1834); Convention boundary; kein vollständiges Supersede.
- [ ] Step 3: INDEX-Zeilen und Zähler ergänzen, Verification ausführen.
- [ ] Step 4: Nutzer um Freigabe bitten; erst danach `Status: Accepted`.
- [ ] Step 5: Commit und PR-1 (Rolle `git`).

### Task task-2: IC-6-Korrektur prüfen [S]

**Agent:** concept-reviewer
**Files:** —
**Interfaces:** Spec IC-6, AC-10. **Produces:** Verdikt `APPROVED` oder `CHANGES_REQUESTED` mit Befund-IDs, eingetragen in `Review-Findings:` dieses Tasks. **Consumes:** die in Rev. 3 korrigierte, nicht erneut reviewte `/status`-Weiche.
**Depends on:** —
**Parallel with:** —
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Verification:** `git show origin/main:scripts/lib/commands.py` → jede Prüffrage unten ist mit Datei und Zeile beantwortet

Prüffragen:

- [ ] Step 1: Ist die Semantik aus IC-6 gleich `hook_guard_policy.py::_strict` (Zeilen 229 bis 259), inklusive Provider-Override in beide Richtungen, fehlendem `mode`/`strict` und Legacy `strict`/`enabled`?
- [ ] Step 2: Erreicht `STATUS_GUARD_STRICT` beide Aufrufer (`sync_pipeline.py:2271`, `cli_commands.py:477`), auch wenn `variables` fehlt (`commands.py:552` setzt `command_vars` nur bei vorhandenen Variablen)?
- [ ] Step 3: Löst die Conditional-Engine (`variables.py`, ab Zeile 1296) ein `if/else` innerhalb eines `if/else` korrekt auf, oder braucht `status.md` eine flache Form?
- [ ] Step 4: Belegt der Übereinstimmungstest aus AC-10 die Gleichheit je Provider?
- [ ] Step 5: Verdikt melden. Bei `CHANGES_REQUESTED`: anhalten, Nutzer entscheidet über die Spec; task-8 startet nicht.

### Task task-3: Kein Bytecode und `--probe-state skipped` [S]

**Agent:** developer
**Files:**
- Modify: `scripts/sync.py` — Bedingung `dont_write_bytecode` (Zeilen 49 bis 54), Choices (Zeile 799)
- Modify: `scripts/lib/status_probe_merge.py` — Zweig `skipped` (ab Zeile 492)
- Modify: `tests/test_agent_status_cli.py` — neue Fälle
**Interfaces:** IC-2 (Bytecode), IC-6 letzter Spiegelstrich. **Produces:** `--probe-state` mit `unavailable`, `empty`, `skipped`; bei `skipped` Quelle `unavailable` und `SourceGap(kind="unavailable")` mit `live probe skipped: strict mode (no stdin merge in the main chat); artefact-only view`. **Consumes:** —
**Depends on:** task-1, task-2
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_agent_status_cli.py tests/test_status_probe_schema.py --basetemp=/var/tmp/pytest-agent-meta -q` → vorher rot (ungültige Choice `skipped`), nachher 0 failed

Deckt: AC-10 (Teil `skipped`), Voraussetzung für AC-12.

- [ ] Step 1: Gate G0 prüfen (Global Constraints).
- [ ] Step 2: Tests schreiben: Exit 0 und exakter Gap-Text; `sys.dont_write_bytecode` für `--agent-status` und `--status-probe-merge`.
- [ ] Step 3: Implementieren, Tests grün.
- [ ] Step 4: Live: `python3 scripts/sync.py --status-probe-merge --probe-state skipped` → Exit 0.
- [ ] Step 5: Commit.

### Task task-4: AC-12 Schreibprobe [M]

**Agent:** tester
**Files:**
- Create: `tests/test_strict_exceptions_readonly.py` — Schreibprobe je Layout
**Interfaces:** IC-2 Tabelle, AC-12. **Produces:** `DEFAULT_FORMS` (Liste der Default-Befehlsformen je Modus, inklusive `--probe-state` `empty`, `unavailable`, `skipped`, leerem und dokumentiertem Argument) und Verdikt je Modus. **Consumes:** task-3.
**Depends on:** task-3
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_strict_exceptions_readonly.py --basetemp=/var/tmp/pytest-agent-meta -q` → 0 failed; Gegenprobe mit absichtlich schreibendem Stub wird rot

Deckt: AC-12.

- [ ] Step 1: Fixture je Layout (Self-Hosting, Submodul `.agent-meta/`) ohne `__pycache__`, mit Checkpoint-, Progress- und Plan-Daten inklusive einer korrupten Datei.
- [ ] Step 2: Prüfen: Dateibaum (Pfade, Inhalte, mtimes) inklusive Framework-Verzeichnis unverändert; `sys.addaudithook` sieht kein schreibendes `open`, `rename`, `remove`, `mkdir` und nur lesende `git`-Subprozesse; Umgebung **ohne** `PYTHONDONTWRITEBYTECODE`.
- [ ] Step 3: Gegenprobe ausführen (Test muss einen Schreibzugriff erkennen).
- [ ] Step 4: **Stop-Regel:** Ist ein Modus rot, anhalten und an den Nutzer melden. Der Modus kommt nicht in die Defaults (task-5); AC-1 und AC-9 sind dann für `/status` nicht voll erfüllbar, deshalb starten task-11 bis task-13 erst nach der Nutzerentscheidung.
- [ ] Step 5: Commit mit Verdikt je Modus.

### Task task-5: Matcher, Defaults, Validierung [L]

**Agent:** senior-developer
**Files:**
- Modify: `hooks/1-generic/lib/hook_guard_policy.py` — `_STRICT_DEFAULT_RULES`, Validator, Subcommand
- Create: `tests/test_strict_exceptions.py` — Unit-Tests
**Interfaces:** IC-1, IC-2, IC-3. **Produces:** `validate_strict_exceptions(block) -> list[str]` (leer = gültig, stdlib); `strict-exception config meta_rel project_root cwd tool_cwd` mit Befehl auf stdin, stdout genau `ok ID` oder `none`, Exit 0; Warnung auf stderr bei ungültigem Block, fehlendem PyYAML, unlesbarer Config. Eintrag in `readers` von `main()` (Zeile 605) einschließlich stdin-Dispatch (Zeile 619). **Consumes:** Verdikt aus task-4.
**Depends on:** task-4
**Parallel with:** task-8
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_strict_exceptions.py tests/test_hook_mod_guards.py tests/test_runtime_config_readers.py --basetemp=/var/tmp/pytest-agent-meta -q` → vorher rot (unbekannter Subcommand), nachher 0 failed

Deckt: AC-2, AC-4, AC-5, AC-6, AC-11. Testmatrix: Whitespace/Zeichen, Verkettung, Redirect/Expansion, Präfix/Wrapper, Flags, Pfad, Config, `add`-Verbote, `add` schreibend.

- [ ] Step 1: Tabellen-Tests zu den genannten Matrixzeilen und zu IC-3 Bedingungen 1 bis 5 und Fehlerpfaden; Drift-Test: Modi in `_STRICT_DEFAULT_RULES` gleich den grünen Modi in `DEFAULT_FORMS` aus task-4.
- [ ] Step 2: Implementieren. `_WRAPPERS` für die `argv[0]`-Verbote wiederverwenden. Config-Zugriff mit Kommentar `# runtime-reader:orchestrator` wie in `_strict`.
- [ ] Step 3: Tests grün.
- [ ] Step 4: Live: `python3 hooks/1-generic/lib/hook_guard_policy.py strict-exception` mit Fixture-Config → `ok agent-status` bzw. `none`.
- [ ] Step 5: Commit.

### Task task-6: Schema und `--validate` [M]

**Agent:** developer
**Files:**
- Modify: `config/project-config.schema.json` — `properties.orchestrator.properties.strict-bash-exceptions`
- Modify: `scripts/lib/cli_commands.py` — ERROR in `--validate`
- Create: `tests/test_strict_exceptions_config.py` — Schema, Validate, Erhalt beim Speichern
**Interfaces:** IC-1, IC-7 (Beschreibung nennt „Convention boundary“), IC-8. **Produces:** `--validate` meldet ERROR bei ungültigem Block, auch ohne `jsonschema`. **Consumes:** `validate_strict_exceptions` aus task-5 (eine Regelquelle, keine zweite Prüflogik).
**Depends on:** task-5
**Parallel with:** task-7
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_strict_exceptions_config.py --basetemp=/var/tmp/pytest-agent-meta -q` → vorher rot, nachher 0 failed

Deckt: AC-5 (Teil `--validate`), IC-8.

- [ ] Step 1: Tests: gültiger und ungültiger Block; `id` gleich Default-ID; unbekannte ID in `disable`; `project.yaml.local` gibt nichts frei; der Admin-Speicherpfad für den `orchestrator`-Block erhält den Schlüssel.
- [ ] Step 2: Schema mit `additionalProperties: false` und ohne verschachtelte `default`-Keywords; Check verdrahten. Kein Abbruch des normalen Syncs.
- [ ] Step 3: Tests grün.
- [ ] Step 4: Live: `python3 scripts/sync.py --validate` → Exit 0 im Repo.
- [ ] Step 5: Commit.

### Task task-7: Guard-Integration und Audit [L]

**Agent:** senior-developer
**Files:**
- Modify: `hooks/1-generic/orchestrator-guard-impl.sh` — Strict-Block (Zeilen 932 bis 954), Audit vor dem letzten `exit 0`, Version und Changelog 1.19.0
- Modify: `scripts/lib/hooks.py` — Ersetzung `AGENT_META_HOOK_META_REL` (bei Zeile 1407)
- Modify: `scripts/lib/config.py` — Helfer für den `AGENT_META_REL_PATH`-Wert (heute inline, Zeilen 4640 bis 4651)
- Create: `tests/test_strict_exceptions_guard.py` — Guard-Tests
**Interfaces:** IC-4, IC-5. **Produces:** Audit `decision=allowed class=strict-exception id=ID cmd=` (200 Zeichen); Blockmeldung nennt die freigegebenen Formen ohne Zusätze wie `2>&1`; die #1722-Hinweise bleiben. **Consumes:** Subcommand aus task-5.
**Depends on:** task-5
**Parallel with:** task-6
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_strict_exceptions_guard.py tests/test_orchestrator_guard_hook.py tests/test_hook_mod_guards.py tests/test_merge_policy_guard.py tests/test_hook_single_parse.py tests/test_release_handback_1722.py --basetemp=/var/tmp/pytest-agent-meta -q` → neue Tests vorher rot, nachher 0 failed, Bestandstests unverändert grün

Deckt: AC-1, AC-3, AC-7, AC-8, AC-11. Testmatrix: Positiv, NUL, Pfad (fremdes `tool_input.cwd`), Identität, `hook-agent-id=false`, `add` schreibend (Exit 0), Übrige Gates (auch mit aktivem `ask`), Unverändert, Tool `PowerShell`.

- [ ] Step 1: Tests gegen eine gerenderte Guard-Kopie schreiben (Muster `_run_rendered`).
- [ ] Step 2: Implementieren: Reihenfolge (a) bis (d) aus IC-4; `tool_input.cwd` und `tool_input.dir_path` in den einen `hook_json_get_many`-Aufruf, bei Widerspruch keine Ausnahme; stderr des Matchers nicht unterdrücken; Fehler führt in den Blockpfad; nie `permissionDecision`.
- [ ] Step 3: Tests grün.
- [ ] Step 4: Live: gerenderten Guard im Fixture mit einer Default-Form → Exit 0 und genau eine Audit-Zeile.
- [ ] Step 5: Commit.

### Task task-8: `/status` mit `STATUS_GUARD_STRICT` [M]

**Agent:** developer
**Files:**
- Modify: `commands/1-generic/status.md` — Strict-Zweig, Verbatim-Regel, `git`/`gh` blockiert als Gap
- Modify: `scripts/lib/commands.py` — Auflösung je Provider in `sync_commands_for_provider`
- Modify: `scripts/lib/variables.py` — `_FALSE_DEFAULT_CONDITIONALS` (Zeile 225), `conditional_vars` (Zeile 1279)
- Modify: `scripts/lib/consistency/placeholders.py` — Built-in (Zeile 91)
- Modify: `scripts/lib/standalone.py` — `"false"` (Zeile 356 auf `origin/main`)
- Modify: `tests/test_status_command.py` — Zweig-Zerlegung, Strict-Render, Übereinstimmungstest
**Interfaces:** IC-6. **Produces:** `STATUS_GUARD_STRICT` je Provider mit Guard-Semantik; Strict-Body mit `--agent-status` und `--status-probe-merge … --probe-state skipped` bzw. `unavailable`. **Consumes:** task-2 (Verdikt), task-3 (`skipped`).
**Depends on:** task-2, task-3
**Parallel with:** task-5
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_status_command.py tests/test_status_probe_capability.py --basetemp=/var/tmp/pytest-agent-meta -q` → neue Strict-Fälle vorher rot, nachher 0 failed

Deckt: AC-10.

- [ ] Step 1: Tests: kein `--probe-response` und keine Query in Strict; ohne Strict Body bis auf die Verbatim-Regel unverändert; Übereinstimmung mit `hook_guard_policy.py strict config provider` für Override in beide Richtungen, fehlende Angaben, Legacy `strict: true` auch mit `enabled: false`. Bestehende Zerlegungen (Zeilen 157 bis 217) und `_render_provider` (ab Zeile 295, braucht eine Config) anpassen.
- [ ] Step 2: Implementieren. Andere Commands bleiben byteidentisch.
- [ ] Step 3: Tests grün.
- [ ] Step 4: Live: Render im Fixture mit `mode: strict` ansehen; keine `{{`-Reste.
- [ ] Step 5: Commit.

### Task task-9: Abnahme über beide Layouts [M]

**Agent:** tester
**Files:**
- Create: `tests/test_strict_exceptions_e2e.py` — Sync, Render, Match
**Interfaces:** AC-9. **Produces:** Abnahmeprotokoll AC-1 bis AC-12 mit Testnamen. **Consumes:** task-6, task-7, task-8.
**Depends on:** task-6, task-7, task-8
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_strict_exceptions_e2e.py tests/test_strict_exceptions.py tests/test_strict_exceptions_guard.py tests/test_strict_exceptions_readonly.py --basetemp=/var/tmp/pytest-agent-meta -q` → 0 failed

Deckt: AC-9, Testmatrix Positiv.

- [ ] Step 1: Je Layout Fixture syncen; `REL` im deployten Hook gleich `REL` in `status.md`; kein unersetzter Platzhalter in Claude- und Gemini-Hook.
- [ ] Step 2: Jede gerenderte Strict-Befehlszeile aus `status.md` mit leerem und dokumentiertem `$ARGUMENTS` durch den deployten Guard → Exit 0 plus Audit.
- [ ] Step 3: Fehlschläge an den verursachenden Task zurückgeben (Befund-ID), nicht selbst im Produktcode beheben.
- [ ] Step 4: AC-Abdeckungstabelle unten gegen reale Testnamen prüfen.
- [ ] Step 5: Commit.

### Task task-10: Security-Review Guard und Matcher [M]

**Agent:** code-reviewer
**Files:** —
**Interfaces:** Spec „Grenzen“, IC-1 bis IC-5, neue ADR. **Produces:** Verdikt `APPROVED` oder `CHANGES_REQUESTED` mit `RVW`-IDs, geprüfter Commit-SHA. **Consumes:** Diff von `hooks/1-generic/orchestrator-guard-impl.sh`, `hooks/1-generic/lib/hook_guard_policy.py`, `scripts/lib/hooks.py` und zugehörige Tests.
**Depends on:** task-9
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `git diff --stat origin/main...HEAD -- hooks scripts/lib/hooks.py` → alle gelisteten Dateien im Review-Bericht behandelt

Rollenwahl: `security-auditor` ist in diesem Projekt nicht aktiv; `code-reviewer` ist aktiv und hat keinen der Tasks 3 bis 9 implementiert (frische Instanz).

- [ ] Step 1: Prüfen: Umgehung des Zeichensatzes und Token-Vergleichs; cwd- und `tool_cwd`-Bedingung; Zusammenspiel mit Destructive-, Merge-, Mutations- und `ask`-Gate; Fail-closed bei jedem Fehlerpfad; `add`-Verbote; Audit ohne Secrets.
- [ ] Step 2: Befunde mit ID melden; Fixes gehen an task-5 oder task-7 (`senior-developer`), danach erneutes Review (höchstens 2 Runden).
- [ ] Step 3: Ohne `APPROVED` kein Merge und kein Sync in diesem Repo.

### Task task-11: Regeltext `use-orchestrator` [S]

**Agent:** developer
**Files:**
- Modify: `rules/1-generic/use-orchestrator.md` — Zeilen 11, 88, 91
**Interfaces:** IC-7. **Produces:** Zeilen 88 und 91: Ergänzung „außer den exakten Formen aus `orchestrator.strict-bash-exceptions`, wo der Guard-Hook erzwingt“; Zeile 11 verweist auf „Git Delegation“. Zeilen 23, 37, 50 bleiben. **Consumes:** task-10.
**Depends on:** task-10
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_context_budgets.py tests/test_context_budget_checks.py --basetemp=/var/tmp/pytest-agent-meta -q` → Abweichungen nur durch den neuen Satz; Hard-Cap eingehalten

- [ ] Step 1: Text so kurz wie möglich ergänzen (der geteilte `AGENTS.md`-Hard-Cap aus #1767 ist knapp).
- [ ] Step 2: Budget-Test ausführen; wird der Hard-Cap gerissen, anhalten und melden.
- [ ] Step 3: Pins erst in task-13 nachziehen.
- [ ] Step 4: Render in einem Fixture prüfen.
- [ ] Step 5: Commit.

### Task task-12: Howto, CLI-Referenz, CHANGELOG [S]

**Agent:** documenter
**Files:**
- Create: `docs/howto/strict-bash-exceptions.md` — IC-1, Grenzen, Abschalten, Provider-Stufen
- Modify: `docs/api/cli-reference.md` — `--probe-state` (Zeile 423 auf `origin/main`) und Exit-Code-Text
- Modify: `CHANGELOG.md` — `[Unreleased]`
- Modify: `docs/INDEX.md` — Howto-Zeile
**Interfaces:** IC-7. **Produces:** CHANGELOG nennt: zwei Ausnahmen sind ab Update an; bei explizit gesetztem Strict entfällt die Live-Probe in `/status`; Abschalten mit `orchestrator.strict-bash-exceptions.enabled: false`; Wirkung erst nach `sync.py`; `add` kann schreibende Befehle freigeben; Opencode v2 siehe #1834. **Consumes:** Stand aus task-9 (inklusive Verdikt je Modus aus task-4).
**Depends on:** task-11
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `python3 scripts/doc-index-check.py --root . --index docs/INDEX.md` → Exit 0

- [ ] Step 1: Howto (Deutsch) schreiben; CLI-Referenz und CHANGELOG in ihrer Bestandssprache.
- [ ] Step 2: INDEX ergänzen.
- [ ] Step 3: `python3 -m pytest tests/test_status_command.py --basetemp=/var/tmp/pytest-agent-meta -q` → 0 failed (Doku-Pins).
- [ ] Step 4: Verification ausführen.
- [ ] Step 5: Commit.

### Task task-13: Regeneration und Schlussprüfung [M]

**Agent:** developer
**Files:**
- Modify: `tests/fixtures/ac01-baseline/hashes.json` — Werkzeugausgabe
- Modify: `.meta-config/generated-file-hashes.json` — Werkzeugausgabe
- Modify: `.meta-config/rebaseline-log.jsonl` — eine neue Zeile
- Modify: `tests/test_opencode_v2_surface.py` — Digest (Werkzeugausgabe)
- Modify: `tests/fixtures/compact-golden/agents-managed.md` — Golden mit dem Strict-Satz
- Modify: `tests/test_context_budgets.py` — Pins mit Begründung
- Modify: `tests/test_ac01_render_identity.py` — Log-Eintrag nach Repo-Konvention
**Interfaces:** Spec „Rollout / Sync“. **Produces:** grüne Golden-, Hash- und Pin-Tests; Sync dieses Repos nach Security-Verdikt. **Consumes:** task-10 (`APPROVED`), task-12.
**Depends on:** task-12
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_ac01_render_identity.py tests/test_opencode_v2_surface.py tests/test_context_budgets.py tests/test_rebaseline_helper.py tests/test_strict_exceptions_readonly.py tests/test_strict_exceptions_e2e.py --basetemp=/var/tmp/pytest-agent-meta -q` → 0 failed; `python3 scripts/sync.py --check` → Exit 0

- [ ] Step 1: `git diff --stat` des Guard- und Matcher-Standes gegen den in task-10 geprüften SHA → leer; sonst zurück zu task-10.
- [ ] Step 2: `python3 scripts/rebaseline.py --dry-run --expect 'commands/1-generic/status.md' --expect-key '*commands/status.*' --expect-key '*prompts/status.*' --expect-key '*use-orchestrator*' --expect-key '*hooks/orchestrator-guard-impl.sh' --expect-key '*hooks/lib/hook_guard_policy.py' --expect-key '*AGENTS.md' --expect-key '*managed*' --expect-key '*generated-file-hashes.json'` → jeder unerwartete Schlüssel wird erklärt, sonst Stopp. Danach derselbe Aufruf ohne `--dry-run` mit `--reason "#1832 strict bash exceptions" --json`.
- [ ] Step 3: `python3 scripts/sync.py`, dann `python3 scripts/sync.py --check`.
- [ ] Step 4: Verification ausführen; AC-12 ist damit auf dem Endstand erneut belegt (Stop-Regel).
- [ ] Step 5: Commit; PR-2 über die Rolle `git`, kein Merge ohne grüne CI und Security-Verdikt.

## AC-Abdeckung

| AC | Tasks | Nachweis |
|---|---|---|
| AC-1 | task-7, task-9 | `test_strict_exceptions_guard.py`, `test_strict_exceptions_e2e.py` |
| AC-2 | task-5, task-7 (NUL) | `test_strict_exceptions.py`, `test_strict_exceptions_guard.py` |
| AC-3 | task-7 | `test_strict_exceptions_guard.py` |
| AC-4 | task-5, task-7 | beide |
| AC-5 | task-5, task-6 | `test_strict_exceptions.py`, `test_strict_exceptions_config.py` |
| AC-6 | task-5 | `test_strict_exceptions.py` |
| AC-7 | task-7 | `test_strict_exceptions_guard.py` |
| AC-8 | task-7 | Bestands-Guard-Tests und neue Fälle |
| AC-9 | task-7, task-8, task-9 | `test_strict_exceptions_e2e.py` |
| AC-10 | task-3, task-8 | `test_agent_status_cli.py`, `test_status_command.py` |
| AC-11 | task-5, task-7, task-8 | Quelltext-Assertion in den neuen Tests |
| AC-12 | task-4, task-13 | `test_strict_exceptions_readonly.py` |

## Live-Verifikation

- Jeder Task notiert nach dem Lauf `verified: Befehl → Ergebnis`; „grün angenommen“ ist kein Beleg.
- Nicht automatisierbar und bisher unbelegt: echte Gemini/Antigravity-Payload (`cwd`, `dir_path`, Ersetzung von `{{args}}`). Nach Merge ein Handversuch oder als unverifiziert im Howto ausweisen.

## Offene Punkte

1. **Spec-Rollout „Template-Version `status.md`“:** `commands/1-generic/status.md` hat kein `version:`-Feld, `use-orchestrator.md` ebenfalls nicht. Der Plan hebt nur die Guard-Version an und führt kein neues Feld ein.
2. **AC-12 gegen AC-1/AC-9:** Scheitert ein Modus, verlangt IC-2 sein Entfallen, AC-9 kann dann nicht voll gelten. Entscheidung liegt beim Nutzer (task-4, Step 4).
3. **Nicht in der Spec-Liste „Berührt“:** `scripts/lib/config.py` (Helfer für `REL`, weil `sync_hooks` keine Variablen erhält) und `scripts/lib/cli_commands.py` (Ort des `--validate`-Checks, in der Spec unbenannt).
4. **IC-6** wurde nach Rev. 3 nicht reviewt; task-2 holt das nach.

## Zeilenreferenzen (geprüft gegen `origin/main` `f1712b79`)

| Spec-Angabe | Ist |
|---|---|
| Guard Strict-Block `:932-951` | `:932-954` (#1827 ergänzte den #1722-Hinweis; Guard 1.18.1) |
| Guard Mutations-Gate `:962` | `:965` |
| Guard Ask-Ausgabe `:1000` | `:1001-1019` |
| `standalone.py:355` | `:356` |
| `docs/api/cli-reference.md:421` | `:423` |
| `test_status_command.py` `:154-155`, `:191`, `:200`, `:211`, `:293-296` | `:157-161`, `:197`, `:206`, `:217`, ab `:295` |
| `runtime_gate.py:134-146` (Allowlist) | Allowlist-Funktion bei `:179`; Nicht-Ziel, ohne Folge |
| Design: ADR 0026 nicht auf `main` | auf `origin/main` gemergt |

Bestätigt: Guard `:257-264`, `:322`, `:400-403`, `:738`, `:942-944`; `hook_guard_policy.py:243-246`, `:605-615`; `hooks.py:1407-1420`; `sync.py:49-54`, `:799`; `status_probe_merge.py:492-504`; `commands.py:552-556`; `variables.py:112-114`, `:225`, `:474-481`, `:1279`; `placeholders.py:91`; `sync_pipeline.py:1972-1993`, `:2271-2274`; `config.py:1176-1177`; `cli_commands.py:477`; `providers.py:1744`; `orchestrator_strict.py:46-62`; `use-orchestrator.md:11,23,37,50,88,91`. Nicht geprüft: `ai-providers.yaml:589`, Plugin-Template `:145-171`, `:246-262`, `admin-ui.html:8314-8389`, `use-orchestrator.md:99,101`.

## Sequenzierungsrisiken

- **Plan 1a** (`.tmp/wt-routing-1a`, `docs/plans/2026-12-31-intent-routing-stages-1a-1c-plan.md`, PR #1833 offen): Der PR ändert bisher keine Datei dieses Plans. Seine noch offenen Tasks ändern aber `scripts/lib/config.py`, `scripts/lib/cli_commands.py`, `config/project-config.schema.json`, `CHANGELOG.md`, `docs/INDEX.md`, Etappe 1b zusätzlich Goldens und Budgets. Nicht gleichzeitig mit task-6, task-7, task-13 mergen; wer zweiter ist, rebased und rebaselined neu.
- **Laufender CI-Fix in diesem Checkout:** betroffene Dateien unbekannt; beim Schreiben keine geänderten getrackten Dateien. Vor task-1 `git status` prüfen und den Branch-Wechsel erst nach dessen Abschluss.
- **Lokaler `main` veraltet:** ohne Aktualisierung fehlt Guard 1.18.1 und task-7 erzeugt Konflikte.

## Self-Review

- AC-1 bis AC-12 sind je mindestens einem Task zugeordnet; jede Testmatrix-Zeile steht in task-5, task-7 oder task-9.
- Alle Dateien der Spec-Rollout-Liste stehen in der File-Structure.
- Parallele Paare (task-5/task-8, task-6/task-7) haben disjunkte `Files:`.
- Dateien mit mehreren Tasks (`docs/INDEX.md`: task-1, task-12) laufen sequentiell.
- `pipeline_stages` deckt `implement` ab.
- Der Validator wurde nach dem Schreiben ausgeführt; das Ergebnis steht im Rückbericht.
