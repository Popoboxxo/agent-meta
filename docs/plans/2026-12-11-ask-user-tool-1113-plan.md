# Ask-User Tool (#1113) Implementation Plan

> Status: complete (2026-12-11)
> Branch: `feat/ask-user-tool-1113`
> Rev.: 1 (2026-12-11) · gegen Spec Rev. 2 (`Status: APPROVED (2026-12-11)`)

**Goal:** Den provider-neutralen Ask-User-Vertrag umsetzen: `ask_user_tool`-Capability mit Provider-Mapping, vier gegatete Template-Flags, zwei getrennte Guide-Absätze hinter der unveränderten §11-Policy, das reine Frage-Modul `scripts/lib/ask_user.py` und ein stummer, modus-unabhängiger Capability-Strip.

**Architecture:** Capability-Daten in `provider-capabilities.yaml`, Tool-Übersetzung in `provider-tools.yaml` und `ai-providers.yaml`, ein Resolver in `delegation_syntax.py`, Render-Flags in `agent_sync.py` und `variables.py`, Template-Konsum in `agents/1-generic/orchestrator.md`, Provider-Transformation in `provider_transform.py`. Kein Provider-Name im generischen Template; jede fehlende Capability degradiert zum Relay.

**Tech Stack:** Python 3.9+ (stdlib + PyYAML), Markdown/YAML/JSON, pytest, bestehende Golden- und Szenario-Suite.

**Spec:** `docs/specs/2026-12-11-ask-user-tool-1113-spec.md` (`spec-id: SPEC-ask-user-tool-2026-12-11`)

**Beschlossene Defaults (Offene Fragen der Spec, 2026-12-11):**

- **OQ-1** (Opencode-`question`-Input-Schema unbekannt): Default (c) — bei Aufruf-Fehler geht es genau einmal in den Relay; (a) kanonisches Objekt wird zur Implementierungszeit geprobt; `max_options` bleibt 4 bis dahin.
- **OQ-2** (native Options-Limits versionsabhängig): Default (a) — `max_options` im Mapping pflegen; unbekannter Wert fällt auf 4 zurück.
- **OQ-3** (provider-weit oder surface-/rollenabhängig): Default (a) — provider-weit mit dokumentierter Degradation: Subagent-Position versucht das native Tool nie, unverifizierte Surface nutzt Relay.
- **OQ-4** (Antigravity `ask_user`): Default (a) — Relay bis zur #860-Probe; Surface bleibt `[LIVE-OFFEN]`.

**Re-Review-Rest (MINOR/NIT) als verbindliche Task-Inhalte:** Header Pflicht und max. 12 Zeichen (M3) → AU-05/AU-06/AU-07; genau eine Abort-Repräsentation (m3) → AU-05/AU-06; 500/80/200 als Design-Limits (m4) → AU-05; `max_options`-Fallback 4 (m1) → AU-01/AU-03; `true|false|null`-Semantik für `multi_select`/`free_text` (m2) → AU-01/AU-05; `ask_user_tool` in `_EXCLUDED_TOOLS_KEYS` (n3) → AU-04; R5-Anker `orchestrator.md:23` (n1) → AU-12.

## Global Constraints

- `ask_user_tool` beschreibt die Provider-Surface, nicht die Rolle: in Subagent-Position wird das native Tool nie versucht, sondern sofort der Relay genutzt.
- `ask_user_tool` ist **nicht** die Policy `orchestrator.unknown-fallback.ask-user`; Schema und Defaults des Policy-Blocks bleiben unverändert.
- Fail-safe `false`: fehlende Capability, fehlender Key oder fehlender Mapping-Eintrag bedeuten „kein verifiziertes natives Ask-Tool".
- Kein Provider-Literal in `agents/1-generic/`; Toolnamen kommen ausschließlich über `provider-tools.yaml` und `ASK_USER_TOOL_NAME`.
- `AskUserQuestion` steht nur in den Whitelists von Claude, Opencode und Gemini.
- Der Capability-Strip ist modus-unabhängig (keep/skip/filter/map/remove) und stumm: kein WARNING für den capability-gated Token.
- §11 behält genau zwei Policy-Branches; die Guide-Absätze sind separate Gates und keine dritte Branch.
- `**Erfinde keinen Tool-Aufruf.**` bleibt wörtlich unverändert.
- Der provider-neutrale Standalone-Render bleibt byte-identisch; dort sind alle vier Flags inaktiv.
- Ein fehlgeschlagener, verweigerter, auto-dismissed oder leerer nativer Aufruf führt zu genau einer Degradation: kein Retry, kein Warten, kein Polling, keine erfundene Antwort.
- Kanonische Frage: `header` Pflicht (1–12), `question` 1–500, 2–5 Optionen (`label` 1–80, `description` 0–200), `recommended` 1-basiert oder `null`, `abort` nur als Boolean `true`, `multi_select`/`allow_free_text` opt-in mit Default `false`.
- Effektives Optionslimit: `min(5, max_options)`; fehlender Wert ergibt 4.
- TDD pro Task: Test (fail) → Implementierung → Test (pass) → Commit.
- Nach jeder Code-Änderung: `python scripts/sync.py --dry-run` fehlerfrei; vor dem Task-Commit `python scripts/sync.py --validate`.
- pytest mit Basetemp außerhalb des Arbeitsbaums: `--basetemp=/var/tmp/agent-meta-pytest`.
- Golden-Rebaselines nur über den dokumentierten Generator, nie handgeschrieben, mit Begründung im Commit-Body.
- Neues Feature: Szenario 112 in `tests/scenarios/registry.md`, `configs/112-ask-user-tool.project.yaml` und `asserts/112-ask-user-tool.sh` (ausführbar).
- Orchestrator-Template-Version wird per `conventions`-Skill minor gebumpt (neuer optionaler Abschnitt).
- Conventional Commits, Englisch, erste Zeile max. 72 Zeichen.
- Keine Worktree-Isolation (`rules/1-generic/no-worktree-isolation.md`).

## File Structure

**Modify:**

- `config/provider-capabilities.yaml` — `ask_user_tool` für alle neun Provider plus Kommentarblock (Capability ≠ Policy, Surface ≠ Rolle).
- `config/provider-tools.yaml` — Mapping `ask_user_tool` (name, max_options, multi_select, free_text) und `AskUserQuestion` in den Whitelists von claude, opencode, gemini.
- `config/ai-providers.yaml` — `AskUserQuestion: ask_user` in der `tool-name-map` der `gemini-cli`-Surface.
- `scripts/lib/delegation_syntax.py` — `has_ask_user_tool(provider)`.
- `scripts/lib/agent_sync.py` — `ASK_USER_TOOL_ENABLED`, `ASK_USER_TOOL_NAME`, `ASK_USER_MAX_OPTIONS`, `ASK_USER_RELAY_ENABLED` in `provider_vars`.
- `scripts/lib/variables.py` — Registrierung der beiden Conditional-Flags in `_FALSE_DEFAULT_CONDITIONALS`.
- `scripts/lib/standalone.py` — alle vier Flags explizit inaktiv.
- `scripts/lib/consistency/placeholders.py` — vier Platzhalter allowlisten.
- `scripts/lib/consistency/hook_known_tool_names.py` — `ask_user_tool` in `_EXCLUDED_TOOLS_KEYS`.
- `scripts/lib/provider_transform.py` — Capability-Strip nach dem tools-Mode-Block und vor dem strip-fields-Block; `"AskUserQuestion": "question"` im Opencode-Permission-Dict.
- `agents/1-generic/orchestrator.md` — Frontmatter-Token `AskUserQuestion`, zwei gegatete Guide-Absätze nach §11, Versions-Bump.
- `tests/test_hook_known_tool_names_consistency.py` — Ausschluss-Key.
- `tests/fixtures/slimming-golden/orchestrator.md` — Versions-/Guide-Rebaseline.
- `tests/fixtures/compact-golden/orchestrator.md` — Versions-/Guide-Rebaseline.
- `tests/fixtures/topology-golden/orchestrator.declared-primary.md`, `tests/fixtures/topology-golden/orchestrator.declared-subagent.md`, `tests/fixtures/topology-golden/orchestrator.derived-primary.opencode.md`, `tests/fixtures/topology-golden/README.md` — Rebaseline.
- `tests/fixtures/ac01-baseline/hashes.json` — AC-01-Rebaseline über den dokumentierten Generator.
- `tests/scenarios/registry.md` — Szenario 112.
- `docs/guides/project.yaml.example` — Policy-Kommentar (Policy ≠ Capability).
- `docs/providers/multi-provider.md` — Capability-Matrix und Degradationsregeln.
- `docs/INDEX.md` — Plan-Eintrag.
- `CHANGELOG.md` — Feature-Eintrag unter Unreleased.
- `VERSION` — Beta-Bump gemäß `conventions`-Skill.
- `AGENTS.md`, `CLAUDE.md` — versionstragende Managed Blocks nach dem Bump.

**Create:**

- `scripts/lib/ask_user.py` — reine Frage-Funktionen ohne I/O und ohne Provider-Namen.
- `tests/test_ask_user_capability.py` — Capability-Matrix, Mapping-Invariante, Resolver fail-safe.
- `tests/test_ask_user_render.py` — Template-Flags, Standalone-Golden, Platzhalter.
- `tests/test_ask_user.py` — `normalize`, `validate`, `classify_native_result`.
- `tests/test_ask_user_relay.py` — `render_relay_block`, `render_prose`, `parse_relay_block`.
- `tests/test_ask_user_template.py` — §11-Bytes, zwei Gates, kein Provider-Literal, Invariante.
- `tests/test_ask_user_provider_transform.py` — Strip in allen Modi, stumm, Opencode-Permission, Gemini-Name-Map.
- `tests/scenarios/configs/112-ask-user-tool.project.yaml` — Multi-Provider-Szenario (Claude, Opencode, Gemini, KimiCode).
- `tests/scenarios/asserts/112-ask-user-tool.sh` — Guide-Präsenz je Provider, Strip bei KimiCode, Relay immer an.

**Bewusst unverändert:**

- `config/project-config.schema.json` und `.meta-config/project.yaml` für `orchestrator.unknown-fallback.ask-user` (REQ-14).
- `standalone/agents/orchestrator.md` (AC-13: byte-identisch, keine Rebaseline).
- `hooks/1-generic/lib/hook_common.sh` (`AskUserQuestion` ist dort bereits bekannt, E14).

---
pipeline_stages:
  implement: 1
---

### Task AU-01: Capability-Matrix und Provider-Tool-Mapping

**Files:** Modify `config/provider-capabilities.yaml`; Modify `config/provider-tools.yaml`; Create `tests/test_ask_user_capability.py`
**Interfaces:**
- Produces: `capabilities.<Provider>.ask_user_tool` (bool) für alle neun Provider; `ask_user_tool`-Mapping in `provider-tools.yaml` mit `name`, `max_options`, `multi_select`, `free_text` für claude, opencode, gemini; `AskUserQuestion` in den Whitelists dieser drei Provider.
- Consumes: bestehender Kommentar-/Wert-Musterblock `route_intent_tool` (`config/provider-capabilities.yaml:77-87`, `:181`); Whitelist-Struktur `config/provider-tools.yaml:7-51`.
**Depends on:** keine · **Parallel:** PG-A (mit AU-02)
- [x] Step 1: In `tests/test_ask_user_capability.py` `test_capability_matrix_declared` schreiben: lädt `provider-capabilities.yaml`, prüft für `Claude`, `Opencode`, `Gemini`, `Continue`, `Copilot`, `Mammouth`, `Codex`, `ZCode`, `KimiCode` den Key `ask_user_tool`; nur Claude/Opencode/Gemini sind `True`, alle anderen `False`.
- [x] Step 2: `test_mapping_invariant` schreiben: für jeden Provider mit `ask_user_tool: true` ist `provider-tools.yaml.ask_user_tool.<provider>.name` nicht leer, `max_options` ist `4`, und die Provider-Whitelist enthält `AskUserQuestion`; für jeden false-Provider enthält sie den Token nicht.
- [x] Step 3: `test_mapping_nullable_fields` schreiben: `multi_select` und `free_text` sind jeweils `True`, `False` oder `None`; Claude/Opencode sind `None`, Gemini ist `True`/`True`.
- [x] Step 4: `python3 -m pytest tests/test_ask_user_capability.py -q --basetemp=/var/tmp/agent-meta-pytest` → fail.
- [x] Step 5: Capability-Einträge mit Kommentarblock ergänzen (`ask_user_tool: false` als Default, `true` nur für die drei Provider); Mapping-Block und Whitelist-Tokens ergänzen.
- [x] Step 6: Test erneut → pass; `python scripts/sync.py --dry-run` fehlerfrei.
- [x] Step 7: Commit `feat: add ask_user_tool capability and provider mapping`.

### Task AU-02: Resolver `has_ask_user_tool`

**Files:** Modify `scripts/lib/delegation_syntax.py`; Modify `tests/test_ask_user_capability.py`
**Interfaces:**
- Produces: `def has_ask_user_tool(self, provider: str) -> bool` in der Klasse, die heute `has_route_intent_tool` trägt; fail-safe `False`.
- Consumes: `self.provider_capabilities`-Zugriffsmuster von `has_route_intent_tool` (`scripts/lib/delegation_syntax.py:1221-1230`).
**Depends on:** AU-01 · **Parallel:** keine
- [x] Step 1: `test_has_ask_user_tool_known_providers` (Claude/Opencode/Gemini `True`), `test_has_ask_user_tool_unknown_provider_is_false` und `test_has_ask_user_tool_missing_key_is_false` (Provider-Dict ohne Key) schreiben.
- [x] Step 2: pytest → fail.
- [x] Step 3: `has_ask_user_tool` implementieren: `bool(self.provider_capabilities.get(provider, {}).get("ask_user_tool", False))`; kein Provider-Name-Branch.
- [x] Step 4: pytest → pass.
- [x] Step 5: Commit `feat: resolve ask_user_tool capability`.

### Task AU-03: Template-Flags, Standalone und Platzhalter

**Files:** Modify `scripts/lib/agent_sync.py`; Modify `scripts/lib/variables.py`; Modify `scripts/lib/standalone.py`; Modify `scripts/lib/consistency/placeholders.py`; Create `tests/test_ask_user_render.py`
**Interfaces:**
- Produces: `provider_vars`-Keys `ASK_USER_TOOL_ENABLED` (`true`/`false`), `ASK_USER_TOOL_NAME` (String, leer ohne Mapping), `ASK_USER_MAX_OPTIONS` (`str(min(5, max_options))`, Fallback `4`), `ASK_USER_RELAY_ENABLED` (`true` in jedem Provider-Render); Registrierung von `ASK_USER_TOOL_ENABLED` und `ASK_USER_RELAY_ENABLED` in `_FALSE_DEFAULT_CONDITIONALS`; Standalone-Werte `false`, leerer String, `4`, `false`; vier Einträge in der Platzhalter-Allowlist.
- Consumes: `has_ask_user_tool` (AU-02); `provider-tools.yaml`-Mapping (AU-01); `_FALSE_DEFAULT_CONDITIONALS` (`scripts/lib/variables.py:104-136`); Standalone-Muster `ROUTE_INTENT_CALLABLE` (`scripts/lib/standalone.py:207-211`); Allowlist `scripts/lib/consistency/placeholders.py:110`.
**Depends on:** AU-02 · **Parallel:** PG-B (mit AU-04)
- [x] Step 1: `test_provider_vars_for_ask_user_capable_provider` schreiben: Claude rendert `ASK_USER_TOOL_ENABLED=true`, `ASK_USER_TOOL_NAME=AskUserQuestion`, `ASK_USER_MAX_OPTIONS=4`, `ASK_USER_RELAY_ENABLED=true`.
- [x] Step 2: `test_provider_vars_for_incapable_provider` schreiben: KimiCode rendert `ASK_USER_TOOL_ENABLED=false`, `ASK_USER_TOOL_NAME` leer, `ASK_USER_MAX_OPTIONS=4`, `ASK_USER_RELAY_ENABLED=true`.
- [x] Step 3: `test_relay_flag_independent_of_tool_flag` und `test_ask_user_flags_registered_as_false_default` schreiben.
- [x] Step 4: `test_standalone_ask_user_flags_all_inactive` schreiben: der provider-neutrale Render enthält keinen `ask-user`-Block und kein `AskUserQuestion`.
- [x] Step 5: pytest → fail.
- [x] Step 6: `provider_vars` erweitern, `_FALSE_DEFAULT_CONDITIONALS` ergänzen, `standalone.py` belegen, Platzhalter allowlisten.
- [x] Step 7: pytest → pass; `python3 scripts/sync.py --render-standalone` erzeugt keine Diff in `standalone/agents/orchestrator.md`; `python scripts/sync.py --dry-run` fehlerfrei.
- [x] Step 8: Commit `feat: expose ask-user template flags`.

### Task AU-04: `ask_user_tool` aus dem Hook-Tool-Vokabular ausschließen

**Files:** Modify `scripts/lib/consistency/hook_known_tool_names.py`; Modify `tests/test_hook_known_tool_names_consistency.py`
**Interfaces:**
- Produces: `ask_user_tool` als Mitglied von `_EXCLUDED_TOOLS_KEYS` (`scripts/lib/consistency/hook_known_tool_names.py:34-38`).
- Consumes: bestehende Ausschluss-Tests des Hook-Vokabulars.
**Depends on:** AU-01 · **Parallel:** PG-B (mit AU-03)
- [x] Step 1: Test schreiben, der `ask_user_tool` aus `provider-tools.yaml` als nicht-gemeldeten Key akzeptiert (kein Unknown-Tool-Finding).
- [x] Step 2: pytest → fail.
- [x] Step 3: `ask_user_tool` in `_EXCLUDED_TOOLS_KEYS` aufnehmen.
- [x] Step 4: pytest → pass.
- [x] Step 5: Commit `chore: exclude ask_user_tool from hook tool vocabulary`.

### Task AU-05: Frage-Modul `scripts/lib/ask_user.py` (Kern)

**Files:** Create `scripts/lib/ask_user.py`; Create `tests/test_ask_user.py`
**Interfaces:**
- Produces: Konstanten `HEADER_MAX = 12`, `QUESTION_MAX = 500`, `LABEL_MAX = 80`, `DESCRIPTION_MAX = 200`, `MIN_OPTIONS = 2`, `MAX_OPTIONS = 5`; `normalize(question: dict) -> dict`; `validate(question: dict) -> list[str]`.
- Consumes: keine; nur Stdlib.
**Depends on:** keine · **Parallel:** PG-C (mit AU-06)
- [x] Step 1: Tests `test_normalize_fills_defaults` (abort True, multi_select False, allow_free_text False, recommended None), `test_normalize_trims_strings` und `test_normalize_rejects_invalid_core` (`ValueError` bei fehlendem `header` oder fehlender `question`) schreiben.
- [x] Step 2: Tests `test_validate_header_required_and_max_12`, `test_validate_question_range`, `test_validate_options_2_to_5`, `test_validate_label_and_description_limits`, `test_validate_recommended_one_based_or_null`, `test_validate_abort_is_boolean` und `test_validate_single_question_only` schreiben; `validate` gibt eine leere Liste genau für gültige Objekte zurück.
- [x] Step 3: pytest → fail.
- [x] Step 4: `normalize` und `validate` implementieren; Limits 500/80/200 im Docstring als Design-Entscheidungen (Kontext-Budget), getrennt von nativen Limits.
- [x] Step 5: pytest → pass.
- [x] Step 6: Commit `feat: add ask-user question module`.

### Task AU-06: Relay-/Prosa-Formate und Native-Result-Klassifikation

**Files:** Modify `scripts/lib/ask_user.py`; Modify `tests/test_ask_user.py`; Create `tests/test_ask_user_relay.py`
**Interfaces:**
- Produces: `render_relay_block(question: dict) -> str`; `render_prose(question: dict) -> str`; `parse_relay_block(text: str) -> dict | None`; `classify_native_result(result: dict | None) -> str` mit `"ok"`, `"denied"`, `"auto-dismissed"`, `"empty"`.
- Consumes: `normalize`/`validate` (AU-05).
**Depends on:** AU-05 · **Parallel:** keine
- [x] Step 1: `test_render_relay_block_is_fenced_and_complete` (Header, Frage, nummerierte Optionen, `recommended:`, `abort: true`) und `test_render_prose_has_last_resort_label` schreiben.
- [x] Step 2: `test_parse_relay_block_valid_block`, `test_parse_relay_block_rejects_missing_header`, `test_parse_relay_block_rejects_option_count`, `test_parse_relay_block_rejects_bad_recommended`, `test_parse_relay_block_rejects_second_block` und `test_parse_relay_block_masks_content` (Zeilenumbrüche zu Leerzeichen, Backticks maskiert) schreiben.
- [x] Step 3: `test_classify_native_result_values` schreiben: `ok` bei mindestens einer nicht-leeren Antwort; `denied` bei Permission/Refusal; `auto-dismissed` bei Rückkehr ohne Antwort; `empty` bei leerer Antwortliste und bei `None`.
- [x] Step 4: pytest → fail.
- [x] Step 5: vier Funktionen implementieren; `render_relay_block` liefert exakt das Format aus Spec §6.4 ohne `HANDOFF_STATE`-Zeile.
- [x] Step 6: pytest → pass.
- [x] Step 7: Commit `feat: render and parse ask-user relay blocks`.

### Task AU-07: Orchestrator-Guide und Frontmatter-Token

**Files:** Modify `agents/1-generic/orchestrator.md`; Create `tests/test_ask_user_template.py`
**Interfaces:**
- Produces: Frontmatter-Tool `AskUserQuestion`; zwei getrennt gegatete Absätze nach der §11-Liste: Native-Schritt an `ASK_USER_TOOL_ENABLED` (Toolname, Optionslimit, Einmal-Degradation), Relay/Prosa-Guide an `ASK_USER_RELAY_ENABLED` (kanonisches Objekt, Relay-Format, Prosa als LAST RESORT, Handoff `HANDOFF_STATE: waiting` **nur** bei Background-Dispatch (`SUBAGENT_BACKGROUND_ALWAYS`, AC-1176-2); synchron ist der Relay-Block die Turn-Antwort ohne Waiting-Platzhalter, #506).
- Consumes: Flags aus AU-03; §11-Struktur (`agents/1-generic/orchestrator.md:335-342`); Invariante `**Erfinde keinen Tool-Aufruf.**` (`:108`).
**Depends on:** AU-03 · **Parallel:** keine
- [x] Step 1: `test_policy_block_is_byte_identical` schreiben: extrahiert die §11-Liste bis zum Listenende und vergleicht sie mit einer eingefrorenen Baseline-Zeichenkette aus der Spec-Struktur (zwei `{{#if ROLE_META_FEEDBACK_ACTIVE}}`-Branches, kein dritter).
- [x] Step 2: `test_two_independent_gates` schreiben: mit `ASK_USER_TOOL_ENABLED=false` und `ASK_USER_RELAY_ENABLED=true` fehlt der Native-Absatz, der Relay-Absatz ist vorhanden; mit `ASK_USER_RELAY_ENABLED=false` fehlt der Relay-Absatz.
- [x] Step 3: `test_channel_order_and_last_resort_label` (native vor relay vor Prosa, Prosa trägt LAST RESORT), `test_no_provider_literal_in_guide` (keiner der neun Provider-Namen), `test_policy_and_capability_are_independent` und `test_relay_block_requires_waiting_handoff` (`HANDOFF_STATE: waiting`, kein Wait/Poll im selben Turn) schreiben.
- [x] Step 4: `test_envelope_invariant_preserved` (`**Erfinde keinen Tool-Aufruf.**` wörtlich) schreiben.
- [x] Step 5: pytest → fail.
- [x] Step 6: Template ergänzen: Frontmatter-Token, zwei Guide-Absätze, Versions-Bump (minor).
- [x] Step 7: pytest → pass; `python scripts/sync.py --dry-run` fehlerfrei.
- [x] Step 8: Commit `feat: add ask-user guide to the orchestrator template`.

### Task AU-08: Stummer Capability-Strip in `provider_transform.py`

**Files:** Modify `scripts/lib/provider_transform.py`; Create `tests/test_ask_user_provider_transform.py`
**Interfaces:**
- Produces: Entfernen von `AskUserQuestion` aus der finalen Frontmatter-Tool-Liste bei `ask_user_tool: false`, unabhängig vom tools-Modus und ohne WARNING; keine Entfernung bei `true`.
- Consumes: tools-Mode-Block (`scripts/lib/provider_transform.py:850-899`), Whitelist-Validierung (`:870`), strip-fields-Block (`:901-904`).
**Depends on:** AU-01 · **Parallel:** PG-D (mit AU-09)
- [x] Step 1: `test_ask_user_strip_matrix` schreiben: für einen false-Provider (KimiCode, `tools: keep`) und für alle Modi keep/skip/filter/map/remove ist `AskUserQuestion` nicht im Output; das Sync-Log enthält keine Warnung für diesen Token.
- [x] Step 2: `test_ask_user_token_kept_for_capable_provider` schreiben: für Claude/Opencode/Gemini bleibt der Token bei `ask_user_tool: true` erhalten.
- [x] Step 3: pytest → fail.
- [x] Step 4: Strip nach dem tools-Mode-Block und vor dem strip-fields-Block implementieren, gefüttert aus `has_ask_user_tool(provider)`.
- [x] Step 5: pytest → pass.
- [x] Step 6: Commit `feat: strip ask-user token for providers without capability`.

### Task AU-09: Opencode-Permission und Gemini-Tool-Name-Map

**Files:** Modify `scripts/lib/provider_transform.py`; Modify `config/ai-providers.yaml`; Modify `tests/test_ask_user_provider_transform.py`
**Interfaces:**
- Produces: `"AskUserQuestion": "question"` im Opencode-Permission-Dict (`scripts/lib/provider_transform.py:1087-1098`); `AskUserQuestion: ask_user` in der `gemini-cli`-`tool-name-map` (`config/ai-providers.yaml:274-283`).
- Consumes: Whitelist `ask_user` der Gemini-CLI-Surface (`config/ai-providers.yaml:296`).
**Depends on:** AU-08 · **Parallel:** keine
- [x] Step 1: `test_opencode_permission_maps_ask_user_question_to_question` schreiben: der Opencode-Render enthält `question: allow` aus dem Mapping.
- [x] Step 2: `test_gemini_cli_renders_native_ask_user_name` schreiben: finaler Frontmatter-Toolname ist `ask_user`; `test_antigravity_surface_stays_live_open` dokumentiert die Relay-Surface.
- [x] Step 3: pytest → fail.
- [x] Step 4: Permission-Eintrag und `tool-name-map`-Eintrag ergänzen.
- [x] Step 5: pytest → pass; `python scripts/sync.py --dry-run` fehlerfrei.
- [x] Step 6: Commit `feat: map ask-user tool names for Opencode and Gemini`.

### Task AU-10: Golden-/Render-Rebaseline

**Files:** Modify `tests/fixtures/slimming-golden/orchestrator.md`; Modify `tests/fixtures/compact-golden/orchestrator.md`; Modify `tests/fixtures/topology-golden/orchestrator.declared-primary.md`; Modify `tests/fixtures/topology-golden/orchestrator.declared-subagent.md`; Modify `tests/fixtures/topology-golden/orchestrator.derived-primary.opencode.md`; Modify `tests/fixtures/topology-golden/README.md`; Modify `tests/fixtures/ac01-baseline/hashes.json`
**Interfaces:**
- Produces: aktualisierte Golden-Dateien für den um Version und Guide veränderten Orchestrator; unveränderter Standalone-Golden.
- Consumes: dokumentierte Rebaseline-Generatoren der jeweiligen Suiten.
**Depends on:** AU-07, AU-09 · **Parallel:** keine
- [x] Step 1: Betroffene Tests laufen lassen und die Diffs je Golden begründen (Version, zwei Guide-Absätze, Provider-Toolname).
- [x] Step 2: Goldens ausschließlich mit dem dokumentierten Generator neu erzeugen, nicht per Handedit.
- [x] Step 3: `tests/fixtures/ac01-baseline/hashes.json` über den dokumentierten AC-01-Rebaseline-Pfad erneuern und `AC01_EXCEPTIONS` nur für orchestrator-spezifische Muster prüfen.
- [x] Step 4: `python3 -m pytest tests/test_standalone_render.py tests/test_orchestrator_compact_sections.py tests/test_orchestrator_topology_render_parity.py -q --basetemp=/var/tmp/agent-meta-pytest` → pass.
- [x] Step 5: Commit `test: rebaseline ask-user render goldens` mit den Rebaseline-Gründen im Body.

### Task AU-11: Szenario 112

**Files:** Modify `tests/scenarios/registry.md`; Create `tests/scenarios/configs/112-ask-user-tool.project.yaml`; Create `tests/scenarios/asserts/112-ask-user-tool.sh`
**Interfaces:**
- Produces: Szenario `112-ask-user-tool` mit Providern Claude, Opencode, Gemini, KimiCode; Assert prüft Native-Guide bei den drei true-Providern, kein `AskUserQuestion` bei KimiCode, Relay-Absatz bei allen vier und den Gemini-Toolnamen `ask_user`.
- Consumes: Szenario-Konvention `tests/scenarios/registry.md:14-25`; Implementierung AU-07..AU-09.
**Depends on:** AU-10 · **Parallel:** keine
- [x] Step 1: `configs/112-ask-user-tool.project.yaml` mit den vier Providern, `roles: [orchestrator, developer]` und aktivierten Hooks anlegen.
- [x] Step 2: `asserts/112-ask-user-tool.sh` schreiben, `chmod +x`, mit `REPO_ROOT` und `$1` als Temp-Dir.
- [x] Step 3: Katalogzeile in `tests/scenarios/registry.md` ergänzen.
- [x] Step 4: `SCENARIO_PROFILE=dev tests/scenarios/run.sh 112` → PASS.
- [x] Step 5: Commit `test: add ask-user scenario`.

### Task AU-12: Dokumentation, Changelog und Version

**Files:** Modify `docs/guides/project.yaml.example`; Modify `docs/providers/multi-provider.md`; Modify `docs/INDEX.md`; Modify `CHANGELOG.md`; Modify `VERSION`; Modify `AGENTS.md`; Modify `CLAUDE.md`
**Interfaces:**
- Produces: dokumentierte Trennung Policy/Capability/Relay; Provider-Matrix mit Degradation; Changelog-Eintrag; Versions-Bump.
- Consumes: finales Verhalten aus AU-01..AU-11.
**Depends on:** AU-11 · **Parallel:** keine
- [x] Step 1: `docs/guides/project.yaml.example` um einen Kommentar ergänzen: `ask-user` unter `unknown-fallback` ist Policy, nicht die native Tool-Capability; R5-Anker nennt `orchestrator.md:23`.
- [x] Step 2: `docs/providers/multi-provider.md` um die Matrix aus Spec §3 ergänzen (drei true-Provider mit Degradation, KimiCode false trotz Katalog, Antigravity `[LIVE-OFFEN]` mit Relay-Default, Subagent-Position sofort Relay).
- [x] Step 3: `CHANGELOG.md`-Eintrag unter Unreleased; `VERSION` per `conventions`-Skill bumpen; `AGENTS.md`/`CLAUDE.md` über `python scripts/sync.py` regenerieren.
- [x] Step 4: `docs/INDEX.md` um den Plan-Eintrag ergänzen.
- [x] Step 5: `python scripts/sync.py --validate` → rc 0.
- [x] Step 6: Commit `docs: document ask-user policy versus capability`.

### Task AU-13: Gesamt-Verifikation und Self-Review

**Files:** Modify `docs/plans/2026-12-11-ask-user-tool-1113-plan.md`
**Interfaces:**
- Produces: aktualisierte Self-Review-Tabelle (jedes AC einem Task und Test zugeordnet) und Status-Zeile.
- Consumes: alle vorherigen Tasks.
**Depends on:** AU-12 · **Parallel:** keine
- [x] Step 1: `python3 -m pytest tests/test_ask_user_capability.py tests/test_ask_user_render.py tests/test_ask_user.py tests/test_ask_user_relay.py tests/test_ask_user_template.py tests/test_ask_user_provider_transform.py tests/test_hook_known_tool_names_consistency.py -q --basetemp=/var/tmp/agent-meta-pytest` → pass.
- [x] Step 2: `python scripts/sync.py --dry-run` und `python scripts/sync.py --validate` → fehlerfrei.
- [x] Step 3: `SCENARIO_PROFILE=dev tests/scenarios/run.sh 112` → PASS.
- [x] Step 4: Self-Review-Tabelle gegen die Spec prüfen; jedes AC hat mindestens einen Task und einen exakt benannten Test.
- [x] Step 5: Nur bei Fixbedarf committen (`fix: correct ask-user implementation detail`); ohne Änderung bleibt der Lauf ohne Commit.

## Self-Review (Spec ↔ Task ↔ Test)

| AC | Task | Test |
|---|---|---|
| AC-1113-1 | AU-01 | `tests/test_ask_user_capability.py::test_capability_matrix_declared` |
| AC-1113-2 | AU-01, AU-08, AU-09, AU-10 | `test_mapping_invariant`, `test_ask_user_strip_matrix`, `test_opencode_permission_maps_ask_user_question_to_question` |
| AC-1113-3 | AU-02 | `test_has_ask_user_tool_unknown_provider_is_false` |
| AC-1113-4 | AU-03, AU-07 | `test_two_independent_gates`, `test_policy_block_is_byte_identical` |
| AC-1113-5 | AU-07 | `test_channel_order_and_last_resort_label` |
| AC-1113-6 | AU-06 | `test_classify_native_result_values` |
| AC-1113-7 | AU-05, AU-07 | `test_validate_single_question_only` |
| AC-1113-8 | AU-05, AU-06, AU-07 | `test_validate_header_required_and_max_12`, `test_render_relay_block_is_fenced_and_complete` |
| AC-1113-9 | AU-06 | `test_parse_relay_block_valid_block`, `test_parse_relay_block_rejects_missing_header`, `test_parse_relay_block_rejects_option_count`, `test_parse_relay_block_rejects_bad_recommended`, `test_parse_relay_block_rejects_second_block`, `test_parse_relay_block_masks_content` |
| AC-1113-10 | AU-07 | `test_no_provider_literal_in_guide` |
| AC-1113-11 | AU-07 | `test_policy_and_capability_are_independent` |
| AC-1113-12 | AU-07 | `test_envelope_invariant_preserved` |
| AC-1113-13 | AU-03 | `test_standalone_ask_user_flags_all_inactive` |
| AC-1113-14 | AU-12 | `docs/INDEX.md`-Eintrag und Matrix in `docs/providers/multi-provider.md` |
| AC-1113-15 | AU-07 | `test_relay_block_requires_waiting_handoff` |
| AC-1113-16 | AU-09 | `test_opencode_permission_maps_ask_user_question_to_question` |
| AC-1113-17 | AU-09 | `test_gemini_cli_renders_native_ask_user_name`, `test_antigravity_surface_stays_live_open` |

**Self-Review-Ergebnis:** Jedes AC hat mindestens einen Task und einen exakt benannten Test. Jeder Task nennt Dateien, Symbole und Commit-Message. Die Ownership-Ketten sind disjunkt gehalten: `delegation_syntax.py` AU-02, `provider_transform.py` AU-08 → AU-09, Golden-Dateien nur AU-10, Szenario-Dateien nur AU-11. Die vier OQ-Defaults und die MINOR/NIT-Restpunkte sind den Tasks oben zugeordnet.
Am 2026-12-11 gegen den Branch-Stand verifiziert: alle 24 oben benannten Tests existieren exakt und laufen grün (71 passed im AU-13-Set); AC-14 ist doku-only und durch den `docs/INDEX.md`-Eintrag sowie die Matrix in `docs/providers/multi-provider.md` erfüllt.

### Review-Fixes (2026-12-12)

Code-Review (CHANGES_REQUESTED) auf dem Branch abgearbeitet:

- **B-1**: `compact-golden`-Tree-Digest über `python3 scripts/rebaseline.py --steps digests` neu gepinnt (der AU-12-Versionsstamp änderte `compact-golden/agents-managed.md`); der Rebaseline-Kommentar behauptete fälschlich „unchanged" und nennt jetzt 91 statt 82 bewegte Hashes.
- **M-1**: AC-15/REQ-18 gilt nur für Background-Dispatch-Provider: `HANDOFF_STATE: waiting` hängt an `SUBAGENT_BACKGROUND_ALWAYS` (AC-1176-2). Der Test prüft jetzt beide Provider-Realitäten (Flag `true` und `false`) statt nur forced-true.
- **M-2**: Antigravity-Surface behält den kanonischen Token bewusst (provider-weite Capability, OQ-3a); das Verhalten ist explizit gepinnt (`test_antigravity_surface_stays_live_open`) und als OQ-4-Notiz in `docs/providers/multi-provider.md` dokumentiert. Ein Strip bräuchte surface-abhängige Capability-Auflösung und widerspräche dem provider-weiten Default vor der #860-Probe.
- **M-3**: R5-Anker auf `agents/1-generic/orchestrator.md:23` korrigiert (Guide-Beispiel und Plan).
- **M-4**: Strip-Matrix auf alle neun Provider × fünf Tools-Modi erweitert; Codex rendert TOML ohne Frontmatter und wird auf Textebene geprüft.
- **M-5**: `ASK_USER_MAX_OPTIONS` nutzt `MAX_OPTIONS` aus `scripts/lib/ask_user.py` statt des Literals `5`.
- **NITs**: 91-Hash-Wortlaut in `tests/test_ac01_render_identity.py`, Szenario-Config auf `2.0.0-beta.15`, Branch-Name im Plan.
