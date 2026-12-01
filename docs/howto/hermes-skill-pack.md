# Hermes-Skill-Pack installieren

Der Exporter `scripts/hermes_export.py` erzeugt aus den agent-meta-Rollen ein Skill-Pack für den Hermes Agent (Issue #527, #1409).

## Export

```bash
python3 scripts/hermes_export.py --output .tmp/hermes-skillpack
```

Ergebnis: `roles/agent-meta-<rolle>/SKILL.md` (+ `references/persona.md`) und `manifest.yaml`. Jede `SKILL.md` trägt `metadata.hermes.category: agent-meta-roles` und `metadata.hermes.tags` (`agent-meta`, Rollenname).

## Install

Zwei Routen:

1. **Kopie/Symlink:** `roles/*` nach `~/.hermes/skills/agent-meta` kopieren oder dorthin verlinken. Hermes scannt dieses Verzeichnis nativ.
2. **`skills.external_dirs`:** Das `roles`-Verzeichnis des Packs in `~/.hermes/config.yaml` unter `skills.external_dirs` eintragen — keine Kopie nötig.

Hinweis zur Benennung: Das Installationsverzeichnis heißt `agent-meta`, die Kategorie in der `SKILL.md` dagegen `metadata.hermes.category: agent-meta-roles`. Ob Hermes die Kategorie aus dem Verzeichnisnamen ableitet, ist ungeprüft; maßgeblich ist der explizite Frontmatter-Wert.

## Trust

Skills aus einem Projekt-Checkout gelten als nicht vertrauenswürdig. Freigabe mit:

```bash
hermes skills trust
```

## Hinweise

- Das Pack enthält bewusst keine konkreten Modell-IDs, nur abstrakte Tiers (`manifest.yaml`).
- Es gibt kein hartes Description-Limit im Exporter: die Hermes-Doku nennt nur eine Authoring-Richtlinie (<= 60 Zeichen für `/learn`-Skills), kein Loader-Limit (Stand 2026-12-01, https://hermes-agent.nousresearch.com/docs/user-guide/features/skills).
- Persistenz nur unter `--output`; erneut in ein frisches Verzeichnis exportieren für einen exakten Snapshot.
