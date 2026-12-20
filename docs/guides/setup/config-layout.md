# Config-Layout — Drei Ebenen, klare Zuständigkeiten

agent-meta trennt Konfiguration in drei unabhängige Ebenen.
Jede Ebene hat eine klare Zuständigkeit und einen eigenen Eigentümer.

---

## Übersicht

```
Zielprojekt/
├── .agent-meta/              ← agent-meta Submodul (NICHT anfassen)
│   └── config/               ← Framework-Configs — Eigentümer: agent-meta
│       ├── role-defaults.yaml        Modell, Memory, permissionMode pro Rolle
│       ├── dod-presets.yaml          DoD-Qualitätsprofile (full, standard, rapid-prototyping)
│       ├── ai-providers.yaml         Provider-Einstellungen (Claude, Gemini, Continue)
│       ├── skills-registry.yaml      Externe Skills (approved/pinned)
│       └── project-config.schema.json  JSON Schema für project.yaml
│
├── .meta-config/             ← Projekt-Config — Eigentümer: Dein Projekt ✅
│   └── project.yaml          ← Hier arbeitest du: Rollen, Variablen, Plattform, Provider
│
└── .claude/                  ← Generierter Output — nicht manuell bearbeiten
    ├── agents/               ← Von sync.py generiert
    ├── rules/                ← Von sync.py kopiert
    ├── hooks/                ← Von sync.py kopiert
    ├── platform-config.yaml  ← Plattform-Werte ({{platform.*}}-Overrides)
    └── skills/               ← Kopierte Skill-Dateien
```

---

## Ebene 1: Framework-Configs — `.agent-meta/config/`

**Eigentümer:** agent-meta (Git Submodul)
**Versioniert:** Mit agent-meta zusammen (via `git checkout v<version>`)
**Editierbar:** Nein — wird bei jedem Submodul-Update überschrieben

Diese Dateien definieren das Framework-Verhalten. Sie werden von `sync.py` gelesen
aber **nie** vom Projekt-Entwickler bearbeitet.

| Datei | Inhalt |
|-------|--------|
| `role-defaults.yaml` | Welches Modell, Memory-Scope und permissionMode hat jede Rolle standardmäßig |
| `dod-presets.yaml` | Vordefinierte DoD-Profile: `full`, `standard`, `rapid-prototyping` |
| `ai-providers.yaml` | Welche Provider unterstützt werden, welche Verzeichnisse sie nutzen |
| `skills-registry.yaml` | Externe Skills: Repos, pinned Commits, `approved: true/false` |
| `project-config.schema.json` | JSON Schema für Validierung von `.meta-config/project.yaml` |

**Änderungen** an Framework-Configs → in agent-meta vornehmen → neue Version taggen →
Projekte via `git checkout v<neue-version>` upgraden.

---

## Ebene 2: Projekt-Config — `.meta-config/project.yaml`

**Eigentümer:** Dein Projekt
**Versioniert:** Im Projekt-Repo (committen!)
**Editierbar:** Ja — das ist deine Hauptkonfigurationsdatei

Diese Datei definiert dein Projekt. Sie steuert:
- Welche Agenten-Rollen generiert werden (`roles`)
- Welche Variablen in die Templates injiziert werden (`variables`)
- Welche Provider aktiv sind (`ai-providers`)
- Welche externen Skills aktiviert sind (`external-skills`)
- Welches DoD-Profil gilt (`dod-preset`)

```yaml
# .meta-config/project.yaml
agent-meta-version: 0.25.0
ai-providers:
  - Claude
dod-preset: standard
roles:
  - orchestrator
  - developer
  - git
variables:
  PROJECT_NAME: mein-projekt
  BUILD_COMMAND: bun run build
  # ...
```

**Unabhängig von:**
- Provider-Verzeichnissen (kein `.claude/`, kein `.gemini/` im Pfad)
- Submodul-Verzeichnissen (kein `.agent-meta/` im Pfad)
- Git-Konflikten beim Submodul-Update

### Dateirechte: `.meta-config/` ist privat

`.meta-config/` kann Klartext-Credentials enthalten (`admin-ui.token`,
`fleet.*`, Secret-Defaults in `environments:` sowie die gitignorierte
`secrets.local.yaml`). agent-meta erzwingt deshalb bei jedem Schreibpfad
(`--init`, `--fill-defaults`, `--setup`, Admin-UI-Save, Sync, `env.sh`/`env.ps1`):

| Pfad | Modus | Warum |
|------|-------|-------|
| `.meta-config/` (Verzeichnis) | `0700` | Ein `0600`-File in einem `0755`-Ordner verrät, welche Configs existieren, und erlaubt Fremden mit Schreibrecht, sie zu ersetzen |
| `project.yaml`, `plugin-catalog.yaml`, `secrets.local.yaml` | `0600` | Owner-only lesbar/schreibbar |

Die Rechte werden über einen Deskriptor gesetzt (`O_NOFOLLOW` + `fchmod`), nie über
`chmod(pfad)`: ein Symlink wird abgelehnt statt verfolgt (sein Ziel bleibt unangetastet),
und ein Pfad-Austausch kann das Ziel der Rechteänderung nicht mehr umlenken. Das Verzeichnis
wird nur gehärtet, nie angelegt, außer der Aufrufer legt es an (z. B. `env.sh`).
Auf Plattformen ohne POSIX-Modussbits (Windows) wird nichts erzwungen; ein Fehlschlag
bricht nie einen Sync ab, wird aber gemeldet (`harden_admin_config_files` liefert die
betroffenen Pfade, `restrict_owner_only`/`ensure_private_dir` warnen).

Bestandssysteme: ein bereits zu offenes `.meta-config/` wird beim nächsten
schreibenden Lauf geheilt — manuell geht das mit `chmod 700 .meta-config` und
`chmod 600 .meta-config/*.yaml`.

---

## Ebene 3: Platform-Config — `.claude/platform-config.yaml`

**Eigentümer:** Dein Projekt
**Versioniert:** Im Projekt-Repo
**Editierbar:** Ja — für plattformspezifische Werte

Nur relevant wenn `platforms: ["hacs"]`, `platforms: ["homeassistant"]` oder ähnliches in `project.yaml` gesetzt ist.
Überschreibt `{{platform.*}}`-Platzhalter aus den Platform-Defaults.

Die Werte kommen aus zwei Quellen: den Platform-Defaults im agent-meta-Submodul
(`platform-configs/<platform>.defaults.yaml`, z.B. `hacs.defaults.yaml` oder
`homeassistant.defaults.yaml`) und dieser Override-Datei. Merge: Defaults zuerst,
Projekt-Override gewinnt. `""` in der Defaults-Datei markiert ein Pflichtfeld —
`sync.py` warnt in `sync.log`, bis du den Wert hier setzt.

Die vollständige Mechanik (Pfad-Layout, Flatten zu `{{platform.<platform>.<key>}}`,
Substitutions-Semantik für definierte/undefinierte Keys) ist im
[Layer Model](../../architecture/01-layer-model.md#platform-config--platform-substitution)
dokumentiert.

---

## Migration von alten Config-Pfaden

Ältere Projekte haben `agent-meta.config.yaml` direkt im Projekt-Root.

```bash
py .agent-meta/scripts/migrate-config.py --to-meta-config
```

Das Skript:
1. Erkennt `agent-meta.config.yaml` im Projekt-Root
2. Legt `.meta-config/` an
3. Benennt die Datei um zu `.meta-config/project.yaml`
4. Gibt Hinweise zu weiteren Cleanup-Schritten

---

## Warum diese Trennung?

**Problem vorher:** `agent-meta.config.yaml` lag im Projekt-Root — neben `.agent-meta/` (Submodul) und `.claude/` (Claude-spezifisch). Unklare Zuständigkeit.

**Problem mit `.claude/project.yaml`:** Koppelt die Config an einen konkreten LLM-Provider. Beim Wechsel zu Gemini oder Continue muss der Pfad überall angepasst werden.

**Problem mit `.agent-meta/project.yaml`:** Der Submodul-Ordner gehört dem Framework. Ein `git submodule update` könnte Projekt-Config überschreiben.

**Lösung:** `.meta-config/` ist ein eigenständiges Verzeichnis, das:
- Keinem Provider gehört
- Nicht Teil des Submoduls ist
- Klar signalisiert: "Hier konfigurierst du agent-meta für dieses Projekt"
