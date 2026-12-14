# Runtime-Evidenz — Antigravity-Gates (#860 / #1432)

> Status: ABGESCHLOSSEN

- **Messung:** 2026-12-14 (13:14–13:27 UTC, Hostzeit), ein Host, ein Binary-Stand.
- **Bezug:** Issue #860 (Antigravity-Runtime-Probe, vorher „SIGILL-Blocker"), #1432 (Oberflächen-Gates).
- **Umgebung:** `agy` 1.5.30 (`/home/hermes/.local/bin/agy`, 344 859 624 B, SHA-256 `54665b3d…ad9c78`) auf `perfsandbox`, Ubuntu 26.04.1 LTS, Linux 7.0.0-48-generic x86-64; CPU mit `pclmulqdq` (64 Treffer in `/proc/cpuinfo`).
- **Basis-Commit:** `0ebd2fd` (Branch `main`, Checkout `/home/hermes/repos/agent-meta`).
- **Rohbelege:** [2026-12-14-antigravity-logs/INDEX.md](2026-12-14-antigravity-logs/INDEX.md) — 29 von 87 Dateien des Messlaufs, Dateinamen unverändert. Der Messlauf selbst lag im nicht versionierten Scratch-Sink; alle Verweise hier zeigen auf den Ordner im Repo.
- **Methode:** read-only gegen das Repo (kein Branch, kein Commit, keine Code-Änderung). Messworkspaces waren Wegwerf-Kopien des generierten Outputs; die Live-Läufe kosteten echte Quota (94 %/98 % Rest danach).

## Zweck

Der Eintrag „Antigravity" stand seit dem 2026-09-30-Audit unter dem Blocker `agy --help` → `SIGILL` (Exit 132) — eine Aussage über den Host, nicht über die Oberfläche. Am 2026-12-14 war derselbe Aufruf auf einem Host mit `pclmulqdq` erfolgreich (Exit 0). Damit war der Blocker weg und die eigentliche Frage offen: **stimmt der generierte `.agents/`-Output (Agenten-Discovery, Tool-Namen, Modell-Feld, MCP-Config, Hooks) mit dem, was `agy 1.5.30` tatsächlich lädt?**

Dieser Bericht beantwortet das gate-weise, mit Rohbelegen und ohne die Lücke zu verschweigen, die zwischen „Datei wird gelistet" und „Datei ist invocierbar" liegt.

## Messmatrix

| Gate | Ergebnis | Belegdatei im Log-Ordner | Kernzitat |
|---|---|---|---|
| Prerequisite §1.1/§1.2 (SIGILL-Repro) | **NICHT REPRODUZIERBAR** (Blocker entfällt) | [01-cpuinfo-pclmul-count.txt](2026-12-14-antigravity-logs/01-cpuinfo-pclmul-count.txt), [03b-agy-help.meta.txt](2026-12-14-antigravity-logs/03b-agy-help.meta.txt) | `64` / `EXIT=0` — kein Exit 132 |
| **G-1** Discovery-Verzeichnis | **PASS** | [24-agy-agents-flatfile.out.txt](2026-12-14-antigravity-logs/24-agy-agents-flatfile.out.txt), [25-agy-agents-dirform.out.txt](2026-12-14-antigravity-logs/25-agy-agents-dirform.out.txt), [23-agy-agents-legacy-gemini-dir.out.txt](2026-12-14-antigravity-logs/23-agy-agents-legacy-gemini-dir.out.txt), [20-agy-agents-ws.out.txt](2026-12-14-antigravity-logs/20-agy-agents-ws.out.txt) | `zz-probe` / `yy-probe` / leer / leer — flache Datei **und** `<name>/agent.md` werden gelistet, `.gemini/agents/*.md` nicht, und nur in einem trusted Workspace |
| **G-2** Tool-Vokabular | **TEILWEISE** | [55-agy-live-agent.err.txt](2026-12-14-antigravity-logs/55-agy-live-agent.err.txt), [56-agent-vocab.summary.txt](2026-12-14-antigravity-logs/56-agent-vocab.summary.txt) | `unknown component: tool "Edit" not found in registry` (Exit 3) vs. `=== probe-mapped EXIT=0 ===` |
| **G-3** Model-Tier | **TEILWEISE** | [26-agy-agents-matrix.out.txt](2026-12-14-antigravity-logs/26-agy-agents-matrix.out.txt), [27-agy-agents-confirm.out.txt](2026-12-14-antigravity-logs/27-agy-agents-confirm.out.txt), [50-agy-live.err.txt](2026-12-14-antigravity-logs/50-agy-live.err.txt), [57-model-tier.summary.txt](2026-12-14-antigravity-logs/57-model-tier.summary.txt) | `5` von 7 gelistet (konkrete Modell-ID fällt still raus); `model flash is not recognized as a known model` (Exit 1); `=== m-flash EXIT=0 ===` mit Antwort `TADA` |
| **G-7** MCP-Config | **NICHT AUSFÜHRBAR** (Runtime) | [12-agy-mcp-list.out.txt](2026-12-14-antigravity-logs/12-agy-mcp-list.out.txt), [22-agy-mcp-list-ws.out.txt](2026-12-14-antigravity-logs/22-agy-mcp-list-ws.out.txt), [34-static-legacy-serverurl.txt](2026-12-14-antigravity-logs/34-static-legacy-serverurl.txt), [35-static-mcp-config-location.txt](2026-12-14-antigravity-logs/35-static-mcp-config-location.txt) | `reqogniloom  http  enabled  http://…/mcp/sse/` (nur der globale Store); Doku: `The legacy key serverUrl is also accepted.` und `The legacy HTTP+SSE transport … is not supported.` |
| **H2** Hook-cwd | **PASS** | [hook-fire-1.log](2026-12-14-antigravity-logs/hook-fire-1.log), [51-agy-live.log](2026-12-14-antigravity-logs/51-agy-live.log), [30-static-hooks-doc.txt](2026-12-14-antigravity-logs/30-static-hooks-doc.txt) | `PWD=…/ws/proj/.agents`; Doku: `The working directory is set to the directory containing hooks.json.` |
| **H3** Matcher `*` | **PASS** | [hook-fire.log](2026-12-14-antigravity-logs/hook-fire.log) | zwei Fires für denselben `read_file`-Call: `ARGS=[matcher=read_file]` **und** `ARGS=[matcher=wildcard]` |

**G-1-Nebenbefund:** Der generierte `AGENTS.md`-Bootstrap-Block verweist weiter auf `.gemini/agents/`, das per G-1 nachweislich kein Discovery-Pfad ist — die Antigravity-Oberfläche schreibt also Anweisungen, die auf der eigenen Oberfläche ins Leere zeigen (belegt durch das Listing `23-…out.txt` = leer).

## Deviatoren

### D-1 — Adapter wirft bei **jedem** Hook `command not found` — Stderr-Rauschen, **kein** Funktionsausfall (H2-Nebenbefund)

- **Anker:** `hooks/1-generic/antigravity-json-adapter.sh:179-181` — die Backticks stehen in einem Python-**Kommentar**, der seinerseits in einem doppelt gequoteten `python3 -c "…"`-Block (Zeilen 125–191) liegt. Die Shell führt Backticks in `"…"` als Command-Substitution aus; `agy` protokolliert die schließende Zeile des Blocks.
- **Beobachtung:** `./hooks/antigravity-json-adapter.sh: line 191: continuationActive: command not found` / `…: line 191: stop_hook_active: command not found` — 7× innerhalb eines Laufs, bei jedem `PreToolUse`. Nachgemessen bei `0ebd2fd`: genau diese zwei Zeilen auf **Stderr**, **Exit 0**, und der Ziel-Hook erhält `"stop_hook_active": true` — das Mapping funktioniert.
- **Wirkung (nachgemessen 2026-12-14, Basis-Commit `0ebd2fd`):** Zwei `command not found`-Zeilen auf **Stderr** bei jedem `PreToolUse` (`continuationActive`, `stop_hook_active`); der Adapter endet mit **Exit 0** und das Mapping `continuationActive` → `stop_hook_active` (Issue #1535) **wirkt** — der Ziel-Hook erhält `"stop_hook_active": true`. Ursache: die Backticks stehen in **Python-Kommentaren** innerhalb des doppelt gequoteten `-c`-Strings, nicht in ausführbarem Code; Bash expandiert sie, die Substitution läuft leer, Python kompiliert unverändert weiter (der Kommentartext wird dabei verstümmelt). Restrisiko (**unbeobachtet**): der PATH-Lookup ist **unkontrolliert** — löst ein gleichnamiger Name auf, schreibt Fremd-Output in den `-c`-Quelltext; mehrzeiliger Output würde einen `-c`-Kompilierfehler auslösen und damit den Exit-3-Zweig des Adapters (`:194-199`) erreichen. Beides wurde nicht gemessen. Beleg der Gleichheit: Repo-Datei und `.agents/hooks/antigravity-json-adapter.sh` sind bei `0ebd2fd` byte-identisch (`cmp`).

> **Korrektur 2026-12-14:** Die frühere Wirkungs-Aussage („das Mapping wird nie wirksam, der Ziel-Hook sieht das Feld nicht") war falsch. Nachmessung bei `0ebd2fd`: Exit 0, der Ziel-Hook erhält `"stop_hook_active": true`; die Backticks liegen in Python-Kommentaren, nicht in ausführbarem Code. Es bleibt Stderr-Rauschen plus unkontrollierter PATH-Lookup, kein Funktionsausfall.

- **Repro:** `agy --model gemini-4-hydrogen-low --output-format json --dangerously-skip-permissions -p '<tool probe>'` in einem Workspace mit `.agents/hooks.json` → **Exit 0** (der Lauf überlebt; der Adapter liefert trotz des Stderr-Rauschens ein gültiges Ergebnis). Der Exit-Code des Adapters selbst steht nicht im Messlauf-Log — die Nachmessung vom 2026-12-14 bei `0ebd2fd` ergab Exit 0 mit wirksamem Mapping (siehe Korrektur oben).

### D-2 — Tool-Vokabular: Claude-Namen erreichen die AGY-Registry

- **Anker:** `config/ai-providers.yaml:348-349` (die Antigravity-`tool-name-map` mappt ausschließlich `Bash: run_command`) zusammen mit `config/provider-tools.yaml:39-54` (die Gemini-Whitelist ist in Template-Vokabular geschrieben, `Edit`/`Glob`/`TodoWrite` stehen dort als gültig). Ergebnis im generierten `developer.md`: `tools: [run_command, view_file, replace_file_content, Edit, Glob, grep_search, TodoWrite]`.
- **Beobachtung:** Die Registry akzeptiert `run_command`, `view_file`, `replace_file_content`, `grep_search`, `read_file` (Agent-Konstruktion Exit 0, `read_file`-Invocation Exit 0); `Edit`, `Glob`, `TodoWrite` sind harte Fehler (Exit 3), kein Hänger. Betroffen sind alle Rollen, die diese drei Namen tragen — u. a. `developer` und `orchestrator`.
- **Repro:** `agy --agent developer --model gemini-4-hydrogen-low -p '<read AGENTS.md>'` → **Exit 3**; `agy --agent probe-edit -p 'PONG'` → **Exit 3**; `agy --agent probe-readfile -p 'PONG'` → **Exit 0**.
- **Feldnamen-Quelle:** `hooks/1-generic/antigravity-json-adapter.sh:144-153` führt die im Feld beobachteten AGY-Namen (`run_command`, `write_to_file`, `replace_file_content`, `read_file`, `view_file`, `list_dir`, `manage_task`) — genau die Namen, die in der `tool-name-map` fehlen.

### D-3 — MCP-Contract: `type: sse` + `serverUrl` passt nicht zum 1.5.30-Binary

- **Anker:** `scripts/lib/mcp_provider_config.py:470-472` (Remote-SSE schreibt `serverUrl` für die Antigravity-Format) und `:463-466` (generisches `type` aus dem Transport, hier `sse`), begründet in `:423-424` („remote URL uses the documented `serverUrl` key (`url`/`httpUrl` are unsupported)").
- **Gegenlage (Binary-Doku 1.5.30, [34-…txt](2026-12-14-antigravity-logs/34-static-legacy-serverurl.txt)):** `url` ist der erforderliche Key, `serverUrl` nur „legacy … also accepted", und der Legacy-HTTP+SSE-Transport (MCP-Spec 2024-11-05) wird **nicht** unterstützt — der Generator folgt also der älteren Doku-Fassung, die im Binary nicht mehr gilt.
- **Ortslage ([35-…txt](2026-12-14-antigravity-logs/35-static-mcp-config-location.txt)):** MCP-Config existiert global (`~/.gemini/config/mcp_config.json`) und pro Plugin — ein Workspace-Ort `.agents/mcp_config.json` ist nicht dokumentiert und war nicht beobachtbar.
- **Repro:** `agy mcp list` im Workspace → **Exit 0**, nur der globale Server gelistet; `agy --settings trustedWorkspaces='["<ws>"]' mcp list` → **Exit 0**, unverändert. Plugin-MCP-Reload blockiert mit `Not reloading plugin MCP servers: cannot get the signed-in user: … You are not logged into Antigravity.` (Lauf-Exit 0).

## Reproduktionskommandos

Alle Zeilen so, wie sie im Messlauf ausgeführt wurden; Exit-Codes aus den `*.meta.txt`-Belegen.

| Kommando | Exit | Beleg |
|---|---|---|
| `grep -c pclmul /proc/cpuinfo` | 0 (`64`) | `01-cpuinfo-pclmul-count.txt` |
| `agy --version` | 0 (`1.5.25`, alter Stand) | `02-agy-version.txt` |
| `agy --help` | 0 | `03b-agy-help.meta.txt` |
| `agy models` | 0 | `11-agy-models.out.txt` |
| `agy mcp list` | 0 | `12-agy-mcp-list.out.txt` |
| `agy agents` (im Messverzeichnis) | 0 (leer) | Quelle nicht in den Rohsatz übernommen |
| `agy agents` (Workspace, untrusted) | 0 (leer) | `20-agy-agents-ws.meta.txt` |
| `agy --settings trustedWorkspaces='["<ws>"]' agents` | 0 (`developer`, `orchestrator`) | Quelle `21-*` fehlt im Rohsatz (siehe „Nicht geprüft"); Kommandoform belegt in `22-agy-mcp-list-ws.meta.txt` |
| dito, Workspace mit nur `.gemini/agents/*.md` | 0 (leer) | `23-agy-agents-legacy-gemini-dir.out.txt` |
| dito, Workspace mit `.agents/agents/zz-probe.md` | 0 (`zz-probe`) | `24-agy-agents-flatfile.out.txt` |
| dito, Workspace mit `.agents/agents/yy-probe/agent.md` | 0 (`yy-probe`) | `25-agy-agents-dirform.out.txt` |
| dito, Modell-/Tool-Matrix (7 Agenten) | 0 (5 gelistet) | `26-agy-agents-matrix.out.txt` |
| dito, Bestätigung (3 Agenten) | 0 (2 gelistet) | `27-agy-agents-confirm.out.txt` |
| `agy --model flash -p '<tool probe>'` | **1** | `50-agy-live.meta.txt` |
| `agy --model gemini-4-hydrogen-low --output-format json --dangerously-skip-permissions -p '<tool probe>'` | 0 | `51-agy-live.log` |
| `agy --model gemini-4-hydrogen-low -p '<run_command + read_file>'` | 0 (Tools geblockt) | Quelle nicht in den Rohsatz übernommen |
| `agy --model gemini-4-hydrogen-low -p '<grep_search + list_directory>'` | 0 | `53-agy-live-search.out.json` |
| `agy --agent developer --model gemini-4-hydrogen-low -p '<read AGENTS.md>'` | **3** | `55-agy-live-agent.meta.txt` |
| `agy --agent probe-mapped -p 'PONG'` | 0 | `56-agent-vocab.summary.txt` |
| `agy --agent probe-edit -p 'PONG'` | **3** | `56-agent-vocab.summary.txt` |
| `agy --agent probe-readfile -p 'PONG'` | 0 | `56-agent-vocab.summary.txt` |
| `agy --agent m-flash -p 'TADA'` / `agy --agent m-pro -p 'TADA'` | 0 / 0 | `57-model-tier.summary.txt` |
| Statische Extraktion der Binary-Doku (`strings`-Auszug) | nicht im Log | `30-*`/`34-*`/`35-*` |
| Hook-Feuer-Protokollierung (Marker-Hook) | nicht im Log (kein Exit erfasst) | `hook-fire.log`, `hook-fire-1.log` |

## Quellen

| Quelle | Wofür | Abrufdatum |
|---|---|---|
| https://antigravity.google/docs/hooks | Hook-Vertrag: Events, Matcher, cwd = Verzeichnis von `hooks.json`, camelCase-Payload | 2026-11-30 (so dokumentiert in `config/provider-capabilities.yaml:304`) |
| https://antigravity.google/docs/subagents | Subagent-Frontmatter und Discovery-Ort | 2026-11-30 (in `config/provider-capabilities.yaml:327`), erneut 2026-12-05 (in `config/ai-providers.yaml:463`) |
| https://antigravity.google/docs/tools | Tool-Namen der Oberfläche (`run_command` u. a.) | 2026-12-01 (in `config/ai-providers.yaml:331`) |
| https://antigravity.google/docs/mcp/ | MCP-Config: Orte, `url`/`serverUrl`, Transporte | Abrufdatum nicht dokumentiert (zitiert im Provider-Audit vom 2026-09-30) |
| https://antigravity.google/docs/plugins, https://antigravity.google/docs/build-plugins | Plugin-MCP-Ort | 2026-11-30 (in `config/provider-capabilities.yaml:313-314`) |

Die Zitate aus dem Binary (`30-*`, `34-*`, `35-*`) sind `strings`-Auszüge aus `agy` 1.5.30, keine Web-Abrufe — sie geben den Doc-Stand wieder, den das Binary selbst mitbringt.

## Nicht geprüft

- **G-7-Wiederholung mit anderem Workspace.** Ein einziger Workspace-Pfad wurde geprüft; ein zweiter Ort (anderer Projekt-Root, anderes `secrets.local.yaml`, fremder globaler Store) könnte das Laden anders zeigen — nicht gemessen.
- **Vollständige Tool-Registry.** Gegen die Registry geprüft wurden acht Namen (`run_command`, `view_file`, `replace_file_content`, `grep_search`, `read_file`, `Edit`, `Glob`, `TodoWrite`). `write_to_file`, `multi_replace_file_content`, `list_dir`, `manage_task`, `browser_*` und `invoke_subagent` sind ungeprüft; die Adapter-Liste ist Feldwissen, kein Registry-Auszug.
- **Verhalten bei fremden Modell-IDs.** Getestet wurde genau eine konkrete ID (`gemini-4-hydrogen-high`) plus die Tiers `flash`/`pro`. Ob andere IDs ebenso still verschwinden oder hart fehlschlagen, ist offen.
- **Hook-Verhalten in einer echten AGY-IDE-Session.** Gemessen wurde nur der CLI-Print-Modus; `SessionStart`, `Stop`, `PostInvocation` und `PostToolUse` wurden nicht live gefeuert, ebenso wenig Nutzer-Hooks aus einer IDE.
- **`run_command`-Ausführung.** Auf diesem Host durch den global mitgeladenen `orchestrator-guard` (STRICT MODE) blockiert; ein Shell-Ausführungsnachweis über die AGY-Hook-Kette fehlt (siehe `53-agy-live-search.out.json`).
- **Modell-Tier-Auflösung.** Ob `model: flash`/`pro` intern auf eine konkrete ID zeigt, ist nicht einsehbar — das effektive Modell blieb in beiden Proben das Session-Modell.
- **Plattform-Vergleich.** Ein Linux-x86-64-Host mit `pclmulqdq`; macOS, Windows, ARM und Hosts ohne `pclmulqdq` (die SIGILL-Bedingung) wurden nicht gemessen.
- **Fehlender Rohbeleg `21-*`.** Das trusted Listing (`developer` + `orchestrator`) ist im Scratch-Index referenziert, liegt aber nicht im übernommenen Rohsatz; die Aussage stützt sich auf `26-`/`27-` (Listings, die nur in trusted Workspaces entstehen) und auf den erfolgreichen Namensauflauf in `55-`/`56-`.

## Folge-Issues (Entwurf)

Kurzfassungen für den `feedback`-Agenten; die Volltexte werden separat übergeben.

### A — Tool-Vokabular

- **Titel:** **fix(antigravity): translate Edit/Glob/TodoWrite so agy stops rejecting the rendered frontmatter**
- **Labels:** `bug`, `provider-abstraction`, `templates`
- **Problem:** `agy 1.5.30` lehnt generierte Frontmatter mit **Exit 3** ab („unknown component: tool … not found in registry") für genau `Edit`/`Glob`/`TodoWrite`; damit lädt **kein** agent-meta-Agent auf der Antigravity-Oberfläche.
- **Ursache/Anker:**
  - `config/ai-providers.yaml:486-490` — Map ohne die drei
  - `config/ai-providers.yaml:341-349` — Surface-Profil
  - `scripts/lib/provider_transform.py:264-276` — Pass-Through
  - `scripts/lib/provider_transform.py:952-1007` — filter-Zweig (`:993`)
  - `scripts/lib/provider_transform.py:176-189` — `_surface_allowed_tools` = No-op ohne Allowlist
  - `config/provider-tools.yaml:39-54` — Whitelist (`:48`, `:49`, `:51`)
  - `agents/1-generic/developer.md:10-17` · `agents/1-generic/orchestrator.md:7-12` — Template-Listen
  - `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.gemini.md:5-8` — Render-Golden
  - `tests/test_transform_contracts.py:236-241` — **pinnt den Defekt**
  - `tests/test_provider_config_contracts.py:54-61`, `:311`
- **Proposal:**
  - Map vervollständigen — Daten, kein Code: `Edit → replace_file_content`, `Glob → grep_search` + `run_command` fürs Listing.
  - `TodoWrite` **entfernen** statt mappen, über `agent-transform.tool-allowlist` auf der Antigravity-Oberfläche (macht `surface-tool-unmapped` scharf).
  - Goldens rebaselinen.
- **AC-Kern:** kein Claude-Token im Antigravity-Render; `--validate` grün inkl. Surface-Prüfung; `agy` lädt ohne Exit 3.

### B — MCP-Config-Contract

- **Titel:** **fix(antigravity): settle the .agents/mcp_config.json field contract against agy 1.5.30**
- **Labels:** `bug`, `provider-abstraction`, `needs-decision`
- **Problem:** Doku-Widerspruch (2026-09-30: `serverUrl` Pflicht, `url` unzulässig; 1.5.30: `url` kanonisch, `serverUrl` nur legacy), und das Laden der Datei ist **nie beobachtet** worden; das Repo **verbietet** `url` aktiv.
- **Ursache/Anker:**
  - `scripts/lib/mcp_provider_config.py:209`, `:423-424`, `:442`, `:464-466`, `:470-472`, `:1308`
  - `config/ai-providers.yaml:215-223`, `:320`
  - `docs/analysis/2026-09-30-provider-audit-docs-part1.md:122-125`, `:147`, `:160-162`
  - `tests/test_mcp_config.py:649-654` (`assert "url" not in entry`), `:657-665`
  - `tests/scenarios/asserts/68-antigravity-discovery-paths.sh:164-186`
  - `docs/providers/gemini-cli.md:368-379` — die Datei fehlt in der Artefakt-Tabelle
- **Proposal:**
  - Erst Beobachtbarkeit herstellen (Probe G-7), dann die Key-Wahl als **Datenflag** im Format-Eintrag (`mcp-entry.remote-url-key`) statt als Provider-Zweig.
  - Dual-Emit nur mit Beleg; ohne Beleg bleibt G-7 offen geführt.
  - Kommentar `:423-424` auf „strittig" stellen, solange kein Beleg vorliegt.
- **AC-Kern:** genau eine Aussage zum Feldvertrag im Repo; Laden belegt **oder** G-7 explizit offen; Scenario 68 pinnt die Entscheidung.

### C — Adapter-Backticks

- **Titel:** **fix(hooks): backticks inside the antigravity adapter's python -c string run as shell commands**
- **Labels:** `bug`, `hooks`
- **Problem:** In `hooks/1-generic/antigravity-json-adapter.sh:179` und `:181` stehen Backticks **innerhalb** des doppelt gequoteten `"$PY" -c "…"`-Strings (`:125`–`:191`) → Bash führt Command Substitution aus und schreibt bei **jedem** Aufruf `continuationActive: command not found` / `stop_hook_active: command not found` auf **Stderr**; der Python-Kommentar wird dabei verstümmelt. **Gemessen (2026-12-14, `0ebd2fd`):** Exit 0, der Ziel-Hook erhält `"stop_hook_active": true` — das Mapping fällt **nicht** aus. Der Defekt ist damit (a) Stderr-Rauschen, (b) **unkontrollierter PATH-Lookup** (ein auflösbarer Name würde Fremd-Output in den `-c`-Quelltext schreiben; mehrzeiliger Output ⇒ `-c`-Kompilierfehler ⇒ Exit-3-Zweig — **unbeobachtet**) und (c) Kommentar-Verstümmelung; ausdrücklich **kein** Mapping-Ausfall.
- **Ursache/Anker:**
  - `hooks/1-generic/antigravity-json-adapter.sh:125`, `:179`, `:181`, `:190-191`, `:211`, `:235`
  - generierte Kopie in `.agents/hooks/antigravity-json-adapter.sh` — byte-identisch (gleiche Stellen 125/179/181/191), kopiert über `scripts/lib/hooks.py:1454`
  - Testlücke `tests/test_antigravity_hook_events.py:180-190` — `_run_adapter` nutzt `capture_output=True`, prüft Stderr aber nie; `:245` verwirft das Ergebnis
- **Proposal:**
  - Strukturell lösen (Single-Quoted oder Code über FD/Prozess-Substitution) statt zwei Backticks zu ersetzen.
  - `assert result.stderr == ""` für alle Event-Fixtures.
  - Adapter-Version/Changelog bumpen.
- **AC-Kern:** `stderr == ""` bei Exit 0 für PreToolUse/PostToolUse/Stop/SessionStart (Regressionstest `assert result.stderr == ""`, siehe Testlücke unter Ursache/Anker); der Mapping-Nachweis bleibt grün (`continuationActive: true` → `"stop_hook_active": true` im Adapter-Output); Grep-Assertion gegen Rückfall; `.agents`-Kopie nach Sync identisch.

