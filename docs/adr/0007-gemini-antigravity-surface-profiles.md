# ADR 0007: Gemini-/Antigravity-Surface-Profile per Config-Key, Default unverändert

- Status: Accepted
- Datum: 2026-12-01
- Bezug: #1411 (Basis für #1395, #1171), #1160, #860, #1432 (Nachtrag 2026-12-19); Spec `docs/specs/2026-11-30-harness-compat-wave-spec.md` (ADR-B, IC-1411, AC-1411-0..6, OF-1 = B, R-17..R-20, Errata rev 3.6), Plan `docs/plans/2026-11-30-harness-compat-wave-plan.md` (Task 16 Befund Resolver-Name, Task 17 S-G2, Task 20)

## Kontext

- Der Gemini-Provider-Block in `config/ai-providers.yaml` bedient zwei Harnesses mit verschiedenen Oberflächen:
  - **Gemini CLI**: Projekt-Agenten unter `.gemini/agents/*.md`, MCP in `.gemini/settings.json` (`mcpServers`); Shell-Tool `run_shell_command`, Dispatch-Tool `invoke_agent`, aber Subagenten dürfen keine Agenten aufrufen.
  - **Antigravity**: Discovery-Oberfläche `.agents/agents/*.md`, `.agents/skills`, `.agents/mcp_config.json` (Format `antigravity-mcp-json`); Vokabular laut Antigravity-Beispielen `run_command`, `invoke_subagent` (UNVERIFIED zur Laufzeit, #860).
- Heute rendert der Default einen Mischzustand: CLI-Pfade (`agent-discovery: false`), aber teils Antigravity-Vokabular (`tool-name-map` `Bash: run_command`, `view_file`; Body-Note `define_subagent`) und `bash_tool_name`/`terminal_tool` = `code_execution` (drei Schreibweisen für Bash).
- Ein Default-Flip ist ohne Live-Probe (#860 blockiert) unbelegt und würde die gesamte Gemini-Render-Basis ändern (OF-1).
  **Stand 2026-12-19 (überholt, siehe Nachtrag):** #860 ist am 2026-12-14 als geschlossen geführt, die Runtime-Evidenz liegt vor (`docs/analysis/evidence/2026-12-14-runtime-antigravity-gates.md`, `agy` 1.5.30: G-1/H2/H3 PASS, G-2/G-3 TEILWEISE, G-7 nicht ausführbar). Unbelegt sind damit nur noch die dort offenen Gates, nicht mehr „der Flip als Ganzes“; die Aussage zur Render-Basis (OF-1) gilt unverändert.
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

Ergänzung 2026-12-19 (#1432): Das **Zielprofil** ist `antigravity`; die Mechanik von Option B bleibt unverändert. Der Registry-Default wird nicht in diesem Amendement umgestellt, sondern in einem separaten Flip-PR nach den im Nachtrag gelisteten Gates.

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
- Ein Default-Flip (Profil als Default) braucht ein eigenes Issue mit Rebaseline und Migrationshinweis. — Dieses Issue ist #1432; die Zielprofil-Entscheidung ohne Flip steht im Nachtrag 2026-12-19.
- [LIVE-OFFEN]: Laden der Agenten unter Antigravity aus `.agents/agents` und die Antigravity-Tool-Namen sind nicht live nachgewiesen (#860, S-AG3).
  **Stand 2026-12-19 (teilweise aufgelöst):** Das Laden aus `.agents/agents` ist live nachgewiesen (G-1 PASS, `docs/analysis/evidence/2026-12-14-runtime-antigravity-gates.md`); `.gemini/agents/*.md` wird auf dieser Oberfläche nicht gelistet. Die Tool-Namen sind über die Registry-Mitgliedschaftsmessung belegt und das Mapping auf Registry-Namen ist umgesetzt (`#1577`, `docs/analysis/evidence/2026-12-14-antigravity-tool-registry-probe.md`); offen bleiben G-3, G-7, `invoke_subagent`-Dispatch, Agent-zu-Agent-Restriktion und das Berechtigungsmodell (Gate-Tabelle im Nachtrag).

## Nachtrag (2026-12-19): Zielprofil `antigravity`, Default-Flip gestaffelt (#1432)

Anlass: #1432 („Default-Flip nach #860“). Die Runtime-Evidenz vom 2026-12-14
(`docs/analysis/evidence/2026-12-14-runtime-antigravity-gates.md`, `agy` 1.5.30) ersetzt die
Annahme „Flip unbelegt“ aus dem Kontext vom 2026-12-01 durch eine gemessene Gate-Liste.
User-Entscheidung 2026-12-19: **Zielprofil ist `antigravity`, der Default bleibt in diesem
Amendement unverändert** (gestaffelter Flip). Dieses Amendement entscheidet nur das Ziel; es
flippt nichts.

### Entscheidung

1. **Zielprofil = `antigravity` (gestaffelt).** `antigravity` ist der Zustand, auf den die
   Gemini-Oberfläche zuläuft. Er wird hier nicht zum Registry-Default.
2. **`gemini-cli` bleibt wählbar.** Beide Profile bleiben im Enum
   (`config/project-config.schema.json`, `surface-profile`: `gemini-cli | antigravity | null`) und
   in `surface-profiles`. Kein Profil wird entfernt, umbenannt oder stillschweigend als deprecated
   geführt; ein Projekt mit `surface-profile: gemini-cli` behält sein Rendering unverändert.
3. **Oberflächen-Zuordnung** (löst den Widerspruch „`.gemini/` ist kein Profilmarker“):
   - `.gemini/` = **Gemini-CLI-Oberfläche**: Agenten `.gemini/agents`, Commands `.gemini/commands`,
     Hooks `.gemini/hooks` mit Registrierung in `.gemini/settings.json` (Profil `gemini-cli`,
     `hook_protocol: gemini-cli-settings-json`).
   - `.agents/` = **Antigravity-Oberfläche**: Agenten `.agents/agents`, Skills `.agents/skills`,
     MCP-Config `.agents/mcp_config.json`, Hooks `.agents/hooks`.
   - `.agents/hooks.json` ist für `antigravity` **nativ** (gemessen: H2 cwd = Verzeichnis von
     `hooks.json`, H3 Matcher `*` feuert). `.gemini/hooks` + Adapter sind die `gemini-cli`-Seite.
   - Ein Verzeichnis `.antigravity/` existiert nicht. Der Profilname benennt das Produkt, nicht den
     Pfad; `.gemini/` bleibt als CLI-Raum bestehen.
4. **Default unverändert.** Der Gemini-Block in `config/ai-providers.yaml` behält
   `agent-discovery: false`, `hook_protocol: antigravity-hooks-json`,
   `hooks_config_file: .agents/hooks.json` und `hook_product: gemini-cli`. Der Mischzustand (R-20)
   samt dokumentierter `hook-target`-Ausnahme („Hook-Ziel pro Surface-Profil“,
   `docs/providers/gemini-cli.md`) bleibt bis zum Flip-PR bestehen.

### Flip-Vorbedingungen (separater PR, nicht Teil dieses Amendements)

| Gate | Stand 2026-12-19 | Beleg |
|---|---|---|
| G-1 Discovery `.agents/agents` | PASS (flache Datei **und** `<name>/agent.md`; `.gemini/agents/*.md` leer) | Evidenz, Messmatrix G-1 |
| G-2 Tool-Vokabular | TEILWEISE, Mapping auf Registry-Namen umgesetzt (#1577); kein erneuter Live-Lauf des gerenderten Agents | Evidenz G-2/D-2; `docs/analysis/evidence/2026-12-14-antigravity-tool-registry-probe.md` |
| H2 Hook-cwd, H3 Matcher `*` | PASS | Evidenz, Messmatrix H2/H3 |
| **G-3 Model-Tier** | TEILWEISE — 5 von 7 gelistet, `model flash` Exit 1 | Evidenz, Messmatrix G-3 |
| **G-7 MCP-Laden** | NICHT AUSFÜHRBAR (Runtime) — D-3: `url` ist der erforderliche Key, `serverUrl` nur „legacy … also accepted“, Legacy-HTTP+SSE nicht unterstützt | Evidenz G-7/D-3 |
| **`invoke_subagent`-Dispatch** | UNVERIFIED — Tool-Name in der Registry akzeptiert, Dispatch-Verhalten nicht gemessen | Evidenz (Registry-Probe); `ai-providers.yaml`, Profil `antigravity` |
| **Agent-zu-Agent-Restriktion** | offen (S-AG3): Antigravity-Restriktion nicht geprüft | Kontext, Quellenzeile `local-executor.ts:206-210` (nur für die CLI belegt) |
| **Berechtigungsmodell** | offen: `https://antigravity.google/docs/permissions` nicht gegengeprobt | — |

Der Flip-PR umfasst zusätzlich:

- **Rebaseline:** AC-01 (`tests/fixtures/ac01-baseline/hashes.json`), `.meta-config/generated-file-hashes.json`,
  Render-Goldens (`tests/fixtures/topology-golden/*.gemini.md`) und `standalone/`, soweit betroffen.
- **CHANGELOG-Migrationshinweis:** Pfadwechsel für Zielprojekte auf der `.gemini/*`-Oberfläche
  (Agenten, Commands, Skills, Hooks) inklusive der Hook-Registrierungsdatei.
- **`xfail(strict)`-Umwandlung:** `tests/test_gemini_tool_vocabulary_consistency.py` wird vom
  erwarteten `xfail(strict=True)` zum grünen Vertrag — keine Lockerung, kein `skip`.

### Sequenzierung (Stand 2026-12-19)

| Abhängigkeit | Status | Wirkung |
|---|---|---|
| #1427 (geteilte `.agents/skills`; Spec-Zwang „#1427 landet zuerst“) | CLOSED 2026-12-06, umgesetzt via #1473 | Zwang erfüllt |
| #1430 (`gemini-cli` schreibt Hooks nach `.agents/hooks.json`) | CLOSED 2026-12-10 | `gemini-cli`-Profil mit eigenem Hook-Writer vorhanden |
| #860 (Antigravity-Runtime-Probe) | CLOSED 2026-12-14 | Evidenz verfügbar |
| #1160 (Zielplattform CLI vs. Antigravity) | CLOSED 2026-12-04 | Vorgängerfrage beantwortet |

Kein harter Blocker für dieses Amendement. Der Flip bleibt an die Gate-Tabelle gebunden, nicht an
ein offenes Issue.

### Konsequenzen des Nachtrags

- **Delta: nur Doku.** Keine Änderung an `config/ai-providers.yaml`, `schemas/`, `scripts/` oder `tests/`.
- `gemini-cli` bleibt ein vollständig gerendertes Profil — aber weiterhin ohne Live-Messung
  (Quellenbeleg v0.71.1, Kontext oben).
- Die Aussage „Ein Default-Flip braucht ein eigenes Issue mit Rebaseline und Migrationshinweis“
  (Konsequenzen) ist mit #1432 adressiert; der Flip selbst bleibt offen.
