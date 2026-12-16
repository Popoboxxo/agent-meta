# Preset System

> [Back to Architecture Overview](../../ARCHITECTURE.md)

## Überblick

agent-meta bündelt wiederkehrende Konfigurationsentscheidungen in **benannten Presets**:
kuratierte Werte-Sets in `config/*-presets.yaml`, ausgewählt über einen Schlüssel in
`.meta-config/project.yaml` und bei Bedarf feldweise überschrieben.

Alle Preset-Familien folgen demselben Muster:

```
Framework-Default  <  benanntes Preset  <  Projekt-Override
```

Das Preset ist damit ein Ausgangspunkt, kein Lock-in: das Projekt kann ein Preset wählen und
einzelne Felder gezielt abweichen lassen, ohne das ganze Set zu kopieren.

## Präzedenz

```mermaid
flowchart LR
    FD["Framework-Default<br/>(Schema / code fallback)"]
    PS["Benanntes Preset<br/>(config/*-presets.yaml)"]
    PO["Projekt-Override<br/>(.meta-config/project.yaml)"]
    RES["Aufgelöster Wert<br/>(Sync-Zeit)"]

    FD -->|"überschrieben von"| PS
    PS -->|"überschrieben von"| PO
    PO --> RES
```

Die Auflösung passiert zur Sync-Zeit in `scripts/lib/` (zum Beispiel `config.py`,
`dod.py`, `delegation_syntax.py`). Die Werte werden gegen
`config/project-config.schema.json` validiert.

## Preset-Familien

| Familie | Framework-Datei | `project.yaml`-Schlüssel | Override-Block | Fallback |
|---|---|---|---|---|
| DoD | `config/dod-presets.yaml` | `dod-preset` | `dod` | Preset-Fallback `full`; ohne Schlüssel setzt `config.py` `rapid-prototyping` |
| Tier | `config/tier-presets.yaml` | `tier-preset` | `tier-overrides`, `se-focus` | `Normal` |
| Rules | `config/rules-presets.yaml` | `rules-preset` | `rules` | `default` |
| Conventions | `config/conventions-presets.yaml` | `conventions-preset` | `conventions` | `default` |
| Issue-Conventions | `config/issue-conventions-presets.yaml` | `issue-conventions.preset` | `issue-conventions.*` | `default`, `enabled: true` (Opt-out `enabled: false`) |
| Artifact-Locations | `config/artifact-locations-presets.yaml` | `artifact-locations.preset` | `artifact-locations.classes`, `.defaults` | `default`, `enabled: true` |

Die konkreten Preset-Namen und Feldlisten stehen ausschließlich in den jeweiligen
`config/*-presets.yaml`-Dateien und im Schema; diese Seite wiederholt sie bewusst nicht.

## Preset setzen und überschreiben

```yaml
# .meta-config/project.yaml
dod-preset: rapid-prototyping
tier-preset: Normal
rules-preset: lazy
conventions-preset: default

# Feldweiser Override sticht das Preset
dod:
  tests-required: true

# Blockbasierte Familien: Preset plus gezielte Abweichung
artifact-locations:
  preset: default
  classes:
    plans:
      archive: docs/plans/archive
```

Der Slash-Command `/set-preset` wechselt das DoD-Preset oder die Speech-Mode des Projekts.
Weitere Presets (Tier, Rules, Conventions, Issue-Conventions, Artifact-Locations) werden in
`project.yaml` gesetzt oder über die Admin-UI bearbeitet
(siehe [Admin-UI-Referenz](../api/admin-ui-reference.md)).

## Design-Regeln

- **Daten statt Code:** Preset-Inhalte liegen in YAML; Resolver lesen Daten, kein Preset-Name ist
  im Python-Code verdrahtet.
- **Ein Schlüssel pro Familie:** das Projekt speichert den Preset-Namen plus Overrides, nie eine
  Kopie des gesamten Presets.
- **Abwärtskompatibel:** fehlt ein Schlüssel, bleibt das bisherige Verhalten erhalten (das gilt
  insbesondere für die optionalen Blöcke `issue-conventions` und `artifact-locations`).
- **Preset + Override getrennt prüfbar:** das Schema validiert beide Ebenen; unbekannte Felder
  werden abgelehnt.

## Weiterführend

- `config/*-presets.yaml` — maßgebliche Preset-Definitionen
- [Config-Layout](../guides/setup/config-layout.md) — Framework-Config vs. Projekt-Config
- [Admin-UI-Referenz](../api/admin-ui-reference.md) — Preset-Ansichten und Projekt-Instanzen
