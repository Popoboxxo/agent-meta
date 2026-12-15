# Evidenzbericht — Hermes-Plugin-/Provider-Seams (O11 Quelltext-Probe)

> Status: ABGESCHLOSSEN

- **Datum:** 2026-12-14
- **Quelle:** `NousResearch/hermes-agent`, HEAD `6cef38a0e2bc36f15a6142a9addd5604b94c1dc7` (post-v0.23.6; Merge PR #170082)
- **Methode:** Quelltext-Probe (statische Lektüre des Shallow-Clones; **kein laufender Hermes**; vgl. O11-Vorprüfung: Hermes ist auf dem Host nicht installiert)
- **Bezug:** Concept `docs/concepts/2026-12-14-hermes-plugin-and-provider-concept.md` (O11), Issue #1535 (Plugin-Export-Muster), Runtime-Evidenz-Muster #860/#1577
- **Rohbelege:** [2026-12-14-hermes-source-probe-logs/INDEX.md](2026-12-14-hermes-source-probe-logs/INDEX.md) — 1 Belegdatei (Quellindex, mit vorangestelltem Kurationshinweis; nicht byte-identisch als Original). Der Klon selbst und Caches sind nicht versioniert.
- **Lesart:** Alle `Datei:Zeile`-Angaben beziehen sich auf den Hermes-Quellbaum bei HEAD `6cef38a0` laut Quellindex.

## Zweck

Vor der Freigabe des Hermes-Plugin-/Provider-Concepts waren die externen Seams (Plugin-API, `requires_hermes`, Installations-/Pfadmodell, Delegation-Provider, Config-Mechanik) nur als unverifizierte Auftragsangabe aus dem Referenz-Plugin `advanced-delegation` bekannt. Diese Probe prüft sie read-only gegen den Quelltext von `hermes-agent` HEAD `6cef38a0` und hält die Belege versioniert fest.

## Messmatrix

| Frage | Befund | Beleg (hermes-agent HEAD `6cef38a0`) | Kernzitat |
|---|---|---|---|
| **a) Seams** | `register(ctx)` und alle geforderten Register-Mechanismen vorhanden | `hermes_cli/plugins_loader.py:743-748` (`register_fn = getattr(module, "register", None)` / `register_fn(ctx)`); `hermes_cli/plugins_content.py:32-67` (`register_skill`, Signatur Z. 32); `hermes_cli/plugins_context.py:974-975` / `hermes_cli/plugins_registrars.py:87-92` (`register_delegation_provider`); `hermes_cli/plugins_context.py:543-570` (`register_command`), `:529-541` (`register_cli_command`), `:302-343` (`register_tool`), `:841-843` (`register_hook`); `hermes_cli/web_server_dashboard.py:1305-1326, 1483-1486` (Dashboard-Mount `/api/plugins/<name>/`) | `app.include_router(router, prefix=f"/api/plugins/{plugin['name']}", …)`; „Each plugin's `api` file must expose a `router` (FastAPI APIRouter), mounted under `/api/plugins/<name>/`.“ |
| **b) `requires_hermes`** | Manifest-Key, Parse und Gates belegt; **Fail-open** bei unbekannter/unparsebarer Version | `hermes_cli/plugins_manifest.py:33-41` (`_KNOWN_MANIFEST_FIELDS` enthält `requires_hermes`), `:590-620` (Parse, `requires_hermes=…strip()`), `:489-513` (`version_satisfies` / `requires_hermes_error`); `hermes_cli/plugins_loader.py:704-712` (Load-Skip mit Warnung vor Import); `hermes_cli/plugins_cmd_catalog.py:335-355` (Katalog-Abbruch); Fail-open: `plugins_manifest.py:495-497`, `plugins_cmd_catalog.py:338-341` | `"Plugin '%s' skipped: %s"`; „an unknown version never blocks“; nicht parsebare `current` → `True` |
| **c) Install / Pfad / Laden** | Ziel `$HERMES_HOME/plugins/<name>`; **kein Pointer-Feld** in `plugin.yaml`; Installer lehnt Symlink-Slot ab; Laden via `spec_from_file_location(manifest.path)` | `hermes_cli/plugins_cmd.py:283-285` (`get_hermes_home() / "plugins"`); `hermes_cli/plugins_manifest.py:33-41` (kein `path`/`plugin_dir`-Key); `hermes_cli/plugins_cmd_install.py:548-555` (Symlink-Slot-Ablehnung); `hermes_cli/plugins_loader.py:943-975` (`spec_from_file_location(module_name, plugin_dir/"__init__.py", …)`) | „`<name>` is already installed outside the catalog: `<link>` is a link to …“; `manifest.path` = gescanntes Plugin-Verzeichnis |
| **d) `delegation_provider`** | ABC, Registry und gebündeltes Default-Plugin vorhanden; Seam ab Hermes 0.22.5 | `agent/delegation_provider.py:45-125` (ABC `DelegationProvider`, `@abc.abstractmethod route_task`); `agent/delegation_registry.py:28, 38-41, 110-148` (`DEFAULT_BACKEND`, `configured_backend` liest `delegation.backend`, fail-closed); `plugins/delegation/default/plugin.yaml` + `__init__.py:36-37`; Einführung 0.22.5: `plugin-catalog/advanced-delegation.yaml:12-13, 28` | „Needs Hermes 0.22.5 or newer, the first release with pluggable delegation providers“; `delegation.backend` |
| **e) Config** | `HERMES_HOME/config.yaml`; Writer `atomic_config_write`/`save_config`/`ConfigStore.set_key`; **`update_user_config` existiert nicht** | `hermes_cli/home_layout.py:172-174` (`return self.home / "config.yaml"`); `hermes_cli/config.py:1761` (`atomic_config_write`), `:2086` (`save_config`); `config_store.py:377` (`ConfigStore.set_key`); Grep über gesamten Klon: kein Treffer für `update_user_config` | `get_config_path()` → `HomeLayout.for_home(get_hermes_home()).config_file`; `update_user_config`: weder Definition noch Aufruf |
| **f) Empfohlene Schranke** | `requires_hermes: ">=0.23.6"` (Katalog-Floor + „never newer than current release“) | `plugin-catalog/README.md:143` („never newer than the current release“), `:310-312` (Default `>=0.23.6`, „first release without the platform“); `plugin-catalog/*.yaml` 26 Einträge mit Floor `>=0.23.6`; `tools/calls.py:34-38` („v0.23.6 processes“); `plugin-catalog/advanced-delegation.yaml:12-13` (`>=0.22.5` für den Delegation-Seam) | „`requires_hermes` … never newer than the current release“; HEAD liegt nach v0.23.6 |
| **g) Übrige Fragen (Quellindex)** | Version nur abgeleitet; Pointer nicht-belegt; Symlink nur Code-Inferenz; Copy belegt; `api_version` ohne Compatibility-Gate; `provides_middleware` nicht in Known-Fields | Version: `hermes_cli/version_info.py:1-7, 262-274`, `plugins_manifest.py:464-468`, `pyproject.toml:7`; Pointer/Symlink/Copy: `plugins_discovery.py:160, 198-215`, `plugins_cmd_install.py:81, 91, 518, 654`, `plugins_cmd_remove.py:124-134`; `plugins_manifest.py:163-202` (`api_version`); `plugin_validate.py:539-541` (`provides_middleware`); Project-Plugins env-gated: `plugins_discovery.py:209-214`, `web_server_dashboard.py:1447-1452` | Auflösung `install-stamp.json` → live git → `unknown`; `child.is_dir()`; `copytree(..., symlinks=True)`; „an unknown version never blocks“ |

**Gesamtbewertung:** Seams, `requires_hermes`-Gate, Installations-/Ladepfad, Delegation-Provider-ABC und Config-Mechanik sind im Quelltext belegt. Teilweise/nicht belegt: exakte HEAD-Release-Version (abgeleitet, kein Tag im Shallow-Clone), Symlink-Laden (nur Code-Inferenz), externe `advanced-delegation`-Implementierung (`model_map`/`profile_routes`, nicht geklont), Pointer-Feld (existiert nicht).

## Kommandos/Belege

| Beleg | Pfad im Log-Ordner |
|---|---|
| Quellindex der Probe (alle Datei:Zeile-Anker, Ampelliste, offene Lücken) | [2026-12-14-hermes-source-probe-logs/INDEX.md](2026-12-14-hermes-source-probe-logs/INDEX.md) |

Die Probe war read-only: ein grader Shallow-Clone (`git clone --depth 1`) von `NousResearch/hermes-agent`, anschließend Lektüre/Grep; kein Install, kein Build, kein laufender Hermes. Der Quellindex ist die einzige Belegdatei und wurde mit vorangestelltem Kurationshinweis übernommen (nicht byte-identisch als Original).

## Nicht geprüft

- **`advanced-delegation`-Quelltext nicht geklont:** `plugin.yaml`-Keys, `dashboard/manifest.json`, `/api/plugins/advanced-delegation/presets` und `hermes delegation config` sind nur über `plugin-catalog/advanced-delegation.yaml` belegt, nicht im Plugin-Quelltext (Netzwerklimit).
- **Keine Tag-Messung:** Kein `ls-remote`/kein Tag im Shallow-Clone (0 Tags) und kein `install-stamp.json`; die HEAD-Release-Version (post-v0.23.6) ist abgeleitet, nicht tag-gemessen. Ein Checkout ohne Tag/Stamp liefert `running_hermes_version() == "unknown"`.
- **Symlink-Laden ungetestet:** Discovery (`is_dir()`) und Loader (`manifest.path`) wurden nur gelesen; ein Projekt-Symlink unter `$HERMES_HOME/plugins/<name>` wurde nicht zur Laufzeit geladen. Project-Plugin-Verzeichnis (`./.hermes/plugins`) ist env-gated und dessen Dashboard-Backend wird bewusst nie importiert.
- **Keine laufende Hermes-Instanz:** Runtime-Verhalten der Seams (Registrierung, Command-Dispatch, Hook-Ausführung, Dashboard-Routen, Hot-Mount, Load-Timeout) ist ungemessen; die Vorprüfung ergab, dass Hermes auf dem Host nicht installiert ist.
- **Einführungsversionen der übrigen Seams:** Ohne Git-Historie (`--depth 1`) nicht datierbar; nur `register_delegation_provider` ist über die Katalogbeschreibung auf `>=0.22.5` belegt. `register_skill`, `register_command`, `register_cli_command` und Dashboard-Mount wurden ohne Versionszuordnung belegt.
- **`manifest_version: 2` / `api_version`:** `api_version` wird geparst, aber ohne Compatibility-Gate; `manifest_version > 2` lädt trotzdem. Nicht gegen ein echtes Plugin validiert.
- **`provides_middleware`:** Fehlt in `_KNOWN_MANIFEST_FIELDS`, wird aber von `plugin_validate.py` gegen tatsächliche Middleware-Registrierungen geprüft (Unbekanntfeld-Warnung + Undeclared-Befund möglich); nicht mit `hermes plugins validate` ausgeführt.
- **Externe Feeds/Update-Gates:** `plugins_updates.py:144-155` und `plugins_transaction.py:154` (`min_hermes`) nur gelesen, nicht ausgeführt.

## Folgen für das Concept

Das Concept setzt die Hermes-Schranke auf `requires_hermes: ">=0.23.6"` (höchster Katalog-Floor, nicht neuer als das laufende Release, höher als der 0.22.5-Delegation-Seam); weil das Gate bei unbekannter/unparsebarer Version **fail-open** ist, braucht das Plugin zusätzlich eine eigene **Fail-loud-Prüfung** in `register(ctx)` (Version != `"unknown"` plus Existenz der erwarteten `ctx.register_*`-Methoden/`agent.delegation_provider`-Imports). Da `plugin.yaml` **kein Pointer-Feld** kennt und der Installer einen Symlink-Slot ablehnt, ist der belastbare Ablageweg der **Copy-Fallback** nach `$HERMES_HOME/plugins/<name>` (mit offenem Stale-Risiko gegenüber einem synchronisierten Projekt-Manifest); und weil **`update_user_config` nicht existiert**, muss die Config-Schreibung auf die belegten Writer (`atomic_config_write`/`save_config`/`ConfigStore.set_key`) und Plugin-eigene Settings (`ctx.set_config`/`ctx.state`/`plugin_data_dir`) abgestützt werden.
