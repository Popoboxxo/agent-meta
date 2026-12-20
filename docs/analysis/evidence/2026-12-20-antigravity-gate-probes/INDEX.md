# Rohbelege — Antigravity-Gate-Proben (#1432), 2026-12-20

**Zweck:** versionierte Rohbelege zur Messung der Antigravity-Oberfläche (`agy` 1.5.32 → 1.6.1, Selbst-Update während des Laufs) vom 2026-12-20. Der Auswertungsbericht ist [`../2026-12-20-antigravity-gate-probes.md`](../2026-12-20-antigravity-gate-probes.md).
**Scope:** 33 Dateien des Messlaufs (plus diese `INDEX.md`) — genau die Dateien, die eine Aussage der Gate-Matrix tragen. Rohbelege zu Aussagen, für die es keine Datei gibt, sind im Bericht als Beleglücke benannt.
**Herkunft:** Messlauf unter dem nicht versionierten Scratch-Sink `/tmp/opencode/agy-probe-1432/`; hierher kopiert, Dateinamen unverändert. Ausnahme: `ws-mcp.mcp_config.json` ist die Fixture-Config `ws-mcp/.agents/mcp_config.json` (Pfad im Namen kenntlich gemacht).
**Stand:** 2026-12-20 · Rahmen: `agy` 1.6.1 (hat sich während des Laufs selbst aktualisiert), Host `hermes` (Ubuntu 26.04.1, x86-64, `pclmulqdq`), Basis-Commit `c10d8ffa`.

**Hinweis zu leeren Dateien:** `g1-none-trusted.out`, `g1-none-untrusted.out`, `g1-gemini-trusted.out` und `g2b-run_command.err` sind absichtlich 0 Byte — das ist der Originalzustand (leeres `agy agents`-Listing bzw. fehlerfreier Lauf). Leer **ist** hier der Beleg.
**Hinweis zu Kürzungen:** genau eine Datei ist gekürzt: `srv8943.err` — Zeilen 1–26 von 70, also eine vollständige Client-Session; Zeilen 27–70 sind zwei Wiederholungen derselben Sequenz. Alle übrigen Dateien sind vollständig (auch `hook-fire.log` mit 8 Zeilen).
**Hinweis zu Pfaden und Kennungen in den Logs:** Die Zeilen tragen ihre absoluten Pfade aus dem Messlauf (`/tmp/opencode/agy-probe-1432/…`, `~/.gemini/antigravity-cli/brain/<id>`) unverändert; diese Verzeichnisse existieren nicht mehr. Enthalten sind außerdem Conversation-/`Mcp-Session-Id`-Kennungen der Wegwerf-Fixtures (`hdr.txt`, `hook-fire.log`, `srv8943.err`). Das sind keine Credentials: die Fixture-Server sind beendet, die Kennungen sind Zufallswerte ohne Gültigkeit. Tokens, Passwörter oder Account-IDs enthält der Ordner nicht.

## Dateiliste

| Datei | Beleg für |
|---|---|
| `g1-none-untrusted.out` | G-1: ohne Trust bleibt das Listing leer (Exit 0) |
| `g1-none-trusted.out` | G-1: Trust ohne Agenten-Dateien bleibt leer |
| `g1-flat-trusted.out` / `.meta` | G-1: `.agents/agents/zz-probe.md` → `zz-probe`, `RC=0` |
| `g1-dir-trusted.out` | G-1: Verzeichnisform `.agents/agents/yy-probe/agent.md` → `yy-probe` |
| `g1-gemini-trusted.out` | G-1: `.gemini/agents/*.md` wird **nicht** gelistet (leer) |
| `g2-list.out` | G-1-Nebenbefund: 10 Agenten gelistet, darunter `probe-edit`/`probe-glob`/`probe-todowrite` — Listing validiert kein Vokabular |
| `g2-probe-edit.err` | G-2: `Edit` → Exit 3, `unknown component … not found in registry` |
| `g2-probe-both.err` | G-2b: `view_file` + `read_file` → Exit 3, `tool name conflict … "read_file"` |
| `g2r-rendered-developer.out` | G-2: gerenderter `developer` (Profil `antigravity`) lädt → `PONG` |
| `g2r-rendered-orchestrator.out` | G-2: gerenderter `orchestrator` lädt → `PONG` |
| `g2r-rendered-legacy.err` | G-2: Alt-Render (`Edit`/`Glob`/`TodoWrite`) → Exit 3 |
| `g2b-list_directory.err` | G-2: `list_directory` existiert in der agy-Registry nicht (Exit 3) |
| `g2b-run_command.err` | G-2: `run_command` → kein Fehler (0 Byte) |
| `g2b-invoke_subagent.out` | `invoke_subagent` im Vokabular akzeptiert → `PONG` |
| `g3-flash.out` | G-3: `model: flash` → Antwort `TADA` |
| `g3-gemini-4-hydrogen-high.err` | G-3: konkrete Modell-ID → Agent **nicht** gelistet, `unknown agent` |
| `g3-cli-flash.err` | G-3: `--model flash` auf der CLI → Exit 1, `not recognized as a known model` |
| `models-161.out` | G-3: `agy models` listet 8 konkrete IDs, **keine** Tier-Namen |
| `g4-parent.out` | Agent-zu-Agent: Parent delegiert, Antwort `CHILD_OK` |
| `g4b-parent.out` | Agent-zu-Agent-Kausalitätskontrolle: Parent ohne Datei-Tools berichtet `ZULU-7721-ECHO` |
| `perm1.err` | Permissions: headless auto-denied, **Exit 0**, Verweistext auf `permissions.allow` |
| `perm2.out` | Permissions `--mode plan`: Agent schreibt einen Plan statt der Datei |
| `g7f-url.out` | **G-7 Kernbeleg:** Remote-Eintrag mit `url` → `HTTP_MCP_LOADED` |
| `g7g-serverurl.out` | G-7: Remote-Eintrag mit Legacy-Key `serverUrl` → `HTTP_MCP_LOADED` |
| `g7g-sse-type.out` | G-7: `type: sse` blockiert das Laden nicht → `HTTP_MCP_LOADED` |
| `g7b-url-http-type.out`, `g7b-repo-emission.out` | G-7 **Negativkontrolle:** ohne passenden Workspace-Eintrag antwortet der Agent `NO_SUCH_TOOL` — der Marker ist nicht halluzinierbar |
| `ws-mcp.mcp_config.json` | G-7 Fixture-Config der letzten Variante (`type: sse` + `url`) |
| `hdr.txt` | G-7 Fixture-Antwortkopf: `Mcp-Session-Id` vorhanden (Bedingung für erfolgreichen Start) |
| `srv8943.err` | G-7 beobachteter Client-Handshake (`server/discover`, `initialize`, SSE-`GET`, `tools/call`) |
| `hook-fire.log` | H2/H3: zwei Fires für **einen** `read_file`-Call, `PWD=<ws>/.agents`, Matcher `read_file` + `wildcard` |
| `usage.out` | Quota-Stand des Laufs (`100 %` / `100 %`, Ablaufzeitpunkte) |

## Nicht kopiert (bewusst)

- `agy-strings.txt` (Binary-Strings-Dump, ~512 000 Zeilen, 10 MB-Klasse) — die zitierten Doku-Sätze im Bericht stammen daraus; der Dump selbst ist reproduzierbar (`strings "$(command -v agy)" > agy-strings.txt`).
- `changelog.out` (mehrseitiger Changelog) — zitiert wird nur der oberste Eintrag `1.6.1`.
- `help.err` / `help-161.err` (50 bzw. 54 Zeilen) — zitiert wird nur die Differenz: 1.6.1 ergänzt die Subcommands `agentview`, `server`, `--server`, `--no-server`.
- `srv8942.*`, `http-server.*`, die `g7c-*`/`g7d-*`/`g7e-*`-Läufe (Zwischenstände mit unvollständiger Fixture, alle `error: interrupted`) sowie die 18 Einzeldateien `g2b-<tool>.*` — im Bericht zusammengefasst.
