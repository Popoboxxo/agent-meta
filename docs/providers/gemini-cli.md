# Gemini CLI — Provider-Dokumentation

> Stand: agent-meta v0.27.x | Quelle: [google-gemini/gemini-cli](https://github.com/google-gemini/gemini-cli)

> **Veraltet (teilweise):** Modellstand und Kontextdatei-Angaben sind laut Studie
> `docs/analysis/2026-10-11-context-budget-provider-study.md` §3.7 nicht mehr belegt, außer den
> korrigierten Teilen (Sub-Agenten, Rules, Hook-Pfade (#1160), `context.fileName`); der Rest ist **UNVERIFIED**.

> **Ziel-Oberfläche (#1160, G4-1):** Der Default (`agent-discovery: false`) zielt auf die
> Gemini-CLI-Oberfläche `.gemini/*`; Antigravity lädt `.gemini/agents/` nicht automatisch.
> Die Antigravity-Oberfläche `.agents/*` ist opt-in über `agent-discovery: true`; ein
> Default-Flip wartet auf einen Runtime-Probe (#854/#860). Offene Toolnamen-Inkonsistenzen
> (G4-2/G4-3): siehe `config/provider-capabilities.yaml` → Gemini `special_notes`.

---

## Was ist Gemini CLI?

Terminal-basierter AI-Coding-Agent von Google (TypeScript, Open-Source Apache 2.0).
Vergleichbar mit Claude Code: interaktiver Chat im Terminal, liest lokale Dateien,
führt Shell-Kommandos aus, hat eingebaute Tools (Suche, Webfetch, Datei-Ops).

Kostenlos nutzbar: 60 Requests/min, 1.000/Tag mit Google-Account.

Default-Modell laut Konfiguration: **Gemini 2.5 Pro** (1M Token Context) — Modellstand **UNVERIFIED/veraltet** (Studie §3.7 nennt das Dokument veraltet).
Weitere Modell-IDs: `gemini-2.5-pro`, `gemini-2.0-flash`.

---

## Verzeichnis- und Dateistruktur

```
GEMINI.md                  ← Projekt-Kontext (analog zu CLAUDE.md)
.gemini/
  settings.json            ← Projekt-Konfiguration (Skeleton mit `hooks: {}`, `context.fileName`)
  agents/                  ← Sub-Agenten (von agent-meta generiert)
    developer.md
    orchestrator.md
    ...
  commands/                ← Slash-Commands als .toml-Dateien
    doc-now.toml           → /doc-now
  hooks/                   ← Hook-Skripte (Profil gemini-cli; sonst .agents/hooks/)

~/.gemini/
  settings.json            ← User-Level-Konfiguration
  GEMINI.md                ← Globaler Kontext (alle Projekte)
```

**Hierarchisches GEMINI.md-Laden:**
Global (`~/.gemini/GEMINI.md`) → Workspace → JIT (beim Datei-Zugriff automatisch).
Unterstützt `@./path/file.md` für Modularisierung.

---

## Feature-Vergleich mit Claude Code

| Feature | Claude Code | Gemini CLI |
|---------|------------|-----------|
| Kontext-Datei | `CLAUDE.md` | `GEMINI.md` |
| Config-Verzeichnis | `.claude/` | `.gemini/` |
| Sub-Agenten | `.claude/agents/*.md` | `.gemini/agents/*.md` |
| Rules (auto-load) | `.claude/rules/` | eingebettet in `AGENTS.md` |
| Slash-Commands | `.claude/commands/*.md` | `.gemini/commands/*.toml` |
| Hooks | `.claude/hooks/*.sh` + `settings.json` | `.gemini/hooks/*.sh` + `.gemini/settings.json` (Profil `gemini-cli`); `.agents/hooks/*.sh` + `.agents/hooks.json` (Antigravity) |
| Frontmatter: model | `model:` | `model:` |
| Frontmatter: memory | `memory:` | **Nicht unterstützt** |
| Frontmatter: permissionMode | `permissionMode:` | **Nicht unterstützt** |

---

## Sub-Agenten in Gemini CLI

`.gemini/agents/*.md` sind native Subagenten der Gemini CLI. Der Loader validiert das
Frontmatter mit einem `.strict()`-Schema. Die dokumentierte Allowlist (abgerufen
2026-12-05) ist die Union beider Surfaces:

- **Gemini CLI (S3, `https://geminicli.com/docs/core/subagents/`):** `name`,
  `description`, `kind`, `tools`, `mcpServers`, `model`, `temperature`, `max_turns`,
  `timeout_mins`; Tools werden validiert.
- **Antigravity (S4, `https://antigravity.google/docs/subagents/`):** `mainAgent`,
  `subagent`, `commandExecutionPolicy`, `skills`, `plugins` — die ersten drei werden seit
  #1535 opt-in auch emittiert (Flags `antigravity-agent-*`, Profil `antigravity`).

`display_name` und `mcp_servers` sind **nicht** Teil der Allowlist. Dieselbe 14er-Union
steht in `config/ai-providers.yaml` als `agent-transform.validate-allowed-keys` (Claude
24, Opencode 23 analog); `--validate` meldet jede fremde Frontmatter-Zeile als
`foreign-frontmatter-key`. Die agent-meta-Buchhaltung (`version`, `hint`, `prompt_mode`,
`generated-from`, `based-on`) wird deshalb beim Gemini-Render gestrippt und bleibt als
`<!-- agent-meta-provenance: … -->`-Kommentar erhalten (Provenance-Praxis, #1418).

**Offener Defekt:** unsere generierten Agenten enthalten Zusatz-Keys (`version`, `hint`,
`prompt_mode`, `generated-from`) und Claude-/Antigravity-Toolnamen — nach dem
`.strict()`-Schema würden sie abgelehnt. Das Beispiel unten zeigt den aktuell
generierten (reduzierten) Stand, nicht ein verifiziert ladbares Format:

```yaml
---
name: developer
description: "Feature-Implementierung und Bugfixes..."
model: gemini-2.5-pro   # optional
generated-from: 1-generic/developer.md@2.1.0
---
# developer
...
```

Entfernt im Vergleich zu Claude: `memory`, `permissionMode`.

---

## Rules

`.gemini/rules/` wird von **keinem** Harness gelesen (weder Gemini CLI noch Antigravity;
siehe `docs/spikes/2026-09-14-f-rulesloc-gemini-rules-channel.md` und Studie §3.7).
agent-meta schreibt das Verzeichnis daher nicht mehr (`has_rules: false`,
`retired_rules_dirs` in `config/ai-providers.yaml`, #975); Rules stehen eingebettet in `AGENTS.md`.

**Kontextdatei:** Gemini CLI lädt standardmäßig `GEMINI.md`. Ohne `context.fileName` in
`.gemini/settings.json` wird `AGENTS.md` ignoriert — die generierte `settings.json` setzt
den Key seit #975 (`context_filename_settings_key`); Laufzeitwirkung UNVERIFIED (G4-4).

**Workaround:** Wichtige Regeln als eigene `@./`-Referenzen in GEMINI.md einbinden:

```markdown
@./.gemini/conventions.md
```

---

## Slash-Commands (.toml-Format)

Gemini Commands sind TOML-Dateien statt Markdown:

```toml
description = "Update CODEBASE_OVERVIEW.md immediately"
prompt = """
Delegate to the `documenter` agent with this task:

Update `CODEBASE_OVERVIEW.md` immediately. {{args}}
"""
```

**agent-meta transformiert automatisch** die `.md`-Quelldateien aus `commands/1-generic/`
in `.toml`-Dateien beim Sync:

- `$ARGUMENTS` → `{{args}}` (Gemini-Syntax)
- `description:`-Frontmatter → `description = "..."` in TOML
- Body → `prompt = """..."""`

---

## Hooks

Gemini CLI unterstützt 10 Lifecycle-Events:

| Event | Bedeutung |
|-------|-----------|
| `SessionStart` / `SessionEnd` | Sitzungs-Lebenszyklus |
| `BeforeAgent` / `AfterAgent` | Um Agent-Calls |
| `BeforeModel` / `AfterModel` | Um Model-Calls |
| `BeforeToolSelection` | Vor Tool-Auswahl |
| `BeforeTool` / `AfterTool` | Um einzelne Tool-Calls |
| `PreCompress` | Vor Kontext-Komprimierung |

Hook-Konfiguration in `.gemini/settings.json` (Upstream-CLI-Format, Beispiel — nicht agent-meta-Output):

```json
{
  "hooks": {
    "BeforeTool": [
      {
        "hooks": [{"type": "command", "command": "bash .gemini/hooks/my-hook.sh"}]
      }
    ]
  }
}
```

Kommunikation via JSON stdin/stdout (analog zu Claude Code Hooks); die CLI führt Hook-Kommandos
als Shell-Befehle aus und reicht den Payload als JSON auf stdin weiter.

### Hook-Ziel pro Surface-Profil

agent-meta wählt Skript-Ablage und Registrierung über das Surface-Profil
(`provider-options.Gemini.surface-profile`):

| Profil | Skripte | Registrierung |
|---|---|---|
| ohne Profilwahl (Block-Default) | `.agents/hooks/` | `.agents/hooks.json` (Antigravity-Schema, `hook_protocol: antigravity-hooks-json`) |
| `antigravity` | `.agents/hooks/` | `.agents/hooks.json` (geerbt) |
| `gemini-cli` | `.gemini/hooks/` | `hooks`-Block in `.gemini/settings.json` (`hook_protocol: gemini-cli-settings-json`) |

Unter `antigravity` bleibt das Antigravity-Artefakt unverändert. Erst das Profil `gemini-cli`
stellt Skripte und Registrierung auf die CLI-Oberfläche um.

`--init`/`--fill-defaults` materialisieren `surface-profile: gemini-cli` für aktive Gemini-Provider
ohne explizite Wahl. Ein bestehendes unprofiliertes Default-Config meldet dagegen weiterhin sowohl
die `hook-target`-WARNING als auch die Enforcement-Zeile `Gemini: hook (not enforced: ...)`.

`--validate` vergleicht Registrierungs-Artefakt und `hook_product`: ohne explizite Profilwahl
bleibt die Abweichung eine **WARNING** (der Block-Default registriert im Antigravity-Schema,
das Produkt ist Gemini CLI), mit explizit gewähltem `gemini-cli` oder `antigravity` gibt es
kein `hook-target`-Finding. Einzige Ausnahme: unter `gemini-cli` erzeugt der
`Stop: AfterAgent`-Eintrag der `hook_event_map` weiterhin eine **erwartete WARNING**,
solange keine Hook-Quelle `# event: Stop` deklariert (gepinnt in
`tests/test_hook_target_validate.py`).

`.gemini/settings.json` ist geteilter Schreib-State (MCP-Server, `context`, Nutzer-Hooks). Der
Writer liest die Datei vor jedem Write und merged: fremde Top-Level-Keys (`mcpServers`,
`context`, …), fremde Hook-Events, Nutzer-Handler und ein leeres `hooks: {}` aus dem Template
bleiben erhalten. Verwaltete Handler werden über ihre Kommandoform erkannt (nie über exakte
Strings); ein Entry mit gemischten Handlern behält seine fremden Handler. Malformed JSON, ein
Nicht-Objekt-Dokument oder ein `hooks`-Wert, der kein Objekt ist, erzeugen eine Warnung und
lassen die Datei unangetastet. Ein zweiter Lauf ist idempotent.

### Kanonische Quelle vs. generierter Spiegel

`.agents/hooks/` (Antigravity-Vertrag) und `.gemini/hooks/` (Profil `gemini-cli`) sind
**generierter Output** von `sync.py`. Kanonische Quelle ist ausschließlich `hooks/1-generic/`
(plus `0-external/`, `2-platform/`) — ein direkter Edit in einem Provider-Hook-Verzeichnis ist
verboten, weil der nächste Sync ihn überschreibt und bis dahin Drift erzeugt. Die Verzeichnisse
bleiben bewusst **committed** (kein Ignore-Eintrag), damit der Gemini/Antigravity-Vertrag ohne
lokalen Sync-Lauf lesbar ist; committed heißt nicht editiert.

Reihenfolge: Quelle ändern (inkl. `# version:`/`# changelog:`) → `python3 scripts/sync.py` →
generierte Kopie und Hash mitcommitten. Drift prüfen
`scripts/lib/consistency/hook_drift.py` (`hooks.stale-deployed-version`,
`hooks.enabled-but-missing-file`, `hooks.enabled-but-not-registered`),
`python3 scripts/sync.py --check` und die Datei-Hashes in
`.meta-config/generated-file-hashes.json`.

### Event-Map

| agent-meta-Event | Gemini CLI Event |
|---|---|
| `PreToolUse` | `BeforeTool` |
| `PostToolUse` | `AfterTool` |
| `Stop` | `AfterAgent` |

Die CLI kennt kein `Stop`-Event; `AfterAgent` ist ihr End-of-Turn-Event. Die Map steht als
`hook_event_map` im Profil `gemini-cli`. Fehlt das Mapping für ein aktives Event, warnt der
Sync und registriert den Hook **nicht** (Fehlerpfad statt stillem Skip).

### Adapter und Tool-Namen

Gemini-Tools heißen nativ `run_shell_command`, `write_file`, `replace`, `read_file`, …; die
Hook-Skripte und die fail-closed Guards erwarten die Claude-Vokabel `Bash`, `Write`, `Edit`,
`Read`. Jeder registrierte Command läuft deshalb durch
`.gemini/hooks/gemini-cli-json-adapter.sh`: der Adapter übersetzt `tool_name` und
`hook_event_name` (`BeforeTool` → `PreToolUse`, `AfterTool` → `PostToolUse`,
`AfterAgent` → `Stop`), lässt alle übrigen Payload-Felder unverändert und reicht Exit-Code,
stdout und stderr des Ziel-Hooks durch. Der Adapter ist ein Helper (kein `# hook:`-Header) und
wird nie selbst registriert.

Ein registrierter Command sieht so aus:

```
AM_PROJECT_DIR="${GEMINI_PROJECT_DIR}" bash "${GEMINI_PROJECT_DIR}"/.gemini/hooks/gemini-cli-json-adapter.sh orchestrator-guard.sh
```

Es wird **kein** `matcher` geschrieben: die Hook-Skripte prüfen den Tool-Namen selbst.

### Antigravity-Mechaniken (opt-in, #1535)

Die Antigravity-Doku (https://antigravity.google/docs/hooks, /plugins, /subagents,
abgerufen 2026-11-30) beschreibt Mechaniken, die agent-meta nur auf Opt-in nutzt. Jede hängt
an einem Capability-Flag in `config/provider-capabilities.yaml` (Default `false`, nur ein
echtes Bool `true` aktiviert), der Default-Output bleibt byte-identisch:

| Flag | Wirkung |
|---|---|
| `hook-stop` | registriert das `Stop`-Event; ein Block-Verdikt des Ziel-Hooks wird zu `{"decision": "continue", "reason": …}` |
| `hook-pre-invocation` | registriert `PreInvocation` |
| `hook-post-invocation` | registriert `PostInvocation` |
| `hook-session-start` | registriert `SessionStart` (auch für Claude dokumentiert); der Adapter übersetzt `additionalContext` in `injectSteps` |
| `antigravity-plugin-export` | schreibt das verwaltete Manifest `.agents/plugins/<projekt-slug>/plugin.json`; wirksam nur auf der Antigravity-Oberfläche (Profil `antigravity`) |
| `antigravity-plugin-skills` | bündelt den Workspace-`skills_dir`-Baum unter `skills/<name>/` ins Plugin (Multi-File-Skills inklusive, Binärdateien byte-exakt, Exec-Bit, Symlinks übersprungen); additiv, Namensraum `<plugin>:<skill>` |
| `antigravity-plugin-mcp` | schreibt `mcp_config.json` mit ausschließlich dem `mcpServers`-Objekt der committed MCP-Config (keine übrigen Settings); additiv, Server-Namensraum `<plugin-name>_<server-key>` |
| `antigravity-agent-main-agent` | emittiert `mainAgent` im Agent-Frontmatter |
| `antigravity-agent-subagent` | emittiert `subagent` |
| `antigravity-agent-command-execution-policy` | emittiert `commandExecutionPolicy` |

Events deklariert ein Hook über `# event_capability:` (Basis-Event) bzw.
`# extra_events: Event=<flag>` (Mechanik aus #1529/#1530). `SessionStart`, `Stop`,
`PreInvocation` und `PostInvocation` nutzen die flache Handler-Liste (Matcher wird
ignoriert); `PreToolUse`/`PostToolUse` behalten die Matcher-Form.

Der Adapter `antigravity-json-adapter.sh` (v1.4.1) übersetzt zusätzlich:

- `Stop`: Exit 2 + stderr oder `{"decision": "block"}` → `{"decision": "continue",
  "reason": …}`; `continuationActive` wird als `stop_hook_active` an den Ziel-Hook gemappt
  (Loop-Guard).
- `SessionStart`: `additionalContext` (JSON) oder Plain-Text-stdout →
  `{"injectSteps": [{"systemMessage": {"systemMessage": …}}]}`.
- `PreInvocation`/`PostInvocation`: keine Ausgabe (ein Ziel-Verdikt hat dort keine
  Antigravity-Bedeutung).

Subagent-Felder kommen aus `provider-options.Gemini.subagent-fields.<rolle>`
(`mainAgent`, `subagent`, `commandExecutionPolicy`) und werden nur im Profil
`antigravity` emittiert (`agent-transform.antigravity-frontmatter`); ein konfigurierter
Wert ohne Flag oder mit ungültigem Wert wird gewarnt und übersprungen.

Der Plugin-Export bündelt **opt-in** zusätzlich Skills und MCP-Server; beide Flags sind
Default `false` und ohne `antigravity-plugin-export` inert (dann nur Warnung + Rollback):

- **Skills** (`antigravity-plugin-skills`): der Workspace-Skill-Baum wird unter
  `skills/<name>/` ins Plugin kopiert (mehrere Dateien je Skill, Binärdateien byte-exakt,
  Exec-Bit aus der Quelle, Symlinks übersprungen). Das Harness lädt Plugin-Skills additiv
  unter dem Namensraum `<plugin>:<skill>`.
- **MCP** (`antigravity-plugin-mcp`): `mcp_config.json` trägt ausschließlich das
  `mcpServers`-Objekt der committed MCP-Datei (keine übrigen Settings; leere oder kaputte
  Quelle schreibt nichts). Server-Keys werden vom Harness als
  `<plugin-name>_<server-key>` adressiert. Die Payload wird verbatim aus der bereits
  committeten MCP-Datei kopiert und nicht erneut auf Secrets gescannt — kein neuer
  Exposure-Pfad (dieselben Werte stehen schon im Repo) und opt-in.

**Rules, Hooks und Agents bleiben bewusst ausgeschlossen:** Rules im Plugin würden
zusätzlich zu den Workspace-Rules geladen (das Harness „loads every rule it finds" →
doppelte Injektion), Plugin-Hooks laufen zusätzlich zu Workspace-Hooks (doppelte
Ausführung), und die Priorität bei Agent-Namenskonflikten ist nicht dokumentiert.
Antigravity-Doku (abgerufen 2026-12-13): https://antigravity.google/docs/plugins,
https://antigravity.google/docs/build-plugins, https://antigravity.google/docs/hooks,
https://antigravity.google/docs/customization-discovery.

Der Writer läuft mit dem Gemini-Provider unabhängig vom gewählten Oberflächen-Profil (das
Manifest wird auch unter `gemini-cli` geschrieben, damit das Rollback beim Flag-Aus
funktioniert); **wirksam** wird es nur, wenn das Projekt das Profil `antigravity` fährt
(andere Oberflächen lesen `.agents/plugins/` nicht).

### Projekt-Anker

`$GEMINI_PROJECT_DIR` (und `$CLAUDE_PROJECT_DIR`) setzt die CLI auf `input.cwd` =
`getWorkingDir()`: das **Arbeitsverzeichnis der CLI**, kein erkannter Repository-Root. Auch der
Hook-Kindprozess erbt dieses cwd. Der Command löst Pfade deshalb nur über die Env-Variable bzw.
das cwd auf, nie über ein angenommenes `../..`.

### Trust

Die Trust-Identität der CLI ist `${name}:${command}` (Ablage
`~/.gemini/trusted_hooks.json`, kein Datei-Hash). Der Writer setzt kein `name`-Feld; der
Command ist deterministisch und anchor-stabil. Ändert sich der Command-String, gilt der Hook
als neu/untrusted und die CLI warnt. Ordner-Trust ist pfadbasiert
(`~/.gemini/trustedFolders.json`); ein untrusted Ordner deaktiviert Projekt-Hooks vollständig.

### Exit-Semantik

| Exit | Bedeutung |
|---|---|
| `0` | erlaubt (`allow`) |
| `1` | erlaubt mit Warnung (Non-Blocking-Error) |
| `2` | blockiert (`deny`); `stderr` ist der Ablehnungsgrund |
| anderer Wert ≠ 0 | blockiert ebenfalls |

JSON auf stdout hat Vorrang vor dem Exit-Code: die CLI parst `stdout.trim()` (Fallback
`stderr.trim()`) als `HookOutput`; der Exit-Code setzt dann nur noch `success`. Die
Upstream-Doku beschreibt Exit `1` und diesen Vorrang nicht (docs-vs-code, siehe
Evidenz-Pin).

### Vorgänger-Cleanup beim Oberflächen-Wechsel

Wechselt ein Projekt das Profil (z. B. `antigravity` → `gemini-cli`), entfernt der Sync vor dem
Schreiben die verwalteten Einträge aus dem Vorgänger-Artefakt: nur Stems aus dem
`.agent-meta-managed`-Index des Vorgänger-`hooks_dir`; fremde Registrierungen, Dateien und
Indizes bleiben. Fehlt der Index oder ist das Artefakt malformed, warnt der Sync und löscht
nichts. `settings.json` wird nie gelöscht; der `hooks`-Key bleibt notfalls als `{}`.

### Einschränkungen

- **Kein Live-Probe:** #860 ist blockiert; alle Aussagen stammen aus gepinnten Quellen
  (`docs/analysis/evidence/2026-12-08-gemini-cli-hook-source-pin.md`,
  `docs/analysis/evidence/2026-12-10-gemini-cli-hook-u3-payload-exit.md`).
- **U5 Trust-Prompts:** neue oder geänderte Hook-Keys sind zunächst untrusted; die CLI warnt
  und auto-trusted danach. Ein untrusted Ordner deaktiviert Projekt-Hooks vollständig.
- **Subdir-Start:** startet die CLI in einem Unterverzeichnis, ist `$GEMINI_PROJECT_DIR`
  dieses Unterverzeichnis, nicht der Repo-Root.
- **MCP-Tool-Namen** unter Gemini sind unverifiziert (kein Mapping in der Evidenz).

---

## MCP-Konfiguration

### Antigravity-Oberfläche (`.agents/mcp_config.json`, #1578)

Der Antigravity-MCP-Vertrag folgt dem belegten `agy`-1.5.30-Vertrag (Binary-Doku,
Evidence `docs/analysis/evidence/2026-12-14-antigravity-logs/34-static-legacy-serverurl.txt`):

| Verbindung | Emittierter Eintrag |
|---|---|
| Remote (`type: sse` im Katalog) | `{ "url": "<HTTP(S)-Endpoint>", "headers"?: { ... } }` — kein `type`, kein `serverUrl` |
| Stdio (`type: stdio`) | `{ "type": "stdio", "command": ..., "args": [...], "env"?: { ... } }` |

- Remote-Einträge nutzen `url`; das Legacy-Feld `serverUrl` wird von `agy` zwar akzeptiert, aber nicht emittiert.
- Remote-Einträge tragen kein `type`-Feld — die Doku nennt für Remote keine Transportwahl.
- Der Legacy-HTTP+SSE-Transport (MCP-Spec 2024-11-05) wird nicht unterstützt; `url` muss auf den Streamable-HTTP-Endpoint zeigen (oft `/mcp` statt `/sse`).
- Die Form ist datengetrieben über `discovery.mcp-config.mcp-entry` in `config/ai-providers.yaml` (`remote-url-key: url`, `omit-remote-type: true`, `omit-type: false`); im Builder existiert kein Provider-Name-Zweig.
- **Offen (G-7, #860):** Ob `agy` eine Workspace-`.agents/mcp_config.json` tatsächlich lädt, ist nicht runtime-belegt/unverifiziert.

---

## agent-meta Konfiguration

### Gemini aktivieren

```yaml
# .meta-config/project.yaml
ai-providers:
  - Gemini
```

Oder zusammen mit anderen Providern:

```yaml
ai-providers:
  - Claude
  - Gemini
  - Continue
```

### Modell überschreiben

```yaml
model-overrides:
  developer: gemini-2.5-pro
  git: gemini-2.0-flash
```

### Was wird generiert?

| Artefakt | Verhalten |
|----------|-----------|
| `.gemini/agents/*.md` | ✅ Überschrieben bei jedem sync, stale gelöscht |
| `GEMINI.md` (managed block) | ✅ Aktualisiert bei jedem sync |
| `GEMINI.md` (Rest) | ❌ Einmalig angelegt, dann manuell |
| `.gemini/settings.json` | ⚠️ Skeleton einmalig angelegt; `context.fileName` und (Profil `gemini-cli`) der `hooks`-Block werden bei jedem sync gemerged, Rest manuell |
| `.gemini/commands/*.toml` | ✅ Aus `commands/` transformiert, stale gelöscht |
| Hooks (Profil-abhängig) | ✅ Kopiert/registriert, stale gelöscht: `gemini-cli` → `.gemini/hooks/*.sh` + Registrierung in `.gemini/settings.json`; sonst `.agents/hooks/*.sh` + `.agents/hooks.json` |
| `.agents/plugins/<slug>/` | ⚠️ Nur mit `antigravity-plugin-export` (#1535) und nur auf der Antigravity-Oberfläche (Profil `antigravity`) wirksam: verwaltetes `plugin.json`, opt-in zusätzlich `skills/**` (`antigravity-plugin-skills`) und `mcp_config.json` (`antigravity-plugin-mcp`); Rollback beim Flag-Aus, projekt-eigene Dateien bleiben |
| Rules | ⚠️ Eingebettet in `AGENTS.md`; `.gemini/rules/` wird nicht mehr geschrieben (#975) |

---

## Bekannte Einschränkungen

1. **Rules eingebettet** — `.gemini/rules/` wird von keinem Harness gelesen, daher nicht mehr befüllt (#975)
2. **Kein persistentes Agenten-Gedächtnis** — `memory:`-Feld wird entfernt
3. **Kein permissionMode** — Berechtigungen über Google-Account gesteuert
4. **Sub-Agenten strikt validiert** — `.gemini/agents/` ist nativ, das Schema ist `.strict()`; unsere Zusatz-Keys/Toolnamen sind ein offener Defekt (Studie §3.7)
5. **TOML-Commands** — andere Syntax als Claude/Continue; `$ARGUMENTS` heißt `{{args}}`
