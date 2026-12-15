# Kuratierte Belege — O11 Quelltext-Probe hermes-agent, 2026-12-14

**Zweck:** versionierte Belege zur Quelltext-Probe der Hermes-Plugin-/Provider-Seams (`NousResearch/hermes-agent`, HEAD `6cef38a0`, post-v0.23.6) vom 2026-12-14. Der Auswertungsbericht ist [`../2026-12-14-hermes-source-probe.md`](../2026-12-14-hermes-source-probe.md).
**Scope:** einzige Belegdatei des Quelllaufs ist `INDEX.md` (Quellindex). Große Artefakte/Checkouts (geklonter Hermes-Quellbaum, Caches) wurden nicht in den Quellordner gelegt und sind nicht versioniert.
**Herkunft:** Der nachstehende Quellindex ist inhaltlich aus dem flüchtigen Quelllauf übernommen, aber **nicht byte-identisch als Original** — ihm ist dieser Kurationshinweis vorangestellt. Alle `Datei:Zeile`-Angaben im Quellindex beziehen sich auf den nicht versionierten Hermes-Klon; Pfade/Zeilen sind gegen HEAD `6cef38a0` erhoben.
**Stand:** 2026-12-14 · Quelle: `NousResearch/hermes-agent` HEAD `6cef38a0e2bc36f15a6142a9addd5604b94c1dc7`.

## Quellindex (übernommen, mit Kurationshinweis)

# O11 — Read-only Quelltext-Probe `NousResearch/hermes-agent`

- Datum: 2026-12-14
- Zweck: Belegprüfung der Hermes-Plugin-/Provider-Seams für `docs/concepts/2026-12-14-hermes-plugin-and-provider-concept.md` (O11)
- Repo: `https://github.com/NousResearch/hermes-agent`
- Klon: `git clone --depth 1 https://github.com/NousResearch/hermes-agent.git /tmp/opencode/hermes-agent` (grader Clone, kein `--recurse-submodules`, kein Install, kein weiterer Netzwerk-Call)
- HEAD: `6cef38a0e2bc36f15a6142a9addd5604b94c1dc7` (2026-12-14T18:48:58-05:00; Merge PR #170082)
- Tags im Shallow-Clone: 0 (`git tag -l | wc -l` = 0); Branch `main`
- Lesart: alle `Datei:Zeile` beziehen sich auf den Klon unter `/tmp/opencode/hermes-agent`

## Gesamtampel

| Frage | Thema | Ampel |
|---|---|---|
| a | Version / `requires_hermes` / `plugin.yaml`-Parse & Validierung | belegt (Version selbst nur abgeleitet) |
| b | `register(ctx)`-Seam / `PluginContext` | belegt |
| c | `register_skill`, `register_delegation_provider`, `register_command`, `register_cli_command`, `register_tool`, `register_hook`, `/api/plugins/` | belegt (alle vorhanden) |
| d | Installation / Trust / Pfad / Laden / Symlink | belegt; Symlink-Laden nur Code-Inferenz (teilweise) |
| e | `delegation.backend` / Delegation-Provider-Contract | belegt; externe Backends `model_map`/`profile_routes` nur als Katalog-/Core-Settings belegt (teilweise) |
| f | Projektlokales Verzeichnis: Pointer / Symlink / Copy | Pointer: nicht-belegt; Symlink/Copy: teilweise/belegt |
| g | Config-Mechanik / `hermes plugins` / Slash-Commands | belegt; `update_user_config` existiert nicht (nicht-belegt) |

## a) Hermes-Version / `requires_hermes` / `plugin.yaml`

**Version HEAD**
- `pyproject.toml:7` — `version = "0.0.0"` (Platzhalter, keine Release-Version im Tree).
- `hermes_cli/__init__.py:5` — `__release_date__ = "2026.9.24"`; `__version__` wird lazy aus `install-stamp.json` gelesen (`hermes_cli/__init__.py:9-39`).
- `hermes_cli/version_info.py:1-7` — Auflösungsreihenfolge: `install-stamp.json` → live git → `unknown`.
- `hermes_cli/version_info.py:262-274` — `base_version` = größtes Git-Tag `vX.Y.Z` (`STABLE_TAG_RE`, `hermes_cli/update_channel.py:87`), sonst CalVer-Fallback, sonst `"unknown"`.
- `hermes_cli/plugins_manifest.py:464-468` — `running_hermes_version()` liefert `get_version_info().base_version`.
- `plugin-catalog/README.md:143` — „`requires_hermes` … never newer than the current release“.
- `plugin-catalog/README.md:310-312` — `default: ">=0.23.6"` („the first release without the platform“).
- `plugin-catalog/*.yaml` — höchster `requires_hermes`-Floor = `">=0.23.6"` (26 Einträge), zusätzlich Upper-Bounds u. a. `"<0.24.0"`, `"<0.27.0"`; `tools/calls.py:34-38` spricht von „v0.23.6 processes“ als Vorversion.
- **Befund:** v0.23.6 ist ein realer Release; HEAD liegt nach v0.23.6. Exakte HEAD-Version ist nicht im Tree gespeichert; im Shallow-Clone ohne Tag/Stamp würde `running_hermes_version()` `"unknown"` liefern. Bewertung: **teilweise** (Version abgeleitet, nicht tag-gemessen).

**`plugin.yaml`-Parsing / Validierung**
- `hermes_cli/plugins_manifest.py:1-4` — Modul-Docstring: „Plugin manifest model and parsing (`plugin.yaml` v1/v2, portable `plugin.json`) … validation warns and never fails a load.“
- `hermes_cli/plugins_manifest.py:590-620` — `parse_manifest_file(...)`: YAML-Parse über `fast_safe_load`, `PluginManifest` inkl. `requires_hermes=str(data.get("requires_hermes") or "").strip()` (`:619`).
- `hermes_cli/plugins_manifest.py:30` — `_VALID_PLUGIN_KINDS = {"standalone", "backend", "exclusive", "platform", "model-provider"}`.
- `hermes_cli/plugins_manifest.py:33-41` — `_KNOWN_MANIFEST_FIELDS`: `name, version, description, author, requires_env, provides_tools, provides_hooks, kind, hooks, label, optional_env, platforms, external_dependencies, pip_dependencies, provides_browser_providers, provides_web_providers, manifest_version, api_version, requires_plugins, python_dependencies, config_schema, license, homepage, tags, capabilities, emits, listens, hermes, depends, requires_hermes, python_runtime, provides_locales, requires_auth, oauth, config_keys`.
- `hermes_cli/plugins_manifest.py:43` — `SUPPORTED_MANIFEST_VERSION = 2`.
- `hermes_cli/plugins_manifest.py:163-202` — `_parse_manifest_v2_fields`: unbekannte Felder warnen nur (`:194-198`), `manifest_version > 2` lädt trotzdem (`:171-175`), `api_version` wird nur geparst/gespeichert (keine Compatibility-Prüfung).
- `hermes_cli/plugins_manifest.py:363-423` — `PluginManifest`-Dataclass (u. a. `name, version, description, author, requires_env, provides_tools, provides_hooks, kind, key, requires_hermes, portable, data_namespace, capabilities, manifest_version, api_version, requires_plugins, python_dependencies, config_schema, license, homepage, tags, emits, listens, provides_locales, config_keys`; `label` ist bekannter Key, aber kein Feld des `PluginManifest`).
- `hermes_cli/plugin_validate.py:1-11` — `hermes plugins validate` als Admission-/CI-Gate (statische Manifest-Checks + isolierter `register(ctx)`-Probe in Subprozess).
- `hermes_cli/plugin_validate.py:106-118` — Pflichtfelder `name, version, description`.
- `hermes_cli/plugin_validate.py:86-133` — `_requires_hermes_spec_valid` / `_check_requires_hermes` (Spec muss parsen; strikter als Load-Zeit).
- `hermes_cli/plugin_validate.py:631-686` — `validate_plugin_dir(...)` ruft alle Checks inkl. `_check_requires_hermes` (`:680`).

**`requires_hermes`-Gate / zu alte Version**
- `hermes_cli/plugins_manifest.py:489-503` — `version_satisfies(spec, current)`: `>=, >, <=, <, ==, !=`, Komma = AND, nackte Version = `>=`; **nicht parsebare `current` → `True` (permissiv)**.
- `hermes_cli/plugins_manifest.py:505-513` — `requires_hermes_error(...)` → `"requires hermes <spec>, running <version>"`; leeres Spec = `None`.
- `hermes_cli/plugins_loader.py:306-322` — `hermes_fit_error(manifest)`: prüft `requires_hermes` (plus `hermes-agent`-Core-Requirement aus `pyproject.toml`).
- `hermes_cli/plugins_loader.py:704-712` — Load-Gate: bei Verstoß wird das Plugin **vor dem Import übersprungen** (`loaded.error = reason`, Warnung `"Plugin '%s' skipped: %s"`); kein Traceback, kein Import.
- `hermes_cli/plugins_loader.py:490` — Re-Gate beim Re-arm: `requires_hermes`-Mismatch wird nie importiert.
- `hermes_cli/plugins_cmd_catalog.py:335-355` — Katalog-Install-Gate: `catalog_hermes_error` / `refuse_incompatible_catalog_entry` → `"<name> needs Hermes <spec>; this is <version>."` (Install bricht ab; Kommentar: „an unknown version never blocks“).
- `hermes_cli/plugins_cmd_catalog.py:357-378` — `install_catalog_entry` ruft `refuse_incompatible_catalog_entry(entry)` (`:370`).
- `hermes_cli/plugins_updates.py:144-155` — Update-Gate `held_for_newer_hermes` gegen `min_hermes`/Katalog-`requires_hermes`.
- `hermes_cli/plugins_transaction.py:154` — Update-Feed-`min_hermes` wird als `requires_hermes`-Gate geprüft.
- `hermes_cli/plugins_cmd_install.py:292-300, 561` — `_check_manifest_version` prüft nur `manifest_version`; ein direkter Git-URL-Install (`_install_plugin_core`) prüft `requires_hermes` **nicht** beim Install — erst beim Load.
- Referenzverhalten: `plugin-catalog/advanced-delegation.yaml:12-13, 28` — „Needs Hermes 0.22.5 or newer, the first release with pluggable delegation providers; Hermes 0.22.0 to 0.22.4 refuses to install it, and on a core older than 0.22.0 it installs, logs one warning and does nothing.“ + `requires_hermes: ">=0.22.5"`.
- Bewertung: **belegt**.

## b) `register(ctx)`-Seam / Plugin-API

- `hermes_cli/plugins_loader.py:692-748` — `_load_plugin_scoped(manifest)`: erstellt `PluginContext(manifest, self)`, importiert `__init__.py` (Verzeichnis-Plugin) bzw. Entry-Point, sucht `register_fn = getattr(module, "register", None)` (`:743`) und ruft `register_fn(ctx)` (`:748`); fehlt `register`, `loaded.error = "no register() function"` (`:744-746`).
- `hermes_cli/plugins_loader.py:736-746` — Entry-Point `module:function` wird direkt als `register_fn` akzeptiert.
- `hermes_cli/plugins_loader.py:41-44, 118-166` — Load-Deadline pro Plugin (Default 10s, `plugins.load_timeout_seconds`, max 600s); Timeout verwirft Registrierungen (`PluginLoadTimeout`).
- Exakte Signatur: `def register(ctx)` (ein Argument), `ctx` ist `hermes_cli.plugins_context.PluginContext` (`hermes_cli/plugins_context.py:38`), öffentlicher Re-Export über `hermes_cli.plugins` (`hermes_cli/plugins.py:68-70`).
- `PluginContext`-Methoden (Auswahl, alle `hermes_cli/plugins_context.py`): `plugin_id` Property, `has_plugin`, `get_config:80`, `set_config:92`, `state:97`, `llm`, `subagent_lifecycle`, `delegation_backends`, `profile_name`, `on_unload`, `spawn_task`, `register_approval_transport:276`, `register_tool:302`, `call_mcp`, `inject_message`, `session_cwd`, `post_message`, `ask_choice`, `register_cli_command:529`, `register_command:543`, `dispatch_tool`, `register_context_engine:586`, `register_context_reference:607`, `register_memory_provider:622`, `register_dashboard_auth_provider:634`, `register_platform:676`, `register_slack_action_handler:709`, `register_platform_handler:728`, `register_telegram_handler:744`, `register_auxiliary_task:751`, `register_redaction_patterns:774`, `register_locale:798`, `register_locale_dir:823`, `register_hook:841`, `register_middleware:845`, `register_session_env:852`, `register_system_prompt_section:871`, `emit`, `subscribe`, `inject_message`, `register_skill` (Import `:927` aus `hermes_cli/plugins_content.py`), `register_rpc`/`emit_to_session`/`request_client` (`:928`), `register_login_backend`…`register_transcription_provider` (`:934-972`), `register_delegation_provider:974`.
- `PluginsContext`-Doku `hermes_cli/plugins_context.py:1-5` — „the `ctx` every plugin's `register(ctx)` receives“.
- Bewertung: **belegt**.

## c) Einzelne Register-Seams

- **`register_skill`** — `hermes_cli/plugins_content.py:32-67`:
  `register_skill(self, name: str, path: Path, description: str = "", frontmatter: Optional[Mapping[str, Any]] = None) -> PluginRegistration`
  → Skill auflösbar als `'<plugin_name>:<name>'`, nicht nach `~/.hermes/skills/` kopiert; `ValueError` bei `:`/ungültigem Namen, `FileNotFoundError` bei fehlender SKILL.md. Gebunden in `PluginContext` (`plugins_context.py:927`). **belegt**.
- **`register_delegation_provider`** — `hermes_cli/plugins_context.py:974-975`:
  `register_delegation_provider(self, provider)` → `register_scoped_provider(self, "register_delegation_provider", provider)`
  Tabellenzeile `hermes_cli/plugins_registrars.py:87-92`: Registry `agent.delegation_registry`, Basisklasse `agent.delegation_provider:DelegationProvider`, Normalisierung `lower`, Doku: „`provider.name` is matched by `delegation.backend`“. **belegt**.
- **`register_command`** — `hermes_cli/plugins_context.py:543-570`:
  `register_command(self, name: str, handler: Callable, description: str = "", args_hint: str = "", argument_mode: str | None = None, busy_policy: str | None = None) -> Optional[PluginRegistration]`
  → In-Session-Slash-Command `/name`, Handler `fn(raw_args: str) -> str | None` (sync/async); Kollision mit Built-in wird verworfen (Warnung). **belegt**.
- **`register_cli_command`** — `hermes_cli/plugins_context.py:529-541`:
  `register_cli_command(self, name: str, help: str, setup_fn: Callable, handler_fn: Callable | None = None, description: str = "") -> PluginRegistration`
  → `hermes <name> ...`; `setup_fn` bekommt den argparse-Subparser, `handler_fn` wird `set_defaults(func=...)`. **belegt**.
- **`register_tool`** — `hermes_cli/plugins_context.py:302-343`:
  `register_tool(self, name, toolset, schema, handler, check_fn=None, requires_env=None, is_async=False, description="", emoji="", override=False, default_platforms=()) -> Optional[PluginRegistration]`; `override=True` nur mit Capability-Grant `tools.override` (`plugins_context.py:345-359, 400-417`). **belegt**.
- **`register_hook`** — `hermes_cli/plugins_context.py:841-843`:
  `register_hook(self, hook_name: str, callback: Callable, *, hold_stream: bool = False) -> PluginRegistration`; gültige Namen `VALID_HOOKS` `hermes_cli/plugins.py:114-210` (u. a. `pre_tool_call`, `post_tool_call`, `on_tool_start`, `transform_tool_result`, `pre_llm_call`, `post_llm_call`, `subagent_start`, `subagent_stop`, `pre_command`, …). **belegt**.
- **`register_middleware`** — `hermes_cli/plugins_context.py:845-850`; gültige Kinds `VALID_MIDDLEWARE = {tool_request, tool_execution, llm_request, llm_execution}` (`hermes_cli/middleware.py:24-26`). **belegt**.
- **Dashboard-API-Mount `/api/plugins/<name>/`** — vorhanden:
  - `hermes_cli/web_server_dashboard.py:1305-1326` — `_mount_plugin_api_routes()`: „Each plugin's `api` file must expose a `router` (FastAPI APIRouter), mounted under `/api/plugins/<name>/`.“
  - `hermes_cli/web_server_dashboard.py:1483-1486` — `app.include_router(router, prefix=f"/api/plugins/{plugin['name']}", dependencies=[Depends(_plugin_route_secret_scope)])`.
  - `hermes_cli/web_server_dashboard.py:526-548, 594-638` — API-Datei kommt aus `dashboard/manifest.json`-Feld `api` (`:608`), nur relativer Pfad innerhalb `dashboard/` (`_safe_plugin_api_relpath`).
  - Gates: `hermes_cli/web_server_dashboard.py:1000-1021` (`_plugin_api_mount_skip_reason`: user nur mit `plugins.enabled`, nicht in `plugins.disabled`), `:1447-1452` (Project-Plugins: Backend-`api` wird nie importiert), `:1070-1085` (Runtime-Gate pro Request), `:1222-1250` (Profile-Secret-Scope), `:1390-1421` (Hot-Mount bei neu installiertem/aktiviertem Plugin).
  - `/api/plugins/advanced-delegation/presets` selbst liegt im externen Repo `NousResearch/hermes-official-plugins@a2cd37a6…`, Subdir `advanced-delegation` (`plugin-catalog/advanced-delegation.yaml:1-4`); nicht geklont (Netzwerklimit). Der Mount-Mechanismus ist belegt, der konkrete Presets-Endpunkt **nicht** (extern).
- Bewertung: alle genannten Methoden **belegt vorhanden**.

## d) Installation / Trust / Pfad / Laden / Symlink

- **Installationsweg** — `hermes_cli/subcommands/plugins.py:18-48`: `hermes plugins install <identifier> [--force] [--ref SHA] [--allow-removed] [--no-deps|--yes-deps] [--enable|--no-enable]`; Identifier = Katalogname, Git-URL oder `owner/repo`.
- **Zielverzeichnis** — `hermes_cli/plugins_cmd.py:283-285`: `mkdir_under_hermes_home(get_hermes_home() / "plugins")` → `$HERMES_HOME/plugins/<name>`; Default-Home `~/.hermes` (`hermes_constants.py:249-255, 360`), benannte Profile `~/.hermes/profiles/<name>/config.yaml` (`hermes_cli/home_layout.py:114-128, 172-174`).
- **Install-Metadaten** — `hermes_cli/plugins_cmd_git.py:34-35`: `get_hermes_home() / "plugins" / ".install-metadata.json"` (Source/Revision/Pin/catalog/tier).
- **Profilbezug** — aktives `HERMES_HOME` bestimmt das Plugins-Verzeichnis; Dashboard zusätzlich: `web_server_dashboard.py:568-590` scannt `get_process_hermes_home()/plugins` plus Default-Root `get_default_hermes_root()/plugins` (Profil-Kopie hat Vorrang vor Root-Kopie).
- **Name-Sicherheit** — `hermes_cli/plugins_cmd.py:288-313`: `_sanitize_plugin_name` lehnt `..`, `/`, `\` und Ziele außerhalb des Plugins-Dir ab.
- **Trust-Schritte** (kein einzelner `trust`-Befehl; `hermes plugins trust-update-url` betrifft nur `update_url`, `subcommands/plugins.py:105-116`):
  1. Katalog: kuratiert, exakt 40-stelliger SHA pro Eintrag, „Presence in the directory IS the human-merged approval gate; SHA bumps are new, re-reviewed PRs; `removed.yaml` is the kill list“ (`hermes_cli/plugin_catalog.py:1-11`); Tiers `official`, `verified`, `community` (`plugin_catalog.py:39-42`).
  2. Kompatibilität: `refuse_incompatible_catalog_entry` prüft Plattform + `requires_hermes` (`plugins_cmd_catalog.py:335-355`).
  3. Security-Scan vor Publikation: `hermes_cli/plugins_install_scan.py:1-11` — „`safe` installs, `caution` needs confirmation, `dangerous` is blocked and `--force` does NOT override“; Symlink-Escape = `critical` (`plugins_install_scan.py:437-447`); aufgerufen in `plugins_cmd_install.py:583`.
  4. Kill-List auch beim Laden: `plugins_discovery.py:320-328` (`installed_plugin_removal`).
  5. Opt-in-Allowlist `plugins.enabled` (Bundled ausgenommen) — `plugins_discovery.py:266-324` (`gate_manifest`, `:317-322`).
  6. Capability-Consent: `hermes_cli/plugin_capabilities.py:1-69` (Deklaration = Consent-Metadaten, kein Grant), `plugins_cmd.py:850-862` (`_enable_consent`), `plugins_cmd_capabilities.py:54+` (`_run_capability_consent`), Grant unter `plugins.entries.<id>.granted_capabilities`.
  7. Install-Ablauf: Clone in Temp, Manifest, Scan, `publish_plugin(..., require_consent=True)` (`plugins_cmd_install.py:518, 549, 561, 583, 654`); Store-Link-Kollision wird abgelehnt (`:548-555`: „`<name>` is already installed outside the catalog: <link> is a link to …“).
- **Laden** — `hermes_cli/plugins_loader.py:943-975`: Verzeichnis-Plugin wird per `spec_from_file_location(module_name, plugin_dir/"__init__.py", submodule_search_locations=[plugin_dir])` als `hermes_plugins.<slug>` importiert; `manifest.path` = Plugin-Verzeichnis (`plugins_manifest.py:590` → `path=str(plugin_dir)`). Entry-Point-Gruppe `hermes_agent.plugins` (`plugins_discovery.py:31`).
- **Symlinks** — Code-Ebene:
  - Discovery: `plugins_discovery.py:160` `child.is_dir()` (folgt Symlinks) → ein manuell gesetzter Symlink `$HERMES_HOME/plugins/<name> -> Projekt-pfad` würde als Plugin-Verzeichnis gefunden; Loader importiert über `manifest.path` ohne Symlink-Ablehnung (Loader `:943-975`). **Code-Inferenz, nicht zur Laufzeit getestet**.
  - Installer lehnt Überschreiben einer vorhandenen Symlink-Slot ab (`plugins_cmd_install.py:548-555`); Remove löscht bei Symlink nur den Link („a dev alias to a sibling checkout“ — `plugins_cmd_remove.py:124-134`); Update/Scan verweigern Symlink-Escapes (`plugins_cmd_catalog.py:500, 592`; `plugins_install_scan.py:437-447`).
  - Bewertung: Installation/Trust/Pfad/Laden **belegt**; Symlink-Laden **teilweise** (nur Code-Inferenz).

## e) `delegation.backend` / Delegation-Provider-Contract

- `agent/delegation_provider.py:1-29` — Modul-Docstring: Provider entscheidet Route je `delegate_task`-Task (Modell/Provider/Endpoint/Reasoning oder Hermes-Profil); Route-Vokabular: `model, provider, base_url, api_key, api_mode, request_overrides, reasoning_effort, service_tier, fallback_providers, profile, label`; alles JSON (host-isolationsfähig).
- `agent/delegation_provider.py:45-72` — `RESERVED_TASK_PARAMETERS`, `ROUTE_KEYS`, `DelegationRouteError`, `class DelegationProvider(ProviderBase)`; Methoden: `name` (geerbt), `settings(config) -> Mapping` (`delegation.backends.<name>`, `:70-75`), `summary` (`:78-80`), `route_keys` (`:82-86`), `is_available()` (`:88-91`), `task_parameters(config)` (`:93-103`), `description(config)` (`:105-107`), `@abc.abstractmethod route_task(task, config) -> dict` (`:109-125`).
- `agent/delegation_registry.py:1-28` — Registry + `DEFAULT_BACKEND = "default"`; `configured_backend` liest `delegation.backend` (`:38-41`).
- `agent/delegation_registry.py:110-148` — `backend_status`/`get_active_provider`: fail-closed `DelegationRouteError` mit Fix-Hinweis, wenn Backend nicht registriert/unavailable.
- Default-Backend ist selbst ein gebündeltes Plugin: `plugins/delegation/default/plugin.yaml` (`kind: backend`), `plugins/delegation/default/__init__.py:36-37` `register(ctx)` → `ctx.register_delegation_provider(DefaultDelegationProvider())`; Route = `delegation`-Config-Sektion (`__init__.py:1-6, 27-34`).
- `agent/delegation_backends.py:1-8` — `delegation.backend` in `config.yaml` ist die gespeicherte Wahl; `set_global_backend` schreibt sie via `atomic_config_write` (`:99-125`); `/delegation`-Command-Facade `ctx.delegation_backends` (`plugins_context.py:217-223`).
- `model_map`/`profile_routes`: **keine Core-Backends**, sondern Settings-Shapes des offiziellen externen Plugins `advanced-delegation`: `plugin-catalog/advanced-delegation.yaml:1-28` (`name: advanced-delegation`, `repo: https://github.com/NousResearch/hermes-official-plugins`, `sha: a2cd37a61a887b9f82125be046bb7e096e349610`, `subdir: advanced-delegation`, `tier: official`, `requires_hermes: ">=0.22.5"`, `version: "1.2.1"`, Beschreibung „`delegation.backend: model_map` … `profile_routes` … Needs Hermes 0.22.5 or newer, the first release with pluggable delegation providers“); Core-Settings-Router `hermes_cli/web_routers/delegation.py:1-6, 30-33` (`MODEL_MAP = "model_map"`, `PROFILE_ROUTES = "profile_routes"`), API `/api/delegation/routing`, `/api/delegation/backend`, `/api/delegation/backends/{model_map,profile_routes}` (`delegation.py:89, 228, 250`).
- `agent.delegation_provider` ist in HEAD direkt importierbar (normales Modul, `from agent.delegation_provider import DelegationProvider` in `plugins/delegation/default/__init__.py:14`); Einführung mit Hermes `0.22.5` laut Katalogbeschreibung (`plugin-catalog/advanced-delegation.yaml:12-13`).
- Bewertung: Seam/ABC/Default **belegt**; externe Backend-Implementierungen (`model_map`/`profile_routes`) **teilweise** (nur Katalog + Core-Settings belegt, Plugin-Quelltext nicht geklont).

## f) Manifest-/Pfadverhalten (projektlokales Verzeichnis)

- Kein Pfad-/Pointer-Key in `plugin.yaml` (`_KNOWN_MANIFEST_FIELDS` `plugins_manifest.py:33-41` enthält kein `path`/`plugin_dir`); `manifest.path` = gescanntes Plugin-Verzeichnis (`plugins_manifest.py:590, 619`).
- Fixed Scan-Wurzeln: `plugins_discovery.py:198-215` — bundled (`get_bundled_plugins_dir()`), user `(user_home or get_hermes_home()) / "plugins"` (`:206`), project `Path.cwd() / ".hermes" / "plugins"` **nur** wenn `HERMES_ENABLE_PROJECT_PLUGINS` truthy (`:209-214`). Präzedenz: project > user > bundled (`resolve_manifest_winners` `:220-255`).
- Dashboard-Scan derselben Wurzeln: `web_server_dashboard.py:551-590` (User-Roots + bundled + project nur bei `env_var_enabled("HERMES_ENABLE_PROJECT_PLUGINS")` `:589`).
- Project-Plugins: brauchen `plugins.enabled` (`gate_manifest` `plugins_discovery.py:317-322`); Dashboard-Backend-`api` von Project-Plugins wird **nie** importiert (`web_server_dashboard.py:1305-1316`, `:1447-1452`).
- **Pointer (Option a)**: in HEAD **nicht belegt** — kein Manifest-/Config-Feld, das ein Plugin auf ein externes Verzeichnis zeigen lässt.
- **Symlink (Option c)**: manueller Symlink unter `$HERMES_HOME/plugins/<name>` wird per Code-Inferenz gefunden/importiert (siehe d); Installer/Update verweigern diesen Slot bzw. Symlink-Escapes; Remove behandelt es als Dev-Alias (`plugins_cmd_remove.py:124-134`). Kein Trust-Gate speziell für Symlinks außer Scan/Install-Verweigerung. **teilweise**.
- **Copy (Option b)**: `hermes plugins install` klont und publiziert eine Kopie nach `$HERMES_HOME/plugins/<name>` (`plugins_cmd_install.py:518, 654`; `copy`-Helfer `copytree(..., symlinks=True)` `:81, 91`). **belegt**.
- Bewertung: Pointer **nicht-belegt**; Symlink **teilweise**; Copy **belegt**.

## g) Config-Mechanik / `hermes plugins` / Slash-Commands

- **config.yaml-Ort**: `hermes_cli/config.py:420-422` `get_config_path()` → `HomeLayout.for_home(get_hermes_home()).config_file`; `hermes_cli/home_layout.py:172-174` `return self.home / "config.yaml"`; `get_hermes_home()` = Context-Override → `HERMES_HOME` → Plattform-Default (`hermes_constants.py:249-255`, Default-Root `~/.hermes` `:360`); Profile unter `<root>/profiles/<name>` (`home_layout.py:114-128`).
- **`update_user_config`**: existiert in HEAD **nicht** (Grep über den ganzen Klon: kein Treffer, weder Definition noch Aufruf).
- Stattdessen Writer: `read_user_config_raw` `config.py:1674`, `atomic_config_write` `config.py:1761`, `save_config` `config.py:2086`, `set_config_value` `config.py:2967`, `ConfigStore.set_key` `config_store.py:377` (genutzt von `plugins_cmd.py:190-198`); Plugin-Settings-Writer `save_plugin_setting` `plugins_state.py:66-85` (`plugins.entries.<id>.settings`) via `ctx.set_config` (`plugins_context.py:92-95`), Lesen `ctx.get_config` (`:80`), State `ctx.state` (`:97`) / `plugin_data_dir` `<home>/plugin-data/<name>/` (`plugins/plugin_storage.py:1-34`).
- **`hermes plugins`-Befehle** — Parser `hermes_cli/subcommands/plugins.py:12-224`; Dispatch-Tabelle `hermes_cli/plugins_cmd.py:1229-1268`:
  `install`, `search`, `browse`, `validate`, `update`, `auto-update`/`autoupdate`, `adopt`, `trust-update-url`, `check-updates`/`check`, `remove`/`rm`/`uninstall`, `list`/`ls`, `enable`, `disable`, `capabilities`, `idle-tasks`, `doctor`, `pack install|export|show`, `show`/`info`, `config`/`configure`/`settings`.
- **`hermes config set`** — `hermes_cli/subcommands/config.py:27-44`.
- **Slash-Command-Registrierung**: `ctx.register_command(name, handler, ...)` → `/name` in `manager._plugin_commands` (`plugins_context.py:543-570`), Ausführung über `plugin_command_dispatch.py`; CLI-Subkommando `ctx.register_cli_command(...)` → `hermes <name>` (`plugins_context.py:529-541`).
- Bewertung: **belegt** (außer `update_user_config` = **nicht-belegt**, existiert nicht).

## Empfehlung `requires_hermes`-Schranke (aus Code abgeleitet)

- **Empfehlung: `requires_hermes: ">=0.23.6"`** (oder enger `">=0.23.6,<1.0"`, Komma = AND, `plugins_manifest.py:489-503`).
  - Begründung: höchster im Katalog verwendeter Floor ist `>=0.23.6` (26 Einträge) und `plugin-catalog/README.md:143` verlangt „never newer than the current release“; `README.md:310-312` nennt 0.23.6 „the first release without the platform“; `tools/calls.py:34-38` nennt v0.23.6 als damalige Prozessversion → HEAD ist > v0.23.6, der Floor liegt sicher nicht über dem laufenden Release.
  - `register_delegation_provider` selbst gibt es seit `0.22.5` (`plugin-catalog/advanced-delegation.yaml:12-13`); `>=0.23.6` erfüllt O9 („höher als >=0.22.5“).
- **Achtung Fail-open**: `version_satisfies` liefert bei nicht parsebarer laufender Version `True` (`plugins_manifest.py:495-497`), und Katalog/Manifest-Kommentar sagt „an unknown version never blocks“ (`plugins_cmd_catalog.py:338-341`, `plugin-catalog/README.md:312`). Ein Dev-Checkout ohne `install-stamp.json`/Tags (wie dieser Shallow-Clone) passiert jede `requires_hermes`-Schranke. O9 „fehlende Version/Seam → fail loud“ muss das Plugin daher zusätzlich in `register(ctx)` selbst prüfen (z. B. `hermes_cli.version_info.get_version_info().base_version != "unknown"` plus Existenz der erwarteten `ctx.register_*`-Methoden/`agent.delegation_provider`-Imports), sonst ist die Schranke umgehbar.
- Spec-Syntax: nur `>= <= == != > <`, Komma-AND, nackte Version = `>=`; Segmentvergleich bis 3 numerische Teile, pre/post-Suffixe werden abgeschnitten (`plugins_manifest.py:471-503`).

## Offene Lücken

1. Externe Referenz `advanced-delegation` (`hermes-official-plugins@a2cd37a6…`) nicht geklont (Netzwerk nur für den Hermes-Clone erlaubt): deren `plugin.yaml`-Keys, `dashboard/manifest.json`, `/api/plugins/advanced-delegation/presets` und `hermes delegation config` sind nur über den Katalogeintrag (`plugin-catalog/advanced-delegation.yaml`) belegt, nicht im Quelltext.
2. Keine Tag-Abfrage (kein `ls-remote`): exakte HEAD-Release-Version nur abgeleitet (post-v0.23.6); kein `install-stamp.json` im Checkout.
3. Symlink-Laden eines Projekt-Verzeichnisses unter `~/.hermes/plugins/<name>` ist aus Code (Discovery `is_dir()`, Loader `manifest.path`) inferiert, nicht ausgeführt/getestet; Project-Plugin-Verzeichnis (`./.hermes/plugins`) ist env-gated und dessen Dashboard-Backend wird bewusst nicht importiert — als Ablageort für die Plugin-Shell mit Dashboard-API nur eingeschränkt nutzbar.
4. `manifest_version: 2`-`api_version` wird geparst, aber ohne Compatibility-Gate (`plugins_manifest.py:163-202`).
5. `provides_middleware` fehlt in `_KNOWN_MANIFEST_FIELDS` (`plugins_manifest.py:33-41`), wird aber von `plugin_validate.py:539-541` gegen tatsächliche Middleware-Registrierungen geprüft (Unbekanntfeld-Warnung + Undeclared-Befund möglich).
6. Einführungsversionen der übrigen Seams (`register_skill`, `register_command`, `register_cli_command`, Dashboard-Mount) sind ohne Git-Historie/depth>1 nicht datierbar; nur `register_delegation_provider` ist über die Katalogbeschreibung auf `>=0.22.5` belegt.
