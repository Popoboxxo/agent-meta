# Rules — Projekt-globale Regeln für alle Agenten

> Dieses Dokument beschreibt das Rules-System in agent-meta: wie Rules strukturiert,
> versioniert und per `sync.py` in Projekte synchronisiert werden.

---

## Was sind Rules?

Claude Code lädt Dateien aus `.claude/rules/` automatisch in den Kontext **jedes Agenten** —
ohne explizites Read-Tool. Ideal für Regeln die projekt-global gelten:

- Security-Policies
- Coding-Konventionen die alle Agenten kennen sollen
- Naming-Regeln, Commit-Format, Review-Checklisten
- Plattformspezifische Constraints (z.B. Sharkord-Plugin-Grenzen)

**Abgrenzung zu Extensions** (`.claude/3-project/*-ext.md`):

| | Extensions | Rules |
|---|---|---|
| Scope | Ein Agenten-Typ | **Alle Agenten** |
| Laden | Explizit per Read-Hook | **Automatisch** |
| Quelle | Projekt schreibt selbst | Alle 4 Schichten |
| Für | Detailwissen eines Agenten | Globale Policies |

---

## Vier-Schichten-Modell

```
rules/
  0-external/       ← aus externen Skill-Repos (via Git Submodule)
  1-generic/        ← universell, von agent-meta bereitgestellt
  2-platform/       ← plattformspezifisch (überschreibt 1-generic bei gleichem Namen)
  3-project/        ← Projekt-eigene Rules: deklarativ in project.yaml,
                      materialisiert nach .claude/3-project/rules/
```

**Override-Priorität (höchste zuerst für gleichnamige Dateien):**

```
2-platform  >  1-generic  >  0-external
```

Ein `sharkord-security.md` in `2-platform/` ersetzt `security.md` aus `1-generic/` im Output.

---

## Sync-Verhalten

`sync.py` kopiert Rules automatisch bei jedem normalen Sync:

| Schicht | Quelle | Output in `.claude/rules/` | Verhalten |
|---------|--------|---------------------------|-----------|
| `1-generic` | `rules/1-generic/<name>.md` | `<name>.md` | ✅ immer überschrieben |
| `2-platform` | `rules/2-platform/<platform>-<name>.md` | `<name>.md` | ✅ überschreibt generic |
| `0-external` | `rules/0-external/<name>.md` | `<name>.md` | ✅ kopiert (geringste Priorität) |
| Projekt | `.claude/3-project/rules/<name>.md` | `<name>.md` | ✅ verteilt (nur deklarierte, siehe „Project-owned rules") |

`.claude/rules/` ist für Projekt-Inhalte **native Claude-Ausgabe, nie Quelle**: fremde
(unmanaged) Dateien dort werden nie überschrieben oder gelesen; deklarierte Projekt-Rules
kommen ausschließlich aus `.claude/3-project/rules/`.

**Stale-Cleanup:** sync.py führt Index-Dateien zur Verfolgung von generierten Rules:

- `.claude/rules/.agent-meta-managed` — für reguläre Rules aus `rules/1-generic/` und `rules/2-platform/`
- `.claude/rules/.agent-meta-managed-mcp` — für MCP-Server-Rules (automatisch aus `config/plugin-catalog.yaml` generiert)
- `.claude/rules/.agent-meta-managed-tools` — für External-Tool-Rules (automatisch aus `config/plugin-catalog.yaml` generiert)
- `.claude/3-project/rules/.agent-meta-managed` — für materialisierte Projekt-Rules (siehe „Project-owned rules")

Rules die in einer dieser Indizes gelistet sind, aber nicht mehr in den agent-meta-Quellen existieren (z.B. weil ein MCP-Server deaktiviert oder ein Tool entfernt wurde), werden beim nächsten Sync **automatisch gelöscht**. Projekt-eigene Rules in `.claude/rules/` (dort nie in den Indizes) werden niemals gelöscht.

Die Materialisierung in `.claude/3-project/rules/` hat einen **eigenen** Managed Index (`.agent-meta-managed`, siehe „Project-owned rules"): nicht mehr deklarierte, ehemals verwaltete Dateien werden dort beim nächsten Sync entfernt; fremde Dateien bleiben unangetastet.

Die getrennten Index-Dateien verhindern, dass unterschiedliche Schreiber (rules.py, mcp.py, external_tools.py) sich gegenseitig überschreiben.

---

## Naming-Konvention

### `1-generic/` und `0-external/`

```
<thema>.md          z.B. commit-conventions.md, security-baseline.md
```

### `2-platform/`

```
<platform>-<thema>.md    z.B. sharkord-plugin-constraints.md
```

sync.py strippt den Platform-Prefix beim Kopieren:
`sharkord-plugin-constraints.md` → `.claude/rules/plugin-constraints.md`

---

## Skill-Channel (`channel: skill`)

Große Rules können statt als `.claude/rules/<name>.md` zu `.claude/skills/<name>/SKILL.md` geschrieben werden — nur für Projekte mit Claude Code oder Opencode als Target-Provider (siehe `config/rules-presets.yaml` und `scripts/lib/skill_channel.py`).

**Effekt:** Claude Code lädt nur `name` + `description` im System-Prompt, den Rule-Body erst on-demand via Read-Tool. Das spart Token bei der Lazy-Load-Strategie.

**Verwendung:**

In `config/rules-presets.yaml` oder Projekt-Overrides:

```yaml
lazy:
  sync-interface:
    channel: skill
    skill-description: "Use when running sync.py..."
  architecture:
    channel: skill
    skill-description: "Use when adding agent templates..."
```

**Hintergrund:** `alwaysApply: false` hat auf Claude Code keine Wirkung (Claude Code lädt `.claude/rules/*.md` immer vollständig). `channel: skill` ist der einzige echte Lazy-Load-Kanal auf Claude Code.

**Weitere Info:** → [rules-preset-optimization.md — "Für Claude Code & Opencode"](rules-preset-optimization.md#für-claude-code--opencode-channel-skill--lazy-preset)

---

## Path-scoped Rules (`paths:`) — opt-in

Claude Code lädt eine Rule mit `paths:`-Frontmatter erst, wenn ein passendes
File per Read/Write/Edit angefasst wird; eine Rule ohne `paths` wird beim Start
geladen (`https://code.claude.com/docs/en/memory`, abgerufen 2026-11-30).

Die Mechanik ist opt-in und hängt an einer Capability, nicht am Provider-Namen:

1. **Provider-Capability** `rule-paths-frontmatter: true` in
   `config/provider-capabilities.yaml` (Default `false` → Output unverändert,
   `sync.py --check` = 0 Actions).
2. **Glob-Listen** im Top-Level-Block `rule-paths:` in
   `config/rules-presets.yaml` (Rule-Stem → Liste projekt-relativer Globs) oder
   als Projekt-Override in `project.yaml`:

```yaml
rules:
  sync-interface:
    paths: ["scripts/**", "config/**"]
```

Der Override gewinnt gegen den `rule-paths`-Block. Regeln ohne Glob-Liste
bleiben immer geladen. `paths:` landet nur in der nativen Rule-Datei
(`<rules_dir>/<name>.md`) — `channel: skill`-Regeln (SKILL.md) kennen kein
`paths:`.

**Validierung:** `sync.py --validate` meldet fehlerhafte Deklarationen als
`rule-paths.invalid` (kein Mapping, kein List-Wert, leere oder absolute Globs)
als harte Fehler. Ein bereits vom Quell-Frontmatter deklariertes `paths:` wird
nie dupliziert oder überschrieben.

---

## Projekt-eigene Rules erstellen

### Manuell

Einfach eine Datei in `.claude/rules/` anlegen — sync.py fasst fremde Dateien dort nie an.
Das ist aber eine reine **Claude-native** Ausgabe: andere Provider sehen sie nicht.
Für alle Provider: deklarativ über `project.yaml: rules:` (siehe „Project-owned rules").

### Via sync.py Template

```bash
py .agent-meta/scripts/sync.py --config .meta-config/project.yaml --create-rule security-policy
```

Erstellt `.claude/rules/security-policy.md` mit leerem Template.
Existiert die Datei bereits: kein Überschreiben, nur ein `[SKIP]` im Log.

---

## Project-owned rules

Projekt-eigene Rules können deklarativ in `.meta-config/project.yaml` stehen
(`rules:`-Block). `sync.py` materialisiert sie als Managed Artifact und verteilt
sie an **alle** aktiven Provider statt nur an Claude.

### Drei Orte, klar getrennt

| Ort | Rolle |
|---|---|
| `.claude/rules/` | Claude-only **native Ausgabe**; fremde Dateien sind unmanaged und werden **nie** als Quelle gelesen |
| `.claude/3-project/rules/` | **Managed Source**: hier materialisiert `sync.py` jede deklarierte Rule (Managed Index `.agent-meta-managed`, SHA-256-Konsistenz) |
| `rules/3-project/` | **Admin-Server-Legacy**, deprecated — der Admin-Server liest/schreibt diesen Pfad weiter; Migration offen |

### Deklarationsformen

```yaml
rules:
  house-style:                   # Inline
    text: |
      Jede öffentliche Funktion bekommt einen Docstring.
  api-conventions:               # aus Datei
    source: docs/team/api-conventions.md
  legacy-note:
    path: docs/team/legacy-note.md   # Alias für source
    embed: false                    # in den Skill-Kanal routen
  lazy-style:
    text: "# Lazy style\n"
    channel: skill
    description: "Lazy geroutete Hausordnung."
```

- Genau eines von `text`, `source`, `path` pro Deklaration; `source` und `path` sind Synonyme.
- Zusätzliche Keys: `description`, `channel` (`rule`/`skill`), `embed`, `alwaysApply`,
  `paths` (file-bound Glob-Liste, #1532);
  jeder andere Key ist ein Schema-Fehler.
- Ein Eintrag **ohne** Content-Key bleibt ein Options-Override für eine bestehende Rule
  (Präzedenz: Projekt > `rules-preset` > Default; der Override ersetzt den ganzen
  Options-Dict, kein Merge).
  Ein Projekt-Override ersetzt damit den **gesamten Preset-Eintrag** dieser Rule: Optionen,
  die nur das Preset setzt (z. B. `channel`, `skill-description`), gehen ohne Meldung
  verloren. Wer sie behalten will, wiederholt sie im Override.
- `null` bleibt eine gültige Legacy-Option und verhält sich wie `{}`.

### Verteilen und Validieren

- Kanäle: dieselben Renderer wie für Framework-Rules (Managed Block, natives
  Provider-Rules-Verzeichnis, Skill-Channel); das Artefakt folgt
  `rules_read_channels` des Providers. `embed: false`/`channel: skill` ohne
  Skill-Kanal bettet ein, statt zu verwerfen.
- Harte Fehler vor dem ersten Write: ungültiger Name
  (`^[a-z0-9][a-z0-9._-]{0,63}$`, kein führendes `_`, kein `mcp-`/`tool-`-Präfix,
  nicht `speech-mode`), Namenskollision mit Framework-/MCP-/Tool-/Skill-Namen,
  Pfad absolut oder außerhalb der Projektwurzel (auch per Symlink), fehlende Datei,
  kein reguläres UTF-8-`.md`-File, > 32 KiB (`MAX_PROJECT_RULE_BYTES`, gilt für
  `source` **und** `text:`), Selbstreferenz auf das Projekt-Rule-Verzeichnis.
  Ein Options-Only-Eintrag, dessen Name nirgends auflöst, erzeugt nur eine
  **Warnung** mit Migrationshinweis („declare it with text/source/path or remove it").
- Ein fremdes (nicht verwaltetes) Ziel im Provider-Rules-Verzeichnis wird nie
  überschrieben: ERROR + Skip nur für diesen Provider, Exit 1 am Ende des Prozesses.
- **Doppelkey-Grenze:** der YAML-Loader erkennt keine doppelten Keys in `project.yaml`
  (der letzte gewinnt still) — zwei Deklarationen mit gleichem Namen sind ohne
  Loader-Eingriff nicht durchsetzbar. Kollisionen zwischen Deklaration und vorhandener
  fremder Datei im Projekt-Rule-Verzeichnis sind dagegen harte Fehler.
- Solange mindestens eine Rule deklariert ist, wird `.claude/3-project/rules/`
  in-memory in `gitignore.keep` injiziert (wirkt mit `ignore-provider-dirs: true`);
  `.meta-config/project.yaml` wird nie mutiert. Ist Claude nicht aktiv, entfällt der
  Keep-Eintrag ohne Fehler. Bei Ancestor-Keep (z. B. `.claude/3-project/`) wird der
  abgeleitete Pfad dedupliziert.

---

## Rules zu agent-meta beitragen

### Neue Generic Rule (für alle Projekte)

1. `rules/1-generic/<name>.md` anlegen
2. Projekte neu syncen — Rule erscheint automatisch in `.claude/rules/`

### Neue Platform Rule (nur für eine Plattform)

1. `rules/2-platform/<platform>-<name>.md` anlegen
2. Projekte mit dieser Platform neu syncen

### Neues Format für Rule-Dateien

Rules sind plain Markdown — **kein YAML-Frontmatter** nötig.
Claude Code lädt sie as-is in den Kontext.

Empfehlung: Klare `# Überschrift` + kurze Einleitung damit Agenten den Scope sofort erkennen.

```markdown
# Commit-Konventionen

Alle Commits folgen diesem Format: `<type>(REQ-xxx): <beschreibung>`
...
```

---

## Beispiel: security-baseline.md

```markdown
# Security Baseline

## Pflicht-Checks vor jedem Commit

- Keine Secrets, API-Keys oder Passwörter in Code oder Konfigurationsdateien
- Keine `console.log` mit sensitiven Daten
- Keine `eval()` oder `new Function()` mit externen Inputs
- SQL-Queries immer parametrisiert — kein String-Concat

## OWASP Top 10 — immer im Blick

A01 Broken Access Control, A02 Cryptographic Failures, A03 Injection ...
```

---

## Verwandte Dokumente

- [howto/features/agent-composition.md](agent-composition.md) — extends/patches System für Agenten
- [howto/features/external-skills.md](external-skills.md) — External Skills einbinden
- [CLAUDE.md](../CLAUDE.md) — Vollständige Konfigurations-Referenz
