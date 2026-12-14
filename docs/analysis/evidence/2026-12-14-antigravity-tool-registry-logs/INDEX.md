# Rohbelege — Antigravity Tool-Registry-Probe (#1577), 2026-12-14

**Zweck:** versionierte Rohbelege zur Live-Probe der Antigravity-Tool-Registry (`agy 1.5.30`) vom 2026-12-14. Der Auswertungsbericht ist [`../2026-12-14-antigravity-tool-registry-probe.md`](../2026-12-14-antigravity-tool-registry-probe.md).
**Scope:** alle 13 Top-Level-Dateien des Messlaufs (12 Logdateien + Quellindex). **Nicht** übernommen: das 64-MB-`strings/`-Verzeichnis (`agy.strings.txt`, `offsets.txt`, `replace_context.txt`, `ctx-*.bin`) und die temporären Test-Workspaces `ws/` (`w-all`, `w-extra`, `w-extra2`).
**Herkunft:** flüchtiger Messlauf; die Dateien in diesem Ordner sind Inhalt und Namen des Quelllaufs unverändert. Der Quellindex unten ist aus dem Messlauf übernommen; seine Verweise auf `strings/` und `ws/` zeigen auf den nicht versionierten Quelllauf.
**Stand:** 2026-12-14 · Rahmen: `agy 1.5.30`, Host `perfsandbox`.

**Hinweis zu leeren Dateien:** `10-combined-probe.out.json`, `11-extra-probe.out.json`, `12-extra2-probe.out.json` und `14-usage-after.err.txt` sind absichtlich 0 Byte — das ist der Originalzustand des jeweiligen leeren stdout/stderr.

## Quellindex (unverändert übernommen)

# #1577 — AGY tool-registry live probe (2026-12-14)

Host: `perfsandbox` · agy `/home/hermes/.local/bin/agy` · Version **1.5.30** (`01-agy-version.txt`)
sha256 `54665b3dac7445b08a0c2807e6db12de03ff5872e3d3adb59f8a0a8b1ead9c78` (`02-agy-sha256.txt`)
Quota: `agy usage` vor/nach = Weekly 100 % / 100 %, Five-Hour 100 % / 100 % (`14-usage-after.out.txt`).
Keine LLM-Turns verbraucht: alle Proben endeten mit **Exit 3** vor dem Modellrequest
(`failed to resolve components`, 0 Tokens; vgl. `860-2026-12-14/56-agent-probe-edit.out.json`).
Quota-Effekt: **0 Turns**.

## Kernbefund: Sentinel-Trick (0-Quota-Mitgliedschaftstest)

Ein Agent mit `tools: [__bogus_sentinel__, <kandidaten...>]` endet **immer** mit Exit 3 vor jedem
Modellrequest. AGY listet in der Fehlermeldung **alle** unbekannten Tool-Namen (nicht nur den ersten);
Namen, die nicht in der Fehlerliste stehen, sind in der Registry akzeptiert.
Dadurch lassen sich beliebig viele Kandidaten in **einem** kostenlosen Aufruf prüfen.
`registry.go:34` warnt zusätzlich für akzeptierte, aber **deprecated** Namen:
`Tool "<name>" is deprecated and has no effect`.

### Enumerierbarkeit

- Kein CLI-Kommando listet die Registry: `agy --help`, `agy help agent`, `agy agent(s) --help`,
  `agy models`, `agy usage` (alle Exit 0) enthalten keine Tool-Liste.
- Die Fehlermeldung bei ungültigem Namen listet **nur die unbekannten** Namen, nicht die gültigen.
- Statisch (`strings` im Binary) sichtbare Tool-Quellen: `third_party/oneharness/internal/tools/*`
  (`define_subagent`, `edit_file`, `invoke_subagent`, `manage_subagents`, `read_file`, `run_command`,
  `send_message`, `write_file`, `ask_question`, `finish`, `generate_image`, `manage_task`),
  `third_party/jetski/cortex/handlers/*` (`search_web`, `read_url_content`, `open_browser_url`, ...),
  `antigravity.localharness.*ToolConfig` / `exa.cortex_pb.*ToolConfig`.
- Mitgliedschaft ist per Sentinel-Probe vollständig testbar (siehe oben), Gesamtliste nicht per CLI exportierbar.

## Kommandos → Exit-Code → Kernzeile

| Kommando | Exit | Kernzeile / Beleg |
|---|---:|---|
| `agy --version` | 0 | `1.5.30` (`01-agy-version.txt`) |
| `agy --help` | 0 | Subcommands `acp agent agents changelog conversations help install login logout mcp mic-serve models plugin remote-control update usage` |
| `agy help agent` / `agy agents --help` | 0 | nur `List available agents`, keine Flags/Tool-Liste |
| `agy usage` | 0 | Weekly 100 %, Five-Hour 100 % (`14-usage-after.out.txt`) |
| Sentinel-Probe 1: `agy --settings '{"trustedWorkspaces":[".../ws/w-all"]}' --agent probe-all -p "hi"` | 3 | 8 unknown: `__bogus_sentinel__`, `web_fetch`, `web_search`, `fetch_url`, `open_browser_url`, `ask_user`, `ask_user_question`, `ask_followup_question` (`10-combined-probe.err.txt`) |
| Sentinel-Probe 2: `... ws/w-extra --agent probe-extra -p "hi"` | 3 | 27 unknown (`create_file`, `code_search`, `read_notebook`, ...); Rest akzeptiert (`11-extra-probe.err.txt`) |
| Sentinel-Probe 3: `... ws/w-extra2 --agent probe-extra2 -p "hi"` | 3 | 33 unknown (u. a. Claude-Tokens `Edit`/`Glob`/`TodoWrite`/`Read`/`Write`/`Grep`/`Bash`/`AskUserQuestion`/`WebFetch`/`WebSearch`/`Agent`); akzeptiert: `write_file`, `manage_subagents` + native 3 (`12-extra2-probe.err.txt`) |

## Kandidaten-Ergebnis (Auftrag)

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

Hinweis: „Exit —" = Kandidat stand in derselben Frontmatter wie `__bogus_sentinel__`; der Aufruf
endete wegen des Sentinels mit Exit 3, aber der Kandidat fehlt in der unknown-Liste → Registry akzeptiert.
Einzelaufruf eines akzeptierten Kandidaten hätte einen echten LLM-Turn gekostet und wurde bewusst
nicht ausgeführt.

## Weitere gemessene Registry-Namen (Bonus, Sentinel-Probe 2+3)

Akzeptiert (nicht unknown): `run_command`, `view_file`, `replace_file_content`, `grep_search` (deprecated),
`read_file`, `write_to_file`, `edit_file`, `write_file`, `list_dir` (deprecated), `find_by_name` (deprecated),
`notebook_edit` (deprecated), `manage_task`, `manage_subagents`, `schedule`, `run_workflow`, `generate_image`,
`finish`, `webview_browser`, `desktop`, `ask_permission` (deprecated), `ask_custom_permission`,
`send_command_input`, `command_status`.

Abgelehnt: `create_file`, `code_search`, `read_notebook`, `execute_notebook`, `browser_subagent`,
`open_browser_setup`, `computer`, `skill_search`, `skill_lookup`, `memory`, `list_resources`,
`read_resource`, `view_code_item`, `knowledge_base_search`, `internal_search`, `trajectory_search`,
`mquery`, `notify_user`, `send_message_to_user`, `read_file_multimodal`, `search_codebase`, `web`,
`browser`, `tool_search`, `find`, `grep`, `sed`, `list_peers`, `ask`, `question`, `search_files`,
`glob_files`, `view_image`, `open_url`, `launch_browser`, `browser_action`, `capture_browser_screenshot`,
`execute_browser_javascript`, `run_extension_code`, `manage_inbox`, `send_input`, `delete_file`,
`move_file`, `apply_patch`, `shell`, `bash`, `terminal`, sowie alle Claude-Tokens
(`Read`, `Write`, `Edit`, `Glob`, `Grep`, `Bash`, `TodoWrite`, `AskUserQuestion`, `WebFetch`, `WebSearch`, `Agent`).

Deprecation-Warnungen (Log `13-deprecation-warnings.txt`): `multi_replace_file_content`,
`read_url_content`, `grep_search`, `list_dir`, `find_by_name`, `notebook_edit`, `ask_permission`.

## Dateien

- `10-combined-probe.err.txt` / `.out.json` — Probe 1 (`ws/w-all`, 20 Tools)
- `11-extra-probe.err.txt` / `.out.json` — Probe 2 (`ws/w-extra`, 47 Tools)
- `12-extra2-probe.err.txt` / `.out.json` — Probe 3 (`ws/w-extra2`, 38 Tools)
- `13-deprecation-warnings.txt` — Log-Warnungen der Probes
- `01-agy-version.txt`, `02-agy-sha256.txt`, `14-usage-after.out.txt`
- `strings/agy.strings.txt` (64 MB, `strings -n 5` des Binarys), `strings/offsets.txt`,
  `strings/replace_context.txt`, `strings/ctx-*.bin`
- `ws/w-all`, `ws/w-extra`, `ws/w-extra2` — temporäre Test-Workspaces
