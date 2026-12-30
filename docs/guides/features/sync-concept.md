# agent-meta Sync-Konzept

Dieses Dokument beschreibt das Konzept zur Einbindung von `agent-meta` in konkrete
Projekte über ein versioniertes Python-Script und eine Konfigurationsdatei.

---

## Kernidee

Agenten-Dateien in einem Projekt sind **generierter Output** — kein manuell
gepflegter Inhalt. Den Projektkontext liefert die `CLAUDE.md` des Projekts.

```
agent-meta (Release vX.Y.Z)  +  .meta-config/project.yaml (im Projekt)
    = .claude/agents/*.md (generiert, nie manuell editieren)
```

---

## Beteiligte Dateien

### Im `agent-meta` Repository

```
agent-meta/
  agents/
    0-external/      ← Wrapper-Template für externe Skill-Agenten
    1-generic/       ← universelle Agenten
    2-platform/      ← plattformspezifische Agenten
    3-project/       ← projektspezifische Overrides (selten)
  scripts/
    sync.py          ← CLI-Entrypoint (argparse + main, ~260 Zeilen)
    lib/             ← Logik-Module (je ≤600 Zeilen)
  templates/         ← managed-block Templates (Extension, CLAUDE.md)
  config/            ← Framework-Konfiguration (nie manuell bearbeiten)
    project.yaml               ← Meta-Repo Selbst-Konfiguration
    role-defaults.yaml         ← Rollen-Defaults: model, memory, permissionMode
    dod-presets.yaml           ← DoD-Qualitätsprofile
    ai-providers.yaml          ← Provider-Konfiguration (Claude, Gemini, Continue)
    skills-registry.yaml       ← Skill-Registry: repos + skills (approved-Gate)
    project-config.schema.json ← JSON Schema für .meta-config/project.yaml
  snippets/          ← sprachspezifische Code-Snippets
  external/          ← Git Submodule (externe Skill-Repos via --add-skill)
  howto/
    sync-concept.md  ← dieses Dokument
    configs/
      CLAUDE.project-template.md
```

### Im Projekt-Repository

```
<projekt>/
  .agent-meta/               ← Git Submodule (agent-meta Repository)
  .meta-config/project.yaml     ← Sync-Konfiguration (manuell gepflegt, versioniert)
  CLAUDE.md                  ← bei "Claude" in ai-providers automatisch erstellt, danach manuell gepflegt
                               ├─ managed block (auto-aktualisiert bei jedem sync)
                               └─ handgeschriebener Rest (nie überschrieben)
  src/backend/CLAUDE.md      ← optional: ordnerspezifischer Kontext (nie von sync.py berührt)
  src/frontend/CLAUDE.md     ← optional: ordnerspezifischer Kontext (nie von sync.py berührt)
  CLAUDE.local.md            ← persönliche Präferenzen (gitignored, nie committen; von Claude Code geladen)
  .claude/                   ← Claude Code (immer wenn "Claude" in ai-providers)
    settings.json            ← Team-Permissions (committed ins Repo)
    settings.local.json      ← persönliche Permissions (gitignored, nie committen)
    agents/                  ← vollständig generiert, nie manuell editieren
      orchestrator.md
      developer.md
      tester.md
      feature.md
      agent-meta-manager.md
      ...
    snippets/                ← kopiert aus agent-meta/snippets/
    skills/                  ← kopiert aus external/ Submodulen
    rules/                   ← auto-loaded in alle Agenten + Hauptchat
      *.md                     ← von agent-meta verwaltet (sync.py, mit Variablensubstitution)
      meine-regel.md           ← projekt-eigen (nie von sync.py berührt)
    hooks/                   ← kopiert aus agent-meta/hooks/ + in settings.json registriert
    commands/                ← Custom Slash Commands (/project:<name>), manuell angelegt
      deploy.md                ← → /project:deploy (läuft im Hauptkontext, kein isolierter Context)
    3-project/               ← handgeschrieben, nie von sync.py überschrieben
      <prefix>-<rolle>-ext.md  ← Extension (additiv geladen)
      <rolle>.md               ← Override (ersetzt Agenten komplett)
  .gemini/                   ← Gemini CLI (nur wenn "Gemini" in ai-providers)
    GEMINI.md                ← Kontext-Datei mit managed block
    agents/                  ← generierte Agenten (kein permissionMode/memory)
    settings.json            ← Skeleton (einmalig angelegt)
    .agents/hooks.json       ← Antigravity-Hooks-Registrierung (issue #674 Phase 3.1;
                               committed; Hooks laufen via Übersetzungs-Adapter)
    .agents/hooks/           ← gespiegelte Hook-Skripte (committed)
  .continue/                 ← Continue (nur wenn "Continue" in ai-providers)
    rules/
      project-context.md     ← Projekt-Kontext als Rule (alwaysApply: true, managed block)
    agents/                  ← Custom Agents (alwaysApply: false, explizit aufgerufen)
    config.yaml              ← Skeleton (einmalig angelegt, nie überschrieben)
  sync.log                   ← Protokoll des letzten Sync-Laufs (gitignore empfohlen)
```

### Team vs. Persönlich

| Datei | Committed? | Angelegt von | Zweck |
|-------|------------|--------------|-------|
| `CLAUDE.md` | Ja | sync.py (einmalig) | Projektregeln für alle |
| `CLAUDE.local.md` | Nein (gitignored) | sync.py (einmalig) | Persönliche Präferenzen |
| `.claude/settings.json` | Ja | sync.py (einmalig Skeleton + Hooks-Merge) | Team-Permissions + Hooks |
| `.claude/settings.local.json` | Nein (gitignored) | sync.py (einmalig) | Persönliche Permissions |

`CLAUDE.local.md` wird einmalig aus `templates/configs/CLAUDE.personal-template.md` kopiert und danach nie wieder von sync.py angefasst. Jeder Entwickler füllt sie für sich aus. Claude Code lädt sie zusammen mit `CLAUDE.md`. Eine ältere `CLAUDE.personal.md` wurde von Claude Code nie geladen: sync.py lässt sie unverändert, legt dann keine `CLAUDE.local.md` an und warnt — bitte in `CLAUDE.local.md` umbenennen (IC-15 Nr. 9).

---

## Abgrenzung: rules/ vs. 3-project/ vs. commands/

| Mechanismus | Scope | Laden | Quelle | Von sync.py verwaltet |
|-------------|-------|-------|--------|----------------------|
| `.claude/rules/*.md` | **Alle** Agenten + Hauptchat | Automatisch | agent-meta + Projekt | Ja (agent-meta-Rules) / Nein (projekt-eigene) |
| `.claude/3-project/*-ext.md` | **Ein** Agenten-Typ | Explizit per Read-Hook | Projekt | Nein |
| `.claude/commands/*.md` | Hauptchat (kein isolierter Kontext) | Als Slash-Command `/project:<name>` | agent-meta + Projekt | Ja (agent-meta-Commands) / Nein (projekt-eigene) |

**Wann was:**
- Regel gilt für alle Agenten und Hauptchat → `.claude/rules/`
- Zusatzwissen für einen spezifischen Agenten → `.claude/3-project/<rolle>-ext.md`
- Wiederkehrender Einzel-Workflow im Hauptchat → `.claude/commands/`

---

## Entscheidungen

| Thema | Entscheidung |
|-------|-------------|
| agent-meta Einbindung | **Git Submodule** unter `.agent-meta/` |
| Script-Aufruf | Immer aus agent-meta: `py .agent-meta/scripts/sync.py` |
| CLAUDE.md Erstellung | Automatisch wenn `"Claude"` in `ai-providers` und Datei fehlt |
| CLAUDE.md managed block | Automatisch bei jedem sync aktualisiert (nur wenn `"Claude"` in `ai-providers`) |
| Fehlende Variablen | **Grace-Warnung bis 2.1.0** — Platzhalter bleibt sichtbar; ab 2.1.0 bricht der Sync mit `SyncError` ab (`63b12bde`) |
| Agenten-Dateinamen | **Generisch** — kein Projekt-Prefix: `developer.md`, `tester.md` |

---

## .meta-config/project.yaml

Die einzige Konfigurationsdatei die das Projekt pflegt.

```yaml
# .meta-config/project.yaml
agent-meta-version: "0.26.0"

ai-providers:
  - Claude

platforms:
  - sharkord

roles:
  - orchestrator
  - developer
  - tester
  - validator
  - requirements
  - documenter
  - git
  - release
  - docker
  - ideation
  - meta-feedback
  - feature
  - agent-meta-manager
  - agent-meta-scout

project:
  name: sharkord-vid-with-friends
  prefix: vwf
  short: vid-with-friends

variables:
  PROJECT_NAME: sharkord-vid-with-friends
  COMMUNICATION_LANGUAGE: Deutsch
  BUILD_COMMAND: bun run build
  TEST_COMMAND: bun test
  # ... weitere Variablen
```

### Felder

| Feld | Bedeutung |
|------|-----------|
| *(optional)* | Schema-Validierung via `.agent-meta/config/project-config.schema.json` kann in der IDE eingebunden werden |
| `agent-meta-version` | Welches Release von agent-meta genutzt wird |
| `ai-providers` | Array der aktiven Provider: `["Claude"]`, `["Claude", "Gemini", "Continue"]` etc. |
| `ai-provider` | Legacy (String) — weiterhin unterstützt; `"Claude"` aktiviert CLAUDE.md auto-init, managed block, settings.json + .gitignore |
| `platforms` | Aktive Plattformen — bestimmt welche `2-platform/<plattform>-*.md` einbezogen werden |
| `roles` | Whitelist der zu generierenden Rollen — fehlt der Key, werden alle Rollen generiert |
| `project.name` | Vollständiger Projektname |
| `project.prefix` | Kurzpräfix für Extension-Dateinamen (`vwf-developer-ext.md`) |
| `project.short` | Kurzname (informativ) |
| `gitignore` | Konfigurierbares .gitignore-Verhalten für generierte und Settings-Dateien |
| `model-overrides` | Modell pro Rolle überschreiben (z.B. `"git": "haiku"`) |
| `permission-mode-overrides` | permissionMode pro Rolle überschreiben (z.B. `"validator": "default"`) |
| `memory-overrides` | Memory-Scope pro Rolle überschreiben (z.B. `"validator": "local"`) |
| `hooks` | Hooks aktivieren — `"dod-push-check": { "enabled": true }` |
| `external-skills` | Externe Skills aktivieren — `"my-skill": { "enabled": true }` |
| `variables` | Alle `{{VARIABLE}}` die in Agenten und CLAUDE.md ersetzt werden |

---

## sync.py — Verhalten

### Aufruf-Modi

```bash
# Normaler Sync — generiert Agenten, Rules, Hooks, aktualisiert CLAUDE.md managed block
py .agent-meta/scripts/sync.py 

# Erst-Einrichtung — erzeugt auch CLAUDE.md, settings.json, settings.local.json, .gitignore
py .agent-meta/scripts/sync.py --init

# Vorschau ohne Schreiben
py .agent-meta/scripts/sync.py --dry-run

# Extension erstmalig anlegen
py .agent-meta/scripts/sync.py --create-ext developer
py .agent-meta/scripts/sync.py --create-ext all

# Managed block in bestehenden Extensions aktualisieren
py .agent-meta/scripts/sync.py --update-ext

# Projekt-eigene Rule anlegen (nie von sync.py überschrieben)
py .agent-meta/scripts/sync.py --create-rule security-policy

# Projekt-eigenen Hook anlegen (Vorlage)
py .agent-meta/scripts/sync.py --create-hook my-hook

# Externen Skill als Submodul registrieren + config-Eintrag anlegen
py .agent-meta/scripts/sync.py --add-skill <repo-url> --skill-name <name> --source <path> --role <role>
```

### Schreibverhalten pro Schicht / Datei

| Datei / Schicht | Verhalten | Wann |
|-----------------|-----------|------|
| `.claude/agents/*.md` | **Immer überschreiben** + veraltete löschen; eigene Dateien vorher sichern (siehe unten) | Jeder Sync (wenn "Claude" aktiv) |
| `.claude/rules/*.md` (verwaltet) | **Immer überschreiben** + stale löschen | Jeder Sync (wenn "Claude" aktiv) |
| `.claude/hooks/*.sh` (verwaltet) | **Immer überschreiben** + stale löschen | Jeder Sync (wenn "Claude" aktiv) |
| `.claude/settings.json` (Hooks) | **Hooks mergen** — managed Hooks aktualisieren | Jeder Sync (wenn "Claude" aktiv) |
| `CLAUDE.md` managed block | **Immer aktualisieren** | Jeder Sync (wenn "Claude" aktiv) |
| `.gemini/agents/*.md` | **Immer überschreiben** + veraltete löschen; eigene Dateien vorher sichern (siehe unten) | Jeder Sync (wenn "Gemini" aktiv) |
| `.gemini/GEMINI.md` managed block | **Immer aktualisieren** | Jeder Sync (wenn "Gemini" aktiv) |
| `.continue/agents/*.md` | **Immer überschreiben** + veraltete löschen; eigene Dateien vorher sichern (siehe unten) | Jeder Sync (wenn "Continue" aktiv) |
| `.continue/rules/project-context.md` managed block | **Immer aktualisieren** | Jeder Sync (wenn "Continue" aktiv) |
| `.gitignore` | **Fehlende Einträge ergänzen** | Jeder Sync |
| `CLAUDE.md` | **Einmalig anlegen** aus Template | Einmalig, wenn nicht vorhanden |
| `CLAUDE.local.md` | **Einmalig anlegen** aus Template | Einmalig, wenn weder sie noch eine alte `CLAUDE.personal.md` vorhanden ist |
| `.claude/settings.json` (Skeleton) | **Einmalig anlegen** | Einmalig, wenn nicht vorhanden |
| `.claude/settings.local.json` | **Einmalig anlegen** (Skeleton, gitignored) | Einmalig, wenn nicht vorhanden |
| `.gemini/GEMINI.md` | **Einmalig anlegen** aus Template | Einmalig, wenn nicht vorhanden |
| `.gemini/settings.json` | **Einmalig anlegen** (Skeleton) | Einmalig, wenn nicht vorhanden |
| `.continue/rules/project-context.md` | **Einmalig anlegen** aus Template | Einmalig, wenn nicht vorhanden |
| `.continue/config.yaml` | **Einmalig anlegen** (Skeleton) | Einmalig, wenn nicht vorhanden |
| `.claude/3-project/*-ext.md` | **Einmalig anlegen** via `--create-ext` | Manuell angefordert |
| `.claude/rules/*.md` (projekt-eigen) | **Nie anfassen** — nicht in `.agent-meta-managed` | — |
| `.meta-config/context-hashes.json` | **Aktualisieren** mit Hashes der generierten Static Header | Jeder Sync |
| Wrapper und Dateien eines inaktiven externen Skills | **Nur Eigenes löschen**, je Datei mit Sicherung | Jeder Sync |
| Agenten eines nicht aktiven Providers | **Nur Dateien mit agent-meta-Marker löschen**, mit Sicherung | Jeder Sync |
| Kontextdatei eines nicht aktiven Providers (z. B. `AGENTS.md`) | **Nur nach Zustimmung löschen**, mit Sicherung | Jeder Sync |
| `sync.log` | Überschreiben | Jeder Lauf |

> Einmalige Aktionen für Claude (CLAUDE.md, settings.json, CLAUDE.local.md) sind nur aktiv wenn `"Claude"` in `ai-providers` steht.
> Für Gemini und Continue: Kontext-Datei + Settings werden beim ersten sync ohne `--init` angelegt.

### Schutz eigener Dateien (#1742)

- **Besitz:** Ein Agent gilt nur dann als generiert, wenn er einen agent-meta-Marker trägt (z. B. `generated-from:` im Frontmatter). Der Index `.agent-meta-managed` ist dafür kein Nachweis. Bei Commands zählt weiterhin der Index.
- **Sicherung:** Heißt ein eigener Agent oder Command wie ein generierter, sichert der Sync ihn vor dem Überschreiben byte-genau als `<datei>.user-backup-<YYYYmmdd-HHMMSS>`. Diese Sicherungen löscht agent-meta nie; sie sind gitignored und können von Hand entfernt werden. `.sync-backup-*` wird dagegen nach Alter und Anzahl aufgeräumt. Beide Backup-Namen enden nicht auf `.md`/`.sh` und werden deshalb von Agent-, Command- und Hook-Loadern nicht geladen (#1692).
- **Marker bleibt, Datei von Hand geändert:** Der Agent wird ohne `.user-backup-*` überschrieben. Hier hilft nur die Drift-Sicherung (`.sync-backup-*`).
- **Sicherung schlägt fehl:** Im Terminal fragt der Sync je Datei (`[j/N]`, Standard: behalten). Ohne Terminal (CI, Admin-UI, Agent) bleibt die Datei, mit Warnung.
- **Kontextdateien nicht aktiver Provider:** Der Sync fragt im Terminal bei jedem Lauf und löscht nur nach Zustimmung. Ohne Terminal bleiben sie. Symlinks werden nie gelöscht oder verfolgt.
- **`--force-user-files`:** ersetzt die Rückfrage. Nur mit ausdrücklicher Freigabe des Nutzers verwenden; Agenten müssen vorher fragen. Eine Kontextdatei wird auch damit nur nach erfolgreicher Sicherung gelöscht. `--force` hat hier keine Wirkung.
- **`--dry-run` / `--check`:** fragt nie und zeigt `would ask: …`.
- **Inaktive externe Skills:** Entfernt werden nur der Wrapper mit Marker sowie unveränderte Skill-Dateien, die der Sync geschrieben hat. Der Skill-Ordner bleibt wegen der Sicherungen stehen.
- **Skill-Repos** (`external/<repo>`) mit geänderten, neuen oder ignorierten Dateien, Stash oder ungepushten Commits bleiben, ebenso ein `.git/modules/<repo>` ohne Checkout. Die Warnung nennt den Pfad; aufräumen muss der Nutzer.

**Noch ungeschützt:** Hooks, Release-Gates, Snippets, die Dateien **aktiver** externer Skills, Lazy-Rule-Skills, Continue-Rollen-Prompts und `--deactivate-providers`. Gleichnamige eigene Dateien werden dort weiterhin ohne diese Prüfung ersetzt oder gelöscht.

### CLAUDE.md managed block

Beim normalen Sync wird der Block zwischen
`<!-- agent-meta:managed-begin -->` und `<!-- agent-meta:managed-end -->` immer aktualisiert:
- Enthält die aktuelle Agenten-Hints-Tabelle (`AGENT_HINTS`)
- Zeigt Version + Datum des letzten Syncs
- Fehlt der Block: `[WARN]` im Log mit Hinweis zum manuellen Einfügen

### Variablen-Befüllung

Alle `{{VARIABLE}}` in jeder Agenten-Datei werden mit Werten aus `variables` ersetzt.

**Auto-injiziert** (nicht in config nötig):

| Variable | Inhalt |
|----------|--------|
| `{{AGENT_META_VERSION}}` | Version aus `VERSION`-Datei |
| `{{AGENT_META_DATE}}` | Aktuelles Datum |
| `{{AGENT_HINTS}}` | Agenten-Tabelle aus `hint`-Feldern der Templates |
| `{{AI_PROVIDER}}` | Aktive Provider aus `ai-providers` (kommagetrennt) |
| `{{PREFIX}}` | Aus `project.prefix` |
| `{{PROMPT_INJECTION_DEFENSE_BLOCK}}` | Kanonischer Prompt-Injection-Defense-Hinweis aus `snippets/security/prompt-injection-defense.md`, injiziert in Rollen die externe/Drittanbieter-Inhalte lesen |
| `{{RELEASE_CHECKLIST_MODE}}` | Modus der Release-Checkliste (`off`, `advisory`, `strict`), Default `advisory` |
| `{{RELEASE_CHECKLIST_ENABLED}}` | `true`, sobald der Modus nicht `off` ist — steuert den Checklisten-Block in `release.md` |
| `{{%RELEASE_CHECKLIST_BLOCK%}}` | Gerenderter Prosa-Block der Release-Checkliste, leer bei `off` (escaped, Issue #1082) |
| `{{%TEST_ENVIRONMENT_BLOCK%}}` | Markdown-Block der deklarierten Test-Umgebungen aus `test-environments`, leer wenn nicht konfiguriert |
| `{{%TEST_ENVIRONMENTS_SET%}}` | `true`/`false`; steuert das Gate um den Block in den Rollen-Templates |
| `{{PROJECT_CONTEXT_MODE}}` | Effective `project-context-injection.mode` (`all`, `core+orchestrator`, `core+whitelist`, `core`); default `all` |
| `{{PROJECT_CONTEXT_INJECTED}}` | `true`/`false` per role — whether the embedded project-context paragraph is included; otherwise the `{{CONTEXT_FILE}}` pointer is used |

Unbekannte Variablen (kein Wert in Config) — Grace-Fenster bis `2.1.0` (`63b12bde`):
- bis `2.1.0`: Platzhalter bleibt unverändert sichtbar, Eintrag im Logfile unter `WARNINGS`; die Warnung nennt den künftigen Fehler wörtlich
- ab `2.1.0`: der Sync bricht ab: `SyncError: Unknown placeholder {{KEY}} in <datei> — not found in config variables.`
- ausgewertet wird nur, was den Conditional-Strip überlebt: ein Token in einem inaktiven `{{#if}}`/`{{#unless}}`-Zweig warnt nicht und bricht nicht ab (Conditionals werden vor den Variablen aufgelöst)
- `PAL_*` wird unverändert durchgereicht (kein Warnen, kein Abbruch)

Escape-Syntax: `{{%VAR%}}` → rendert als `{{VAR}}` ohne Substitution (für Dokumentation).

---

## Logfile (sync.log)

Nach jedem Lauf wird `sync.log` im Projekt-Root geschrieben (überschreibt den vorherigen).

```
============================================================
agent-meta sync — 2026-04-07 10:00:00
============================================================
Config:    .meta-config/project.yaml
Source:    .agent-meta/ (v0.21.1-beta)
Mode:      sync
Platforms: sharkord

ACTIONS
-------
[PROVIDER] Claude
[WRITE   ]  .claude/agents/orchestrator.md                 (1-generic/orchestrator.md)
[WRITE   ]  .claude/agents/developer.md                    (1-generic/developer.md)
[WRITE   ]  .claude/agents/feature.md                      (1-generic/feature.md)
[WRITE   ]  .claude/agents/agent-meta-manager.md           (1-generic/agent-meta-manager.md)
[WRITE   ]  .claude/agents/release.md                      (2-platform/sharkord-release.md)
[WRITE   ]  .claude/agents/docker.md                       (2-platform/sharkord-docker.md)
[COPY    ]  .claude/rules/issue-lifecycle.md               (rules/1-generic/issue-lifecycle.md)
[COPY    ]  .claude/hooks/dod-push-check.sh                (hooks/1-generic/dod-push-check.sh)
[UPDATE  ]  CLAUDE.md                                      (managed block)

[PROVIDER] Continue
[WRITE   ]  .continue/agents/orchestrator.md               (1-generic/orchestrator.md)
[WRITE   ]  .continue/agents/developer.md                  (1-generic/developer.md)
[UPDATE  ]  .continue/rules/project-context.md             (managed block)

SKIPPED
-------
[SKIP]   CLAUDE.md                                         (already exists)
[SKIP]   .claude/settings.local.json                       (already exists)

INFO
----
[INFO]   .claude/agents/home-organization-specialist.md    (skill disabled)
[INFO]   dod-push-check hook                               (not enabled in config)

WARNINGS
--------
(none)

SUMMARY
-------
12 action(s)  |  2 skipped  |  0 warning(s)
Logfile: sync.log
```

### Warnungen bei minimaler Config

Referenz-Config: `tests/scenarios/configs/01-minimal-claude.project.yaml` (ein Provider
`Claude`, Rollen `orchestrator`, `developer`, `git`, keine optionalen Blöcke; mit passender
`agent-meta-version`). Ein frischer `sync.py --init` erzeugt genau **9** Warnungen:

| Anzahl | Warnung | Bedeutung / Aktion |
|---|---|---|
| 6 | `active-set.pipeline-dropped` | Eine Pipeline braucht eine inaktive Rolle; die Zeile nennt Pipeline, Rollen, Gate und wie man sie aktiviert (`To enable: ...`). |
| 1 | `orchestrator.strict is not configured` | Übergangshinweis bis 2.1.0; `orchestrator.mode: strict` oder `advisory` setzen. |
| 1 | `surface-unverified` | Provider-Oberfläche ohne Runtime-Beleg; im Harness prüfen oder den dokumentierten Grund in `config/provider-capabilities.yaml::surface_rationale` akzeptieren. |
| 1 | `context.agent-description-budget` | Hinweis auf die immer geladenen Agent-Beschreibungen; lange Beschreibungen kürzen (advisory, kein hartes Limit). |

Dasselbe Projekt mit drei Providern (`Claude`, `Opencode`, `Gemini`) erzeugt **13**
Warnungen: dieselben 6 Pipeline-Drops und 1× `orchestrator.strict`, dazu je Provider
`surface-unverified` und `context.agent-description-budget` (3×). Kein
`context.over-soft-cap` für die geteilte `AGENTS.md`: der frühere Gemini-Cap (12000
Zeichen) war ein UNVERIFIED Per-Rule-File-Wert und ist seit #1755 entfernt; ein
Projekt-Override/Waiver steht in `context_file.soft_cap_override`.

Jede Zeile enthält ihre Aktion; die `consistency-check`-Ausgabe von `--validate` hängt
zusätzlich eine `-> ...`-Empfehlung an, und `sync.log` übernimmt diese Empfehlung seit
#1692. Eine abweichende `agent-meta-version` ergänzt genau eine weitere Warnung mit der
konkreten Aktion (`update the pin to ...`). Wiederholte Rollen-Fehler aus der
Pipeline-Validierung werden nicht mehr pro Stage gemeldet; es bleibt die eine
`active-set.pipeline-dropped`-Zeile pro Pipeline.

#### `report.completeness` auf Bestandsberichten

Der Report-Contract prüft `docs/analysis/` und `docs/audits/` (Status-Header in den ersten
20 Zeilen und `## Nicht geprüft`/`## Not verified`). Bestandsberichte ohne Kopf oder
Sektion bleiben bewusst **WARNING** (Ratchet, kein Massen-Backfill); sobald ein Bericht
geändert wird, ist derselbe Befund **ERROR**. Die Empfehlung nennt beides und die
Korrektur; bestehende Berichte werden beim nächsten inhaltlichen Edit ergänzt.

> **Multi-Provider Dokumentation:** [docs/providers/multi-provider.md](multi-provider.md) — vollständige Beschreibung
> aller Provider (Claude, Gemini, Continue), Frontmatter-Unterschiede, Stale-Tracking, Troubleshooting.

---

## .gitignore Konfiguration

sync.py verwaltet einen managed block in `.gitignore`. Das Verhalten ist per `project.yaml` konfigurierbar:

```yaml
gitignore:
  local: true       # Standard: persönliche Dateien sind gitignored (settings.local.json, CLAUDE.local.md, CLAUDE.personal.md)
  generated: false  # Standard: generierte Dateien sind committed (agents/, rules/, hooks/)
  settings: false   # Standard: Settings-Dateien sind committed (settings.json, GEMINI.md)
  ignore-provider-dirs: false  # ganze Provider-Verzeichnisse statt Sub-Pfaden gitignoren (issue #557)
```

| Flag | Standard | `true` bedeutet |
|------|----------|-----------------|
| `local` | `true` | `.claude/settings.local.json`, `CLAUDE.local.md`, `CLAUDE.personal.md`, `sync.log` → gitignored |
| `generated` | `false` | `agents/`, `rules/`, `hooks/`, `commands/` aller aktiven Provider → gitignored |
| `settings` | `false` | `settings.json`, `config.yaml` der Provider → gitignored |
| `ignore-provider-dirs` | `false` | Ganze Provider-Root-Verzeichnisse (`.claude/`, `.gemini/`, …) statt der provider-internen Sub-Pfade → gitignored |
| `keep` | `[]` | Projekteigene Pfade unter einer ignorierten Root, die versionierbar bleiben müssen (nur mit `ignore-provider-dirs: true`, issue #746) |

**Hinweis:** die Kontextdatei jedes Providers (`CLAUDE.md`, `AGENTS.md`, `MAMMOUTH.md`, …) wird nie gitignored — sie enthält handgeschriebene Sektionen außerhalb des managed blocks.

**`generated: true` empfohlen wenn:**
- Das Team sync.py bei jedem Checkout neu ausführt (CI/CD)
- Diff-Noise bei Sync-Updates störend ist
- Das Repo möglichst klein bleiben soll

### `ignore-provider-dirs: true` — ganze Provider-Verzeichnisse (issue #557)

Mit diesem Toggle erhält der managed block ganze Provider-Root-Verzeichnisse statt
der provider-internen Sub-Path-Allowlist:

- Pro aktivem Provider wird die Provider-Root (`.claude/`, `.gemini/`, `.opencode/`,
  `.continue/`, `.github/copilot/`, `.mammouth/`, `.codex/` + `.agents/`, `.zcode/`,
  `.kimi-code/`) gitignored. Die Wurzeln kommen aus `provider_root_dirs` in
  `config/ai-providers.yaml` (Fallback: erstes dot-präfixiertes Pfadsegment von
  `agents_dir`; Copilot/Codex brauchen deshalb den expliziten Key).
- Redundante Sub-Pfade **innerhalb** einer ignorierten Wurzel (z.B.
  `.claude/settings.local.json`, `.gemini/pending-tasks.md`, `.claude/agents/`)
  werden aus der Berechnung herausgefiltert.
- Repo-Root-Dateien bleiben unverändert: `sync.log`, `CLAUDE.local.md`, `CLAUDE.personal.md`,
  `AGENTS.personal.md`, `.mcp.json`, `opencode.json` folgen weiterhin ihren
  Kategorien (`local`/`settings`); Top-Level-Context-Files (`CLAUDE.md`,
  `AGENTS.md`, `MAMMOUTH.md`) werden nie pauschal ignoriert.
- Nicht-Provider-Einträge (env-Scripts, MCP-Secrets-Dateien, Skill-Einträge)
  bleiben unverändert.
- `gitignore.exceptions` wirkt weiter — z.B. nimmt `exceptions: [".claude/"]`
  die Claude-Root wieder aus dem Block heraus.
- Codex-Besonderheit: `rules_dir: rules` liegt am Repo-Root und wird **nie** als
  Provider-Root behandelt (nur über `gitignore.generated` steuerbar wie bisher).

**Hinweis (Additiv-Verhalten):** Bei aktivem Claude wird der managed block bei
jedem Sync exakt neu geschrieben — alte Sub-Pfad-Einträge fallen nach dem
Einschalten beim nächsten Sync heraus. Ohne aktives Claude wird additiv
ergänzt; dort bleiben bereits geschriebene Einträge erhalten (redundant,
harmlos).

### `gitignore.keep` — projekteigene Pfade unter einer ignorierten Root (issue #746)

Mit `ignore-provider-dirs: true` wird die ganze Provider-Root (`.claude/`)
ignoriert. Projekteigene, nicht generierte Dateien darunter (z.B. eine
Projekt-Extension `.claude/3-project/<rolle>-ext.md` oder eine projekteigene
Regel `.gemini/rules/test-scope.md`) werden dadurch unversionierbar — und ein
reines `!.claude/3-project/` wirkt **nicht**, weil Git eine Datei nicht
wieder einschließen kann, deren Elternverzeichnis ausgeschlossen ist.

```yaml
gitignore:
  ignore-provider-dirs: true
  keep:
    - .claude/3-project/            # ganzes Verzeichnis behalten
    - .gemini/rules/test-scope.md   # einzelne Datei behalten
```

Pro betroffener Root schreibt der managed block dann einen **Content-Exclude**
(`/.claude/*`) statt des Whole-Dir-Exclude (`.claude/`) und danach
Re-Include-Negationen für jeden keep-Pfad:

```
/.claude/*
/.gemini/*
/.gemini/rules/*
!/.claude/3-project/
!/.gemini/rules/
!/.gemini/rules/test-scope.md
```

**Präzedenz (wichtig):** Git gilt *last-match-wins*. Der Exclude
(`/.claude/*`) muss **vor** der Negation (`!/.claude/3-project/`) stehen —
sonst ist die Negation ein No-op. Der managed block sortiert deshalb nicht
alphabetisch (dort stünde `!` vor `/`), sondern schreibt erst alle
nicht-negierten, dann alle negierten Einträge. Geschachtelte Einzeldateien
brauchen für jedes Zwischenverzeichnis ein Re-Include + erneuten Content-Exclude,
damit nur der keep-Pfad überlebt und Geschwister ignoriert bleiben.

- `keep` wirkt **nur** mit `ignore-provider-dirs: true` (ohne Toggle ist die
  Root nicht ignoriert, es gibt nichts wieder einzuschließen).
- `sync.py --validate` warnt, wenn ein keep-Pfad trotzdem noch ignoriert ist
  (z.B. weil eine Legacy-`.claude/`-Regel außerhalb des managed blocks ihn
  überschattet) — dann die Alt-Regel entfernen und neu syncen.

---

## Ordner-level CLAUDE.md

Claude Code lädt CLAUDE.md-Dateien **aus allen Unterordnern** automatisch wenn man sich in diesem Verzeichnis befindet. Das ist ein nativer Claude Code Feature — agent-meta berührt diese Dateien nicht.

**Einsatz:** Wenn ein Unterordner eigene, spezifische Konventionen braucht die im Haupt-CLAUDE.md zu viel Platz wären.

```
src/
  backend/
    CLAUDE.md    ← Nur für Backend-Dateien: DB-Konventionen, API-Patterns
  frontend/
    CLAUDE.md    ← Nur für Frontend: Component-Struktur, CSS-Konventionen
scripts/
  CLAUDE.md      ← Script-spezifische Hinweise (z.B. Shell-Konventionen)
```

**Abgrenzung:**

| Mechanismus | Scope | Geladen von |
|-------------|-------|-------------|
| `CLAUDE.md` (Root) | Gesamtprojekt | Claude Code automatisch |
| `<ordner>/CLAUDE.md` | Nur dieser Ordner | Claude Code automatisch (wenn im Ordner) |
| `.claude/3-project/*-ext.md` | Nur ein Agenten-Typ | Agent selbst per Read-Hook |

Ordner-level CLAUDE.md eignet sich für allgemeine Konventionen. Für agentenspezifisches Wissen → Extension (`-ext.md`).

---

## Multi-Tool Strategie (AGENTS.md)

Verschiedene AI-Tools nutzen verschiedene Konfigurationsdateinamen:
- `CLAUDE.md` → Claude Code
- `AGENTS.md` → OpenAI / generisch
- `.cursor/rules/` → Cursor

**Empfohlene Strategie für Multi-Tool-Teams:**

```bash
# AGENTS.md als primäre Datei, CLAUDE.md als Symlink
mv CLAUDE.md AGENTS.md
ln -s AGENTS.md CLAUDE.md          # Unix/macOS
# mklink CLAUDE.md AGENTS.md       # Windows (als Admin)
```

Oder umgekehrt: CLAUDE.md primär (von agent-meta verwaltet), AGENTS.md als Symlink:
```bash
ln -s CLAUDE.md AGENTS.md
```

**Einschränkungen:**
- Windows: Symlinks benötigen Admin-Rechte oder Developer Mode
- agent-meta generiert immer `CLAUDE.md` als primäre Datei — der managed block wird nur in `CLAUDE.md` eingefügt
- `AGENTS.md` wird von sync.py nicht verwaltet — manuell oder als Symlink pflegen

**Wann sinnvoll:** Teams die Claude Code + andere Tools (Cursor, Copilot, OpenAI API) parallel nutzen.

---

## Update-Flow

### Neues agent-meta Release einbinden

```bash
# 1. Submodul auf neue Version bringen
cd .agent-meta && git fetch && git checkout v0.21.1-beta && cd ..
git add .agent-meta

# 2. Version in Config aktualisieren
# .meta-config/project.yaml: "agent-meta-version": "0.21.1-beta"

# 3. Sync ausführen — alle Agenten, Rules und Hooks werden neu generiert
py .agent-meta/scripts/sync.py 

# 4. Ergebnis prüfen + committen
git add .claude/ .gemini/ .continue/ .meta-config/project.yaml CLAUDE.md
git commit -m "chore: upgrade agent-meta to v0.21.1-beta"
```

### Neue Variable ergänzen

```bash
# 1. Variable in .meta-config/project.yaml ergänzen
# 2. Sync ausführen — befüllt alle Agenten + CLAUDE.md managed block
py .agent-meta/scripts/sync.py 
```

---

## Stale Agent Cleanup

Wenn eine Rolle aus `config['roles']` entfernt wird, löscht sync.py die zugehörige Datei beim nächsten Sync automatisch:

```
[DELETE  ]  .claude/agents/docker.md    (role removed from config)
```

Das gilt für alle generisch generierten Agenten. **Externe Skill-Agenten** (`.claude/agents/<role>.md` aus `0-external/`) werden nicht gelöscht — sie werden nur über `enabled: false` in `config/skills-registry.yaml` deaktiviert.

---

## Was NIEMALS manuell editiert wird

```
.claude/agents/*.md    ← vollständig generiert
                          Manuelle Änderungen werden beim nächsten sync überschrieben
                          Nicht mehr benötigte Dateien werden automatisch gelöscht
                          Eigene Dateien ohne Marker: siehe "Schutz eigener Dateien"
```

Projektspezifisches Wissen gehört in:
- **Extension** `.claude/3-project/<prefix>-<rolle>-ext.md` — additiv, nie überschrieben
- **Override** `.claude/3-project/<rolle>.md` — ersetzt Agenten komplett, nie überschrieben

---

## Drift-Erkennung: context-hashes.json

Seit dem Feature "provider-context-generation-revamp" speichert `sync.py` die Hashes der generierten statischen Header in einem Sidecar-File:

```
.meta-config/context-hashes.json
```

**Inhalt:**
```json
{
  "version": 1,
  "hashes": {
    "claude": "sha256:abcdef...",
    "gemini": "sha256:123456...",
    "continue": "sha256:fedcba..."
  }
}
```

**Zweck:**
- Erkennt wenn User die context files manuell bearbeitet hat (Drift)
- Unterscheidet zwischen "Benutzer hat was geändert" und "sync.py braucht Re-Run"
- Ermöglicht automatische Backups bei Drift (`CLAUDE.md.sync-backup-<timestamp>`)

**Wichtig: Mit Git committen** — nicht gitignoren. Dadurch funktioniert Drift-Erkennung über Rechner und CI hinweg.

**Nutzen:**
- `sync.py --dry-run --check` prüft ob context files aktuell sind (via Hash-Vergleich)
- CI-Pipelines können damit feststellen ob context files neu generiert werden müssen

---

## Abhängigkeiten des Scripts

- Python 3.8+
- Pflicht: nur stdlib (`json`, `pathlib`, `argparse`, `re`, `shutil`, `datetime`)
- Optional: `jsonschema` — wenn installiert, wird `.meta-config/project.yaml` gegen `config/project-config.schema.json` validiert
