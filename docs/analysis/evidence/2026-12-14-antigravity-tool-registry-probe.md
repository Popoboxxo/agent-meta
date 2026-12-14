# Evidenzbericht — Antigravity Tool-Registry-Probe (#1577)

> Status: ABGESCHLOSSEN

- **Datum:** 2026-12-14 · **Host:** `perfsandbox`
- **Tool:** `agy` `/home/hermes/.local/bin/agy` Version **1.5.30**
- **SHA-256:** `54665b3dac7445b08a0c2807e6db12de03ff5872e3d3adb59f8a0a8b1ead9c78`
- **Bezug:** Issue #1577 (Antigravity-Tool-Vokabular), #860 (Antigravity-Runtime-Probe)
- **Quota-Effekt:** **0 LLM-Turns** — alle Proben endeten mit Exit 3 vor dem Modellrequest; `agy usage` vor/nach Weekly 100 % / 100 %, Five-Hour 100 % / 100 %
- **Rohbelege:** [2026-12-14-antigravity-tool-registry-logs/INDEX.md](2026-12-14-antigravity-tool-registry-logs/INDEX.md) — 12 Logdateien + Quellindex, Dateinamen unverändert; die 64-MB-`strings`-Datei und die temporären `ws/`-Workspaces sind nicht versioniert.

## Zweck

Die Antigravity-Oberfläche (`agy 1.5.30`) prüft die im Agent-Frontmatter gelisteten Tool-Namen gegen eine interne Tool-Registry und bricht bei unbekannten Namen mit Exit 3 ab. Für die #1577-Entscheidung (welche Tool-Namen dürfen in generierten Antigravity-Agenten stehen?) war offen, welches Vokabular die Registry akzeptiert, ablehnt oder als deprecated führt. Diese Probe misst die Mitgliedschaft der relevanten Kandidaten kostenneutral (0 Quota) und hält die Rohbelege versioniert fest.

## Methode

**Sentinel-Trick (0-Quota-Mitgliedschaftstest):**

Ein temporärer Agent mit `tools: [__bogus_sentinel__, <kandidaten...>]` endet **immer** mit Exit 3 vor jedem Modellrequest. In der Fehlermeldung listet `agy` **alle** unbekannten Tool-Namen (nicht nur den ersten). Namen, die nicht in der unknown-Liste stehen, sind in der Registry akzeptiert. Dadurch lassen sich beliebig viele Kandidaten in **einem** kostenlosen Aufruf prüfen.

- Anerkannte, aber **deprecated** Namen werden zusätzlich über `registry.go:34` auf Stderr gemeldet: `Tool "<name>" is deprecated and has no effect`.
- **Enumerierbarkeit:** Kein CLI-Kommando listet die Registry. Geprüft wurden `agy --help`, `agy help agent`, `agy agent(s) --help`, `agy models`, `agy usage` (alle Exit 0, keine Tool-Liste). Die Fehlermeldung bei ungültigem Namen listet nur die unbekannten Namen, nicht die gültigen.
- **Grenzen des Verfahrens:** Ein Einzelaufruf eines akzeptierten Kandidaten (exit 0, echter Modell-Turn) wurde bewusst nicht ausgeführt, um keinen LLM-Turn zu verbrauchen; das Verhalten im Modell-Turn ist damit nicht getestet. Die Gesamtliste der Registry ist nicht per CLI enumerierbar; die „akzeptiert"-Aussage gilt nur für die getesteten Kandidaten.

## Messmatrix

### Kandidaten-Ergebnis (Auftrag)

Belegdateien im Log-Ordner `2026-12-14-antigravity-tool-registry-logs/`:
`10-combined-probe.err.txt`, `11-extra-probe.err.txt`, `12-extra2-probe.err.txt`, `13-deprecation-warnings.txt`.

| Kandidat | Status | Exit | Kernmeldung / Hinweis |
|---|---|---:|---|
| `invoke_subagent` | akzeptiert | — (in Sentinel-Probe nicht als unknown gelistet) | kein unknown-Fehler; nicht deprecated |
| `send_message` | akzeptiert | — | kein unknown-Fehler; nicht deprecated |
| `define_subagent` | akzeptiert | — | kein unknown-Fehler; nicht deprecated |
| `multi_replace_file_content` | akzeptiert, aber deprecated | — | Log: `Tool "multi_replace_file_content" is deprecated and has no effect` |
| `web_fetch` | abgelehnt | 3 | `unknown component: tool "web_fetch" not found in registry` |
| `web_search` | abgelehnt | 3 | `unknown component: tool "web_search" not found in registry` |
| `search_web` | akzeptiert | — | kein unknown-Fehler; nicht deprecated |
| `fetch_url` | abgelehnt | 3 | `unknown component: tool "fetch_url" not found in registry` |
| `read_url_content` | akzeptiert, aber deprecated | — | Log: `Tool "read_url_content" is deprecated and has no effect` |
| `open_browser_url` | abgelehnt | 3 | `unknown component: tool "open_browser_url" not found in registry` |
| `ask_user` | abgelehnt | 3 | `unknown component: tool "ask_user" not found in registry` |
| `ask_question` | akzeptiert | — | kein unknown-Fehler; nicht deprecated |
| `ask_user_question` | abgelehnt | 3 | `unknown component: tool "ask_user_question" not found in registry` |
| `ask_followup_question` | abgelehnt | 3 | `unknown component: tool "ask_followup_question" not found in registry` |

Hinweis: „Exit —" = Kandidat stand in derselben Frontmatter wie `__bogus_sentinel__`; der Aufruf endete wegen des Sentinels mit Exit 3, aber der Kandidat fehlt in der unknown-Liste → Registry akzeptiert. Ein Einzelaufruf eines akzeptierten Kandidaten hätte einen echten LLM-Turn gekostet und wurde bewusst nicht ausgeführt.

### Weitere gemessene Registry-Namen (Bonus, Sentinel-Probe 2+3)

Akzeptiert (nicht unknown): `run_command`, `view_file`, `replace_file_content`, `grep_search` (deprecated), `read_file`, `write_to_file`, `edit_file`, `write_file`, `list_dir` (deprecated), `find_by_name` (deprecated), `notebook_edit` (deprecated), `manage_task`, `manage_subagents`, `schedule`, `run_workflow`, `generate_image`, `finish`, `webview_browser`, `desktop`, `ask_permission` (deprecated), `ask_custom_permission`, `send_command_input`, `command_status`.

Abgelehnt: `create_file`, `code_search`, `read_notebook`, `execute_notebook`, `browser_subagent`, `open_browser_setup`, `computer`, `skill_search`, `skill_lookup`, `memory`, `list_resources`, `read_resource`, `view_code_item`, `knowledge_base_search`, `internal_search`, `trajectory_search`, `mquery`, `notify_user`, `send_message_to_user`, `read_file_multimodal`, `search_codebase`, `web`, `browser`, `tool_search`, `find`, `grep`, `sed`, `list_peers`, `ask`, `question`, `search_files`, `glob_files`, `view_image`, `open_url`, `launch_browser`, `browser_action`, `capture_browser_screenshot`, `execute_browser_javascript`, `run_extension_code`, `manage_inbox`, `send_input`, `delete_file`, `move_file`, `apply_patch`, `shell`, `bash`, `terminal`, sowie alle Claude-Tokens (`Read`, `Write`, `Edit`, `Glob`, `Grep`, `Bash`, `TodoWrite`, `AskUserQuestion`, `WebFetch`, `WebSearch`, `Agent`).

### Kommandos → Exit-Code → Kernzeile

| Kommando | Exit | Kernzeile / Beleg |
|---|---:|---|
| `agy --version` | 0 | `1.5.30` (`01-agy-version.txt`) |
| `agy --help` | 0 | Subcommands `acp agent agents changelog conversations help install login logout mcp mic-serve models plugin remote-control update usage` |
| `agy help agent` / `agy agents --help` | 0 | nur `List available agents`, keine Flags/Tool-Liste |
| `agy usage` | 0 | Weekly 100 %, Five-Hour 100 % (`14-usage-after.out.txt`) |
| Sentinel-Probe 1: `agy --settings '{"trustedWorkspaces":[".../ws/w-all"]}' --agent probe-all -p "hi"` | 3 | 8 unknown: `__bogus_sentinel__`, `web_fetch`, `web_search`, `fetch_url`, `open_browser_url`, `ask_user`, `ask_user_question`, `ask_followup_question` (`10-combined-probe.err.txt`) |
| Sentinel-Probe 2: `... ws/w-extra --agent probe-extra -p "hi"` | 3 | 27 unknown (`create_file`, `code_search`, `read_notebook`, ...); Rest akzeptiert (`11-extra-probe.err.txt`) |
| Sentinel-Probe 3: `... ws/w-extra2 --agent probe-extra2 -p "hi"` | 3 | 33 unknown (u. a. Claude-Tokens `Edit`/`Glob`/`TodoWrite`/`Read`/`Write`/`Grep`/`Bash`/`AskUserQuestion`/`WebFetch`/`WebSearch`/`Agent`); akzeptiert: `write_file`, `manage_subagents` + native 3 (`12-extra2-probe.err.txt`) |

## Deprecated-Namen

Gefundene Deprecation-Warnungen (`13-deprecation-warnings.txt`, Quelle: `registry.go:34`):

- `multi_replace_file_content`
- `read_url_content`
- `grep_search`
- `list_dir`
- `find_by_name`
- `notebook_edit`
- `ask_permission`

Zitat aus dem Log:

```
W1214 21:33:35.846340    1174 registry.go:34] Tool "multi_replace_file_content" is deprecated and has no effect
W1214 21:33:35.846425    1174 registry.go:34] Tool "read_url_content" is deprecated and has no effect
W1214 21:33:35.847089    1174 registry.go:34] Tool "grep_search" is deprecated and has no effect
W1214 21:33:57.775648    1201 registry.go:34] Tool "list_dir" is deprecated and has no effect
W1214 21:33:57.775877    1201 registry.go:34] Tool "find_by_name" is deprecated and has no effect
W1214 21:33:57.775921    1201 registry.go:34] Tool "notebook_edit" is deprecated and has no effect
W1214 21:33:57.776167    1201 registry.go:34] Tool "ask_permission" is deprecated and has no effect
```

## Kommandos

Alle Sentinel-Probe-Kommandos wie im Quellindex dokumentiert; Exit-Codes aus dem Quellindex.

| Kommando | Exit | Beleg |
|---|---:|---|
| `agy --version` | 0 | `01-agy-version.txt` |
| `agy --help` | 0 | Quellindex |
| `agy help agent` / `agy agents --help` | 0 | Quellindex |
| `agy usage` | 0 | `14-usage-after.out.txt` |
| `agy --settings '{"trustedWorkspaces":[".../ws/w-all"]}' --agent probe-all -p "hi"` | 3 | `10-combined-probe.err.txt`, `10-combined-probe.out.json` |
| `... ws/w-extra --agent probe-extra -p "hi"` | 3 | `11-extra-probe.err.txt`, `11-extra-probe.out.json` |
| `... ws/w-extra2 --agent probe-extra2 -p "hi"` | 3 | `12-extra2-probe.err.txt`, `12-extra2-probe.out.json` |

## Nicht geprüft

- **Einzelaufruf akzeptierter Kandidaten:** Das Verhalten im Modell-Turn (tatsächliche Tool-Ausführung, Parametervertrag) wurde nicht getestet; der Einzelaufruf hätte einen echten LLM-Turn gekostet und wurde bewusst nicht ausgeführt.
- **Registry-Enumeration:** Ein vollständiger CLI-Auszug der Registry ist nicht möglich; kein Kommando listet die Registry (`agy --help`, `help agent`, `agents --help`, `models`, `usage` geprüft).
- **Vollständigkeit der „akzeptiert"-Menge:** Nicht bewiesen; die Aussage gilt nur für die getesteten Kandidaten.
- **Andere `agy`-Versionen/Plattformen:** Keine Tests; gemessen wurde ausschließlich `agy 1.5.30` auf `perfsandbox` (Linux x86-64).
- **`strings`-Statik:** Die statische Extraktion des Binarys (`strings`) diente nur zur Hypothesenbildung und ist kein Mitgliedschaftsbeleg; die 64-MB-`agy.strings.txt` und `ctx-*.bin` sind nicht versioniert.
- **Wechselwirkung mit Hooks/Subagent-Feldern:** Nicht getestet; geprüft wurde ausschließlich die Tool-Namen-Liste im Agent-Frontmatter.
- **Deprecation-Wirkung:** Die Meldung „is deprecated and has no effect" wurde nicht im Modell-Turn beobachtet (nur Log-Ausgabe).
- **Test-Workspaces:** Die temporären `ws/`-Workspaces (`probe-all`, `probe-extra`, `probe-extra2`) wurden nicht versioniert; die Frontmatter-Kandidatenlisten sind nur über den Quellindex referenziert.

## Quellen

| Quelle | Wofür | Abrufdatum |
|---|---|---|
| `agy 1.5.30` CLI `/home/hermes/.local/bin/agy` (SHA-256 `54665b3dac7445b08a0c2807e6db12de03ff5872e3d3adb59f8a0a8b1ead9c78`) | Version, Subcommands, `--help`, `help agent`, `agents --help`, `models`, `usage`, Sentinel-Probe-Läufe | 2026-12-14 |
| `agy`-Log `registry.go:34` (`13-deprecation-warnings.txt`) | Deprecation-Warnungen und Zitat `Tool "<name>" is deprecated and has no effect` | 2026-12-14 |
| `agy`-Binary-Static (`strings`, nur zur Hypothesenbildung, nicht versioniert) | Sichtbare Tool-Quellen: `third_party/oneharness/internal/tools/*`, `third_party/jetski/cortex/handlers/*`, `antigravity.localharness.*ToolConfig`, `exa.cortex_pb.*ToolConfig` | 2026-12-14 |
| `14-usage-after.out.txt` (`agy usage`) | Quota vor/nach: Weekly 100 %, Five-Hour 100 % (0 verbrauchte LLM-Turns) | 2026-12-14 |

## Folgeentscheidung

Das Tool-Vokabular-Mapping ist in der Spec `docs/specs/2026-12-14-antigravity-tool-vocabulary-1577-spec.md` (Rev. 2) festgehalten.
