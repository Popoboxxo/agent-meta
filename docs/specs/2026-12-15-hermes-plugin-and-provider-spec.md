# Hermes-Plugin + Hermes-Provider-Target inkl. Fleet-Anbindung — Spec

> Status: APPROVED (2026-12-20) — Gate 1 geschlossen (User-Freigabe vom 2026-12-20, Spec wie vorgelegt); O19 (laufende-Hermes-Probe) lief am 2026-12-21 in Hermes 1.0.6 und ist mit `Status: TEILWEISE` / „W0b-Freigabe: ja" belegt (`docs/analysis/evidence/2026-12-15-hermes-runtime-probe.md`). W1 bleibt an den in O19 „Nicht geprüft"-Punkten blockiert.
> `spec-id: SPEC-hermes-plugin-provider`
> **Rev. 4 (2026-12-21, Review W0b):** vier Review-Blocker eingearbeitet — F1 Rollback-Ownership-Gate (nur ein Index mit `plugin.yaml`/`hermes-plugin-manifest.json` gibt `<plugin_dir>/agent-meta` frei; fremde `.agents/plugins`/`.opencode/plugins`-Bäume bleiben unangetastet), F2 `agents_dir` auf `.hermes/agents` (generischer Writer-Baum außerhalb des managed Plugin-Baums), F3 `context_file: null` rendert kein `None` mehr, F5 Symlink-Containment im Reconcile über `plugin_rel_path` (unaufgelöster Pfad). Betroffen: IC-1, IC-2-Datenfluss, AC-4, W0b-T1/W0b-T3.
> **Rev. 3 (2026-12-21):** O19-Evidenz eingearbeitet — Korrekturen K1–K10 (Versionsquelle, Install-Marker-Begriff, Symlink-Containment beidseitig, Dashboard-Fehlercodes/Auth-Semantik, Staleness als agent-meta-Pflicht, Projekt-Plugin-env-Gate, `plugin_dir` nur in `ai-providers.yaml`, Load-Deadline 10 s). Jede Änderung ist mit `[R-O19]` bzw. „O19 Kx" markiert; Runtime-Aussagen gelten für Hermes 1.0.6, nicht für den O11-Stand `@6cef38a0`.
> **Rev. 2 (2026-12-20):** Status `PROPOSED` → `APPROVED` nach User-Entscheidung 2026-12-20 (Freigabe wie vorgelegt); Inhalt sonst unverändert, O19 bleibt offenes Runtime-Gate.
> Datum: 2026-12-15 · Rev. 1 (Ersterstellung; alle Repo-Anker in dieser Session gegen den Arbeitsbaum gelesen, Anhang A; Hermes-Anker aus der Evidenz hermes-agent `@6cef38a0`).
> **Concept (Pflichtquelle):** `docs/concepts/2026-12-14-hermes-plugin-and-provider-concept.md` — Rev. 5 (2026-12-14), ergänzt um Rev. 6 (2026-12-15, O2/O13-Grenze), `Status: PROPOSED`, `concept-id: CONCEPT-hermes-plugin-provider`; Entscheidungen H1–H8, O1–O18, offenes O19, Risiken R1–R22.
> **Evidenz (Quelltext-Probe):** `docs/analysis/evidence/2026-12-14-hermes-source-probe.md` und `docs/analysis/evidence/2026-12-14-hermes-source-probe-logs/INDEX.md` — `NousResearch/hermes-agent` HEAD `6cef38a0` (post-v0.23.6); alle Hermes-`Datei:Zeile`-Angaben beziehen sich auf diesen Stand.
> **Issue-Bezug:** #800 (Hermes als Provider-Target, nicht umgesetzt), #527 (Hermes-Skill-Pack, Legacy-Export umgesetzt), #1535 (Antigravity-Plugin-Export-Muster), #820 (Domänen-Rollen, geliefert), #877 / #958 (abgelehnt als Vorprodukt, nur Manifest-Raum).
> **Classify:** **XL** — vier Provider-Registries/Schema-Einträge, neuer managed Plugin-Writer, Plugin-Shell mit quelltext-belegten Seams, eigener Install-Schritt, Feature-Exporte samt Test-/Pin-Rebaseline, Fleet-Absicherung und Doku/ADRs; grobe Schätzung 48–82 Dateien über W0a–W2 (±30 %, aus Concept §10).
> **Format-Vorbilder:** `docs/specs/2026-12-14-project-roles-958-spec.md`, `docs/specs/2026-12-13-domain-subfolders-820-spec.md`.
> **Belegstatus-Legende:** `[Q]` = **quelltext-belegt** (hermes-agent `@6cef38a0` laut Evidenz; statische Lektüre, kein laufender Hermes); `[R-O19]` = **runtime-ungeprüft** (Verhalten in laufender Hermes-Installation offen, O19); `[REPO]` = in dieser Session gegen den agent-meta-Arbeitsbaum gelesen; `O19 Kx` = Korrektur aus der Runtime-Probe in Hermes 1.0.6 (`docs/analysis/evidence/2026-12-15-hermes-runtime-probe.md`). Ein `[R-O19]`-Punkt, den O19 gemessen hat, bleibt als „gemessen in 1.0.6" markiert — **nicht** als generell „verifiziert"; die in O19 „Nicht geprüft"-Punkte bleiben ausdrücklich offen.
> **Diese Spec enthält keinen Produktivcode** — nur Verträge, Signaturen, Datenformen, Dateilisten, ACs.

## 1. Problem / Ziel / Nicht-Ziele

### 1.1 Problem

Hermes ist heute ausschließlich über den Offline-Export `scripts/hermes_export.py` erreichbar (`scripts/hermes_export.py:1-13`, `[REPO]`). Der Export ist additiv-only, kennt nur neutrale Standalone-Personas und keine Rules, Hooks, Commands, MCP-Config oder Projekt-Config (`scripts/lib/standalone.py:85-120`, `:134-159`, `[REPO]`; Concept §1). Hermes fehlt in `config/ai-providers.yaml` und den drei PAL-Dateien (`config/provider-capabilities.yaml`, `config/provider-bootstrap.yaml`, `config/delegation-syntax.yaml`); die Provider-Validierung ist fail-closed (`scripts/lib/config.py:1479-1509`, `[REPO]`), der Drei-Datei-Invariant verlangt für jeden registrierten Provider alle drei PAL-Dateien (`tests/test_provider_three_file_invariant.py:37-41`, `[REPO]`). Ein Hermes-Plugin existiert im Repo nicht (Concept §2).

Zusätzlich sind die Hermes-Seams nur **quelltext-belegt** (`[Q]`), nicht in einer laufenden Hermes-Installation gemessen: `register(ctx)` (`hermes_cli/plugins_loader.py:743-748`), `register_skill` (`hermes_cli/plugins_content.py:32-67`), `register_delegation_provider` (`hermes_cli/plugins_context.py:974-975`, `hermes_cli/plugins_registrars.py:87-92`), `register_command`/`register_cli_command` (`hermes_cli/plugins_context.py:543-570` / `:529-541`), Dashboard-Mount `/api/plugins/<name>/` (`hermes_cli/web_server_dashboard.py:1305-1326,1483-1486`), `requires_hermes`-Gate mit **Fail-open** bei unbekannter/unparsebarer Version (`hermes_cli/plugins_manifest.py:489-513`, `hermes_cli/plugins_cmd_catalog.py:335-355`), Installationsziel `$HERMES_HOME/plugins/<name>` (`hermes_cli/plugins_cmd.py:283-285`), Loader via `spec_from_file_location(manifest.path)` (`hermes_cli/plugins_loader.py:943-975`) und Symlink-Slot-Ablehnung des Installers (`hermes_cli/plugins_cmd_install.py:548-555`) — Belege: `docs/analysis/evidence/2026-12-14-hermes-source-probe.md:18-28`, `docs/analysis/evidence/2026-12-14-hermes-source-probe-logs/INDEX.md:32-149`. Ein Prompt-ähnlicher Inhalt in externen Quellen wurde nicht gefunden; die Evidenz ist als DATEN behandelt.

**O19-Nachtrag (2026-12-21, Hermes 1.0.6, `bfc3c81c`):** Die genannten Seams, das Install-/Copy-/Trust-Verhalten, der Fail-open-`requires_hermes`-Pfad und die eigene Fail-loud-Schranke sind in einer laufenden Installation **gemessen**; drei Punkte weichen ab (K3, K4, K5) bzw. werden präzisiert (K1, K2, K6–K8). Zwei Kernaussagen dieser Spec gelten deshalb **nur eingeschränkt**: „Hermes lehnt Symlinks ab" gilt nur für `hermes plugins install`, **nicht** für den Loader (der folgt Symlinks), und Hermes erkennt **keine** Staleness zwischen Projekt-Plugin und Profilkopie. Beides ist unten in IC-4/IC-11/IC-13 korrigiert; W1 bleibt an den „Nicht geprüft"-Punkten von O19 blockiert (Gateway-Load, echter Dashboard-Port/Cookie-Origin, `isolation: host`, Katalog-Install).

### 1.2 Ziel

1. **Opt-in-Provider-Target Hermes (W0b):** Eintrag `Hermes` in `config/ai-providers.yaml` und den drei PAL-Dateien plus Schema-Enum; alle Feinschalter sind strikt bool, Default `false` (`provider_capability_flag_enabled`, `scripts/lib/providers.py:908-916`, `[REPO]`). Ohne Opt-in entsteht keine neue Datei und die Ausgabe bleibt byte-identisch.
2. **Managed Plugin-Verzeichnis im Projekt (W0b):** Projektlokaler `plugin_dir` (Koordinate `.hermes/plugins`, O18) mit Plugin-Shell (`plugin.yaml`, `__init__.py`), versioniertem JSON-Manifest, Rollen-Skills, Routen-Metadaten und optionalen Feature-Exporten; Reconciliation nach dem Antigravity-Muster (`.agent-meta-managed`, Prune, Rollback, `safe_path`/`write_atomic`, Dry-Run; `scripts/lib/plugin_export.py:404-565`, `[REPO]`).
3. **Getrennter Install-Schritt ins Profil:** Copy des geprüften Projekt-Plugin-Stands nach `$HERMES_HOME/plugins/agent-meta`; **der Sync schreibt nie nach `~/.hermes`** (O2-Grenze, Entscheidung 2026-12-15). Staleness über Manifest-`version` + `content-hash` ist sichtbar.
4. **Dünnes Plugin, das nur registriert:** `register(ctx)` liest ausschließlich das generierte JSON-Manifest und registriert quelltext-belegte Seams (Rollen-Skills, Delegation-Routen; Commands 1:1 in W1). Kein Rendern, kein Template-Zugriff, kein YAML-Parser in der Hermes-Runtime.
5. **Fail-loud-Schranke:** `requires_hermes: ">=0.23.6"` im `plugin.yaml` **plus** eigene Versions- und Seam-Prüfung in `register(ctx)`, weil das Hermes-Gate fail-open ist (`[Q]`; O9/O17/R22).
6. **Delegation-Routing mit `model_range`:** Routen aus dem Manifest tragen abstrakte Tiers, die mit der bestehenden `model_range`-Tier-Klemme (ADR 0010 P1–P5, H7) geklemmt werden; keine Modell-IDs.
7. **Fleet ohne zweiten Sprecher:** Hermes erscheint in `fleet-status-v1.providers` nur im enrolled Projekt-Checkout über den bestehenden Admin-Server-Client; `put-config` berührt `plugins`/Hermes nicht (`REMOTE_NEVER_WRITABLE`, `scripts/lib/fleet_client.py:67,74-82`, `[REPO]`); keine Secrets.
8. **Gestufte Feature-Breite (O3/O12):** Rules, Hooks, MCP-Config und Projekt-Config sind **W0b**-Datenexporte; Commands 1:1 und Dashboard-API read-only sind **W1**.

### 1.3 Nicht-Ziele

- **Kein Sync-Schreiben ins Hermes-Profil:** Der managed Writer besitzt ausschließlich den Projekt-`plugin_dir`; `$HERMES_HOME`/`~/.hermes` wird nie vom Sync oder einem Sync-Hook beschrieben. Nur der separate Install-Befehl (IC-4) kopiert ins Profil (O2, Entscheidung 2026-12-15).
- **Kein Generator im Plugin:** kein Template-Rendering, keine Config-Auswertung, kein Aufruf von `sync.py` zur Laufzeit.
- **Keine Secrets, keine Modell-IDs:** keine Tokens/API-Keys/URLs in Manifest, Skills, Fleet-Payloads oder Logs; nur abstrakte Tiers/Routennamen/Beschreibungen. Fleet-Token bleibt env/token-file.
- **Keine Laufzeit-Probe auf diesem Host:** O19 wurde auf einem separaten Hermes-Host (Hermes 1.0.6, Docker) ausgeführt und ist als `TEILWEISE` belegt (`docs/analysis/evidence/2026-12-15-hermes-runtime-probe.md`); auf dem agent-meta-Host bleibt Hermes weiterhin nicht installiert. W1 bleibt bis zu den offenen O19-Punkten gesperrt.
- **Keine erfundenen Hermes-APIs:** ausschließlich die in der Evidenz belegten Seams/Keys; alles Nicht-Belegte ist `[R-O19]` markiert oder nicht Vertrag.
- **Kein Hermes-only-Fleet, kein zweiter Netzwerk-Client:** C2 (Plugin spricht selbst) und C3 (Datei-Brücke) sind out of MVP (O7/O15).
- **Keine Umsetzung von #877/#958**, keine Familien-/Projektrollen-Inhalte; nur versionierter Format-Raum.
- **Kein neuer Top-Level-Key in `.meta-config/project.yaml`** im MVP; Opt-in über bestehende `ai-providers`-Auswahl und Framework-Flags.
- **Keine Snippets, External Skills, Runtime-Gate-/Capability-abgeleitete Render-Features, Auto-Commit- oder Memory-Exporte** für Hermes (Concept §4 Matrix; `scripts/lib/sync_pipeline.py:1966-1971`, `[REPO]`).
- **Kein `hermes_export.py`-Bruch:** Legacy-CLI, Layout und `manifest.yaml` (`hermes-skillpack` `0.1.0`) bleiben unverändert (`scripts/hermes_export.py:124-133`, `[REPO]`; O4).
- **Keine Änderung der `standalone.py`-Neutralisierung:** getrennter Plugin-Render-Kontext; Standalone-Goldens bleiben byte-identisch (R1).
- **Keine Config-Schreibzugriffe durch agent-meta:** Hermes-Config-Writer sind Konsumentenseite; belegte Writer sind `atomic_config_write`/`save_config`/`ConfigStore.set_key` (`[Q]`), nicht Teil dieses Slices.

## 2. Interface Contracts

Jeder IC nennt Datei/Symbol bzw. Datenkontrakt, Signatur/Form und Fehlerpfade. Arbeitsnamen der neuen Module sind innerhalb dieser Spec konsistent; `[Q]`/`[R-O19]`/`[REPO]` markieren den Belegstatus.

### IC-1 — Provider-PAL-Contract (vier Dateien + Schema-Enum)

- **Dateien:** `config/ai-providers.yaml` (`providers.Hermes`), `config/provider-capabilities.yaml` (`capabilities.Hermes`), `config/provider-bootstrap.yaml` (`bootstrap.Hermes`), `config/delegation-syntax.yaml` (`delegation_syntax.Hermes`); Schema-Enum über `scripts/lib/schema.py::update_providers_enum` (`scripts/lib/schema.py:124,154`, `[REPO]`).
- **Kontrakt `providers.Hermes` in `ai-providers.yaml` (`scripts/lib/ai-providers`-Struktur):**
  - `agents_dir: .hermes/agents` (generische Writer-Koordinate **außerhalb** des managed Plugin-Baums; Review W0b F2), `agent_ext: ".md"`, `surface-version: "v1"`, `agent-discovery: false`, `model-format: "{model}"`, `agent-transform` mit `tools-format` aus vorhandenem Enum, `tool-name-map: {}`, `reject-fields: []`.
    `<plugin_dir>/agent-meta` gehört ausschließlich `sync_hermes_plugin()`; die generischen Writer (`sync_agents_for_provider`, `routing-details.md`, `pipeline-details/`) schreiben bewusst nach `.hermes/` (Geschwister von `agents_dir`), damit auch bei **allen** Plugin-Flags `false` keine unmanaged Datei im Plugin-Baum entsteht. Die Rollen-Skills des Plugins liegen weiterhin unter `<plugin_dir>/agent-meta/roles/agent-meta-<role>/SKILL.md` (IC-6).
    Rollback-Grenze (Review W0b F1): der „leftover"-Rollback läuft nur, wenn der `.agent-meta-managed`-Index ein Hermes-exklusives Artefakt (`plugin.yaml` oder `hermes-plugin-manifest.json`) listet — fremde `agent-meta`-Plugin-Verzeichnisse anderer Writer (`.agents/plugins`, `.opencode/plugins`) bleiben unangetastet.
  - `plugin_dir: .hermes/plugins` (O18), `has_rules: false`, `has_hooks: false`, `has_commands: false`, `has_settings: false`, `capabilities: []`.
  - **`plugin_dir` lebt ausschließlich hier (O19 K7).** Ein `plugin_dir`-Key in `plugin.yaml` ist **kein** Hermes-Manifest-Key: Hermes warnt „unknown manifest field(s) ignored: plugin_dir …" und lädt weiter (`plugins_manifest.py:194-199`, gemessen in 1.0.6). Der generierte `plugin.yaml` enthält deshalb nur `name`, `version`, `description`, `manifest_version`, `requires_hermes`; ein Test pinnt das.
  - Q29-Pflichtkeys: `rules_read_channels: []`, `roster_in_harness: false`, `surface_verified_state: {agents: UNVERIFIED, commands: UNVERIFIED, skills: UNVERIFIED, rules: UNVERIFIED, settings: UNVERIFIED, mcp: UNVERIFIED, workspace_agents_autoload: UNVERIFIED, context_file: UNVERIFIED}`; keine Modell-IDs.
- **Kontrakt `capabilities.Hermes` in `provider-capabilities.yaml` (Werte aus Concept §6a):**
  - Provider-weit: `skills: false`, `artifact-validation: true`, `artifact-validation-reason: null`, `mcp-remote-transport: "url"`, `subagent_dispatch: false`, `parallel_execution: false`, `file_based_agents: false`, `text_mentions: false`, `hooks: false`, `commands: false`, `runtime_gate: advisory`, `supports-permission-deny: false`, `route_intent_tool: false`, `ask_user_tool: false`, `subagent-shell: false`, `subagent-shell-verified-state: UNVERIFIED`, `worker_control_tools: []`, `fanout_mechanism: sequential-fallback`, `barrier_collect: false`, `structured_handoff: false`, `handoff_format: "json"`.
  - Strukturen: `runtime_model_override: {supported: false, verified_state: UNVERIFIED, tool_param: null, value_kind: null, token_map: {}, probe_ref: null}`, `topology_support: {primary: false, subagent: false, hybrid: false}`, `topology_degrade: {primary: subagent, subagent: sequential-text, hybrid: subagent}`, `orchestrator_instances: {multiple: false, reason: "parallel_execution: false"}`, `topology_verified_state: {primary: UNVERIFIED, subagent: UNVERIFIED, hybrid: UNVERIFIED, multiple: UNVERIFIED}`.
  - IC-09-Pflichtkeys: `context_hard_cap_bytes: null`, `context_soft_cap_bytes: null`, `context_soft_cap_chars: null`, `context_soft_cap_lines: null`, `roster_in_harness: false`, `agents_md_visible_to_subagents: false`, `rules_read_channels: []`, `skills_discovery_dirs: [".hermes/plugins/agent-meta/roles"]`, `main_agent_selectable: false`, `agents_md_precedence: concatenate`, `required_depth: 2`, `rules_required_suffix: null`, `subagent_allowlist_required: false`, `read_only_enforcement: none`, `strips_html_comments: false`, `legacy_artifacts: []`, `agent_config_format: markdown`, `surface_verified_state.<alle> = UNVERIFIED`.
  - Opt-in-Flags (jeweils strikt bool, Default `false`): `hermes-plugin-export` (Master), `hermes-plugin-skills`, `hermes-plugin-routes`, in W0b zusätzlich `hermes-plugin-rules`, `hermes-plugin-hooks`, `hermes-plugin-mcp`, `hermes-plugin-project-config`, in W1 `hermes-plugin-commands`. Alle in §6a gelisteten Mechanics-/Opt-in-Flags der Bestandstests stehen explizit auf `false`.
- **Kontrakt `bootstrap.Hermes`:** `mechanism: "file-based"`, `action: "none"`, `marker_id: "Hermes"`, `context_file: null`, `instructions_mode: "static"`, `description`: Registrierung über Plugin-Laden/`register(ctx)` (`[Q]`, Runtime `[R-O19]`), kein Session-Bootstrap-Generator.
- **Kontrakt `delegation_syntax.Hermes`:** vollständige `pipeline_notation` (`task_fmt`, `mention_fmt`, `loop_start`, `loop_item`, `parallel_start`, `parallel_item`, `fanout_start`, `fanout_item`, `conditional_start`, `conditional_item`, `sequential_start`, `sequential_item`), `delegate`, `fanout`, `parallel_group`, `fallback`, `dispatch_reject_call`, `route_source_phrase`, `progress_report_baseline`, `bootstrap: "file-based"`, `tool_preamble: "false"`, `auto_parallel: false`, `parallel_pattern`, `handoff`; wegen `parallel_execution: false`/`fanout_mechanism: sequential-fallback` tragen `parallel_start`/`fanout_start`/`fanout` **sequentielle** Formulierungen (`config/delegation-syntax.yaml:9-15`, `[REPO]`); keine Modell-IDs.
- **Fehlerpfade:** fehlt `Hermes` in einer der drei PAL-Dateien oder in `ai-providers.yaml` ⇒ `tests/test_provider_three_file_invariant.py` (AC-15/24/25, `[REPO]`) schlägt fehl; unbekannter Provider in `.meta-config/project.yaml` ⇒ fail-closed `_validate_providers` (`scripts/lib/config.py:1479-1509`, `[REPO]`); Flag-Wert nicht bool ⇒ `provider_capability_flag_enabled` liefert `false` (fail-safe), Flag-Typ-Test schlägt fehl; `true`+`UNVERIFIED` in Topologie-Strukturen ⇒ Invarianten-Test rot (`tests/test_topology_capability_invariant.py:89-114`, `[REPO]`).
- **Belegt:** Registry/PAL-Strukturen `[REPO]`; Hermes-Verhalten der PAL-Felder `[R-O19]`.

### IC-2 — Plugin-Koordinate, Verzeichnisstruktur und Managed Writer

- **Dateien:** `scripts/lib/hermes_plugin.py` **neu**; Hookpoints `scripts/lib/sync_pipeline.py:1972-1980` (nach `sync_plugin_export`) und `scripts/lib/cli_commands.py:472-478` (Test-Repo-Pfad) `[REPO]`.
- **Konstanten/Typen:**
  ```python
  HERMES_PLUGIN_NAME = "agent-meta"          # fest (stabile Registry-Koordinate)
  CAPABILITY_EXPORT = "hermes-plugin-export"
  CAPABILITY_SKILLS = "hermes-plugin-skills"
  CAPABILITY_ROUTES = "hermes-plugin-routes"
  CAPABILITY_RULES = "hermes-plugin-rules"
  CAPABILITY_HOOKS = "hermes-plugin-hooks"
  CAPABILITY_MCP = "hermes-plugin-mcp"
  CAPABILITY_PROJECT_CONFIG = "hermes-plugin-project-config"
  CAPABILITY_COMMANDS = "hermes-plugin-commands"          # W1
  CAPABILITY_DASHBOARD = "hermes-plugin-dashboard"        # W1
  PLUGIN_MANIFEST_NAME = "hermes-plugin-manifest.json"
  MANAGED_INDEX_NAME = ".agent-meta-managed"

  @dataclass(frozen=True)
  class HermesRoute:
      role: str
      tier: str                 # abstrakter Tier, nie Modell-ID; model_range-geklemmt (H7)
      description: str
      keywords: tuple[str, ...]
  ```
- **Signaturen:**
  ```python
  def desired_hermes_plugin_files(
      project_root: Path, config: dict, provider_config: dict, capabilities: dict | None,
      *, agent_meta_root: Path, active_set: ActiveSet, log: SyncLog | None = None,
  ) -> dict[str, bytes]: ...

  def sync_hermes_plugin(
      project_root: Path, config: dict, provider_config: dict, capabilities: dict | None,
      log: SyncLog, dry_run: bool, *, agent_meta_root: Path, active_set: ActiveSet,
  ) -> None: ...
  ```
- **Verzeichnisstruktur** (unter `<project_root>/<plugin_dir>/agent-meta/`):
  - `plugin.yaml` (Hermes-Plugin-Shell; IC-14), `__init__.py` (Plugin-Shell `register(ctx)`; IC-11), `hermes-plugin-manifest.json` (IC-3), `.agent-meta-managed` (Index).
  - `roles/agent-meta-<role>/SKILL.md` und `roles/agent-meta-<role>/references/persona.md` (IC-6).
  - Optional bei Feature-Flags: `references/rules/…` (IC-7), `references/hooks/…` (IC-7), `references/mcp.json` (IC-7), `references/project-config.json` (IC-7), W1: `commands/…`, `dashboard/manifest.json`, `dashboard/api.py`.
- **Kontrakt (Muster `scripts/lib/plugin_export.py:404-565`, `[REPO]`):**
  1. Master-Flag aus: `desired` = `{}`; der Writer entfernt ausschließlich die im `.agent-meta-managed`-Index seines Plugin-Roots gelisteten Dateien, pruned leere Verzeichnisse bis `<plugin_dir>/agent-meta` (nie `plugin_dir` oder oberhalb), entfernt den Index; Rollback ist vollständig; der Default-Lauf erzeugt kein Verzeichnis (AC-1, AC-4).
  2. Flag an: atomare Writes via `write_atomic` (`scripts/lib/io.py:468`), Pfadauflösung via `safe_path` (`scripts/lib/io.py:824`); unveränderte Dateien via `is_unchanged` (`scripts/lib/io.py:585`); Projekt-eigene Dateien (nicht im Index) werden nie überschrieben und mit Warnung gemeldet; `dry_run=True` schreibt/löscht nichts.
  3. Alle Pfade und Index-Einträge müssen unter `plugin_dir/agent-meta` bleiben; Einträge mit Escape werden übersprungen und gewarnt.
  4. Component-Flags ohne Master-Flag warnen (inert), wie `_warn_inert_component_flags` (`scripts/lib/plugin_export.py:390-401`, `[REPO]`).
  5. Der Writer ruft weder Hermes-APIs auf noch schreibt er außerhalb `project_root`; `$HERMES_HOME`/`~/.hermes` sind kein Ziel (IC-4, AC-13).
  6. **Projekt-Plugins sind doppelt env-gated (O19 K6, gemessen in 1.0.6):** `cwd/.hermes/plugins` wird nur gescannt, wenn `HERMES_ENABLE_PROJECT_PLUGINS=1` gesetzt ist (`plugins_discovery.py:198-215`), **und** das Projekt-Plugin braucht einen eigenen `plugins.enabled`-Eintrag (getrennt vom Home-Plugin, `source=project`, Präzedenz project > user > bundled). Ohne Master-Flag bleibt der Scan aus (Log „Project plugins disabled …"). Die Doku (`docs/howto/hermes-plugin.md`) nennt beide Bedingungen; Hermes' Projekt-Dashboard-API wird nie importiert (IC-9).
- **Fehlerpfade:** `plugin_dir` fehlt/ungültig/escaped ⇒ Warnung, kein Schreiben (`plugin_export.py:537-545`-Muster); Schreibfehler pro Datei ⇒ Warnung, Fortsetzen ohne Gesamtabbruch (`plugin_export.py:489-494`-Muster); widersprüchliche `active_set`-Rolle ⇒ Fehler in IC-12.
- **Belegt:** Writer-Muster `[REPO]`; Hermes-Plugin-Verzeichnis/Laden `[Q]` (`$HERMES_HOME/plugins/<name>`, Loader via `__init__.py`), Runtime `[R-O19]`.

### IC-3 — Plugin-Manifest JSON (Datenvertrag)

- **Datei:** `<plugin_dir>/agent-meta/hermes-plugin-manifest.json` (UTF-8, JSON, stdlib-JSON; **kein YAML in der Hermes-Runtime**; Legacy `manifest.yaml` bleibt YAML nur für `hermes_export.py`, O16/O4).
- **Schema (geschlossene Pflichtfelder; additive Minor-Felder nur bei gleicher `format-version`-Major-Version erlaubt):**
  ```json
  {
    "format": "agent-meta-hermes-plugin",
    "format-version": "1.0.0",
    "name": "agent-meta",
    "version": "<agent-meta-Version des erzeugenden Syncs>",
    "agent-meta-version": "<dito>",
    "requires_hermes": ">=0.23.6",
    "content-hash": "sha256:<hex>",
    "files": [{"path": "plugin.yaml", "sha256": "<hex>", "bytes": 123}],
    "skills": [{"name": "agent-meta-<role>", "role": "<role>", "path": "roles/agent-meta-<role>/SKILL.md", "description": "..."}],
    "routes": [{"role": "<role>", "tier": "<nano|fast|balanced|powerful|max>", "description": "...", "keywords": ["..."]}],
    "commands": [],
    "flags": {"skills": true, "routes": true, "rules": false, "hooks": false, "mcp": false, "project-config": false, "commands": false},
    "rules": [],
    "hooks": [],
    "mcp": [],
    "project-config": null
  }
  ```
- **Kontrakt:**
  - `files[]` listet **alle** ausgelieferten Plugin-Dateien außer dem Manifest selbst (`plugin.yaml`, `__init__.py`, Rollen-Skills, Feature-Referenzen, W1 Dashboard-/Command-Dateien), sortiert nach `path`, jeweils mit `sha256` und `bytes`. Pfade sind POSIX-relativ, ohne `..`, ohne führenden `/`, ohne Backslash/NUL.
  - `content-hash` = `"sha256:" + sha256(canonical_json(manifest ohne "content-hash"))` mit `json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")`. Kein Zeitstempel (`generated-at` entfällt bewusst, damit zwei Sync-Läufe byte-identisch bleiben — Abweichung von der Concept-Skizze §6b, Anhang B).
  - `version` = `read_version(agent_meta_root)` (Muster `plugin_export.py:104-117`, `[REPO]`); `flags` bildet die tatsächlich aktiven Hermes-Flags ab (Master-Flag an, Komponente an/aus).
  - `routes` enthält je aktiver Rolle genau einen abstrakten Tier (IC-5); W1 füllt `commands`; `rules`/`hooks`/`mcp`/`project-config` sind in W0b nur bei jeweiligem Flag befüllt, sonst leer/`null`.
  - Das Manifest ist die **einzige** Datenquelle des Plugins; das Plugin liest keine Templates/Configs und ruft kein `sync.py`.
- **Fehlerpfade:** fehlendes Manifest ⇒ IC-11-Fail-closed (keine Registrierung); unbekanntes `format` oder inkompatible `format-version` (Major ≠ 1) ⇒ Fail-closed; Hash-/Datei-Abweichung ⇒ Fail-closed; unbekannte Pfade/Traversal ⇒ IC-13; doppelte `path`/`name`-Einträge ⇒ Manifest ungültig.
- **Belegt:** `format`/`files`/`routes` sind agent-meta-eigener Vertrag; Konsum durch Hermes-Loader `[Q]`, Runtime `[R-O19]`.

### IC-4 — Separater Install-Schritt ins Hermes-Profil (`$HERMES_HOME/plugins/agent-meta`)

- **Dateien:** `scripts/hermes_plugin_install.py` **neu** (CLI, Muster `scripts/hermes_export.py:688-747` `[REPO]`), `scripts/lib/hermes_plugin_install.py` **neu** (Bibliothek).
- **CLI-Konvention:** kein Flag auf `scripts/sync.py` — der Install-Schritt ist ein eigener Befehl, damit die O2-Grenze (Sync schreibt nicht nach `~/.hermes`) strukturell und per Test prüfbar bleibt; die übrigen Sync-Flags in `scripts/sync.py:873-877` bleiben unberührt.
  ```text
  python3 scripts/hermes_plugin_install.py \
      --config .meta-config/project.yaml \
      [--hermes-home DIR] [--dry-run] [--force] [--json]
  ```
- **Signaturen:**
  ```python
  @dataclass(frozen=True)
  class HermesInstallRef:
      project_root: Path
      plugin_root: Path       # project_root/plugin_dir/agent-meta
      hermes_home: Path
      target: Path            # hermes_home/plugins/agent-meta
      manifest_path: Path     # plugin_root/hermes-plugin-manifest.json

  @dataclass(frozen=True)
  class InstallResult:
      status: str             # "installed" | "updated" | "unchanged" | "would-install" | "would-update"
      content_hash: str
      copied: tuple[str, ...]
      removed: tuple[str, ...]
      message: str

  def install_hermes_plugin(ref: HermesInstallRef, *, dry_run: bool = False,
                            force: bool = False, log: SyncLog | None = None) -> InstallResult: ...
  ```
- **Kontrakt:**
  1. **Quelle:** `<project_root>/<plugin_dir>/agent-meta` (Plugin-Root aus `providers.Hermes.plugin_dir` + `HERMES_PLUGIN_NAME`), Manifest muss existieren und `format`, `format-version`, `name == "agent-meta"`, `requires_hermes == ">=0.23.6"`, `files[]`-Hashes und `content-hash` gültig haben (Validierung über IC-13/IC-14-Logik; kein Rendern).
  2. **Ziel:** `--hermes-home` > `$HERMES_HOME` (env) > `$HOME/.hermes` (Default-Home laut Evidenz `[Q]`); Zielplugin `$HERMES_HOME/plugins/agent-meta` (`hermes_cli/plugins_cmd.py:283-285`, `[Q]`). Das Zielverzeichnis wird nur vom Install-Befehl geschrieben, nie vom Sync.
  3. **Kopie:** nur die in `files[]` gelisteten Dateien plus das Manifest; jede Datei wird nach dem Kopieren gegen `sha256` geprüft. Zusätzlich wird `<target>/.agent-meta-install.json` mit `{plugin, format-version, version, content-hash}` geschrieben (kein Zeitstempel, deterministisch; dient als Install-/Herkunftsmarker). Keine Symlinks werden kopiert oder gefolgt.
     - **Marker-Begriff (O19 K2, gemessen in 1.0.6):** `.agent-meta-install.json` ist **ausschließlich ein agent-meta-Marker**. Hermes schreibt eigene Metadaten nach `$HERMES_HOME/plugins/.install-metadata.json` (`{<plugin>: {pinned, revision, source}}`, `plugins_cmd_git.py:35`); `grep` nach `agent-meta-install` in `/opt/hermes` findet 0 Treffer. Hermes-`install-metadata` (Source/Revision/Pin) ist **keine** Staleness-/Provenienzquelle für agent-meta.
  4. **Idempotenz/Staleness:** existiert `target` mit passendem Install-Marker und identischem `content-hash` und allen Dateien ⇒ Status `unchanged`, keine Schreiboperation; weicht der Marker-Hash ab ⇒ `updated` (Dateien der alten `files[]`-Menge, die nicht mehr enthalten sind, werden entfernt, danach neue geschrieben); Ziel fehlt ⇒ `installed`. `--dry-run` meldet `would-install`/`would-update`, ohne zu schreiben/zu löschen. Staleness ist **kein** Hermes-Feature (O19 K5): Hermes lädt eine veraltete Profilkopie klaglos, deshalb ist der Marker-/Hash-Abgleich Pflichtteil von Install **und** Plugin-Guard (IC-11 Nr. 3).
  5. **Fremdschutz:** existiert `target` ohne gültigen `.agent-meta-install.json`-Marker (fremdes Plugin/Handinstallation) oder mit anderem `plugin`-Namen ⇒ Abbruch rc 1, **kein Überschreiben**; nur explizites `--force` erlaubt die Übernahme (mit Warnung). Existiert `target` als Symlink oder enthält Symlinks im Zielpfad ⇒ Abbruch rc 1, auch mit `--force`.
     - **Symlink-Containment beidseitig (O19 K3, gemessen in 1.0.6):** Der Hermes-**Installer** lehnt einen Symlink-Slot ab (exit 1, `plugins_cmd_install.py:547-555`), der Hermes-**Loader** folgt einem manuell gesetzten Symlink-Slot jedoch (`plugins_discovery.py:160` `child.is_dir()`; Beleg `loader-symlink-slot.json`). „Hermes lehnt Symlinks ab" gilt also nur für `hermes plugins install`. Deshalb prüft agent-meta selbst: **jede** Komponente des Zielpfads (inkl. `$HERMES_HOME` und seiner Eltern) ist link-frei, kein `files[]`-Pfad folgt einem Link, und die Prüfung läuft auf dem *unaufgelösten* Pfad (`realpath`-Containment), weil `Path.resolve()` einen Link vor jeder `is_symlink()`-Prüfung kollabiert.
  6. **Trust-Hinweis:** CLI gibt auf stderr einen sichtbaren Hinweis aus: projektlokales Plugin ist untrusted, Herkunft über Managed-Index/Hash, Trust/Enable/Consent bleibt ein expliziter Hermes-/Nutzer-Schritt; der Install-Befehl vertraut nichts automatisch an und schreibt keine Hermes-Config.
  7. **Kein Sync-Schreiben:** `scripts/sync.py`, `scripts/lib/sync_pipeline.py`, `scripts/lib/hermes_plugin.py` importieren `hermes_plugin_install` nicht und schreiben nie nach `$HERMES_HOME`; `--check` des Syncs prüft nur den Projekt-`plugin_dir`.
- **Fehlerpfade (jeweils rc 1 + klare, redigierte Meldung):** Projekt-Config fehlt/unlesbar; `plugin_dir` fehlt/escaped; Master-Flag aus oder kein Manifest im Projekt; Manifest ungültig/Hash mismatch; `hermes_home` fehlt; `target` ist Symlink; fremder Plugin-Ordner ohne `--force`; Datei-Hash nach Kopie mismatch (Rollback: Ziel bleibt unverändert oder wird auf den vorherigen Stand zurückgesetzt); I/O-Fehler.
- **Belegt:** Zielpfad/Laden/Symlink-Verhalten `[Q]`; Default-Home `[Q]`; CLI-Muster `[REPO]`; Copy-/Trust-/Opt-in- und Symlink-Verhalten in 1.0.6 **gemessen** (O19 P1a–P1e, P7a/P7b); das Laden im laufenden Gateway-Prozess bleibt `[R-O19]` (O19 „Nicht geprüft").

### IC-5 — Delegation-Routen aus dem Manifest inkl. `model_range`-Klemme

- **Dateien:** Manifest-Feld `routes` (IC-3) + Plugin-Shell `register(ctx)` (IC-11) + Routenauflösung im Writer (`scripts/lib/hermes_plugin.py`, nutzt `scripts/lib/model_resolution.py` `[REPO]`).
- **Quelltext-belegt (`[Q]`):** `DelegationProvider`-ABC mit `@abc.abstractmethod route_task(task, config) -> dict`, `ROUTE_KEYS`, `DelegationRouteError` (`agent/delegation_provider.py:45-125`); `register_delegation_provider(self, provider)` (`hermes_cli/plugins_context.py:974-975`; Registry `agent.delegation_registry`, Normalisierung `lower`, `provider.name` gematcht gegen `delegation.backend` `hermes_cli/plugins_registrars.py:87-92`); Core `agent.delegation_registry` fail-closed (`agent/delegation_registry.py:110-148`). Externe `advanced-delegation`-Implementierung (`model_map`/`profile_routes`) ist **nicht** geklont (`[R-O19]`).
- **Contract Writer (Routenableitung):**
  ```python
  def resolve_hermes_route_tier(
      role: str, config: dict, agent_meta_root: Path, log: SyncLog | None = None,
  ) -> str:
      """Abstrakter Tier für role; wendet die bestehende model_range-Klemme
      (ADR 0010 P1–P5) an (scripts/lib/model_resolution.py:517-532,584-623 [REPO]).
      Kein Modell-ID-Wert; unbekannt/leer ⇒ Fehler (SyncError)."""
  ```
  - Basis: Rollen-Tier aus `role-defaults`/Export-Tier (abstraktes Vokabular `nano|fast|balanced|powerful|max`, `scripts/hermes_export.py:130-133`, `[REPO]`);
  - `model_range`-Klemme für aktive Rolle mit ihrer `size_class`, Preset-Normalisierung nach innen; explizite `tier-overrides`/`model-overrides` und `ignore-tiers: true` gewinnen (ADR 0010 P5, `docs/adr/0010-model-range-tier-clamp.md:29-58`, `[REPO]`);
  - je Rolle genau ein Tier im Manifest v1 (Ein-Tier-pro-Rolle-Grenze, R20; `tiers_by_size` W2).
- **Contract Plugin-Seite:**
  - `AgentMetaDelegationProvider(DelegationProvider)` (Klassenname provisionisch) mit `name = "agent-meta"`; `route_task(task, config)` liest ausschließlich das geprüfte Manifest (keine Dateisystem-Suche außerhalb des Plugin-Roots) und liefert die Route für die angefragte Rolle.
  - Route-Guard: unbekannte Rolle/Route oder fehlendes Manifest ⇒ `DelegationRouteError` (quelltext-belegter Exception-Typ) bzw. lauter Fehler; keine stille Fallback-Route auf eine andere Rolle. Fehlt `agent_role` ganz, antwortet der Provider mit der Default-Route `dict(config)` (auf `ROUTE_KEYS` gefiltert) wie Hermes' Default-Backend (ADR 0019 D5).
  - Rollenwahl: Provider deklariert den nicht-reservierten Parameter `agent_role` (Enum der aktiven Rollen) über `task_parameters()` und ergänzt `description()`; `route_task` liest `agent_role` aus dem Hermes-Payload (`goal`, `context`, `index`, deklarierte Parameter) und antwortet ausschließlich mit einer Teilmenge von `ROUTE_KEYS`: `label` (Rolle), `instructions` (exportierte Rollen-Persona, sofern Skills aktiv) und optional `toolsets`. Der abstrakte Tier wird über `delegation.backends.agent-meta.tiers.<tier>` auf eine `model`- oder `profile`-Route abgebildet; ohne Mapping bleibt die Default-Route des `delegation`-Abschnitts. Im Manifest und in den Skills stehen **keine Modell-IDs, keine Keys, keine URLs**; Modell-IDs bleiben reine Laufzeit-/Profil-Konfiguration (ADR 0019 D6, O5). Wie Hermes die `route_task`-Rückgabe in `ROUTE_KEYS` interpretiert, ist `[R-O19]` (O19 bestätigt das Mapping).
- **Fehlerpfade:** fehlendes `agent_role` ⇒ Default-Route (`dict(config)`, gefiltert auf `ROUTE_KEYS`); explizit genannte unbekannte Rolle ⇒ `DelegationRouteError`; Rolle ohne Tier ⇒ Sync-Fehler (kein Default); Manifest-Route mit unbekanntem Tier oder Modell-ID-Muster (`^[a-z]+-[0-9]`, Provider-Modellnamen) ⇒ Manifest ungültig / Leak-Test rot; fehlender Seam `ctx.register_delegation_provider` ⇒ IC-11-Abbruch.
- **Belegt:** ABC/Registry/Seam `[Q]`; Modell-Mapping-Semantik der Templating-Klemme `[REPO]`; Laufzeit-Dispatch `[R-O19]`.

### IC-6 — Rollen-Skills (`register_skill`) und Persona-Quelle

- **Dateien:** Plugin-Shell `__init__.py` (Skill-Registrierung) + Writer-Renderpfad (`scripts/lib/hermes_plugin.py` in Kooperation mit `scripts/lib/standalone.py::render_standalone_agent`, `scripts/lib/standalone.py:473-522`, `[REPO]`).
- **Quelltext-belegt (`[Q]`):** `register_skill(self, name: str, path: Path, description: str = "", frontmatter: Optional[Mapping[str, Any]] = None)` (`hermes_cli/plugins_content.py:32-67`), Skill auflösbar als `'<plugin_name>:<name>'`, `ValueError` bei `:`/ungültigem Namen, `FileNotFoundError` bei fehlender `SKILL.md`; gebunden an `PluginContext` (`hermes_cli/plugins_context.py:927`).
- **Kontrakt Writer:**
  - Skill-Name `agent-meta-<role>` (wie Legacy-Export, `scripts/hermes_export.py:135-138`, `[REPO]`), Pfad `roles/agent-meta-<role>/SKILL.md`; `SKILL.md`-Frontmatter enthält `name`, `description`, `metadata.hermes.*` (Legacy-Metadaten bleiben kompatibel), Verweis auf `references/persona.md`.
  - Persona-Inhalt über `render_standalone_agent(role, agent_meta_root)` (`[REPO]`); Plugin-Kontext ist ein **getrennter** Render-Kontext: Default-Neutralisierungen (`_ORCHESTRATION_FALLBACKS`, `_CONDITIONAL_FALSE_FLAGS`, `scripts/lib/standalone.py:85-159`, `[REPO]`) bleiben unverändert; Plugin-spezifische Zusatzblöcke nur bei eigenen Flags (W1), sonst byte-gleich zur Standalone-Persona.
  - Rollenmenge ausschließlich aus `ActiveSet` (IC-12); `hermes-plugin-skills` ist ohne `hermes-plugin-export` inert.
- **Kontrakt Plugin:**
  - `register(ctx)` ruft je Manifest-Skill `ctx.register_skill(name, plugin_root / rel_path, description)` auf; jeder Pfad vorher gegen IC-13 geprüft; jede Registrierung einzeln in `try/except` gekapselt (keine Teilregistrierung bei Fehler; lauter Log, weiter/abort nach IC-11-Regel).
- **Fehlerpfade:** fehlende/nicht lesbare `SKILL.md` oder ungültiger Name ⇒ Skill wird nicht registriert und Warnung/Fehler geloggt; Namenskollision mit anderem Plugin ⇒ Fehler sichtbar (Hermes-Präfix-Regel `[Q]`); fehlender Seam `ctx.register_skill` ⇒ IC-11-Abbruch; Dual-Render-Drift (Plugin-Persona ≠ Standalone-Persona für identische Rolle ohne dokumentierten Flag) ⇒ Test rot (R16).
- **Belegt:** Seam/Signatur `[Q]`; Renderquelle `[REPO]`; tatsächliche Skill-Auflösung in Hermes `[R-O19]`.

### IC-7 — Rules, Hooks, MCP-Config, Projekt-Config als W0b-Datenexporte

- **Dateien:** `scripts/lib/hermes_plugin.py` (Desired-Files/Manifest-Teile), Manifest-Felder `rules`/`hooks`/`mcp`/`project-config` (IC-3), Referenzdateien unter `references/` (IC-2).
- **Flags (je strikt bool, Default `false`, inert ohne `hermes-plugin-export`):** `hermes-plugin-rules`, `hermes-plugin-hooks`, `hermes-plugin-mcp`, `hermes-plugin-project-config`.
- **Kontrakt je Feature (W0b ausschließlich Datenexport; keine Runtime-Seam-Zusage, keine erfundenen Seams):**
  - **Rules:** aktive Framework-/Projekt-Rules (gleiche Quellen wie `sync_rules`, `rules/1-generic`/`rules/2-platform`/Projekt-Rules) als Referenzdateien `references/rules/<relpath>` plus Manifest-Einträge `{name, path, sha256, source}`; keine Registrierung über einen Hermes-Rules-Seam (nicht belegt), kein zweiter Inhaltskanal zur Skill-Persona (Single Source, R12).
  - **Hooks:** Hook-Quelldateien/Metadaten aus `hooks/` als `references/hooks/<name>` plus Manifest-Einträge; `provide_hooks`/`register_hook`-Registrierung **nicht** in W0b (Event-/Payload-Vertrag `[R-O19]`, `register_hook`/`VALID_HOOKS` nur `[Q]`; Hook-Namen werden nicht erfunden).
  - **MCP-Config:** MCP-Server-Metadaten (Name, Transport `stdio|http|sse`, ggf. Kommando/Args) in `references/mcp.json` + Manifest-Liste; **keine Secrets**: keine `env`-/Header-/Token-Werte, URLs nur ohne Credentials/Query-Secrets, Werte gegen Redaction-/Secret-Muster geprüft (Muster `scripts/lib/redaction.py`, Fleet-Redaction); `{{SECRET}}`-Platzhalter/Secret-Referenzen werden weggelassen statt expandiert.
  - **Projekt-Config:** Allowlist-Subset `{project: {name, description}, "default-provider", "ai-providers", "platforms", "model_range", "tier-preset", "roles"}` in `references/project-config.json` + Manifest-Feld; ausgeschlossen sind `fleet`, `variables`, `mcp-servers`-Secrets, `repo_containment`, `allow-committed-secrets`, Tokens/Pfade mit `~`/`$HOME`; keine Hermes-Profil-/Runtime-Config.
- **Provenance:** Jede exportierte Datei steht im `.agent-meta-managed`-Index und in `files[]` mit `sha256`; Manifest `flags` zeigt aktive Flags; fehlt Master-Flag, werden auch gesetzte Komponenten-Flags laut gewarnt und nichts exportiert/rollbacked.
- **Fehlerpfade:** Secret-Muster in generierter Datei ⇒ Test/Writer bricht mit Fehler ab (kein Export); Quelle fehlt/unlesbar ⇒ Warnung, Feature-Teil leer + `flags` false (kein stiller Halbexport); unbekannter Flag-Wert ⇒ inert (strict bool); fehlender Master ⇒ Rollback.
- **Belegt:** Export-/Managed-Muster `[REPO]`; Hermes-Runtime-Seams für Rules/Hooks/MCP nicht belegt (`[Q]` nur `register_hook`/`VALID_HOOKS`-Existenz; Runtime `[R-O19]`).

### IC-8 — Fleet-Sichtbarkeit über den bestehenden Admin-Server-Client

- **Dateien:** keine neue Netzwerkkomponente; Vertrag gegen `scripts/lib/fleet_protocol.py:194-200` (`fleet-status-v1.providers`, `maxItems 32`) und `scripts/lib/fleet_client.py:43-49,67,74-82,848-850` (`[REPO]`).
- **Kontrakt:**
  - `providers` im Heartbeat ist die Liste der im enrolled Projekt-Checkout aktiven Provider-Namen (bestehende Logik); sobald `Hermes` in `.meta-config/project.yaml` aktiv ist, erscheint `"Hermes"` in `providers` — belegt **nur** die Provider-Auswahl, nicht Installation/Version (R17).
  - `trigger-sync` löst den bestehenden Sync aus, der den Projekt-`plugin_dir`-Writer (IC-2) reconciled; er installiert **nicht** ins Hermes-Profil (O2-Grenze bleibt; Install-Schritt IC-4 ist lokal).
  - `get-config` bleibt redigiert (`scripts/lib/redaction.py`); `put-config` bleibt hinter `FLEET_WRITE_GATE`, Allowlist und `REMOTE_NEVER_WRITABLE` (enthält `plugins`; bleibt unverändert). `plugins` und eine etwaige künftige Hermes-Sektion (`hermes`, `hermes-plugin`) sind never-writable; im MVP gibt es keinen neuen `project.yaml`-Key.
  - Keine Secrets in Fleet-Payloads/Logs: keine Tokens, Keys, URLs; Token-Kette env/token-file chmod 600, TLS-Pinning, fail-closed Settings unverändert (`fleet_client.py:116-139`, `[REPO]`).
- **Fehlerpfade:** `put-config`-Versuch auf `plugins`/`hermes`/`hermes-plugin` ⇒ Reject durch Never-Writable-Liste; Hermes nicht aktiv ⇒ kein `"Hermes"` in `providers`; kein `fleet:`-Block ⇒ Fleet deaktiviert, Verhalten unverändert; Secret-Muster in Payload ⇒ Redaction/Test rot.
- **Belegt:** Fleet-Protokoll/Client `[REPO]`; Hermes-Heartbeat erscheint automatisch über bestehende Provider-Liste `[REPO]` (abgeleitet aus `providers`-Konstruktion; kein neuer Code).

### IC-9 — Dashboard-API read-only (W1, authentifiziert, profile-scoped, CSRF/Origin)

- **Dateien:** W1-Plugin-Dateien `dashboard/manifest.json` (Feld `api` relativer Pfad) + `dashboard/api.py` (FastAPI-`APIRouter`), gemäß Mount-Mechanik `hermes_cli/web_server_dashboard.py:1305-1326,1483-1486` (`[Q]`); API-Datei-Auflösung `dashboard/manifest.json`/`_safe_plugin_api_relpath` (`web_server_dashboard.py:526-548,594-638`, `[Q]`).
- **Vertrag:**
  - Mount-Pfad `/api/plugins/agent-meta/` (Prefix aus Plugin-Name; quelltext-belegt).
  - Read-only-Endpunkte: `GET /api/plugins/agent-meta/status` (Manifest-Version, `content-hash`, `requires_hermes`, aktive Flags, Staleness gegen Install-Marker) und `GET /api/plugins/agent-meta/routes` (Liste `{role, tier, description}` aus Manifest) — Pendants zur Presets-/Backend-Sicht des Referenz-Plugins (`advanced-delegation` ist nur über Katalog/Core-Settings belegt, nicht geklont, `[R-O19]`).
  - Keine schreibenden Methoden — **W1-API bleibt strikt GET-only**; Hermes erzwingt das nicht generisch (O19 K4/P8f): ein `POST` auf den gemounteten GET-Pfad läuft in den Wildcard-Fallback `/api/plugins/{name}/{path:path}` und liefert **404**, nicht 405. Deshalb ist die Read-only-Garantie doppelt: (a) Router definiert ausschließlich `GET`, (b) der Handler registriert optional einen expliziten 405-Handler für Mutationsmethoden (`OPTIONS` bleibt erlaubt). Getestet wird beides — 404 ohne Handler, 405 mit Handler; keine Secrets, keine Modell-IDs, keine Pfade außerhalb des Plugin-Roots.
  - Authentifizierung/Pflicht-Dependency aus dem Mount (`_plugin_route_secret_scope`-Muster, `[Q]`), profile-scoped (nur eigenes Hermes-Profil); Fehlerantworten ohne Stacktrace/Secrets.
    - **Gemessene Fehlercodes in 1.0.6 (O19 K4/P8c–P8f):** fehlende Auth ⇒ **401**; `?profile=<unbekannt>` ⇒ **404** `Profile '…' does not exist.` (**nicht** 403); Mutationsmethode ⇒ **404** (siehe oben); `Origin: http://evil.example` mit gültigem **Bearer**-Token ⇒ **200**. Das Origin-/CSRF-Gate sitzt im **Cookie/OAuth-Pfad**, nicht im Token-Pfad — AC-12 testet Origin deshalb ausschließlich gegen die Cookie-Auth-Variante und behauptet keinen Token-Origin-Schutz.
  - **Grenze:** Project-Plugin-Backend-`api` wird von Hermes nie importiert (O19 P5c/P8g in 1.0.6 bestätigt: Marker fehlt, `GET /api/plugins/<project-plugin>/status` ⇒ 404; `web_server_dashboard.py:1447-1455`, `[Q]`); die Dashboard-API funktioniert daher nur für die ins Profil installierte Kopie (IC-4), nicht für den Projekt-Checkout.
  - W1-Flag `hermes-plugin-dashboard` (eigene Flag-Konstante, strikt bool, Default `false`, inert ohne `hermes-plugin-export`) — Vertrag gilt in W1, nicht W0b.
- **Fehlerpfade:** fehlende Auth ⇒ 401; falsches/unbekanntes Profil ⇒ 404; Mutationsmethode ⇒ 404 (Hermes-Fallback) bzw. 405 (eigener Handler); Manifest fehlt/ungültig ⇒ 503 mit redigierter Meldung, keine Daten; Mount nicht verfügbar (Projekt-Plugin) ⇒ Route existiert nicht; **nicht gemessen** bleiben der echte Dashboard-HTTP-Server/Port und der Cookie-/OAuth-Origin-Pfad (`[R-O19]`, O19 „Nicht geprüft").
- **Belegt:** Mount/API-Datei-Mechanik `[Q]`; Mount in-process, Auth-401, Profil-404, POST-404, Bearer-Origin-200 in 1.0.6 **gemessen** (O19 P8a–P8g); echter Port/Reverse-Proxy/Cookie-Origin `[R-O19]`.

### IC-10 — Commands 1:1 (W1)

- **Dateien:** Writer erzeugt Command-Handler-Dateien + Manifest-`commands` (Single Source) aus den Command-Quellen (`commands/`, Auflösung wie bestehende Command-Discovery); Plugin-Shell registriert via `ctx.register_command`/`ctx.register_cli_command`.
- **Quelltext-belegt (`[Q]`):** `register_command(self, name: str, handler: Callable, description: str = "", args_hint: str = "", argument_mode: str | None = None, busy_policy: str | None = None)` (`hermes_cli/plugins_context.py:543-570`; Handler `fn(raw_args: str) -> str | None`, sync/async; Built-in-Kollision wird verworfen mit Warnung); `register_cli_command(self, name: str, help: str, setup_fn: Callable, handler_fn: Callable | None = None, description: str = "")` (`:529-541`; `hermes <name> ...`).
- **Kontrakt:**
  - **Alle** agent-meta-Commands werden **1:1** abgebildet (O12): genau eine Hermes-Command je agent-meta-Command, keine stille Auslassung, keine Zusammenlegung. Mapping-Tabelle wird aus den Command-Quellen generiert und im Manifest (`commands[]`) geführt: `{name, source, description, args_hint, mode: "command"|"cli", handler}`.
  - Ein Handler ist **Plugin-Code** (kein Aufruf von `sync.py` zur Laufzeit); nicht semantisch abbildbare Argument-/Kontextfälle werden je Command sichtbar dokumentiert und im Handler mit klarer Fehlermeldung abgewiesen statt still abweichend gemappt (R21).
  - Flag `hermes-plugin-commands` (Default `false`, inert ohne Master-Flag); Tool-Namen-Mapping explizit in der generierten Mapping-Tabelle.
  - Diff-/Vollständigkeitstest: Menge der agent-meta-Command-Quellen == Menge der Manifest-/Handler-Einträge (Name + Quelle), keine Duplikate, jede Datei genau einmal.
- **Fehlerpfade:** Command-Quelle ohne Handler/Mapping ⇒ Test rot; doppelte Namen oder Slash-Kollision ⇒ Build-/Manifest-Fehler; Handler-Exception ⇒ einzeln gefangen/geloggt (IC-11-Isolation), Rückgabe klare Fehlermeldung; fehlender Seam `register_command`/`register_cli_command` ⇒ IC-11-Abbruch; Runtime-Handler-Semantik `[R-O19]`.
- **Belegt:** Seam-Signaturen `[Q]`; 1:1-Mapping als eigener W1-Vertrag; Runtime `[R-O19]`.

### IC-11 — Fail-loud-Guard in `register(ctx)` und Failure-Isolation

- **Dateien:** generierte Plugin-Shell `<plugin_root>/__init__.py` (Teil der Desired-Files IC-2).
- **Quelltext-belegt (`[Q]`):** Loader sucht `register = getattr(module, "register", None)` und ruft `register(ctx)` auf (`hermes_cli/plugins_loader.py:743-748`); `PluginContext`-Methoden `register_delegation_provider`, `register_skill`, `register_command`, `register_cli_command` vorhanden; `requires_hermes`-Gate fail-open (nicht parsebare/unbekannte laufende Version passiert: `hermes_cli/plugins_manifest.py:489-513`, `hermes_cli/plugins_cmd_catalog.py:335-355`); Version via `running_hermes_version()`/`version_info` (`hermes_cli/plugins_manifest.py:464-468`, `hermes_cli/version_info.py:1-7,262-274`); Load-Deadline pro Plugin (`hermes_cli/plugins_loader.py:41-44,118-166`).
- **O19-Präzisierungen (gemessen in Hermes 1.0.6):**
  - **K1 — Versionsquelle:** `from hermes_cli.version_info import running_hermes_version` schlägt fehl (`ImportError`, Exit 1). Die Funktion liegt in `hermes_cli/plugins_manifest.py:464` und liest `hermes_cli.version_info.get_version_info().base_version` (`version_info.py:311`). Der Guard nutzt daher primär `hermes_cli.plugins_manifest.running_hermes_version()`, als Fallback `get_version_info().base_version`. **Bekannte Admission-Notiz:** `hermes plugins validate` warnt danach „private core imports (catalog rule 9): … hermes_cli.plugins_manifest.running_hermes_version" — Warnung, kein Fail; bewusst akzeptiert, weil die öffentliche Alternative fehlt.
  - **K8 — Load-Deadline/Failure-Isolation:** Default-Deadline **10 s** (`plugins.load_timeout_seconds`, max 600). Timeout oder Exception ⇒ `load_failed=true`, WARNING „Failed to load plugin '<name>': <Meldung>", alle Registrierungen des Plugins werden zurückgerollt (keine Teilregistrierung). „Sichtbarer Abbruch" heißt: Abbruch der **Plugin-Registrierung**, **nicht** Prozess-Abbruch — der Hermes-Start läuft weiter.
  - **K5 — Staleness:** Hermes vergleicht Projekt-Plugin und Profilkopie **nicht**; eine veraltete Kopie lädt klaglos ohne Warnung. Der Manifest-/Marker-Guard ist deshalb **Pflicht** (nicht optional) und die einzige Staleness-Quelle (IC-4 Nr. 4).
- **Vertrag `register(ctx)`:**
  ```python
  def register(ctx) -> None: ...
  ```
  1. **Version-Guard zuerst:** liest die Hermes-Version über die belegte Quelle (`hermes_cli.plugins_manifest.running_hermes_version()`; Fallback `hermes_cli.version_info.get_version_info().base_version`, O19 K1), parst `M.m.p` (optional führendes `v`), vergleicht gegen `>=0.23.6` (IC-14). `"unknown"`/unparsebar/zu alt ⇒ benannte `HermesPluginGuardError`-Exception mit klarer Meldung + Log auf stderr; **kein** Import/Registrieren von Skills/Routen/Commands.
  2. **Seam-Guard:** prüft vor jeder Registrierung die benötigten `ctx`-Attribute sind callable: immer `register_skill`, `register_delegation_provider` (bei aktivem route-Flag); bei `hermes-plugin-commands` zusätzlich `register_command`, `register_cli_command`; bei Dashboard `api`-Datei separat. Fehlt ein erwarteter Seam ⇒ `HermesPluginGuardError`, sichtbarer Abbruch, kein stiller Fallback (R22).
  3. **Manifest-Guard (Staleness ist Pflicht, O19 K5):** liest `hermes-plugin-manifest.json` (stdlib `json`), prüft Format/Major-Version/Name/Pflichtfelder/`files[]`-Hashes/`content-hash` (IC-3) und Pfad-Containment (IC-13). Zusätzlich wird — **wenn vorhanden** — `.agent-meta-install.json` gegen `content-hash`/`version` abgeglichen (Profilkopie); Abweichung ⇒ fail-closed. Fehlt der Marker, ist das Plugin projektseitig (keine Profilkopie, kein Staleness-Vergleichspartner) — der Manifest-Selbstcheck (`content-hash` + `files[]`-Hashes) bleibt zwingend. Hermes' eigenes `.install-metadata.json` wird **nicht** gelesen (O19 K2). Fehlend/veraltet/inkompatibel/Hash-Mismatch ⇒ Exception/fail-closed, **nichts** registriert, klare Meldung (kein Teilzustand).
  4. **Failure-Isolation:** jede Einzelregistrierung (Skill, Route, Command) liegt in eigenem `try/except`; Fehler werden geloggt und dürfen keine Teilregistrierung aus einem abgebrochenen Vorgang hinterlassen; ein defektes Manifest/Plugin-Exception bringt Hermes nicht in einen unkontrollierten Zustand. In 1.0.6 gemessen (O19 P2c/P2d, K8): Timeout/Exception ⇒ Rollback der Registrierungen, Hermes-Start läuft weiter (`plugins_loader.py:761-775`).
  5. Kein Rendern, kein Template-/Config-Lesen, kein Schreibzugriff, kein Netzwerk.
- **Fehlerpfade:** alle Guards laufen **vor** der ersten Registrierung; Fehlermeldung nennt Version/Seam/Manifest-Ursache ohne Secrets; ein Guard-Fehler ist nicht durch Flags abschaltbar (nur durch Installations-/Versionskorrektur).
- **Belegt:** Seam-/Loader-/Gate-Existenz `[Q]`; Verhalten bei Exception/Abort und sichtbare Sichtbarkeit `[R-O19]`.

### IC-12 — `ActiveSet`-Konsum und dokumentierte Abweichungen

- **Dateien:** `scripts/lib/hermes_plugin.py` (Rollen-/Routenwahl), `scripts/lib/active_set.py` (`compute_active_set`), Legacy-Brücke `scripts/hermes_export.py`.
- **Kontrakt:**
  - Der managed Plugin-Export bezieht aktive Rollen/Routen ausschließlich aus `compute_active_set(config, agent_meta_root, project_root, ...)` (Q29, `docs/specs/2026-10-11-context-profiles-spec.md:2598`, `[REPO]`; O10). Inaktive/deaktivierte Rollen erscheinen weder als Skill noch als Route; kein `discover_standalone_roles`-Eigenweg im Plugin-Writer.
  - Legacy-CLI `scripts/hermes_export.py`: Format/Layout/additiv-only bleiben unverändert (O4/A3b); wenn `--config`/Projekt-Checkout-Kontext vorhanden ist, nutzt sie dieselbe `ActiveSet`-Auswahl; ohne Projektkontext (Standalone-Aufruf nur mit `agent_meta_root`) bleibt die bestehende Rollenmenge als **dokumentierte Abweichung** (Q29-Abweichung in `docs/howto/hermes-skill-pack.md` + Anhang B) erhalten.
  - Abweichungen zwischen `ActiveSet` und Legacy-Export müssen sichtbar dokumentiert sein; keine stille Filterung.
- **Fehlerpfade:** `ActiveSet` nicht auflösbar/unvollständig ⇒ lauter Sync-Fehler (kein Fallback auf alle Rollen); Rolle in `active_set` ohne Template ⇒ bestehendes Warn-/Fehlermuster; `routes`/`skills` widersprechen einander ⇒ Manifest ungültig/Test rot.
- **Belegt:** `ActiveSet`/Q29 `[REPO]`; ActiveSet-API gemäß Projektrollen-Spec/`active_set.py` (`[REPO]`).

### IC-13 — Trust, Path-Traversal und Containment (Writer, Plugin, Install)

- **Orte:** Writer (`scripts/lib/hermes_plugin.py`), Plugin-Shell (`__init__.py`/Manifest-Validator), Install-Befehl (`scripts/lib/hermes_plugin_install.py`).
- **Kontrakt Writer:**
  - Schreibziele ausschließlich `project_root / plugin_dir / agent-meta` via `safe_path(project_root, ...)` (`scripts/lib/io.py:824`, `[REPO]`); `.agent-meta-managed`-Einträge werden wie in `plugin_export.py:191-205,404-460` (`[REPO]`) gegen Escapes/Symlinks geprüft; Symlink-Einträge übersprungen + Warnung; niemals `$HERMES_HOME`/`~/.hermes` schreiben.
- **Kontrakt Plugin-Seite (Manifest-Pfadvalidierung, O19 K3 in 1.0.6 bestätigt):**
  - Manifest-Pfade sind POSIX-relativ zum aufgelösten Plugin-Root; absolut, `..`, Backslash, NUL, nicht erlaubte Endungen/Typen und Symlinks werden abgelehnt (`realpath`-Containment unter Plugin-Root).
  - **Symlink-Prüfung auf dem unaufgelösten Pfad:** Hermes' Loader folgt Symlinks (nur der Installer lehnt sie ab), deshalb prüft der Guard jede Pfadkomponente mit `is_symlink()`, **bevor** `resolve()` läuft — sonst kollabiert der Link und die Prüfung ist wirkungslos. Ein Link, der *innerhalb* des Roots bleibt, ist ebenso abzulehnen wie ein Escape nach außen (Testfall: Symlink auf eine Schwesterdatei mit passendem `sha256`).
  - `files[]` vollständig vertrauenswürdig nur nach Hash-Prüfung gegen `sha256`; `content-hash` wird neu berechnet; nur allowlistete Dateitypen (`*.md`, `*.json`, `*.yaml`, `*.py`, `*.sh` für Referenzen) werden gelesen.
  - Projektlokales Plugin ist **untrusted** (Analogie `hermes skills trust`-Hinweis `scripts/hermes_export.py:30-35`, `[REPO]`); Provenienz über `.agent-meta-managed` + Manifest-Hash/Version; Trust bleibt explizit beim Nutzer.
- **Kontrakt Install-Seite (O19 K3):**
  - Quelle/Destination werden aufgelöst; **jede** Komponente des Zielpfads (auch `$HERMES_HOME` und dessen Eltern) muss link-frei sein; Symlinks im Quellbaum werden nicht kopiert/abgelehnt; Plugin-Name fester Slug `agent-meta` (kein `..`/`/`/`\`), Ziel unter `$HERMES_HOME/plugins/` per Containment geprüft (`safe_path`); Fremdschutz/`--force` nach IC-4.
  - Für Quelle **und** Ziel gilt dieselbe Zwei-Stufen-Prüfung: `safe_path`-Containment plus Komponenten-Walk auf dem unaufgelösten Pfad (Helper `_contained_install_path`). `--force` hebt keine Symlink-Ablehnung auf.
- **Fehlerpfade:** Escape/Symlink ⇒ Ablehnung + sichtbare Meldung (Writer: skip/continue, Plugin/Install: fail-closed); Hash-/Größen-Mismatch ⇒ IC-11/IC-4-Abbruch; Pfad außerhalb → `ValueError`/`SyncError`, kein Dateizugriff; Konvention, keine Anti-Akteur-Security-Boundary-Behauptung (N-Muster).
- **Belegt:** `safe_path`/Managed-Muster `[REPO]`; Symlink-Slot-Ablehnung des Hermes-Installers und Symlink-**Folgen** des Loaders in 1.0.6 **gemessen** (O19 P1c/P1d, K3); Plugin-seitige Komponenten-/realpath-Validierung ist unser Vertrag, die Wirksamkeit im laufenden Gateway bleibt `[R-O19]`.

### IC-14 — `requires_hermes`-Manifest-Key und Parsing-Gate

- **Dateien:** `plugin.yaml` (Writer), Plugin-Shell `__init__.py` (Parser/Guard), ggf. gemeinsames stdlib-Modul im Plugin (`version_check.py` oder inline, keine externen Abhängigkeiten).
- **Quelltext-belegt (`[Q]`):** `_KNOWN_MANIFEST_FIELDS` enthält `requires_hermes` (`hermes_cli/plugins_manifest.py:33-41`); Parse `requires_hermes=str(data.get("requires_hermes") or "").strip()` (`:590-620`); Gate `version_satisfies`/`requires_hermes_error` (`:489-513`), Load-Skip mit Warnung (`hermes_cli/plugins_loader.py:704-712`); Katalog-Floor `>=0.23.6`, `plugin-catalog/README.md:143,310-312`; Pflichtfelder `name, version, description` bei `plugin_validate` (`hermes_cli/plugin_validate.py:106-118`); `manifest_version` supported 2 (`plugins_manifest.py:43`).
- **Kontrakt `plugin.yaml` (minimal, nur belegte Keys):**
  ```yaml
  name: agent-meta
  version: "<agent-meta-Version>"
  description: "agent-meta Hermes plugin (managed; thin registration shell)"
  manifest_version: 2
  requires_hermes: ">=0.23.6"
  ```
  - Kein Pointer-/Pfad-Key (existiert nicht, `[Q]`; in 1.0.6 bestätigt: `plugin_dir` in `plugin.yaml` ist ungültig/ignoriert, O19 K7); keine unbekannten Keys ohne O19-Bestätigung; `kind`-Feld nur falls durch O19/Validator nötig (Standard-Plugin ohne `kind`-Anforderung ist `[R-O19]`-offen).
- **Versionsquelle (O19 K1):** Der Guard importiert `hermes_cli.plugins_manifest.running_hermes_version` (nicht `hermes_cli.version_info`, dort existiert die Funktion nicht) und fällt auf `hermes_cli.version_info.get_version_info().base_version` zurück. Ein unbekannter/unparsebarer Fall bleibt `"unknown"` und läuft in den Fail-loud-Guard (nie fail-open). Die private-Core-Import-Warnung von `hermes plugins validate` ist bekannte Admission-Notiz (IC-11).
- **Kontrakt Guard-Parser (`_hermes_version_ok(raw) -> bool`):**
  - akzeptiert `M.m.p` mit optional führendem `v`; vergleicht lexikographisch numerisch gegen `(0, 23, 6)`; `"unknown"`, leer, Nicht-Strings und unparsebare Werte liefern `False` (fail-loud in IC-11, nicht fail-open);
  - `requires_hermes`-String im Manifest und in `plugin.yaml` ist exakt `">=0.23.6"` (O17); jede Abweichung ⇒ Manifest ungültig.
- **Fehlerpfade:** `requires_hermes` fehlt/anders ⇒ Writer-Test/Validator rot; Hermes-Version `"unknown"`/unparsebar/zu alt ⇒ IC-11-Abbruch mit lauter Meldung; Hermes-Gate selbst überspringt bei zu altem Wert vor Import (`[Q]`), bei unbekanntem Wert fail-open (`[Q]`) ⇒ Plugin-Guard greift.
- **Belegt:** Key/Parse/Fail-open/Floor `[Q]`; Verhalten bei `plugin_validate`/Runtime `[R-O19]`.

## 3. Datenfluss

```text
config/ai-providers.yaml + provider-capabilities.yaml      .meta-config/project.yaml
(Feature-Flags, plugin_dir, PAL)       [REPO]              (ai-providers, model_range, roles)
        │                                                        │
        ▼                                                        ▼
sync.py ── Provider-Loop ── ActiveSet (compute_active_set, IC-12) ──► Rollen/Routen
   │                                                               │
   ├─► generic agent sync → <agents_dir> = .hermes/agents/<role>.md [REPO-Pfad, AUSSERHALB des Plugin-Baums]
   └─► sync_hermes_plugin (IC-2, managed, project-owned only)
            │  desired files: plugin.yaml, __init__.py, hermes-plugin-manifest.json,
            │                 roles/agent-meta-<role>/SKILL.md + references/persona.md,
            │                 optional references/{rules,hooks,mcp.json,project-config.json}
            │  reconcile: .agent-meta-managed, Prune, Rollback, dry-run, safe_path/write_atomic
            ▼
   <project_root>/.hermes/plugins/agent-meta/  (Projekt-Plugin, managed; NICHT ~/.hermes)
            │
            │  SEPARATER Install-Schritt (IC-4, eigener Befehl):
            │  scripts/hermes_plugin_install.py --config .meta-config/project.yaml
            │  prüft Manifest/Hashes → kopiert files[] + Manifest nach
            ▼
   $HERMES_HOME/plugins/agent-meta/ + .agent-meta-install.json  (Profil-Kopie, untrusted)
            │
            ▼  Hermes-Loader: spec_from_file_location(manifest.path) [Q]
        register(ctx) [Q] → IC-11 Guards (Version >=0.23.6, Seams, Manifest/Hash/Pfade)
            ├─► ctx.register_skill(name, path, description)        [Q] (IC-6)
            ├─► ctx.register_delegation_provider(provider)         [Q] (IC-5; model_range-geklemmte Route)
            ├─► W1: ctx.register_command / register_cli_command    [Q] (IC-10, 1:1)
            └─► W1: Dashboard-API /api/plugins/agent-meta/         [Q-Mount] (IC-9, read-only)

Fleet-Pfad (daneben, kein Plugin-Netzwerk):
admin-server (enrolled Projekt-Checkout) ── fleet-status-v1.providers=[… "Hermes" …] → Fleet-Server
   ├─ trigger-sync → sync.py → IC-2 (Projekt-Plugin, kein Profil-Write)
   ├─ get-config → redigiert; put-config → Gate + REMOTE_NEVER_WRITABLE ("plugins", Hermes-Sektion)
   └─ keine Profil-/Runtime-Config, keine Secrets
```

| Stufe | Eingang | Transformation | Ausgang | Fehlerpfad |
|---|---|---|---|---|
| 1 Registry/PAL | `ai-providers.yaml`, 3 PAL-Dateien, Schema | Provider-Eintrag + Flags + Enum | validierter Provider `Hermes` | fehlende PAL/Registry ⇒ Invariant/fail-closed |
| 2 Rollenwahl | `project.yaml`, `role-defaults`, `role_path` | `compute_active_set` | aktive Rollen/Routen | Auflösungsfehler ⇒ Sync-Fehler, kein Fallback |
| 3 Render/Writer | Templates, `ActiveSet`, `model_range` | `render_standalone_agent` + `resolve_hermes_route_tier` + IC-2-Reconcile | managed `plugin_dir/agent-meta/**` + Index | Flag aus ⇒ Rollback; Escape/Schreibfehler ⇒ Warnung/Abbruch |
| 4 Manifest | Desired-Files, Flags, Routen | `build_hermes_manifest` (IC-3) | `hermes-plugin-manifest.json` + `content-hash` | ungültige Rolle/ID/Secret ⇒ Fehler, Test rot |
| 5 Install (separat) | Projekt-Plugin + Manifest | IC-4 `install_hermes_plugin` (Hash, Kopie, Marker) | `$HERMES_HOME/plugins/agent-meta/` | Symlink/Fremd/Hash mismatch ⇒ rc 1 |
| 6 Laden | Profil-Plugin | Hermes-Loader `register(ctx)` | registrierte Skills/Routen (+W1 Commands) | IC-11 Guard ⇒ lauter Abbruch, keine Registrierung |
| 7 Fleet | enrolled Projekt-Config | Heartbeat `providers`; `put-config`-Gate | Status/Heartbeat redigiert | Never-Writable-Reject; kein Secret |
| 8 W1 Dashboard | Profil-Plugin-`api` | read-only GET, auth/profile/Origin | Status/Routen-JSON | 401/403/405, kein Write |

## 4. Plan-Entscheidungen / ADR-Pflicht

- **Pflicht-ADRs (Concept H1/H2/H4/H7/H8; Serie im Anschluss an 0011–0015, z. B. ADR 0016 ff.):**
  - **H1** Provider-Target-Form (Hermes als Provider in vier Dateien + Schema-Enum, strikt opt-in);
  - **H2** Dünnes Plugin (Sync erzeugt JSON-Manifest/Skills, Plugin registriert nur; keine Laufzeit-Generierung);
  - **H4** Fleet-Sprecher bleibt Admin-Server-Client (kein zweiter Netzwerk-Client, `provider`-Liste, never-writable);
  - **H7** `model_range`-Klemmung der Routenableitung (Verweis auf ADR 0010 P1–P5);
  - **H8** Manifest-Pfadvertrag als **separater Install-Schritt** (`$HERMES_HOME/plugins/agent-meta`, Hash/Version/Staleness, O2-Grenze, kein Sync-Schreiben).
- **Vorbedingung der Spec-/Plan-Freigabe bzw. Task 0 im Plan:** Diese fünf ADRs (oder eine zusammengefasste ADR-Serie mit diesen Entscheidungspunkten) müssen vor dem Plan bzw. als Plan-Task 0 geschrieben und referenziert sein; die Spec nennt sie hier verbindlich. Zusätzlich gilt das **O19-Runtime-Gate**: W0b-Ausführung/Task-Start erst nach vorliegender O19-Evidenz; O19 blockiert die Freigabe der Spec nicht, aber die W0b-Umsetzung.
- **Plan-/Issue-Abgleich:** Phase-G-Plan `docs/superpowers/plans/2026-11-11-phase-g-provider.md` Task 0b/8: erwarteter Spec-Pfad `docs/specs/2026-11-11-800-hermes-provider-target-spec.md` ist durch diese Spec (`spec-id: SPEC-hermes-plugin-provider`) abgelöst; Task 8 bleibt gesperrt und wird durch W0a/W0b ersetzt (Concept §12). #800 wird über den Provider-Eintrag in W0b geschlossen; #527 bleibt Legacy-Export (O4).

## 5. Umsetzungs-Schnitt (Wellen; Schätzung, nicht gemessen)

Dateizahlen sind Schätzungen aus Concept §5/§10 (±30 %); **W0b beginnt erst nach O19-Evidenz**.

| Welle | Inhalt | Geschätzte Dateien |
|---|---|---|
| **W0a (Gate, kein Registry-Eintrag)** | O19-Runbook + Evidenz (laufende-Hermes-Probe: `register(ctx)`/Seams/Install-/Trust-/Copy-Verhalten/`plugin.yaml`-Keys/Fail-open/Install-Ziel); PAL-Contract-Entscheidung (O14); Pflicht-ADRs H1/H2/H4/H7/H8; O18-Default bestätigen | ~4–7 |
| **W0b-1 (nach O19)** | Provider-Registries `Hermes` + 3 PAL + Schema-Enum + strikt-bool-Flags (IC-1); Test-Inventar/Pin-Rebaseline als eigener Slice (`test_capability_keys_ic09.py`, `conftest.py`, `test_provider_agnostic_dispatch.py`, `test_ask_user_capability.py`, `test_provider_config_contracts.py`, `test_claude_hook_mechanics.py`, `test_subagent_controls.py`, `test_topology_capability_invariant.py`, `test_topology_probe_evidence.py`, `test_subagent_lifecycle_hooks.py`, `test_provider_three_file_invariant.py`) | ~9–13 |
| **W0b-2** | Managed Writer + Plugin-Shell + Manifest JSON + `plugin_dir` + Rollback/Dry-Run (IC-2/3/6/12/13); Sync-/Test-Repo-Hooks | ~5–8 |
| **W0b-3** | Delegation-Provider/Routen + `model_range`-Klemme + Guards in `register(ctx)` + `requires_hermes` (IC-5/11/14) | ~3–5 |
| **W0b-4** | Install-Schritt CLI `hermes_plugin_install.py` (IC-4) + Trust-Hinweis/Idempotenz/Fehlerpfade | ~2–3 |
| **W0b-5 (O3)** | Rules-/Hooks-/MCP-Config-/Projekt-Config-Datenexporte mit eigenen Flags + Secret-/Leckmuster-Tests (IC-7) | ~5–9 |
| **W0b-6** | Kompatibilität `hermes_export.py`, Fleet-Absicherung/Doku, Goldens (IC-8) | ~2–4 |
| **W1** | Feature-Breite: A2A-/Subagent-Permission-Datenexport, **alle Commands 1:1** (IC-10), Plugin-Bundling von Skills/Referenzen, DoD-/Status-Blöcke, Dashboard-API read-only (IC-9), Manifest-Schema-Erweiterung | ~10–18 |
| **W2** | Fleet-Vertiefung/Doku (C3 optional, O15), Preset-Generator optional, `tiers_by_size`, Anschluss #877/#958 nach deren Freigabe | ~8–18 |

**Summe (Schätzung):** ~48–82 Dateien über alle Wellen, Größenklasse **XL** (±30 %).

## 6. Acceptance Criteria

Jedes AC nennt beobachtete ICs und ist ohne Netz testbar; Hermes-Runtime-Fälle sind bis O19 `offen (Runtime)` markiert und werden erst nach O19 ausgeführt (die Tests selbst verwenden Fake-`ctx`/Fixture-Manifeste).

1. **AC-1 (IC-1, IC-2 — Byte-Invarianz ohne Opt-in):** *Given* ein Projekt mit 9 Bestandsprovidern/ohne `Hermes`-Opt-in, *when* `sync.py --check` und `sync.py` laufen, *then* ist die Ausgabe byte-identisch zu vorher, es entsteht kein `.hermes/plugins`-Verzeichnis, und die Provider-Matrix/`ALL_PROVIDERS`-Tests (9 Bestandsprovider + Hermes nur nach Rebaseline) bleiben unverändert grün. Prüfung: `python3 -m pytest tests/test_hermes_plugin_export.py tests/test_provider_three_file_invariant.py -q` plus Golden-Diff.
2. **AC-2 (IC-1 — PAL-Keys vollständig, Invarianten grün, Pin-Rebaseline):** *Given* `Hermes` in allen vier Dateien, *when* die PAL-/IC-09-/Topologie-Tests laufen, *then* sind alle IC-09-Keys vorhanden (`tests/test_capability_keys_ic09.py:75-78`), `test_roster_in_harness_spec_values` (`:114-132`) enthält den Hermes-Eintrag (`False`), `ALL_PROVIDERS` (`tests/conftest.py:50-78`) instanziiert Hermes, `test_provider_three_file_invariant.py:104-179` (AC-15/24/25) ist grün, die Topologie-Snapshots sind re-baselined (44 Zellen = 25 derived / 19 UNVERIFIED; `PRE_P0_BASELINE` um vier `false|UNVERIFIED`-Zellen erweitert, 9→10 Provider) und bleiben grün. Prüfung: spezifizierte Testauswahl.
3. **AC-3 (IC-1 — fail-closed Registry/Schema):** *Given* `.meta-config/project.yaml` mit `ai-providers: [Hermes]` und vollständiger Registry, *then* akzeptiert `resolve_providers`/`_validate_providers` Hermes; *given* `Hermes` fehlt in einer PAL-Datei oder `agent-discovery: true` ohne `discovery`-Block, *then* schlägt der Invariant-/Consistency-Check fehl (rc 1) und es entsteht kein stiller Fallback; Schema-Enum enthält `Hermes`.
4. **AC-4 (IC-2 — managed `plugin_dir`, Reconcile/Prune/Rollback, Dry-Run):** *Given* `hermes-plugin-export: true` und ein Projekt-Plugin-Ziel, *when* zweimal `sync.py` läuft, *then* sind die erzeugten Dateien byte-identisch (Idempotenz), `.agent-meta-managed` listet genau die verwalteten Dateien, eine nicht mehr benötigte managed Datei (z. B. entfernte Rolle) wird gelöscht + leere Verzeichnisse gepruned, eine projekt-eigene Datei im Plugin-Ordner bleibt unangetastet mit Warnung, ein Index-Eintrag oder Zielpfad, der ein Symlink ist, wird **übersprungen und gewarnt** (nie durch den Link geschrieben/gelöscht, Review W0b F5), `--dry-run` schreibt/löscht nichts, und Flag `false` entfernt ausschließlich indexierte Dateien/Index (Rollback) und hinterlässt keine `.hermes/plugins/agent-meta`-Reste; zweiter Lauf mit Flag aus ist No-op. **Fremdschutz (Review W0b F1):** derselbe `.agent-meta-managed`-Dateiname in einem fremden `<plugin_dir>/agent-meta` (`.agents/plugins`, `.opencode/plugins`) wird nur dann zurückgebaut, wenn der Index ein Hermes-exklusives Artefakt (`plugin.yaml`/`hermes-plugin-manifest.json`) listet — sonst bleibt der fremde Baum unverändert. **Baum-Eigentum (Review W0b F2):** bei allen Plugin-Flags `false` existiert `<plugin_dir>/agent-meta` nicht, und mit Flags `true` enthält der Baum ausschließlich indexierte Dateien (die generischen Rollen-/Routing-/Pipeline-Writer schreiben nach `.hermes/`, nicht in den Plugin-Baum).
5. **AC-5 (IC-3, IC-4 — Manifest-Hash + Install-Schritt idempotent/Hash-Check):** *Given* ein valides Projekt-Plugin mit `hermes-plugin-manifest.json`, *when* `hermes_plugin_install.py --config … --hermes-home <tmp>` erstmals läuft, *then* entsteht `<tmp>/plugins/agent-meta/` mit genau `files[]` + Manifest + `.agent-meta-install.json`, jede Datei hat den gelisteten `sha256`, und ein zweiter Lauf meldet `unchanged` ohne Schreibzugriff; *when* eine Datei im Ziel verändert wird (Hash mismatch) oder der Marker fehlt, *then* bricht der Lauf mit rc 1 (Fremdschutz/Integrität) ab, sofern nicht `--force` bei Hash-/Fremdkonflikt erlaubt ist (Symlink bleibt immer rc 1); Staleness (unterschiedlicher `content-hash`) wird sichtbar als Update/Fehler gemeldet.
6. **AC-6 (IC-4, IC-13 — Install-Fehlerpfade):** *Given* fehlendes Projekt-Manifest, Master-Flag aus, `--hermes-home` nicht existent, Ziel ist Symlink, **irgendeine Symlink-Komponente im Zielpfad (auch `$HERMES_HOME`/Eltern, O19 K3)**, ein Symlink im Quellbaum, fremder Ordner ohne Marker oder Pfad-Escape in `files[]`, *then* beendet jeder Fall mit rc 1 und klarer, secret-freier Meldung; im Ziel wird nichts überschrieben (außer `--force` im erlaubten Fremd-Fall); Symlink wird auch mit `--force` abgelehnt; Trust-Hinweis erscheint auf stderr.
7. **AC-7 (IC-11, IC-14 — Fail-loud-Guard):** *Given* Fake-`ctx`/Manifest-Fixtures, *when* `register(ctx)` mit Hermes-Version `"unknown"`, `"0.23.5"`, unparsebarem Wert oder fehlendem `ctx.register_delegation_provider`/`ctx.register_skill` läuft, *then* wirft/abbricht `register(ctx)` sichtbar (`HermesPluginGuardError`) **vor** jeder Registrierung, keine `register_*`-Aufrufe sind erfolgt, und es gibt keinen stillen Fallback; *given* Version `0.23.6` und alle Seams, *then* werden Skills/Routen registriert; fehlendes/inkompatibles Manifest, Hash-Mismatch oder ein **vorhandener, aber nicht passender `.agent-meta-install.json`-Marker (Staleness, O19 K5)** ⇒ keine Registrierung (fail-closed). Die Versionsauflösung nutzt `hermes_cli.plugins_manifest.running_hermes_version()` bzw. `get_version_info().base_version` (O19 K1) und ist ohne auflösbare Quelle `"unknown"` (nie fail-open).
8. **AC-8 (IC-5 — `model_range`-Klemme, keine Modell-IDs):** *Given* Projekt-`model_range` und aktive Rollen mit `size_class`, *when* Routen erzeugt werden, *then* entspricht jeder `routes[].tier` der bestehenden `_clamp_tier_by_model_range`-Semantik (inkl. Preset-Normalisierung, `tier-overrides`/`ignore-tiers` gewinnen), es gibt genau einen Tier je Rolle (Ein-Tier-Grenze), und kein Manifest-/Skill-/Routenfeld enthält ein Modell-ID-Muster oder Provider-Modellnamen; unbekannte Rolle/Route in `route_task` wirft `DelegationRouteError`.
9. **AC-9 (IC-12 — ActiveSet-Konsum):** *Given* eine im Projekt deaktivierte Rolle, *when* der Plugin-Export läuft, *then* fehlt sie in Skills und Routen (keine Route für inaktive Rolle), und der Legacy-Export mit Projektkontext nutzt dieselbe Aktivmenge; ohne Projektkontext ist das abweichende Legacy-Verhalten in der Doku dokumentiert und ein Test pinnt es; `ActiveSet`-Auflösungsfehler bricht laut ab.
10. **AC-10 (IC-3, IC-7, IC-8 — keine Secrets):** *Given* ein Projekt mit Secret-Mustern in MCP-/Projekt-Config-/Fleet-Feldern, *when* Manifest, Referenzdateien, Logs und Fleet-Payloads erzeugt/gelesen werden, *then* enthalten sie keine Tokens/API-Keys/URLs/`env`-/Header-Secrets; MCP-Export lässt Secret-Felder weg; ein Leckmuster-Test (Regex über alle generierten Dateien + Fleet-Payloads) ist grün; `get-config` bleibt redigiert.
11. **AC-11 (IC-10 — Commands 1:1, W1):** *Given* alle agent-meta-Command-Quellen, *when* der W1-Export mit `hermes-plugin-commands: true` läuft, *then* enthält `manifest.commands[]` + Handler-Registry genau eine Hermes-Command je agent-meta-Command (Mengengleichheit Name+Quelle, keine Duplikate/Auslassungen), der Diff-Test ist grün, Handler sind Plugin-Code ohne `sync.py`-Aufruf, und das Flag ist ohne Master-Flag inert; `register_command`/`register_cli_command` werden mit den belegten Signaturen aufgerufen.
12. **AC-12 (IC-9 — Dashboard read-only, Auth/CSRF/Origin, W1; Fehlercodes nach O19 K4):** *Given* die Profil-Installation mit W1-Dashboard-Dateien, *when* `GET /api/plugins/agent-meta/status` mit gültiger Profil-Auth läuft, *then* kommt redigiertes JSON (keine Secrets/Modell-IDs); **ohne Auth ⇒ 401**; **unbekanntes/falsches Profil ⇒ 404** (`Profile '…' does not exist.`); **`POST`/`PUT`/`PATCH`/`DELETE` ⇒ 404** (Hermes-Wildcard-Fallback, gemessen) **oder 405, wenn der Plugin-Router den Mutations-Handler selbst registriert** — beides ist zu testen, die API bleibt strikt GET-only; **Origin-Gate nur im Cookie/OAuth-Pfad**: ein `Origin: http://evil.example` mit gültigem **Bearer**-Token liefert 200 (gemessen), ein Token-Origin-Schutz wird **nicht** behauptet; im Projekt-Plugin existiert der Mount nicht (Project-API nie importiert, gemessen).
13. **AC-13 (IC-2, IC-4 — Sync schreibt nicht nach `~/.hermes`, Negativ-Test):** *Given* ein Lauf auf einem Fixture-Home mit Sentinel unter `$HERMES_HOME`, *when* `sync.py` (inkl. `--check`, Test-Repo-Pfad) mit `hermes-plugin-export: true` läuft, *then* ist der Sentinel unverändert und es entstehen keine neuen oder geänderten Dateien unter `$HERMES_HOME`/`~/.hermes`; die Importsuche zeigt, dass `sync_pipeline.py`/`hermes_plugin.py` `hermes_plugin_install` nicht importieren; nur der separate Install-Befehl darf den Sentinel-Home-Bereich berühren.
14. **AC-14 (IC-7 — W0b-Feature-Exporte opt-in, inert, Provenance):** *Given* Default-Flags, *then* entstehen keine Rules-/Hooks-/MCP-/Projekt-Config-Referenzen und die Ausgabe ist byte-identisch (auch bei gesetzten Komponenten-Flags ohne Master ⇒ Warnung + kein Export); *given* Master + jeweiliges Flag, *then* entstehen die Referenzdateien + Manifest-Einträge mit `sha256`/Provenance, alle im `.agent-meta-managed`-Index, und keine Hermes-Runtime-Registrierung/erfundenen Seams werden aufgerufen; Reconcile/Prune/Rollback funktioniert je Feature.
15. **AC-15 (IC-13 — Trust/Path-Traversal/Containment):** *Given* Manifest-`files[]` mit `../x`, absolutem Pfad, Backslash oder Symlink-Escape, *then* lehnen Plugin-Validator und Install-Schritt ab (fail-closed/rc 1), kein Dateizugriff außerhalb Plugin-Root; *given* eine projekt-eigene Datei/ein Symlink im Writer-Ziel, *then* überspringt der Writer/warnt; `--force` hebt Symlink-Ablehnung nicht auf; Projekt-Plugin bleibt als untrusted gekennzeichnet.
16. **AC-16 (IC-6 — Rollen-Skills und Dual-Render-Schutz):** *Given* aktive Rollen, *when* der Plugin-Export mit `hermes-plugin-skills: true` läuft, *then* entsteht je Rolle `roles/agent-meta-<role>/SKILL.md` mit `name:agent-meta-<role>`; die Plugin-Persona ist für denselben Input byte-gleich zur `render_standalone_agent`-Persona (ohne dokumentierte Plugin-Flags), und `standalone/agents/**`-Goldens bleiben unverändert; `register(ctx)` ruft `ctx.register_skill` mit gültigen Namen/Pfaden; ungültige Namen/fehlende `SKILL.md` werden nicht registriert und sichtbar gemeldet.
17. **AC-17 (IC-8 — Fleet-Sichtbarkeit/Write-Grenze):** *Given* ein enrolled Projekt-Checkout mit aktivem Hermes-Provider, *when* der Heartbeat gebaut wird, *then* enthält `fleet-status-v1.providers` `"Hermes"` (String-Liste, kein Versions-/Installationsanspruch); `put-config` auf `plugins`/`hermes`/`hermes-plugin` wird durch `REMOTE_NEVER_WRITABLE` abgelehnt; ohne Hermes in `ai-providers` fehlt `"Hermes"`; `get-config`/Logs bleiben redigiert; kein neuer Netzwerk-Client im Plugin.
18. **AC-18 (IC-1, IC-2, IC-4, IC-5, IC-7 — Gesamt-Idempotenz/Determinismus):** *Given* ein konfiguriertes Opt-in-Projekt, *when* `sync.py` zweimal und danach der Install-Schritt zweimal laufen, *then* sind Projekt-Plugin-Dateien und Profil-Kopie byte-identisch, Manifest-`content-hash` stabil, `.agent-meta-managed`/`.agent-meta-install.json` unverändert, `--check` meldet keine Drift; *when* eine Option (Flag/Rolle) entfernt wird, *then* rollt der nächste Sync/Install die betroffenen managed Dateien konsistent zurück.

## 7. Offene Fragen + Risiken

### 7.1 Offene Fragen / Gates

| ID | Frage | Status / Führung in dieser Spec | fällig vor |
|---|---|---|---|
| **O19** | Runtime-Verhalten der quelltext-belegten Seams und des `requires_hermes`-Gates in einer laufenden Hermes-Installation (Install-/Trust-/Copy-Verhalten, `register(ctx)`/`register_skill`/`register_delegation_provider`/Commands/Dashboard-Mount, Exception-Verhalten, Load-Timeout, `plugin.yaml`-Pflichtfelder). | **AUSGEFÜHRT 2026-12-21 — `Status: TEILWEISE`, „W0b-Freigabe: ja"** (`docs/analysis/evidence/2026-12-15-hermes-runtime-probe.md`, Hermes 1.0.6 `bfc3c81c`, Docker). P1–P8 sind beantwortet; die Korrekturen K1–K10 sind in IC-1/IC-2/IC-4/IC-9/IC-11/IC-13/IC-14 und AC-6/AC-7/AC-12 eingearbeitet. **W1 ist weiterhin blockiert** an den O19-„Nicht geprüft"-Punkten: Laden im laufenden Gateway-Prozess, echter Dashboard-HTTP-Server/Port inkl. Cookie-/OAuth-Origin-Pfad, `plugins.isolation: host`, Katalog-/Netzwerk-Install. | vor W1-Start |

- **Concept-Entscheidungen O1–O18:** alle entschieden bzw. vorbelegt (O1/O18 `plugin_dir: .hermes/plugins` vorbelegt, endgültige Fixierung im Rahmen von O19; O2/O13 Copy als separater Install-Schritt gemäß User-Entscheidung 2026-12-15; O3 W0b breiter; O4 Legacy-Export; O5 Tier→Modell in Hermes-Config; O6 Dashboard W1 read-only; O7/O15 Fleet-Sprecher C1; O8 Hermes-Sektion never-writable; O9/O17 `>=0.23.6` + Fail-loud; O10 ActiveSet; O11 Quelltext-Probe erledigt; O12 Commands 1:1 W1; O14 PAL-Werte; O16 JSON-Manifest). Keine weiteren offenen OQs im Scope; einzige Spec-Präzisierungen (fest `HERMES_PLUGIN_NAME`, Manifest-`files[]`, kein `generated-at`) sind in Anhang B als Abweichungen dokumentiert.
- **Risiken (aus Concept §9, nicht neu erfunden):** R1 (`standalone.py`-Neutralisierung), R2 (Golden-Drift), R3 (Hermes-API-/Versionsdrift), R4 (Per-Profil-Staleness), R5 (fail-closed Registry/Drei-Datei-Invariant), R6 (Secrets in Fleet/Plugin), R7 (`hermes_export.py`-Kompatibilität), R8 (#877/#958-Abhängigkeit), R9 (Managed-Index vs. Hermes-State), R10 (Dashboard-Auth/CSRF), R11 (inaktive Rollen im Export), R12 (Doppelwirkung Rules/Hooks), R13 (Manifest-/YAML-Parsing), R14 (malformed Manifest/Plugin-Exception), R15 (false-verified PAL), R16 (Dual-Render-Drift), R17 (Fleet-`providers` ist String-Liste), R18 (Plugin-Trust/Code-Execution/Path-Traversal), R19 (Manifest-Staleness Projekt↔Profil), R20 (`model_range` vs. Ein-Tier-pro-Rolle), R21 (Commands 1:1-Mapping), R22 (`requires_hermes` fail-open). Minderungen wie im Concept; wirksamste Gates: AC-1/AC-2/AC-4/AC-7/AC-13/AC-15 + O19.
- **Was nur quelltext-belegt ist (`[Q]`, Runtime offen):** `register(ctx)`-Aufruf und `PluginContext`-Methoden (`plugins_loader.py:743-748`, `plugins_context.py`), `register_skill`-Signatur/Verhalten (`plugins_content.py:32-67`), `register_delegation_provider`/`DelegationProvider`-ABC/Registry (`plugins_context.py:974-975`, `agent/delegation_provider.py:45-125`, `agent/delegation_registry.py:28,38-41,110-148`), `register_command`/`register_cli_command` (`plugins_context.py:529-570`), `register_hook`/`VALID_HOOKS` (`:841-843`, `hermes_cli/plugins.py:114-210`), `requires_hermes`-Key/Parse/Gate/Fail-open (`plugins_manifest.py:33-41,489-513,590-620`), Load-Skip (`plugins_loader.py:704-712`), Katalog-Abbruch (`plugins_cmd_catalog.py:335-355`), Install-Ziel `$HERMES_HOME/plugins/<name>` (`plugins_cmd.py:283-285`), Loader `spec_from_file_location` (`plugins_loader.py:943-975`), Installer-Symlink-Ablehnung (`plugins_cmd_install.py:548-555`), Dashboard-Mount/API-Datei (`web_server_dashboard.py:1305-1326,1483-1486,526-638`), Config-Writer `atomic_config_write`/`save_config`/`ConfigStore.set_key`/`HERMES_HOME/config.yaml` (`config.py:1761/2086`, `config_store.py:377`, `home_layout.py:172-174`), Version-Auflösung (`version_info.py:1-7,262-274`). Alles andere an Hermes-Verhalten (Startup-Exception, Dispatch, Trust/Consent, Hot-Mount, Load-Timeout) ist **Runtime-ungeprüft (`[R-O19]`)**.
- **O19-Nachtrag (2026-12-21):** Von den oben genannten Punkten sind Install/Copy/Trust (`P1a`–`P1e`), Seam-Registrierung (`P2a`), Validate/Doctor (`P2b`), Exception-Rollback (`P2c`), Load-Deadline 10 s (`P2d`), Manifest-Gate/Fail-open (`P3`), Fail-loud-Guard (`P4`), Projekt-Plugin-env-Gate (`P5`), Delegation-Routen (`P6`), fehlende Hermes-Staleness (`P7`) und der Dashboard-Mount in-process (`P8`) in **Hermes 1.0.6** gemessen. **Nicht** gemessen: Gateway-Load im laufenden Prozess, echter HTTP-Port/Reverse-Proxy, Cookie-/OAuth-Origin-Pfad, `isolation: host`, Katalog-Install/Update/Auto-Update, weitere Seams (`register_tool`, `register_hook`, `register_middleware`, `register_context_engine`, `register_platform`) und der Mehrprofil-Pfad. Diese Restliste bleibt `[R-O19]` und blockiert W1.

## Anhang A — Belegtabelle

Anker in dieser Session gelesen (Arbeitsbaum, 2026-12-15; `[REPO]`) bzw. aus Concept/Evidenz übernommen (`[Q]` = hermes-agent `@6cef38a0`; `[C]` = Concept). Zeilennummern beziehen sich auf den jeweils genannten Stand.

| Anker | Geprüfter Inhalt | Belegart |
|---|---|---|
| `docs/concepts/2026-12-14-hermes-plugin-and-provider-concept.md:1-14,294-386,416-467` | Rev. 5/6, O1–O19, §6a/§6b/§6c, H1–H8, R1–R22 | `[C]` |
| `docs/analysis/evidence/2026-12-14-hermes-source-probe.md:16-28,38-51` | Messmatrix, Nicht-geprüft, Folgen (O19, Fail-open, Copy-Fallback, Config-Writer) | `[Q]` |
| `docs/analysis/evidence/2026-12-14-hermes-source-probe-logs/INDEX.md:32-149` | `plugin.yaml`/`requires_hermes`, `register(ctx)`, Register-Seams, Install/Trust/Pfad, Delegation-ABC, Manifest-Pfadverhalten | `[Q]` |
| `config/ai-providers.yaml:396-400` | Antigravity-`plugin_dir`-Muster (`.agents/plugins`), capability-gated | `[REPO]` |
| `config/provider-capabilities.yaml:419-479` | PAL-Struktur, Opt-in-/Mechanics-Flags, IC-09-Beispiele | `[REPO]` |
| `config/provider-bootstrap.yaml:17-24,112-118` | Bootstrap-Struktur, KimiCode-Muster (`file-based`/`action: none`) | `[REPO]` |
| `config/delegation-syntax.yaml:9-30,32-57` | Fanout-Kapazitätsregel, `parallel_start`/`fanout_start`, `delegate`-Muster | `[REPO]` |
| `scripts/lib/config.py:1479-1509` | `_validate_providers` fail-closed gegen Registry | `[REPO]` |
| `scripts/lib/providers.py:908-930` | `provider_capability_flag_enabled` strikt bool; `registered_provider_names` Union | `[REPO]` |
| `scripts/lib/plugin_export.py:1-66,80-92,360-387,404-565` | Managed-Plugin-Muster: Flags, `plugin_name`, `desired`, Reconcile/Prune/Rollback/Dry-Run, `safe_path`/`write_atomic` | `[REPO]` |
| `scripts/lib/sync_pipeline.py:1961-1980` | Provider-Loop-Hookpoint nach Commands/Snippets/External Skills | `[REPO]` |
| `scripts/lib/cli_commands.py:452-478` | Test-Repo-Pfad mit `sync_plugin_export` | `[REPO]` |
| `scripts/lib/io.py:468,585,824` | `write_atomic`, `is_unchanged`, `safe_path` | `[REPO]` |
| `scripts/lib/standalone.py:85-159,457-522` | Neutralisierung, `render_standalone_agent`, Scope-Hinweis | `[REPO]` |
| `scripts/hermes_export.py:1-43,124-138` | Legacy-Skillpack, `manifest.yaml` `hermes-skillpack` `0.1.0`, Skill-Namen `agent-meta-<role>`, Trust-/Install-Hinweis | `[REPO]` |
| `scripts/sync.py:873-877,1397-1403` | Flat-Flag-Konvention (`--render-standalone`), Dispatch | `[REPO]` |
| `scripts/lib/model_resolution.py:517-532,584-623` | `_model_range_bracket`, `_clamp_tier_by_model_range` (Overrides/`ignore-tiers`) | `[REPO]` |
| `docs/adr/0010-model-range-tier-clamp.md:27-58` | P1–P5 `model_range`-Tier-Klemme, Empfehlungstabelle | `[REPO]` |
| `scripts/lib/fleet_client.py:43-49,62-92,116-139,848-850` | Fleet-State/Audit/Sync-Status, `FLEET_WRITE_GATE`, `REMOTE_WRITE_ALLOWLIST`, `REMOTE_NEVER_WRITABLE` (enthält `plugins`), Settings fail-closed, Read-Handler | `[REPO]` |
| `scripts/lib/fleet_protocol.py:194-200` | `fleet-status-v1`-Schema mit `providers` (String-Array ≤32) | `[REPO]` |
| `tests/test_provider_three_file_invariant.py:37-41,100-179` | Drei-PAL-Invariant, AC-15/24/25 (skills/artifact-validation/mcp-remote-transport) | `[REPO]` |
| `tests/test_capability_keys_ic09.py:70-132` | IC-09-Pflichtkeys, `surface_verified_state`, `test_roster_in_harness_spec_values` | `[REPO]` |
| `tests/conftest.py:50-78` | `ALL_PROVIDERS` aus Registries, kein Fallback | `[REPO]` |
| `tests/test_topology_capability_invariant.py:89-114` | Topologie-Struktur-Invarianten (AC-13/15) | `[REPO]` |
| `docs/specs/2026-10-11-context-profiles-spec.md:2598` | Q29: Hermes-Eintrag + IC-09-Keys + ActiveSet-Konsum | `[REPO]` |
| `docs/superpowers/plans/2026-11-11-phase-g-provider.md:35,60,78` | G-N1/Option A, Task 0b/8-Historie | `[C]` |
| `docs/specs/2026-12-14-project-roles-958-spec.md:1-18` | Format-Vorbild Spec-Kopf/Status `PROPOSED` | `[REPO]` |
| `hermes_cli/plugins_loader.py:743-748,943-975` | `register(ctx)`-Aufruf, Laden via `spec_from_file_location(manifest.path)` | `[Q]` |
| `hermes_cli/plugins_content.py:32-67` | `register_skill`-Signatur, `<plugin>:<name>`, Fehlerfälle | `[Q]` |
| `hermes_cli/plugins_context.py:529-570,841-843,974-975` | `register_cli_command`, `register_command`, `register_hook`, `register_delegation_provider` | `[Q]` |
| `hermes_cli/plugins_manifest.py:33-41,43,163-202,363-423,464-468,489-513,590-620` | Known-Fields, `manifest_version` 2, Parse, `requires_hermes`-Gate/Fail-open, `running_hermes_version` | `[Q]` |
| `hermes_cli/plugins_cmd.py:283-285,288-313` | Ziel `$HERMES_HOME/plugins/<name>`, `_sanitize_plugin_name` | `[Q]` |
| `hermes_cli/plugins_cmd_install.py:518,548-555,561,654` | Install-Kopie, Symlink-Slot-Ablehnung, Manifest-Check | `[Q]` |
| `hermes_cli/web_server_dashboard.py:526-638,1305-1326,1447-1452,1483-1486` | Dashboard-API-Datei/relpath, Mount `/api/plugins/<name>/`, Project-Backend-`api` nie importiert | `[Q]` |
| `agent/delegation_provider.py:45-125` | `DelegationProvider`-ABC, `route_task`, `ROUTE_KEYS`, `DelegationRouteError` | `[Q]` |
| `agent/delegation_registry.py:28,38-41,110-148` | `DEFAULT_BACKEND`, `delegation.backend`, fail-closed Registry | `[Q]` |
| `hermes_cli/version_info.py:1-7,262-274` | Versions-Auflösung `install-stamp.json` → Git → `unknown` | `[Q]` |
| `hermes_cli/home_layout.py:172-174`; `hermes_cli/config.py:1761,2086`; `config_store.py:377` | `HERMES_HOME/config.yaml`, belegte Config-Writer (`atomic_config_write`, `save_config`, `ConfigStore.set_key`) | `[Q]` |
| `hermes_cli/plugins_discovery.py:198-215` | Projekt-Scan `Path.cwd()/.hermes/plugins` env-gated (`HERMES_ENABLE_PROJECT_PLUGINS`) | `[Q]` |
| `plugin-catalog/README.md:143,310-312` | `requires_hermes`-Floor `>=0.23.6`, „never newer than current release“ | `[Q]` |
| `hermes_cli/plugin_validate.py:106-118` | Pflichtfelder `name, version, description` | `[Q]` |

## Anhang B — Trace

`spec-id: SPEC-hermes-plugin-provider`

- **Concept:** `CONCEPT-hermes-plugin-provider` (`docs/concepts/2026-12-14-hermes-plugin-and-provider-concept.md`, Rev. 5 + Rev. 6-O2-Präzisierung, `PROPOSED`). Übernommen: Empfehlung D2, H1–H8, O1–O18, O19 als Gate, R1–R22, Wellen W0a/W0b/W1/W2, §6a-PAL-Werte, §6b-Manifest-Pfadvertrag, §6c-Threat-Model.
- **Evidenz:** `docs/analysis/evidence/2026-12-14-hermes-source-probe.md` + `…-logs/INDEX.md` (hermes-agent `@6cef38a0`, post-v0.23.6). Quelltext-Probe O11 ist abgeschlossen; Runtime-Probe O19 bleibt offen und ist als Gate vor W0b-Ausführung geführt.
- **User-Entscheidungen 2026-12-15 eingearbeitet:** O2-Grenze (separater Install-Schritt/Befehl, Sync schreibt nicht nach `~/.hermes`) → IC-4/IC-13/AC-13; O3 (Rules/Hooks/MCP/Projekt-Config W0b, DoD/Status W1) → IC-7/W0b-5; O12 (Commands 1:1 in W1) → IC-10; O9/O17 (`>=0.23.6` + Fail-loud) → IC-11/IC-14; O13 (Copy als separater Install-Schritt, Manifest `version`+`content-hash`) → IC-3/IC-4; O18 (`plugin_dir: .hermes/plugins`) → IC-1/IC-2; O19 (offenes Runtime-Gate, Quelltext-Probe W0a als Evidenz zitiert) → Abschnitt 7.
- **Spec-Präzisierungen/Abweichungen (dokumentiert):**
  1. **Install-CLI als eigenes Skript** `scripts/hermes_plugin_install.py` (statt `sync.py --install-hermes-plugin`), weil `scripts/sync.py` Flat-Flags nutzt und ein Sync-Flag die O2-Grenze verwischen würde; die Sync-Fläche bleibt frei von `~/.hermes`-Schreibpfaden (AC-13).
  2. **Plugin-Name fest `agent-meta`** (`HERMES_PLUGIN_NAME`) statt Projekt-Slug, damit `agents_dir`/`skills_discovery_dirs`/`plugin_dir` statische Registry-Koordinaten bleiben und der Profil-Slot `$HERMES_HOME/plugins/agent-meta` stabil ist; Concept-Skizze `HermesManifestRef.plugin_name = "agent-meta"` wird damit konkretisiert. Mehrere Projekte im selben Hermes-Profil teilen den Slot bewusst (Profil-Isolation).
  3. **Manifest um `files[]` (Pfad/sha256/bytes) ergänzt** und **`generated-at` weggelassen**, um Installations-/Integritätsprüfung und Byte-Determinismus (Idempotenz AC-4/AC-18) zu gewährleisten; Concept §6b nannte `generated-at` nur skizzenhaft.
  4. **`plugin.yaml` minimal** (`name`, `version`, `description`, `manifest_version: 2`, `requires_hermes: ">=0.23.6"`), nur belegte Keys; weitere Pflichtfelder werden ausschließlich über O19 ergänzt.
  5. **Legacy-`hermes_export.py`-ActiveSet-Abweichung** (ohne Projektkontext bleibt bisherige Rollenmenge) explizit in IC-12/AC-9 dokumentiert.
  6. **W1-Flag `hermes-plugin-dashboard`** (strikt bool, Default `false`, inert ohne Master) für die Dashboard-API ergänzt; im Concept ist nur der W1-Dashboard-Vertrag (O6) festgelegt, nicht der Flag-Name.
- **Nicht Teil dieses Ankers:** #877/#958-Inhalte, C2/C3-Fleet-Bausteine, physische Skill-Pack-Neugestaltung, `hermes_export.py`-Formatbump, Hermes-Profil-/Runtime-Config-Zugriff, Modell-Mapping/Presets.
- **Gate:** Gate 1 (Spec + Plan `APPROVED`) ist am 2026-12-20 durch User-Entscheidung geschlossen; W0b-Umsetzung erst nach O19-Evidenz (Abschnitt 7.1); Plan-Task 0 schreibt die Pflicht-ADRs H1/H2/H4/H7/H8 (Abschnitt 4).
