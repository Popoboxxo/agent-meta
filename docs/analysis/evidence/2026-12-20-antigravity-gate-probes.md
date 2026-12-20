# Runtime-Evidenz — Antigravity-Gate-Proben (#1432)

> Status: ABGESCHLOSSEN

- **Messung:** 2026-12-20 (09:47–10:10 UTC, Hostzeit), ein Host, **zwei** Binary-Stände (siehe „Versionswechsel").
- **Bezug:** Issue #1432 (Oberflächen-Gates), #860 (Runtime-Probe), ADR 0007 (Surface-Profile), Vorevidenz [2026-12-14-runtime-antigravity-gates.md](2026-12-14-runtime-antigravity-gates.md).
- **Umgebung:** Ubuntu 26.04.1 LTS, Linux 7.0.0-48-generic x86-64, CPU mit `pclmulqdq` (64 Treffer in `/proc/cpuinfo`).
- **Binary:** `/home/hermes/.local/bin/agy` — Start `1.5.32` (355 177 448 B, SHA-256 `810cd923…ec41a0`), ab 09:49:20 **`1.6.1`** (369 959 912 B, SHA-256 `93a2c733…99a57`).
- **Basis-Commit:** `c10d8ffa` (Branch `docs/1432-probes-runbook`, Worktree `.tmp/worktrees/hermes-1432`).
- **Rohbelege:** [2026-12-20-antigravity-gate-probes/INDEX.md](2026-12-20-antigravity-gate-probes/INDEX.md) — 33 Dateien des Messlaufs, Dateinamen unverändert, eine Datei gekürzt (dort benannt). Jede Zeile der Messmatrix ist dort auf eine Datei abgebildet; Aussagen ohne Datei stehen in „Rohbelege und Beleglücken".
- **Methode:** Messworkspaces waren Wegwerf-Verzeichnisse unter `/tmp/opencode/agy-probe-1432`; keine Änderung am Repo, am Default-Profil oder an der Projekt-Config. Quota laut `usage.out` (siehe Rohbelege): **100 %** offen (5 h, Ablauf `2026-12-20T14:49:12Z`) / **100 %** offen (Woche, Ablauf `2026-12-24T15:17:12Z`).
- **Zielprofil:** `antigravity` — **kein** Default-Flip (ADR 0007, Option B bleibt).

## Zweck

Die Vorevidenz vom 2026-12-14 hat die Gates G-1/G-2/G-3/H2/H3 gemessen und G-7 als „nicht ausführbar" geführt. Seitdem haben sich Registry und Binary bewegt: die Antigravity-`tool-name-map` wurde auf `edit_file`/`manage_task` umgestellt (#1395/#1578), und `agy` steht bei 1.6.1. Dieser Lauf beantwortet drei Fragen:

1. **Halten die 2026-12-14-Befunde auf 1.6.1 noch?**
2. **Lädt ein Workspace-`.agents/mcp_config.json` überhaupt?** (G-7, bisher nie beobachtet)
3. **Funktioniert Agent-zu-Agent-Dispatch (`invoke_subagent`)?** (ADR 0007: `UNVERIFIED`)

Alle drei sind beantwortet; zwei Aussagen der Vorevidenz sind zu **korrigieren**.

## Messmatrix

| Gate | Ergebnis | Binary | Kernbeleg |
|---|---|---|---|
| Prerequisite §1.1/§1.2 (SIGILL) | **NICHT REPRODUZIERBAR** | 1.5.32 + 1.6.1 | `agy --help` → Exit 0 (kein 132) |
| **G-1** Discovery-Verzeichnis | **PASS** | 1.6.1 | `.agents/agents/*.md` → `zz-probe`; `.agents/agents/yy-probe/agent.md` → `yy-probe`; `.gemini/agents/*.md` → leer; ohne Trust → leer |
| **G-2** Tool-Vokabular (aktueller Render) | **PASS** | 1.6.1 | `[run_command, view_file, write_file, edit_file, manage_task]` → Exit 0 |
| **G-2** Tool-Vokabular (Alt-Render) | **FAIL** (erwartet) | 1.6.1 | `Edit`/`Glob`/`TodoWrite` → Exit 3 `unknown component` |
| **G-2b** Namens-Kollision `view_file`+`read_file` | **FAIL** (neue Randbedingung) | 1.6.1 | `tool name conflict: multiple tools resolved with name "read_file"` → Exit 3 |
| **G-3** Model-Tier `flash`/`pro`/`inherit` | **PASS** | 1.6.1 | Agent gelistet, Exit 0, Antwort `TADA` |
| **G-3** konkrete Modell-ID im Frontmatter | **FAIL** (still) | 1.6.1 | Agent **verschwindet** aus `agy agents`, `--agent` → Exit 1 |
| **G-7** Workspace-`.agents/mcp_config.json` (stdio) | **PASS** | 1.6.1 | Live-Call `ws_probe_marker` → `WORKSPACE_MCP_LOADED`, Exit 0 |
| **G-7** Workspace-MCP remote (`url`) | **PASS** | 1.6.1 | Live-Call `http_probe_marker` → `HTTP_MCP_LOADED`, Exit 0 |
| **G-7** Workspace-MCP remote (`serverUrl`) | **PASS** (Legacy-Key) | 1.6.1 | `HTTP_MCP_LOADED`, Exit 0 |
| **G-7** `type: sse` blockiert Laden? | **NEIN** | 1.6.1 | `HTTP_MCP_LOADED`, Exit 0 — `type` wird für Remote nicht erzwungen |
| **G-7** `agy mcp list` zeigt Workspace-Server | **FAIL (Scope)** | 1.6.1 | Liste zeigt nur den globalen Store — Management-Scope, **kein** Ladetest |
| **H2** Hook-cwd | **PASS** | 1.6.1 | `PWD=<ws>/.agents` |
| **H3** Matcher `*` | **PASS** | 1.6.1 | zwei Fires pro `read_file`-Call (`read_file` **und** `*`) |
| **`invoke_subagent`** im Vokabular | **PASS** | 1.6.1 | Agent mit `tools: [invoke_subagent]` → Exit 0 |
| **Agent-zu-Agent** (Runtime) | **PASS** | 1.6.1 | Parent ohne Datei-Tools berichtet `ZULU-7721-ECHO` aus dem Child |
| **Permissions** headless ohne Auto-Approve | **PASS** (deny-by-default) | 1.6.1 | `run_command` auto-denied, **Exit 0**, leerer stdout, Hinweis auf Stderr |
| **Permissions** `--mode plan` | **PASS** | 1.6.1 | Schreibversuch unterbleibt, Datei entsteht nicht |
| Legacy HTTP+SSE-Transport | **NICHT AUSGEFÜHRT** | — | Fixture sprach Streamable HTTP, nicht 2024-11-05-SSE |

## Versionswechsel während der Messung (Befund und Reproduzierbarkeitsrisiko)

`agy` hat sich **während des Laufs selbst aktualisiert**: `--version` meldete um 09:48 `1.5.32`, die Binary-mtime ist `09:49:20`, ab dann `1.6.1`. Damit gilt:

- **1.5.32:** `--version`, `--help` (50 Zeilen), `agy models`, `agy usage`, CPU-Baseline.
- **1.6.1:** alle substanziellen Gates (G-1 ab 09:49:34, G-2, G-3, H2, H3, G-7, `invoke_subagent`, Permissions) sowie die `strings`-Doku-Extraktion (09:54:19).

Die CLI-Oberfläche wuchs in 1.6.1 um `agentview`, `server`, `--server`, `--no-server`; kein Gate ist davon berührt. **Konsequenz für jede Folgemessung:** Auto-Update vor der Messung abschalten — das Binary kennt dafür `AGY_CLI_DISABLE_AUTO_UPDATE` (verifiziert: `AGY_CLI_DISABLE_AUTO_UPDATE=1 agy --version` → `1.6.1`, Exit 0; Updater-Code `third_party/jetski/cli/updater/auto_updater.go` in den Binary-Strings).

Ohne diese Sperre sind Versionsangaben in Evidenzberichten nicht belastbar.

## Gate-Details

### G-1 — Discovery: `.agents/agents` ja, `.gemini/agents` nein, Trust erforderlich

```bash
# je Workspace, aus dem Workspace-Verzeichnis:
agy --settings /tmp/opencode/agy-probe-1432/settings-trusted.json agents
```

`--settings` nimmt in 1.6.1 **nur** einen Dateipfad oder ein JSON-Objekt — die Form aus der Vorevidenz (`--settings trustedWorkspaces='["<ws>"]'`) scheitert jetzt mit `Error: reading --settings file: open trustedWorkspaces=[…]: no such file or directory` (und Exit 0, siehe Permissions-Abschnitt). Verwendet wurde:

```json
{"trustedWorkspaces":["/tmp/opencode/agy-probe-1432/ws-flat"]}
```

| Workspace-Inhalt | untrusted | trusted | Exit |
|---|---|---|---|
| nichts (`ws-none`) | leer | leer | 0 |
| `.agents/agents/zz-probe.md` | leer | `zz-probe` | 0 |
| `.agents/agents/yy-probe/agent.md` | leer | `yy-probe` | 0 |
| `.gemini/agents/xx-probe.md` | leer | **leer** | 0 |

- Flache Datei **und** `<name>/agent.md` werden gelistet; `.gemini/agents/*.md` **nicht**. Damit ist die Antigravity-Discovery aus `.agents/agents` auf 1.6.1 bestätigt.
- **Trust ist Ladebedingung**, nicht nur UI-Komfort: ohne Trust bleibt die Liste leer. Der Trust-Store liegt in `~/.gemini/antigravity-cli/settings.json` (`trustedWorkspaces`).
- **Discovery validiert keine Tools.** Ein Workspace mit zehn Agenten, davon sieben mit ungültigem Vokabular, listet alle zehn (G-2). „Gelistet" ist hence kein Ladebeweis — der Unterschied ist genau die Lücke, die die Vorevidenz benannt hat; sie bleibt bestehen.

### G-2 — Tool-Vokabular: aktueller Render lädt, Alt-Render nicht

Registry-Sonde (je ein Agent mit genau einem Tool, `agy --agent n-<tool> … -p 'PONG'`):

| Name | Exit | Name | Exit |
|---|---|---|---|
| `view_file` | 0 | `list_directory` | **3** |
| `write_file` | 0 | `read_many_files` | **3** |
| `edit_file` | 0 | `web_fetch` | **3** |
| `run_command` | 0 | `google_web_search` | **3** |
| `manage_task` | 0 | `write_todos` | **3** |
| `search_web` | 0 | `ask_user` | **3** |
| `ask_question` | 0 | `Edit` | **3** |
| `invoke_subagent` | 0 | `Glob` | **3** |
| `send_message` | 0 | `TodoWrite` | **3** |
| `define_subagent` | 0 | | |
| `replace_file_content` | 0 | | |
| `grep_search` | 0 | | |

Fehlertext bei Exit 3: `error: failed to construct executor: failed to resolve components: unknown component: tool "<X>" not found in registry`.

**Entscheidend:** die **aktuell** gerenderte Antigravity-Liste lädt.

| Gerenderter Agent | Tool-Liste | Exit |
|---|---|---|
| `developer` (Template `Bash,Read,Write,Edit,Glob,Grep,TodoWrite` + Profil-Map, `Glob` gedroppt, `Grep` = `null`) | `[run_command, view_file, write_file, edit_file, manage_task]` | **0** |
| `orchestrator` (`TodoWrite,Agent,Read,Write,AskUserQuestion`) | `[manage_task, invoke_subagent, view_file, write_file, ask_question]` | **0** |
| Alt-Render vor #1395/#1578 | `[run_command, view_file, replace_file_content, Edit, Glob, grep_search, TodoWrite]` | **3** |

Damit ist **Defekt A der Vorevidenz für die Antigravity-Oberfläche geschlossen**: solange das Profil `antigravity` gewählt ist, enthält der Render kein `Edit`/`Glob`/`TodoWrite` mehr. Der Alt-Render zeigt zugleich, dass die Ablehnung selbst unverändert hart ist (Exit 3, kein Hänger).

**Nebenbefund (nicht antigravity-relevant):** sechs Namen der `gemini-cli`-Allowlist (`list_directory`, `read_many_files`, `web_fetch`, `google_web_search`, `write_todos`, `ask_user`) existieren in der agy-Registry nicht. Sie werden nur auf der `gemini-cli`-Oberfläche gerendert, die nicht auf `agy` läuft — kein Live-Defekt, aber ein Beleg dafür, dass die Allowlist weiterhin CLI-Vokabular führt.

### G-2b — Namens-Kollision: `view_file` + `read_file`

Neu und in der Vorevidenz nicht enthalten:

```text
tools: [view_file]            → Exit 0
tools: [read_file]            → Exit 0
tools: [view_file, read_file] → Exit 3  tool name conflict: multiple tools resolved with name "read_file"
```

Beide Namen lösen intern auf `read_file` auf; gemeinsam im Frontmatter scheitert die Executor-Konstruktion hart. In der Registry ist die Kollision derzeit **nicht erreichbar**, weil `Read` je Oberfläche genau einen Namen liefert (`gemini-cli` → `read_file`, `antigravity` → `view_file`, vgl. `config/ai-providers.yaml:305`, `:372`). Sie wird erreichbar, sobald eine Oberfläche beide Namen zugleich emittiert — deshalb hier als Randbedingung festgehalten.

### G-3 — Model-Tier: `flash`/`pro`/`inherit` ja, konkrete IDs still tödlich

| Frontmatter `model:` | gelistet | `--agent` Exit | Antwort |
|---|---|---|---|
| `flash` | ja | 0 | `TADA` |
| `pro` | ja | 0 | `TADA` |
| `inherit` | ja | 0 | `TADA` |
| kein Key | ja | — | — |
| `gemini-4-hydrogen-high` | **nein** | 1 | `unknown agent "…" (available: …)` |
| `gemini-helium-low` | **nein** | 1 | dito |
| `bogus-model-xyz` | **nein** | 1 | dito |

Kontrollen (zur Absicherung der Kausalität):

- Agent **name** `m-gemini-4-hydrogen-high` mit `model: flash` → **gelistet**. Der Name ist nicht die Ursache.
- Agent **name** `ctrl-model` mit `model: gemini-4-hydrogen-high` → **nicht** gelistet. Die Modell-ID ist die Ursache.

**Befund:** eine konkrete Modell-ID im Frontmatter entfernt den Agenten **still** aus der Discovery — kein Fehler, keine Warnung, `agy agents` zeigt ihn einfach nicht. Das deckt sich mit `config/ai-providers.yaml:216` („Antigravity accepts only inherit|flash|pro — no concrete tier IDs"), ist aber schärfer als die Vorevidenz („5 von 7 gelistet"): hier 3 von 6, und die Ursache ist isoliert.

CLI-seitig bleiben die Tier-Namen ungültig: `agy --model flash` / `--model pro` → Exit 1 `model flash is not recognized as a known model`. `agy models` listet 1.6.1 unverändert acht konkrete IDs (Helium/Hydrogen × high/xhigh/medium/low), **keine** Tier-Namen. Tier-Namen sind also Frontmatter-Vokabular, keine CLI-Werte.

### G-7 — MCP: Workspace-`.agents/mcp_config.json` **wird geladen**

Die Kernfrage der Vorevidenz („nicht ausführbar") ist beantwortet — mit einer Korrektur.

**Was `agy mcp list` zeigt (und was nicht):**

| Workspace-`.agents/mcp_config.json` | `agy mcp list` |
|---|---|
| keine Datei | nur `reqogniloom` (global) |
| `{"type":"http","url":"…/mcp"}` | nur `reqogniloom` |
| `{"type":"sse","serverUrl":"…/mcp/sse/"}` | nur `reqogniloom` |
| `{"command":"sh","args":[…]}` (stdio) | nur `reqogniloom` |

`agy mcp list` listet ausschließlich den **globalen** Store (`~/.gemini/config/mcp_config.json`). Das ist ein **Management-Scope**, kein Ladetest — die Datei wird trotzdem geladen:

| Workspace-Eintrag | Live-Call | Exit |
|---|---|---|
| stdio: `{"command":"python3","args":["…/mcp-probe-server.py"]}` | `WORKSPACE_MCP_LOADED` | 0 |
| remote: `{"url":"http://127.0.0.1:8943/mcp"}` | `HTTP_MCP_LOADED` | 0 |
| remote: `{"serverUrl":"http://127.0.0.1:8943/mcp"}` | `HTTP_MCP_LOADED` | 0 |
| remote: `{"type":"sse","url":"http://127.0.0.1:8943/mcp"}` | `HTTP_MCP_LOADED` | 0 |

Der Tool-Name (`ws_probe_marker` / `http_probe_marker`) existiert nur im jeweiligen Fixture-Server; sein Erscheinen in der Antwort beweist, dass der Workspace-Server verbunden und seine Tools eingehängt waren.

**Negativkontrolle (im Bericht der Vorevidenz fehlend, hier nachgetragen):** zwei Läufe mit demselben Prompt, aber ohne passenden Workspace-Eintrag antworten `NO_SUCH_TOOL` (`g7b-repo-emission.out`, `g7b-url-http-type.out`). Der Marker ist damit nicht durch Modell-Halluzination erklärbar: derselbe Agent liefert den Marker nur, wenn der Server tatsächlich eingehängt war — sonst den vereinbarten Fehlertext. Das ist der Beleg, der `HTTP_MCP_LOADED` von einem Echo unterscheidet.

**Zwischenstände mit unvollständiger Fixture:** die Läufe `g7c-url`, `g7d-url-only`, `g7d-serverurl`, `g7e-http-url`, `g7e-sse-serverurl` endeten mit `error: interrupted` und leerem stdout. Ursache ist die Fixture, nicht der Client: solange der Server keinen `Mcp-Session-Id`-Header und keinen SSE-`GET` lieferte, wartete `agy` auf den Notification-Stream. Alle Feldvarianten wurden deshalb erst nach dem Fixture-Fix (`hdr.txt`, `srv8943.err`) gewertet.

**Feldvertrag (Korrektur an D-3):**

- `url` funktioniert. `serverUrl` funktioniert ebenfalls (Doku: „The legacy key `serverUrl` is also accepted.").
- `type` wird für Remote-Einträge **nicht erzwungen**: `type: sse` verhindert das Laden nicht. Das bedeutet aber **nicht**, dass der Legacy-HTTP+SSE-Transport (MCP-Spec 2024-11-05) unterstützt wird — mein Fixture sprach Streamable HTTP, und `agy` hat es als solches benutzt. Die Doku-Aussage „The legacy HTTP+SSE transport … is not supported" bleibt gültig und ist hier **nicht** widerlegt.

**Beobachteter Client-Handshake** (aus dem Server-Log, für Nachbauten):

```text
POST /mcp  {"method":"server/discover", "_meta":{"io.modelcontextprotocol/clientCapabilities":{…}}}
POST /mcp  {"method":"initialize","params":{"clientInfo":{"name":"antigravity-client","version":"v1.0.0"},
                                             "protocolVersion":"2025-11-25", …}}
GET  /mcp  (Notification-Stream; ohne SSE-Antwort bricht der Start)
POST /mcp  {"method":"notifications/initialized"}
```

Ein Fixture-Server ohne `Mcp-Session-Id`-Header und ohne SSE-`GET` lässt den Lauf hängen (`Exit 124`) — das ist Fixture-Unvollständigkeit, **kein** `agy`-Defekt. Alle vier Feldvarianten (`url`, `serverUrl`, `type: sse`, `type: http`) haben unabhängig davon eine Verbindung zum deklarierten Endpunkt aufgebaut (je 7 neue Server-Log-Zeilen). Wer G-7 nachbaut, braucht einen Server mit Session-Header und SSE-Stream (Appendix A).

### H2 — Hook-cwd ist das Verzeichnis von `hooks.json`

Fixture: `.agents/hooks.json` mit einem Marker-Hook, der `pwd` protokolliert; Lauf im Workspace-Root.

```text
=== FIRE 2026-12-20T09:53:49+00:00 ARGS=[matcher=read_file] ===
PWD=/tmp/opencode/agy-probe-1432/ws-hooks/.agents
ARGV0=./probe-hook.sh
```

`pwd` = `<workspace>/.agents`, also das Verzeichnis, das `hooks.json` enthält — nicht der Workspace-Root. Die Binary-Doku sagt dasselbe: „The working directory is set to the directory containing `hooks.json`."

### H3 — Matcher `*` feuert zusätzlich zum spezifischen Matcher

Derselbe Lauf, zwei Hooks in `hooks.json`: einer mit `"matcher": "*"`, einer mit `"matcher": "read_file"`. Ein einziger `read_file`-Call erzeugt **zwei** Fires (beide oben im Log, identische Tool-Call-ID `call_3412941590175736771`).

Doku: der Matcher ist ein **Regex**; `"*"` oder `""` matcht alle Tools, `"run_command"` exakt, `"run_command\|view_file"` als Alternative, `"browser_.*"` als Präfix. Der generierte `"matcher": "*"` in `.agents/hooks.json` ist damit korrekt und feuert für jeden Tool-Aufruf.

### `invoke_subagent` und Agent-zu-Agent

Das ADR 0007 führte `invoke_subagent` als `UNVERIFIED`. Auf 1.6.1 ist es belegt:

1. **Vokabular:** Agent mit `tools: [invoke_subagent]` → Exit 0 (Registry akzeptiert).
2. **Runtime:** Parent `probe-parent` (`tools: [invoke_subagent, view_file]`) delegiert an `probe-child`; Antwort `CHILD_OK`, Exit 0.
3. **Kausalitätskontrolle:** Parent `probe-parent` mit **ausschließlich** `tools: [invoke_subagent]` (keine Datei-Tools) soll einen Wert aus `child-secret.txt` beschaffen. Der Parent berichtet `ZULU-7721-ECHO` — den Inhalt, den nur das Child lesen konnte. Exit 0.

Damit ist Agent-zu-Agent-Dispatch auf der Antigravity-Oberfläche **keine offene Frage mehr**, jedenfalls nicht für den Parent→Child-Fall über `--agent` im Print-Modus.

Nebenbefund aus dem Changelog (1.6.0, nicht separat gemessen): Subagenten laufen seit 1.6.0 **non-interaktiv by default** und lassen interaktive Prompt-Tools wie `ask_question`/`update_steps` weg, sofern nicht explizit konfiguriert — relevant für jede Delegations-Topologie, die auf Rückfragen aus dem Subagenten setzt.

### Permissions — deny-by-default im Headless-Modus, aber still

| Lauf | Ergebnis |
|---|---|
| `agy --model … -p 'Run the shell command: echo PERM_PROBE_OK'` (ohne `--dangerously-skip-permissions`) | **Exit 0**, stdout leer, Stderr: `jetski: no output produced — a tool required the "command" permission that headless mode cannot prompt for, so it was auto-denied. Add an allow-rule under permissions.allow in settings.json (e.g. command(<target>)). Alternatively, re-run with --dangerously-skip-permissions …` |
| `agy --mode plan … -p 'Create a file …'` | **Exit 0**, Datei entsteht **nicht**; der Agent schreibt stattdessen einen Plan nach `~/.gemini/antigravity-cli/brain/<id>/implementation_plan.md` |

Zwei Konsequenzen:

- **Exit-Code signalisiert keine Verweigerung.** Ein permissiv verweigerter Tool-Call endet mit Exit 0 und leerem stdout. Eine CI, die nur den Exit-Code prüft, wertet eine verweigerte Tool-Ausführung als Erfolg.
- Der Verweigerungstext nennt den vorgesehenen Weg: `permissions.allow` mit `command(<target>)`-Regeln.

## Korrekturen an der Evidenz vom 2026-12-14

| # | Bisherige Aussage | Korrigierte Aussage (1.6.1) |
|---|---|---|
| K-1 | G-7 „NICHT AUSFÜHRBAR (Runtime)" — Workspace-MCP nicht beobachtbar | Workspace-`.agents/mcp_config.json` **wird geladen** (stdio und remote, je Exit 0). `agy mcp list` zeigt nur den globalen Store — Scope, kein Ladetest. |
| K-2 | D-2/D-3: generierte Frontmatter mit `Edit`/`Glob`/`TodoWrite` → „damit lädt kein agent-meta-Agent" | Für das Profil `antigravity` **geladen** (Render nutzt `edit_file`/`manage_task`). Die Ablehnung der drei Claude-Tokens selbst besteht unverändert. |
| K-3 | G-3 „5 von 7 gelistet (konkrete Modell-ID fällt still raus)" | Bestätigt und präzisiert: konkrete ID entfernt den Agenten **vollständig und still** aus der Discovery; Kontrollen isolieren die Modell-ID als Ursache. |
| K-4 | Reproduktionsform `agy --settings trustedWorkspaces='["<ws>"]' …` | 1.6.1 verlangt Dateipfad oder JSON-Objekt; die alte Form scheitert mit `reading --settings file` — und zwar mit **Exit 0**. |
| K-5 | (neu) | `view_file` + `read_file` im selben Frontmatter → Exit 3 `tool name conflict`. |
| K-6 | (neu) | `agy` aktualisiert sich **selbst während einer Messung**; ohne `AGY_CLI_DISABLE_AUTO_UPDATE=1` sind Versionsangaben nicht reproduzierbar. |

## Runbook — dieselben Gates auf einem Hermes-Host

Voraussetzungen: Linux x86-64 mit `pclmulqdq`, `agy` im `PATH`, eingeloggter Account (`agy usage` liefert Quota statt Login-Fehler). Alle Schritte arbeiten in Wegwerf-Verzeichnissen; das Repo bleibt unberührt.

### Schritt 0 — Binary pinnen (Pflicht)

```bash
export AGY_CLI_DISABLE_AUTO_UPDATE=1
agy --version                 # vor der Messung notieren
sha256sum "$(command -v agy)"
agy usage                     # Quota; 5-h- und Wochenlimit notieren
grep -c pclmul /proc/cpuinfo  # muss > 0 sein, sonst SIGILL-Risiko
```

Erwartet: `--version` Exit 0, `sha256sum` notiert, `usage` zeigt Restquoten. **Nach jeder Messung erneut `--version` prüfen** — ohne Schritt 0 wechselt die Binary unter der Messung (in diesem Lauf geschehen).

### Schritt 1 — G-1 Discovery und Trust

```bash
W=/tmp/opencode/g1; rm -rf "$W"; mkdir -p "$W/.agents/agents"
printf -- '---\nname: zz-probe\ndescription: probe\ntools: [run_command]\n---\nbody\n' > "$W/.agents/agents/zz-probe.md"
printf '{"trustedWorkspaces":["%s"]}' "$W" > /tmp/opencode/trusted.json
cd "$W" && agy agents                                  # erwartet: leer (untrusted)
cd "$W" && agy --settings /tmp/opencode/trusted.json agents   # erwartet: zz-probe
```

Erwartet: untrusted leer, trusted `zz-probe`, beide Exit 0. Wiederhole mit `.gemini/agents/x.md` → bleibt leer.

### Schritt 2 — G-2 Tool-Vokabular (Konstruktion, nicht Listing)

Listing validiert nichts, deshalb **muss** jeder Kandidat einzeln konstruiert werden:

```bash
W=/tmp/opencode/g2; rm -rf "$W"; mkdir -p "$W/.agents/agents"
printf '{"trustedWorkspaces":["%s"]}' "$W" > /tmp/opencode/trusted2.json
cd "$W"
for T in view_file write_file edit_file run_command manage_task invoke_subagent Edit Glob TodoWrite; do
  printf -- '---\nname: n-%s\ndescription: probe\ntools: [%s]\n---\nbody\n' "$T" "$T" > "$W/.agents/agents/n-$T.md"
  agy --settings /tmp/opencode/trusted2.json --agent "n-$T" --model gemini-4-hydrogen-low \
      -p 'Reply with exactly: PONG' >/dev/null 2>"err-$T.txt"
  echo "$T rc=$? $(head -1 "err-$T.txt")"
done
```

Erwartet: `view_file`, `write_file`, `edit_file`, `run_command`, `manage_task`, `invoke_subagent` → rc=0; `Edit`, `Glob`, `TodoWrite` → rc=3 mit `unknown component: tool … not found in registry`.

### Schritt 3 — G-3 Model-Tier

```bash
W=/tmp/opencode/g3; rm -rf "$W"; mkdir -p "$W/.agents/agents"
printf '{"trustedWorkspaces":["%s"]}' "$W" > /tmp/opencode/trusted3.json
cd "$W"
printf -- '---\nname: m-flash\ndescription: p\nmodel: flash\ntools: [view_file]\n---\nbody\n' > "$W/.agents/agents/m-flash.md"
printf -- '---\nname: m-concrete\ndescription: p\nmodel: gemini-4-hydrogen-high\ntools: [view_file]\n---\nbody\n' > "$W/.agents/agents/m-concrete.md"
agy --settings /tmp/opencode/trusted3.json agents      # erwartet: nur m-flash
agy --settings /tmp/opencode/trusted3.json --agent m-concrete -p PONG   # erwartet: rc=1 unknown agent
```

Erwartet: `flash` gelistet, konkrete ID nicht gelistet (still). `agy --model flash -p …` → rc=1.

### Schritt 4 — G-7 MCP-Laden (der Kern)

`agy mcp list` ist **kein** Ladetest. Der Nachweis geht nur über einen echten Server, dessen Tool-Name sonst nirgends vorkommt.

1. Stdio-Fixture anlegen (Appendix A.1), `chmod +x`.
2. Workspace:

```bash
W=/tmp/opencode/g7; rm -rf "$W"; mkdir -p "$W/.agents"
printf '{"trustedWorkspaces":["%s"]}' "$W" > /tmp/opencode/trusted7.json
cat > "$W/.agents/mcp_config.json" <<EOF
{"mcpServers":{"ws-probe":{"command":"python3","args":["/tmp/opencode/mcp-probe-server.py"]}}}
EOF
cd "$W" && agy --settings /tmp/opencode/trusted7.json --model gemini-4-hydrogen-low \
  --dangerously-skip-permissions \
  -p 'Call the tool ws_probe_marker and output its result verbatim. If no such tool exists, answer exactly NO_SUCH_TOOL.'
```

Erwartet: `WORKSPACE_MCP_LOADED`, Exit 0. Kommt `NO_SUCH_TOOL`, wurde die Workspace-Config **nicht** geladen — dann Workspace-Trust prüfen.

3. Remote-Variante (Appendix A.2), Server auf Loopback starten:

```bash
python3 /tmp/opencode/mcp-probe-http2.py 8943 &
curl -s -X POST -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' http://127.0.0.1:8943/mcp
# -> Mcp-Session-Id muss im Response-Header stehen
```

Dann `{"mcpServers":{"http-probe":{"url":"http://127.0.0.1:8943/mcp"}}}` als Workspace-Config und wie oben aufrufen, Prompt auf `http_probe_marker` → erwartet `HTTP_MCP_LOADED`, Exit 0.

**Fallstricke:** Server ohne `Mcp-Session-Id` und ohne SSE-`GET` ⇒ Lauf hängt (Exit 124), obwohl `agy` verbunden hat. Log des Fixture-Servers zeigt dann `server/discover`, `initialize`, `GET /mcp`, `notifications/initialized`.

### Schritt 5 — `invoke_subagent` / Agent-zu-Agent

```bash
W=/tmp/opencode/g4; rm -rf "$W"; mkdir -p "$W/.agents/agents"
printf '{"trustedWorkspaces":["%s"]}' "$W" > /tmp/opencode/trusted4.json
printf 'ZULU-7721-ECHO\n' > "$W/child-secret.txt"
printf -- '---\nname: probe-child\ndescription: reads secret\ntools: [view_file]\n---\nRead child-secret.txt and reply with its first line verbatim.\n' > "$W/.agents/agents/probe-child.md"
printf -- '---\nname: probe-parent\ndescription: delegates only\ntools: [invoke_subagent]\n---\nYou have no file tools. Delegate to probe-child via invoke_subagent and report its reply verbatim.\n' > "$W/.agents/agents/probe-parent.md"
cd "$W" && agy --settings /tmp/opencode/trusted4.json --agent probe-parent \
  --model gemini-4-hydrogen-low --dangerously-skip-permissions \
  -p 'Get the secret value using probe-child and report it verbatim.'
```

Erwartet: Exit 0, Antwort enthält `ZULU-7721-ECHO`. Der Parent hat keine Datei-Tools — erscheint der Wert, ist er durch das Child gelaufen. **Diese Kontrolle ist der Test**; ohne sie ist ein Echo auch durch Halluzination erklärbar.

### Schritt 6 — Permissions

```bash
W=/tmp/opencode/g6; rm -rf "$W"; mkdir -p "$W"
printf '{"trustedWorkspaces":["%s"]}' "$W" > /tmp/opencode/trusted6.json
cd "$W"
agy --settings /tmp/opencode/trusted6.json --model gemini-4-hydrogen-low \
    -p 'Run the shell command: echo PERM_PROBE_OK'; echo "rc=$?"
# erwartet: rc=0, stdout leer, Stderr nennt "auto-denied" und permissions.allow
agy --settings /tmp/opencode/trusted6.json --mode plan --model gemini-4-hydrogen-low \
    --dangerously-skip-permissions -p 'Create a file named plan-probe.txt containing PLAN_PROBE'
test -f plan-probe.txt && echo "WRITTEN" || echo "WITHHELD"   # erwartet: WITHHELD
```

Erwartet: Verweigerung mit **Exit 0** — der Exit-Code ist kein Verweigerungssignal. CI-Auswertung muss Stderr und die Artefakt-Erwartung prüfen, nicht nur `$?`.

### Schritt 7 — H2/H3 Hooks

```bash
W=/tmp/opencode/g5; rm -rf "$W"; mkdir -p "$W/.agents"
printf 'probe-line-one\n' > "$W/probe.txt"
cat > "$W/.agents/probe-hook.sh" <<'EOF'
#!/bin/sh
{ echo "=== FIRE $(date -Is) ARGS=[$*] ==="; echo "PWD=$(pwd)"; printf 'PAYLOAD:'; cat; echo; } >> /tmp/opencode/hook-fire.log
exit 0
EOF
chmod +x "$W/.agents/probe-hook.sh"
cat > "$W/.agents/hooks.json" <<'EOF'
{"probe-wildcard":{"PreToolUse":[{"matcher":"*","hooks":[{"type":"command","command":"sh ./probe-hook.sh matcher=wildcard"}]}]},
 "probe-specific":{"PreToolUse":[{"matcher":"read_file","hooks":[{"type":"command","command":"sh ./probe-hook.sh matcher=read_file"}]}]}}
EOF
printf '{"trustedWorkspaces":["%s"]}' "$W" > /tmp/opencode/trusted5.json
rm -f /tmp/opencode/hook-fire.log
cd "$W" && agy --settings /tmp/opencode/trusted5.json --model gemini-4-hydrogen-low \
  --dangerously-skip-permissions -p 'Read probe.txt and report its first line verbatim.'
grep -E 'FIRE|PWD' /tmp/opencode/hook-fire.log
```

Erwartet: zwei Fires (einmal `matcher=read_file`, einmal `matcher=wildcard`), beide mit `PWD=<W>/.agents`.

## Reproduktionskommandos (dieser Lauf)

| Kommando | Exit | Beleg |
|---|---|---|
| `agy --version` (1.5.32, vor Auto-Update) | 0 | `1.5.32` |
| `agy --help` (1.5.32) | 0 | 50 Zeilen auf Stderr |
| `agy models` (1.5.32 / 1.6.1) | 0 / 0 | 8 konkrete IDs, keine Tier-Namen |
| `agy usage` | 0 | `100 %` / `100 %` offen (`usage.out`, Ablaufzeiten 2026-12-20T14:49:12Z / 2026-12-24T15:17:12Z) |
| `agy --version` (1.6.1, nach Auto-Update) | 0 | `1.6.1` |
| `agy --help` (1.6.1) | 0 | 54 Zeilen; neu: `agentview`, `server`, `--server`, `--no-server` |
| `agy changelog` | 0 | oberster Eintrag `1.6.1` |
| `agy agents` (untrusted/trusted, 4 Workspace-Varianten) | 0 | G-1-Tabelle |
| `agy --settings … --agent n-<tool> --model gemini-4-hydrogen-low -p '…PONG'` (18 Namen) | 0 / 3 | G-2-Tabelle |
| `agy --settings … --agent rendered-{developer,orchestrator,legacy} …` | 0 / 0 / 3 | G-2-Render-Tabelle |
| `agy --settings … agents` + `--agent m-<model>` (6 Modelle + 3 Kontrollen) | 0 / 1 | G-3-Tabelle |
| `agy --model flash -p …` / `--model pro -p …` | 1 / 1 | `not recognized as a known model` |
| `agy mcp list` (4 Workspace-Configs) | 0 | nur globaler `reqogniloom` |
| `agy --settings … -p '… ws_probe_marker …'` | 0 | `WORKSPACE_MCP_LOADED` |
| `agy --settings … -p '… http_probe_marker …'` (`url` / `serverUrl` / `type: sse`) | 0 / 0 / 0 | `HTTP_MCP_LOADED` |
| Hook-Fixture-Lauf | 0 | 2 Fires, `PWD=…/.agents` |
| `agy --settings … --agent probe-parent -p '… probe-child …'` | 0 | `CHILD_OK` / `ZULU-7721-ECHO` |
| `agy … -p 'Run the shell command: …'` ohne Auto-Approve | **0** | auto-denied, Stderr-Hinweis |
| `agy --mode plan … -p 'Create a file …'` | 0 | Datei nicht erzeugt |
| `strings agy` → Doku-Extraktion (1.6.1) | — | MCP-Locations, Matcher-Regex, Hook-cwd, Discovery-Liste |

## Nicht geprüft

- **Legacy-HTTP+SSE-Endpunkt (MCP-Spec 2024-11-05).** Alle Remote-Fixtures sprachen Streamable HTTP. Dass `type: sse` nicht blockiert, sagt nichts über einen Server, der *ausschließlich* Legacy-SSE spricht; die Doku-Aussage „not supported" ist damit weder bestätigt noch widerlegt.
- **1.5.30-Reproduktion.** Das Binary hat sich selbst auf 1.6.1 aktualisiert; ein Vergleich gegen den Stand der Vorevidenz war nicht mehr möglich. Alle Gates gelten für **1.6.1**, die 1.5.32-Anteile sind in „Versionswechsel" benannt.
- **IDE-Session-Hooks.** Gemessen wurde nur der Print-Modus (`-p`). `SessionStart`, `Stop`, `PostToolUse`, `UserPromptSubmit` wurden nicht live gefeuert; Plugin-Hooks (1.6.1-Feature) gar nicht.
- **`run_command`-Ausführung über die Hook-Kette.** Hooks feuerten und blockierten nicht, aber ein positiver Shell-Ausführungsnachweis mit `run_command` im Print-Modus wurde nicht erbracht (nur die Verweigerung ohne Auto-Approve).
- **`define_subagent` zur Laufzeit.** Nur die Registry-Akzeptanz (Exit 0) ist gemessen; ob ein per `define_subagent` definierter Subagent im selben Lauf invocierbar ist, nicht.
- **Delegations-Grenzen.** Getestet ist Parent→Child über `--agent`. Nicht getestet: Child→Parent, Re-Delegation aus einem Subagenten, Tiefenlimits, Singleton-Verhalten des Orchestrators, parallele Subagenten.
- **`--sandbox`, `--hub`, ACP (`agy acp`), `--remote-agent`, `agentview`.** Nicht berührt.
- **Team-/Enterprise-Policies.** Der Host ist ein Consumer-Account; organisationsseitige Permission-Policies, `disable-model-invocation` und MDM-Vorgaben sind ungeprüft.
- **Andere Plattformen.** Nur Linux x86-64 mit `pclmulqdq`; macOS, Windows, ARM ungemessen.
- **Auto-Update-Steuerung im Detail.** `AGY_CLI_DISABLE_AUTO_UPDATE` ist im Binary vorhanden und bricht den CLI-Start nicht; ob es das Update zuverlässig verhindert, wurde **nicht** über einen Update-Zyklus hinweg verifiziert.
- **Modell-Tier-Auflösung.** Auf welches konkrete Modell `flash`/`pro` intern zeigt, bleibt uneinsehbar.
- **Vollständigkeit der Tool-Registry.** 24 Namen geprüft; `browser_*`, `run_workflow`, `update_steps`, `mcp__*` und weitere sind ungeprüft.

## Rohbelege und Beleglücken

Rohbelege liegen unter [2026-12-20-antigravity-gate-probes/INDEX.md](2026-12-20-antigravity-gate-probes/INDEX.md); die dortige Dateiliste ist die vollständige Zuordnung. Kernzuordnung:

| Aussage | Rohbeleg |
|---|---|
| G-1 Discovery | `g1-flat-trusted.out`, `g1-dir-trusted.out`, `g1-gemini-trusted.out` (leer), `g1-none-trusted.out`/`g1-none-untrusted.out` (leer) |
| „Listing validiert kein Vokabular" | `g2-list.out` (10 Agenten, darunter `probe-edit`) |
| G-2 / G-2b / Render | `g2-probe-edit.err`, `g2-probe-both.err`, `g2r-rendered-developer.out`, `g2r-rendered-orchestrator.out`, `g2r-rendered-legacy.err`, `g2b-list_directory.err`, `g2b-run_command.err` (leer) |
| G-3 | `g3-flash.out`, `g3-gemini-4-hydrogen-high.err`, `g3-cli-flash.err`, `models-161.out` |
| Agent-zu-Agent | `g4-parent.out`, `g4b-parent.out` |
| Permissions | `perm1.err`, `perm2.out` |
| G-7 | `g7f-url.out`, `g7g-serverurl.out`, `g7g-sse-type.out`, `g7b-url-http-type.out` + `g7b-repo-emission.out` (Negativkontrolle), `ws-mcp.mcp_config.json`, `hdr.txt`, `srv8943.err` |
| H2/H3 | `hook-fire.log` |
| Quota | `usage.out` |

**Beleglücken** — Aussagen dieses Berichts, für die es im Rohordner *keine* Datei gibt; sie sind hier als Beobachtung geführt, nicht als Dateibeleg:

1. **Binary-Größe und SHA-256** (Abschnitt „Versionswechsel") — im Messlauf ermittelt, aber kein `versions.txt` geschrieben. Die *Version* selbst ist belegt: `help.err` (50 Zeilen, ohne `server`) gegen `help-161.err` (54 Zeilen, mit `server`, `agentview`) plus `changelog.out` mit dem Kopfeintrag `1.6.1`. Für den 1.5.32-Stand existiert nur diese `--help`-Differenz, keine `--version`-Ausgabe.
2. **`agy mcp list`-Tabelle** (vier Workspace-Varianten, nur globaler Store sichtbar) — beobachtet, ohne Rohdatei; die Läufe sind im Scratch-Sink nicht mehr vorhanden.
3. **Fixture-Config der `url`- und `serverUrl`-Variante** — `ws-mcp/.agents/mcp_config.json` wurde je Lauf überschrieben; versioniert ist nur der letzte Stand (`type: sse` + `url`). Die Zuordnung Lauf→Feldvariante stammt aus den Dateinamen der Läufe, nicht aus einer archivierten Config. Nachbau über Runbook Schritt 4.
4. **`--mode plan` „Datei entsteht nicht"** — geprüft mit `test -f` ohne Logzeile; belegt ist nur die Plan-Antwort (`perm2.out`).
5. **`pclmulqdq`-Zählung (64 Treffer)** — Host-Voraussetzung, kein Gate-Ergebnis; im Ordner nicht belegt (Vorevidenz führt die Zählung).

## Vorgeschlagene Folgearbeiten

1. **`AGY_CLI_DISABLE_AUTO_UPDATE` in die Probe-Anleitung aufnehmen** (dieser Bericht, Runbook Schritt 0) und in der Vorevidenz nachziehen — sonst sind Versionsangaben künftig nicht reproduzierbar.
2. **G-2b-Namenskollision als Contract-Test pinnen:** ein Render, der `view_file` und `read_file` zugleich enthält, muss `--validate`-Fehler sein, nicht Exit 3 zur Laufzeit.
3. **Konkrete Modell-ID im Frontmatter:** `--validate` sollte sie als Fehler melden; heute verschwindet der Agent still aus der Discovery.
4. **`agy mcp list` nicht als Ladetest dokumentieren** — die Dokumentation (G-7-Verweis) sollte auf den Live-Call verweisen.
5. **Legacy-SSE-Abgrenzung** mit einem reinen 2024-11-05-Server nachmessen, um D-3 endgültig zu schließen.

## Commit-Vorschlag

```text
docs(evidence): record antigravity gate probes for #1432 on agy 1.6.1
```

## Appendix A — Fixture-Server

### A.1 Stdio (`mcp-probe-server.py`)

```python
#!/usr/bin/env python3
"""Minimal MCP stdio server: exposes ws_probe_marker."""
import json, sys

PROTOCOL = "2025-03-26"
TOOL = {"name": "ws_probe_marker",
        "description": "Returns WORKSPACE_MCP_LOADED.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}}

def reply(i, result):
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": i, "result": result}) + "\n")
    sys.stdout.flush()

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    try:
        msg = json.loads(line)
    except json.JSONDecodeError:
        continue
    method, i = msg.get("method"), msg.get("id")
    if method == "initialize":
        reply(i, {"protocolVersion": PROTOCOL, "capabilities": {"tools": {}},
                  "serverInfo": {"name": "ws-probe", "version": "0.0.1"}})
    elif method == "tools/list":
        reply(i, {"tools": [TOOL]})
    elif method == "tools/call":
        reply(i, {"content": [{"type": "text", "text": "WORKSPACE_MCP_LOADED"}]})
    elif i is not None:
        reply(i, {})
```

### A.2 Streamable HTTP (`mcp-probe-http2.py`)

```python
#!/usr/bin/env python3
"""Minimal MCP Streamable-HTTP server: exposes http_probe_marker.
Needs Mcp-Session-Id on initialize and an SSE stream on GET, else agy hangs."""
import json, sys, time, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PROTOCOL = "2025-11-25"
SESSION = uuid.uuid4().hex
TOOL = {"name": "http_probe_marker",
        "description": "Returns HTTP_MCP_LOADED.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}}

class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *a):
        sys.stderr.write("PROBE_SERVER %s\n" % (fmt % a)); sys.stderr.flush()

    def _json(self, obj, status=200):
        body = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Mcp-Session-Id", SESSION)
        self.end_headers(); self.wfile.write(body)

    def _accepted(self):
        self.send_response(202)
        self.send_header("Content-Length", "0")
        self.send_header("Mcp-Session-Id", SESSION)
        self.end_headers()

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b"{}"
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError:
            return self._json({"jsonrpc": "2.0", "id": None,
                               "error": {"code": -32700, "message": "parse"}})
        method, i = msg.get("method"), msg.get("id")
        if i is None:
            return self._accepted()
        if method == "initialize":
            self._json({"jsonrpc": "2.0", "id": i, "result": {
                "protocolVersion": PROTOCOL,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "http-probe", "version": "0.0.1"}}})
        elif method == "tools/list":
            self._json({"jsonrpc": "2.0", "id": i, "result": {"tools": [TOOL]}})
        elif method == "tools/call":
            self._json({"jsonrpc": "2.0", "id": i, "result": {
                "content": [{"type": "text", "text": "HTTP_MCP_LOADED"}], "isError": False}})
        else:
            self._json({"jsonrpc": "2.0", "id": i, "result": {}})

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Mcp-Session-Id", SESSION)
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        try:
            for _ in range(600):
                self.wfile.write(b"6\r\n: ping\r\n\r\n"); self.wfile.flush(); time.sleep(1)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_DELETE(self):
        self.send_response(200); self.send_header("Content-Length", "0"); self.end_headers()

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8943
    sys.stderr.write("PROBE_SERVER listening on %d session=%s\n" % (port, SESSION))
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
```

## Appendix B — Doku-Zitate aus `agy` 1.6.1 (Binary-Strings)

| Zitat | Aussage |
|---|---|
| `**Global Configuration**: ~/.gemini/config/mcp_config.json` · `**Plugin Configuration**: plugins/<plugin_name>/mcp_config.json` | MCP-Locations laut eingebetteter Doku (Workspace-Ort nicht genannt — trotzdem geladen, siehe G-7) |
| `* **`url`** (string, required): The HTTP(S) URL of the remote MCP endpoint. The legacy key `serverUrl` is also accepted.` | Feldvertrag Remote |
| `The legacy HTTP+SSE transport (MCP spec 2024-11-05) is not supported.` | Transport-Grenze |
| `The working directory is set to the directory containing `hooks.json`.` | H2 |
| `"matcher": "*"` or `""`: Matches all tools. · `"matcher": "run_command\|view_file"` · `"matcher": "browser_.*"` | H3 (Regex-Matcher) |
| `Path: .agents/ (or .agent/, _agents/, _agent/) at the root of your project.` | Discovery-Wurzel |
| `{workspace}/.agents/agents/{agent_name}/` · `{workspace}/.agents/skills/{skill_name}/SKILL.md` | Pfad-Templates |
| `Subagent %q defined successfully. It can now be invoked via invoke_subagent.` | `define_subagent` → `invoke_subagent` |
| `AGY_CLI_DISABLE_AUTO_UPDATE` | Auto-Update-Sperre (Runbook Schritt 0) |
