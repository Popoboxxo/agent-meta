# ADR 0004: Gemini-Fremd-Keys im Frontmatter — Strip über `frontmatter_strip_fields` plus `--validate`-Allowlist

- Status: Accepted
- Datum: 2026-12-01
- Bezug: #1418, Spec `docs/specs/2026-11-30-harness-compat-wave-spec.md` (ADR-A, IC-1418, AC-1418-1..7, OF-10 = B, OF-11 = A, OF-12 = a, R-8, R-14), Plan `docs/plans/2026-11-30-harness-compat-wave-plan.md` (Task 6 Key-Inventar, Task 7)

## Kontext

Der Agent-Loader der Gemini CLI prüft das Frontmatter strikt gegen eine feste Key-Liste. Der Default-Render `.gemini/agents/*.md` enthielt vor #1418 die agent-meta-eigenen Buchhaltungs-Keys `version` und `generated-from` (je 72 von 72 Dateien im ac01-Render), `hint` und `prompt_mode` (je 71) sowie im Self-Host `based-on` (7 Platform-Overrides) (Key-Inventar Plan Task 6). `reference_standards` wird bereits über `FRONTMATTER_STRIP_DEFAULTS` entfernt.

Es gibt zwei Strip-Kanäle mit unterschiedlicher Semantik:

| Kanal | Ort | Wirkung |
|---|---|---|
| `frontmatter_strip_fields` (Provider) / `provider-options.<P>.frontmatter-strip-fields` (Projekt) | `providers.resolve_frontmatter_strip_fields` -> `provider_transform.transform_agent_content_for_provider` -> `frontmatter.build_frontmatter(strip_fields=...)` | entfernt die Keys und bewahrt ihre Werte im Kommentar `<!-- agent-meta-provenance: k=v ... -->` (#505) |
| `agent-transform.strip-fields` | `provider_transform._apply_agent_transform` -> `_remove_frontmatter_fields` | entfernt die Keys **ohne** Provenance |

OpenCode kennt `agent-transform.allowed-fields`/`reject-fields`; das ist reine Validierung und nur auf der v2-Surface aktiv.

## Optionen

- **(a)** Gemini-`frontmatter_strip_fields` um `version, hint, prompt_mode, generated-from, based-on` erweitern, dazu ein Check-Key `agent-transform.validate-allowed-keys` für `--validate`. Pro: kleinster Diff, vorhandener Kanal, Provenance bleibt erhalten, andere Provider bleiben byte-identisch. Contra: Blacklist — neue Fremd-Keys rutschen durch den Strip; das fängt der `--validate`-Check.
- **(b)** `allowed-fields` von Validierung auf Emission ausweiten und auf Gemini übertragen. Contra: ändert die OpenCode-Semantik (v2-Output-Risiko); die OpenCode-Liste enthält absichtlich Fremd-Keys.
- **(c)** neuer Emissions-Key `frontmatter-allowlist`. Contra: dritter, überlappender Key.

## Entscheidung

Option **(a)** (OF-12 = a, User-Entscheidung 2026-12-01):

- `config/ai-providers.yaml`, Gemini: `frontmatter_strip_fields: [version, hint, prompt_mode, generated-from, based-on]`. `agent-transform.strip-fields` bleibt unverändert und wird für diese Keys nicht genutzt.
- `agent-transform.validate-allowed-keys: [kind, name, description, display_name, tools, mcp_servers, model, temperature, max_turns, timeout_mins]` — nur Check, nie Emission. Quelle: `google-gemini/gemini-cli`, `packages/core/src/agents/agentLoader.ts` (https://github.com/google-gemini/gemini-cli/blob/main/packages/core/src/agents/agentLoader.ts, Branch main, Stand 2026-11-30 laut Spec; code-hergeleitet, nicht live getestet).
- `--validate` meldet `foreign-frontmatter-key` (Severity ERROR, Exit ≠ 0) für jeden gerenderten Agenten eines aktiven Providers mit `validate-allowed-keys`, dessen Frontmatter einen anderen Key trägt, und für jeden Keep-Listen-Eintrag (Projekt `provider-options.<P>.frontmatter-keep-fields`, Registry `frontmatter_keep_fields`), der nicht in der Allowlist steht. Modul: `scripts/lib/consistency/foreign_frontmatter_keys.py`; Aufruf in `cli_commands._handle_validate`.
- Projekte können die Allowlist über `provider-options.Gemini.validate-allowed-keys` ersetzen (Loader-Drift, R-8).
- **Keep-Regel:** Keep gewinnt im Resolver über Strip. Die agent-meta-eigenen Keep-Listen dürfen keinen der fünf Keys enthalten (Test `tests/test_gemini_keep_lists.py`); Keep-Listen in Zielprojekten fängt `--validate`.
- **Provenance-Format** (OF-11 = A): unveränderter HTML-Kommentar `<!-- agent-meta-provenance: ... -->`; `agent_sync._agent_has_provenance` und `_agent_provenance_is_external_skill` lesen ihn bereits (ODER-verknüpft mit dem Frontmatter-Pfad).
- **Migrationsregel:** `allowed-fields`/`reject-fields` bleiben unverändert; keine Umwidmung.
- **Scope** (OF-10 = B): nur Gemini. Claude ignoriert Fremd-Keys (Debug-Hinweis „does not recognize or apply"), OpenCode lädt lenient; beide bleiben byte-identisch, Bereinigung per Folgeticket.

## Konsequenzen

- Delta-Keys: alle gerenderten Gemini-Agenten (`ac01` `Gemini/.gemini/agents/*.md`: 72, davon 2 über `AC01_EXCEPTIONS` maskiert; Self-Host `generated-file-hashes.json` `.gemini/agents/*.md`: 58). Rebaseline erst in Wave 3.
- Bestehende Gemini-Renders (auch der lokale, gitignorte Self-Host-Stand `.gemini/agents`) werden bis zum nächsten Sync von `--validate` als `foreign-frontmatter-key` gemeldet. Das ist beabsichtigt.
- Neue Template-Frontmatter-Keys fallen nicht mehr still durch: entweder Strip-Liste erweitern oder Allowlist anpassen.
- Template-Quellen behalten `version`; Version-Bump-Enforcement (Hard Invariant #2) liest die Quellen und ist unberührt.
- `frontmatter_strip_fields` und `validate-allowed-keys` sind jetzt in `schemas/provider-entry.schema.json` modelliert (bisher war der Provider-Kanal ungenutzt und vom Registry-Schema abgelehnt).

## Risiken

- **R-8:** Die Allowlist ist code-hergeleitet; ändert sich der Loader, wird sie zentral in `config/ai-providers.yaml` (oder je Projekt) gepflegt. Live-Nachweis AC-1418-6 bleibt [LIVE-OFFEN] bis #860.
- **R-14:** #1418 macht nur die Frontmatter-Keys loader-konform. Tool-Namen (`run_command`, `view_file`), die `define_subagent`-Body-Note und `model: inherit` bleiben gegen das CLI-Schema ungeprüft; Behandlung im Wave-2-Paket (#1416 9e, #1411/#1395).
