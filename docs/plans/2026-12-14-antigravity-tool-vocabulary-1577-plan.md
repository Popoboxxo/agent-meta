---
pipeline_stages:
  implement: 1   # Stage `implement` (plan-driven) -> Task-Uebersicht Zeile 1 (S1-T1); S1-T2..S1-T5 laufen im selben Slot.
status: APPROVED
date: 2026-12-14
rev: "2"
spec-id: SPEC-antigravity-tool-vocabulary-1577
issue: "#1577"
klasse: M
---

# Antigravity-Tool-Vokabular (#1577) Implementation Plan

> Status: APPROVED (2026-12-14) — Freigabe durch den User erteilt.
> Rev. 2 (2026-12-14): Registry-Probe (agy 1.5.30) eingearbeitet — Task-Texte/Acceptance auf User-Mapping umgestellt (Grep/Glob/WebFetch-Drop, Write→write_file, Edit→edit_file, TodoWrite→manage_task, WebSearch→search_web, AskUserQuestion→ask_question, Agent→invoke_subagent); Gates 1–3 erfüllt; Evidenz docs/analysis/evidence/2026-12-14-antigravity-tool-registry-probe.md.
> Rev. 1 (2026-12-14): Ersterstellung; Task-Schnitt gegen **Spec Rev. 1** (`docs/specs/2026-12-14-antigravity-tool-vocabulary-1577-spec.md`,
> 7 ICs, 10 ACs, D1–D7, OQ-1…OQ-10) gelegt. Arbeitsbaum `main` @ `13ec611c`; alle Zeilenanker
> wurden gegen den Arbeitsbaum gegengelesen (Config, Pins, Splitter, Goldens, Index). Zusätzlich zur
> Spec-Dateiliste wurde **ein fehlender Pin gefunden**: `tests/test_ask_user_provider_transform.py:167-180`
> pinnt `AskUserQuestion` im Antigravity-Render und wird mit der Allowlist rot — der Plan invertiert ihn.
> Rev.: 2 · Issue: #1577 · Datum: 2026-12-14
> Klassifikation: **M** — **5 handgeschriebene Dateien** (`config/ai-providers.yaml`,
> `tests/test_gemini_surface_1416.py`, `tests/test_ask_user_provider_transform.py`, neu
> `tests/test_antigravity_tool_vocabulary_1577.py`, Begleitdatei `docs/INDEX.md`);
> `tests/test_transform_contracts.py:236-241` bleibt unverändert grün; **0 Goldens**,
> **0 `scripts/lib`-Änderungen**.
> Format-Vorbild: `docs/plans/2026-12-13-domain-subfolders-820-plan.md`.
> **Trace-Anker:** `spec-id: SPEC-antigravity-tool-vocabulary-1577`

**Goal:** Der Antigravity-Render (`provider-options.Gemini.surface-profile: antigravity`) enthält kein
Claude-Token mehr, das `agy 1.5.30` mit Exit 3 ablehnt: `Read → view_file`, `Write → write_file`,
`Edit → edit_file`, `Bash → run_command`, `TodoWrite → manage_task`, `WebSearch → search_web`,
`AskUserQuestion → ask_question`, `Agent → invoke_subagent`; `Grep`, `Glob` und `WebFetch` werden per
bestehender Allowlist entfernt; die 10er-Allowlist enthält die 8 Map-Ziele plus die 3 nativ
injizierbaren Tools (`invoke_subagent` doppelt gezählt = 10 eindeutige Namen); Block-Default,
`gemini-cli`, Goldens und `scripts/lib/**` bleiben unverändert.

**Architecture:** Reine **Datenänderung** im Antigravity-Profil (`config/ai-providers.yaml:341-349`):
Map-Erweiterung/Overrides (`Write→write_file`, `Edit→edit_file`, `Grep: null`, `TodoWrite→manage_task`,
`WebSearch→search_web`, `AskUserQuestion→ask_question`, `Agent→invoke_subagent`; `Read` und `Bash`
geerbt), neue `tool-allowlist` (10 Namen), Kommentar auf Registry-Probe-Messstand
(`docs/analysis/evidence/2026-12-14-antigravity-tool-registry-probe.md`, 2026-12-14). Die vorhandene
Kette `_apply_tool_name_map → _with_native_tools → _surface_allowed_tools`
(`scripts/lib/provider_transform.py:983-1004`) wirkt unverändert; `surface-tool-unmapped` wird durch
die gesetzte Allowlist scharf (`--validate`). Kein neuer Transform-Code, kein Provider-Name-Branch.

**Tech Stack:** YAML (`config/ai-providers.yaml`), PyYAML-Parse in Tests (nie Grep auf `tools:`),
pytest mit `--basetemp=/var/tmp/agent-meta-pytest`, `scripts/sync.py` (`--init`, `--validate`,
`--check`), `scripts/consistency-check.py`, `scripts/doc-index-check.py`.

**Spec:** `docs/specs/2026-12-14-antigravity-tool-vocabulary-1577-spec.md` — `spec-id: SPEC-antigravity-tool-vocabulary-1577`

**Estimated effort:** Referenz auf `effort-estimator` (Text-Referenz, nicht aufgerufen): gering bis
mittel, Treiber sind die tmp_path-Render-/Validate-Tests und die Pin-Inversionen; 5 bite-sized Tasks,
4 davon Code-frei (Config/Tests/Doku), kein Produktivcode.

## Ausführungs-Gate (bindend, vor jedem Task)

- **Gate 1 — Spec `APPROVED` + Plan `APPROVED`: ERFÜLLT (2026-12-14).** Spec und Plan tragen
  `Status: APPROVED (2026-12-14) — Freigabe durch den User erteilt.`; Umsetzung frei.
- **Gate 2 — OQ-1…OQ-5 (unbelegte Tokens) entschieden: ERFÜLLT/GEKLÄRT (2026-12-14).** Registry-Probe
  (`agy 1.5.30`, Evidenz `docs/analysis/evidence/2026-12-14-antigravity-tool-registry-probe.md`) und
  User-Entscheidung: `WebFetch` → Drop (`read_url_content` deprecated); `WebSearch` → `search_web`;
  `Agent` → `invoke_subagent`; `AskUserQuestion` → `ask_question`; `TodoWrite` → `manage_task`;
  `Grep`/`Glob` → Drop. Keine Arbeitsannahme mehr; Task-Inhalte sind verbindlich.
- **Gate 3 — OQ-7 (Registry-Akzeptanz nativ injizierter Tools `invoke_subagent`, `send_message`,
  `define_subagent`): ERFÜLLT (2026-12-14).** Registry-Probe belegt alle drei als akzeptiert und
  nicht deprecated; die Allowlist enthält sie (IC-7, AC-7). Kein Runtime-Restrisiko mehr; kein
  `agy`-Aufruf in der Umsetzung.

## Global Constraints

- **Daten statt Code (D6, N4, N10):** keine Änderung an `scripts/lib/provider_transform.py`,
  `scripts/lib/surface_view.py`, `scripts/lib/consistency/surface_tool_names.py`; kein `if provider ==`,
  keine Profilnamen-Literale in Verzweigungen; keine neue Mechanik.
- **Profil-Split only (D1, N2, N6):** nur `providers.Gemini.surface-profiles.antigravity`
  (`config/ai-providers.yaml:316-349`); Block-Default (`:450-491`) und `gemini-cli` (`:232-315`)
  unangetastet; Default bleibt ohne Allowlist und byte-identisch.
- **Keine erfundenen oder deprecated Zielnamen (D2–D4, D8, N3):** nur gemessene, nicht deprecated
  Namen als Map-Ziele/Allowlist-Einträge (`view_file`, `write_file`, `edit_file`, `run_command`,
  `manage_task`, `search_web`, `ask_question`, `invoke_subagent`, `send_message`, `define_subagent`);
  `Grep`/`Glob`/`WebFetch` nur droppen; kein deprecated Name (`grep_search`, `read_url_content`,
  `multi_replace_file_content`, `list_dir`, `find_by_name`, `notebook_edit`, `ask_permission`), kein
  `mcp_*`/Wildcard (N8).
- **Nativ-Injektions-Invariante (IC-7):** Allowlist enthält jedes nativ injizierbare Tool
  (`native_agent_tools` ∪ `worker_control_tools` ∪ `dispatch_tool` bei `native-dispatch-tool: inject`);
  die Allowlist filtert **nach** Injektion (`provider_transform.py:990,999,1004`).
- **YAML-Parse statt Grep (AC-10):** Token-Zählung über `yaml.safe_load`/`parse_frontmatter_text`;
  23 Rollen führen `tools:` unindentiert, 76 eingerückt; kein Grep-Pin auf `^  - `.
- **Kein Golden-Rebaseline (D7, N7):** `tests/fixtures/topology-golden/**`, `slimming-golden/**`,
  `compact-golden/**`, `baseline-*`, `standalone/agents/**` bleiben byte-identisch; Render-Tests nur in
  `tmp_path`.
- **Keine Runtime-Probe (N9):** kein `agy`-Aufruf, keine MCP-/Adapter-/Runner-Änderung.
- **Ein Commit pro Task**, Conventional Commits, Englisch, erste Zeile ≤ 72 Zeichen, kein BOM;
  pytest mit `--basetemp=/var/tmp/agent-meta-pytest`.

## File Structure

Zählung: **5 handgeschriebene Dateien** = **1 neu**, **4 geändert**; 0 Goldens; 0 Produktivcode.

- Modify `config/ai-providers.yaml` — IC-1: im Profil `antigravity` `agent-transform.tool-name-map`
  setzen (`Write: write_file`, `Edit: edit_file`, `Grep: null`, `TodoWrite: manage_task`,
  `WebSearch: search_web`, `AskUserQuestion: ask_question`, `Agent: invoke_subagent`; `Bash`/`Read`
  geerbt), `tool-allowlist` mit exakt 10 Namen anlegen (`view_file`, `write_file`, `edit_file`,
  `run_command`, `manage_task`, `search_web`, `ask_question`, `invoke_subagent`, `send_message`,
  `define_subagent`), Kommentar `:336-340` auf Registry-Probe-Messstand (2026-12-14) umstellen;
  Block-Default und `gemini-cli` nicht berühren. → AC-1, AC-2, AC-4, AC-5, AC-7, AC-8
- Modify `tests/test_gemini_surface_1416.py` — IC-5: `test_default_and_antigravity_have_no_tool_allowlist`
  (`:171-175`) zu `test_default_has_no_allowlist_and_antigravity_is_restricted` invertieren (Default
  ohne Allowlist, `antigravity` mit exakt 10 Namen); `test_antigravity_tool_names_marked_unverified`
  (`:178-181`) durch Evidenz-Prüfung ersetzen (kein „no tool-allowlist until a live probe",
  Messreferenz `docs/analysis/evidence/2026-12-14-antigravity-tool-registry-probe.md`/2026-12-14
  vorhanden, `UNVERIFIED` für andere Achsen zulässig). Übrige Tests unverändert. → AC-5
- Create `tests/test_antigravity_tool_vocabulary_1577.py` — IC-2/IC-3/IC-4/IC-7: Token-Matrix (11
  Tokens, 99/559 per YAML-Parse), effektive 8er-Map + 10er-Allowlist, Native-Invariante mit
  Negativprobe, Provider-Agnostik-Guard, tmp_path-Render (Antigravity + Default), Drop-Semantik,
  `--validate`-Schärfe, Golden-Pin. → AC-1, AC-2, AC-3, AC-4, AC-5, AC-6, AC-7, AC-8, AC-9, AC-10
- Modify `tests/test_ask_user_provider_transform.py` — **zusätzlicher Pin-Fund** (nicht in Spec-Liste):
  `test_antigravity_surface_stays_live_open` (`:167-180`) invertieren auf `ask_question` im
  Antigravity-Render und `AskUserQuestion` **nicht** mehr im Render (OQ-3 geklärt: Map
  `AskUserQuestion → ask_question`); `ask_user_tool: true` bleibt als provider-weite
  Capability-Aussage unverändert. → AC-5
- Modify `docs/INDEX.md` — Begleitdatei (`doc-index-freshness`, `plans`/`specs` sind `indexed`):
  je eine Zeile für Spec und Plan, Zähler `plans` 137→138, `specs` 144→145; sonst keine Index-Änderung.
- Modify `docs/plans/2026-12-14-antigravity-tool-vocabulary-1577-plan.md` — Statuszeile/Ledger am Ende.

**Explizit unverändert (müssen grün bleiben):**

- `tests/test_transform_contracts.py:236-241` — Pass-Through-Pin im Default-Render (`Glob` bleibt);
  der neue Antigravity-Pin (Glob/WebFetch/Grep per Allowlist entfernt) liegt in der neuen Testdatei.
  `tests/test_transform_contracts.py` wird **nicht invertiert**.
- `tests/test_provider_config_contracts.py:54-61`, `:307-311` — Block-Map exakt 4 Einträge.
- `tests/test_gemini_surface_1416.py:164-168`, `:184-189`, `:205-222`, `:225-235`, `:280-285`,
  `:287-312`; `tests/test_gemini_dispatch_tool.py:88-107` (`invoke_subagent` letztes Tool);
  `tests/test_gemini_tool_vocabulary_consistency.py`.
- `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.gemini.md:5-8` (bleibt
  `- TodoWrite`), `tests/fixtures/topology-golden/**`, `slimming-golden/**`, `compact-golden/**`,
  `tests/fixtures/ac01-baseline/**`: **Goldens nicht berührt** — Repo-Config `.meta-config/project.yaml`
  setzt kein `surface-profile`, Default-Render bleibt byte-identisch; alle Render-Tests laufen in `tmp_path`.
- `docs/providers/gemini-cli.md`: **nicht berührt** — enthält keine Aussage zu `tool-allowlist` oder
  der Antigravity-Tool-Map (geprüft per Grep).
- `scripts/lib/**`, `agents/**`, `hooks/**`, `config/provider-*.yaml`, `schemas/**`: unverändert.

---

## Task-Übersicht

| # | Step | Agent | Depends on | Acceptance criteria |
|---|---|---|---|---|
| 1 | S1-T1: Neue Testdatei Teil A — Token-Matrix, YAML-Bestand, Config-Vertrag, Native-Invariante, Agnostik-Guard | developer | — | AC-2, AC-7 (Konfig), AC-9, AC-10; rot vor Config |
| 2 | S1-T2: Pin-Inversionen in bestehenden Tests (`test_gemini_surface_1416.py`, `test_ask_user_provider_transform.py`) | developer | — | AC-5; rot vor Config |
| 3 | S1-T3: Neue Testdatei Teil B — Render, Drop, `--validate`, Default/Golden in tmp_path | developer | 1 | AC-1, AC-3, AC-4, AC-6, AC-7 (Render), AC-8; rot vor Config |
| 4 | S1-T4: Antigravity-Profil-Config (Map + 10er-Allowlist + Kommentar) | junior-developer | 1, 2, 3 | AC-1, AC-2, AC-4, AC-5, AC-7, AC-8, AC-10 grün |
| 5 | S1-T5: Doku-Index, Plan-Status, Abschlussverifikation | junior-developer | 4 | AC-6, AC-8 + Gesamtverifikation |

### Agent-Tier je Task

| Task | Umfang | Tier | Agent |
|---|---|---|---|
| S1-T1 | Testvertrag (YAML-Parse, Native-Invariante, Guard) | M | `developer` |
| S1-T2 | zwei bestehende Pins invertieren | S | `developer` |
| S1-T3 | Render-/Validate-Tests in tmp_path | M | `developer` |
| S1-T4 | Config-only (Profil-Daten, YAML-Liste, Kommentar) | S | `junior-developer` |
| S1-T5 | Index/Plan-Status + Verifikationslauf | S | `junior-developer` |

### Task S1-T1: Neue Testdatei Teil A — Token-, Config- und Native-Vertrag (IC-1, IC-2, IC-7)

**Files:** Create `tests/test_antigravity_tool_vocabulary_1577.py`
**Interfaces:** IC-1, IC-2, IC-7. **Produces:** Tests/Konstanten `_AGY_ALLOWLIST` (10 Namen),
`_AGY_MAP` (8 Schlüssel), `_TOKEN_DECISIONS` (11 Tokens), YAML-Parse-Helfer `_tools_of(path)`,
Native-Helfer `_native_tools_outside_allowlist(allowlist, native)` und Negativprobe. **Consumes:**
`config/ai-providers.yaml` (Profil `antigravity`, Block-Default), `config/provider-capabilities.yaml:767-768`,
`scripts/lib/surface_view.py` (`apply_surface_profiles`/`resolve_surface_view`), Spec-Anhang A.1.
**Depends on:** Gate 1 (erfüllt), Gate 2 (erfüllt) · **Parallel:** —

- [ ] Step 1: `tests/test_antigravity_tool_vocabulary_1577.py` anlegen (Pfad-Setup wie
  `tests/test_gemini_surface_1416.py:1-40`). `test_token_inventory_yaml_parse` schreibt die AC-10-Matrix:
  alle `agents/1-generic/*.md` **per YAML-Parse** (nicht Grep) → 99 Rollen mit `tools:`-Block, Summe 559
  Einträge, 11 distinct Tokens mit Counts Read 99, Glob 89, Grep 87, TodoWrite 74, Write 66, Bash 66,
  Edit 45, WebFetch 20, WebSearch 8, Agent 4, AskUserQuestion 1; Layout-Sanity zählt 23 unindentierte
  gegen 76 eingerückte `tools:`-Listen. `test_token_matrix_is_fully_classified` pinnt `_TOKEN_DECISIONS`
  (8 mappen: Read→view_file, Write→write_file, Edit→edit_file, Bash→run_command,
  TodoWrite→manage_task, WebSearch→search_web, AskUserQuestion→ask_question, Agent→invoke_subagent;
  3 droppen: Grep, Glob, WebFetch; Kategorie (c) leer).
- [ ] Step 2: `test_effective_antigravity_map_and_allowlist` und `test_block_default_map_unchanged`
  schreiben: gemergte Antigravity-`tool-name-map` exakt 8 Schlüssel (`_AGY_MAP`; `Grep` nicht enthalten,
  da `Grep: null` den geerbten Eintrag unset), `tool-allowlist` ist eine `list` mit exakt den 10 Namen
  und ohne deprecated Namen/Wildcard/`mcp_*`, Block-Default-Map weiter 4 Einträge ohne Block-Allowlist.
  `test_antigravity_allowlist_covers_native_tools` prüft die Teilmengen-Invariante
  `{define_subagent, send_message, invoke_subagent}` ⊆ Allowlist (aus Capabilities + Profil-`dispatch_tool`
  bei `native-dispatch-tool: inject`); Negativprobe: Allowlist-Kopie ohne `invoke_subagent` → Helfer
  meldet `["invoke_subagent"]` und `pytest.raises(AssertionError)` belegt das Rotwerden.
- [ ] Step 3: `test_no_provider_branch_in_tool_path` schreiben (AC-9): liest
  `scripts/lib/provider_transform.py`, `scripts/lib/surface_view.py`,
  `scripts/lib/consistency/surface_tool_names.py` und schlägt fehl bei Code-Zeilen
  `^\s*(?:el)?if\s+provider\s*==\s*["']` oder Vergleichen `== "antigravity"`/`"gemini-cli"`; die
  Config ist reine Daten (kein Literal in einer Verzweigung), Produktivcode bleibt unverändert.
- [ ] Step 4: Lauf **rot** belegen: `python3 -m pytest tests/test_antigravity_tool_vocabulary_1577.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → Allowlist-/Map-/Native-Tests rot (Allowlist fehlt), Inventory
  und Guard grün; Ausgabe im Task-Ledger festhalten.
- [ ] Step 5: Commit `test: pin antigravity surface tool contract`.

**Acceptance:** AC-2 (Testanteil), AC-7 (Konfig-Invariante + Negativprobe), AC-9 (Grep-Guard),
AC-10 (YAML-Zähl-Invariante); Red-before dokumentiert.

### Task S1-T2: Pin-Inversionen in bestehenden Tests (IC-5)

**Files:** Modify `tests/test_gemini_surface_1416.py`; Modify `tests/test_ask_user_provider_transform.py`
**Interfaces:** IC-5. **Produces:** `test_default_has_no_allowlist_and_antigravity_is_restricted`
(Default ohne Allowlist + `body-note: gemini-registration`; `antigravity` mit 10er-Allowlist),
`test_antigravity_block_references_measurement` (Block enthält `2026-12-14` und Evidenzpfad
`docs/analysis/evidence/2026-12-14-antigravity-tool-registry-probe.md`; enthält nicht „no tool-allowlist
until a live probe"; `UNVERIFIED` für andere Achsen bleibt erlaubt),
`test_antigravity_surface_renders_ask_question` (`ask_question` im Render, `AskUserQuestion`/`ask_user`
nicht im Render, `ask_user_tool: true` bleibt). **Consumes:** IC-1-Zielvertrag aus S1-T1; Gate 2
(OQ-3 geklärt: Map `AskUserQuestion → ask_question`).
**Depends on:** Gate 1 (erfüllt), Gate 2 (erfüllt) · **Parallel:** PG-S1-A (mit S1-T3)

- [ ] Step 1: `tests/test_gemini_surface_1416.py:171-175` invertieren: Testname ändern, Default-Asserts
  behalten, Antigravity-Assert auf `isinstance(..., list)` und `set(...) == set(_AGY_ALLOWLIST)` /
  exakte 10 Namen umstellen. Kommentar-Docstring auf Registry-Probe-Messstand verweisen.
- [ ] Step 2: `tests/test_gemini_surface_1416.py:178-181` ersetzen: Block-Extraktion
  (`split("      antigravity:", 1)[1].split("    context_file:", 1)[0]`) wie heute; Assertions:
  `"no tool-allowlist until a live probe" not in block`, `"2026-12-14" in block`,
  `"docs/analysis/evidence/2026-12-14-antigravity-tool-registry-probe.md" in block`, `"agy 1.5.30" in block`;
  kein pauschales `UNVERIFIED`-Verbot.
- [ ] Step 3: `tests/test_ask_user_provider_transform.py:167-180` invertieren: Docstring auf OQ-3
  (Registry-Probe: `ask_question` akzeptiert) umstellen; `assert "ask_question" in names`,
  `assert "AskUserQuestion" not in names`, `assert "ask_user" not in names`; Assertion
  `_CAPABILITIES["Gemini"]["ask_user_tool"] is True` bleibt. Übrige Tests der Datei unverändert.
- [ ] Step 4: Rot-Nachweis: `python3 -m pytest tests/test_gemini_surface_1416.py
  tests/test_ask_user_provider_transform.py -q --basetemp=/var/tmp/agent-meta-pytest` → genau die drei
  invertierten Tests rot (Allowlist fehlt, alter Kommentar, `AskUserQuestion` noch im Render),
  übrige grün.
- [ ] Step 5: Commit `test: invert antigravity allowlist pins`.

**Acceptance:** AC-5 (Pin-Inversionen inkl. Red-before; neu entdeckter AskUserQuestion-Pin mit
dokumentiertem Grund im Header); alle übrigen Tests der beiden Dateien bleiben grün.

### Task S1-T3: Neue Testdatei Teil B — Render-, Drop-, Validate- und Default-Vertrag (IC-3, IC-4, IC-6, IC-7)

**Files:** Modify `tests/test_antigravity_tool_vocabulary_1577.py`
**Interfaces:** IC-3, IC-4, IC-6, IC-7. **Produces:** Render-Tests in `tmp_path`
(`_render_project(profile)` mit `sync.py --init`, Muster `test_gemini_surface_1416.py:249-264`),
`synthetic-drop`-Test mit `transform_agent_content_for_provider` und `SyncLog.notes`, `--validate`-
Schärfetests, `surface-tool-unmapped`-Konfigmutations-Test, Default-/Golden-Pins.
**Consumes:** S1-T1-Helfer, `config/ai-providers.yaml` (auch im Rot-Zustand), `provider_transform.py:983-1004`,
`surface_view.py:360-379`, `consistency/surface_tool_names.py`.
**Depends on:** S1-T1, Gate 1 (erfüllt), Gate 2 (erfüllt), Gate 3 (erfüllt) · **Parallel:** PG-S1-A (mit S1-T2)

- [ ] Step 1: `test_antigravity_render_has_no_claude_tokens_and_keeps_native_tools` schreiben (AC-1,
  AC-7): tmp_path-Projekt mit `ai-providers: [Gemini]` + `provider-options.Gemini.surface-profile:
  antigravity`, `sync.py --init`; jede `.agents/agents/*.md` per YAML parsen; `tools` enthält kein Token
  aus `{Read, Write, Edit, Bash, TodoWrite, WebSearch, AskUserQuestion, Agent, Grep, Glob, WebFetch}`,
  ist Teilmenge der 10er-Allowlist und enthält keinen deprecated Namen; `orchestrator.md` enthält
  `invoke_subagent`, `send_message`, `manage_task`, `ask_question` (native Tools je 1×), aber kein
  `TodoWrite`/`AskUserQuestion`/`Edit`; `developer.md` enthält `run_command`, `view_file`,
  `write_file`, `edit_file`, `manage_task` und weder `Grep` noch `Glob` noch `replace_file_content`
  noch `grep_search`.
- [ ] Step 2: `test_tool_allowlist_drop_semantics_synthetic` schreiben (AC-3): synthetischer
  Transform mit gesetzter Allowlist und Tokens `["Glob", "view_file", "WebFetch", "view_file"]`
  → ausgegeben `["view_file", "view_file"]` (Reihenfolge + Duplikate erhalten); je Drop genau eine
  `SyncLog`-Note mit `"has no surface mapping (tool-allowlist)"`; zusätzlich existiert der bestehende
  Pin `test_apply_tool_allowlist_drops_unmapped` unverändert.
- [ ] Step 3: `--validate`-Tests schreiben (AC-4): frischer Antigravity-Render → `--validate` rc 0 und
  0 Zeilen mit `surface-tool-unmapped:`; manuelles Einfügen von `- Glob` unter `tools:` in
  `.agents/agents/developer.md` → rc ≠ 0, genau eine `surface-tool-unmapped:`-Zeile mit
  `.agents/agents/developer.md` und `Glob`; Konfigmutationsfall: Registry-Kopie mit Map-Wert
  `view_file` **nicht** in Allowlist → `check_surface_tool_names` liefert ERROR-Finding auf
  `config/ai-providers.yaml`. Zusätzlich `test_real_registry_profiles_are_consistent` bleibt grün.
- [ ] Step 4: Default-/Golden-Pins schreiben (AC-6, AC-8): tmp_path-Projekt ohne `surface-profile` →
  `orchestrator.md` enthält `TodoWrite`, `body-note`-Marker bleibt, `--validate` ohne
  `surface-tool-unmapped`; Golden-Leseprobe: `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.gemini.md`
  trägt in Zeilen 5-8 weiter `- TodoWrite`, `- view_file`, `- replace_file_content` und kein
  `replace_file_content`-Doppel/Mapping-Drift (byte-identisch; Nachweis zusätzlich per `git diff`).
- [ ] Step 5: Rot-Nachweis gegen alte Config: `python3 -m pytest
  tests/test_antigravity_tool_vocabulary_1577.py -q --basetemp=/var/tmp/agent-meta-pytest` → Render-,
  Drop-, Native- und Validate-Schärfetests rot (Claude-Tokens im Render, keine Allowlist-Findings),
  Default-/Golden-Pins grün.
- [ ] Step 6: Commit `test: pin antigravity render and validation contract`.

**Acceptance:** AC-1, AC-3, AC-4, AC-6 (Test-/Golden-Pin), AC-7 (Render), AC-8 (Default-Render) als
vorlaufende Tests; Textbeleg für S1-T4.

### Task S1-T4: Antigravity-Profil — Map-Erweiterung, 10er-Allowlist, Kommentar (IC-1)

**Files:** Modify `config/ai-providers.yaml`
**Interfaces:** IC-1. **Produces:** im Block `providers.Gemini.surface-profiles.antigravity.agent-transform`
(`:341-349`) `tool-name-map` mit `Bash: run_command`, `Write: write_file`, `Edit: edit_file`,
`Grep: null`, `TodoWrite: manage_task`, `WebSearch: search_web`, `AskUserQuestion: ask_question`,
`Agent: invoke_subagent`; `tool-allowlist` als Liste mit `view_file`, `write_file`, `edit_file`,
`run_command`, `manage_task`, `search_web`, `ask_question`, `invoke_subagent`, `send_message`,
`define_subagent`; Kommentar `:336-340` mit Messreferenz
`docs/analysis/evidence/2026-12-14-antigravity-tool-registry-probe.md`, `agy 1.5.30`, `2026-12-14`,
ohne „no tool-allowlist until a live probe"; `UNVERIFIED`-Marker für Discovery (`:318`), Dispatch
(`:325`), `run_command` (`:330`) bleiben. **Consumes:** S1-T1…S1-T3-Tests, IC-2-Matrix,
IC-7-Native-Liste. **Depends on:** S1-T1, S1-T2, S1-T3, Gate 1 (erfüllt), Gate 2 (erfüllt),
Gate 3 (erfüllt) · **Parallel:** —

- [ ] Step 1: Bestätigen, dass die Tests aus S1-T1…S1-T3 rot sind (letzter Lauf notiert).
- [ ] Step 2: Nur den Profilblock `antigravity` bearbeiten: die Map-Einträge setzen (inkl.
  `Grep: null`-Unset), die 10er-`tool-allowlist` anlegen, Kommentar umstellen. Block-Default
  (`:450-491`), `gemini-cli` (`:232-315`), andere Provider und alle anderen Keys bleiben unverändert.
- [ ] Step 3: Grün-Nachweis: `python3 -m pytest tests/test_antigravity_tool_vocabulary_1577.py
  tests/test_gemini_surface_1416.py tests/test_ask_user_provider_transform.py
  tests/test_provider_config_contracts.py tests/test_transform_contracts.py
  tests/test_gemini_dispatch_tool.py tests/test_gemini_tool_vocabulary_consistency.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/sync.py --validate` → rc 0, keine
  `surface-tool-unmapped`-Findings.
- [ ] Step 4: Commit `fix: restrict antigravity surface tool vocabulary`.

**Acceptance:** AC-1, AC-2, AC-4, AC-5, AC-7, AC-8, AC-10 beobachtet grün; Block-Pin
`test_provider_config_contracts.py:311` und Pass-Through-Pin `test_transform_contracts.py:236-241`
unverändert grün; effektive Map 8 Schlüssel (`Grep` durch `null` unset); `tool-allowlist` ist eine
Liste mit exakt 10 Namen.

### Task S1-T5: Doku-Index, Plan-Status und Abschlussverifikation (IC-6)

**Files:** Modify `docs/INDEX.md`; Modify `docs/plans/2026-12-14-antigravity-tool-vocabulary-1577-plan.md`
**Interfaces:** IC-6. **Produces:** `docs/INDEX.md` mit je einer Zeile für Spec und Plan (Statuszeilen
aus den Dateiköpfen), Zähler `## plans (138)` und `## specs (145)`; Plan-Ledger/Status aktualisiert;
Verifikationsprotokoll im Plan-Kontext. **Consumes:** alle Tasks S1-T1…S1-T4.
**Depends on:** S1-T4 · **Parallel:** —

- [ ] Step 1: In `docs/INDEX.md` unter `## plans` (2026-12) die Plan-Zeile und unter `## specs` die
  Spec-Zeile additiv eintragen; beide Zähler um je 1 anheben; keine anderen Index-Zeilen ändern.
- [ ] Step 2: Plan-Status/Ledger fortschreiben (`> Status:` auf `IN PROGRESS` bzw. `complete`,
  Checkboxen gesetzt); keine Task-Inhalte umformulieren.
- [ ] Step 3: Gesamtverifikation ausführen (Kommandos siehe „Verifikations-Kommandos"): pytest-Selektoren
  grün; `sync.py --validate` rc 0; `sync.py --check` rc 0 (0 Aktionen); `consistency-check.py` rc 0;
  `doc-index-check.py --index docs/INDEX.md` ohne Fehler für Plan/Spec; `git diff --stat -- scripts/lib
  agents tests/fixtures` leer.
- [ ] Step 4: Commit `docs: index antigravity tool vocabulary spec and plan`.

**Acceptance:** AC-6 (`git diff --stat` über die drei Golden-Ordner leer), AC-8 (Default-Pins grün),
alle 10 ACs über S1-T1…S1-T4 belegt; Index-/Workflow-Prüfungen grün.

## Verifikations-Kommandos

```bash
python3 -m pytest tests/test_antigravity_tool_vocabulary_1577.py -q --basetemp=/var/tmp/agent-meta-pytest
python3 -m pytest tests/test_gemini_surface_1416.py tests/test_ask_user_provider_transform.py \
  tests/test_provider_config_contracts.py tests/test_transform_contracts.py \
  tests/test_gemini_dispatch_tool.py tests/test_gemini_tool_vocabulary_consistency.py \
  -q --basetemp=/var/tmp/agent-meta-pytest
python3 scripts/sync.py --validate
python3 scripts/sync.py --check
python3 scripts/consistency-check.py
python3 scripts/doc-index-check.py --index docs/INDEX.md
git diff --stat -- tests/fixtures/topology-golden tests/fixtures/slimming-golden tests/fixtures/compact-golden
git diff --stat -- scripts/lib agents
```

**Render-Nachweis (Antigravity):** `python3 -m pytest tests/test_antigravity_tool_vocabulary_1577.py
-q -k "render or native" --basetemp=/var/tmp/agent-meta-pytest` grün; die Tests parsen jedes
`.agents/agents/*.md` per YAML und belegen: kein Claude-Token (`Read`, `Write`, `Edit`, `Bash`,
`TodoWrite`, `WebSearch`, `AskUserQuestion`, `Agent`, `Grep`, `Glob`, `WebFetch`) im Render,
nur Namen der 10er-Allowlist, kein deprecated Name, `invoke_subagent`, `send_message`,
`manage_task`, `ask_question` im `orchestrator.md`, `run_command`/`view_file`/`write_file`/
`edit_file`/`manage_task` im `developer.md`, und der Default-Render (ohne Profil) behält `TodoWrite`.

## Risiken und Minderungen

- **R1 — Allowlist filtert native Tools (stiller Dispatch-Verlust):** `_surface_allowed_tools` läuft
  nach `_with_native_tools`/Dispatch-Injektion (`provider_transform.py:990,999,1004`); eine fehlende
  Allowlist entfernt `invoke_subagent`/`send_message`/`define_subagent` nur mit Log-Note;
  `surface-tool-unmapped` sieht das nicht (gedropptes Tool steht nicht im Render). Minderung:
  IC-7-Konfig-Invariante + Negativprobe (`S1-T1`) und Render-Test (`S1-T3`).
- **R2 — 23 unindentierte `tools:`-Listen:** Grep auf `^  - ` zählt 76 statt 99 Rollen und würde
  Inventar/Token-Matrix still verfälschen. Minderung: AC-10-Test parst YAML; Layout-Sanity 23/76
  getrennt gepinnt; kein Grep-Pin.
- **R3 — `surface-tool-unmapped` nur im `--validate`-Pfad:** `scripts/consistency-check.py` registriert
  den Check nicht (`cli_commands.py:2077-2080`; OQ-9). Minderung: Verifikation nutzt explizit
  `sync.py --validate`; keine Annahme, dass `consistency-check.py` die Allowlist prüft.
- **R4 — G4-2 bleibt offen:** Der Block-Default mappt weiterhin Antigravity-Namen auf der
  Gemini-CLI-Default-Oberfläche; Projekte ohne Profilwahl laden auf Antigravity weiter nicht
  (Profil-Split D1, OQ-8). Minderung: bewusste Entscheidung, Nutzerhinweis im Plan, kein Default-Flip.
- **R5 — Golden-/Hash-Churn:** Profil-only rendert nur mit `surface-profile`, Repo-Config hat kein
  Profil; Goldens und Hashes sollten unberührt bleiben. Minderung: Render nur in `tmp_path`,
  `git diff --stat` über Golden-Ordner leer, `sync.py --check` rc 0; bei Drift Ursache prüfen,
  nicht rebaselinen.
- **R6 — `_KNOWN`/Known-Tool-Allowlist-Drift:** `hooks/1-generic/lib/hook_common.sh:242`
  (`hook_known_tool_name`) und `hook_known_tool_names`-Check vergleichen Config-Namen gegen eine
  geschlossene Liste; neue Namen (`manage_task`, `search_web`, `ask_question`, `edit_file`, `write_file`)
  können dort fehlen. Minderung: `test_hook_known_tool_names_consistency.py` im Grün-Nachweis von
  S1-T4 prüfen; Hook-Adapter ist Nicht-Ziel (N9).
- **R7 — OQ-7 native Registry-Akzeptanz: GEKLÄRT.** Registry-Probe belegt `invoke_subagent`,
  `send_message`, `define_subagent` als akzeptiert und nicht deprecated; kein Restrisiko mehr.
- **R8 — AskUserQuestion-Pin:** `tests/test_ask_user_provider_transform.py:167-180` erwartete
  `AskUserQuestion` im Antigravity-Render; mit der Map auf `ask_question` invertiert S1-T2 den Pin.
- **R9 — Duplikate (OQ-10):** Durch 1:1-Mapping nicht mehr Many-to-One; `_with_native_tools`
  dedupliziert native Anhänge. Vertrag `provider_transform.py:268-269` bleibt; kein Dedupe-Code (N4).
- **R10 — `Agent` im `filter`-Modus:** `gemini-silent` entfernt `Agent` vor der Map
  (`provider_transform.py:979-998`, `provider-tools.yaml:60-63`); die primäre Rolle erhält
  `invoke_subagent` über die native Dispatch-Injektion, Nicht-Primärrollen nicht. Bewusst so
  dokumentiert (IC-2); kein Test verlangt `invoke_subagent` aus dem Template-Token.

## Offene Punkte

**Geklärt (Gates 1–3 erfüllt, Registry-Probe 2026-12-14; Evidenz
`docs/analysis/evidence/2026-12-14-antigravity-tool-registry-probe.md`):**

- **OQ-1 (WebFetch):** `web_fetch`/`fetch_url` abgelehnt, `read_url_content` deprecated ⇒ Drop.
- **OQ-2 (WebSearch):** `search_web` akzeptiert ⇒ Map `WebSearch → search_web`.
- **OQ-3 (AskUserQuestion):** `ask_question` akzeptiert ⇒ Map `AskUserQuestion → ask_question`.
- **OQ-4 (Agent):** `invoke_subagent` akzeptiert ⇒ Map `Agent → invoke_subagent`.
- **OQ-5 (TodoWrite):** `manage_task` akzeptiert ⇒ Map `TodoWrite → manage_task`.
- **OQ-6 (Read):** `view_file` bleibt (Block-Map); `read_file` nicht verwendet.
- **OQ-7 (native Tools):** `invoke_subagent`, `send_message`, `define_subagent` akzeptiert, nicht
  deprecated ⇒ in Allowlist (Gate 3 erfüllt).

**Offen (nicht blockierend für #1577):**

- **OQ-8 (G4-2 Default-Map):** bleibt offen, gehört zu #1411/#860; nicht in #1577 gelöst.
- **OQ-9 (`surface-tool-unmapped` im `consistency-check.py`):** Runner-Split (#885) separates Issue;
  hier nur `--validate`.
- **OQ-10 (Duplikate):** eingeordnet — 1:1-Mapping, native Injektion dedupliziert; bestehender
  Vertrag bleibt, kein Dedupe-Code.

## Self-Review

- **AC-Abdeckung:** AC-1 (S1-T3/S1-T4), AC-2 (S1-T1/S1-T4), AC-3 (S1-T3), AC-4 (S1-T3/S1-T4),
  AC-5 (S1-T2/S1-T4), AC-6 (S1-T3/S1-T5), AC-7 (S1-T1/S1-T3/S1-T4), AC-8 (S1-T3/S1-T4/S1-T5),
  AC-9 (S1-T1), AC-10 (S1-T1/S1-T4) — jede AC mindestens einem Task zugeordnet.
- **Rollen/Parallelität:** jede Task mappt auf genau eine Rolle (`developer`/`junior-developer`);
  PG-S1-A = S1-T2 und S1-T3 mit disjunkten `Files:` (bestehende Tests vs. neue Testdatei).
- **Dateien vollständig:** jede berührte Datei steht in genau einem `Files:`-Block; Pins
  (`test_gemini_surface_1416.py`, `test_ask_user_provider_transform.py`) invertiert,
  unveränderte Pins (Block-Map, Pass-Through `test_transform_contracts.py:236-241`, Goldens,
  `gemini-cli.md`) explizit benannt.
- **Kein Platzhalter:** alle Pfade, Symbole, Werte (10 Allowlist-Namen, 8 Map-Schlüssel, 99/559/11)
  und Commit-Messages sind konkret; `pipeline_stages` liegt als führendes Frontmatter vor
  (`scripts/lib/frontmatter.py:502-509` liest nur führendes `---`), Stage `implement` → Zeile 1.
- **Spec-Lücke offengelegt:** zusätzlicher Pin-Fund `test_ask_user_provider_transform.py:167-180`
  und Begleitdatei `docs/INDEX.md`; Klassifikation bleibt **M** (5 handgeschriebene Dateien,
  0 Produktivcode, 0 Goldens).
