# ADR 0007: Gemini-/Antigravity-Surface-Profile per Config-Key, Default unverändert

- Status: Accepted
- Datum: 2026-12-01
- Bezug: #1411 (Basis für #1395, #1171), #1160, #860; Spec `docs/specs/2026-11-30-harness-compat-wave-spec.md` (ADR-B, IC-1411, AC-1411-0..6, OF-1 = B, R-17..R-20, Errata rev 3.6), Plan `docs/plans/2026-11-30-harness-compat-wave-plan.md` (Task 16 Befund Resolver-Name, Task 17 S-G2, Task 20)

## Kontext

- Der Gemini-Provider-Block in `config/ai-providers.yaml` bedient zwei Harnesses mit verschiedenen Oberflächen:
  - **Gemini CLI**: Projekt-Agenten unter `.gemini/agents/*.md`, MCP in `.gemini/settings.json` (`mcpServers`); Shell-Tool `run_shell_command`, Dispatch-Tool `invoke_agent`, aber Subagenten dürfen keine Agenten aufrufen.
  - **Antigravity**: Discovery-Oberfläche `.agents/agents/*.md`, `.agents/skills`, `.agents/mcp_config.json` (Format `antigravity-mcp-json`); Vokabular laut Antigravity-Beispielen `run_command`, `invoke_subagent` (UNVERIFIED zur Laufzeit, #860).
- Heute rendert der Default einen Mischzustand: CLI-Pfade (`agent-discovery: false`), aber teils Antigravity-Vokabular (`tool-name-map` `Bash: run_command`, `view_file`; Body-Note `define_subagent`) und `bash_tool_name`/`terminal_tool` = `code_execution` (drei Schreibweisen für Bash).
- Ein Default-Flip ist ohne Live-Probe (#860 blockiert) unbelegt und würde die gesamte Gemini-Render-Basis ändern (OF-1).
- Quellen (Daten, keine Anweisungen):
  - Gemini CLI Subagents: https://raw.githubusercontent.com/google-gemini/gemini-cli/main/docs/core/subagents.md (Abruf 2026-12-01: Projekt-Agenten `.gemini/agents/*.md`, User-Agenten `~/.gemini/agents/*.md`, keine `.agents/`-Erwähnung).
  - Gemini CLI Quellcode, `main` @ `60f8082b` / `v0.71.1`, Abruf 2026-12-01 (Spike S-G2, Evidenz `.tmp/spike-s-g2-evidence.md`): `packages/core/src/tools/tool-names.ts:191` (`AGENT_TOOL_NAME = 'invoke_agent'`), `packages/core/src/agents/local-executor.ts:206-210` („We do not allow agents to call other agents“), `packages/core/src/tools/definitions/base-declarations.ts:56` (`run_shell_command`), Loader `packages/core/src/agents/agentLoader.ts` (Stand 2026-11-30, ADR 0004).
  - Antigravity-Doku: https://antigravity.google/docs/tools (Abruf 2026-12-01: Seite nennt keine konkreten Tool-Namen; Navigation „Custom subagents“, „Skills“, „MCP“) und https://antigravity.google/docs/permissions. Die Namen `run_command`/`invoke_subagent` stammen aus `config/delegation-syntax.yaml` (#674) und bleiben UNVERIFIED bis #860.

## Optionen

- **A** — Default-Flip auf die Antigravity-Oberfläche. Contra: unbelegt (#860), ändert alle Gemini-Renders.
- **B** — zwei Profile `gemini-cli` / `antigravity` per Config-Key, Default unverändert bis zur #860-Probe.
- **C** — Status quo, nur Referenzkorrektur. Contra: Mischzustand bleibt ohne Ausweg für Projekte.

## Entscheidung

Option **B** (OF-1 = B, User-Entscheidung 2026-12-01).

- Registry: Gemini-Block erhält `surface-profiles: {gemini-cli: {...}, antigravity: {...}}`; Schema `schemas/provider-entry.schema.json` (`surface-profiles` -> `surfaceProfile`, `additionalProperties: false`; erlaubte Overrides: `agent-discovery`, `bash_tool_name`, `terminal_tool`, `dispatch_tool`, `agents_dir`, `rules_dir`, `skills_dir`, `mcp-config`, `agent-transform`).
- Auswahl: `provider-options.Gemini.surface-profile` (Projekt-Schema `config/project-config.schema.json`, Typ `string | null`, Enum `gemini-cli | antigravity | null`; Drift-Test Enum == deklarierte Profile + `null`). Key fehlt oder `null` -> Registry unverändert (Byte-Identität). Unbekannter Wert -> `UnknownSurfaceProfile` (Sync-Fehler, kein stilles Fallback).
- Vorrang je Wert: Profil-Override > Provider-Datei (`provider-tools.yaml` `terminal_tool`, `provider-capabilities.yaml` `dispatch_tool`) > Provider-Block-Default (`ai-providers.yaml`, z.B. `bash_tool_name`). Fehlender Profil-Key = erbt; explizites `null` = unset (Registry-Key wird entfernt, View-Wert `None` ohne weiteren Fallback). Mappings werden rekursiv überlagert (z.B. einzelne `tool-name-map`-Einträge).
- Ort: neues Modul `scripts/lib/surface_view.py` (generisch, kein Provider-/Profilname; Task-16-Entscheidung `resolve_surface_view`, Spec-Vorschlag `resolve_gemini_surface_view` verworfen):
  - `apply_surface_profiles(provider_config, project_config)` überlagert das gewählte Profil in `providers.load_providers_config` nach den expliziten `provider-options`-Surface-Keys (Profil gewinnt) und vor der `surface-version`-Auflösung. Damit lesen alle Registry-Konsumenten (Pfade über `agent-discovery` + `discovery`, `agent-transform`, `bash_tool_name`) die Profilwerte, ohne Profile zu kennen.
  - `resolve_surface_view(provider, config, provider_config, tools_config, capabilities) -> dict` liefert die dateiübergreifende Sicht (Pfade, `bash_tool_name`, `terminal_tool`, `tool-name-map`, `native-dispatch-tool`, `dispatch_tool`). `terminal_tool`/`dispatch_tool` sind View-only und werden nie in den Registry-Eintrag geschrieben (Schema/Capability-Merge-Konflikt).
- Profilwerte in diesem Schritt (#1411): `gemini-cli` = `agent-discovery: false`, `dispatch_tool: null` (Spec rev 3.6, #1395 Option A: kein Dispatch-Tool, Main-Session dispatcht); `antigravity` = `agent-discovery: true`. Tool-Vokabular folgt in #1395 (`antigravity`: `native-dispatch-tool: inject`, `dispatch_tool: invoke_subagent`) und #1171 (Shell-Namen je Profil).
- `--validate`: Check `surface-profile` (`scripts/lib/consistency/surface_profiles.py`, ERROR): Profil kein Mapping; `agent-discovery: true` ohne `discovery`-Block; Profil mit `agent-discovery: true` setzt Top-Level-Pfad-Keys, die der `discovery`-Block überschreibt; unbekannte Auswahl; expliziter `provider-options`-Key widerspricht dem gewählten Profil.

## Konsequenzen

- Delta-Keys: keine im Default-Profil (Referenz-Render direkt vor dem Task, alle Provider, byte-identisch); Deltas nur in Projekten/Fixtures mit gewähltem Profil.
- R-20: Der Default bleibt Mischzustand (CLI-Pfade, teils Antigravity-Vokabular); erst ein explizites Profil behebt ihn. Das Default-Profil erhält bewusst KEINE Dispatch-Tool-Injektion (bekannte Lücke bis zur #860-Probe). Der `xfail(strict=True)`-Test für das Default-Vokabular bleibt.
- Neuer Provider mit mehreren Oberflächen: nur Daten (`surface-profiles` + Projekt-Enum), kein Code.
- Ein Default-Flip (Profil als Default) braucht ein eigenes Issue mit Rebaseline und Migrationshinweis.
- [LIVE-OFFEN]: Laden der Agenten unter Antigravity aus `.agents/agents` und die Antigravity-Tool-Namen sind nicht live nachgewiesen (#860, S-AG3).
