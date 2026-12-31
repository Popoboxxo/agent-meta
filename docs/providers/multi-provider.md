# Multi-Provider Support — Claude, Gemini, Opencode, Continue, Copilot, Mammouth, Codex, ZCode, Kimi Code

> Dieses Dokument beschreibt wie `sync.py` mehrere AI-Provider gleichzeitig bedienen kann
> und was jeder Provider an Output erhält.

---

## Konzept

`sync.py` generiert Provider-spezifischen Output aus denselben universellen Agent-Templates.
Ein einziges `.meta-config/project.yaml` reicht, um Agenten-Dateien für Claude Code, Gemini CLI,
Opencode, Continue, GitHub Copilot, Mammouth Code, Codex, ZCode und Kimi Code gleichzeitig zu erzeugen.

```json
"ai-providers": ["Claude", "Gemini", "Opencode", "Continue", "Copilot", "Mammouth", "Codex", "ZCode", "KimiCode"]
```

Backward-compatible: `"ai-provider": "Claude"` (String) funktioniert weiterhin unverändert.

**Nur Opencode:**

```json
{
  "ai-providers": ["Opencode"]
}
```

---

## Unterstützte Provider

| Provider | Agents-Verzeichnis | Dateiendung | Kontext-Datei | Frontmatter |
|----------|--------------------|-------------|---------------|-------------|
| `Claude` | `.claude/agents/` | `.md` | `CLAUDE.md` | Vollständig (`model`, `memory`, `permissionMode`, …) |
| `Gemini` | `.gemini/agents/` | `.md` | `AGENTS.md` | Reduziert (`model` only, kein `memory`/`permissionMode`) |
| `Continue` | `.continue/agents/` | `.md` | `.continue/rules/project-context.md` | Minimal (`name`, `description`, `alwaysApply: false`) |
| `Opencode` | `.opencode/agents/` | `.md` | `AGENTS.md` | Nativ (`description`, `mode: subagent`, `model: provider/id`) |
| `Copilot` | `.github/copilot/agents/` | `.md` | `.github/copilot/COPILOT.md` | Reduziert (`name`, `description`) |
| `Mammouth` | `.mammouth/agents/` | `.md` | `MAMMOUTH.md` | Reduziert (`model` only) |
| `Codex` | `.codex/agents/` | `.toml` | `AGENTS.md` | TOML-Dokument (`name`, `description`, `model`, `sandbox_mode`, `developer_instructions`; Provenance als TOML-Kommentare) |
| `ZCode` | `.zcode/agents/` | `.md` | `AGENTS.md` | Reduziert (`model`, kein `memory`/`permissionMode`/…) |
| `KimiCode` | `.kimi-code/agents/` | `.md` | `AGENTS.md` | Reduziert (`model`, kein `memory`/`temperature`/…) |

> **AGENTS.md ist geteilt:** `Gemini`, `Opencode`, `Mammouth` (als Vorlage), `Codex`,
> `ZCode` und `KimiCode` verwenden alle das gemeinsame Template
> `templates/configs/AGENTS.project-template.md`. Diese Provider schreiben ihren managed block
> in dieselbe `AGENTS.md` im Projekt-Root — die Datei
> ist bewusst provider-neutral (siehe Routing in `CLAUDE.md`: „Opencode, Gemini -> AGENTS.md").

### Subagent-Shell-Capability (#1329)

Die deklarierte Shell-Berechtigung generierter Agenten muss mit der tatsächlich verfügbaren
Capability im Ziel-Harness übereinstimmen. Quelle ist ausschließlich
`config/provider-capabilities.yaml` mit den beiden Keys `subagent-shell` und
`subagent-shell-verified-state`:

- `subagent-shell: true` **und** `subagent-shell-verified-state: VERIFIED-RUNTIME` ⇒ die
  Rollen-Permission `bash` (v1) bzw. `permissions[shell].effect` (v2) wird `allow`.
- Jeder andere Fall — Key fehlt, `false`, ungültiger Typ oder verified-state
  `UNVERIFIED`/`DOCUMENTED`/fehlt — ⇒ `deny` (bzw. kein `allow`) **plus** `WARNING`.
  Es wird nie still auf `allow` gefallen (fail-safe, nie silent).
- Die Entscheidung ist key-driven (Capability-Flags/Config-Keys), nicht an einen
  Provider-Namen gebunden; neue Provider werden rein deklarativ aktiviert.

| Provider | primary mode | subagent mode | verified-state |
|----------|--------------|---------------|----------------|
| `Claude` | `deny` (primary) | `deny` (subagent) | `UNVERIFIED` |
| `Opencode` | `deny` (primary) | `allow` (subagent) | `VERIFIED-RUNTIME` |
| `Gemini` | `deny` (primary) | `deny` (subagent) | `UNVERIFIED` |
| `Continue` | `deny` (primary) | `deny` (subagent) | `UNVERIFIED` |
| `Copilot` | `deny` (primary) | `deny` (subagent) | `UNVERIFIED` |
| `Mammouth` | `deny` (primary) | `deny` (subagent) | `UNVERIFIED` |
| `Codex` | `deny` (primary) | `deny` (subagent) | `UNVERIFIED` |
| `ZCode` | `deny` (primary) | `deny` (subagent) | `UNVERIFIED` |
| `KimiCode` | `deny` (primary) | `deny` (subagent) | `UNVERIFIED` |
| `Hermes` | `deny` (primary) | `deny` (subagent) | `UNVERIFIED` |

**Fehlt der Primary-Mode-Key** (`primary-role` / `mode`): es wird keine neue Primary-Posture
erfunden. Der bestehende Fail-safe in
`scripts/lib/provider_transform.py::_transform_frontmatter_for_opencode` setzt den Default
`mode: subagent`. Die Shell-Capability wird dann nach dem `subagent-shell`-Key beurteilt;
bei `false` oder `UNVERIFIED` ⇒ `deny`. Der Post-Render-Gate gleicht Deklaration und
gerendertes Artefakt ab und liefert bei Abweichung ein Finding mit Rolle, Datei und Mode.

### Ask-User-Capability (#1113) und Native-Default (#1767)

**Default-Regel:** Jede Frage an den Menschen nutzt zuerst das native Frage-Tool des
aktiven Providers (Rule `ask-user-default`, Snippet `snippets/agents/ask-user-default.md`).
Plain Text bzw. der fenced `ask-user`-Relay-Block ist nur der einmalige Fallback, wenn
die Capability `ask_user_tool` fehlt/`false` ist oder die Session das Tool nicht anbietet
(Subagent-Position, headless/nicht-interaktiv, verweigert, auto-dismissed, leer). Die
Tool-Namen werden ausschließlich aus `config/provider-tools.yaml` / der Capability
injiziert; kein generisches Template nennt einen Provider-Literal. Ein fehlender
Capability-Eintrag fällt sicher auf den Fallback zurück.

`ask_user_tool` beschreibt die Provider-**Surface**, nicht die Rolle: **kann** das Harness
ein natives strukturiertes Frage-Tool anbieten? `true` heißt nicht „immer aufrufbar" —
nicht-interaktive Läufe verstecken, verweigern oder auto-dismissen das Tool. Quelle ist
`config/provider-capabilities.yaml`; der Toolname kommt aus dem Mapping in
`config/provider-tools.yaml` (`name`, `max_options`, `multi_select`, `free_text`).

Das ist **nicht** die Policy `orchestrator.unknown-fallback.ask-user`: die Policy
entscheidet, *ob* bei unbekanntem Intent an den Nutzer zurückgegeben wird; `ask_user_tool`
entscheidet, *ob* ein natives Tool da ist; `ASK_USER_RELAY_ENABLED` entscheidet, *ob* ein
Textkanal da ist. Die drei Werte hängen nicht voneinander ab.

| Provider | Nativer Toolname | Interaktiv | Nicht-interaktiv (belegt) | Capability |
|---|---|---|---|---|
| `Claude` | `AskUserQuestion` | strukturiertes Multiple-Choice-Event an den Client | unter `claude -p` versteckt, wenn niemand antworten kann; `--permission-prompts none` entfernt es; Aufruf wird auto-dismissed, blockiert nicht | `true` (mit Degradation) |
| `Opencode` | `question` | Permission-Action `question`; `build`/`plan` erlauben Fragen, `general`/`explore` verweigern sie | `opencode run` hat keinen Antwortenden: `ask`-Requests werden automatisch abgelehnt, kein Hängen | `true` (mit Degradation) |
| `Gemini` (gemini-cli) | `ask_user` | Frage-Dialog (choice/text/yesno, optional Multi-Select) | headless (`-p`) verweigert die Policy-Engine `ask_user` per Default, kein Hängen | `true` (mit Degradation) |
| `Gemini` (antigravity) | `ask_user` unverifiziert | — | — | `[LIVE-OFFEN]` — Relay als Default bis zur #860-Probe |
| `KimiCode` | `AskUserQuestion` nur im Built-in-Katalog | Katalog-Eintrag, Verhalten nicht belegt | nicht belegt | `false` — Katalogtäuschung, keine Verhaltens-Evidenz |
| `Continue`, `Copilot`, `Mammouth`, `Codex`, `ZCode` | kein verifizierter Frage-Tool | — | — | `false` |

Degradationsregeln:

- Reihenfolge der Kanäle: natives Tool → `main_chat`-Relay (fenced `ask-user`-Block) → Prosa
  (klar als LAST RESORT gelabelt).
- **Subagent-Position:** In gespawnten Subagenten ist das native Tool nicht verfügbar. Das
  Template versucht es dort nie, sondern nutzt sofort den Relay-Block.
- Ein fehlgeschlagener, verweigerter, auto-dismissed oder leerer nativer Aufruf führt zu
  genau **einer** Degradation: kein Retry, kein Warten, kein Polling, keine erfundene Antwort,
  kein erfundener Tool-Aufruf. Die gemeinsame Rule `ask-user-default` gilt für alle Rollen
  und die sie referenzierenden Rules (`brainstorming-gate`, `spec-plan-workflow`,
  `lifecycle-tasks`, `plan-ledger`); in der Default-Preset wird sie wie
  `agent-memory-boundary` über den Datei-Kanal (`SKILL.md` + Lazy-Pointer) ausgeliefert,
  damit die geteilte `AGENTS.md` unter dem Codex-Hard-Cap bleibt.
- Der Relay-Block beendet den Turn; die Antwort kommt als neue Nutzer-Nachricht. Nur bei
  Background-Dispatch-Providern endet der Turn mit `HANDOFF_STATE: waiting` (AC-1176-2);
  synchron ist der Relay-Block die Turn-Antwort ohne Waiting-Platzhalter (#506).
- **Antigravity-Surface (OQ-4):** Der unverifizierte Toolname bleibt als kanonischer Token
  `AskUserQuestion` im Frontmatter (Capability ist provider-weit, OQ-3a); die Laufzeit nutzt
  bis zur #860-Probe den Relay als Default. Gepinnt durch
  `test_antigravity_surface_stays_live_open`.
- `multi_select`/`free_text` sind `true` | `false` | `null` (unbekannt): `false` degradiert
  das Feld auf `false` und nennt die Einschränkung im Fragetext; `null` wird versucht und bei
  Tool-Fehler einmal degradiert.

### Subagent-Controls (#1531)

Opt-in Frontmatter-Felder für gespawnte Subagenten, dokumentiert unter
https://code.claude.com/docs/en/sub-agents (retrieved 2026-11-30). Jede Mechanik
hat ihr eigenes Capability-Flag in `config/provider-capabilities.yaml` (Default
`false`); ohne Opt-in bleibt der Agent-Render byte-identisch. Werte kommen pro
Rolle aus `project.yaml`-Overrides oder `role-defaults.yaml` mit der üblichen
Präzedenz: Projekt-Override > Role-Default > nicht gesetzt.

| Flag | Feld | Mechanik |
|---|---|---|
| `subagent-disallowed-tools-agent` | `disallowedTools` | Worker bekommen `Agent` gemerged (technische Anti-Recursion statt Prompt-only), ohne Duplikate |
| `subagent-max-turns` | `maxTurns` | Runaway-Schutz: maximale agentische Turns (positive Ganzzahl) |
| `subagent-effort` | `effort` | Kosten-Tuning: `low` \| `medium` \| `high` \| `xhigh` \| `max` (verfügbare Stufen sind modellabhängig) |
| `subagent-skills` | `skills` | Skill-Inhalte beim Start in den Subagenten-Kontext preloaden |
| `subagent-omit-claude-md` | `omitClaudeMd` | Schlanker Worker-Kontext: kein User-/Projekt-/lokales `CLAUDE.md` beim Start |

Projekt-Keys (Schema in `config/project-config.schema.json`): `max-turns-overrides`,
`effort-overrides`, `subagent-skills-overrides`, `omit-claude-md-overrides` — je
Rolle → Wert. Role-Defaults: `max_turns`, `effort`, `subagent_skills`,
`omit_claude_md`.

**Worker-Klassifikation** (nur für `disallowedTools: Agent`): ein Worker ist jede
Rolle außer denen in `role-defaults.yaml::subagent_controls.dispatcher_roles`
(dem Entry-Point, der legitim delegiert) **und** außer Rollen, deren Template
`Agent` selbst in `tools` deklariert (sie delegieren per Deklaration; ihnen das
Tool zu verbieten ergäbe einen widersprüchlichen Render). Das ist
Rollen-Metadaten, nie ein Provider-Name; ohne diese Metadaten ist die Mechanik
inert (fail-safe, damit der Entry-Point nie sein Dispatch-Tool verliert). Der
Step hängt am transform-Key `inject-subagent-controls`
(`config/ai-providers.yaml`) plus dem jeweiligen Capability-Flag; nur ein
echtes Bool `true` aktiviert.

### OpenCode v2 Mechaniken (#1534)

Opt-in Mechaniken der OpenCode-Oberfläche, dokumentiert unter
https://opencode.ai/docs/permissions, /build/plugins/server/, /skills, /agents,
/commands, /config und /mcp-servers (retrieved 2026-11-30). Jede Mechanik hat
ihr eigenes Capability-Flag in `config/provider-capabilities.yaml` (Default
`false` auf allen Providern); ohne Opt-in bleibt der Output byte-identisch.
Nur ein echtes Bool `true` aktiviert (`provider_capability_flag_enabled`).

| Flag | Artefakt | Mechanik |
|---|---|---|
| `opencode-permission-external-directory` | Agent-Frontmatter | `permissions[]` erhält `{action: external_directory, resource: "*", effect: deny}` (Harness-Default ist allow) |
| `opencode-plugin-hook-execute-after` | Gate-Plugin | registriert `ctx.tool.hook("execute.after")` (observe-only) |
| `opencode-plugin-hook-shell-create-before` | Gate-Plugin | registriert `ctx.shell.hook("create.before")` (observe-only) |
| `opencode-plugin-hook-session-compaction` | Gate-Plugin | registriert `ctx.session.hook("compaction")` (observe-only, setzt nie `result`) |
| `opencode-plugin-hook-session-context` | Gate-Plugin | registriert `ctx.session.hook("context")` (read-only) |
| `opencode-plugin-hook-session-prompt` | Gate-Plugin | registriert `ctx.session.hook("prompt")` (read-only, ändert nie den Prompt) |
| `opencode-skill-autoinvoke-metadata` | SKILL.md | `metadata.opencode/autoinvoke` aus `skill-autoinvoke` |
| `opencode-skill-disable-model-invocation` | SKILL.md | `disable-model-invocation` aus `skill-disable-model-invocation` |
| `opencode-agent-hidden` | Agent-Frontmatter | `hidden` aus `agent-frontmatter.<role>.hidden` |
| `opencode-agent-color` | Agent-Frontmatter | `color` (`#rrggbb`) aus `agent-frontmatter.<role>.color` |
| `opencode-agent-steps` | Agent-Frontmatter | `steps` aus `agent-frontmatter.<role>.steps` (gewinnt gegen den Rollen-Default) |
| `opencode-command-subagent` | Command-Frontmatter | `subagent` aus `command-frontmatter.<stem>.subagent` |
| `opencode-command-model-variant` | Command-Frontmatter | `model` inkl. `#variant` aus `command-frontmatter.<stem>.model` |
| `opencode-config-instructions` | `opencode.json` | managed den Top-Level-Key `instructions` aus `instructions` (Dateien, Globs, HTTP(S)-URLs) |
| `opencode-mcp-protocol` | `mcp.servers.<name>` | `protocol` (`auto`\|`legacy`\|`2026-07-28`) aus der Katalog-Connection |

Bereits vorher unconditional umgesetzt (kein neues Flag, bestehende AC-Tests):
Agent-`steps` aus Template/Rollen-Defaults, Agent-`model#variant` und MCP-`timeout`.
Ein konfigurierter Options-Wert ohne sein Flag oder mit ungültigem Wert erzeugt
eine WARNING statt stillem Verwerfen. Projekt-Options-Keys (Schema in
`config/project-config.schema.json`): `instructions`, `agent-frontmatter`,
`command-frontmatter`, `skill-autoinvoke`, `skill-disable-model-invocation`.

### Claude Code

Vollständiger Output — keine Einschränkungen:
- `.claude/agents/*.md` — alle generierten Agenten
- `CLAUDE.md` — managed block wird bei jedem sync aktualisiert
- `.claude/rules/*.md` — Rules (auto-geladen in jeden Agenten-Kontext)
- `.claude/hooks/*.sh` — Hooks (registriert in `.claude/settings.json`)
- `.claude/settings.json` — Skeleton + Hooks-Section

**Nutzer-Freigabepfad (Approval-Relay):** Blockt der Auto-Mode-Classifier eine
Approve-Aktion (z. B. den Dokument-Status `APPROVED` setzen), ist der manuelle
Pfad: `/permissions` → Abschnitt „Recently blocked" → Eintrag mit `r` erlauben
und die Aktion erneut ausführen. `approval.mode: delegated` ändert nur die
Konvention im Repo, nicht dieses Harness-Gate.

### Gemini CLI

- `.gemini/agents/*.md` — generierte Agenten (gleicher Markdown-Body wie Claude)
- `AGENTS.md` — Kontext-Datei (managed block, bei jedem sync aktualisiert); geteilt mit Opencode
- `.gemini/settings.json` — Skeleton (einmalig angelegt); MCP wird bei jedem sync eingetragen
- `.gemini/commands/*.toml` — Slash-Commands (aus `commands/` transformiert, `.md` → `.toml`)
- `.agents/hooks/*.sh` — **generierte** Hook-Spiegel aus `hooks/1-generic/` (committed; nie direkt editieren — Registrierung via `.agents/hooks.json`, siehe Hooks-Hinweis)
- `.gemini/rules/*.md` — Rules (Gemini CLI besitzt ein natives Rules-Verzeichnis, `has_rules: true`)
- `.gemini/skills/<rule>/SKILL.md` — Lazy-Rules im Default-Profil. Mit `surface-profile: antigravity`
  wandert das Ziel auf **`.agents/skills`** (Discovery-Overlay) und wird damit mit Codex geteilt —
  siehe [Geteiltes Skills-Verzeichnis](#geteiltes-skills-verzeichnis-agentsskills)

> **Hooks-Spiegel — kanonisch vs. generiert:** `hooks/1-generic/` (plus `0-external/`,
> `2-platform/`) ist die **einzige kanonische Quelle**. `.agents/hooks/` — wie jedes andere
> Provider-Hook-Verzeichnis — ist **generierter Output** von `sync.py` für den
> Gemini/Antigravity-Vertrag und wird **nie direkt editiert**; eine Änderung dort geht beim
> nächsten Sync verloren. Der Ordner bleibt bewusst **committed** (kein Gitignore-Eintrag):
> der Provider-Vertrag soll ohne lokalen Sync-Lauf lesbar sein — das macht ihn nicht zur
> Quelle. Drift wird geprüft, nicht per Auge: `scripts/lib/consistency/hook_drift.py`
> (`hooks.stale-deployed-version`, `hooks.enabled-but-missing-file`,
> `hooks.enabled-but-not-registered`), `python3 scripts/sync.py --check` und die generierten
> Datei-Hashes (`.meta-config/generated-file-hashes.json`). Die Quelle trägt
> `# version:`/`# changelog:`, damit die Versions-Drift der Kopie sichtbar wird.

> **Hooks (issue #674 Phase 3.1):** agent-meta spiegelt Hooks für Gemini über
> `hook_protocol: antigravity-hooks-json` — den **verifizierten Antigravity-Vertrag**
> (antigravity.google/docs/hooks): Registrierung in `.agents/hooks.json` (dokumentierter
> AGY-Workspace-Ort, NICHT `.gemini/`), Skripte in `.agents/hooks/`, Events
> PreToolUse/PostToolUse/PreInvocation/PostInvocation/Stop, camelCase-Payload
> (`hookEventName`, `toolCall.{name,args}`) und `{"decision": "deny", "reason"}`-JSON
> statt Exit-Code-2. Jeder registrierte Hook läuft dadurch durch den Übersetzungs-Adapter
> `hooks/1-generic/antigravity-json-adapter.sh` (AGY-Payload → Claude-Vertrag, Tool-Namen
> normalisiert, deny-JSON). Runtime-Ausführung = P6 real-repo-test.
>
> **Opt-in Antigravity-Mechaniken (#1535):** `SessionStart`, `Stop`, `PreInvocation` und
> `PostInvocation` registriert agent-meta nur, wenn ein Hook sie deklariert und das
> Capability-Flag gesetzt ist (`hook-session-start`, `hook-stop`, `hook-pre-invocation`,
> `hook-post-invocation`); der Adapter übersetzt Stop-Block → `decision: continue` und
> SessionStart-Kontext → `injectSteps`. Weitere Opt-in-Flags:
> `antigravity-plugin-export` (verwaltetes `.agents/plugins/<slug>/`, wirksam nur im
> Profil `antigravity`; `plugin.json` plus opt-in `antigravity-plugin-skills` für
> `skills/**` und `antigravity-plugin-mcp` für `mcp_config.json`; Rules, Hooks und
> Agents bleiben bewusst ungebündelt: doppelte Injektion/Ausführung bzw.
> undokumentierte Konfliktpriorität; Doku: https://antigravity.google/docs/plugins,
> https://antigravity.google/docs/build-plugins, abgerufen 2026-12-13) sowie
> `antigravity-agent-main-agent`,
> `antigravity-agent-subagent`, `antigravity-agent-command-execution-policy`
> (`mainAgent`/`subagent`/`commandExecutionPolicy` aus
> `provider-options.Gemini.subagent-fields.<rolle>`, nur im Profil `antigravity`).
> Quellen: https://antigravity.google/docs/hooks,
> https://antigravity.google/docs/plugins,
> https://antigravity.google/docs/subagents (abgerufen 2026-11-30). Details:
> `docs/providers/gemini-cli.md`.
>
> **Cross-Provider-Interplay:** Ist zusätzlich Codex aktiv und
> `gitignore.ignore-provider-dirs: true` in `project.yaml` gesetzt, ignoriert
> Codex' Provider-Root `.agents/` das gesamte Verzeichnis — Projekte, die
> beides kombinieren, müssen `gitignore.exceptions: ['.agents/']` setzen
> (Exceptions invertieren die Root-Emission in `scripts/lib/gitignore.py`).

> **AGENTS.md vs. natives GEMINI.md — nicht verwechseln:**
> agent-meta schreibt Geminis Projekt-Kontext in `AGENTS.md` (`context_file: AGENTS.md` in
> `config/ai-providers.yaml`), NICHT in eine `GEMINI.md`. Gemini CLI unterstützt *zusätzlich*
> nativ ein eigenes, hierarchisches `GEMINI.md`-Konzept (global `~/.gemini/GEMINI.md` →
> Workspace → JIT beim Datei-Zugriff), mit `@./pfad/datei.md`-Imports (siehe
> `docs/providers/gemini-cli.md`). Dieses GEMINI.md wird von agent-meta **nicht** generiert
> oder verwaltet. Wer den agent-meta-Kontext über Geminis native Ladehierarchie einbinden
> möchte, referenziert die verwaltete Datei per `@./AGENTS.md` in einer eigenen GEMINI.md.

**Frontmatter-Unterschiede zu Claude:**
- `permissionMode` wird entfernt (nicht unterstützt)
- `memory` wird entfernt (nicht unterstützt)
- `model` bleibt erhalten

### Continue

Continue unterscheidet klar zwischen **Agents** und **Rules**:

- `.continue/agents/<rolle>.md` — Custom Agents mit minimalem Frontmatter (`name`, `description`, `alwaysApply: false`)
- `.continue/rules/project-context.md` — Projekt-Kontext als Rule (`alwaysApply: true`), immer geladen
- `.continue/config.yaml` — Skeleton (nur einmalig angelegt, nicht überschrieben)

**Agents** (`alwaysApply: false`) werden explizit per Name aufgerufen.
**Rules** (`alwaysApply: true`) werden automatisch in jeden Kontext geladen.

Das Continue-Frontmatter-Schema für Agents/Rules:
```yaml
---
name: developer           # Anzeigename
description: "..."        # Beschreibung (für Agent-Auswahl durch das Modell)
alwaysApply: false        # false = explizit aufrufen; true = immer geladen
# globs: ["**/*.ts"]     # optional: nur bei passenden Dateien aktivieren
---
```

### GitHub Copilot

Schlanker Provider — dateibasierte Agenten, Rules und Prompt-Commands, keine Hooks/Settings.

- `.github/copilot/agents/*.md` — generierte Agenten (werden automatisch geladen)
- `.github/copilot/COPILOT.md` — Kontext-Datei (managed block, bei jedem sync aktualisiert)
- `.github/copilot/rules/*.md` — Rules (`has_rules: true`)
- `.github/prompts/*.prompt.md` — Slash-Commands (`commands: true`, issue #807): VS Code /
  GitHub Copilot reusable prompt files, im Chat als `/name` aufrufbar; Format `markdown`,
  Ziel-Extension `.prompt.md`. Zuvor fälschlich als `commands: false` deklariert (Audit P-6).
- `.vscode/mcp.json` — Agent-Mode-MCP (issue #674 Phase 3.3): VS Code-eigenes
  Settings-Shape (Top-Level `{"servers": {...}}`, Format-Writer `vscode-settings`).
  Committed mit `${env:VAR}`-Platzhaltern (VS Code expandiert sie nativ) — **kein
  Secrets-File** (Codex-Präzedenz). `.vscode/` ist bewusst KEIN Provider-Root
  (geteiltes Editor-Verzeichnis).

**Fähigkeiten (`config/provider-capabilities.yaml`):**
- Keine native Subagent-Dispatch-API und keine parallele Ausführung — Delegation erfolgt
  text-basiert per `@agent`-Mention, sequentiell.
- Handoff als YAML-Text-Block (kein JSON-Envelope).

**Frontmatter:** reduziert auf `name`, `description`.

### Mammouth Code

CLI-first Tool mit Plan- (read-only) und Build-Modus (Ausführung). Als Provider konservativ
konfiguriert — nur belegte Fähigkeiten sind aktiviert.

- `.mammouth/agents/*.md` — generierte Agenten (dateibasiert, kein Session-Bootstrap nötig)
- `MAMMOUTH.md` — Kontext-Datei (managed block, bei jedem sync aktualisiert; nutzt das
  gemeinsame `AGENTS.project-template.md`)
- Rules: eingebettet in `AGENTS.md`, Lazy-Rules als `.mammouth/skills/<rule>/SKILL.md`
  (`has_rules: false`; das frühere `.mammouth/rules/` wurde nie gelesen und wird beim Sync
  über seine Managed-Indizes entfernt, IC-15 Nr. 9)
- Hooks: `has_hooks: false`, kein `hooks_dir` (S-M1, #1417: keine dateibasierte Hook-Oberfläche
  belegt). sync.py spiegelt keine Hook-Skripte (#630-Muster); das separate `mammouth.json`
  wird als Skeleton angelegt

**Commands (issue #807):** Mammouth setzt `commands: true`, `has_commands: true` und emittiert
generierte Commands nach `.mammouth/commands/*.md` (`commands_dir` / `commands_ext: .md` /
`commands_format: markdown`). Mammouth ist ein OpenCode-Fork; das Runtime-Binary dokumentiert
*"Add `.md` files to `.mammouth/commands/` for reusable prompts"* mit `$ARGUMENTS`. Zuvor stand
`commands: false`, was die reale Command-Oberfläche untertrieb. Der Sync ist rein key-getrieben
(`scripts/lib/commands.py::sync_commands_for_provider`) — kein Provider-Name-Branch.

**Fähigkeiten (`config/provider-capabilities.yaml`):**
- `hooks: true` — belegt durch `has_hooks: true` + `hooks_dir` in `config/ai-providers.yaml`.
- Keine verifizierte/dokumentierte native Subagent-Dispatch-API und keine verifizierte
  parallele Ausführung (konservativ auf `false`) — Delegation text-basiert per
  `@agent`-Mention, sequentiell, YAML-Text-Block-Handoff.
- Modell-Effort-Level (extended thinking) sind modellabhängig: nicht jedes
  Mammouth-Modell unterstützt Effort-Stufen — vor einer Empfehlung pro Modell
  verifizieren.
- MCP-Integration ist in `config/ai-providers.yaml` (noch) nicht konfiguriert (`mcp-config: {}`).

**Frontmatter:** reduziert (`model`).

> Hintergrund zur konservativen Konfiguration: Ohne Einträge in
> `provider-capabilities.yaml`, `provider-bootstrap.yaml` und `delegation-syntax.yaml` würde
> Mammouth beim Sync still degradiert — sämtliche `PAL_*`-Delegations-Syntax würde entfernt und
> `bootstrap_required`/`subagent_dispatch` defaulteten stumm auf `false`. Die Einträge machen
> dieses Verhalten explizit statt implizit.

### Codex (OpenAI Codex CLI)

TOML-nativer Provider — Agenten als TOML-Dokumente mit nativem Dispatch (Details:
`docs/providers/codex.md`).

- `.codex/agents/*.toml` — generierte Agenten (`codex-toml`-Transform:
  `name`/`description`/`model`/`sandbox_mode`/`developer_instructions`, auto-geladen)
- `AGENTS.md` — Kontext-Datei (managed block, bei jedem sync aktualisiert; geteilt
  mit Gemini/Opencode/ZCode/KimiCode)
- `rules/` — Rules im Projekt-Root (`has_rules: true`; `.rules`-Naming = offener P6-Check)
- `.agents/skills/` — Skills-Kanal (Codex liest user → repo → directory); **geteilt** mit
  Gemini unter `surface-profile: antigravity`, siehe
  [Geteiltes Skills-Verzeichnis](#geteiltes-skills-verzeichnis-agentsskills)
- Dispatch via native `spawn_agent`/`wait_agent`-Toolcalls, JSON-Handoff;
  `.codex/hooks/` ist nur reserviert — **keine Hook-Spiegelung** (Payload-Deviations +
  Hash-Trust-Review, #630-Muster); MCP in `.codex/config.toml`
  (Format-Writer `codex-toml-mcp` landet mit dem P3-Commit, vorher warn+skip)

### ZCode (zcode.z.ai)

Offizieller Z.ai GLM-5.3-Harness (ADE) — Agent-Definitionen als Dateien, konsumiert
via Bootstrap-Injection (Gemini-Postur; Details: `docs/providers/zcode.md`).

- `.zcode/agents/*.md` — generierter Definition-Store (`model` pro Rolle injiziert:
  `glm-5.3`/`glm-5.3-flash`); Workspace-Auto-Load = offener P6-Real-Repo-Test
- `AGENTS.md` — managed block **plus Session-Start-Bootstrap-Block** (Roster-Registrierung
  im Prompt — einziger weiterer Provider mit Bootstrap-Block neben Gemini)
- `.zcode/config.json` — Workspace-Settings; MCP unter dem verschachtelten Key
  `mcp.servers` (Format-Writer `zcode-json` landet mit dem P3-Commit, vorher warn+skip)
- Dispatch via `Agent`-Toolcall (Legacy-Alias `Task`), Backgrounding statt verifizierter
  Parallelität, YAML-Text-Block-Handoff; **keine Hooks** — Projekt-Hooks werden vom
  Harness ignoriert (`config_project_hooks_ignored`)

### Kimi Code (Moonshot AI)

Markdown-first Provider mit Auto-Discovery — kein Session-Bootstrap nötig
(Details: `docs/providers/kimi-code.md`).

- `.kimi-code/agents/*.md` — generierte Agenten (Default-Transform-Pfad: `model: inject`
  + Strip-Set; Auto-Discovery `explicit > project > extra dirs > user > plugin > built-in`)
- `AGENTS.md` — Kontext-Datei (managed block, konkatenierte Subdir-Dateien wie Codex)
- `.kimi-code/mcp.json` — MCP (`mcpServers`-JSON, wire-identisch zum `claude-settings`-Branch
  wiederverwendet; Secrets via `bearerTokenEnvVar`/`env`-Indirektion)
- `.kimi-code/skills/` — Skills (`<name>/SKILL.md` oder flat `.md`)
- Dispatch via `Agent` + `AgentSwarm`-Fan-out (bis 128 Items), YAML-Text-Block-Handoff;
  Hooks (20 Events) nur user-level `~/.kimi-code/config.toml` `[[hooks]]` — keine
  Projekt-Hook-Generierung; Pfade systematisch `.kimi-code/`, **nie `.agents/`**

---

## Konfiguration

### Multi-Provider aktivieren

```json
{
  "ai-providers": ["Claude", "Gemini", "Continue"]
}
```

Nur bekannte Provider werden verarbeitet. Unbekannte Werte werden stillschweigend ignoriert.

### Legacy (weiterhin unterstützt)

```json
{
  "ai-provider": "Claude"
}
```

### Nur Gemini (ohne Claude)

```json
{
  "ai-providers": ["Gemini"]
}
```

**Hinweis:** Rules werden für alle Provider mit `has_rules: true` generiert (Claude →
`.claude/rules/`, Gemini → `.gemini/rules/`, Continue → `.continue/rules/`, Copilot →
`.github/copilot/rules/`; Opencode, Mammouth, Codex, ZCode und Kimi Code betten
Rules in `AGENTS.md` ein, Lazy-Rules landen als Skills im jeweiligen `skills_dir`). Hooks werden für Provider mit `has_hooks: true` UND verifiziertem
`hook_protocol` gespiegelt (Claude → settings.json-Registrierung; Gemini →
`antigravity-hooks-json`, Registrierung in `.agents/hooks.json` via Übersetzungs-Adapter) —
Codex reserviert lediglich `.codex/hooks/`, spiegelt aber keine Hooks (kein `hook_protocol`,
#630-Muster).

### Provider-Isolation (default ON)

Bei mehr als einem aktiven Provider sperrt `sync.py` jeden Provider gegen die
Verzeichnisse der anderen ab (`isolation-dirs` je Provider-Eintrag): Claude über
`permissions.deny` in `Tool(specifier)`-Form (`Read(<glob>)`/`Edit(<glob>)`;
nackte Globs matchen in Claude Code nur Tool-Namen), Opencode über `permission`
(v1) bzw. `permissions[]`-Tripel (v2), Gemini über eine TOML-Policy, Continue
über eine Soft-Rule. Opencode wendet Agent-Regeln nach der globalen Config an
(last match wins), daher wiederholen generierte Agenten die Isolations-Denys in
ihrem eigenen Frontmatter und emittieren auf v1 kein pauschales `read: allow`
(OpenCode-Default; erhält den eingebauten `*.env`-Ask). Die Isolation ist
**standardmäßig aktiv**; `provider-isolation: disabled` ist der explizite
Opt-out.

Rollen mit Fremd-Analyse-Bedarf (z.B. `claude-expert`) behalten lesenden Zugriff
über `provider-isolation-exceptions` (Rolle → Fremd-Verzeichnisse):

```yaml
provider-isolation-exceptions:
  claude-expert:
    - .claude/
  opencode-expert:
    - .opencode/
    - opencode.json
```

Eine Ausnahme macht das Verzeichnis **read-only**: Lesen erlaubt, Schreiben
bleibt verweigert. Die Rollen-Map deklariert dabei die besitzende Experten-Absicht,
die Durchsetzung ist aber auf JEDEM Mechanismus provider-weit (Claude
`settings.json`, Opencode `permission`-Map / `permissions[]`-Tripel, Gemini-TOML,
Continue-Soft-Rule) — die Permission-Flächen sind provider-weit, ein
Opencode-v2-Tripel scoped eine Aktion, keine Rolle. Per-Rollen-Durchsetzung ist
ein dokumentiertes Follow-up für Provider mit agent-scoped Permissions.

**Private Pfade** (`isolation-private-paths` in `config/ai-providers.yaml`:
Agent-Memory, lokale Settings, Managed State) sind nie Analyse-Subjekt und
behalten den vollen Read+Write-Deny auch unter einem exempten Eltern-Verzeichnis
(siehe `rules/1-generic/agent-memory-boundary.md`).

**Datei-Globs auf OpenCode v2:** `**/X` matcht eine Datei `X` in der Projektwurzel
nicht (reproduziert mit OpenCode 2.6.6). Datei-Einträge werden deshalb als `X` und
`**/X` geschrieben (global und im Agent-Frontmatter). Die v1-`permission`-Map nutzt
weiterhin nur `**/X`; ihr Root-Verhalten ist ungeprüft.

#### Konflikt: Managed-Block-Regeneration unter Isolation (#1695)

Bei aktiver Provider-Isolation verweigert Claude den direkten Zugriff auf
`AGENTS.md` (`Read(**/AGENTS.md)` / `Edit(**/AGENTS.md)` in
`.claude/settings.json`). Ableitete Werte im agent-meta-Managed-Block
(`<!-- agent-meta:managed-begin --> … <!-- agent-meta:managed-end -->`) von
generierten Kontextdateien würden dadurch ohne manuellen Nutzerschritt veralten.

Der freigegebene, enge Pfad ist der CLI-Befehl:

- `python3 scripts/sync.py --regenerate-managed-blocks` (bzw. `python`,
  `scripts/sync.py` oder `.agent-meta/scripts/sync.py`) rendert den Managed Block
  aus der aktuellen Config/Templates/Variablen neu und schreibt **nur** diesen
  Block in bereits existierende generierte Kontextdateien. Bytes außerhalb der
  Marker und alle fremden Dateien bleiben unverändert; fehlende Dateien oder
  Dateien ohne vollständige Marker werden nie angelegt oder überschrieben; es
  gibt keine Pfad-/Inhalts-CLI-Argumente.
- `python3 scripts/sync.py --check-managed-blocks` ist das rein lesende
  Drift-Gate (Exit 1 bei veraltetem Block) für CI und Selbstprüfung.

Auflösung je Provider, ohne die Isolation aufzuweichen:

- **Claude:** `.claude/settings.json` erhält exakte `Bash(python[…] …)`
  Allow-Einträge für `--regenerate-managed-blocks` und den vollen Sync (siehe unten;
  Root-Pfad `scripts/sync.py` nur im Self-Host; verwaltet im Companion-State
  `.claude/agent-meta-state.json`, Namespace `claude-allow`; bestehende
  User-Allow-Einträge bleiben erhalten und werden nicht dupliziert). Die
  Isolation-Denys bleiben unverändert. Es gibt kein pauschales `Bash(*)` und
  kein `Edit`/`Read`-Allow auf `AGENTS.md`; neue Projekte erhalten die Einträge
  über `templates/configs/CLAUDE.settings-template.json`.
- **Opencode:** Delegierte Worker-Rollen mit deklariertem `Bash` (z. B.
  `developer`) erhalten ihre Shell-Berechtigung weiterhin über die generierte
  Agent-Frontmatter (`permission.bash: allow` auf v1, `permissions[]`-Shell-Allow
  auf v2) — Last-Match-Wins nach dem globalen Runtime-Gate-Deny. Die
  Runtime-Gate-Plugin-Allowlist enthält delegierte Rollen, aber nicht den
  Orchestrator/Entry-Point; dieser bleibt für Shell/Edit gesperrt. Die
  Isolation-Denys für fremde Provider-Pfade bleiben aktiv.

##### Voller Sync per `/update-meta` (#1735)

Claude erhält zusätzlich Allows für den normalen, schreibenden Sync, jeweils mit
`python` und `python3`. Consumer-Projekte erhalten ausschließlich den Submodul-Pfad
`.agent-meta/scripts/sync.py`, denn ein `scripts/sync.py` in ihrer Wurzel wäre ein
eigenes, ungeprüftes Skript:

- `python3 .agent-meta/scripts/sync.py`
- `python3 .agent-meta/scripts/sync.py --config .meta-config/project.yaml`
- `python3 .agent-meta/scripts/sync.py --only-variables`

Die Einträge enthalten keine Wildcards; `--dry-run`, `--force`, `--restore` usw. sind
nicht freigegeben. Die Edit-/Read-Denys bleiben unverändert; `sync.py` ist der
vorgesehene Schreiber der generierten Dateien.

Was ein Eintrag abdeckt, entscheidet der Matcher von Claude Code, nicht die
Zeichenfolge allein ([Doku](https://code.claude.com/docs/en/permissions)):

- Verkettungen (`&&`, `;`, `|` …) werden zerlegt; jeder Teilbefehl braucht eine eigene
  Freigabe oder muss als rein lesend gelten.
- `cd` in ein Verzeichnis innerhalb des Arbeitsbereichs gilt als rein lesend. Der
  relative Pfad kann danach auf ein anderes `sync.py` zeigen.
- Wrapper wie `timeout`, `time`, `nice` und `nohup` werden vor dem Abgleich entfernt.
- Umleitungsziele prüft Claude Code getrennt vom Befehl.

Grenzen:

- Projekt-Allows greifen erst nach bestätigtem Workspace-Trust.
- `autoMode.classifyAllShell` hebt Bash-Allows auf; der Classifier entscheidet dann wieder.
- Eine aktive Sandbox kann Schreibzugriffe unabhängig davon blockieren.
- Die Einträge entstehen durch den Isolation-Sync (ab zwei aktiven Providern) bzw.
  aus dem Settings-Template neuer Projekte. Bestehende Projekte brauchen dafür
  einen ersten, manuell gestarteten Sync.
- Der `orchestrator-guard`-Hook gilt zusätzlich: Im Strict-Modus bleibt der Befehl im
  Main Chat trotz Allow blockiert und muss über den `orchestrator` laufen.
- Nicht live im Auto Mode getestet.
- Self-Hosting (ADR-0022): Nur wenn das Framework-Verzeichnis selbst die Projekt-Wurzel
  ist, schreibt der Isolation-Sync zusätzlich dieselben Formen für `scripts/sync.py`.
  Das Settings-Template enthält sie nicht. Akzeptiertes Risiko: Ein Agent oder
  injizierter Prompt kann `scripts/sync.py` oder importierte Module ändern und den
  vollen Sync danach ohne Classifier- oder Mensch-Freigabe starten. Die Freigabe gilt
  nur für Claude Code; OpenCode-Topologie, Strict-Gate und `opencode.json` bleiben
  unverändert. Der erste Sync im Ursprungsrepo muss manuell laufen.
- Ein früher aus dem Template kopierter Root-Eintrag gilt als Nutzer-Eintrag und bleibt
  stehen; Consumer entfernen ihn bei Bedarf von Hand.

Manueller Weg bei Ablehnung: Der Nutzer führt den Befehl selbst aus (`! python3
scripts/sync.py`, im Consumer `! python3 .agent-meta/scripts/sync.py`) oder
ergänzt in `~/.claude/settings.json` eine Regel unter `autoMode.allow` (Liste mit
`"$defaults"` als erstem Eintrag, sonst entfallen die Standardregeln).
`autoMode` in Projekt-Settings wird vom Classifier ignoriert.

---

## Kontext-Dateien

### `CLAUDE.md` (Claude)

- Einmalig angelegt via `templates/configs/CLAUDE.project-template.md` (bei `--init`)
- Managed block (`<!-- agent-meta:managed-begin/end -->`) wird bei **jedem sync** aktualisiert
- Rest der Datei: manuell gepflegt, wird nie überschrieben

### `AGENTS.md` (Gemini, Opencode, Codex, ZCode, KimiCode; Vorlage für Mammouth)

- Einmalig angelegt via `templates/configs/AGENTS.project-template.md`
- Managed block wird bei **jedem sync** aktualisiert
- Von Gemini, Opencode, Codex, ZCode und KimiCode gemeinsam genutzt (provider-neutrale Kontext-Datei);
  Mammouth nutzt dasselbe Template für seine `MAMMOUTH.md`
- Kein `--init` nötig — wird beim ersten normalen sync angelegt
- **Nicht** identisch mit Geminis nativem `GEMINI.md` (siehe Gemini-CLI-Hinweis oben)

### `.continue/rules/project-context.md` (Continue)

- Einmalig angelegt via `templates/configs/CONTINUE.project-template.md`
- Managed block wird bei **jedem sync** aktualisiert
- Kein `--init` nötig — wird beim ersten normalen sync angelegt

### `.continue/config.yaml` (Continue)

- Einmalig als Skeleton angelegt (nur Kommentare)
- **Wird nie überschrieben** — eigene Continue-Konfiguration bleibt erhalten
- Enthält Hinweis auf `.continue/rules/`

### External-Tool-Rule-Content

Rule-Content aus `config/plugin-catalog.yaml` (`kind: cli-tool`-Einträge, z.B. für lokal installierte CLI-Tools wie `graphify`) wird nach dem gleichen Muster wie MCP-Server-Rules eingebettet: für Provider mit `has_rules: true` wird eine eigene Datei `.claude/rules/tool-<name>.md` geschrieben; für Opencode wird der Content direkt in den managed block von `AGENTS.md` eingebettet. Das Layout und die Versioning folgen exakt dem bestehenden MCP-Rule-Embed-Mechanismus (`scripts/lib/context.py`).

---

## Kontext-Topologie: `context_file.topology` (`unified` / `per-provider`)

> Trace-Anker: `SPEC-CONTEXT-FILE-MODES-2026-09-13` (Status APPROVED, 2026-09-14).
> System-Design: `docs/specs/2026-09-13-context-file-modes-system-design.md`.

### Zwei unabhängige Achsen

Der `context_file`-Block trägt **zwei** Schalter, die nicht verwechselt werden dürfen:

| Key | Achse | Werte | Default |
|---|---|---|---|
| `context_file.mode` | **Dichte** (Größe/Kompression, Issue #540) | `full` \| `compact` | `full` |
| `context_file.topology` | **Topologie** (eine gemeinsame Datei vs. Kern + Adapter) | `unified` \| `per-provider` | `unified` |

`mode` beeinflusst, **wie** der managed block gerendert wird; `topology` beeinflusst,
**wo** er landet (eine gemeinsame Datei oder kanonischer Kern + provider-native Kanäle).
Beide Werte sind unabhängig kombinierbar.

### Default: `unified`, **nicht persistiert**

- Fehlt `context_file.topology` — oder ist der Wert nicht-String, außerhalb des Enums
  oder der `context_file`-Block kein Mapping — löst der Resolver fail-safe auf `unified` auf.
- Der Default wird **nicht** in `project.yaml` geschrieben (`fill_defaults` persistiert ihn
  nicht; Schema-`default` + Resolver-Fail-safe). Bestehende Projekte bleiben daher **ohne
  Opt-in unverändert** — `unified` ist byte-identisch zum Bestand (ausgenommen die bereits
  vorher dokumentierte Weakest-Tier-Absenkung der geteilten `AGENTS.md`).
- `per-provider` greift ausschließlich nach explizitem Opt-in.

Resolver: `scripts/lib/providers.py::context_topology(config, provider=None)` — nie werfend,
vollständig key-/config-getrieben.

### Präzedenz (deterministisch)

```
context_file.provider-overrides.<Provider>.topology   (höchste)
        > context_file.topology
        > "unified"                                    (Default)
```

Ein Provider-Override gewinnt nur, wenn er selbst ein gültiges Enum trägt; sonst fällt die
Auflösung auf den Projektwert und danach auf `unified` zurück.

### Opt-in

```yaml
# .meta-config/project.yaml
context_file:
  topology: per-provider      # explizit — ohne diesen Key bleibt es unified
  core_file: AGENTS.md        # kanonischer Kern (Default)
  provider-overrides:
    Gemini:
      topology: unified       # Einzelfall: Gemini beim Bestand belassen
```

### Was `per-provider` rendert

- **Kanonischer Kern** in `context_file.core_file` (Default `AGENTS.md`): ein kanonisches
  Render-Ziel für alle Direkt-Leser; trägt den neutralen Render-State `GATE_NEUTRAL`
  (siehe unten) statt einer Runtime-Zusage.
- **Provider-native dedizierte Kanäle** (Adapter-Datei oder bestehender `rules_dir`-Kanal):
  nur für Provider, die dafür konfiguriert sind. Der Dispatch ist ausschließlich
  key-/capability-getrieben — nie über einen Provider-Namen.

### Kanal-Matrix (Stand Phase 2)

| Provider | Kanal in `per-provider` | Status |
|---|---|---|
| Opencode, KimiCode, ZCode | **Direkt-Leser** des Kerns (`context_file.core_file`) — keine Adapter-Datei | VERIFIED-RESEARCH |
| Claude | Adapter `CLAUDE.md` (`@AGENTS.md`-Import + managed block) | **einziger heute aktiver Adapter** (VERIFIED-RESEARCH) |
| Gemini/Antigravity (ein Provider) | **Fallback (c):** geteilter Kern `AGENTS.md` + nativer Hook-Kanal — **keine** Adapter-Datei | Fallback (c), s. u. |
| Codex, Copilot, Continue, Mammouth | schlafen (`context_adapter: false`) → bleiben Direkt-Leser des Kerns | HYPOTHESIS, Phase 2 (nicht scharfgeschaltet) |

### Claude-Adapter (aktuell aktiv)

- `config/ai-providers.yaml` setzt für Claude `context_adapter: true`,
  `context_adapter_file: CLAUDE.md`, `context_adapter_import: "@{core}"` und
  `context_adapter_import_supported: true`.
- Der gerenderte Kernverweis ist die provider-native Import-Zeile `@AGENTS.md`; ist die
  Import-Unterstützung aus oder die Syntax leer, fällt die Zeile auf einen Pointer-Satz zurück.
- Der Claude-managed-block trägt **keinen** `GATE_*`-Text. Die verbindliche Hook-Wortwahl lebt
  in der nativen Rules-Datei `.claude/rules/use-orchestrator.md`, die über den bestehenden
  Rules-Seam mit dem Claude-Tier gerendert wird. Der Adapter darf also kein `GATE_ENFORCED`
  im verwalteten `CLAUDE.md`-Block versprechen.

### Gemini/Antigravity — Fallback (c)

- **Verdict FINDING F-RULESLOC:** Kanal (a) `.gemini/rules` ist als
  Antigravity-Workspace-Rules-Lokation **widerlegt** — die offizielle Doku nennt `.agents/rules`
  (rückwärtskompatibel `.agent/rules`). Spike:
  `docs/spikes/2026-09-14-f-rulesloc-gemini-rules-channel.md`; reproduzierbares Protokoll:
  `tests/manual/f-rulesloc-gemini-rules-channel.md`.
- Konsequenz: `per-provider` beansprucht den Gemini/Antigravity-Tier **nicht** über
  `.gemini/rules`. Es gilt **Fallback (c):** geteilter Kern `AGENTS.md` + native
  Hook-Erzwingung (Prompt-Text = Dokumentation).
- Der Hook-Träger ist der verifizierte Antigravity-Vertrag
  (`hook_protocol: antigravity-hooks-json`, Registrierung in `.agents/hooks.json` via
  Übersetzungs-Adapter; siehe Hooks-Hinweis bei Gemini CLI oben). Die tatsächliche
  Runtime-Ausführung steht weiterhin unter dem P6-Real-Repo-Test — sie wird hier bewusst
  **nicht** als erbracht behauptet.
- Kein Config-Bruch, kein Rollback nötig: die Kanalentscheidung ist datengetrieben.
  **Promotion-Pfad:** Bestätigt ein späterer Real-Repo-Lauf Kanal (a), lässt sich der Tier ohne
  neue Keys über `.gemini/rules` tragen — der Seam injiziert den Tier bereits heute. Der
  Live-Real-Repo-Lauf des Protokolls ist noch offen (Follow-up aus Plan-Task 4).

### `GATE_NEUTRAL` (Kern-Render-State)

- In `per-provider` rendert der **Kern** die neutrale Variante der Gate-Regel: die Direktive
  bleibt, **ohne** Runtime-Versprechen; `a2a-delegation-gates` verweist für die Durchsetzung
  auf den Adapter bzw. den provider-eigenen Kanal.
- `GATE_NEUTRAL` ist ein **Render-State**, **kein** Runtime-Tier: es steht nicht in
  `RUNTIME_GATE_TIERS` (`scripts/lib/runtime_gate.py`); das Tier-Vokabular und die Rangfolge
  bleiben unverändert. Der Kern behauptet damit keine Erzwingung, die er nicht leisten kann.

### Adapter-Size-Guard

- `context_file.max_lines` gilt auch für Adapter-Dateien. Der Size-Guard
  (`scripts/lib/consistency/context_size.py::check_context_file_size`) zählt Adapter-Pfade
  zusätzlich und meldet eine Überschreitung **mit dem Adapter-Pfad** getrennt vom Kern.
- `context_file.oversize_acknowledged: true` unterdrückt die Warnung wie beim Kern. Geprüft
  werden nur generierte (managed-markierte) Dateien; eine fehlende Adapter-Datei ist kein Finding.

### Soft-Cap: Empfehlung, `max_lines` und Provider-Cap (#1755)

Die drei Größenangaben widersprechen sich nicht mehr:

| Stelle | Wert / Rolle |
|---|---|
| Template-Empfehlung (`CLAUDE.project-template.md`) | ≤ 200 Zeilen (Soft-Cap) |
| `context_file.max_lines` (Default) | 200; Size-Guard **und** Zeilen-Soft-Cap |
| Provider-Cap (`context_soft_cap_lines`) | Claude 200 (dokumentiert); fehlt er, gilt nur der Size-Guard |

- **Zeilen-Soft-Cap:** Ein explizit gesetztes `context_file.max_lines` ist für die
  Zeilen-Dimension von `context.over-soft-cap` maßgeblich und gewinnt über den
  Provider-Cap `context_soft_cap_lines`; der Size-Guard nutzt denselben Wert.
- **Anerkennung:** `context_file.oversize_acknowledged: true` unterdrückt neben dem
  Size-Guard auch die Zeilen-Dimension von `context.over-soft-cap` (Hard-Caps bleiben).
- **Override/Waiver:** `context_file.soft_cap_override` im Projekt-Config dokumentiert
  eine bewusste Abweichung ohne Framework-Änderung:

  ```yaml
  context_file:
    soft_cap_override:
      reason: "geteiltes AGENTS.md bewusst kompakt gehalten"   # Pflicht
      lines: 250        # optional, ersetzt context_soft_cap_lines/max_lines
      chars: 30000      # optional, ersetzt context_soft_cap_chars
      bytes: 40000      # optional, ersetzt context_soft_cap_bytes
  ```

  Gesetzte Einheiten ersetzen den Provider-Cap projektweit; ein Objekt **nur** mit
  `reason` erkennt die Provider-Soft-Caps an (Warnung unterdrückt, Hard-Caps bleiben).
  Ein gültiger Override erscheint als INFO-Finding `context.soft-cap-override` in
  `sync.py --validate` / `consistency-check.py` (mit Grund und Werten); ein ungültiger
  (z. B. fehlender `reason`, nicht-positive Zahl) wird ignoriert und als WARNING gemeldet.
  `context.over-soft-cap` bleibt immer eine WARNING, nie ein Hard-Fail.
- **UNVERIFIZIERTE Per-Rule-File-Caps:** Gemini/Antigravity tragen keinen
  `context_soft_cap_chars` mehr (der frühere Wert 12000 war ein UNVERIFIED
  Per-Rule-File-Cap und darf das geteilte `AGENTS.md` nicht bewerten).

### Consistency-Check

`scripts/lib/consistency/context_topology.py::check_context_topology_consistency` prüft die
**Konfiguration** (nicht das gerenderte Ergebnis) und meldet ausschließlich WARNINGs:

- ungültiger `context_file.topology`-Enum-Wert (Projekt oder Provider-Override),
- adapter-fähiger Provider ohne nicht-leeren `context_adapter_file`,
- zwei Provider mit derselben Adapter-Datei (Kollision),
- `per-provider`-Adapter ohne Verweis auf `context_file.core_file`,
- verwaiste Adapter-Datei in `unified` ohne managed-Index-Eintrag (verweist auf den Rollback).

Registriert im Consistency-Lauf (`scripts/consistency-check.py`, u. a. über
`sync.py --validate`). Der Check ist WARNING-only und bricht keinen Sync ab.

### Admin-UI

- Der bestehende `context_file`-Abschnitt ist schreibbar (`PROJECT_WRITABLE_SECTIONS`); es gibt
  **keinen** neuen Endpoint und **keinen** neuen Top-Level-Abschnitt.
- Die Projekt-Ansicht rendert `topology` als Dropdown (Default `unified`) und `core_file` als
  Textfeld. Der Help-Text grenzt die Topologie-Achse ausdrücklich von der Dichte
  (`context_file.mode: full|compact`) ab.
- Das Help-Mapping (`check_ui_help_mappings`) kennt `context_file.topology`, sodass der
  Consistency-Lauf dafür kein Finding meldet.

### Rollback auf `unified`

- Ein Wechsel `per-provider` → `unified` entfernt **index-getrackte** Adapter über
  `rollback_context_adapters` (`scripts/lib/context.py`), **backup-first**: der Dateiinhalt
  wird zuvor als `.sync-backup-<ts>`-Geschwister gesichert.
- Allein der managed-Index (`.agent-meta-context-adapters-managed`) autorisiert eine Löschung —
  fremde/user-Dateien ohne Index-Eintrag bleiben unberührt; der Index wird verworfen, sobald
  kein Adapter mehr erwartet wird. Der Kern fällt auf die geteilte Weakest-Tier-Regel zurück.
- **Bekannte Limitierung (dokumentiert, nicht gefixt):** Der Rollback läuft unter
  `context_file.auto_generate`. Bei `context_file.auto_generate: false` werden Adapter beim
  Wechsel auf `unified` **nicht** abgeräumt; ein manueller Eingriff oder ein temporäres
  `auto_generate: true` ist nötig (S1-Contract „`auto_generate: false` wird nie übersteuert").

---

## Sync-Verhalten pro Provider

| Datei | Claude | Gemini | Continue | Opencode |
|-------|--------|--------|----------|----------|
| Agenten-Dateien | ✅ Überschrieben (stale gelöscht) | ✅ Überschrieben (stale gelöscht) | ✅ Überschrieben (stale gelöscht) | ✅ Überschrieben (stale gelöscht) |
| Kontext-Datei (managed block) | ✅ Aktualisiert | ✅ Aktualisiert | ✅ Aktualisiert | ✅ Aktualisiert (incl. eingebettete Rules) |
| Kontext-Datei (Rest) | ❌ Nie angefasst | ❌ Nie angefasst | ❌ Nie angefasst | ❌ Nie angefasst |
| Settings/Config Skeleton | ❌ Einmalig | ❌ Einmalig | ❌ Einmalig | ❌ Einmalig |
| Rules | ✅ Sync (stale gelöscht) | ✅ Sync nach `.gemini/rules/` | ✅ Sync nach `.continue/rules/` | ✅ In `AGENTS.md` eingebettet |
| Hooks | ✅ Sync + registriert | ✅ Sync + registriert (.agents/hooks.json, Antigravity-Protokoll via Adapter) | — | — |
| Commands | ✅ `.claude/commands/*.md` | ✅ `.gemini/commands/*.toml` | ✅ `.continue/prompts/*.md` | ✅ `.opencode/commands/*.md` |

> **Copilot, Mammouth, Codex, ZCode & KimiCode** folgen demselben Grundmuster (Agenten +
> Kontext-Datei + Rules überschrieben/aktualisiert, Skeleton einmalig). Commands (issue #807):
> Copilot (`.github/prompts/*.prompt.md`), Mammouth (`.mammouth/commands/*.md`) und ZCode
> (`.zcode/commands/*.md`) emittieren Commands; Codex und KimiCode nicht, weil ihnen eine
> project-scoped Command-Oberfläche fehlt (Codex: user-global + deprecated prompts; KimiCode:
> built-ins + Skills) — bewusste, dokumentierte Capability-Entscheidung. Weitere Abweichungen:
> Copilot hat keine Hooks/Settings; Mammouth hat eine Hooks-Reservierung ohne Spiegelung
> (#630-Muster) und ein eigenes `mammouth.json`; Codex spiegelt keine
> Hooks und hat kein Settings-File; ZCode und KimiCode generieren keine Rules/Hooks
> (siehe Provider-Abschnitte oben).

---

## Stale-Tracking

Jeder Provider verwaltet seinen eigenen `.agent-meta-managed`-Index — für Agenten
in `<agents_dir>/`, für Rules in `<rules_dir>/`, für Commands in `<commands_dir>/`:

**Agenten-Index (alle Provider):**

- `.claude/agents/.agent-meta-managed`
- `.gemini/agents/.agent-meta-managed`
- `.continue/agents/.agent-meta-managed`
- `.opencode/agents/.agent-meta-managed`
- `.github/copilot/agents/.agent-meta-managed`
- `.mammouth/agents/.agent-meta-managed`
- `.codex/agents/.agent-meta-managed`
- `.zcode/agents/.agent-meta-managed`
- `.kimi-code/agents/.agent-meta-managed`

**Rules-Index (Provider mit `has_rules: true`):**

- `.claude/rules/.agent-meta-managed`
- `.gemini/rules/.agent-meta-managed`
- `.continue/rules/.agent-meta-managed`
- `.github/copilot/rules/.agent-meta-managed`

**Commands-Index (Provider mit Commands-Verzeichnis):**

- `<commands_dir>/.agent-meta-managed` (z. B. `.claude/commands/.agent-meta-managed`)
- Sonderfall Continue: `.continue/prompts/.agent-meta-commands-managed` (Key `commands_managed_index` in `config/ai-providers.yaml`, getrennt vom Rollen-Index)

Generierte MCP-/Tool-Rules nutzen eigene Sidecar-Indizes im selben Rules-Verzeichnis
(`.agent-meta-managed-mcp` bzw. `.agent-meta-managed-tools`).

> **Ausnahme:** Teilen sich mehrere Provider **ein physisches** Skills-Verzeichnis, gilt dort
> statt „ein Index pro Provider" das Merge-Modell aus
> [Geteiltes Skills-Verzeichnis (`.agents/skills`)](#geteiltes-skills-verzeichnis-agentsskills).

Agenten die aus der Rollen-Whitelist entfernt werden, werden beim nächsten sync gelöscht.

### Geteiltes Skills-Verzeichnis (`.agents/skills`)

Normalerweise besitzt jeder Provider sein eigenes Skills-Verzeichnis. **Genau ein** geteilter
Pfad ist dokumentiert und erlaubt: `.agents/skills` — der Interoperabilitäts-Pfad der
Agent-Skills, den Codex und Gemini (Antigravity-Oberfläche) gemeinsam nutzen. Ein weiterer
Anspruchsteller ist ein **neuer Entscheid, kein ererbter**: der Guard-Test prüft die exakte
Provider-Menge (Punkt 7), und `--validate` meldet abweichende Bodies als ERROR.

| Geteilter Pfad | Anspruchsteller | Bedingung | Quelle |
|---|---|---|---|
| `.agents/skills` | `Codex` | immer (`skills_dir: .agents/skills`) | `config/ai-providers.yaml` → `providers.Codex.skills_dir` |
| `.agents/skills` | `Gemini` | nur mit `surface-profile: antigravity` (Profil setzt `agent-discovery: true`, das Discovery-Overlay `discovery.skills_dir` greift dann) | `config/ai-providers.yaml:200`, `:279`, aufgelöst von `scripts/lib/sync_pipeline.py:437-466` (`resolve_discovery_paths`) |

**Der Pfad ist Vendor-Verhalten, keine agent-meta-Erfindung.** Gemini CLI behandelt
`.agents/skills` als Alias von `.gemini/skills` und gibt ihm **innerhalb derselben Tier-Ebene
Vorrang** ([geminicli.com/docs/cli/skills](https://geminicli.com/docs/cli/skills)); Codex
scannt `.agents/skills` von `$CWD` bis zur Repo-Wurzel
([developers.openai.com/codex/skills](https://developers.openai.com/codex/skills)). Reine Leser
bleiben davon unberührt — Copilot etwa deklariert `.agents/skills` in `skills_discovery_dirs`
(`config/provider-capabilities.yaml:495`), schreibt aber nicht dorthin. Ein
`<provider>/`-Unterverzeichnis ist keine Alternative: das Agent-Skills-Layout
(`<dir>/<skill>/SKILL.md`) würde es als Skill parsen.

#### Ownership: Merge-Modus, kein Single-Writer

Ein geteiltes Skills-Verzeichnis hat **einen** `.agent-meta-managed`-Index pro *physischem*
Verzeichnis, nicht pro Provider. Diesen Index schreiben mehrere Writer; er ist deshalb im
Merge-Modus, nicht im Voll-Ersetzen-Modus:

1. **Ein Index pro Verzeichnis.** `skills._write_skills_managed_index`
   (`scripts/lib/skills.py:57-87`) liest den bestehenden Index und schreibt
   `(existing - universe) | now_managed` — mit `universe` als dem eigenen Stem-Namespace des
   Aufrufers.
2. **Jeder Writer pflegt nur seinen eigenen Stem-Namespace.** Der Rule-Kanal übergibt
   `universe=all_rule_stems` (Abschluss von `sync_embedded_rule_files` in
   `scripts/lib/rules.py`), der MCP-Kanal `universe=all_mcp_rule_stems`
   (`scripts/lib/mcp.py:491-493`), der External-Tool-Kanal `universe=all_tool_rule_stems`
   (`scripts/lib/external_tools.py:384-386`). Ein Stem außerhalb
   des eigenen Universe wird nie angefasst.
3. **Die Union aller Writer schützt einen lebenden Eintrag.**
   `sync_pipeline._skill_channel_universe` (`scripts/lib/sync_pipeline.py:1308-1342`) vereinigt
   die möglichen Stems aller vier Writer (Rules, MCP, External-Tools, externe Skills).
4. **Entfernt wird nur, was kein Writer mehr beansprucht.** Der Orphan-Sweep
   (`scripts/lib/skill_channel.py`, `sweep_orphan_skill_channel_rules`) löscht ausschließlich
   Index-Einträge **außerhalb** dieser Union; alles, was irgendein Writer noch besitzen könnte,
   bleibt stehen und seine `SKILL.md` bleibt erhalten.
5. **`.agents/skills` gehört `Codex` und `Gemini` — nur unter `antigravity`.** Für dieses Paar
   rendern die kollidierenden Rule-Channel-Bodies per Design **byte-identisch** (garantiert,
   nicht erhofft): bei einem geteilten Ziel setzt der Rule-Renderer die providerspezifischen
   Gate-Zusagen auf den neutralen Zustand `GATE_NEUTRAL`
   (`scripts/lib/variables.py:80-82` registriert ihn als False-Default-Conditional; die neutrale
   Verzweigung steht bereits in `rules/1-generic/a2a-delegation-gates.md:97-103`), und der
   betroffene Regeltext `rules/1-generic/lifecycle-tasks.md` sowie die `skill-description` in
   `config/rules-presets.yaml` verlieren in diesem Change den provider-gebundenen Pfad (Overlay
   und Regeltext: §A2.1/§A3 der Spec). Damit gilt „Codex schreibt, Gemini liest dieselben Bytes"
   **für diese Oberfläche**.
6. **Caveat — Default-Profil (nicht abgeschwächt).** Ohne `surface-profile` schreibt Gemini nach
   `.gemini/skills` (`config/ai-providers.yaml:363`), Codex weiterhin nach `.agents/skills` —
   die **Schreib**ziele sind dann *nicht* geteilt. Gelesen wird trotzdem geteilt: die Gemini CLI
   lädt den `.agents/skills`-Alias mit höherer Priorität und sieht damit **stillschweigend die
   Codex-Bodies**, die in dieser Konfiguration *nicht* byte-identisch sind (u. a. die
   `.codex/pending-tasks.md`-Anweisung in einer Gemini-Session). Dieser Read-Time-Drift wird
   **weder** durch die neutralen Bodies **noch** durch den Gate abgedeckt: der Alias ist
   Vendor-Verhalten und pro Provider nicht abschaltbar. Er ist bewusst auf **#1432**
   (Default-Profil-Flip) sequenziert — deshalb muss #1427 vor #1432 landen. Vollständige
   Evidenz: `docs/specs/2026-12-05-1427-shared-skills-spec.md` (§Problem, §Nicht-Ziele).
7. **Erkennung: `--validate`.** Der Check meldet jede künftige Divergenz zweier Co-Claimants als
   `shared-skills-conflict` (**ERROR**, fail-closed). Sein **Scope sind ausschließlich die
   Rule-Channel-Stems** (die Lazy-Rules des Regel-Kanals).
   `mcp-<server>`- und `tool-<name>`-Stems werden von
   ihren eigenen Writern geschrieben und konvergieren heute durch Konstruktion (beide lösen
   dasselbe geteilte `skills_dir` auf) — sie werden **nicht** verglichen. Nicht mehr behaupten
   als das. Die maschinenlesbare Kopie von Punkt 5 ist `_DOCUMENTED_SHARED_PATHS` in
   `tests/test_provider_hooks_config.py`: der Pfad-Sweep prüft Pfad **und** exakte
   Provider-Menge und fällt bei einem dritten Anspruchsteller oder einem veralteten Eintrag durch.

#### Nicht unterstützte Konfiguration (gewollt)

Setzt ein Projekt auf einem geteilten Skills-Verzeichnis einen **provider-scoped Override**
(Subagent-Permissions, Repo-Containment, Orchestrator-Modus), können die beiden Renders
auseinanderlaufen — und `shared-skills-conflict` schlägt fehl. Das ist **beabsichtigtes
fail-closed**, kein Bug: ein physisches Verzeichnis kann nicht zwei Wahrheiten halten. Auflösung:
Override entfernen oder das Verzeichnis nicht mehr teilen (Spec §C1.4).

> `.agent-meta-managed` nie von Hand bearbeiten — merge-Modus, selbstheilend. Rollback:
> Submodule-Pointer zurück, der nächste Sync schreibt die Bodies wieder provider-spezifisch
> (einmalige `--check`-Drift).

---

## Vorlagen anpassen

### AGENTS.md anpassen (Gemini, Opencode, Codex, ZCode, KimiCode, Mammouth-Vorlage)

Bearbeite `templates/configs/AGENTS.project-template.md` im agent-meta-Repo.
Der Inhalt außerhalb des managed blocks kann frei gestaltet werden.

### project-context.md (Continue) anpassen

Bearbeite `templates/configs/CONTINUE.project-template.md` im agent-meta-Repo.
Unterstützt dieselben `{{PLATZHALTER}}` wie alle anderen Templates.

### Eigene Continue-Konfiguration

Bearbeite `.continue/config.yaml` direkt im Projekt — wird nie von sync.py überschrieben.
Dokumentation: https://docs.continue.dev

---

## Gitignore-Einträge

`sync.py` ergänzt `.gitignore` automatisch um provider-spezifische Einträge:

```
# agent-meta (Claude)
CLAUDE.local.md
CLAUDE.personal.md
.claude/settings.local.json

# agent-meta (Gemini) — optional, je nach Projekt
# .gemini/settings.json  ← ggf. hinzufügen wenn Secrets enthalten

# agent-meta (Continue) — optional
# .continue/config.yaml  ← ggf. ignorieren wenn Secrets enthalten
```

**Alternative (issue #557):** Mit `gitignore.ignore-provider-dirs: true` in
`project.yaml` verwaltet der managed block ganze Provider-Verzeichnisse
(`.claude/`, `.gemini/`, `.github/copilot/`, …) statt einzelner Sub-Pfade —
Details siehe [sync-concept.md](../guides/features/sync-concept.md).

---

## Troubleshooting

**Gemini-Agenten werden nicht generiert**
→ Prüfe ob `"Gemini"` in `ai-providers` steht.
→ Prüfe ob `.gemini/agents/` Schreibrechte hat.

**Continue-Agenten haben kein Frontmatter — ist das korrekt?**
→ Ja. Continue lädt Rules als plain Markdown. Frontmatter würde als Rohtext angezeigt.

**`project-context.md` wurde nicht angelegt**
→ Prüfe ob `templates/configs/CONTINUE.project-template.md` im agent-meta-Repo existiert.
→ Führe sync erneut aus — die Datei wird beim ersten sync ohne `--init` angelegt.

**Managed block in `.continue/rules/project-context.md` wird nicht aktualisiert**
→ Prüfe ob `<!-- agent-meta:managed-begin -->` und `<!-- agent-meta:managed-end -->` in der Datei vorhanden sind.
→ Fehlende Marker: Datei löschen und sync erneut ausführen (wird neu angelegt).

**Provider/Validierungsschicht lehnt generierte Agent-Dateien mit "Extra inputs are not permitted" ab**
→ Manche Provider-seitigen Validatoren (z.B. ein strikter Registrierungslayer vor einem
  Opencode-Agent-Schema) akzeptieren nur die eigenen Schema-Felder und lehnen agent-meta-Bookkeeping-
  Felder (`version`, `prompt_mode`, `generated-from`) als unbekannte Extra-Inputs ab (Issue #505).
→ Fix ohne agent-meta-Kernänderung: in `.meta-config/project.yaml` unter dem bestehenden
  `provider-options`-Block (wie schon bei Continues `generate-prompts`/`prompt-mode`) das
  betroffene Feld je Provider strippen lassen:
  ```yaml
  provider-options:
    Opencode:
      frontmatter-strip-fields: [version, prompt_mode, generated-from]
  ```
→ Die gestrippten Werte gehen nicht verloren — sie landen als `<!-- agent-meta-provenance: ... -->`
  HTML-Kommentar direkt nach dem Frontmatter, damit Traceability/Version-Bump-Enforcement erhalten bleibt.
→ Für die **Bookkeeping-Felder** (`version`, `prompt_mode`, `generated-from`) heißt das: Default
  (kein `frontmatter-strip-fields` gesetzt) bleibt für alle Provider unverändert — reines Opt-in.
→ **Seit #1464 ist dieser Opt-in für Opencode/OpenCode-v2 framework-seitig gesetzt** — siehe
  „Surface-scoped Provenance-Strip" unten. Ein Projekt muss den Block nicht mehr selbst pflegen.

**Surface-scoped Provenance-Strip (`surface-provenance-strip-fields`, #1464)**
→ Der Kanal `frontmatter_strip_fields` gilt für **alle** Surfaces eines Providers. Für Opencode wäre
  das falsch: die v1-Surface ist byte-frozen (OQ-8 / v1-Freeze), nur die v2-Surface soll die
  Bookkeeping-Keys abgeben. Deshalb gibt es einen **surface-scoped** Kanal in der Registry:
  ```yaml
  # config/ai-providers.yaml
  Opencode:
    agent-transform:
      surface-provenance-strip-fields:
        v2: [version, hint, prompt_mode, generated-from, based-on]
  ```
→ Auflösung: `providers._apply_surface_aux_selection` schlägt `surface-version` als **Wert** in der
  Map nach und **unioniert** das Ergebnis in `frontmatter_strip_fields`. Keine Provider-Namen, kein
  `surface == "v2"`-Vergleich im Writer. Eine Surface ohne Map-Eintrag (v1) bleibt unverändert.
→ Der Kanal hat **einen** Konsumentenpfad, aber **zwei** Wirkungen: `build_frontmatter` schreibt den
  vollständigen Kommentar aus dem Original-Frontmatter, der native v2-Builder hängt **keinen zweiten**
  an (Guard, `provider_transform._has_provenance_comment`). Ergebnis: **genau eine**
  `<!-- agent-meta-provenance: … -->`-Zeile pro Render.
→ Ein YAML-Block-Skalar (`hint: |`) würde den Kommentar umbrechen; der v2-Builder kollabiert ihn
  daher auf eine Zeile (`_collapse_provenance_comment`, strikt auf den Kommentar begrenzt).
→ **v1 bleibt unverändert** — inklusive des vorbestehenden Doppelkommentars, den ein
  projektseitiges `frontmatter-strip-fields` dort erzeugt. Das ist Absicht: v1 ist eingefroren,
  seine Reparatur wäre ein eigener Change. Siehe `docs/adr/0008-opencode-v2-frontmatter-provenance.md`.

**`reference_standards` wird per Default gestrippt (SPEC-REFERENCE-STANDARDS-2026-09-15)**
→ Das optionale Agent-Frontmatter-Feld `reference_standards` (Liste von Strings, Format
  `<STANDARD>[@<version>][#<section>]`) wird framework-seitig **aus jedem Provider gestrippt**.
  Der Default kommt aus einem Config-Resolver (provider-agnostisch, kein Provider-Sonderfall);
  der Strip ist **lautlos**: das Feld erscheint weder als YAML-Key noch im
  `agent-meta-provenance`-Kommentar.
→ **Opt-in „keep" je Provider** (keep schlägt strip) — über den Projekt-Kanal:
  ```yaml
  provider-options:
    Claude:
      frontmatter-keep-fields: [reference_standards]
  ```
  oder den ai-providers-Kanal `providers.<Provider>.frontmatter_keep_fields`.
→ Für `version`/`prompt_mode`/`generated-from` bleibt die Provenance unverändert.
