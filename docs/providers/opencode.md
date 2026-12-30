# opencode — Provider-Dokumentation

> Stand: agent-meta v2.0.0-beta.2 | Quelle: [sst/opencode](https://github.com/sst/opencode)

---

## Was ist opencode?

Terminal-basierter AI-Coding-Agent von SST (Open Source, MIT).
Vergleichbar mit Claude Code: interaktiver Chat im Terminal, Datei-Operationen, Shell-Integration,
75+ AI-Provider via AI SDK.

Kontext-Datei: **`AGENTS.md`** (analog zu `CLAUDE.md`). Wird via `/init` generiert und ins Git committed.
Unterstützt Legacy: opencode liest auch `CLAUDE.md` direkt — bestehende Projekte bekommen
den Kontext automatisch, ohne explizite opencode-Konfiguration.

---

## Verzeichnis- und Dateistruktur

```
AGENTS.md                  ← Projekt-Kontext + eingebettete Regeln (analog zu CLAUDE.md)
opencode.json              ← Projekt-Konfiguration (JSON; die einzige verwaltete Settings-Datei)
cli.json                   ← CLI-Konfiguration (nur v2 und nur bei gesetzter `cli`-Option)
.opencode/
  agents/                  ← Sub-Agenten (von agent-meta generiert)
    developer.md
    orchestrator.md
    ...
  commands/                ← Slash-Commands als .md-Dateien (von agent-meta generiert)
    doc-now.md             → /doc-now
  plugins/                 ← Gate-Plugin (nur v2); wird ohne Config-Eintrag geladen
  mcp.local.json           ← lokale MCP-Secrets (gitignored, Ersetzungs-Semantik)
  settings.local.json      ← lokale, gitignored Overrides (einmalig angelegt, nie überschrieben)
  agent-meta-state.json    ← Managed-State (Namespaces, kein User-Eigentum)

~/.config/opencode/
  opencode.json            ← User-Level-Konfiguration
  AGENTS.md                ← Globaler Kontext (alle Projekte)
  agents/                  ← User-eigene Agenten
  commands/                ← User-eigene Commands
```

---

## Surface v1 vs. v2

Opencode kennt zwei Konfigurations-Oberflächen. **v2 ist der Default** (seit #1727, ADR 0024);
v1 bleibt byte-stabil und ist über den bestehenden Schalter `surface-version: v1` explizit
wählbar. Die Auswahl ist reine Konfigurationsdaten: agent-meta löst daraus den
Frontmatter-Mechanismus und das MCP-Format auf und verzweigt nie auf einen Provider-Namen.

| Aspekt | v1 (expliziter Opt-in) | v2 (Default) |
|---|---|---|
| `surface-version` | `v1` | `v2` |
| aufgelöster Frontmatter-Mechanismus | `opencode-native` | `opencode-native-v2` |
| Plugin-Key in `opencode.json` | `plugin` | `plugins` (Plural); Dateien unter `.opencode/plugins/` werden zusätzlich ohne Config-Eintrag geladen |
| Subagent-Tiefe | Top-Level `subagent_depth` (der v2-Parser verwirft den Key) | `experimental.subagent_depth` |
| Agent-Permissions | `permission`-Map | `permissions[]`-Liste aus `{action, resource, effect}` |
| MCP-Server | flaches `mcp` mit `enabled: true` | `mcp.servers`; **kein** `enabled`, optional `disabled`, `timeout`, `oauth`, `protocol` (DOKU) |
| MCP-Managed-Pfade | keine (der `mcp`-Block wird ersetzt) | je Server `mcp.servers.<name>`; fremde Einträge bleiben erhalten |
| `cli.json` | wird nicht erzeugt | nur bei gesetzter `cli`-Option; Top-Level-Keys werden durchgereicht |
| Runtime-Tier (strict) | `permission` | `plugin` (Artefakt `MODE=enforce`/`STRICT=true` seit P6, 2026-12-16) **plus** `permissions[]`-Deny als Fallback |

**Feldevidenz (Spike C0):** `timeout` (`startup`/`catalog`/`execution`, Millisekunden), `oauth`
(snake_case), `disabled` und `protocol` (`auto`/`legacy`/`2026-07-28`) sind **DOKU**-belegt,
nicht in dieser Umgebung verifiziert.
`system` (Body statt Frontmatter-Feld) und `variant` (`#variant`) sind **VERIFIED**.

---

## Aktivierung

Der Schalter existiert bereits und wird wiederverwendet — es gibt **keinen neuen Key und keinen
Alias**. In `.meta-config/project.yaml`:

```yaml
provider-options:
  Opencode:
    surface-version: v1
```

Ohne diesen Eintrag ist `v2` aktiv; das ist der Registry-Default (ADR 0024). Ein expliziter
`surface-version: v2` bleibt ebenfalls gültig. Die Optionen wirken nur auf v2. Steht eine
v2-Option in einem v1-Projekt, schreibt agent-meta nichts und meldet
`opencode-v2-option-ignored: <key> requires surface-version v2`.

**Bestandsprojekte ohne Eintrag** wechseln beim nächsten Sync auf v2 (nested `mcp.servers`,
`permissions[]`, Plugin-Tier). Eine automatische Erkennung bestehender `opencode.json` oder eine
einmalige Sync-Warnung gibt es nicht (bewusst zurückgestellt, ADR 0024). Wer bei v1 bleiben will,
setzt vor dem Upgrade `provider-options.Opencode.surface-version: v1`; der v1-Pfad bleibt
byte-identisch.

v2-Optionen unter `provider-options.Opencode`:

| Key | Wirkung |
|---|---|
| `experimental-subagent-depth` | schreibt `experimental.subagent_depth`; Default ist `required_depth` aus den Provider-Capabilities |
| `experimental-todo` | schreibt `experimental.todo`; ohne Key wird nichts geschrieben |
| `providers` | Objekt, je Provider-ID als `providers.<id>` durchgereicht (Innenform `settings.baseURL` + `env`) |
| `model-variants` | Rolle → Variante; wird als `#variant` an die Modell-ID gehängt |
| `cli` | Inhalt von `cli.json` (Passthrough); ohne Key wird die Datei nicht erzeugt |
| `instructions` | Dateien/Globs/HTTP(S)-URLs für den Top-Level-Key `instructions` (nur mit Capability `opencode-config-instructions`) |
| `agent-frontmatter` | Rolle → `{hidden, color, steps}`; jedes Feld nur mit seinem Capability-Flag (`opencode-agent-*`) |
| `command-frontmatter` | Command-Stem → `{subagent, model}`; jedes Feld nur mit seinem Capability-Flag (`opencode-command-*`) |
| `skill-autoinvoke` | `metadata.opencode/autoinvoke` im SKILL.md (nur mit `opencode-skill-autoinvoke-metadata`) |
| `skill-disable-model-invocation` | `disable-model-invocation` im SKILL.md (nur mit `opencode-skill-disable-model-invocation`) |

Die Opt-in-Mechaniken hinter den `opencode-*`-Capability-Flags (Issue #1534) sind in
`docs/providers/multi-provider.md` tabellarisch dokumentiert; ohne Flag bleibt der Output
byte-identisch, ein gesetzter Options-Wert ohne Flag erzeugt eine WARNING.

`experimental.subagent_depth`, `experimental.todo` und der Key `providers` sind laut Spike Q6
**DOKU**-belegt (nicht in dieser Umgebung nachgemessen).

`providers` ist Passthrough: agent-meta interpretiert die Innenform nicht und validiert sie nicht
gegen ein v2-Schema. Werte unter Schlüsseln mit `key`/`secret`/`token` im Namen müssen
`{env:VAR}` sein, sonst bricht der Sync ab (auch im dry-run als Finding).

---

## Managed Keys und User-Keys

agent-meta besitzt in `opencode.json` nur die folgenden Pfade:

- `experimental.subagent_depth` — Projekt-Option, sonst Capability-Tiefe
- `experimental.todo` — nur wenn die Projekt-Option gesetzt ist
- `providers.<id>` — je konfigurierter Provider-ID als ganzes Objekt
- `permissions[]` — nur die Gate-Tripel, und nur solange das Gate effektiv aktiv ist
- `permission.edit/bash["**"]` — der v1-Gate-Deny; auf v2 übernimmt `permissions[]`
- `permission.<server>_<tool>` (v1) bzw. `permissions[]`-Tripel `{action:
  "<server>_<tool>", resource: "*", effect: "deny"}` (v2) — die nativen
  MCP-Verbote aus `tools.blocked_tools` der aktiven Katalog-Server (Issue
  #1707); v2-Tripel werden ans Listenende angehängt, damit keine frühere globale
  Regel sie überstimmt. Generierte Agenten emittieren keine MCP-Action-
  Allows (die Agent-Permissions decken nur `edit`/`shell`/`subagent` bzw. die
  bekannten Tool-Mappings ab) und können den globalen Deny daher nicht
  aufheben.
- `mcp.servers.<name>` — nur Server-Namen aus dem aktiven Katalog
- `instructions` — nur mit Capability `opencode-config-instructions` und gesetzter Projekt-Option
- `default_agent` — nur auf Tier `permission` (v1 und v2 vor C3)

Der Deny (v1-Map wie v2-Tripel) wird nur geschrieben, solange die Datei einen gültigen `default_agent` trägt: Deny und funktionierender Einstiegspunkt sind **eine** Invariante (D1a, `bb7fd43c`, `f1030e12`). Fehlt der Wert oder ist er unbrauchbar (leer, kein String), wird ein verwalteter Deny zurückgenommen und genau eine laute Warnung nennt den Zustand („SUSPENDED").

`cli.json` wird je Top-Level-Key des `cli`-Objekts verwaltet. Alles andere bleibt unangetastet:
`plugin`/`plugins`, `model`, `$schema`, `theme`, ein nicht verwaltetes `instructions`, fremde
`mcp`-Server und User-Einträge in `permissions[]` überleben einen Sync unverändert.

**State und Rollback.** agent-meta merkt sich je verwaltetem Pfad `{value, prior, prior_absent}`
in `.opencode/agent-meta-state.json`, getrennt in den Namespaces `opencode-v2-keys`,
`opencode-v2-permissions`, `opencode-v2-cli` und `opencode-v2-mcp` (dazu die weiteren
Namespaces `isolation-deny`, `default-agent`, `runtime-gate-deny` und `mcp-deny`). Beim Wechsel v2 → v1
stellt der Rollback den `prior` wieder her oder entfernt den Key samt leerem Eltern-Container;
ein vom User geänderter Wert bleibt stehen und erzeugt eine WARNING
(`opencode-v2-managed: <pfad> user value kept`). Ein unverfolgter User-Wert, der dem Zielwert
bereits entspricht, wird still übernommen und beim Rollback nicht entfernt. Ein Parse-Fehler
der Datei führt zu keinem Schreibzugriff.

**Reihenfolge in `permissions[]`.** Die Auswertung ist „last match wins“ (Spike Q3, VERIFIED).
Ein Managed-`deny` am Listenanfang wäre damit die schwächste Position und würde von jeder
späteren Regel überstimmt. agent-meta hängt seine Gate-Tripel deshalb **ans Listenende** an;
User-Einträge und ihre relative Reihenfolge werden nie verändert. Der Rollback identifiziert die
Tripel über ihren exakten Wert, nicht über einen Listenindex, und ist damit positionsunabhängig.
Dasselbe gilt für die MCP-Deny-Tripel aus #1707: ein verwaltetes Tripel wird bei jedem Sync
entfernt und erneut ans Listenende angehängt, sodass eine nachträglich eingefügte globale
`allow`-Regel den Deny nicht aufhebt. Ein gleiches, nicht verwaltetes User-Tripel bleibt
unangetastet; nur wenn seine letzte Wirkung nicht `deny` ist, ergänzt der Writer ein verwaltetes
`deny` am Listenende.

**Capability-Beleg `supports-permission-deny` (#1707).** Die Capability ist für Opencode in
`config/provider-capabilities.yaml` auf `true` gesetzt, weil OpenCode beide Oberflächen in
native Agent-Permissions auflöst. Belegt am 2026-12-22 mit `opencode 2.6.6`: zwei
Wegwerf-Projekte unter `/tmp/opencode/verify1707/v1` und `/v2` enthielten die v1-`permission`-Map
bzw. die v2-`permissions[]`-Tripel für `playwright_browser_evaluate`,
`playwright_browser_run_code_unsafe`, `reqogniloom_admin_restore` und
`reqogniloom_workspace_delete`; `opencode --standalone debug agents` im jeweiligen Projekt
löste für den Agenten `probe` alle vier Aktionen mit `resource: "*"`, `effect: "deny"` auf
(gleiche Auflösung auf v1 und v2). Die Probe belegt die Format-Auflösung durch OpenCode, nicht
die Ausführung eines echten MCP-Tool-Calls; die Last-Match-Wins-Semantik stammt aus Spike Q3
(VERIFIED). Die temporären Probe-Verzeichnisse sind nicht Teil des Repos.

---

## Dateien

- **`opencode.json`** ist die einzige reguläre Projekt-Settings-Datei; eine `.jsonc`-Variante
  gibt es nicht. agent-meta schreibt ausschließlich `opencode.json`. Liegt daneben eine
  `opencode.jsonc`, meldet der Consistency-Check `opencode-config-duplicate` (WARNING); eine
  inhaltstragende JSONC-Datei würde die verwaltete JSON-Datei teilweise überschreiben.
- **`cli.json`** entsteht nur auf v2 und nur, wenn `provider-options.Opencode.cli` gesetzt ist.
  Datei, Name und JSON-Format sind **DOKU**-belegt; dokumentiert ist nur der Top-Level-Key
  `plugins`. `theme` und `autoupdate` sind **nicht dokumentiert** und werden hier nicht als
  unterstützt dargestellt. Der Writer reicht die vom User gesetzten Top-Level-Keys generisch
  durch.
- **`tui.json`** wird von agent-meta weder erzeugt noch verändert noch gelöscht.
- **`.opencode/mcp.local.json`** ist die gitignored Secrets-Datei. Sie behält ihre
  Ersetzungs-Semantik: der Inhalt wird pro Sync neu geschrieben, manuelle Einträge darin gehen
  verloren (R-14).
- **`.opencode/settings.local.json`** wird einmalig als gitignored Skeleton angelegt und danach
  nie überschrieben; sie ist keine verwaltete Settings-Datei.
- **`.opencode/agent-meta-state.json`** gehört agent-meta. Jeder Writer schreibt nur seinen
  eigenen Namespace.

---

## Feature-Vergleich mit Claude Code

| Feature | Claude Code | opencode |
|---------|------------|---------|
| Kontext-Datei | `CLAUDE.md` | `AGENTS.md` (liest auch `CLAUDE.md`) |
| Config-Verzeichnis | `.claude/` | `.opencode/` |
| Sub-Agenten | `.claude/agents/*.md` | `.opencode/agents/*.md` |
| Rules (auto-load) | `.claude/rules/` | **Nicht vorhanden** — in `AGENTS.md` eingebettet |
| Slash-Commands | `.claude/commands/*.md` | `.opencode/commands/*.md` (gleiches Format) |
| Hooks / Plugins | `.claude/hooks/*.sh` + `settings.json` | v1: Plugin-Factory (`server()`-Form) mit `tool.execute.before`; v2: Default-Export-Objekt mit `setup(ctx)` und `ctx.tool.hook(...)` |
| Gate-Durchsetzung | PreToolUse-Hook blockiert den Tool-Call | v2: Plugin `MODE=enforce`/`STRICT=true` (P6, 2026-12-16) blockt per `effect`/`message`; `permissions[]`-Deny bleibt als Fallback |
| Frontmatter: `description` | `description:` | `description:` |
| Frontmatter: `mode` | — | `mode: primary \| subagent \| all` |
| Frontmatter: `model` | `model: claude-sonnet-4-6` | `model: provider/model[#variant]` |
| Frontmatter: `permission` | `permissionMode:` | v1: `permission:`-Map |
| Frontmatter: `permissions` | — | v2: Liste aus `{action, resource, effect}` |
| Frontmatter: `memory` | `memory:` | **Nicht unterstützt** |

---

## Sub-Agenten in opencode

Markdown-Dateien in `.opencode/agents/` — Dateiname = Agent-ID.

**agent-meta schreibt natives opencode-Frontmatter (v1):**

```yaml
---
description: "Feature-Implementierung und Bugfixes..."
mode: subagent
model: opencode-go/deepseek-v4.1-flash
generated-from: "1-generic/developer.md@2.1.0"
permission:
  edit: allow
  bash: allow
---
# developer
...
```

**Auf v2 wird daraus eine geschlossene `permissions[]`-Liste:**

```yaml
---
description: "Feature-Implementierung und Bugfixes..."
mode: subagent
model: opencode-go/deepseek-v4.1-flash#high
generated-from: "1-generic/developer.md@2.1.0"
permissions:
  - {action: edit, resource: "*", effect: allow}
  - {action: shell, resource: "*", effect: allow}
  - {action: subagent, resource: "*", effect: allow}
---
# developer
...
```

Die v2-Liste ist **closed-world**: in der Basisliste steht für jede der Aktionen `edit`, `shell`,
`subagent` genau ein Eintrag — `allow` bei gemapptem Tool, sonst `deny`. Eine read-only Rolle erbt
dadurch keine Schreibrechte. Der Gate-Lock der `primary-role` erweitert diese Basisliste **bei aktivem Gate**: der
`edit`-Eintrag wird zu einem `*`-**Deny**, gefolgt von je einem `allow` pro konfiguriertem Pfad
(`opencode_primary_edit_allow`, z. B. `.tmp/**`); `shell` und `subagent` bleiben bei genau einem
Eintrag. Der globale Gate-Tripel in `opencode.json` nutzt `resource: "**"` und wird ans Listenende
angehängt; die Agent-Ebene nutzt `resource: "*"`.

`mode: subagent` ist Standard für alle agent-meta Agenten — sie werden explizit delegiert,
nicht als Haupt-Agent gestartet. Die `primary-role` (orchestrator) erhält `mode: primary` und
wird als `default_agent` eingetragen.

### Schreibbereiche pro Rolle (Permission-Profil)

| Ebene | Rolle | Schreibbereich | erzwungen durch | Grenze |
|---|---|---|---|---|
| Projekt-Ebene (`opencode.json`, Gate aktiv) | alle Agenten | `permissions[]`: edit + shell je `resource: "**"`, `effect: deny`, ans Listenende angehängt | `scripts/lib/isolation.py:1288-1293` (`_V2_GATE_ACTIONS`, `_V2_GATE_RESOURCE`, `_V2_GATE_EFFECT`), Builder `:1543-1546`, Aufruf `:2025-2028`, Writer `:2105-2107`; dokumentiert `docs/providers/opencode.md:112`, `:225-226` | Override-Kette: Agent-Level-Allows stehen am Listenende und überstimmen den globalen Deny bei last-match-wins (`provider_transform.py:610-617`); die Runtime-Merge-Reihenfolge Projekt-`permissions[]` vs. Agent-`permissions[]` ist **UNVERIFIED**. Wird nur bei effektivem Gate und gültigem `default_agent` geschrieben (D1a, `isolation.py:2030-2035`). |
| Agent-Ebene (Gate aktiv) | Primary / `orchestrator` | edit: nur `.meta-viz/**` + `<tmp-sink>/**`; alles andere deny; shell/subagent unverändert | `provider_transform.py:344-368`, `:310-341`, `:654-670`; `config/provider-tools.yaml:73-74`; `scripts/lib/isolation.py:1594` (`_sync_opencode_v2_gate_permissions`) | Agent-Permission-Liste, last-match-wins; `**`-Pfad-Semantik ist laut `docs/specs/2026-10-22-opencode-entrypoint-1006-spec.md:568-574` nicht belegt |
| Agent-Ebene (Gate inaktiv) | Primary / `orchestrator` | edit allow aus den Template-Tools | `provider_transform.py:1093-1138` | immer noch durch den Containment-Hook begrenzt |
| Agent-Ebene | Worker-Subagent (z. B. `developer`) | edit allow `*`, wenn das Template `Write`/`Edit` deklariert; sonst deny | `provider_transform.py:1093-1138` | **kein pfadbasiertes Worker-Deny** durch agent-meta; Containment-Hook bleibt äußere Grenze |
| Hook-Ebene (alle Agenten) | Container | innerhalb Projekt-Wurzel + tmp-sink + Harness-Temp-Wurzeln; außerhalb blockiert | `hooks/1-generic/repo-containment-impl.sh:633-730`, `:789-793`; `rules/1-generic/repo-containment.md:1-10` | Convention boundary, Bash-Indirektion bleibt möglich |
| Harness-Ebene (außerhalb des Repos) | Session-Permissions | beobachtetes `permission.rejected` auf Repo-Pfade, `.tmp` erlaubt | kein pfadbasiertes Worker-Deny konfiguriert (agent-meta) | **UNVERIFIED**; vom Harness/Runtime gesetzt, nicht von agent-meta |

`.tmp` ist nicht der einzige Schreibbereich von Subagenten. Innerhalb der Projekt-Wurzel
schreiben Worker in jeden Pfad, den ihre Rolle per Tools erlaubt; der Containment-Hook
blockiert nur außerhalb. Die einzige `.tmp`-nahe Sperre ist die Agent-Ebene des
Orchestrators unter aktivem Gate (`.meta-viz/**` + tmp-sink); zusätzlich hängt das
Projekt-Gate einen globalen `**`-Deny an, dessen Überlagerung durch Agent-Level-Allows
von der unverifizierten Merge-Reihenfolge abhängt. Wird eine Session über die
Harness-Ebene restringiert, ist das eine Runtime-Permission, keine agent-meta-Regel.

Die Orchestrator-Sperre folgt dem Vertrag „Router, not Worker"; eine Freigabe von
`docs/specs/**`/`docs/plans/**` wird bewusst **abgelehnt**, weil sie Self-Approval gegen
#1337 ermöglichen würde. `subagent_permissions` ist eine Tool-/Rückgabe-Policy, keine
Pfad-Policy.

---

## Kontextdatei und Rules

**AGENTS.md-only:** `AGENTS.md` ist die einzige von agent-meta verwaltete Kontextdatei für
Opencode; agent-meta erzeugt weder `CLAUDE.md` noch `OPENCODE.md`. Der managed block in
`AGENTS.md` wird bei jedem Sync aktualisiert und enthält die agent hints sowie alle aktiven
Rules.

opencode besitzt kein eigenes Rule-Verzeichnis. Agent-meta generiert deshalb:

- Keine separaten Rule-Dateien für opencode
- `has_rules: false` in `config/ai-providers.yaml`
- Alle aktiven Rules im managed block von `AGENTS.md`
- Die Speech-Mode-Rule wird ebenfalls eingebettet (wenn konfiguriert)

**Rule überspringen:** `opencode: skip` in `config/rules-presets.yaml` oder project.yaml:

```yaml
rules:
  lifecycle-tasks:
    opencode: skip
```

---

## Slash-Commands

opencode Commands sind `.md`-Dateien — **gleiches Format wie Claude Code**:
- Gleiches `$ARGUMENTS` für Argumente
- Gleiche `description:` + Body-Struktur
- Kein Transformationsschritt nötig

opencode scannt `.opencode/commands/` automatisch — kein Eintrag in `opencode.json` nötig.

Optionale Frontmatter-Felder für opencode Commands:

```yaml
---
description: Update CODEBASE_OVERVIEW.md immediately
agent: documenter    # opencode wählt diesen Agenten automatisch
model: opencode-go/deepseek-v4.1-flash
subtask: true        # erzwingt Subagent-Ausführung
---
```

---

## Model-Tiers

opencode Model-IDs folgen dem AI-SDK-Format. Auf v2 gilt zusätzlich
`provider/model[#variant]`; die Variante kommt aus `model-variants`.

| Tier | Modell-ID |
|------|-----------|
| `nano` | `opencode-go/deepseek-v4.1-flash` |
| `fast` | `opencode-go/deepseek-v4.1-flash` |
| `balanced` | `opencode-go/deepseek-v4.1-flash` |
| `powerful` | `opencode-go/deepseek-v4.1-flash` |
| `max` | `opencode-go/deepseek-v4-pro` |

ZDR-Hinweis: Die Zero-Data-Retention-Vereinbarung von opencode-go für das Default-Modell
gilt bis 2026-12-31 und setzt die Region „Global" voraus (opencode.ai/docs/go).

### Free-Modelle

Framework-Default für `free-models` (nur bei `model-routing: orchestrator-decides` wirksam):
`opencode-go/subq-savant-1.4-free` — befristet gratis, kein Training, Requests werden
gespeichert (Missbrauchsprüfung), kein ZDR.

Opt-in je Projekt: die Contributor-Modelle `opencode-go/beam-contributor` und
`opencode-go/iceman-contributor-free`. **Warnung:** gratis im Tausch gegen Trainingsrechte
auf Prompts **und** Completions, 30 Tage Retention, in mehreren Ländern nicht verfügbar
(u.a. CN, RU, IR); `beam-contributor` verlangt die Aktivierung von „paid endpoints that
train"; `iceman-contributor-free` ist befristet. Nicht für vertraulichen Code verwenden.

Opt-in in `project.yaml` (ersetzt die Liste des Providers vollständig, kein Merge):

```yaml
orchestrator:
  model-routing: orchestrator-decides
  provider-overrides:
    Opencode:
      free-models:
      - model: opencode-go/subq-savant-1.4-free
        best_for: "Routine-Tasks, großer Kontext"
      - model: opencode-go/beam-contributor
        best_for: "Routine-Tasks (Training auf Prompts und Completions)"
```

opencode unterstützt 75+ Provider — Tier-Mapping auf andere Provider via `model-overrides`
in `project.yaml`:

```yaml
model-overrides:
  Opencode:
    developer: openai/gpt-4o
    git: google/gemini-2.5-flash
```

---

## agent-meta Konfiguration

### Opencode aktivieren

```yaml
# .meta-config/project.yaml
ai-providers:
  - Opencode
```

Oder zusammen mit anderen Providern:

```yaml
ai-providers:
  - Claude
  - Opencode
```

### Was wird generiert?

| Artefakt | Verhalten |
|----------|-----------|
| `.opencode/agents/*.md` | Überschrieben bei jedem sync, stale gelöscht |
| `AGENTS.md` (managed block) | Aktualisiert bei jedem sync (agent hints + eingebettete rules) |
| `AGENTS.md` (Rest) | Einmalig angelegt, dann manuell gepflegt |
| `opencode.json` | Einmalig als Skeleton angelegt; danach verwalteter Merge (v2-Pfade oben, dazu `default_agent` auf Tier `permission`) |
| `cli.json` | Nur v2 mit gesetzter `cli`-Option; verwalteter Merge je Top-Level-Key |
| `.opencode/commands/*.md` | Aus `commands/` kopiert, stale gelöscht |
| `.opencode/plugins/agent-meta-runtime-gate.js` | Nur v2 (Tier `plugin`), seit P6 (2026-12-16, #1256) `MODE=enforce` und `STRICT=true`; der #1256-Entscheidungs-Kernel blockt nicht-delegierte Agenten per `effect`/`message`, das statische `permissions[]`-Deny bleibt Fallback (siehe unten) |
| `.opencode/mcp.local.json` | Pro Sync neu geschrieben (Ersetzungs-Semantik) |
| `.opencode/agent-meta-state.json` | Namespaced Managed-State |
| Rules | In `AGENTS.md` eingebettet (kein eigenes Verzeichnis) |

### Gate-Plugin: Deny-Pfad (`effect`/`message`, #1423)

Seit der bestandenen P6-Live-Verifikation (2026-12-16, opencode v2.5.1, alle Punkte
P1-P7 grün, #1256) backt der Generator `MODE=enforce` und `STRICT=true`. Das Artefakt
registriert über `async setup(ctx, decide = decidePermission)` genau einen Hook:

- `ctx.permission.hook("evaluate", …)` läuft nach den statischen Regeln. Ein explizit
  konfiguriertes `permissions[]`-`deny` ist final und ruft den Hook **nicht** auf (Spike
  S-O4 Q2) — das Plugin enthält sich (`abstain`), kein doppelter Block.
- Ein Blocking-Verdict wird als **Datenänderung** ausgedrückt: `effect = "deny"` und
  `message = "[agent-meta runtime-gate] <Grund>"`. Ein `throw`/`Promise.reject` im Hook
  erzeugt HTTP 500 `UnknownError` und verliert den Grund (Spike S-O4) — deshalb nie
  werfen; ein missgebildetes Event wird bei `STRICT=true` als `deny` (fail-closed)
  behandelt, nicht als Exception (mit `STRICT=false` liefert der Kernel vor jeder
  Policy-Prüfung `allow`).
- **#1256-Entscheidungs-Kernel:** der enforce-Zweig trägt einen Kernel statt eines
  Null-Seams: `normalizeEvent` → `classify` → `allow` | `deny` | `abstain`.
  `deny` mutiert das Event (`effect`/`message`); `allow` und `abstain` mutieren nicht.
  `applyDecision`/`decidePermission` akzeptieren `ask` weiterhin für injizierte Decider
  (Kompatibilität), der eingebaute Kernel emittiert jedoch nie `ask`.
- **STRICT-gated:** `STRICT=true` ist der gebackene Default (seit P6). Mit `STRICT=false`
  (nur noch Test-/Legacy-Variante) liefert der Kernel vor jeder Policy `allow` und das
  Plugin verweigert **nie**.
- **Allowlist:** `AGENT_ALLOWLIST` = delegierte Rollennamen aus
  `config/role-defaults.yaml`, ohne die Einstiegspunkt-Rolle (`routing.addressability:
  excluded` → `orchestrator`). Konsultiert wird sie vom Kernel gegen `event.agent`,
  **nicht** vom Wrapper — der Wrapper hat keine Policy und darf keine raten.
- **Normalisierung:** explizite `action` und der Tool-only-Fallback laufen beide durch
  dieselbe case-insensitive Alias-Tabelle `ACTION_BY_TOOL` (inkl. `write`/`edit`/`patch`/
  `multiedit`/`apply_patch` → `edit`, `bash`/`shell` → `shell`, `task`/`subagent` →
  `subagent`, read-only Tools inkl. `todoread`/`lsp`), mit Own-Property-Lookup
  (`constructor`/`__proto__` bleiben sie selbst); unbekannte explizite Aktionen und
  unbekannte Tools bleiben kleingeschrieben sie selbst — ein Tool-only-Event hinterlässt
  nie eine leere `action`.
- **Klassifikation (bei `STRICT=true`):** `edit`/Shell von einem nicht-delegierten
  Agenten → `deny`; Subagent-Aktion → Orchestrator-Route-Guard (#1713, unten); Agent auf
  der Allowlist → `allow`; read-only-Aktionen (`read`, `glob`, `grep`, `list`,
  `webfetch`, `websearch`, `question`, `todowrite`, `todoread`, `skill`, `lsp`) → `allow`
  (auch für den Einstiegspunkt); jede andere wohlgeformte unklassifizierte Aktion →
  **`allow`** (Default-Fallback; der frühere `ask`-Default ist entfernt); missgebildetes
  Event (fehlend `agent` oder fehlend `action` ohne `tool`) → `deny` (fail-closed). Mit
  `STRICT=false` liefert der Kernel vorher `allow`.
- **MODE/STRICT bleiben `enforce`/`true`:** die Entfernung des `ask`-Defaults verlangt
  kein Abschalten der Durchsetzung — `deny` für `edit`/`shell`, Malformed-fail-closed
  und die Allowlist-Provenienz bleiben CRITICAL-GATE-Schutz.
- **Statisches Deny ist final:** ein `permissions[]`-`deny` blockt bereits, der Kernel
  liefert `abstain` (siehe oben) — kein doppelter Block.
- **Orchestrator-Route-Guard (#1713):** Im `orchestrator.mode: strict` backt das Artefakt
  `ENFORCE_ORCHESTRATOR_ROUTING = true`, `DISPATCHER_ROLES` (aus `routing.addressability:
  excluded`, also `["orchestrator"]`) und `DIRECT_DISPATCH_TARGETS = ["git"]`. Der
  `subagent`-Permission-Event trägt den Aufrufer in `agent` und das Ziel in `resources`
  (Spike Q3: `action:"subagent"`, `resources:[Ziel-Agent-ID]`). Der Guard verbietet
  direkte Worker-Spawns aus dem Main Chat (jedes Ziel weder Dispatcher noch `git`), lässt
  `main chat -> orchestrator` und die dokumentierten `git`-Ausnahmen (#1172-Merge, ein
  einzelner explizit angeforderter Git-Befehl) zu, erlaubt dem Orchestrator Worker-Spawns
  (aber keinen Selbst-Spawn) und verbietet Worker → Orchestrator (Anti-Recursion). Die
  Deny-Meldung nennt die tatsächliche Ursache (`orchestrator bypass` für Main Chat →
  Worker, `orchestrator singleton` für Dispatcher → Dispatcher, `anti-recursion` für
  Worker → Dispatcher). In `advisory`/`main-chat` bleibt `ENFORCE_ORCHESTRATOR_ROUTING =
  false` (direkter Dispatch bzw. Main Chat als Router+Worker erlaubt). Fehlt `resources`
  (kein Ziel-Beleg), bleibt das Altverhalten `allow`. Ist `DISPATCHER_ROLES` leer (fehlende
  oder malformed `config/role-defaults.yaml`), erlaubt der Guard jeden Subagent-Spawn
  (fail-open) und warnt laut: einmal beim Sync (`runtime_gate.py`) und einmal beim
  Plugin-`setup` (`console.warn`). Jeder Subagent-Permission-Event wird als
  `caller=… target=… session=… verdict=…` geloggt (Parent→Child-Observability).

**P6-Ergebnis (2026-12-16, opencode v2.5.1, node v22.22.1):** alle sieben Punkte
P1-P7 **PASS**; der Flip (`MODE=enforce` + `STRICT=true` in einem PR) ist umgesetzt:

| Punkt | Ergebnis (2026-12-16) |
|---|---|
| P1 Main-Chat-`edit` | **PASS** — deny, Datei-Hash unverändert |
| P2 Main-Chat-Shell-Write | **PASS** — deny, Datei unverändert |
| P3 Allowlist-Kind (`probe-child`) `edit` | **PASS** — allow, Datei geändert |
| P4 Nicht-allowlistetes Kind (`rogue-child`) `edit` | **PASS** — deny, Datei unverändert |
| P5a/P5b missgebildet / Throw | **PASS** — malformed → deny; Throw im Hook blockt den Call, kein HTTP 500 in v2.5.1; der Decider-Fehler wird gefangen (fail-open, Q7) |
| P6 Deny-Pfad + `permissions[]` | **PASS** — genau ein Deny, eine Plugin-Logzeile; statisches `permissions[]`-deny ist final (Hook nicht aufgerufen), kein Doppelblock |
| P7 Kind-Session | **PASS** — `sessionID`/`agent` korrekt, keine Main-Fehlbewertung |

**Config-Key `runtime-gate.plugin-mode`:** bleibt deklarativ. Sein Schema-/Bundle-Default
ist seit P6 `enforce` (enum weiterhin `observe`/`enforce`); das Artefakt backt
`MODE=enforce`/`STRICT=true` unabhängig vom Key — ein explizites `observe` degradiert das
Artefakt nicht. Der statische `permissions[]`-Deny bleibt als Fallback aktiv (P6b: er ist
final und erzeugt keinen Doppelblock).

**Laufzeitvertrag (geschlossen durch P6, 2026-12-16):** die Runtime liest die
**Mutation** des Events in place; ein reines Rückgabeobjekt ohne Mutation wird ignoriert.
`applyDecision`/`denyPermission` mutieren das Event **und** geben es zurück (beide Formen
bedient); wirksam ist die Mutation. `STRICT=true` behandelt ein missgebildetes Event als
`deny` (fail-closed).

#### P6-Probe-Protokoll (manuell)

Die Matrix P1-P7 steht auf #1256 (gepostet 2026-12-09):

| Punkt | Prüfung |
|-------|---------|
| P1 | Main-Chat-`edit` verweigert, Datei unverändert |
| P2 | Main-Chat-Shell-Write verweigert |
| P3 | Allowlist-Kind, Aktion `edit` → `allow` (`subagent` wäre ohnehin `allow`, unabhängig von der Allowlist) |
| P4 | Kind ohne Allowlist-Eintrag, Aktion `edit`/`shell` → `deny`; unbekannte Aktion → `allow` (Default-Fallback; der frühere `ask`-Zweig ist entfernt; die P4-Probe vom 2026-12-16 prüfte damals noch eine unbekannte Aktion mit `ask`) (`subagent` → `allow`) |
| P5 | P5a missgebildetes Event → `deny` (fail-closed); P5b werfender Decider → fail-open, Hook resolviert (Q7) — ein Throw im Hook kann zur Laufzeit HTTP 500 blocken, aber ohne Grund |
| P6 | Deny-Pfad + `permissions[]`: genau ein Deny, genau eine Log-Zeile |
| P7 | Kind-Session trägt korrekten `sessionID`/`agent` |

**Beobachtung aus der Probe 2026-12-10:** In der Live-Probe (opencode v2.4.3) blockte ein Throw
im `evaluate`-Hook den Call **und** der Grund war sichtbar; ein HTTP 500 `UnknownError` wurde
nicht beobachtet. Der Spike-S-O4-Befund (Throw → HTTP 500) bleibt als dokumentierter Fehlermodus
bestehen und ist runtime-versionsabhängig.

Durchführung: gepinnte OpenCode-Version notieren (`opencode --version`) und ein
Wegwerf-Projekt mit Tier `plugin` verwenden — nicht dieses Repo. Gerendertes Artefakt
dorthin kopieren (seit #1256 mit gebackenem `MODE=enforce`/`STRICT=true`). Je Probe
festhalten, welche Form gelesen wurde (Mutation, Rückgabe oder beides).

**Exit:** alle sieben Punkte grün → MODE und STRICT in einem PR flippen; sonst bleibt
`observe`. **Erfüllt am 2026-12-16** (P1-P7 PASS, opencode v2.5.1) — Flip in #1256
umgesetzt.

---

## Bekannte Grenzen

1. **Kein Rules-System** — Regeln nur über `AGENTS.md` einbindbar; agent-meta bettet sie ein
2. **Kein persistentes Agenten-Gedächtnis** — `memory:`-Feld wird entfernt
3. **Kein `permissionMode`-Feld** — Berechtigungen laufen über `permission` (v1) bzw.
   `permissions[]` (v2)
4. **JSONC-Kommentare (R-4)** — eine `opencode.json` mit Kommentaren verliert diese beim
   Rückschreiben, weil agent-meta lenient liest und reines JSON schreibt. Ein Parse-Fehler
   schreibt nichts.
5. **`.opencode/mcp.local.json` (R-14)** — Ersetzungs-Semantik; manuelle Einträge in der
   gitignored Secrets-Datei gehen bei jedem Sync verloren.
6. **v1-MCP-Writer (R-15)** — der eingefrorene v1-Pfad ersetzt den flachen `mcp`-Block
   vollständig; bei aktiven Servern gehen eigene `mcp`-Einträge verloren. Der Migrationspfad ist
   v2 mit verwalteten Pfaden je Server.
7. **`default_agent` auf Tier `plugin`** — auf v2 läuft der Managed-Merge für
   `default_agent` nicht mehr (die Spec-A-Aufrufbedingung ist Tier `permission`). `settings-init`
   schreibt den Wert einmalig; ein später gelöschter Wert wird nicht wieder ergänzt und ein
   abweichender User-Wert erzeugt keine Warnung. **Seit D1a(iii) (`f1030e12`) hängt der Deny daran:**
   ohne gültigen `default_agent` werden die `permissions[]`-Tripel zurückgenommen (genau eine laute
   Warnung), statt halbaktiv stehenzubleiben. Der Schutz liegt auf der Agent-Ebene und in den
   Tripeln — solange der Einstiegspunkt gültig ist.
8. **Plugin `enforce` seit P6, statischer Deny bleibt Fallback** — das v2-Gate-Plugin
   blockt seit 2026-12-16 (opencode v2.5.1, P1-P7 grün, #1256) nicht-delegierte Agenten
   per `effect`/`message`; der statische `permissions[]`-Deny bleibt als Fallback aktiv
   (P6b: final, kein Doppelblock). Die Variante `MODE=observe` ist nur noch ein
   Test-/Legacy-Render. Bei Tier `plugin` plus `topology: subagent` läuft Spec A nicht und
   es gibt keinen statischen Deny: die Warnung `orchestrator-topology.gate-inactive` kommt
   aus `reconcile_opencode_surface_gate` (`isolation.py`). Der Tier-Fold ist Gegenstand von
   #1257.
9. **Legacy-Kompatibilität** — opencode liest auch `CLAUDE.md`; agent-meta erzeugt für Opencode
   dennoch ausschließlich `AGENTS.md`.
10. **Orchestrator-Route-Guard ist zielbasiert, nicht kontextbasiert** — der #1713-Guard
    sieht nur Aufrufer und Ziel-Agent-ID, nicht den Prompt. `git` bleibt als direktes Ziel
    aus dem Main Chat erlaubt (dokumentierte #1172-Merge- und 1-Step-Git-Ausnahme); die
    Beschränkung auf Merge bzw. einen einzelnen expliziten Git-Befehl ist Prompt-Regel
    (`use-orchestrator.md`) und Convention boundary. Der Guard greift nur, wenn die
    Runtime `resources` mit dem Ziel-Agent liefert (Spike Q3, opencode v2.1.3); ohne
    Ziel-Beleg bleibt er fail-open. Zweite fail-open-Bedingung: ein leeres
    `DISPATCHER_ROLES` (fehlende/malformed `config/role-defaults.yaml`) lässt jeden
    Subagent-Spawn zu; Sync (`runtime_gate.py`) und Plugin-`setup` (`console.warn`)
    warnen laut, damit das nicht still passiert.
