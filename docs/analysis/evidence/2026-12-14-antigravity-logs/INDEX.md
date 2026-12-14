# Rohbelege — Antigravity-Runtime-Probe (#860), 2026-12-14

**Zweck:** versionierte Rohbelege zur Messung der Antigravity-Oberfläche (`agy 1.5.30`) vom 2026-12-14. Der Auswertungsbericht ist [`../2026-12-14-runtime-antigravity-gates.md`](../2026-12-14-runtime-antigravity-gates.md).
**Scope:** 29 von 87 Dateien des Messlaufs — die Belege, die die Gate-Matrix tragen. Dateinamen sind unverändert übernommen; `*.meta.txt` trägt `EXIT`/`CMD`, `*.err.txt`/`*.out.txt`/`*.out.json`/`*.log` den jeweiligen Datenstrom.
**Herkunft:** flüchtiger Messlauf, ursprünglich unter dem Scratch-Sink `860-2026-12-14/`; hierher kopiert, weil der Scratch-Sink nicht versioniert wird.
**Stand:** 2026-12-14 · Rahmen: `agy 1.5.30`, Host `perfsandbox` (Ubuntu 26.04.1, x86-64, `pclmulqdq` im CPU-Flag-Satz).

**Hinweis zu leeren Dateien:** `20-agy-agents-ws.out.txt` und `23-agy-agents-legacy-gemini-dir.out.txt` sind absichtlich 0 Byte — das ist der Originalzustand des jeweiligen leeren `agy agents`-stdout.

**Hinweis zu Pfaden in den Logs:** Die Log-Zeilen tragen ihre absoluten Pfade aus dem Messlauf unverändert (Workspace unter dem Scratch-Sink). Diese Pfade existieren nicht mehr; die Dateien selbst liegen in diesem Ordner. Die Logs wurden nicht redigiert, damit Zitate belegbar bleiben.

## Dateiliste

| Datei | Beleg für |
|---|---|
| `01-cpuinfo-pclmul-count.txt` | Prerequisite §1.1: 64 `pclmulqdq`-Treffer, Exit 0 |
| `cpuinfo-pclmul.txt` | Gegenprobe derselben Zählung (`grep-exit=0`) |
| `02-agy-version.txt` | Erster `agy --version`-Aufruf: 1.5.25 (alter Binary-Stand), Exit 0 |
| `versions.txt` | Host/Binary/Version 1.5.30 (SHA-256), Python/git-Stand, Quota vor/nach |
| `03b-agy-help.meta.txt` | `agy --help` Exit 0 (kein SIGILL/132) |
| `03b-agy-help.err.txt` | Vollständige `--help`-Ausgabe des 1.5.30-Stands (Subcommand `login`/`logout`, `--effort`) |
| `11-agy-models.out.txt` | Modellkatalog: vier `gemini-4-hydrogen-*`-IDs |
| `12-agy-mcp-list.out.txt` | `agy mcp list` zeigt nur den globalen Store (Typ `http`) |
| `20-agy-agents-ws.meta.txt` / `.out.txt` | Untrusted Workspace: `agy agents` Exit 0, **leeres** Listing |
| `22-agy-mcp-list-ws.out.txt` | Workspace-`.agents/mcp_config.json` erscheint nicht im `mcp list` |
| `23-agy-agents-legacy-gemini-dir.out.txt` | Workspace mit nur `.gemini/agents/`: Listing leer |
| `24-agy-agents-flatfile.out.txt` | Discovery flache Datei `.agents/agents/zz-probe.md` → gelistet |
| `25-agy-agents-dirform.out.txt` | Discovery Verzeichnisform `.agents/agents/yy-probe/agent.md` → gelistet |
| `26-agy-agents-matrix.out.txt` | 7 Agenten, 5 gelistet: konkrete Modell-ID fällt still raus, Tool-Matrix bleibt |
| `27-agy-agents-confirm.out.txt` | Bestätigung: 3 Agenten, 2 gelistet (`c2-omitted` = konkrete Modell-ID fehlt) |
| `30-static-hooks-doc.txt` | Binary-Doku Hooks: cwd = Verzeichnis von `hooks.json`, Matcher-Semantik, Event-/Payload-Vertrag |
| `34-static-legacy-serverurl.txt` | Binary-Doku MCP-Transport: `url` kanonisch, `serverUrl` „legacy … also accepted", Legacy-HTTP+SSE nicht unterstützt |
| `35-static-mcp-config-location.txt` | Binary-Doku MCP-Orte: global `~/.gemini/config/mcp_config.json` + Plugin, kein Workspace-`.agents`-Ort |
| `50-agy-live.meta.txt` / `.err.txt` | `--model flash` → Exit 1, „not recognized as a known model" |
| `51-agy-live.log` | CLI-Log: `loaded 6 named hooks from 2 hooks.json file(s)`, Adapter-Fehler `line 191`, `AGENTS.md truncated` |
| `53-agy-live-search.out.json` | Guard-Antworten im Lauf: `run_command` STRICT-MODE-Block, `invoke_subagent` unbekannter `tool_name` |
| `55-agy-live-agent.meta.txt` / `.err.txt` | Generierter `developer`-Agent: Exit 3, `unknown component: tool "Edit"/"Glob"/"TodoWrite"` |
| `56-agent-vocab.summary.txt` | Tool-Vokabular-Matrix: `probe-mapped`/`probe-readfile` Exit 0, `probe-edit` Exit 3 |
| `57-model-tier.summary.txt` | `model: flash` und `model: pro` laufen (Exit 0), Antwort `TADA` — Tier ohne sichtbare Wirkung |
| `hook-fire.log` | `PWD=<workspace>/.agents`, Matcher `read_file` **und** `*` feuern, Toolname `read_file` |
| `hook-fire-1.log` | `PWD=<workspace>/.agents`, Payload-Shape (`hookEventName`, `toolCall.name`, camelCase) |
