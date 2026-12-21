---
pipeline_stages:
  implement: 1
status: geplant
date: 2026-12-10
issue: 1430
spec: docs/specs/2026-12-08-gemini-cli-hook-target-implementation-spec.md
trace: SPEC-gemini-cli-hook-target-impl-2026-12-08
---

# Gemini CLI Hook Target (PR C) Implementation Plan

> Status: **geplant**. Basis ist `main` **nach** PR A (#1505, `7cc12a0`) und PR B
> (#1506, `032bdf9`). Der lokale Checkout kann hinter `main` liegen (in dieser
> Umgebung fehlen die A/B-Artefakte noch); vor Task 1 wird auf den aktuellen
> `main`-Stand ausgecheckt. Branch: `feat/1430-gemini-cli-hook-writer`.
>
> PR C ist die verbleibende Aktivierung aus Design §11/§12: Writer,
> Registrierung, Whitelist, Event-Map, `hooks_dir`-Wechsel, Vorgänger-Cleanup,
> Rebaseline-Bewertung und Doku. PR D (Live-Probe) bleibt durch #860 blockiert
> und ist **nicht** Teil dieses Plans.

**Goal:** Unter `provider-options.Gemini.surface-profile: gemini-cli` werden
Hook-Skripte nach `.gemini/hooks/` deployed und im `hooks`-Block von
`.gemini/settings.json` mit der CLI-Event-Vokabel registriert, ohne MCP- oder
Nutzer-Keys zu verlieren und ohne das Antigravity-Artefakt zu hinterlassen.
**Architecture:** Protokoll-getriebener Writer-Seam (`hook_protocol:
gemini-cli-settings-json`), Event-Map als Registry-Daten, ein dünner
Protokoll-Adapter für die Tool-Namen-Vokabel, gezieltes Vorgänger-Cleanup über
den `.agent-meta-managed`-Index. Kein Provider-Name im Code.
**Tech Stack:** Python 3 (Stdlib, PyYAML als dokumentierte Ausnahme),
Bash-Hook-Adapter, pytest, Markdown/YAML.

**Spec:** `docs/specs/2026-12-08-gemini-cli-hook-target-implementation-spec.md`
(`Status: APPROVED`, `spec-id: SPEC-gemini-cli-hook-target-impl-2026-12-08`;
Design-Vorgänger `docs/specs/2026-12-05-gemini-cli-hook-target-design.md`,
`spec-id: SPEC-gemini-cli-hook-target-2026-12-05`).

**Estimated effort (Text-Referenz an `effort-estimator`):** L. 7 Tasks, 17
Dateien, davon 4 neue Test-/Adapter-Dateien; der architektonische Kern ist der
Writer plus die Aktivierungs-Sequenz, der Rest ist Migration und Doku.

## Global Constraints

- **Provider-agnostisch:** Der Writer wird ausschließlich über
  `hook_protocol` dispatcht (`_HOOK_REGISTRATION_WRITERS`). Kein
  `if provider == "Gemini"`, kein Profil-Name im Python-Code. Protokoll-Adapter
  sind protokoll-, nicht provider-spezifisch (Präzedenz:
  `hooks/1-generic/antigravity-json-adapter.sh`).
- **Sequenz-Falle (verbindlich):** `hook_protocol: gemini-cli-settings-json`
  darf erst in das Profil, wenn Writer **und** Whitelist existieren. Task 5
  aktiviert Dispatch + Whitelist, Task 6 das Profil. Vorher liefert
  `provider_hooks_supported()` `false` und Hooks würden still nicht mehr
  deployt.
- **Merge, nie Overwrite:** `.gemini/settings.json` ist geteilter Schreib-State
  (MCP, Context, Hooks). Der Writer liest vor jedem Write; `mcpServers`,
  `context`, fremde Hook-Events, Nutzer-Handler und ein leeres `hooks: {}`
  aus dem Template bleiben erhalten.
- **Identität:** Verwaltete Einträge werden über
  `parse_hook_settings_command` erkannt, nie über exakte Strings. Die
  Trust-Identität der CLI ist `${name}:${command}`; der Writer setzt kein
  `name`-Feld und erzeugt einen deterministischen, anchor-stabilen Command.
- **Projekt-Anker:** Der Command nutzt `${GEMINI_PROJECT_DIR}` (bzw. cwd),
  niemals `../..` oder eine angenommene Repository-Wurzel. Die CLI setzt
  `GEMINI_PROJECT_DIR`/`CLAUDE_PROJECT_DIR` auf `input.cwd` =
  `getWorkingDir()`, nicht auf einen erkannten Projekt-Root.
- **Event-Map ist Daten:** `hook_event_map` im Profil. Fehlt das Mapping für
  ein aktives Event, wird gewarnt und der Hook **nicht** registriert
  (Fehlerpfad statt stillem Skip).
- **Antigravity-Byte-Identität:** Profil `antigravity` und Default ohne
  Profilwahl bleiben unverändert (AC-1430-8).
- **Kein Live-Probe:** #860 bleibt blockiert; alle Aussagen stützen sich auf
  gepinnte Quellen (Commit-SHA + `Datei:Zeile`).
- **Tests:** nur gezielte Dateien, immer mit einem konkreten
  `--basetemp=/var/tmp/am-1430-prc-` plus Task-Namen (z. B.
  `/var/tmp/am-1430-prc-writer`); keine lokale Full-Suite (CI-Shards sind das
  Full-Suite-Gate). Vor jedem Lauf eine nicht-leere Basetemp aus einem
  früheren Lauf mit `rm -rf` auf genau diesen Pfad entfernen.
- **Commits:** Conventional Commits, Englisch, Imperativ, max. 72 Zeichen,
  kein UTF-8-BOM. Branch-Guard: Feature-Branch, nie direkt auf `main`.
- **Runtime:** Python Stdlib plus PyYAML (ADR 0001); keine neue Dependency.

## Evidence Ledger

Promotion-Regel: `pinned-source` = Commit-SHA + `Datei:Zeile` im
Gemini-CLI-Repo (Pin `v0.72.1` = `dd310c7b1f60504c2e0776a1775379747937b52d`).

| U | Status | Quelle |
|---|---|---|
| U1 (`hooks` ist Objekt `{Event: [handler]}` in `settings.json`) | `pinned-source` | `.tmp/evidence/2026-12-08-gemini-cli-hook-source-pin.md`, `packages/cli/src/config/settings.ts:1650`, `packages/core/src/config/storage.ts:345`, `packages/cli/src/config/config.ts:1196` |
| U2 (Event-Vokabel `BeforeTool`/`AfterTool`) | `pinned-source` | dito, `packages/core/src/hooks/types.ts:43-55`, `:96-105` |
| U3 (Payload/Exit-Semantik) | `pinned-source` | `.tmp/evidence/2026-12-10-gemini-cli-hook-u3-payload-exit.md`, `packages/core/src/hooks/types.ts:141-148`, `:498-503`, `hookRunner.ts:401-414`, `:455-473`, `:539-560` |
| U4 (cwd-/Env-Anker) | `pinned-source` | dito, `hookEventHandler.ts:381`, `hookRunner.ts:345-352`, `:355-358`; Trust-Identität `${name}:${command}` aus `hookRegistry.ts:127-134`, `types.ts:121-125` |
| U5 (Trust/Fingerprint) | `pinned-source` | `.tmp/evidence/2026-12-08-gemini-cli-hook-source-pin.md`, `trustedHooks.ts:19`, `:29`, `hookRegistry.ts:150-162` |
| U6 (CLI ignoriert `.agents/hooks.json`) | `pinned-source` | dito, `hookRegistry.ts:178`, `:190`, `settings.ts:1646-1719`; kein `.agents`-Pfad im Baum |

Konsequenz für den Writer: Payload ist Claude-förmig (`tool_name`,
`tool_input`, `cwd`), Exit 0 = allow, Exit 1 = allow mit Warnung, Exit 2 =
deny mit stderr/JSON-Grund, JSON auf stdout gewinnt.

## Sequence Trap and Tool-Name Contract

**Sequenz:** Task 5 (Protokoll in Dispatch + `SUPPORTED_HOOK_PROTOCOLS` +
`HOOK_PROTOCOL_PRODUCT`) vor Task 6 (Profil setzt `hook_protocol`,
`hooks_dir`, `hooks_config_file: null`, `hook-command-anchor`,
`hook_event_map`). Ein Invarianten-Test in Task 6 prüft für **jedes**
deklarierte Profil: ein gesetztes `hook_protocol` ist in
`SUPPORTED_HOOK_PROTOCOLS`.

**Tool-Namen:** Die U3-Evidenz pinnt die Payload-Feldnamen, nicht die
Tool-Werte. Unter Gemini heißen sie nativ `run_shell_command`, `write_file`,
`replace`, `read_file` (siehe Profil-`agent-transform.tool-name-map`), während
die Hook-Skripte und die fail-closed Guards (`hook_known_tool_name`) die
Claude-Vokabel `Bash`, `Write`, `Edit`, `Read` erwarten. Ohne Übersetzung würde
`orchestrator-guard` (default-enabled) jeden Gemini-Tool-Call als unbekannt
blockieren. Deshalb Task 3: ein dünner Adapter, der nur `tool_name` auf die
Claude-Namen abbildet und Exit/Streams unverändert durchreicht. Die Map wird
per Test gegen das Profil gepinnt.

## File Structure

**Create**

- `hooks/1-generic/gemini-cli-json-adapter.sh` — Protokoll-Adapter:
  normalisiert `tool_name`, exportiert `AM_PROJECT_DIR` aus
  `$GEMINI_PROJECT_DIR`/cwd, reicht Exit-Code, stdout und stderr durch.
- `tests/test_gemini_cli_hook_writer.py` — Writer-Merge, Event-Map,
  Idempotenz, Fehlerpfade, Adapter-Command und Parser-Roundtrip.
- `tests/test_gemini_cli_hook_adapter.py` — Adapter-Verhalten und
  Map-Parität zum Profil.
- `tests/test_gemini_cli_hook_migration.py` — Vorgänger-Cleanup in beide
  Richtungen (Antigravity zu Gemini CLI, Gemini CLI zu Antigravity).
- `docs/analysis/evidence/2026-12-08-gemini-cli-hook-source-pin.md` —
  Quellen-Pin U1/U2/U4/U5/U6 (aus `.tmp/evidence`, OQ-11).
- `docs/analysis/evidence/2026-12-10-gemini-cli-hook-u3-payload-exit.md` —
  Quellen-Pin U3/cwd (aus `.tmp/evidence`, OQ-11).

**Modify**

- `scripts/lib/hooks.py` — Writer `_update_gemini_cli_settings_hooks`,
  Adapter-Command, Parser-Shape, Dispatch-Eintrag, Vorgänger-Cleanup.
- `scripts/lib/providers.py` — `SUPPORTED_HOOK_PROTOCOLS`,
  `HOOK_PROTOCOL_PRODUCT` und Kommentare.
- `config/ai-providers.yaml` — Profil `gemini-cli`: `hook_protocol`,
  `hooks_dir`, `hooks_config_file: null`, `hook-command-anchor`,
  `hook_event_map`.
- `schemas/provider-entry.schema.json` — Profil-Keys `hook_protocol`,
  `hooks_dir`, `hooks_config_file` (string oder null), `hook-command-anchor`.
- `scripts/lib/consistency/hook_drift.py` — Kommentar „internal until PR C"
  auf „supported" korrigieren; Logik unverändert (PR B).
- `tests/test_hook_target_validate.py` — interne Protokoll-Erwartung
  invertieren, Profil-Clean-Erwartung, Event-Map-Pins.
- `tests/test_provider_hooks_config.py` — Ziel-Pins des `gemini-cli`-Profils
  auf das Settings-Ziel umschreiben; Antigravity-Asserts behalten.
- `tests/test_gemini_profiles.py` — Profil-View und Render unter
  `gemini-cli` um Hook-Ziel erweitern; Antigravity unverändert.
- `docs/providers/gemini-cli.md` — Hooks-Abschnitt auf den neuen Zielpfad,
  die Event-Map, Trust und Exit-Semantik umstellen.
- `docs/guides/features/hooks.md` — Event-Map und CLI-Ziel dokumentieren.
- `CHANGELOG.md` — Eintrag unter `[Unreleased]`.

**Nicht geändert:** `hooks/1-generic/lib/hook_common.sh` (der Adapter kapselt
die Vokabel), `hooks/1-generic/antigravity-json-adapter.sh`, der
Antigravity-Writer, `.claude/settings.json`-Pfad, Hook-Skript-Inhalte.

## Task Graph

| Task | Agent | Depends on | Parallel group |
|---|---|---|---|
| 1 Writer | `senior-developer` | — | P1 |
| 2 Parser-Shape | `developer` | 1 | P2 |
| 3 Payload-Adapter | `senior-developer` | — | P1 |
| 4 Vorgänger-Cleanup | `senior-developer` | 2 | P2 |
| 5 Protokoll-Aktivierung | `developer` | 2, 3, 4 | P3 |
| 6 Profil-Aktivierung | `senior-developer` | 5 | P4 |
| 7 Doku + Evidenz | `technical-writer` | 6 | P5 |

---

### Task 1: Gemini CLI settings.json Writer (Merge-Kern + Adapter-Command)

**Agent:** `senior-developer`
**Depends on:** —
**Files:** Modify `scripts/lib/hooks.py` (Konstante
`GEMINI_CLI_ADAPTER_SCRIPT`, `_gemini_cli_adapter_command`, neue Funktion
`_update_gemini_cli_settings_hooks` direkt nach
`_update_antigravity_hooks_json`, vor `_HOOK_REGISTRATION_WRITERS`); Create
`tests/test_gemini_cli_hook_writer.py`.
**Interfaces:**
- Produces: `GEMINI_CLI_ADAPTER_SCRIPT = "gemini-cli-json-adapter.sh"`; `_gemini_cli_adapter_command(target_filename: str, hooks_dir_rel: str, anchor: str = "") -> str`; `_update_gemini_cli_settings_hooks(project_root: Path, previously_managed: set[str], now_managed: set[str], active_entries: list[dict], log: SyncLog, dry_run: bool, provider_config: dict) -> None`
- Consumes: `_hook_settings_command`, `_COMMAND_ANCHOR_VAR`, `_HOOK_FILENAME_PATTERN`, `parse_hook_settings_command(command: str, hooks_dir: str = CLAUDE_HOOKS_DIR) -> str | None`, `load_json_file(path: Path, on_error: str = "raise", default=None)`, `is_unchanged(path: Path, content: str) -> bool`, `write_atomic(path: Path, content: str) -> None`, `is_absent_gitignored_target(path: Path, dry_run: bool) -> bool`, `SyncLog.action/warning/note_unchanged/skip`.

- [ ] Step 1: Tests schreiben (fail). In `tests/test_gemini_cli_hook_writer.py`
  mindestens diese Namen, jeweils mit `tmp_path`:
  `test_missing_settings_file_is_created_without_permissions_block`,
  `test_foreign_settings_keys_and_user_hooks_are_preserved`,
  `test_managed_entries_are_replaced_without_duplicates`,
  `test_stale_managed_entries_are_removed`,
  `test_empty_hooks_key_from_template_is_kept`,
  `test_malformed_json_warns_and_leaves_file_unchanged`,
  `test_non_object_json_warns_and_leaves_file_unchanged`,
  `test_non_object_hooks_key_warns_and_leaves_file_unchanged`,
  `test_second_run_is_idempotent`,
  `test_missing_event_map_warns_and_registers_nothing`,
  `test_event_map_routes_events`,
  `test_no_matcher_is_emitted`,
  `test_adapter_command_uses_project_dir_anchor`,
  `test_adapter_command_without_anchor_is_cwd_relative`.
  Import:
  `from lib.hooks import _gemini_cli_adapter_command, _update_gemini_cli_settings_hooks`.
- [ ] Step 2: `python3 -m pytest tests/test_gemini_cli_hook_writer.py -q --basetemp=/var/tmp/am-1430-prc-writer`
  → erwartet `ImportError: cannot import name '_update_gemini_cli_settings_hooks'`.
- [ ] Step 3: Implementieren. Kernlogik:
  - `settings_rel = provider_config.get("settings_file")`; fehlt er, Warnung
    und `return`.
  - `hooks_dir_rel = provider_config.get("hooks_dir", CLAUDE_HOOKS_DIR)`.
  - `event_map = provider_config.get("hook_event_map")`; ist es kein
    `dict`, führt jedes aktive Event zu einer Warnung „kein Mapping" und wird
    übersprungen.
  - Fehlende Datei: `settings = {}` (kein `permissions`-Block). Vorhanden:
    `load_json_file`; `None` → Warnung, kein Write; Nicht-`dict` → Warnung,
    kein Write.
  - `hooks_section = settings.get("hooks", {})`; ist es kein `dict` →
    Warnung, kein Write.
  - Für jedes Event eine Liste: Handler entfernen, deren `command` per
    `parse_hook_settings_command` eine Datei in
    `previously_managed | now_managed` liefert. Ein Entry mit gemischten
    Handlern behält seine fremden Handler; ein leerer Entry wird entfernt; ein
    leeres Event wird entfernt; der Top-Level-Key `hooks` bleibt immer
    erhalten (`{}` statt `pop`, OQ-6).
  - Fremde Event-Werte, die keine Liste sind, bleiben unangetastet und werden
    gewarnt; ein aktives Event, das dorthin schreiben müsste, wird
    übersprungen.
  - Aktive Entries anhängen: `cli_event = event_map[entry_meta["event"]]`;
    fehlt oder ist leer → `log.warning`, kein Eintrag. Entry-Form:
    `{"hooks": [{"type": "command", "command": command}]}` **ohne**
    `matcher`.
  - `command`:
    `_gemini_cli_adapter_command(entry_meta["file"], hooks_dir_rel, str(provider_config.get("hook-command-anchor", "") or "").rstrip("/"))`.
    Mit Anchor
    `${GEMINI_PROJECT_DIR}` lautet die Form
    `AM_PROJECT_DIR="${GEMINI_PROJECT_DIR}" bash "${GEMINI_PROJECT_DIR}"/.gemini/hooks/gemini-cli-json-adapter.sh orchestrator-guard.sh`;
    ohne Anchor `bash .gemini/hooks/gemini-cli-json-adapter.sh orchestrator-guard.sh`.
  - `_gemini_cli_adapter_command` spiegelt `_hook_settings_command`, setzt aber
    den Adapterpfad und hängt den Ziel-Dateinamen als Argument an.
  - `json.dumps(settings, indent=2, ensure_ascii=False) + "\n"`;
    `is_unchanged` → `note_unchanged`; `is_absent_gitignored_target` → `skip`;
    sonst `write_atomic`.
- [ ] Step 4: `python3 -m pytest tests/test_gemini_cli_hook_writer.py -q --basetemp=/var/tmp/am-1430-prc-writer`
  → grün.
- [ ] Step 5: Commit `feat: add Gemini CLI settings.json hook writer`.

### Task 2: Parser-Shape für Adapter-Commands

**Agent:** `developer`
**Depends on:** 1
**Files:** Modify `scripts/lib/hooks.py` (`_COMMAND_SHAPES`,
`parse_hook_settings_command`); Modify
`tests/test_gemini_cli_hook_writer.py`.
**Interfaces:**
- Produces: `parse_hook_settings_command(command: str, hooks_dir: str = CLAUDE_HOOKS_DIR) -> str | None`
  erkennt zusätzlich die Adapterform aus Task 1 und liefert den Ziel-Dateinamen.
- Consumes: `_COMMAND_ANCHOR_VAR`, `_HOOK_FILENAME_PATTERN`, `_COMMAND_SHAPES`.

- [ ] Step 1: Tests ergänzen (fail):
  `test_parse_hook_settings_command_recognises_adapter_form`,
  `test_parse_hook_settings_command_rejects_extra_adapter_arguments`.
  Roundtrip: `_gemini_cli_adapter_command("orchestrator-guard.sh", ".gemini/hooks", "${GEMINI_PROJECT_DIR}")`
  → `parse_hook_settings_command(command, ".gemini/hooks") == "orchestrator-guard.sh"`.
- [ ] Step 2: `python3 -m pytest tests/test_gemini_cli_hook_writer.py -q --basetemp=/var/tmp/am-1430-prc-parser`
  → erwartet `AssertionError` (Parser liefert `None`).
- [ ] Step 3: Implementieren. In `_COMMAND_SHAPES` zwei zusätzliche Formen
  (quoted und unquoted Anchor) mit `[A-Za-z0-9._-]+-adapter\.sh` und
  Capture-Gruppen `f5`/`f6`; die Rückgabe-Auswahl wird um `f5`, `f6` erweitert.
  Die bestehenden Formen bleiben unverändert.
- [ ] Step 4: `python3 -m pytest tests/test_gemini_cli_hook_writer.py -q --basetemp=/var/tmp/am-1430-prc-parser`
  → grün.
- [ ] Step 5: Commit `feat: parse Gemini CLI adapter hook commands`.

### Task 3: Gemini CLI Payload-Adapter (Tool-Namen)

**Agent:** `senior-developer`
**Depends on:** —
**Files:** Create `hooks/1-generic/gemini-cli-json-adapter.sh`; Create
`tests/test_gemini_cli_hook_adapter.py`.
**Interfaces:**
- Produces: CLI `bash gemini-cli-json-adapter.sh orchestrator-guard.sh`
  (Argument ist der deployte Hook-Dateiname); stdin JSON → stdin des
  Ziel-Hooks; Exit-Code, stdout und stderr des Ziels bleiben erhalten.
  Header: `# hook_protocol: gemini-cli-settings-json`.
- Consumes: `$GEMINI_PROJECT_DIR` (oder cwd) als Projekt-Anker, `python3`
  oder `python` für die JSON-Normalisierung, Zielskript im eigenen
  `SCRIPT_DIR`.

- [ ] Step 1: Tests schreiben (fail) in
  `tests/test_gemini_cli_hook_adapter.py`:
  `test_tool_name_is_normalized_from_profile_vocabulary` (parametrisiert für
  `run_shell_command`→`Bash`, `write_file`→`Write`, `replace`→`Edit`,
  `read_file`→`Read`),
  `test_unknown_tool_name_passes_through`,
  `test_hook_event_name_is_normalized` (`BeforeTool`→`PreToolUse`,
  `AfterTool`→`PostToolUse`, `AfterAgent`→`Stop`, unbekannt bleibt),
  `test_payload_fields_are_preserved`,
  `test_target_exit_code_and_streams_are_passed_through` (Ziel exited 2,
  stderr und stdout bleiben),
  `test_missing_target_warns_and_exits_zero`,
  `test_project_dir_anchor_is_exported`,
  `test_adapter_map_covers_profile_tool_name_map` (liest
  `config/ai-providers.yaml` → `Gemini.surface-profiles.gemini-cli.agent-transform.tool-name-map`
  und prüft jede invertierte Paarung),
  `test_adapter_is_valid_shell` (`bash -n`).
- [ ] Step 2: `python3 -m pytest tests/test_gemini_cli_hook_adapter.py -q --basetemp=/var/tmp/am-1430-prc-adapter`
  → erwartet `FileNotFoundError` auf das Adapter-Skript.
- [ ] Step 3: Implementieren. Anforderungen:
  - `set -uo pipefail`; `SCRIPT_DIR` aus `BASH_SOURCE[0]`.
  - Zielname validieren (`*/*`, `..` ablehnen) und relativ zu `SCRIPT_DIR`
    auflösen; fehlt das Ziel → stderr-Warnung, Exit 0 (Deployment-Bug, gleiche
    Fail-open-Haltung wie der Antigravity-Adapter).
  - `AM_PROJECT_DIR`: wenn `GEMINI_PROJECT_DIR` gesetzt ist, übernehmen;
    sonst vorhandenes `AM_PROJECT_DIR`; sonst `$PWD`. Exportieren. Kein
    Aufwärtssuchen und keine Repo-Root-Annahme.
  - stdin einmal lesen; mit Python `json.loads`; `tool_name` über die Map
    übersetzen; `hook_event_name` über die Event-Map normalisieren; alle
    übrigen Keys unverändert `json.dump`en. Tool-Map:
    `read_file: Read`, `read_many_files: Read`, `write_file: Write`,
    `replace: Edit`, `glob: Glob`, `grep_search: Grep`,
    `list_directory: LS`, `run_shell_command: Bash`, `web_fetch: WebFetch`,
    `google_web_search: WebSearch`, `write_todos: TodoWrite`,
    `ask_user: AskUserQuestion`, `activate_skill: Skill`.
    Event-Map: `BeforeTool: PreToolUse`, `AfterTool: PostToolUse`,
    `AfterAgent: Stop`.
  - Kein Python oder Parse-Fehler: Roh-Payload an das Ziel weiterreichen;
    das Ziel entscheidet fail-closed.
  - `printf '%s' "$TRANSLATED" | bash "$TARGET"`; `exit $?`.
- [ ] Step 4: `python3 -m pytest tests/test_gemini_cli_hook_adapter.py -q --basetemp=/var/tmp/am-1430-prc-adapter`
  → grün.
- [ ] Step 5: Commit `feat: add Gemini CLI hook payload adapter`.

### Task 4: Vorgänger-Cleanup beim Surface-Wechsel

**Agent:** `senior-developer`
**Depends on:** 2
**Files:** Modify `scripts/lib/hooks.py`
(`_cleanup_predecessor_hook_surface` und Aufruf in `sync_hooks` vor dem
Registration-Writer); Create `tests/test_gemini_cli_hook_migration.py`.
**Interfaces:**
- Produces:
  `_cleanup_predecessor_hook_surface(agent_meta_root: Path, project_root: Path, provider: str, config: dict, current_entry: dict, log: SyncLog, dry_run: bool) -> None`.
- Consumes: `load_providers_config(agent_meta_root: Path, project_config: dict | None = None) -> dict`,
  `declared_surface_profiles(provider_entry: object) -> dict`,
  `selected_surface_profile(provider: str, config: object, provider_entry: object) -> str | None`,
  `effective_entry(provider_entry: object, name: str | None) -> dict`
  aus `lib.surface_view`, `parse_hook_settings_command`, `load_json_file`,
  `write_atomic`, `record_pending_removal`.

- [ ] Step 1: Tests schreiben (fail) in
  `tests/test_gemini_cli_hook_migration.py`:
  `test_switching_to_gemini_cli_cleans_antigravity_registration_only`,
  `test_switching_to_antigravity_cleans_gemini_settings_hooks_only`,
  `test_foreign_entries_keep_the_artifact_and_its_scripts`,
  `test_fully_managed_artifact_is_deleted_with_index_and_scripts`,
  `test_missing_predecessor_index_warns_and_deletes_nothing`,
  `test_malformed_predecessor_artifact_warns_and_deletes_nothing`,
  `test_dry_run_reports_without_deleting`,
  `test_no_profile_selection_performs_no_cleanup`,
  `test_current_artifact_is_never_cleaned`.
  Alle Task-4-Tests rufen den Helper direkt und setzen
  `lib.hooks.load_providers_config` per `monkeypatch` auf einen synthetischen
  Registry-Ausschnitt mit den Profil-Namen `gemini-cli` und `antigravity`; der
  End-to-End-Fall mit der echten Registry folgt erst in Task 6
  (`test_profile_switch_end_to_end_cleans_antigravity_and_writes_settings`).
- [ ] Step 2: `python3 -m pytest tests/test_gemini_cli_hook_migration.py -q --basetemp=/var/tmp/am-1430-prc-migration`
  → erwartet `NameError`/`ImportError` für `_cleanup_predecessor_hook_surface`.
- [ ] Step 3: Implementieren.
  - Aufruf in `sync_hooks` vor dem Writer, gegated auf
    `pc.get("surface-profiles")` (kein Profil deklariert → sofort return).
  - `load_providers_config` und die `surface_view`-Helper werden lokal im
    Cleanup-Helper importiert (bestehendes Zyklus-Muster in `hooks.py`).
  - Helper lädt die Roh-Registry ohne Projekt-Overlay. Ist kein Profil
    selektiert → return. Sonst Kandidaten aus jedem **anderen** deklarierten
    Profil plus Block-Default:
    `artifact_rel = entry.get("hooks_config_file") or entry.get("settings_file")`,
    `hooks_dir_rel = entry.get("hooks_dir", CLAUDE_HOOKS_DIR)`,
    `kind = "settings"` wenn `artifact_rel == entry.get("settings_file")` und
    kein `hooks_config_file`, sonst `"hooks-file"`.
  - Kandidat gleich `(aktuelles Artefakt, aktuelles hooks_dir)` → überspringen.
  - Artefakt fehlt → still weiter. Index
    `project_root / hooks_dir_rel / ".agent-meta-managed"` fehlt → Warnung,
    keine Löschung. Artefakt malformed/Nicht-Objekt → Warnung, keine Löschung.
  - Nur Top-Level-Keys mit `Path(line).stem in managed` entfernen;
    `_agent-meta`-Marker nur entfernen, wenn danach keine verwalteten Keys
    mehr existieren. `hooks`-Block in `settings.json` bleibt als `{}`
    erhalten; eine dedizierte `hooks.json` wird nur gelöscht, wenn kein
    Nicht-Underscore-Key mehr übrig ist. `settings.json` wird **nie** gelöscht.
  - Wenn danach keine Registrierung mehr übrig ist: Indizes
    (`.agent-meta-managed`, `lib/.agent-meta-managed`,
    `release-gates/.agent-meta-managed`) und die dort gelisteten Dateien
    entfernen; leere verwaltete Verzeichnisse aufräumen. Fremde Dateien
    bleiben. Bei `dry_run` wird für geänderte JSON-Artefakte
    `record_pending(path, new_content)` und für gelöschte Dateien
    `record_pending_removal(path)` genutzt, damit `--check` die Migration
    messen kann.
  - Bleiben fremde Registrierungen, Dateien und Indizes erhalten.
- [ ] Step 4: `python3 -m pytest tests/test_gemini_cli_hook_migration.py -q --basetemp=/var/tmp/am-1430-prc-migration`
  → grün.
- [ ] Step 5: Commit `feat: clean predecessor hook artifacts on surface switch`.

### Task 5: Protokoll-Aktivierung (Dispatch + Whitelist + Produkt-Tabelle)

**Agent:** `developer`
**Depends on:** 2, 3, 4
**Files:** Modify `scripts/lib/hooks.py`
(`_HOOK_REGISTRATION_WRITERS`); Modify `scripts/lib/providers.py`
(`SUPPORTED_HOOK_PROTOCOLS`, `HOOK_PROTOCOL_PRODUCT`, Kommentare);
Modify `scripts/lib/consistency/hook_drift.py` (Kommentar);
Modify `tests/test_hook_target_validate.py`.
**Interfaces:**
- Produces:
  `_HOOK_REGISTRATION_WRITERS[GEMINI_CLI_HOOK_PROTOCOL] = _update_gemini_cli_settings_hooks`;
  `GEMINI_CLI_HOOK_PROTOCOL in SUPPORTED_HOOK_PROTOCOLS`;
  `HOOK_PROTOCOL_PRODUCT[GEMINI_CLI_HOOK_PROTOCOL] = "gemini-cli"`.
- Consumes: `GEMINI_CLI_HOOK_PROTOCOL` aus `lib.providers`, Task-1-Writer,
  Task-2-Parser, Task-3-Adapter.

- [ ] Step 1: Test ändern (fail): in `tests/test_hook_target_validate.py`
  `test_gemini_cli_protocol_is_internal_until_pr_c` umbenennen in
  `test_gemini_cli_protocol_is_supported_with_writer` und invertieren:
  `assert GEMINI_CLI_HOOK_PROTOCOL in SUPPORTED_HOOK_PROTOCOLS`,
  `assert GEMINI_CLI_HOOK_PROTOCOL in HOOK_PROTOCOL_PRODUCT`,
  `assert HOOK_PROTOCOL_PRODUCT[GEMINI_CLI_HOOK_PROTOCOL] == "gemini-cli"`.
  Zusätzlich in `tests/test_gemini_cli_hook_writer.py`:
  `test_protocol_dispatch_writes_settings_json` baut einen synthetischen
  Hook-Root mit `orchestrator-guard.sh` (`enabled_by_default: true`) und dem
  Adapter, ruft `sync_hooks` mit der Provider-Config
  `{"has_hooks": True, "hook_protocol": GEMINI_CLI_HOOK_PROTOCOL, "hooks_dir": ".gemini/hooks", "settings_file": ".gemini/settings.json", "hook_event_map": {"PreToolUse": "BeforeTool"}, "hook-command-anchor": "${GEMINI_PROJECT_DIR}"}`
  auf und erwartet eine Registrierung in `.gemini/settings.json`.
- [ ] Step 2: `python3 -m pytest tests/test_hook_target_validate.py tests/test_gemini_cli_hook_writer.py -q --basetemp=/var/tmp/am-1430-prc-protocol`
  → erwartet Assertion-Fehler (Protokoll noch nicht gelistet) und
  fehlenden Dispatch.
- [ ] Step 3: Implementieren: Writer in die Dispatch-Tabelle, Protokoll in
  beide Mengen/Tabellen, Kommentare auf den neuen Stand bringen. Keine
  Profil-Änderung in diesem Task.
- [ ] Step 4: `python3 -m pytest tests/test_hook_target_validate.py tests/test_gemini_cli_hook_writer.py tests/test_provider_hooks_config.py -q --basetemp=/var/tmp/am-1430-prc-protocol`
  → grün; `test_hook_registration_writers_match_supported_protocols` und
  `test_supported_protocols_and_product_table_are_in_parity` bleiben grün.
- [ ] Step 5: Commit `feat: register Gemini CLI hook protocol`.

### Task 6: Profil-Aktivierung (Settings-Ziel, Event-Map, hooks_dir-Wechsel)

**Agent:** `senior-developer`
**Depends on:** 5
**Files:** Modify `config/ai-providers.yaml` (Profil `gemini-cli`); Modify
`schemas/provider-entry.schema.json` (`surfaceProfile`); Modify
`tests/test_provider_hooks_config.py`; Modify `tests/test_gemini_profiles.py`;
Modify `tests/test_hook_target_validate.py`; Modify
`tests/test_gemini_cli_hook_migration.py`.
**Interfaces:**
- Produces: effektives Profil-Entry mit
  `hook_protocol: gemini-cli-settings-json`,
  `hooks_dir: .gemini/hooks`, fehlendem `hooks_config_file`,
  `hook-command-anchor: "${GEMINI_PROJECT_DIR}"`,
  `hook_event_map: {PreToolUse: BeforeTool, PostToolUse: AfterTool, Stop: AfterAgent}`.
- Consumes: Task 5, `surface_view.apply_surface_profiles`,
  `surface_view.effective_entry`.

- [ ] Step 1: Tests ändern (fail).
  - In `tests/test_provider_hooks_config.py`
    `test_gemini_cli_profile_declares_cli_product_without_switching_protocol`
    ersetzen durch `test_gemini_cli_profile_targets_settings_json_with_supported_protocol`:
    Profil setzt `hook_protocol == "gemini-cli-settings-json"`,
    `hooks_dir == ".gemini/hooks"`,
    `hooks_config_file is None` (nach Overlay),
    `hook-command-anchor == "${GEMINI_PROJECT_DIR}"`,
    `hook_event_map == {"PreToolUse": "BeforeTool", "PostToolUse": "AfterTool", "Stop": "AfterAgent"}`,
    `provider_hooks_supported(resolved) is True`.
  - In `tests/test_gemini_profiles.py`:
    `test_gemini_cli_profile_view_exposes_settings_hook_target` (View:
    `hook_protocol`, `hooks_dir`, kein `hooks_config_file`,
    `hook_event_map`), `test_gemini_cli_profile_render_registers_hooks_in_settings_json`
    (render: `.gemini/hooks/orchestrator-guard.sh` existiert,
    `.gemini/settings.json` → `hooks.BeforeTool[*].hooks[*].command` enthält
    `gemini-cli-json-adapter.sh orchestrator-guard.sh`,
    `.agents/hooks.json` existiert nicht in einem frischen Projekt),
    `test_antigravity_profile_render_is_byte_identical` (Golden-Literal des
    `.agents/hooks.json` für ein fixes synthetisches Hook-Set aus
    `orchestrator-guard` und `repo-containment`; `.gemini/settings.json`
    bleibt ohne Hook-Block; keine Hash-Fixture-Änderung).
  - In `tests/test_hook_target_validate.py`:
    `test_explicit_gemini_cli_profile_is_an_error` ersetzen durch
    `test_explicit_gemini_cli_profile_is_clean`;
    `test_gemini_cli_event_map_validation_green_with_stop_hook_source`
    (lädt die echte Registry, assertet die drei Map-Werte und ruft
    `check_hook_event_maps` mit einem synthetischen Hook-Root auf, der
    `PreToolUse`, `PostToolUse` und `Stop` deklariert; erwartet keine
    Findings);
    `test_profile_hook_protocols_are_whitelisted` (Invariante über alle
    Profile aller Provider: gesetztes `hook_protocol` liegt in
    `SUPPORTED_HOOK_PROTOCOLS`).
  - In `tests/test_gemini_cli_hook_migration.py`:
    `test_profile_switch_end_to_end_cleans_antigravity_and_writes_settings`
    (Projekt mit altem `.agents/hooks.json` + Index → Sync unter
    `gemini-cli` → Settings registriert, altes Artefakt bereinigt).
- [ ] Step 2: `python3 -m pytest tests/test_provider_hooks_config.py tests/test_gemini_profiles.py tests/test_hook_target_validate.py tests/test_gemini_cli_hook_migration.py -q --basetemp=/var/tmp/am-1430-prc-profile`
  → rot (Profil-Keys fehlen; Schema lehnt sie ab).
- [ ] Step 3: Implementieren.
  - Profil-Block in `config/ai-providers.yaml` exakt:
    `hook_protocol: gemini-cli-settings-json`, `hooks_dir: .gemini/hooks`,
    `hooks_config_file: null`,
    `hook-command-anchor: "${GEMINI_PROJECT_DIR}"`,
    `hook_event_map:` mit den drei Paaren. Kommentar zitiert den Pin
    `v0.72.1`/`dd310c7b` und die Semantik „Stop → AfterAgent, die CLI kennt
    kein Stop-Event".
  - `schemas/provider-entry.schema.json` → `surfaceProfile.properties`:
    `hook_protocol` string, `hooks_dir` string, `hooks_config_file`
    `["string", "null"]`, `hook-command-anchor` string.
  - Keine Änderung an `hook_product` (PR A) und keine Änderung am
    Adapter-Command (Task 1).
- [ ] Step 4: `python3 -m pytest tests/test_provider_hooks_config.py tests/test_gemini_profiles.py tests/test_hook_target_validate.py tests/test_gemini_cli_hook_migration.py -q --basetemp=/var/tmp/am-1430-prc-profile`
  → grün.
- [ ] Step 5: Commit `feat: activate Gemini CLI hook target for gemini-cli profile`.

### Task 7: Doku, Evidenz-Ablage und Changelog

**Agent:** `technical-writer`
**Depends on:** 6
**Files:** Create
`docs/analysis/evidence/2026-12-08-gemini-cli-hook-source-pin.md`; Create
`docs/analysis/evidence/2026-12-10-gemini-cli-hook-u3-payload-exit.md`;
Modify `docs/providers/gemini-cli.md`; Modify
`docs/guides/features/hooks.md`; Modify `CHANGELOG.md`.
**Interfaces:**
- Produces: dokumentiertes Hook-Ziel, Event-Map, Trust- und Exit-Vertrag
  sowie die gepinnten Quellen.
- Consumes: `.tmp/evidence/2026-12-08-gemini-cli-hook-source-pin.md`,
  `.tmp/evidence/2026-12-10-gemini-cli-hook-u3-payload-exit.md`,
  Task-6-Verhalten.

- [ ] Step 1: Doku-Test/Gate zuerst: `python3 scripts/sync.py --validate`
  läuft heute grün; nach der Doku muss er weiter grün sein. Zusätzlich
  `python3 -m pytest tests/test_gemini_profiles.py -q --basetemp=/var/tmp/am-1430-prc-docs`
  als Regressionsanker notieren.
- [ ] Step 2: Evidenzdateien aus `.tmp/evidence` übernehmen (Pin, Tabelle,
  Verbatim-Zitate), session-lokale Formulierungen durch repo-relative
  ersetzen; keine neuen Behauptungen.
- [ ] Step 3: `docs/providers/gemini-cli.md` Hooks-Abschnitt ersetzen:
  Antigravity-Ziel bleibt für Profil `antigravity`; unter `gemini-cli` gehen
  Skripte nach `.gemini/hooks`, die Registrierung in den `hooks`-Block von
  `.gemini/settings.json`; Event-Map-Tabelle; Adapter und Tool-Namen;
  `$GEMINI_PROJECT_DIR` = CLI-Arbeitsverzeichnis (kein erkannter Repo-Root);
  Trust-Identität `${name}:${command}`; Exit 0/1/2 und JSON-stdout-Vorrang;
  Merge-Verhalten; Vorgänger-Cleanup; Einschränkungen (U5-Trust-Prompts,
  Subdir-Start, MCP-Tool-Namen unverifiziert).
- [ ] Step 4: `docs/guides/features/hooks.md` um Event-Map und das
  Gemini-CLI-Registrierungsziel ergänzen; `CHANGELOG.md` unter
  `[Unreleased]` einen Eintrag „Gemini CLI hook target (PR C)" mit Issue
  #1430, Spec-Trace und den geänderten Verträgen.
- [ ] Step 5: `python3 scripts/sync.py --validate` und
  `python3 -m pytest tests/test_gemini_profiles.py -q --basetemp=/var/tmp/am-1430-prc-docs`
  → grün.
- [ ] Step 6: Commit `docs: document Gemini CLI hook target and evidence pins`.

---

## Verification (nach Task 7, vor PR)

1. `python3 -m pytest tests/test_gemini_cli_hook_writer.py tests/test_gemini_cli_hook_adapter.py tests/test_gemini_cli_hook_migration.py -q --basetemp=/var/tmp/am-1430-prc-final`
2. `python3 -m pytest tests/test_hook_target_validate.py tests/test_provider_hooks_config.py tests/test_gemini_profiles.py tests/test_hook_drift.py tests/test_antigravity_hooks_registration.py -q --basetemp=/var/tmp/am-1430-prc-registry`
3. `python3 scripts/sync.py --validate` → exit 0; Baseline-Warnungen unverändert.
4. `python3 scripts/sync.py --check` → keine neue Warnung. Ein Delta wäre ein Byte-Identitäts-Defekt (AC-1430-8), **keine** Rebaseline: Hashes werden nicht blind aktualisiert. Erwartung: keine Fixture-Änderung, weil kein Baseline-Projekt das Profil `gemini-cli` selektiert.
5. `python3 scripts/consistency-check.py` → keine neuen Findings.
6. Keine lokale Full-Suite; CI-Shards sind das Full-Suite-Gate.

## Risks

| ID | Risiko | Auswirkung | Mitigation |
|---|---|---|---|
| R1 | Writer gegen falsches Settings-Schema | wirkungslose Hooks in der richtigen Datei | U1/U2 gepinnt; Tests mit exaktem `{Event: [{hooks: [{type, command}]}]}`-Fixture |
| R2 | Doppelte Ausführung nach Migration | Guards feuern zweimal | Task 4 Cleanup + Migrationstest in beide Richtungen |
| R3 | Merge verliert MCP-/Nutzer-Keys | Datenverlust | Read-modify-write, Fixtures mit `mcpServers`/`context`/Fremd-Hooks, Idempotenztest |
| R4 | Trust-Prompt-Spam (U5) | Nutzer deaktiviert Hooks | Command deterministisch; Write nur bei Delta (`is_unchanged`); Doku-Abschnitt |
| R5 | `hooks_dir`-Wechsel lässt Skripte verwaisen | tote Dateien, Drift | Task 4 löscht nur index-gelistete Vorgängerdateien; fremde bleiben |
| R6 | Validate-False-Positives | Rot auf fremden Projekten | Bestehendes Prädikat nur bei `hook_product`; Default WARNING |
| R7 | Tier-A-Gate kippt durch Whitelist | Progress-Kanal ändert sich | Whitelist additiv; `test_hook_registration_writers_match_supported_protocols` + `all_providers_support_hooks`-Tests |
| R8 | Profil setzt Protokoll zu früh | Hooks still aus | Task-Reihenfolge 5 vor 6; Invariantentest „Profil-Protokoll ⊆ SUPPORTED" |
| R9 | Tests zementieren den Bug | alter Zustand bleibt grün | Task 6 schreibt die Ziel-Pins profilbewusst um, Antigravity-Asserts bleiben |
| R10 | Native Tool-Namen werden von Guards als unbekannt geblockt | jeder Tool-Call blockiert | Task 3 Adapter + Map-Paritätstest; ohne Adapter keine Profil-Aktivierung |
| R11 | `Stop -> AfterAgent` ist kein kanonisches Source-Event | eine WARNING bei Profilwahl ohne Stop-Hook | Event-Map-Test mit synthetischem Stop-Source; Doku nennt die Semantik; Map bleibt wie gefordert |
| R12 | `$GEMINI_PROJECT_DIR` ist cwd, kein Repo-Root | Subdir-Start bricht Pfade | Command nutzt nur Env/cwd; Doku-Limit; kein `../..` |
| R13 | MCP-Tool-Namen unter Gemini unverifiziert | fremde Namen könnten geblockt werden | Als unverifiziert dokumentiert; MCP-Tools werden für Gemini-Agenten ohnehin gedroppt; Follow-up bei Evidenz |

## Assumptions

- `main` enthält PR A (#1505) und PR B (#1506); der lokale Checkout wird vor
  Task 1 aktualisiert. Falls nicht, schlagen die Imports
  `effective_entry`/`GEMINI_CLI_HOOK_PROTOCOL` sofort sichtbar fehl.
- Die CLI startet üblicherweise im Projekt-Root; `$GEMINI_PROJECT_DIR` ist
  dennoch nur das Arbeitsverzeichnis. Ein Subdir-Start ist ein dokumentiertes
  Limit, kein stiller Fehler.
- Die Tool-Namen sind nativ (Profil-Map), nicht Claude-normalisiert. Trifft
  das nicht zu, reduziert sich Task 3 auf eine Pass-through-Prüfung; der
  Adapter bleibt dann ein No-op-Wrapper.
- `Stop` wird semantisch auf `AfterAgent` gelegt, weil die CLI kein
  `Stop`-Event hat. Wenn ein Stop-Hook-Source existiert, ist die Map
  kanonisch; ohne ihn bleibt die bekannte WARNING.
- Kein Live-Probe; U5-Trust-Verhalten bleibt zur Laufzeit unbeobachtet.

## Re-Planning

Nach Task 3, nach Task 4 und nach Task 6: Annahmen (Tool-Vokabel, Cleanup-
Kandidaten, Event-Map) gegen die Testergebnisse prüfen und den Plan
aktualisieren, statt ihn als eingefroren zu behandeln. Neue Evidenz, die U1-U4
widerspricht, stoppt die Aktivierung (Task 6) und geht zurück an die Spec.

## Self-Review

- **AC-Abdeckung:** AC-1430-1 → Task 6; AC-1430-2 → Task 5 (keine Profil-
  Änderung); AC-1430-3 → Task 5; AC-1430-4 → Task 6; AC-1430-5 → Task 2
  (Parser) und PR-B-Zweig unverändert; AC-1430-6 → Tasks 1/2/3; AC-1430-7 →
  Task 4; AC-1430-8 → Task 6; AC-1430-9 → Evidence Ledger + Task 7;
  AC-1430-10 → alle Tests ohne CLI/Netz/#860.
- **Rollen:** Jeder Task nennt genau eine Rolle; Task 1/3/4/6
  `senior-developer`, Task 2/5 `developer`, Task 7 `technical-writer`.
- **Files/Interfaces:** Jeder Task hat exakte Pfade und nicht-leere
  Produces/Consumes-Schnittstellen; keine Dateiüberlappung in derselben
  Parallel-Gruppe (nur Task 1 und Task 3 laufen parallel, unterschiedliche
  Dateien).
- **Keine Platzhalter:** Alle Pfade, Symbole, Signaturen, Event-Werte und
  Commit-Messages sind konkret benannt.
- **Trace:** Spec `SPEC-gemini-cli-hook-target-impl-2026-12-08` ↔ Task-IDs ↔
  Testdateien sind vollständig; `pipeline_stages.implement` zeigt auf Task 1
  als ersten Implementierungsschritt.
