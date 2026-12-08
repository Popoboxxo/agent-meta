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
  (Hooks: `.agents/hooks/` + `.agents/hooks.json`, nicht `.gemini/`)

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
| Hooks | `.claude/hooks/*.sh` + `settings.json` | `.agents/hooks/*.sh` + `.agents/hooks.json` |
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
  `subagent`, `commandExecutionPolicy`, `skills`, `plugins`.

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

Kommunikation via JSON stdin/stdout (analog zu Claude Code Hooks).
Projekt-Hooks werden fingerprinted — Gemini warnt bei Änderung (Security-Feature).

agent-meta kopiert Hook-Skripte nach `.agents/hooks/` und registriert aktivierte Hooks
in `.agents/hooks.json` (Antigravity-Schema, `hook_protocol: antigravity-hooks-json`), nicht in
`.gemini/settings.json` (dort steht `hooks: {}`). Unter dem Default (Gemini-CLI-Oberfläche) liegen die generierten Hooks also in `.agents/hooks.json` (Antigravity-Schema), während die Gemini CLI Hooks aus `.gemini/settings.json` liest; ob die CLI die generierten Hooks lädt, ist **UNVERIFIED** (gleiche Oberflächen-Trennung wie G4-1, #854/#860). Der Matcher `"*"` ist Absicht (matcht alle Tools; G4-6 widerlegt).

**Übergangszustand (#1430):** Das Surface-Profil `gemini-cli` deklariert
`hook_product: gemini-cli`, das Profil `antigravity` deklariert
`hook_product: antigravity`. Bis der Gemini-CLI-Writer existiert (PR C), bleibt
die Registrierung unter beiden Profilen in `.agents/hooks.json`
(Antigravity-Schema) geerbt. `--validate` meldet die daraus folgende Abweichung
als `hook-target`-Finding: **WARNING** ohne explizite Profilwahl, **ERROR**, wenn
das Profil `gemini-cli` explizit gewählt ist. Das beabsichtigte Ziel der CLI ist
`.gemini/settings.json`; es wird erst mit dem Writer umgestellt.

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
| `.gemini/settings.json` | ⚠️ Skeleton einmalig angelegt; `context.fileName` wird bei jedem sync gemerged, Rest manuell |
| `.gemini/commands/*.toml` | ✅ Aus `commands/` transformiert, stale gelöscht |
| `.agents/hooks/*.sh` + `.agents/hooks.json` | ✅ Kopiert/registriert, stale gelöscht |
| Rules | ⚠️ Eingebettet in `AGENTS.md`; `.gemini/rules/` wird nicht mehr geschrieben (#975) |

---

## Bekannte Einschränkungen

1. **Rules eingebettet** — `.gemini/rules/` wird von keinem Harness gelesen, daher nicht mehr befüllt (#975)
2. **Kein persistentes Agenten-Gedächtnis** — `memory:`-Feld wird entfernt
3. **Kein permissionMode** — Berechtigungen über Google-Account gesteuert
4. **Sub-Agenten strikt validiert** — `.gemini/agents/` ist nativ, das Schema ist `.strict()`; unsere Zusatz-Keys/Toolnamen sind ein offener Defekt (Studie §3.7)
5. **TOML-Commands** — andere Syntax als Claude/Continue; `$ARGUMENTS` heißt `{{args}}`
