---
pipeline_stages:
  implement: 2
---

# Phase C / #1086 Teil i: `scripts/lib/context.py` aufteilen (Strangler-Refactoring) Implementation Plan

> Status: DRAFT (Basis `origin/main a3d65da4`, Stand 2026-11-11; `origin/main` ist inzwischen auf `9aa0e0c0` (PR #1218 gemergt, 32 Commits). Ist-Stand muss vor Ausfuehrung gegen `9aa0e0c0` neu gemessen werden, siehe "Nicht verifiziert")
> Klasse: **L** (Refactoring, 3495 Zeilen, ~100 Aufrufer). Roadmap-Phase **C**, Welle 2, **zuletzt in C**.
> Roadmap: `docs/superpowers/plans/2026-11-10-backlog-roadmap.md` (Entscheidung 6, Risiken-Zeile "#1086i").

**Goal:** `scripts/lib/context.py` (3495 Zeilen, Konvention <= 600) in ein Paket aus Modulen <= 600 Zeilen zerlegen, ohne Verhaltens- und Render-Aenderung. Die Importoberflaeche `lib.context.<name>` bleibt waehrend der ganzen Migration erhalten und wird erst am Ende auf den tatsaechlichen Bedarf reduziert.
**Architecture:** Strangler. Neues Paket `scripts/lib/context_sync/`; je Task wird eine Funktionsgruppe wortgleich verschoben, `context.py` re-exportiert sie. Charakterisierung vorab (Fassaden-Oberflaeche, Funktionskoerper-AST-Hashes, ac01-Render-Hash-Manifest). Keine Funktion wird umgeschrieben, nur Importzeilen aendern sich. Nach jedem Task laeuft die volle Suite gruen.
**Tech Stack:** Python 3.9+ (stdlib, PyYAML-Ausnahme), pytest, `ast` fuer die Koerper-Hashes.
**Spec:** keine, siehe Task 0 Spec-Gate (`docs/specs/2026-11-11-context-split-1086i-spec.md` wird dort angelegt). Keine Implementierungs-Task vor `Status: APPROVED`.

Issue-Abdeckung: #1086 Teil **i** (genau einmal). #1086 a-h liegen in anderen Plaenen/Phasen und sind hier nicht enthalten.

## Abhaengigkeiten / Reihenfolge (Roadmap Abschnitt 3)

| Abhaengigkeit | Phase | Warum |
|---|---|---|
| #1194 (`context.py:1710`, `apply_settings_surface_shape`) | B | muss gemergt sein, sonst Rebase in verschobenen Code |
| #1182 (`build_gate_card`, `_build_managed_block`), #1183 (Embedded-Rules-Schleife in `_build_managed_block`, `compact_embedded_rule`), #1208 (`context.py:2147` `_extract_rule_section`), #1085c (`ensure_gitignore_entries`) | C | andere Phase-C-Tasks (Commits im einen Phase-C-PR, Entscheidung 17); dieser Plan startet erst nach deren Merge |
| #1161 (`context.py:204` Punkte 2,4,5), #1086e/f (`init_claude_personal`, Budget-Meldung) | H bzw. anderer Plan | laufen **nach** diesem Split; muessen dann gegen `context_sync/*` rebasen. Entscheidung 28: #1161 Punkt 5 (`hook_json_get_many`, Spec vorab mit User-Freigabe) und Entscheidung 29: #1161 Punkt 2 (AGENTS.md-Verzeichnis per Capability-Flag) beruehren `context.py`/`context_sync` und landen daher erst nach diesem Split |
| #885 (`placeholders.py` Verweise auf `context.py:1678`) | A (Tracker) | nur Kommentar-Anker, siehe Frische-Check |
| #1142, #1195 | C | `sync_pipeline.py`, nur Importzeile `lib.context` betroffen (Task 12) |
| #1086g | — | Entscheidung 24: ohne Tier-Umbau geschlossen (Ist-Stand dokumentiert, Entscheidungskommentar); **keine Abhaengigkeit** |

**Ausnahme zur Regel "ein Phase = ein PR" (Entscheidung 18, einzige Ausnahme):** Dieser Split laeuft auf eigenem Branch und eigenem PR, direkt nach dem uebrigen Phase-C-PR. Er wird von frischem `origin/main` gestartet, nachdem der Phase-C-PR gemergt ist. Innerhalb dieses PR ein Commit je Task. Entscheidung 17 (strikt ein PR je Phase) gilt fuer alle anderen Phasen. Ein offener Phasen-PR gleichzeitig.

## Global Constraints

- Python 3.9 kompatibel: jedes neue Modul beginnt mit `from __future__ import annotations` (die Quelle nutzt `tuple[str, str | None, str]`-Annotationen); kein `match`, kein `X | Y` zur Laufzeit.
- Nur stdlib + PyYAML (ADR 0001). Provider-agnostisch: nur Config-Keys/Capability-Flags, kein `if provider == "Name"`.
- **Kein Verhaltenswechsel:** Funktionskoerper wortgleich, keine Umbenennung, keine Signaturaenderung, keine neuen Features, kein Bugfix. Gefundene Fehler -> eigenes Issue, nicht in diesem PR.
- Neue Module duerfen `lib.context` (Fassade) **nicht** importieren. Import-DAG laut Task 0; `tests/test_import_acyclicity.py` bleibt gruen.
- Kein Worktree-Isolation-Argument, Commits: Conventional Commits, Englisch, <= 72 Zeichen, eine Aenderung pro Task. Commit-/PR-Texte werden spaeter als Datei bereitgestellt (hier nur Subject-Zeilen).
- Tests: `python3 -m pytest <datei>::<test>`; zusaetzlich `python3 scripts/sync.py --validate`. Nach jedem Task: volle Suite `python3 -m pytest tests -q`.
- Golden-/Hash-Fixtures duerfen **nicht** neu eingefroren werden (siehe "Golden-Fixtures"). Ein roter ac01-Test bedeutet: Task zurueckrollen, nicht Manifest neu schreiben.
- Rollen: Spec -> `concept-specifier` + `concept-reviewer`, Tests -> `tester`, Umsetzung -> `senior-developer`.

## Ist-Stand (in W gelesen, `scripts/lib/context.py`, 3495 Zeilen)

Kopf: Zeilen 1-37 Imports (`from .agents`, `.frontmatter`, `.gitignore`, `.io`, `.json_persistence`, `.log`, `.plugins`, `.rule_index`, `.variables`, `.context_templates.builder`). Viele Funktionen importieren lazy (`from .providers`, `.rules`, `.mcp`, `.agent_sync` ...; Treffer-Liste: Zeilen 138, 359, 481, 515-517, 600-601, 624-626, 1048-1049, 1157, 1326, 1623, 1726, 1794, 1813, 1821, 1830-1831, 2126, 2184, 2270, 2313-2321, 2378-2391, 2440-2458, 2487, 2535, 2572-2573, 2635, 2728, 2756, 2809, 2954, 3278, 3311-3321, 3370, 3443).

Modul-Konstanten: `SNIPPETS_DIR` 39, `_CONTEXT_HASHES_FILE/_DIR` 43-44, `_MANAGED_BLOCK_RE` 47, `USER_NOTES_HEADING` 144, `_UNRESOLVED_PLACEHOLDER_RE` 1120, `_ADAPTER_MANAGED_INDEX` 1273, `_CONTINUE_MANAGED_BEGIN/END` 1872-1873, `_COMPACT_PLATFORM_RULES` 1973, `_GATE_CARD_HEADING_RE` 2117, `CLAUDE_LOCAL_FILE`/`CLAUDE_PERSONAL_LEGACY_FILE` 2840-2841.

### Modul-Schnitt (Zeilen = `def`-Startzeilen im Ist-Stand; Kommentare/Dekoratoren davor gehoeren mit; Task 1 verifiziert die Enden per `ast` `end_lineno`)

Zielpaket `scripts/lib/context_sync/` (`__init__.py` leer), Schichten = Importrichtung (niedrig -> hoch):

| Schicht | Modul | Inhalt (Ist-Zeilen) | ca. Zeilen |
|---|---|---|---|
| L0 | `base.py` | Konstanten 39-50, 144; `_has_duplicate_managed_block` 53, `_context_hashes_path` 64, `_load_context_hashes` 68, `_save_context_hashes` 80, `_record_static_hash` 92, `_split_context_file` 101, `_split_injected_footer_tail` 117, `_normalize_static_sig` 136, `_user_notes_span` 147, `_strip_user_notes` 171, `_preserve_user_notes` 179, `_backup_context_file` 197; `_has_capability` 332; `_core_context_filename` 412; `_shared_context_users` 2246 | ~290 |
| L1 | `reader.py` | `_context_hard_cap_readers` 467, `enforce_context_hard_cap` 499, `_write_reader_context` 556, `_write_dispatch_depth` 591 (bis 608) | ~145 |
| L2 | `static.py` | `_regenerate_static_context` 215, `_apply_platform_context_substitution` 337, `_ensure_context_file` 368, `sync_claude_md_static` 3131, `only_variables` 3183 (bis 3281) | ~380 |
| L2 | `adapters.py` | `_adapter_reference_line` 427, `_inject_adapter_line` 452, `_shares_context_with_embedded_rules` 1246, `_adapter_index_path` 1276, `_record_adapter_managed` 1281, `_record_adapter_hash` 1298, `_expected_adapter_files` 1317, `rollback_context_adapters` 1343, `_dispatch_context_strategy` 1391, `_adapter_settings_activation` 1430, `_write_adapter_settings_activation` 1469, `sync_context_adapters_for_provider` 1519 (bis 1563) | ~370 |
| L2 | `compact.py` | `_extract_rule_compact_from_content` 1925, `_split_compact_rule` 2061, `compact_embedded_rule` 2082, `_load_gate_card_sections` 2120, `_extract_rule_section` 2141, `build_gate_card` 2170, `_enforce_compact_hard_cap` 2217, `sync_compact_reference_skills` 2281 (bis 2366), Konstanten 1973, 2117 | ~440 |
| L3 | `managed_html.py` | `_managed_notes_as_html_comment` 609, `_update_managed_html_block` 648, `_insert_managed_block_above_foreign_content` 783, `_sync_managed_block_context` 799 (bis 889) | ~285 |
| L3 | `managed_block.py` | `_build_managed_block` 2367 (bis 2839, ~473 Zeilen) | ~480 |
| L3 | `provider_sync.py` | `_sync_opencode_context` 890, `_cleanup_bootstrap_block` 1029, `omit_unresolved_placeholder_lines` 1123, `_sync_continue_context` 1145, `_update_continue_config_managed_block` 1876, Konstanten 1120, 1872-1873 | ~360 |
| L1 | `settings.py` | `apply_settings_surface_shape` 1656, `_project_config_for_init` 1717, `_init_provider_settings_json` 1740 (bis 1871), `init_settings_json` 2918, `init_settings_local_json` 2976, `_settings_local_fallback` 3025 | ~330 |
| L1 | `init_files.py` | `CLAUDE_*_FILE` 2840-2841, `init_claude_personal` 2844, `init_opencode_personal` 2886, `ensure_gitignore_entries` 3033 (bis 3130) | ~180 |
| L3 | `prompts_snippets.py` | `sync_prompts_for_continue` 3282, `sync_snippets_for_provider` 3428 (bis 3495) | ~215 |
| bleibt | `context.py` | `_apply_context_filename_settings` 1564, `_project_name` 1584, `sync_context_for_provider` 1593 (bis 1655) + Re-Exports | ~200 |

Warum `_shared_context_users` und `_has_capability` in L0: `_write_reader_context` (556) ruft `_shared_context_users` (629), `adapters` ruft `_has_capability` (1409). Ein Ablegen in `compact.py` (Ist-Position) erzeugte einen Zyklus `reader -> compact -> reader`. **Abweichung zur naiven Positions-Gruppierung**, in Task 0 zu bestaetigen. Der Aufrufgraph (Task 1) ist massgeblich; falls er eine Kante findet, die dieser Tabelle widerspricht (z.B. `_sync_opencode_context` -> `_update_managed_html_block`), gilt der Graph und die Tabelle wird in der Spec korrigiert.

### Aufrufer (in W gegrept, `scripts/`, `tests/`, Hooks, Konfig)

Produktion (`scripts/`):
- `scripts/lib/sync_pipeline.py:49-60` (top-level): `ensure_gitignore_entries`, `init_claude_personal`, `init_settings_json`, `init_settings_local_json`, `omit_unresolved_placeholder_lines`, `rollback_context_adapters`, `sync_claude_md_static`, `sync_context_for_provider`, `sync_prompts_for_continue`, `sync_snippets_for_provider`
- `scripts/lib/cli_commands.py:46` (top-level): `only_variables`; `:235` (lazy): `sync_context_for_provider`, `sync_snippets_for_provider`
- `scripts/lib/extensions.py:82` (lazy, relativ): `omit_unresolved_placeholder_lines`
- `scripts/lib/agent_sync.py:1388` (lazy, relativ): `enforce_context_hard_cap`
- Gegenrichtung (lazy, kein Import-Zeit-Zyklus): `context.py:3311` importiert `.agent_sync`, `agent_sync.py:1388` importiert `.context`.
- Nur Text/Kommentar, kein Import: `scripts/lib/config_audit_providers.py:78` (Pfad-String `scripts/lib/context.py`, siehe Abweichung 2), `scripts/lib/consistency/placeholders.py:163`, `scripts/lib/consistency/context_topology.py:21,66`, `scripts/lib/rules.py:358,489`, `scripts/lib/gitignore.py:34-35`, `scripts/lib/generated_file_drift.py:7,58,471`, `scripts/lib/harnesses.py:12`, `scripts/lib/variables.py:5`, `scripts/lib/config.py:2020,2041`, `scripts/lib/external_tools_drift.py:360`.
- `scratch/modify_context.py:70`: kein Import (textuelles Skript), ignorieren.
- Hooks/Shell/CI/Config (`*.sh`, `*.yml`, `*.yaml`, `*.json`, `hooks/`, `.github/`): **keine** Treffer auf `lib.context` / `context.py` ausser den Textstellen oben.

Tests (`from lib.context import ...`, Datei:Zeile -> Namen):
- `tests/test_dispatch_depth_and_hard_cap.py:69` `_regenerate_static_context`
- `tests/test_check_ignored_absent.py:30` `_init_provider_settings_json`, `_sync_continue_context`, `init_claude_personal`, `init_opencode_personal`, `init_settings_local_json`
- `tests/test_context_user_notes_preserved.py:47` `sync_claude_md_static`; `:103` `sync_context_for_provider`
- `tests/test_context_agents_md_idempotency.py:47,98,130,163` `sync_context_for_provider`
- `tests/test_settings_depth_and_deny.py:44` `_init_provider_settings_json`, `apply_settings_surface_shape`, `init_settings_json`
- `tests/test_agents_md_shared_context_convergence.py:87,118` `_build_managed_block`; `:150` `sync_context_for_provider`
- `tests/test_context_compact_mode.py:415,665,751` `sync_context_for_provider`
- `tests/test_orchestrator_topology_entrypoint.py:31` `_init_provider_settings_json`
- `tests/test_bootstrap_submarkers.py:32` `_cleanup_bootstrap_block`, `_update_continue_config_managed_block`
- `tests/test_gate_card_compact.py:62` `_build_managed_block`, `_update_managed_html_block`, `build_gate_card`; `:204` `import lib.context as context` + `monkeypatch.setattr(context, "_load_gate_card_sections", ...)` (`:206`); `:229` `_shared_context_users`
- `tests/test_context_profile_shared_file.py:42` `import lib.context as context` + `monkeypatch.setattr(context, "TemplateBuilder", _Recorder)` (`:55`); `:60` `_build_managed_block`
- `tests/test_context_file_modes.py:22` `_build_managed_block`; `:555` `sync_context_for_provider`
- `tests/test_opencode_main_chat_entry_point.py:32`, `tests/test_opencode_v2_surface.py:65` `apply_settings_surface_shape`
- `tests/test_context_filename_settings.py:28` `_adapter_settings_activation`
- `tests/test_gitignore_keep.py:29`, `tests/test_gitignore_shadowing.py:12`, `tests/test_gitignore_platform_defaults.py:17` `ensure_gitignore_entries`
- `tests/test_context_platform_substitution_834.py:30` `_apply_platform_context_substitution`, `sync_context_for_provider`
- `tests/test_only_variables_updates_context_806.py:33` `_MANAGED_BLOCK_RE`, `_split_context_file`, `only_variables`
- `tests/test_compact_rule_channels.py:40` `_COMPACT_PLATFORM_RULES`, `_build_managed_block`, `_split_compact_rule`, `compact_embedded_rule`, `sync_context_for_provider`
- `tests/test_context_managed_block_shrink.py:26` `_MANAGED_BLOCK_RE`, `_has_duplicate_managed_block`, `_split_context_file`, `_update_managed_html_block`, `only_variables`
- `tests/test_snippet_copy_contract.py:36` (`scripts.lib.context`) `sync_snippets_for_provider`
- `tests/test_context_adapters.py:41` `_adapter_reference_line`, `enforce_context_hard_cap`, `rollback_context_adapters`, `sync_context_adapters_for_provider`, `sync_context_for_provider`; `:699` weiterer Import (Namen nicht gelesen)
- `tests/test_embed_rules_channel.py:30` `_build_managed_block`
- `tests/test_continue_rule_frontmatter.py:27` `sync_context_for_provider`
- `tests/test_context_prompt_index.py:26` `sync_prompts_for_continue`
- Kein Bezug (Namensaehnlich, anderes Modul): `lib.context_profile`, `lib.context_report`, `lib.context_profile_gate`, `lib.context_templates.builder`.

### Golden-Fixtures / Render-Pins

- `tests/test_ac01_render_identity.py` + `tests/fixtures/ac01-baseline/hashes.json`: SHA-256 jeder generierten Datei je Provider-Matrix-Projekt. **Das ist der Render-Pin.** Der Split darf kein Byte aendern; `--write` (Neu-Einfrieren) ist nur bei dokumentiertem Rebaseline-Grund auf sauberem `main` erlaubt und hier **verboten**. Rot = Task zurueck.
- `tests/test_substitution_engines_golden.py`, `tests/fixtures/slimming-golden/*`, `tests/fixtures/topology-golden/*`, `tests/test_template_slimming_equivalence.py`: betreffen `TemplateBuilder`/Agent-Templates, nicht `context.py`; laufen trotzdem in der vollen Suite mit.
- Neu (Task 1): `tests/fixtures/context-split/function_ast_hashes.json` (Koerper-Hashes) und `tests/fixtures/context-split/public_surface.json`. Diese werden **einmalig vor dem Split** aus dem Ist-Stand erzeugt und danach nicht mehr veraendert; nur Task 14 darf `public_surface.json` auf die dann gueltige Fassade reduzieren (dokumentiert, nicht neu eingefroren).

## File Structure

- Create: `docs/specs/2026-11-11-context-split-1086i-spec.md` — Spec (Task 0).
- Create: `tests/test_context_split_characterization.py` — Fassaden-Oberflaeche, Identitaet, AST-Hashes, Groessen-Budget.
- Create: `tests/fixtures/context-split/function_ast_hashes.json`, `tests/fixtures/context-split/public_surface.json`.
- Create: `scripts/lib/context_sync/__init__.py`, `base.py`, `reader.py`, `static.py`, `adapters.py`, `compact.py`, `managed_html.py`, `managed_block.py`, `provider_sync.py`, `settings.py`, `init_files.py`, `prompts_snippets.py`.
- Modify: `scripts/lib/context.py` — schrumpft auf Entry-Funktionen + Re-Exports.
- Modify: `tests/test_gate_card_compact.py` (Zeile 204-208), `tests/test_context_profile_shared_file.py` (Zeile 42-55) — Patch-Ziel auf neues Modul (Tasks 7/8).
- Modify (Task 12): `scripts/lib/sync_pipeline.py`, `scripts/lib/cli_commands.py`, `scripts/lib/extensions.py`, `scripts/lib/agent_sync.py` — Importziele.
- Modify (Task 13): die oben gelisteten Test-Dateien — Importziele (mechanisch).
- Modify (Task 14): `docs/ARCHITECTURE.md` (Abschnitt Modulkarte, falls vorhanden; Existenz nicht verifiziert) — Verweis auf `context_sync/`.

---

### Task 0: Spec schreiben + Freigabe-Gate

**Agent:** `concept-specifier`, Review `concept-reviewer`, Freigabe durch User. **Files:** Create `docs/specs/2026-11-11-context-split-1086i-spec.md`. **Interfaces:** Produces: Spec mit `Status: APPROVED`; Consumes: dieser Plan, `docs/specs/2026-10-11-context-profiles-spec.md` (AC-01 Render-Identitaet).
- [ ] Step 1: Spec mit Modulschnitt (Tabelle oben), Aufrufgraph-Schichten, Fassaden-Strategie, Patch-Ziel-Migration, Nicht-Ziele, Akzeptanzkriterien (AK1 ac01 unveraendert, AK2 alle Module <= 600 Zeilen, AK3 Fassaden-Namen identisch, AK4 Import-DAG, AK5 Py3.9) schreiben.
- [ ] Step 2: Aufrufgraph per `ast` ermitteln (Skript unter `.tmp/`, nicht committen) und Schichten gegen Tabelle pruefen; Abweichungen in die Spec.
- [ ] Step 3: Review, User-Freigabe `Status: APPROVED`.
- **Akzeptanz:** Spec-Datei enthaelt die Zeile `Status: APPROVED`; `python3 scripts/sync.py --validate` meldet keinen neuen Fehler. Ohne diese Zeile ist keine Task >= 1 ausfuehrbar.
- Commit: `docs: add spec for context.py split (#1086i)`

### Task 1: Charakterisierungs-Tests (kein Produktionscode)

**Agent:** `tester`. **Depends on:** 0. **Files:** Create `tests/test_context_split_characterization.py`, `tests/fixtures/context-split/function_ast_hashes.json`, `tests/fixtures/context-split/public_surface.json`. **Interfaces:** Consumes: `lib.context` (Ist-Stand); Produces: Pin fuer alle Folge-Tasks.
- [ ] Step 1: Tests schreiben (muessen auf unveraendertem `context.py` **gruen** sein, da sie den Ist-Stand pinnen; "fail first" entfaellt bewusst, stattdessen Negativprobe in Step 3):
  - `test_public_surface_unchanged`: laedt `public_surface.json` (alle Namen aus der Aufrufer-Liste oben, plus alle top-level `def`/Konstanten des Ist-Stands) und assertet `hasattr(lib.context, name)` je Name.
  - `test_function_bodies_unchanged`: berechnet je top-level `FunctionDef`/`Assign` in `lib/context.py` **und** `lib/context_sync/*.py` den Hash `sha256(ast.dump(node_ohne_ImportFrom.level))` und vergleicht mit `function_ast_hashes.json`; jeder Name muss in genau einem Modul vorkommen.
  - `test_context_modules_within_budget`: jedes `scripts/lib/context_sync/*.py` <= 600 Zeilen und `context.py` <= 600 (vor dem Split mit `xfail(strict=False)` fuer `context.py`, ab Task 14 hart).
  - `test_moved_names_are_identical_objects`: fuer jedes Paar (Name, Modul) aus `public_surface.json` gilt `getattr(lib.context, n) is getattr(importlib.import_module(modul), n)` (ab Task 2 mit je Task wachsender Map; vorher Map leer).
  - Erzeugung der Fixtures: `python3 tests/test_context_split_characterization.py --write` (nur in Task 1, danach verboten).
- [ ] Step 2: `python3 -m pytest tests/test_context_split_characterization.py -q` -> Erwartung: alle gruen (Budget-Test xfail).
- [ ] Step 3: Negativprobe (nicht committen): einen Funktionskoerper in einer Kopie aendern -> `test_function_bodies_unchanged` rot.
- [ ] Step 4: Basislauf `python3 -m pytest tests/test_ac01_render_identity.py tests/test_import_acyclicity.py tests/test_provider_matrix_sync.py -q` und volle Suite gruen; Ergebnis als Ausgangslage in der Task-Notiz festhalten.
- **Akzeptanz:** neue Datei gruen; vollstaendige Suite vor dem Split gruen (sonst Stopp, Ursache klaeren, nicht weitermachen).
- Commit: `test: pin context.py surface and function bodies before split`

### Task 2: `context_sync/base.py` (L0) anlegen

**Agent:** `senior-developer`. **Depends on:** 1. **Files:** Create `scripts/lib/context_sync/__init__.py`, `scripts/lib/context_sync/base.py`; Modify `scripts/lib/context.py`, `tests/test_context_split_characterization.py` (Map). **Interfaces:** Produces: `base` mit den L0-Namen (Tabelle); Consumes: `..io`, `..log` (relative Imports eine Ebene hoeher).
- [ ] Step 1: In `test_moved_names_are_identical_objects` die L0-Namen mit Modul `lib.context_sync.base` eintragen -> rot (Modul fehlt).
- [ ] Step 2: Funktionen/Konstanten wortgleich nach `base.py` verschieben; lazy Importe `from .x` -> `from ..x`; in `context.py` `from .context_sync.base import (...)  # noqa: F401` (alle Namen, auch private).
- [ ] Step 3: `python3 -m pytest tests/test_context_split_characterization.py tests/test_import_acyclicity.py tests/test_context_managed_block_shrink.py tests/test_only_variables_updates_context_806.py tests/test_gate_card_compact.py -q` -> gruen; dann volle Suite + `tests/test_ac01_render_identity.py` gruen.
- [ ] Step 4: Commit.
- **Akzeptanz:** `base.py` <= 600 Zeilen; `grep -c "from .context import\|from lib.context import" scripts/lib/context_sync/base.py` = 0; AST-Hash-Test gruen; ac01 unveraendert.
- Commit: `refactor: extract context base helpers into context_sync`

### Task 3: `reader.py` (L1)

**Agent:** `senior-developer`. **Depends on:** 2. **Files:** Create `scripts/lib/context_sync/reader.py`; Modify `scripts/lib/context.py`, Characterization-Map. **Interfaces:** Produces `enforce_context_hard_cap`, `_write_reader_context`, `_write_dispatch_depth`, `_context_hard_cap_readers`; Consumes `base`.
- [ ] Step 1: Map-Eintraege (rot). Step 2: verschieben, Re-Export. Step 3: `python3 -m pytest tests/test_dispatch_depth_and_hard_cap.py tests/test_context_adapters.py tests/test_context_split_characterization.py -q`, volle Suite, ac01 -> gruen. Step 4: Commit.
- **Akzeptanz:** wie Task 2; zusaetzlich `agent_sync.py:1388` (`from .context import enforce_context_hard_cap`) laeuft weiter ueber die Fassade (Test `tests/test_dispatch_depth_and_hard_cap.py` gruen).
- Commit: `refactor: extract reader context hard cap into context_sync`

### Task 4: `static.py` (L2)

**Agent:** `senior-developer`. **Depends on:** 3. **Files:** Create `scripts/lib/context_sync/static.py`; Modify `context.py`, Map. **Interfaces:** Produces `_regenerate_static_context`, `_apply_platform_context_substitution`, `_ensure_context_file`, `sync_claude_md_static`, `only_variables`; Consumes `base`, `reader`.
- [ ] Steps wie Task 3. Tests: `tests/test_context_user_notes_preserved.py tests/test_context_platform_substitution_834.py tests/test_only_variables_updates_context_806.py tests/test_dispatch_depth_and_hard_cap.py`.
- **Akzeptanz:** wie Task 2; `cli_commands.py:46` (`only_variables`) unveraendert gruen.
- Commit: `refactor: extract static context sync into context_sync`

### Task 5: `adapters.py` (L2)

**Agent:** `senior-developer`. **Depends on:** 4. **Files:** Create `scripts/lib/context_sync/adapters.py`; Modify `context.py`, Map. **Interfaces:** Produces Adapter-Gruppe laut Tabelle; Consumes `base`, `reader`.
- Steps wie Task 3. Tests: `tests/test_context_adapters.py tests/test_context_filename_settings.py`.
- **Akzeptanz:** wie Task 2; Rollback-Pfad `rollback_context_adapters` (`sync_pipeline.py:55`) weiter gruen.
- Commit: `refactor: extract context adapters into context_sync`

### Task 6: `compact.py` (L2) inkl. Patch-Ziel-Migration

**Agent:** `senior-developer`. **Depends on:** 5. **Files:** Create `scripts/lib/context_sync/compact.py`; Modify `context.py`, `tests/test_gate_card_compact.py` (Zeile 204-208), Map. **Interfaces:** Produces `compact_embedded_rule`, `build_gate_card`, `_load_gate_card_sections`, `_split_compact_rule`, `_COMPACT_PLATFORM_RULES`, `sync_compact_reference_skills`, ...; Consumes `base`, `reader`.
- [ ] Step 1: `test_missing_gate_card_section_raises` bleibt unveraendert -> nach dem Verschieben rot erwartet (Patch trifft nur die Fassade, `build_gate_card` loest `_load_gate_card_sections` im neuen Modul auf). Das ist der erwartete Rot-Test.
- [ ] Step 2: verschieben + Re-Export; im Test `import lib.context as context` durch `import lib.context_sync.compact as context` ersetzen (nur Importzeile, Assertion identisch).
- [ ] Step 3: `python3 -m pytest tests/test_gate_card_compact.py tests/test_compact_rule_channels.py tests/test_orchestrator_compact_sections.py tests/test_escalate_card_contract.py -q`, volle Suite, ac01 -> gruen.
- **Akzeptanz:** `python3 -m pytest tests/test_gate_card_compact.py::test_missing_gate_card_section_raises -q` gruen; Diff in der Testdatei besteht nur aus der Importzeile.
- Commit: `refactor: extract compact rules and gate card into context_sync`

### Task 7: `managed_html.py` (L3)

**Agent:** `senior-developer`. **Depends on:** 6. **Files:** Create `scripts/lib/context_sync/managed_html.py`; Modify `context.py`, Map. **Interfaces:** Produces `_update_managed_html_block`, `_sync_managed_block_context`, ...; Consumes `base`, `reader`, `static` (`_ensure_context_file`, Aufruf bei Ist-Zeile 859), `TemplateBuilder` (Ist-Zeile 704).
- Steps wie Task 3. Tests: `tests/test_context_managed_block_shrink.py tests/test_gate_card_compact.py tests/test_context_file_modes.py`.
- **Akzeptanz:** wie Task 2.
- Commit: `refactor: extract managed html block sync into context_sync`

### Task 8: `managed_block.py` (L3) inkl. Patch-Ziel-Migration

**Agent:** `senior-developer`. **Depends on:** 7. **Files:** Create `scripts/lib/context_sync/managed_block.py`; Modify `context.py`, `tests/test_context_profile_shared_file.py` (Zeile 42-55), Map. **Interfaces:** Produces `_build_managed_block`; Consumes `base`, `compact` (`build_gate_card`, `compact_embedded_rule`), `TemplateBuilder`.
- [ ] Step 1: Fixture `captured` bleibt unveraendert -> nach dem Verschieben rot (Recorder auf Fassade wirkungslos). Step 2: verschieben; in der Fixture `import lib.context as context` -> `import lib.context_sync.managed_block as context`. Step 3: `python3 -m pytest tests/test_context_profile_shared_file.py tests/test_agents_md_shared_context_convergence.py tests/test_embed_rules_channel.py tests/test_context_compact_mode.py tests/test_compact_rule_channels.py -q`, volle Suite, ac01 -> gruen.
- **Akzeptanz:** `_build_managed_block` (~473 Zeilen) bleibt **ungeteilt** (Teilung waere Verhaltensrisiko, Out-of-Scope, siehe Risiken); Datei <= 600.
- Commit: `refactor: extract managed block builder into context_sync`

### Task 9: `provider_sync.py` (L3)

**Agent:** `senior-developer`. **Depends on:** 8. **Files:** Create `scripts/lib/context_sync/provider_sync.py`; Modify `context.py`, Map. **Interfaces:** Produces `_sync_opencode_context`, `_cleanup_bootstrap_block`, `omit_unresolved_placeholder_lines`, `_sync_continue_context`, `_update_continue_config_managed_block`, `_UNRESOLVED_PLACEHOLDER_RE`, `_CONTINUE_MANAGED_BEGIN/END`.
- Tests: `tests/test_bootstrap_submarkers.py tests/test_check_ignored_absent.py tests/test_continue_rule_frontmatter.py tests/test_opencode_primary_edit_lock.py`.
- **Akzeptanz:** `extensions.py:82` und `sync_pipeline.py:54` (`omit_unresolved_placeholder_lines`) weiter gruen ueber die Fassade.
- Commit: `refactor: extract opencode and continue context sync`

### Task 10: `settings.py` und `init_files.py`

**Agent:** `senior-developer`. **Depends on:** 9. **Files:** Create `scripts/lib/context_sync/settings.py`, `scripts/lib/context_sync/init_files.py`; Modify `context.py`, Map. **Interfaces:** Produces Settings-Gruppe (inkl. `apply_settings_surface_shape`, `_init_provider_settings_json`, `init_settings_json`, `init_settings_local_json`) und Init-Gruppe (`init_claude_personal`, `init_opencode_personal`, `ensure_gitignore_entries`, `CLAUDE_LOCAL_FILE`, `CLAUDE_PERSONAL_LEGACY_FILE`).
- Tests: `tests/test_settings_depth_and_deny.py tests/test_opencode_v2_surface.py tests/test_opencode_main_chat_entry_point.py tests/test_orchestrator_topology_entrypoint.py tests/test_gitignore_keep.py tests/test_gitignore_shadowing.py tests/test_gitignore_platform_defaults.py tests/test_check_ignored_absent.py`.
- **Akzeptanz:** wie Task 2; `ensure_gitignore_entries` weiter importierbar aus `lib.context` und `lib.gitignore`-Konstanten unveraendert (`GITIGNORE_BLOCK_BEGIN/END`).
- Commit: `refactor: extract settings and init file helpers into context_sync`

### Task 11: `prompts_snippets.py`

**Agent:** `senior-developer`. **Depends on:** 10. **Files:** Create `scripts/lib/context_sync/prompts_snippets.py`; Modify `context.py`, Map. **Interfaces:** Produces `sync_prompts_for_continue`, `sync_snippets_for_provider`, `SNIPPETS_DIR` (Hinweis: `SNIPPETS_DIR` Ist-Zeile 39, Nutzer vorab per Grep klaeren, sonst in `base`).
- Tests: `tests/test_context_prompt_index.py tests/test_snippet_copy_contract.py`.
- **Akzeptanz:** wie Task 2. `context.py` enthaelt nur noch Re-Exports + `_apply_context_filename_settings`, `_project_name`, `sync_context_for_provider`.
- Commit: `refactor: extract prompt and snippet sync into context_sync`

### Task 12: Produktions-Aufrufer auf neue Module umstellen

**Agent:** `senior-developer`. **Depends on:** 11. **Files:** Modify `scripts/lib/sync_pipeline.py` (49-60), `scripts/lib/cli_commands.py` (46, 235), `scripts/lib/extensions.py` (82), `scripts/lib/agent_sync.py` (1388). **Interfaces:** Consumes `context_sync.*`; `sync_context_for_provider` bleibt in `lib.context`.
- [ ] Step 1: Pro Aufrufer Importzeile auf das neue Modul umstellen (absolut `from lib.context_sync.x import ...` in `sync_pipeline.py`/`cli_commands.py`, relativ in `extensions.py`/`agent_sync.py`).
- [ ] Step 2: `python3 -m pytest tests/test_import_acyclicity.py tests/test_cli_commands*.py -q` (Dateinamen per Glob verifizieren), volle Suite, `python3 scripts/sync.py --validate` -> gruen.
- **Akzeptanz:** `grep -n "lib.context import\|\.context import" scripts/lib/sync_pipeline.py scripts/lib/cli_commands.py scripts/lib/extensions.py scripts/lib/agent_sync.py` zeigt nur noch `sync_context_for_provider`; Import-DAG gruen (kein Zyklus ueber lazy `agent_sync` <-> `context`).
- Commit: `refactor: point sync callers at context_sync modules`

### Task 13: Test-Importe umstellen (mechanisch)

**Agent:** `tester`. **Depends on:** 12. **Files:** Modify die Test-Dateien der Aufrufer-Liste (nur Importzeilen). **Interfaces:** keine Verhaltensaenderung.
- [ ] Step 1: Importziele je Name laut `public_surface.json`-Map umstellen; Tests, die nur `sync_context_for_provider` importieren, bleiben unveraendert.
- [ ] Step 2: volle Suite gruen. Diff darf ausschliesslich `from lib.context import` / `import lib.context as` Zeilen enthalten.
- **Akzeptanz:** `grep -rn "from lib.context import" tests` listet nur noch Namen, die in `context.py` selbst definiert sind.
- Commit: `test: import context helpers from context_sync modules`

### Task 14: Fassade reduzieren, Budget scharf, Doku

**Agent:** `senior-developer`. **Depends on:** 13. **Files:** Modify `scripts/lib/context.py`, `tests/test_context_split_characterization.py`, `tests/fixtures/context-split/public_surface.json`, `docs/ARCHITECTURE.md`. **Interfaces:** Produces schlanke `context.py` (<= 600, Ziel ~200 Zeilen).
- [ ] Step 1: Re-Exports ohne verbliebenen Importeur entfernen (Nachweis per Grep in `scripts/`, `tests/`); Re-Exports mit Importeur bleiben (kein Breaking Change fuer Projekt-Skripte, die `lib.context` nutzen koennten; Nachweis nicht moeglich, daher konservativ).
- [ ] Step 2: `xfail` im Budget-Test entfernen; `public_surface.json` auf die verbleibende Fassade reduzieren (dokumentierte, einmalige Aenderung).
- [ ] Step 3: Volle Suite, ac01, `python3 scripts/sync.py --validate`, `python3 scripts/sync.py --check` (falls vorhanden) -> gruen; `wc -l scripts/lib/context.py scripts/lib/context_sync/*.py` alle <= 600.
- **Akzeptanz:** alle Module <= 600 Zeilen; `hashes.json` (ac01) in `git diff` unveraendert; Sync-Selbstlauf erzeugt keinen Diff in gerenderten Dateien.
- Commit: `refactor: slim context.py to entry points after split`

## Risiken

| Risiko | Wirkung | Gegenmassnahme |
|---|---|---|
| Merge-Konflikte: #1194 (B), #1182/#1183/#1208/#1085c (C), #1161/#1086e/f (H), ausserdem jeder Hotfix auf `context.py` | verschobener Code, schwere Rebases | Start erst nach Merge aller C-Teile; Branch von frischem `origin/main`; waehrend der Laufzeit Freeze fuer `context.py`; Tasks klein, je ein Commit, `git diff --color-moved` im Review |
| Import-Zyklen: `context.py` <-> `agent_sync.py` (lazy 3311/1388), `extensions.py:82` lazy auf `context`, `context.py` laedt viele Module lazy | Zyklus erst zur Laufzeit sichtbar; `test_import_acyclicity.py` sieht lazy Importe nicht | Schichten L0-L3 strikt einhalten; neue Module importieren `lib.context` nie; Aufrufgraph in Task 0; Fehlerprobe `python3 -c "import lib.context_sync.managed_block"` je Modul isoliert in Tasks 2-11 |
| Monkeypatch-Stellen binden an den Modulnamen (`context.TemplateBuilder`, `context._load_gate_card_sections`) | Tests werden still wirkungslos oder rot | Tasks 6 und 8 migrieren genau diese zwei Stellen; Suche nach weiteren Patch-Stellen in Task 1 per Grep ueber `monkeypatch.setattr` und `patch(` (mein Grep deckte nur Standardmuster ab, rg war zeitweise nicht aufrufbar) |
| Relative Importe `.x` -> `..x` falsch | ImportError nur im Lazy-Pfad | AST-Hash-Test normalisiert `ImportFrom.level`, daher nicht gefangen: zusaetzlich Smoke-Test, der jede Funktion mit lazy Import ueber ihren Standard-Testlauf trifft; ac01 deckt die Hauptpfade ab |
| `_build_managed_block` (~473 Zeilen) bleibt gross | Datei ~480 Zeilen, innerhalb Budget | bewusst ungeteilt (Verhaltensrisiko); Teilung nur in eigenem Folgeissue |
| Python 3.9 | `tuple[...]`-Annotationen brechen ohne Future-Import | `from __future__ import annotations` in jedem neuen Modul; CI-3.9-Job beobachten |
| Scope-Explosion | Zusatz-Bugfixes im Zug des Moves | Regel "wortgleich"; AST-Hash-Test erzwingt es |

## Abweichung zur Roadmap

1. Issue #1086 nennt "over 2700 lines"; Ist-Stand **3495** (Roadmap stimmt, Issue veraltet). Gemessen mit Zeilenzaehlung in W.
2. `config_audit_providers.py:78` verweist `PROVIDER_TOUCHPOINTS` auf `scripts/lib/context.py` mit Muster `provider_dirs = {...}`; dieses Muster kommt in `scripts/lib` nicht mehr vor (Grep, nur `ignore_provider_dirs` in `sync_pipeline.py:1814`, `gitignore.py:256`). Der Touchpoint ist schon vor dem Split tot (still uebersprungen). Kein Teil dieses Plans; Hinweis fuer ein eigenes Issue.
3. Roadmap-Ankerangaben `context.py:204` (#1161), `:1710` (#1194), `:2147` (#1208): im Ist-Stand liegen sie in `_backup_context_file` (197-214), `apply_settings_surface_shape` (1656-1716) bzw. `_extract_rule_section` (2141-2169). Anker bleiben plausibel, aber nach dem Split wandern alle drei in `context_sync/*`.
4. Das Skript `check_plan_refs.py` existiert in W nicht (Glob ohne Treffer); die Frische-Check-Liste unten ist manuell zu pruefen.
5. Der Issue-Beleg `context.py:2709-2741` (#1086f `init_claude_personal`) ist verschoben auf 2844-2885.

## Frische-Check-Referenzen

- file: scripts/lib/context.py
- file: scripts/lib/context_sync/__init__.py
- file: scripts/lib/context_sync/base.py
- file: scripts/lib/context_sync/reader.py
- file: scripts/lib/context_sync/static.py
- file: scripts/lib/context_sync/adapters.py
- file: scripts/lib/context_sync/compact.py
- file: scripts/lib/context_sync/managed_html.py
- file: scripts/lib/context_sync/managed_block.py
- file: scripts/lib/context_sync/provider_sync.py
- file: scripts/lib/context_sync/settings.py
- file: scripts/lib/context_sync/init_files.py
- file: scripts/lib/context_sync/prompts_snippets.py
- file: scripts/lib/sync_pipeline.py
- file: scripts/lib/cli_commands.py
- file: scripts/lib/extensions.py
- file: scripts/lib/agent_sync.py
- file: scripts/lib/config_audit_providers.py
- file: scripts/lib/consistency/placeholders.py
- file: tests/test_import_acyclicity.py
- file: tests/test_ac01_render_identity.py
- file: tests/fixtures/ac01-baseline/hashes.json
- file: tests/test_gate_card_compact.py
- file: tests/test_context_profile_shared_file.py
- file: tests/test_context_split_characterization.py
- file: tests/fixtures/context-split/function_ast_hashes.json
- file: tests/fixtures/context-split/public_surface.json
- file: docs/specs/2026-11-11-context-split-1086i-spec.md
- file: docs/specs/2026-10-11-context-profiles-spec.md
- file: docs/superpowers/plans/2026-11-10-backlog-roadmap.md
- file: docs/ARCHITECTURE.md
- symbol: _build_managed_block
- symbol: _update_managed_html_block
- symbol: _write_reader_context
- symbol: _shared_context_users
- symbol: _has_capability
- symbol: _core_context_filename
- symbol: build_gate_card
- symbol: _load_gate_card_sections
- symbol: compact_embedded_rule
- symbol: sync_context_for_provider
- symbol: only_variables
- symbol: omit_unresolved_placeholder_lines
- symbol: enforce_context_hard_cap
- symbol: ensure_gitignore_entries
- symbol: apply_settings_surface_shape
- symbol: TemplateBuilder
- symbol: PROVIDER_TOUCHPOINTS
- issue: #1086
- issue: #1194
- issue: #1182
- issue: #1183
- issue: #1208
- issue: #1161
- issue: #1085
- issue: #1142
- issue: #1195
- issue: #885
- issue: #478
- issue: #1169 (Entscheidung 28)
- issue: #1086g (Entscheidung 24)
- pr: #1218 (gemergt, Basiswechsel auf 9aa0e0c0)
- ref: origin/main 9aa0e0c0
- decision: Roadmap-Entscheidungen 17-34 (decisions-part2, User-beantwortet)

## Entscheidungen (beantwortet)

Der Plan hatte keine offenen Fragen (Original-Abschnitt: "keine"). Bezug zu den Roadmap-Entscheidungen 17-34 (`decisions-part2`, User-beantwortet):

- Entscheidung 18 (#1086i: eigener Branch/PR direkt nach dem Phase-C-PR): Ausnahme zu "ein Phase = ein PR", eingearbeitet im Absatz nach der Abhaengigkeitstabelle.
- Entscheidung 17 (strikt ein PR je Phase, ein Commit je Task): Kontext; Phase-C-Teil-PRs sind Commits im einen Phase-C-PR.
- Entscheidung 24 (#1086g ohne Tier-Umbau geschlossen): keine Abhaengigkeit, Zeile in der Abhaengigkeitstabelle.
- Entscheidung 28 (#1161 Punkt 5, `hook_json_get_many`) und 29 (#1161 Punkt 2, Verzeichnis per Capability-Flag): landen nach dem Split, Zeile #1161 in der Abhaengigkeitstabelle.
- Entscheidung 25 (Co-Authored-By-Trailer): nicht betroffen, der Plan enthaelt keine entsprechende Constraint.

## Offene Entscheidungen (neu, ungeklaert)

- Paketname `context_sync` und Schichtung L0-L3 sind durch Entscheidungen 17-34 nicht gedeckt. Sie bleiben Vorschlag, bis Task 0 die Spec festschreibt (User-Freigabe). Alternative: `context.py` als Paket `context/` mit `__init__.py`; Empfehlung bleibt der Strangler mit `context.py` als Fassade, weil `git blame` und alle Importe unveraendert bleiben.

## Nicht verifiziert

- Nichts ausgefuehrt: weder Tests noch `--validate`; Gruenstand der Suite vor dem Split unbekannt (Task 1 Step 4 prueft ihn).
- Enden der Funktionsbloecke aus `def`-Startzeilen abgeleitet; Zeilenzahlen der Module sind Schaetzungen.
- Aufrufgraph zwischen den Funktionen nicht berechnet; Schichtung L0-L3 beruht auf den gelesenen Aufrufen (`_write_reader_context` -> `_shared_context_users` 629, `_sync_managed_block_context` -> `_ensure_context_file` 859, `_has_capability` 1409, `_split_context_file`/`_strip_user_notes` in 264-1313 und 3163-3171, `build_gate_card` 2822, `compact_embedded_rule` 2708). Ob `_sync_opencode_context` oder `_sync_continue_context` `_update_managed_html_block` nutzen, ist offen.
- Weitere Monkeypatch-Stellen ausser den zwei gefundenen: Grep war zeitweise nicht lauffaehig (rg EACCES); Muster eingeschraenkt.
- `tests/test_context_adapters.py:699`-Importnamen, Nutzer von `SNIPPETS_DIR`, `_COMPACT_PLATFORM_RULES` ausserhalb Tests: nicht gelesen.
- Existenz eines Abschnitts in `docs/ARCHITECTURE.md`, der Module auflistet; ob ein Test/Doku-Check Module in `scripts/lib` registriert (Strukturtest): nicht geprueft.
- Ob die `ac01`-Matrix alle Pfade in `provider_sync.py`/`prompts_snippets.py` (z.B. Continue-Prompts) abdeckt: nicht geprueft; ersatzweise AST-Hash-Pin.
- Python-3.9-Kompatibilitaet der Neu-Module: nur durch Regel, nicht durch Lauf.
- Stand der anderen Plaene (1194, 1182, 1183, 1208, 1161) zum Startzeitpunkt: Aenderungen an `context.py` dort koennen Zeilenbereiche verschieben.
- `origin/main` ist auf `9aa0e0c0` (PR #1218 gemergt, 32 Commits seit Basis `a3d65da4`). Alle Modul-Zeilenbereiche und Anker (3495 Zeilen, Def-Startzeilen der Schnitt-Tabelle, Aufrufer- und Test-Zeilen, Ist-Stand-Zeilen) beziehen sich auf `a3d65da4` und muessen gegen `9aa0e0c0` neu gemessen werden, bevor Task 0 startet. Nicht neu gemessen in diesem Schritt.

## Self-Review

- Jeder Task mappt auf genau eine Rolle (0: concept-specifier, 1/13: tester, Rest: senior-developer); Akzeptanzkriterien messbar (Grep, Zeilenzahl, rote/gruene benannte Tests).
- `Files:`/`Interfaces:` je Task; keine Parallelgruppe (strikt sequentiell, da dieselbe Datei `context.py` betroffen).
- `pipeline_stages` deckt die `implement`-Stage (Task 2 = erster Implementierungsschritt).
- #1086i genau einmal abgedeckt; kein TBD/TODO; Signaturen/Zeilen aus W gelesen (Funktionsliste per Grep ueber `def` am Dateianfang), Abweichungen oben.
- Entscheidungen 17-34 geprueft: 18 (eigener PR als einzige Ausnahme) im Absatz nach der Abhaengigkeitstabelle; 17, 24, 28, 29 eingearbeitet; keine offene Frage aus dem Original; Paketname/Schichtung als ungeklaerter Punkt markiert.
- Basiswechsel `origin/main` a3d65da4 -> 9aa0e0c0 (PR #1218, 32 Commits) in Status und Nicht verifiziert vermerkt; Zeilenangaben nicht neu gemessen.
- Frische-Check-Liste um #1169, #1086g, PR #1218, `origin/main 9aa0e0c0` und die Roadmap-Entscheidungen ergaenzt.
- Entscheidung 25 nicht zutreffend (kein Co-Authored-By-Constraint im Plan).
