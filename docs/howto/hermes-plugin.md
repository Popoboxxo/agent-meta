# Hermes-Plugin: verwaltetes Projekt-Plugin + Install-Schritt

Hermes ist ein **opt-in** Provider-Target (Issue #800, ADR 0016–0020). Ohne Opt-in entsteht keine Datei; der Standard-Sync bleibt byte-identisch. Der Legacy-Skill-Pack (`scripts/hermes_export.py`) bleibt davon unberührt — siehe `hermes-skill-pack.md`.

## Zwei Schritte, zwei Zuständigkeiten

1. **Projekt-Plugin (managed, im Checkout):** der Sync schreibt `<project_root>/.hermes/plugins/agent-meta/`. Dieser Ordner ist agent-meta-verwaltet (`.agent-meta-managed`-Index, Prune, Rollback, Dry-Run) und reviewbar im Git-Diff.
2. **Profil-Kopie (separater Befehl):** `scripts/hermes_plugin_install.py` kopiert den geprüften Stand nach `$HERMES_HOME/plugins/agent-meta`. **Nur dieser Befehl** schreibt ins Hermes-Profil; `sync.py`/`sync_pipeline.py`/`hermes_plugin.py` importieren ihn nicht und schreiben nie nach `~/.hermes` (O2-Grenze, AC-13).

## Opt-in

Die Flags stehen in `config/provider-capabilities.yaml` → `capabilities.Hermes`, alle strikt bool und Default `false`. **Projekte aktivieren sie in `.meta-config/project.yaml`** unter `provider-options.Hermes.capabilities` — die Framework-Datei `config/provider-capabilities.yaml` ist für Projekte read-only (Submodule) und wird nicht bearbeitet:

```yaml
# .meta-config/project.yaml (Projekt-Kanal, #1700)
provider-options:
  Hermes:
    capabilities:
      hermes-plugin-export: true
      hermes-plugin-skills: true
      hermes-plugin-routes: true
```

- Der Overlay gilt nur für Flags der expliziten Allowlist `opt_in_capabilities` in `config/provider-capabilities.yaml`; faktische Capabilities (`route_intent_tool`, `supports-permission-deny`, `runtime_gate`, `*_verified_state`, u. a.) sind nicht überschreibbar und werden mit einer WARNING ignoriert.
- Nur echte Booleans `true`/`false` sind gültig; unbekannte oder nicht freigegebene Keys werden mit einer WARNING ignoriert.
- Die Auflösung passiert zentral in `scripts/lib/providers.py::load_provider_capabilities`, sodass Sync, `--validate`, `hermes_plugin_install.py` und alle übrigen Capability-Consumer dieselbe effektive Sicht sehen. Der aktive Projekt-Snapshot wird bei jedem Config-Load ersetzt bzw. ohne `provider-options` geleert; zurückgegebene Capability-Dicts sind isolierte Kopien.
- Unbekannte Keys direkt unter `provider-options.<Provider>` (z. B. `provider-options.Hermes.hermes-plugin-export: true`) werden mit einer WARNING abgewiesen; der richtige Ort ist `provider-options.Hermes.capabilities.hermes-plugin-export`. Die Prüfung erfolgt pro Provider (ein Key, der nur für einen anderen Provider modelliert ist, ist hier unbekannt); unbekannte Provider-Namen werden ebenfalls gemeldet.

Die Flags im Einzelnen:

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

**Hermes-Seite (O19 K6):** Der Projekt-Ordner `.hermes/plugins` wird nur gescannt, wenn `HERMES_ENABLE_PROJECT_PLUGINS=1` gesetzt ist; das Projekt-Plugin braucht zusätzlich einen **eigenen** `plugins.enabled`-Eintrag (getrennt vom Home-Plugin, `source=project`). Ohne beides bleibt das Plugin ungeladen.

## Plugin-Layout

```
.hermes/plugins/agent-meta/
├── plugin.yaml                      # minimal: name, version, description, manifest_version: 2, requires_hermes: ">=0.23.6"
│                                    # (kein plugin_dir: kein Hermes-Key, wird ignoriert -- O19 K7)
├── __init__.py                      # dünne Registrierungs-Shell: register(ctx)
├── hermes-plugin-manifest.json      # JSON-Datenvertrag inkl. files[] (path/sha256/bytes), content-hash, skills, routes, flags
├── .agent-meta-managed              # Provenance-Index dieses Writers
└── roles/agent-meta-<rolle>/
    ├── SKILL.md
    └── references/persona.md        # byte-gleich zur Standalone-Persona
```

Optional bei den Komponenten-Flags: `references/rules/…`, `references/hooks/…`, `references/mcp.json`, `references/project-config.json`.

**Baum-Eigentum:** `.hermes/plugins/agent-meta/` gehört ausschließlich diesem Writer. Die generischen Sync-Writer (Rollen-Markdown, `routing-details.md`, `pipeline-details/`) schreiben nach `.hermes/` daneben (Rollen unter `.hermes/agents/`), nie in den Plugin-Baum — bei allen Plugin-Flags `false` existiert `.hermes/plugins/agent-meta/` deshalb gar nicht. Ein `.agent-meta-managed`-Index in einem fremden `<plugin_dir>/agent-meta` (z. B. der Antigravity-Export unter `.agents/plugins`) wird nicht angefasst: der Rollback läuft nur, wenn der Index `plugin.yaml` oder `hermes-plugin-manifest.json` listet.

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

## O19-Runtime-Befunde (Hermes 1.0.6, 2026-12-21)

Quelle: `docs/analysis/evidence/2026-12-15-hermes-runtime-probe.md` (`Status: TEILWEISE`, W0b-Freigabe `ja`). Die Befunde sind **gemessen in 1.0.6**, nicht generell „verifiziert".

| Befund | Konsequenz für dieses Plugin |
|---|---|
| **K1 Versionsquelle** | `hermes_cli.version_info` hat **kein** `running_hermes_version` (`ImportError`). Der Guard nutzt `hermes_cli.plugins_manifest.running_hermes_version()` und fällt auf `hermes_cli.version_info.get_version_info().base_version` zurück. `hermes plugins validate` warnt danach über den privaten Core-Import („catalog rule 9") — Warnung, kein Fehler, bewusst akzeptiert. |
| **K2 Marker** | Hermes schreibt `$HERMES_HOME/plugins/.install-metadata.json` (Source/Revision/Pin). Das ist **nicht** unser Marker. `.agent-meta-install.json` bleibt agent-meta-eigen und die einzige Staleness-/Provenienzquelle. |
| **K3 Symlinks** | Nur `hermes plugins install` lehnt einen Symlink-Slot ab; der Hermes-**Loader folgt** einem Symlink. Deshalb prüfen Install-Befehl **und** Plugin-Guard jede Pfadkomponente selbst (auf dem unaufgelösten Pfad, `realpath`-Containment), auch Links, die im Plugin-Root bleiben. `--force` hebt die Ablehnung nicht auf. |
| **K4 Dashboard** | In 1.0.6: fehlende Auth ⇒ 401; unbekanntes `?profile=` ⇒ 404; `POST` ⇒ 404 (Wildcard-Fallback, weil die Route GET-only ist). Origin-/CSRF-Gate greift nur im Cookie-/OAuth-Pfad, **nicht** mit Bearer-Token. Die W1-API bleibt strikt GET-only (optional eigener 405-Handler). |
| **K5 Staleness** | Hermes vergleicht Projekt-Plugin und Profilkopie **nicht** und lädt eine veraltete Kopie ohne Warnung. Der Manifest-/Marker-Abgleich ist deshalb Pflicht: die Profilkopie wird beim Laden gegen `.agent-meta-install.json` geprüft, ein Projekt-Plugin (ohne Marker) gegen `content-hash` + `files[]`-Hashes. |
| **K6 Projekt-Plugin** | `.hermes/plugins` wird nur mit `HERMES_ENABLE_PROJECT_PLUGINS=1` gescannt; zusätzlich braucht das Projekt-Plugin einen **eigenen** `plugins.enabled`-Eintrag (getrennt vom Home-Plugin, `source=project`). Hermes importiert die Projekt-Dashboard-API **nie** — Dashboard-Endpunkte gibt es nur für die Profilkopie. |
| **K7 `plugin_dir`** | `plugin_dir` ist **kein** Hermes-Manifest-Key: in `plugin.yaml` wird er ignoriert (Warnung „unknown manifest field(s) ignored"). Er gehört ausschließlich nach `config/ai-providers.yaml`, wo agent-meta das Projekt-Ziel ableitet. |
| **K8 Load-Deadline** | Default 10 s (`plugins.load_timeout_seconds`). Timeout oder Exception ⇒ Registrierungen werden zurückgerollt, Warnung im Log, **Hermes-Start läuft weiter** — „sichtbarer Abbruch" heißt Plugin-Registrierung, nicht Prozess. |
| **K9/K10** | Delegation-Routen (`ROUTE_KEYS`, lowercase-Normalisierung, `DelegationRouteError`) und die Command-/Skill-Seams (`register_skill`, `register_command`, `register_cli_command`) verhalten sich wie spezifiziert — keine Codeänderung. |

**Weiter offen (W1-Blocker):** Laden im laufenden Gateway-Prozess, echter Dashboard-HTTP-Server/Port inkl. Cookie-/OAuth-Origin-Pfad, `plugins.isolation: host`, Katalog-/Netzwerk-Install.
