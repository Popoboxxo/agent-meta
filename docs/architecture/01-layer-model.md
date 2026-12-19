# Layer Model

> [Back to Architecture Overview](../../ARCHITECTURE.md)

## Agents — Override-Priorität

```mermaid
graph LR
    A[1-generic] -->|overridden by| B[2-platform]
    B -->|overridden by| C[3-project override]
    D[0-external skills] -.->|added to| E[.claude/agents/]
    A --> E
    B --> E
    C --> E
```

## Ordner-Tiefe ist keine Layer-Priorität

Der Layer ist immer die **erste Pfadkomponente unter `agents/`** — `0-external`,
`1-generic` oder `2-platform`. Die Ordner-Tiefe darunter ändert daran nichts:
Domänen sind Ordner **innerhalb** von `agents/1-generic` und führen **kein**
neues Layer ein (D12, [ADR 0009](../adr/0009-domain-subfolders.md)):

| Quelle | Layer |
|--------|-------|
| `agents/1-generic/developer.md` | `1-generic` |
| `agents/1-generic/knowledge/knowledge-ingestor.md` | `1-generic` |
| `agents/2-platform/claude-developer.md` | `2-platform` |

Konsequenzen:

- Die Override-Priorität `0-external < 1-generic < 2-platform < 3-project`
  bleibt unverändert; eine Domäne verschiebt sie nicht.
- Eine Domänen-Rolle ist eine `1-generic`-Rolle: sie wird von `2-platform`-
  und `3-project`-Overrides wie jede andere generische Rolle überschrieben.
- Die Layer-Spalte der Agent-Tabelle (`{{AGENT_TABLE}}`) wird aus der relativen
  Quellposition unter `agents/` abgeleitet (`scripts/lib/agents.py`,
  `_source_layer`) — nicht aus dem Elternordner des Templates.
- Rollen-Discovery: `scripts/lib/discovery.py` (`iter_role_templates`), genau
  eine Domänenebene (D1/OQ-3); Tiefe 2 ist nicht unterstützt.
- `rules/`, `hooks/` und `commands/` bleiben unberührt; ein Top-Level
  `3-domain/` gibt es nicht (N2/N3).
- Der Bestand bleibt flach — das Verschieben von Rollen in Domänenordner ist
  eine separate Entscheidung (D10).
- Die Familie ([ADR 0012](../adr/0012-family-content-channel.md), #877) ist eine
  **Quelle** im Rules-/Content-Kanal, keine Layer-Prioritätsstufe: sie wird als
  fünfter Slot nach `3-project` angehängt und führt keinen Ordner unter `agents/`
  ein (kein `2.5-subplatform/`, kein `3.5-family/`).

## Projektrollen sind eine Quelle, keine Stufe

Projektlokale Rollen (#958) kommen aus einer **zweiten Rollen-Quelle** neben der
Layer-Ordnung: Template unter `.meta-config/agents/<role>.md` (oder `template:`)
plus `project-roles:`-Eintrag in `.meta-config/project.yaml` (siehe
[ADR 0014](../adr/0014-project-roles.md), D1/D7). Sie sind **keine** Prioritätsstufe
über oder unter `0-external`/`1-generic`/`2-platform`/`3-project`; die oben
stehende Override-Priorität bleibt wörtlich unverändert, und `0-external` bleibt
eine eigenständige Rollen-Quelle („added to"), keine Override-Stufe (B1-a;
`scripts/lib/frontmatter.py:636`, `scripts/lib/rules.py:396-446`,
`docs/architecture/01-layer-model.md:11,32`).

- **Kein Framework-Stem-Override (D3/B2-a):** Ein Projekt-Template mit demselben
  Stem wie eine Framework-Rolle ist ein ERROR und wird nicht gerendert
  (`project-role.stem-collision`; globale Stem-Eindeutigkeit nach ADR 0009 D2/D7).
- **`3-project` bleibt unverändert:** `<rolle>.md` überschreibt weiterhin eine
  Framework-Rolle, `<rolle>-ext.md` bleibt die additive Extension; ein
  `3-project`-Extension-Override gilt unverändert (D1/D3).
- **Layer-Label:** Eine Projektrolle erscheint in `AGENT_TABLE` mit Layer
  `project`, nicht mit dem Elternordner `.meta-config`.
- **Kein neues Top-Level-Layer:** `3.5-family`, `2.5-subplatform` oder `4-…`
  bleiben ausgeschlossen (ADR 0009 D12, D1/N3).

## Rules — Auto-loaded in alle Agenten

```mermaid
graph LR
    R0[rules/0-external] -->|merged into| RO[.claude/rules/]
    R1[rules/1-generic] -->|merged into| RO
    R2[rules/2-platform] -->|overrides same-name| RO
    R3[3-project rules] -.->|never touched by sync| RO
    RO -->|auto-loaded| AG[all agents]
```

Rules werden von Claude Code automatisch in jeden Agenten-Kontext geladen — kein Read-Tool nötig.
Ideal für Cross-Cutting-Policies (Security, Coding-Konventionen, Issue-Lifecycle).

## Platform-Config — `{{platform.*}}`-Substitution

Die Layer 2 (2-platform)-Quelldateien für Agents **und** Rules können
`{{platform.<platform>.<key>}}`-Platzhalter enthalten. Die Werte kommen aus zwei
Quellen, die zu einem flachen Dictionary gemerged werden (Defaults zuerst,
Projekt-Override gewinnt):

```mermaid
graph LR
    D[platform-configs/&lt;platform&gt;.defaults.yaml<br/>agent-meta Root] -->|defaults| M[flache Keys<br/>platform.&lt;platform&gt;.&lt;key&gt;]
    O[.claude/platform-config.yaml<br/>Projekt-Override] -->|wins| M
    M -->|substituiert| A[agents/2-platform/*.md]
    M -->|substituiert| R[rules/2-platform/*.md]
```

- **Defaults-Pfad:** `platform-configs/<platform>.defaults.yaml` im agent-meta-Root
  (nicht `config/platforms/`). Fehlt die Datei für eine aktive Plattform → still
  übersprungen (nicht jede Plattform braucht Defaults).
- **Override-Pfad:** `.claude/platform-config.yaml` im Projekt (Ebene 3 im
  [Config-Layout](../guides/setup/config-layout.md)); geladen einmal für alle aktiven Plattformen.
- **Flatten:** Verschachtelte YAML-Dicts unter `platform.<platform>:` werden zu
  Dot-Notation-Keys flatten (z.B. `platform.hacs.custom_components_path`).
- **Required-Empty-Konvention:** `""` = Pflichtfeld ohne funktionierenden Default →
  `[WARN]` in `sync.log` bis das Projekt den Wert in `.claude/platform-config.yaml`
  setzt. Non-empty = Working-Default.
- **Substitutions-Semantik:** Ein definierter (auch leerer) Key wird substituiert —
  leerer Pflichtfeld-Key → Leerstring + WARN. Ein in Defaults und Override
  **undefinierter** Key bleibt als literaler `{{platform.*}}`-Platzhalter stehen (mit Warnung).

Beispiel: `platforms: [hacs]` aktiviert den HACS-Preset
(`platform-configs/hacs.defaults.yaml`, Details in [CODEBASE_OVERVIEW](../CODEBASE_OVERVIEW.md#16-hacs-platform-preset)).

## Hooks — Opt-in Shell Scripts

```mermaid
graph LR
    H0[hooks/0-external] -->|copied to| HO[.claude/hooks/]
    H1[hooks/1-generic] -->|copied to| HO
    H2[hooks/2-platform] -->|copied to| HO
    HO -->|registered in| SJ[.claude/settings.json]
    SJ -->|triggers| CL[Claude Code PreToolUse/PostToolUse]
```

Hooks werden **immer kopiert**, aber nur ausgeführt wenn `enabled: true` in `project.yaml`:
```json
"hooks": {
  "dod-push-check": { "enabled": true }
}
```

### Kanonische Quelle vs. generierter Spiegel

`hooks/1-generic/` (plus `0-external/` und `2-platform/`) ist die **einzige kanonische Quelle**.
Jedes Provider-Verzeichnis — `.claude/hooks/`, `.gemini/hooks/`, `.agents/hooks/` — ist
**generierter Output** von `sync.py`; direkt bearbeitet wird es nie, denn die Änderung geht beim
nächsten Sync verloren und erzeugt bis dahin Drift zwischen Quelle und Spiegel. Das gilt auch für
`.agents/hooks/` (Gemini-CLI- bzw. Antigravity-Vertrag), das trotz Commit im Repo generiert bleibt
— committed, damit der Provider-Vertrag ohne lokalen Sync-Lauf lesbar ist, nicht damit es
editiert wird.

Die Reihenfolge ist immer: Quelle ändern (inkl. `# version:`/`# changelog:`-Header) →
`python3 scripts/sync.py` → generierte Kopien und Hashes mitcommitten.

Drift wird geprüft, nicht per Auge:

| Prüfung | Was sie findet |
|---|---|
| `scripts/lib/consistency/hook_drift.py` | `hooks.stale-deployed-version` (deployte Kopie hinter der Quelle), `hooks.enabled-but-missing-file`, `hooks.enabled-but-not-registered` |
| `python3 scripts/sync.py --check` | generierte Dateien weichen von der Quelle ab (Exit ≠ 0) |
| `.meta-config/generated-file-hashes.json` | Inhalts-Hashes der deployten Kopien; jede bewusste Änderung wird dort re-pinned |

### Conditional Hooks: viz-log

Der `viz-log` Hook ist ein Sonderfall — er wird **nicht** manuell in `project.yaml` aktiviert, sondern nur dann automatisch registriert, wenn `viz.enabled: true`, `viz.mode` gleich `dynamic` oder `full` **und** `viz.event_source` gleich `hook` ist (Default: `hook`).

Die Skriptdatei wird davon **unabhängig immer** kopiert und in `.agent-meta-managed` geführt; bedingt ist ausschließlich die **Registrierung** in der Hook-Konfiguration des Providers:

| `viz.enabled` | `viz.mode` | `viz.event_source` | `viz-log.sh` kopiert? | Registriert? |
|---------------|------------|--------------------|-----------------------|--------------|
| `false` | egal | egal | Ja (managed) | Nein — `copied (not registered)`, Grund `viz.enabled is false` |
| `true` | `off` / `static` | egal | Ja (managed) | Nein — `copied (not registered)`, Grund `viz.mode ... is not dynamic/full` |
| `true` | `dynamic` / `full` | `mcp` / `none` | Ja (managed) | Nein — `copied (not registered)`, Grund `event_source: ...` |
| `true` | `dynamic` / `full` | `hook` | Ja (managed) | Ja (auto-enabled) |

`viz.event_source` ist für `viz-log` autoritativ: bei `mcp` oder `none` bleibt der Hook auch bei explizitem `hooks.viz-log.enabled: true` unregistriert, und der Sync gibt dazu eine Warnung aus. Die Gegenrichtung — `event_source: hook` plus explizites `enabled: false` — aktiviert den Hook weiterhin automatisch und ohne Warnung.

**Implementierung:**
- `scripts/lib/viz.py:539-553`: `viz_log_required(config)` ist die einzige Wahrheit (`viz.enabled is true` **und** `mode in ("dynamic", "full")` **und** `parse_event_source(...) == "hook"`); sie wird von `scripts/lib/hooks.py` (Registrierung) und von `scripts/lib/consistency/hook_drift.py:154` (Konsistenzprüfung `hooks.enabled-but-not-registered`) gemeinsam benutzt.
- `scripts/lib/hooks.py:615`: `viz_active = viz_log_required(config)`; `scripts/lib/hooks.py:707-726` setzt für `viz-log` `is_enabled = viz_active` statt des allgemeinen `resolve_hook_enabled(...)`.
- Kopie und Managed-Index entstehen unabhängig von der Registrierung in `scripts/lib/hooks.py:667-676` (`now_managed.add(...)` + `write_checked(...)`).
- Stale-Tracking (`scripts/lib/hooks.py:779-791`) löscht nur Skripte, die gar nicht mehr deployed werden. Ein Wechsel von `viz.mode` oder `viz.event_source` lässt `viz-log.sh` deshalb auf der Platte und entfernt nur den Registrierungs-Eintrag. Clean-up erfolgt vollautomatisch beim nächsten `sync.py`-Lauf.
