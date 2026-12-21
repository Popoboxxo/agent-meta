# Hermes-Plugin: verwaltetes Projekt-Plugin + Install-Schritt

Hermes ist ein **opt-in** Provider-Target (Issue #800, ADR 0016–0020). Ohne Opt-in entsteht keine Datei; der Standard-Sync bleibt byte-identisch. Der Legacy-Skill-Pack (`scripts/hermes_export.py`) bleibt davon unberührt — siehe `hermes-skill-pack.md`.

## Zwei Schritte, zwei Zuständigkeiten

1. **Projekt-Plugin (managed, im Checkout):** der Sync schreibt `<project_root>/.hermes/plugins/agent-meta/`. Dieser Ordner ist agent-meta-verwaltet (`.agent-meta-managed`-Index, Prune, Rollback, Dry-Run) und reviewbar im Git-Diff.
2. **Profil-Kopie (separater Befehl):** `scripts/hermes_plugin_install.py` kopiert den geprüften Stand nach `$HERMES_HOME/plugins/agent-meta`. **Nur dieser Befehl** schreibt ins Hermes-Profil; `sync.py`/`sync_pipeline.py`/`hermes_plugin.py` importieren ihn nicht und schreiben nie nach `~/.hermes` (O2-Grenze, AC-13).

## Opt-in

Die Flags stehen in `config/provider-capabilities.yaml` → `capabilities.Hermes`, alle strikt bool und Default `false`:

| Flag | Wirkung |
|---|---|
| `hermes-plugin-export` | Master: erzeugt das Projekt-Plugin überhaupt |
| `hermes-plugin-skills` | Rollen-Skills aus dem `ActiveSet` (`roles/agent-meta-<rolle>/SKILL.md` + `references/persona.md`) |
| `hermes-plugin-routes` | Delegation-Routen mit abstraktem, `model_range`-geklemmtem Tier |
| `hermes-plugin-rules` | Datenexport `references/rules/<layer>/…` |
| `hermes-plugin-hooks` | Datenexport `references/hooks/<layer>/…` (keine Registrierung) |
| `hermes-plugin-mcp` | `references/mcp.json` ohne Secrets/Header/`env` |
| `hermes-plugin-project-config` | `references/project-config.json` (Allowlist-Subset) |

Alle Komponenten-Flags sind ohne Master-Flag inert und warnen. Zusätzlich muss `Hermes` in `.meta-config/project.yaml` unter `ai-providers` aktiv sein.

## Plugin-Layout

```
.hermes/plugins/agent-meta/
├── plugin.yaml                      # minimal: name, version, description, manifest_version: 2, requires_hermes: ">=0.23.6"
├── __init__.py                      # dünne Registrierungs-Shell: register(ctx)
├── hermes-plugin-manifest.json      # JSON-Datenvertrag inkl. files[] (path/sha256/bytes), content-hash, skills, routes, flags
├── .agent-meta-managed              # Provenance-Index dieses Writers
└── roles/agent-meta-<rolle>/
    ├── SKILL.md
    └── references/persona.md        # byte-gleich zur Standalone-Persona
```

Optional bei den Komponenten-Flags: `references/rules/…`, `references/hooks/…`, `references/mcp.json`, `references/project-config.json`.

Das Manifest ist die **einzige** Datenquelle des Plugins: kein Rendern, kein Template-/Config-Lesen, kein `sync.py`-Aufruf, kein Netzwerk. Es gibt bewusst kein `generated-at` — zwei Sync-Läufe sind byte-identisch.

## Rollen und Routen

- Rollen kommen ausschließlich aus dem `ActiveSet` (`compute_active_set`); inaktive Rollen erscheinen weder als Skill noch als Route.
- Jede Route trägt genau einen abstrakten Tier (`nano|fast|balanced|powerful|max`), geklemmt über die bestehende `model_range`-Logik (ADR 0010 P1–P5). `tier-overrides` und `ignore-tiers` gewinnen. **Keine Modell-IDs**: die Modellwahl bleibt Hermes-Config.

## Install-Schritt

```bash
python3 scripts/hermes_plugin_install.py \
    --config .meta-config/project.yaml \
    [--hermes-home DIR] [--dry-run] [--force] [--json]
```

- Zielauflösung: `--hermes-home` > `$HERMES_HOME` > `$HOME/.hermes`, Ziel `…/plugins/agent-meta`.
- Kopiert werden genau die `files[]`-Einträge plus Manifest, jede Datei wird nach dem Kopieren gegen `sha256` geprüft; dazu `.agent-meta-install.json` (`{plugin, format-version, version, content-hash}`, ohne Zeitstempel).
- Status: `installed` / `updated` / `unchanged` (`--dry-run`: `would-install` / `would-update`). Ein zweiter Lauf ohne Änderung ist `unchanged` und schreibt nichts. Ein neuer `content-hash` ergibt `updated`; Dateien der alten `files[]`-Menge, die nicht mehr gelistet sind, werden entfernt.
- Fehlerpfade (jeweils rc 1, Ziel bleibt unverändert): fehlende Projekt-Config, Master-Flag aus, fehlendes/ungültiges Manifest, Hash-Mismatch im Ziel (nur `--force` repariert), fremder Ordner ohne gültigen Marker (nur `--force` übernimmt), **Symlink-Ziel oder Symlink im Zielpfad — immer rc 1, auch mit `--force`**, Pfad-Escape in `files[]`.

## Trust

Die Kopie ist **untrusted**. Herkunft ist über `.agent-meta-managed` (Quelle) und den Manifest-`content-hash` nachvollziehbar. Trust/Enable/Consent bleibt ein ausdrücklicher Hermes-/Nutzer-Schritt; der Install-Befehl vertraut nichts automatisch an und schreibt keine Hermes-Config. Der Hinweis erscheint auf stderr.

## Fleet

Hermes erscheint im Heartbeat ausschließlich als Eintrag der `providers`-String-Liste, sobald der Provider im enrolled Projekt-Checkout aktiv ist (keine Installations-/Versionsaussage). Der Admin-Server-Client bleibt der einzige Fleet-Sprecher; `put-config` berührt `plugins`/`hermes`/`hermes-plugin` nicht; das Plugin hat keinen Netzwerk-Client (ADR 0018).

## Grenzen / offene Runtime-Punkte

Quelltext-belegt (`hermes-agent` `@6cef38a0`) sind `register(ctx)`, `register_skill`, `register_delegation_provider`, das `requires_hermes`-Gate (fail-open) und das Installationsziel. **Runtime-ungeprüft** (`[R-O19]`) sind unter anderem: tatsächliches Lade-/Trust-/Copy-Verhalten, Exception-Verhalten beim Laden, ob `plugin.yaml` weitere Pflichtfelder verlangt, das Projekt-Scan-Verhalten (`HERMES_ENABLE_PROJECT_PLUGINS`) und die Interpretation der `route_task`-Rückgabe. Diese Punkte schließt die O19-Probe (`docs/analysis/runbooks/hermes-o19-runtime-probe.md`); bis dahin gilt nichts davon als „verifiziert".
