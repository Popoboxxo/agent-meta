---
pipeline_stages:
  implement: 2
---

# Phase H Kontext/Token/Eval Implementation Plan

> Status: DRAFT
> Basis `origin/main a3d65da4`, Stand 2026-11-11. origin/main inzwischen `9aa0e0c0` (PR #1218 gemergt): alle file:line-Anker nach dem Rebase neu pruefen (siehe Nicht verifiziert). Roadmap-Phase **H**, Welle 4 (Abhaengigkeit: B, C, D-Strom C; parallel zu G). Entscheidungen 17-34 eingearbeitet (Abschnitt "Entscheidungen (beantwortet)").
> Roadmap: `docs/superpowers/plans/2026-11-10-backlog-roadmap.md` (Entscheidung 11 bindend, Risiko "#969 Interface-Umbau").
> Issues (je genau einmal): #969, #1161, #1115, #1014, #778, #779, #780, #960, #1167, #1158 (Rest K-01, K-13), #1159 (Rest K-12, K-16, K-17, F-PA1, F-PA2, F-OC2). #977 ist Phase A (nur Querverweis, hier nicht bearbeitet).

**Goal:** Per-Testfall-Schnittstelle plus McNemar im Eval-Gate (#969), Rest-Token-Reduktion (#1161), Re-Pin-Helper (#1115), und die M/L/XL-Themen (#1014, #778, #779/#780, #960, #1167) bis zur freigegebenen Spec bringen; S-Reste aus #1158/#1159 direkt erledigen.
**Architecture:** Phase H ist genau ein Phase-PR (Entscheidung 17), ein Commit je Task; die Bloecke sind nur Gliederung. Eval-Gate bleibt rueckwaertskompatibel: ohne `per_case`-Daten gilt unveraendert das tau-Kriterium. Kein Eingriff in `scripts/lib/context.py` (Split #1086i, Phase C).
**Tech Stack:** Python 3.9+ (stdlib, PyYAML-Ausnahme), pytest, bash-Hooks.
**Spec:** Pro Block unterschiedlich. #969 -> bestehende APPROVED Spec `docs/specs/2026-10-11-context-profiles-spec.md` (Zeile 22: `Status: APPROVED`, §9.1 / IC-36). Alle anderen M/L/XL-Issues: keine, siehe Task 0 (Sammel-Gate) bzw. Tasks 11, 14, 16, 19.

## Klassifikation (Spec/Plan-Gate)

| Issue | Klasse | Begruendung | Gate |
|---|---|---|---|
| #969 | M | Interface-Umbau `eval_gate.py` + Runner + Gate-Modul; IC-36 (McNemar "preferred") steht in der APPROVED Spec | Spec vorhanden |
| #1161 Pkt 4 | S | ein Aufrufpfad in `sync_pipeline.py` | direkt |
| #1161 Pkt 2 | M | aendert Render-Output (ac01-Pins) | Task 8 Spec, Entscheidung 29 (D-H2) |
| #1161 Pkt 5 | M | Security-Hooks; Issue: "decision task" | Phase D Task 5 (Spec, Entscheidung 28, User-Freigabe); H nur Restmigration Task 10 |
| #1115 | S | ein Helper-Skript + Doku-Zeile, Toleranzen unveraendert | direkt |
| #1014 | **XL** | 34 Rollen, 8 Muster, 4 PRs | Task 0 (Concept, dann Spec) |
| #778 | M | Design-Issue, F-1..F-6 ohne Umsetzungsbeschluss | Task 14 Concept/Spec |
| #779 | M (Rest IT-2, IT-4) | Rest ist Daten + Registrierungsentscheidung | Task 11 Spec |
| #780 | M | Generator (Design C) gebaut; Rest = Doku-Regel, Guard-Test, Beispieldaten | Task 11 Spec |
| #960 | L | `model_range` quer durch Config, Schema, Orchestrator | Task 16 Spec |
| #1167 | M | Format-Entscheidung + Validator + Template-Gating | Task 19 Spec + Entscheidung 34 (D-H4) |
| #1158 Rest (K-01, K-13) | S | Verifikation + Test | direkt |
| #1159 Rest | S je Punkt | Doku/Test/mechanisches Rename | direkt |

Keine Implementierungs-Task eines M/L/XL-Blocks ist ausfuehrbar, bevor die zugehoerige Gate-Task `Status: APPROVED` erreicht hat. Tasks sind pro Block markiert mit `Gate:`.

## Abhaengigkeiten / Reihenfolge

| Abhaengigkeit | Phase | Wirkung auf H |
|---|---|---|
| #1086i `context.py`-Split | C (zuletzt) | **Reihenfolge: H laeuft nach dem Split (Entscheidung 18: eigener PR direkt nach Phase C).** Task 7 (#1161 Pkt 4) fasst bewusst `context.py` nicht an (Backup-Schreiber `_backup_context_file` bleibt unveraendert, Prune-Erweiterung sitzt in `sync_pipeline.py`). Falls Spec/Review doch eine Aenderung an `_backup_context_file` verlangt, gehoert sie nach `scripts/lib/context_sync/base.py` und rebased auf den Split (siehe `2026-11-11-phase-c-1086i-context-split.md`, Modulschnitt-Tabelle L0). Vor dem Split ist #1161 nicht zu mergen, sobald `context.py` beruehrt wird. |
| #1182/#1183/#1208/#1085c | C | beruehren `context.py`/`_build_managed_block`; keine Dateiueberlappung mit Task 7, aber Task 12/17 (Re-Pin) rebasen auf deren `tests/test_context_budgets.py`-Pins |
| Phase D (Hooks, Guard) | D, Welle 3; Strom A (#1181) nach F (Entscheidung 19) | **Owner von `hook_json_get_many` ist Phase D** (#1169: D-Task 5 Spec mit User-Freigabe, D-Task 7 Impl; Entscheidung 28, Roadmap Zeile 422). H baut die Funktion nicht erneut. Reihenfolge: D-Spec -> D-Impl -> D gemergt -> H Task 10 (Restaufrufe). D aendert `hooks/1-generic/lib/hook_common.sh` und `orchestrator-guard-impl.sh` (#1210, #1217, #1169). H rebased nach D, nie parallel |
| Phase E/F (Templates/Presets) | E, F | Tasks 20/21 (REQ-Gating) beruehren `agents/1-generic/*.md`; nach E/F rebasen |
| Phase A #977 | A | Tracker-Update dort; H setzt keinen Kommentar |

## Global Constraints

- Python 3.9 kompatibel (`from __future__ import annotations`, kein `X | Y` zur Laufzeit, kein `match`; `math.comb` ist ab 3.8 verfuegbar).
- Nur stdlib + PyYAML (ADR 0001). Provider-agnostisch ueber Config-Keys/Capability-Flags, kein `if provider == "Name"`.
- Commits: Conventional Commits, Englisch, <= 72 Zeichen, ein Commit pro Task (Entscheidung 17). Alle Tasks dieses Plans liegen im einen Phase-H-PR. Commit-/PR-Texte spaeter als Datei.
- Kein Worktree-Isolation-Argument. Tests: `python3 -m pytest <datei>::<test>`; zusaetzlich `python3 scripts/sync.py --validate`.
- **Keine kostenpflichtigen Laeufe** in diesem Plan. Task 5 ist ein User-Gate; er wird nie automatisch ausgefuehrt.
- Toleranz-Konstanten in `tests/test_context_budgets.py` (`TOLERANCE_MAX_BYTES`, `TOLERANCE_MIN_BYTES`, `TOLERANCE_RATIO`) bleiben unveraendert.
- Golden-/Hash-Fixtures (`tests/fixtures/ac01-baseline/hashes.json`, `tests/fixtures/slimming-golden/*`) nur mit dokumentiertem Grund neu pinnen; kein Neu-Einfrieren um einen roten Test zu loeschen.
- Hook-Aenderungen: Header-`version`/`changelog` in `hook_common.sh` pflegen; deployte Kopie `.agents/hooks/lib/hook_common.sh` wird durch Sync erzeugt, nicht von Hand editiert.

## Abweichung zur Roadmap (in W gelesen)

1. **#969:** `eval_gate.py:28-33` bestaetigt "Deliberately deferred: paired McNemar". Roadmap-Verdikt TEILWEISE stimmt. Baseline-Run ist in `scripts/run_role_routing_eval.py:930ff` (`main`) fertig verdrahtet inkl. `eval_gate.run_with_approval` (`:1021`) und `build_baseline` (`:287`); kein Runner-Code fehlt fuer den Lauf selbst. Offen ist nur der User-Gate-Schritt.
2. **#1161 Pkt 1:** gebaut (`scripts/lib/agents.py:515-521`, `separators=(",", ":")`, `name_index` weiter vorhanden in `agents.py:343`; Issue-Anker `agents.py:515` stimmt). Re-Pin-Kommentar G7 in `tests/test_context_budgets.py:291-299`. Ob `name_index` Duplikate (3,5k Tokens) noch enthaelt: nicht verifiziert.
3. **#1161 Pkt 3:** gebaut: `rules/1-generic/branch-guard.md` verweist die Luecken-Liste auf `docs/concepts/branch-guard-known-limits.md` (Zeile 21); die Abschnitte "Guard-Terminologie" (Z. 5) und "Bekannte Grenzen" (Z. 18) stehen aber weiterhin im always-on Rule-Text, nur gekuerzt. Roadmap "Punkt 3 gebaut" nur teilweise belegt; wird in Task 8 mit Messung geklaert.
4. **#1161 Pkt 4:** Roadmap sagt offen. In W existiert `prune_sync_backups` (`scripts/lib/generated_file_drift.py:199`), aufgerufen ueber `_prune_managed_sync_backups` (`scripts/lib/sync_pipeline.py:1005`) mit `SYNC_BACKUP_MAX_PER_SOURCE = 3` (`:946`) fuer `agents_dir`, `rules_dir`, `skills_dir`, `hooks_dir`, `commands_dir` (`_managed_dirs_for_prune`, `:957-1002`). Die "168 Backups im Agent-Verzeichnis" sind damit seit #1081 abgedeckt. Offen bleibt nur das Verzeichnis der Kontextdatei (Backups aus `_backup_context_file`, `scripts/lib/context.py:197-212`) -> Task 7. Roadmap-Anker `context.py:204` ist die Zeile `backup = target_path.with_name(...)` innerhalb der Funktion ab `:197`.
5. **#1161 Pkt 5:** `hook_common.sh` liegt unter `hooks/1-generic/lib/hook_common.sh` (nicht `hook_common.sh:63` im Root); `hook_json_get` ab Zeile 63, ein `python`-Prozess pro Feld. 28 Aufrufe in 6 Dateien (`orchestrator-guard-impl.sh` 9, `repo-containment-impl.sh` 5, `lifecycle-check.sh` 3, `sync-on-config-change.sh` 2, `dod-push-check.sh` 2, `hook_common.sh` 7 inkl. interner Nutzung). Zuordnung Entscheidung 28: Pkt 5 gehoert zu Phase D (#1169); H uebernimmt nur die Restaufrufe (Task 10).
6. **#1115:** Issue-Anker `tests/test_context_budgets.py:270` (`_IST_FULL`) und `:524` (`_IST_COMPACT`) sind veraltet: `_IST_FULL` steht auf `:300`, `_IST_COMPACT` auf `:582`. `measure_artifacts` ist `scripts/lib/context_report.py:130`.
7. **#779:** IT-1 (`openscad-developer` hat `routing_patterns`) und IT-5 (Daten-Duplikat; `routing.intent_keywords` existiert nicht mehr, `tests/test_routing_tool_definitions.py:47`) sind gebaut. IT-3/IT-6/IT-7: Tests `tests/test_routing_overlap.py` und `tests/test_routing_keyword_overlap_check.py` existieren (Inhalt nicht gelesen). IT-2: `agents/1-generic/provider-expert.md` existiert, in `config/role-defaults.yaml` kein Eintrag (0 Treffer) -> offen. IT-4: offen (Daten).
8. **#780:** Design C ist generatorseitig gebaut: `scripts/lib/delegation_table.py:229` `_select_examples` mit sprachgetaggten Mappings, Fallback-INFO `routing.examples-language-fallback`, Test `tests/test_routing_tool_definitions.py:219`. Offen: AC1 (dokumentierte Regel), AC3 (DE-Daten je Rolle: `config/role-defaults.yaml:189-190` zeigt noch flache Listen), AC4 (Guard-Test gegen sprachspezifische Keywords). Der Code-Kommentar `delegation_table.py:253` nennt das selbst "passthrough-only until bilingual data exists".
9. **#1158 K-01:** Templates sind gegated (`agents/1-generic/orchestrator.md:385-386`, `principal-developer.md:171`, `senior-developer.md:164`). Gerenderte Dateien (`.claude/agents/`) liegen in W nicht im Repo; Drift gegen gerenderten Output nicht pruefbar -> Task 12. **K-13:** der Anker `config.py:2337-2338` zeigt auf `PROJECT_SPECIFIC_AGENTS`, nicht auf einen True/False-Default; `standalone.py:130-134` hat `_CONDITIONAL_FALSE_FLAGS` (alle `false`). Der "inkonsistente Default" ist so nicht reproduzierbar -> Task 12 klaert den eigentlich gemeinten Schalter.
10. **#1159 F-PA2:** Der Default `"Opencode"` bei `rules.py:478` existiert nicht mehr (`rules.py:478` ist `provider: str` ohne Default; `rules.py:583` Default `"Claude"`). Offen: Literale als Dict-Keys in `external_tools_drift.py:187-189` und `providers.py:358`.
11. **#1159 K-12:** `config/project-config.schema.json:1160-1162` markiert `mcp-registry` bereits als "DEPRECATED — no longer read"; Treffer in `scripts/lib/mcp.py:427,477` und `mcp_provider_config.py:409-664` sind nur Log-Labels. Roadmap "offen" -> faktisch dokumentiert; Task 15 verifiziert und schliesst ab.
12. **#1159 F-PA1:** Funktionen liegen in `scripts/lib/isolation.py` (`_sync_opencode_runtime_gate` `:725`, `rollback_opencode_runtime_gate` `:1156`, `reconcile_opencode_surface_gate` `:1751`), importiert in `cli_commands.py:239-245`, nicht in `cli_commands.py:324-360` definiert. 39 Fundstellen in 6 Testdateien.
13. **#1167:** Issue-Belege nicht alle reproduzierbar: `docs/REQUIREMENTS.md:4` nennt zwei Formate (`REQ-xxx` dreistellig oder thematisch `REQ-CMD-xx`); `config/role-defaults.yaml` hat REQ-Text bei `:179-200` und `:2668` (`REQ-ID vergeben`), nicht `:2694`; `validator.md:38-39,53` und `bug-feature-analyzer.md:42,84,134` sind ungegated, `validator.md:97` gegated.
14. `scripts/check_plan_refs.py` existiert in W nicht (Glob leer). Frische-Check dieses Plans manuell oder nach Anlage des Skripts.

## Entscheidungen (beantwortet)

Quelle: Roadmap-Entscheidungen 17-34 (`docs/superpowers/plans/2026-11-10-backlog-roadmap.md`, User-beantwortet, bindend). Originale Plan-IDs in Klammern.

| Nr. | Entscheidung | Wirkung auf diesen Plan |
|---|---|---|
| 17 | Ein PR je Phase, ein Commit je Task | Architecture und Global Constraints angepasst; Task 0 und Task 10 auf je einen Commit |
| 18 | `context.py`-Split (#1086i) ist eigener PR direkt nach Phase C | H laeuft nach dem Split (Abhaengigkeiten) |
| 19 | Kette #1187 -> #1186 -> #1188 -> #1181 -> #1141 | H nach F und nach D-Strom A (#1181); #1187 ist nicht Teil dieses Plans |
| 25 | #1168: Trailer aus dem Task-Prompt, Git-Agent uebernimmt wortgleich | Dieser Plan enthaelt keine Trailer-Vorgabe; keine Aenderung noetig |
| 28 | (D-H1) `hook_json_get_many`: JSON einmal parsen, NUL-getrennt, `read -r -d ''`, bash 3.2, kein `eval`; Spec vorab mit User-Freigabe | **Owner Phase D** (#1169: D-Task 5 Spec, D-Task 7 Impl). H-Task 9 entfaellt (keine doppelte Implementierung). H-Task 10 migriert nur die Restaufrufe, erst nach D-Merge. Abstimmung D/H: siehe Abhaengigkeiten |
| 29 | (D-H2) Agent-Verzeichnis in AGENTS.md nur fuer Provider ohne eigene Agent-Liste, per Capability-Flag, kein Provider-Namens-Branching | Task 8 Spec (Pkt 2); Flag-Name und Provider-Liste offen (O-H1); Umsetzung als Task 10b aus der Spec |
| 34 | (D-H3) Deutsche Routing-Keywords bleiben; Guard-Test friert die Menge ein | Tasks 11/12: Allowlist = Ist-Menge, neue sprachspezifische Keywords verboten |
| 34 | (D-H4) Format `REQ-<AREA>-<NN>` (kanonisch, #1167) | Tasks 19-21: ein Format; Ziffernzahl offen (O-H2) |
| 34 | (D-H5) `provider-expert` wird als `name_only` registriert | Task 11 Spec, Task 13 Eintrag in `config/role-defaults.yaml` |

Nicht bei 17-34 beantwortet, daher offen (nicht geraten):

## Offene Entscheidungen (neu, ungeklaert)

- **O-H1 (Entscheidung 29):** Name und Ort des Capability-Flags (Vorschlag `roster_in_harness`; `config/provider-capabilities.yaml` nicht gelesen) und die Liste der Provider, die das Flag setzen. Klaerung in Task 8 (Spec). Hinweis: Opencode hat laut `tests/test_context_budgets.py:308` ein `harness-roster`; Gemini nicht verifiziert.
- **O-H2 (Entscheidung 34, D-H4):** Ziffernzahl im Regex (`\d{2,3}` im Vorschlag, alternativ `\d{2}`). Klaerung in Task 19 (Spec).
- **O-H3 (Entscheidung 28):** Restaufrufe `hooks/1-generic/lifecycle-check.sh` (3) und `hooks/1-generic/sync-on-config-change.sh` (2) sind weder in D-Task 5-7 noch in H-Task 10 erfasst. Zuordnung offen.
- **O-H4 (Entscheidung 17):** Zeitpunkt der Eroeffnung des einen Phase-H-PR, solange Gate-Tasks (0, 8, 11, 14, 16, 19) nicht APPROVED sind.
- **O-H5 (Entscheidung 30, #339):** Task 19 nennt #339 nur als Abgrenzung. Ob und wie #339 die REQ-ID-Spec beruehrt, ist offen. Die Neufreigabe der #339-Spec durch den User (Entscheidung 30) ist nicht Teil dieses Plans.

## File Structure

- Modify: `scripts/lib/eval_gate.py` — `mcnemar_exact`, Per-Testfall-Pfad in `evaluate_gate`, Docstring-Update (Tasks 1-2).
- Modify: `scripts/run_role_routing_eval.py` — `compute_case_outcomes`, `per_case` im Baseline-Dokument (Task 3).
- Modify: `scripts/lib/context_profile_gate.py` — `_as_candidate` reicht `per_case` durch (Task 4).
- Modify: `tests/test_eval_gate.py`, `tests/test_eval_baseline_schema.py`, `tests/test_context_profile_gate.py` (Tasks 1-4).
- Create: `scripts/measure_context_repin.py`, `tests/test_context_repin_helper.py` (Task 6); Modify: `rules/2-platform/agent-meta-conventions.md` (Task 6).
- Modify: `scripts/lib/sync_pipeline.py` (`_managed_dirs_for_prune`), `tests/test_generated_file_drift.py` (Task 7).
- Create: `docs/specs/2026-11-11-context-token-1161-spec.md` (Task 8); danach Modify: `templates/context/agents-managed.md`, `tests/fixtures/ac01-baseline/hashes.json`, `tests/test_context_budgets.py` (Task 8/10b, gated); `hooks/1-generic/repo-containment-impl.sh`, `hooks/1-generic/dod-push-check.sh` (Task 10, nach Phase D). `hooks/1-generic/lib/hook_common.sh`, `hooks/1-generic/orchestrator-guard-impl.sh`, `tests/test_hook_common_lib.py` gehoeren Phase D (Entscheidung 28).
- Create: `docs/concepts/evidence-discipline-1014.md`, `docs/specs/2026-11-11-evidence-discipline-1014-spec.md` (Task 0).
- Create: `docs/specs/2026-11-11-routing-language-779-780-spec.md` (Task 11); danach Modify: `config/role-defaults.yaml`, `tests/test_routing_language_guard.py` (neu), `docs/guides/` Regel-Absatz (Tasks 12-13).
- Create: `docs/concepts/cross-cutting-findings-778.md` (Task 14).
- Create: `docs/specs/2026-11-11-model-range-960-spec.md` (Task 16).
- Create: `docs/specs/2026-11-11-req-id-format-1167-spec.md` (Task 19); danach Create `scripts/lib/consistency/req_format.py` und `tests/test_req_id_format.py`; Modify: Templates/Presets laut Task 20-21.
- Create: `tests/test_dod_gating_rendered.py` (Task 18).
- Modify (Doku/Config): `.meta-config/project.yaml` (K-17), `docs/REQUIREMENTS.md` (K-17/K-11 nur falls Spec verlangt), `CLAUDE.md`-Abschnitt "Eigene Notizen" (K-16, wird von Sync nicht ueberschrieben) (Task 17).
- Modify: `scripts/lib/isolation.py`, `scripts/lib/cli_commands.py`, `scripts/lib/sync_pipeline.py` und 6 Testdateien (F-PA1, Task 22); `scripts/lib/external_tools_drift.py`, `scripts/lib/providers.py`, `tests/test_provider_agnostic_dispatch.py` (F-PA2, Task 23).

---

## Block A: #969 Eval-Gate (M, Spec vorhanden: IC-36 in context-profiles-spec)

Design (aus gelesenem Code abgeleitet): `compute_metrics` (`run_role_routing_eval.py:186`) bildet je Fall ein `grades`-Dict mit `correct`, `collision`, `wrong_pipeline`, `clarified` und verwirft es nach der Aggregation. Neu: `compute_case_outcomes` liefert `{case_id: {"correct": bool, "collision": bool, "ambiguous": bool, "wrong_pipeline": bool, "clarified": bool}}`. Das Baseline-Dokument bekommt optional `per_case = {model_class: {case_id: [0|1 je Run fuer "correct"]}}`. `evaluate_gate(baseline, candidate, k=2.0, alpha=0.05)`: besitzen beide Seiten `per_case`, wird fuer `top1_accuracy` und `collision_accuracy` zusaetzlich ein exakter McNemar-Test auf den gepaarten Faellen gefahren (Baseline-Ausgang je Fall = Mehrheit ueber die Baseline-Laeufe, ties -> falsch). `failed`, wenn der Test eine signifikante Verschlechterung (p < alpha, c > b) zeigt ODER das tau-Kriterium reisst. Ohne `per_case` bleibt das Verhalten byte-identisch (Rueckwaertskompatibilitaet, vorhandene Tests `tests/test_eval_gate.py` bleiben gruen).

### Task 1: `mcnemar_exact` (pure Funktion)

**Agent:** `tester` (Test), `developer` (Impl). **Depends on:** —. **Gate:** keins (Spec vorhanden). **Files:** Modify `scripts/lib/eval_gate.py`, `tests/test_eval_gate.py`. **Interfaces:** Produces `eval_gate.mcnemar_exact(b: int, c: int) -> float` (zweiseitiger exakter Binomial-p-Wert, `b` = Baseline richtig/Kandidat falsch... Konvention: `c` = Baseline richtig, Kandidat falsch; `b` = Baseline falsch, Kandidat richtig; Test auf `c > b`). Consumes: `math.comb`.
- [ ] Step 1: Tests in `tests/test_eval_gate.py` (fail): `test_mcnemar_no_discordant_pairs`: `eg.mcnemar_exact(0, 0) == 1.0`; `test_mcnemar_symmetric`: `eg.mcnemar_exact(3, 3) == 1.0`; `test_mcnemar_known_value`: `abs(eg.mcnemar_exact(0, 8) - 2 * 0.5**8) < 1e-12` (= 0.0078125); `test_mcnemar_is_symmetric_in_arguments`: `eg.mcnemar_exact(2, 9) == eg.mcnemar_exact(9, 2)`; `test_mcnemar_rejects_negative`: `pytest.raises(ValueError)` fuer `(-1, 2)`.
- [ ] Step 2: `python3 -m pytest tests/test_eval_gate.py -k mcnemar -q` -> Erwartung: 5 failed (AttributeError).
- [ ] Step 3: Implementieren: `n = b + c`; `n == 0 -> 1.0`; `k = min(b, c)`; `p = 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2**n`; `return min(1.0, p)`; Negativ-Eingaben -> `ValueError`.
- [ ] Step 4: Schritt-2-Befehl -> 5 passed; `python3 -m pytest tests/test_eval_gate.py -q` komplett gruen.
- Akzeptanz: alle fuenf Tests gruen, kein bestehender Test rot.
- Commit: `feat(eval): add exact McNemar test to eval_gate`

### Task 2: `evaluate_gate` mit Per-Testfall-Pfad

**Agent:** `tester`, `developer`. **Depends on:** 1. **Files:** Modify `scripts/lib/eval_gate.py` (Funktion `evaluate_gate` `:331`, Docstring-Kopf `:28-33`), `tests/test_eval_gate.py`. **Interfaces:** Produces `evaluate_gate(baseline: dict, candidate: dict, k: float = 2.0, alpha: float = 0.05) -> str`; Schema-Erweiterung `baseline["per_case"] = {cls: {case_id: [0|1, ...]}}`, `candidate["per_case"] = {cls: {case_id: 0|1}}` (nur fuer `top1_accuracy`). Consumes `mcnemar_exact`.
- [ ] Step 1: Tests (fail): (a) `test_per_case_absent_is_unchanged`: bestehender Gate-Fall ohne `per_case` liefert dasselbe Ergebnis wie vorher (Referenz: vorhandener Test, nicht neu schreiben); (b) `test_mcnemar_significant_regression_fails`: Baseline-Aggregate und Kandidaten-Aggregat innerhalb tau (Kandidat = Baseline-Mittel - 0.5 pp), aber `per_case` mit 12 Faellen, Baseline Mehrheit richtig, Kandidat in 10 davon falsch und in 0 umgekehrt -> `eg.evaluate_gate(base, cand) == eg.FAILED`; (c) `test_mcnemar_insignificant_stays_passed`: 3 diskordante Paare (c=3, b=0 -> p=0.25) -> `PASSED`; (d) `test_per_case_corpus_mismatch_is_not_evidenced`: Case-ID-Menge von Baseline und Kandidat verschieden -> `NOT_EVIDENCED`; (e) `test_per_case_invalid_value_is_not_evidenced`: Wert `2` oder `True` -> `NOT_EVIDENCED`, nie Exception.
- [ ] Step 2: `python3 -m pytest tests/test_eval_gate.py -q` -> Erwartung: (b), (d), (e) failed.
- [ ] Step 3: Implementieren. Hilfsfunktion `_paired_regression(base_runs_by_case: Mapping, cand_by_case: Mapping, alpha: float) -> Optional[bool]` (None = nicht auswertbar -> `unevidenced`). Mehrheit: `sum(runs) * 2 > len(runs)`. Docstring-Kopf: den "Deliberately deferred"-Absatz durch eine Beschreibung des Per-Testfall-Pfads ersetzen.
- [ ] Step 4: `python3 -m pytest tests/test_eval_gate.py tests/test_context_profile_gate.py -q` -> alles gruen.
- Akzeptanz: (b) `FAILED`, (c) `PASSED`, (d)/(e) `NOT_EVIDENCED`; Rueckwaertskompatibilitaet durch unveraenderte Bestandstests belegt.
- Commit: `feat(eval): use paired McNemar when per-case results exist`

### Task 3: Runner liefert Per-Testfall-Ergebnisse

**Agent:** `tester`, `developer`. **Depends on:** 2. **Files:** Modify `scripts/run_role_routing_eval.py` (`compute_metrics` `:186`, `run_class` `:769`, `build_baseline` `:287`, `validate_baseline` `:363`), `tests/test_eval_baseline_schema.py`. **Interfaces:** Produces `compute_case_outcomes(cases: Sequence[dict], predictions: Mapping[str, Optional[dict]]) -> Dict[str, dict]`; `build_baseline` schreibt `per_case` (Schema-Version bleibt `SCHEMA_VERSION = 1`, Feld optional; `validate_baseline` akzeptiert fehlendes Feld). Consumes: `compute_metrics`-Gradelogik (bestehende `normalize_target`, kein zweiter Matching-Pfad).
- [ ] Step 1: Tests (fail): `test_compute_case_outcomes_matches_metrics`: mit den `CASES` aus der Testdatei und einer Prediction-Map gilt `mean(correct) * 100 == compute_metrics(...)["top1_accuracy"]` (Konsistenz, keine zweite Wahrheit); `test_build_baseline_includes_per_case`: Ergebnis hat `per_case[cls][case_id] == [1, 0, 1]` bei drei Laeufen; `test_validate_baseline_accepts_missing_per_case`; `test_validate_baseline_rejects_non_binary_per_case`.
- [ ] Step 2: `python3 -m pytest tests/test_eval_baseline_schema.py -q` -> Erwartung: 4 neue failed.
- [ ] Step 3: Implementieren: `compute_metrics` ruft intern `compute_case_outcomes` (Refactor ohne Ergebnisaenderung); `run_class` haengt je Lauf `"case_outcomes"` an das Run-Dict; `build_baseline` aggregiert.
- [ ] Step 4: `python3 -m pytest tests/test_eval_baseline_schema.py tests/test_eval_gate.py -q` gruen. Kein Provider-Aufruf, kein Netz.
- Akzeptanz: Konsistenztest gruen; bestehende Baseline-JSONs unter `tests/routing-llm-eval/roles/baseline/` (falls vorhanden) validieren weiter.
- Commit: `feat(eval): record per-case outcomes in role-routing baseline`

### Task 4: `context_profile_gate` reicht `per_case` durch

**Agent:** `tester`, `developer`. **Depends on:** 2, 3. **Files:** Modify `scripts/lib/context_profile_gate.py` (`_as_candidate` `:52`), `tests/test_context_profile_gate.py`. **Interfaces:** Consumes `evaluate_gate`; Produces Candidate mit `per_case` (Mehrheit je Fall ueber die Laeufe des Kandidatendokuments).
- [ ] Step 1: Test (fail): `test_as_candidate_collapses_per_case`: Dokument mit `per_case` `{"c1": [1,1,0]}` ergibt Candidate-`per_case` `{cls: {"c1": 1}}`; `test_gate_state_uses_mcnemar`: zwei JSON-Dokumente (`profile: full` Baseline, `profile: compact` Kandidat, beide `evidence.status: evidenced`) mit signifikanter Per-Fall-Verschlechterung ergeben `context_profile_gate_state(root) == "not-evidenced"`.
- [ ] Step 2: `python3 -m pytest tests/test_context_profile_gate.py -q` -> Erwartung: 2 failed.
- [ ] Step 3: Implementieren (`_as_candidate` um `per_case`-Kollaps erweitern; Baseline-Dokument geht unveraendert durch `dict(baseline)`).
- [ ] Step 4: Schritt-2-Befehl gruen; `python3 -m pytest tests/test_eval_gate.py tests/test_eval_baseline_schema.py -q` gruen.
- Akzeptanz: beide Tests gruen; ohne `per_case` identisches Verhalten.
- Commit: `feat(eval): pass per-case results through context profile gate`

### Task 5: User-Gate Baseline-Run (nie automatisch ausfuehren)

**Agent:** `main_chat` (User-Entscheidung), danach `tester` fuer den Lauf. **Depends on:** 1-4 gemergt. **Files:** keine Aenderung im Plan; Lauf erzeugt `tests/routing-llm-eval/roles/baseline/<datum>-<label>-<profil>.json` (Name aus `baseline_filename`, `run_role_routing_eval.py:520`) oder `runs/<datum>-qg1-<label>.json` (Skip-Record).
- [ ] Step 1 (ohne Kosten): `python3 scripts/run_role_routing_eval.py --estimate-only --model-class <name>=<provider>:<modell> --repeat 3 --price-date <ISO-Datum> --price-source <Quelle>` ausfuehren. Genaue Flag-Namen vorher in `build_parser` (`run_role_routing_eval.py:830`) nachlesen; `--estimate-only` laut `:985` vorhanden. Erwartung: Ausgabe von `eval_gate.format_estimate` mit Fallzahl x Modelle x Laeufe, Kosten in USD und `evidence preview`.
- [ ] Step 2: Schaetzung (Kosten, Preisquelle, `UNVERIFIED`-Hinweis) dem User zeigen. **Stopp.** Ohne ausdrueckliches "yes"/"ja" ist `SKIPPED-BY-USER` ein gueltiges Ergebnis: Gate zaehlt als "not proven", `compact` bleibt opt-in, keine Doku darf Verifikation behaupten.
- [ ] Step 3 (nur nach User-Ja, mit `--approval yes`): Lauf mit mindestens zwei Modellklassen und `--repeat 3` (AC-02: `MIN_MODEL_CLASSES = 2`, `MIN_BASELINE_RUNS = 3`, `eval_gate.py:53-54`); danach `python3 -m pytest tests/test_eval_baseline_schema.py -q`.
- Akzeptanz: entweder Skip-Record mit `status == "SKIPPED-BY-USER"` oder Baseline mit `evidence.status` gesetzt und gueltigem Schema; **dieser Plan fuehrt Step 3 nie selbst aus.**
- Commit (nur falls Baseline-Datei entsteht und freigegeben ist): `test(eval): add role-routing baseline run`

---

## Block B: #1115 Re-Pin-Helper (S)

### Task 6: Helper, der den Re-Pin-Block ausgibt

**Agent:** `tester`, `developer`. **Depends on:** —. **Files:** Create `scripts/measure_context_repin.py`, `tests/test_context_repin_helper.py`; Modify `rules/2-platform/agent-meta-conventions.md` (Zeile 84, Absatz "Budget-Re-Pin"). **Interfaces:** Produces `scripts/measure_context_repin.py::format_repin_block(report: Mapping[str, Mapping], pins: Mapping[str, Mapping[str, int]], name: str) -> str` und `main(argv=None) -> int` (`0` = keine Abweichung, `1` = Block gedruckt). Consumes `lib.context_report.measure_artifacts(project_root, active_providers, capabilities)` (`context_report.py:130`), `tests.test_context_budgets._IST_FULL`/`_IST_COMPACT` (`:300`, `:582`), `_make_project` (`tests/test_ac01_render_identity.py`).
- [ ] Step 1: Test (fail): `test_format_repin_block_lists_only_changed_artifacts`: `report={"Claude": {"orchestrator": {"bytes": 80000}}}`, `pins={"Claude": {"orchestrator": 72183}}` -> Ausgabe enthaelt `"Claude": {` und `"orchestrator": 80000` plus die Delta-Zeile `Claude/orchestrator: 72183 -> 80000 (+7817)`; `test_no_delta_returns_empty`; `test_tolerance_constants_untouched`: liest `tests/test_context_budgets.py` als Text und assertet, dass `TOLERANCE_MAX_BYTES = 4096`, `TOLERANCE_MIN_BYTES = 256`, `TOLERANCE_RATIO = 0.02` vorkommen (Schutz gegen Aufweichen, AC3 des Issues).
- [ ] Step 2: `python3 -m pytest tests/test_context_repin_helper.py -q` -> Erwartung: failed (ImportError).
- [ ] Step 3: Implementieren: Helper misst alle `_PROVIDERS` wie die `measured`-Fixture (`test_context_budgets.py:341-354`), vergleicht je Artefakt `bytes > _ceiling(pin)` nur zur Meldung, druckt aber **jede** Abweichung `bytes != pin` als einfuegefertigen Block (Verifikation bleibt menschlich). Rule-Text in `agent-meta-conventions.md:84` um den Aufruf `python3 scripts/measure_context_repin.py` ergaenzen (Entdeckung vor CI). Hinweis: die Skill-Datei `.claude/skills/conventions/SKILL.md` ist in W nicht auffindbar (Glob leer); die Regel-Datei ist der Verweis.
- [ ] Step 4: `python3 -m pytest tests/test_context_repin_helper.py tests/test_context_budgets.py -q` gruen; manueller Lauf `python3 scripts/measure_context_repin.py` auf unveraendertem Stand -> Exit 0 (Erwartung; nicht verifiziert, siehe Nicht verifiziert).
- Akzeptanz: Block fuer synthetische Abweichung exakt wie im Test; Toleranzkonstanten unveraendert.
- Commit: `chore(tests): add context budget re-pin helper (#1115)`

---

## Block C: #1161 Token-Reduktion Rest (Pkt 4 S, Pkt 2 M; Pkt 5 in Phase D)

### Task 7: Pkt 4, Backups im Verzeichnis der Kontextdatei prunen

**Agent:** `tester`, `developer`. **Depends on:** — (kein `context.py`-Eingriff, siehe Reihenfolge). **Files:** Modify `scripts/lib/sync_pipeline.py` (`_managed_dirs_for_prune` `:957`), `tests/test_generated_file_drift.py`. **Interfaces:** Produces: `_managed_dirs_for_prune` liefert zusaetzlich das Elternverzeichnis von `pc["context_file"]` (Schluessel laut `context_report.py:156`), sofern vorhanden; Consumes `prune_sync_backups(target_dir, project_root, log, dry_run, max_age_days, max_per_source)` (`generated_file_drift.py:199`).
- [ ] Step 1: Test (fail) `test_prune_includes_context_file_dir`: `tmp_path` mit `CLAUDE.md` und fuenf `CLAUDE.md.sync-backup-2026110{1..5}-120000`; `provider_config={"Claude": {"context_file": "CLAUDE.md", "agents_dir": ".claude/agents"}}`, `config` mit aktivem Claude; nach `_prune_managed_sync_backups(...)` existieren genau 3 Backups (die neuesten), `CLAUDE.md` unveraendert. Zweiter Test: nicht-Backup-Dateien im Wurzelverzeichnis bleiben unangetastet.
- [ ] Step 2: `python3 -m pytest tests/test_generated_file_drift.py -k context_file_dir -q` -> Erwartung: failed (5 statt 3).
- [ ] Step 3: Implementieren: `specs`-Liste (`sync_pipeline.py:973-983`) um `str(Path(pc["context_file"]).parent)` erweitern, wenn `context_file` gesetzt (Wurzel -> `.`); dedupe laeuft ueber `seen`.
- [ ] Step 4: Schritt-2-Befehl gruen; `python3 -m pytest tests/test_generated_file_drift.py tests/test_managed_index_alignment.py tests/test_cleanup_preview_cli.py -q` gruen.
- Akzeptanz: genau 3 verbleibende Backups je Quelle im Wurzelverzeichnis; `--cleanup-preview` (nutzt `select_prunable_sync_backups`, `sync.py:632`) bleibt konsistent.
- Commit: `fix(sync): prune sync backups next to the context file (#1161)`

### Task 8: Mini-Spec #1161 Pkt 2 + Freigabe-Gate (Spec-Gate; Pkt 5 in Phase D)

**Agent:** `concept-specifier`, Review `concept-reviewer`, Freigabe User. **Depends on:** Entscheidung 29 (D-H2); Pkt 5 nicht hier (Entscheidung 28, Phase D Task 5). **Files:** Create `docs/specs/2026-11-11-context-token-1161-spec.md`. **Interfaces:** Produces Spec mit `Status: APPROVED`.
- [ ] Step 1: Messung vorab (Skript unter `.tmp/`, nicht committen): Tokenproxy von `rules/1-generic/branch-guard.md` (Pkt 3 Restbestand), `name_index`-Anteil in `agents.py:343`, Agent-Directory-Groesse je Provider. Ergebnis in die Spec.
- [ ] Step 2: Spec: Verzeichnis nur ohne eigene Agent-Liste (Entscheidung 29), Capability-Flag-Name und betroffene Provider (O-H1), ac01-/Budget-Re-Pin-Plan fuer Pkt 2, messbare Akzeptanzkriterien (Render-Groesse je Provider vorher/nachher). Pkt 5 (`hook_json_get_many`, Fail-closed, bash 3.2, Spawn-Zahl) steht in der Phase-D-Spec; hier nur verlinken.
- [ ] Step 3: Review + `Status: APPROVED`.
- Akzeptanz: Datei enthaelt die Zeile `Status: APPROVED`; `python3 scripts/sync.py --validate` ohne neuen Fehler. Ohne diese Zeile sind Tasks 9-10 nicht ausfuehrbar.
- Commit: `docs: add spec for context token reduction (#1161)`

### Task 9: `hook_json_get_many` entfaellt in Phase H (Entscheidung 28)

**Owner:** Phase D (#1169). Die Funktion wird dort in D-Task 5 spezifiziert (User-Freigabe vor Implementierung) und in D-Task 7 implementiert (`hooks/1-generic/lib/hook_common.sh`, Tests in `tests/test_hook_common_lib.py`). Phase H baut sie nicht ein zweites Mal. Interface, Fail-closed-Semantik und bash-3.2-Regeln: siehe Phase-D-Spec.
- [ ] Step 1: Vor Task 10 pruefen (`Grep hook_json_get_many` in `hooks/1-generic/lib/hook_common.sh`), dass D-Task 7 gemergt ist.
- Akzeptanz: Funktion vorhanden, Phase-D-Tests gruen. Kein H-Commit in diesem Task.
- Commit: keiner (Abnahmeschritt).

### Task 10: Restaufrufe auf `hook_json_get_many` umstellen (Gate: Phase D gemergt)

**Agent:** `senior-developer`. **Depends on:** Phase D gemergt (D-Task 7). **Files:** Modify `hooks/1-generic/repo-containment-impl.sh` (5 Aufrufe), `hooks/1-generic/dod-push-check.sh` (2 Aufrufe) (Stand W; per `Grep hook_json_get` bestaetigen). Entfaellt fuer einen Hook, falls D-Task 6 (optional) ihn bereits umgestellt hat. `orchestrator-guard-impl.sh` gehoert Phase D. Offen (O-H3): `lifecycle-check.sh`, `sync-on-config-change.sh`. **Interfaces:** Consumes `hook_json_get_many` (Phase D).
- [ ] Step 1: Vorab Basis: `python3 -m pytest tests -k "guard or containment or dod_push" -q` gruen (Ausgangslage notieren; Suite-Namen in W per `Glob tests/test_*guard*.py` bestaetigen).
- [ ] Step 2: Pro Hook Felder in einem Aufruf lesen (`while IFS= read -r -d '' v; do ...; done < <(hook_json_get_many ...)`), Fail-closed-Pfade (`hook_json_usable`, `hook_known_tool_name`) unveraendert.
- [ ] Step 3: Suite aus Step 1 nach jedem Hook gruen; Python-Spawns pro Bash-Call vorher/nachher als Zahl in die PR-Notiz.
- Akzeptanz: Guard-Verhalten identisch (alle bestehenden Guard-Tests gruen); Spawn-Zahl je Hook sinkt auf 1 Parse-Aufruf fuer die Felder.
- Commit (ein Commit, Entscheidung 17): `perf(hooks): reuse single-parse helper in containment and push hooks (#1161)`

(Pkt 2, Agent-Directory: Entscheidung 29 beantwortet, Flag-Name offen (O-H1); Umsetzung als eigene Task erst nach Task 8; Dateien siehe File Structure. Eine Task-Skizze ohne freigegebene Spec waere Raterei, daher bewusst hier nicht ausformuliert; sie entsteht als Task 10b aus der Spec heraus.)

---

## Block D: #779 / #780 Routing-Sprache (M)

### Task 11: Mini-Spec (Spec-Gate) #779 Rest + #780

**Agent:** `concept-specifier`, `concept-reviewer`, User. **Depends on:** Entscheidung 34 (D-H3, D-H5). **Files:** Create `docs/specs/2026-11-11-routing-language-779-780-spec.md`. **Interfaces:** Produces Spec `Status: APPROVED`.
- [ ] Step 1: Ist-Tabelle IT-1..IT-7 und AC1-AC5 mit file:line-Beleg (Abschnitt "Abweichung zur Roadmap" Nr. 7/8 als Ausgangspunkt; Inhalte von `tests/test_routing_overlap.py` und `tests/test_routing_keyword_overlap_check.py` vorher lesen).
- [ ] Step 2: Spec: kanonische-Keyword-Regel (AC1), Pilotrollen fuer DE-Beispiele (AC3), Guard-Test (AC4) inkl. Allowlist (D-H3), Entscheidung `provider-expert` (Entscheidung 34, D-H5: registrieren als `addressability: name_only` mit Grund), Abgrenzung zu #1167 nicht noetig.
- [ ] Step 3: Review + `Status: APPROVED`.
- Akzeptanz: Zeile `Status: APPROVED` vorhanden; Tasks 12-13 sonst nicht ausfuehrbar.
- Commit: `docs: add spec for routing language and keyword hygiene (#779, #780)`

### Task 12: Guard-Test gegen sprachspezifische Keywords (Gate: Task 11)

**Agent:** `tester`, `developer`. **Depends on:** 11. **Files:** Create `tests/test_routing_language_guard.py`; Modify `docs/guides/` (Absatz zur Keyword-Regel; Zieldatei in der Spec festlegen). **Interfaces:** Consumes `lib.roles.load_roles_config(_AGENT_META_ROOT)["roles"]` (Muster `tests/test_routing_tool_definitions.py:47-49`), `scripts.lib.delegation_table._select_examples`.
- [ ] Step 1: Tests (fail): `test_keywords_are_canonical`: kein Keyword ausserhalb der in der Spec eingefrorenen Allowlist enthaelt deutsche Umlaute oder DE-Stoppwoerter (Liste in der Spec); bestehende DE-Keywords bleiben erlaubt (Entscheidung 34, D-H3); `test_examples_language_variants_resolve`: fuer jede Rolle mit dict-`examples` loest `_select_examples(examples, "Deutsch")` und `("English")` jeweils eine nicht-leere Liste; `test_keyword_coverage_unchanged`: Anzahl Rollen mit `routing_patterns.keywords` >= Wert vor dem Task (Zahl aus Spec).
- [ ] Step 2: `python3 -m pytest tests/test_routing_language_guard.py -q` -> Erwartung: mindestens `test_keywords_are_canonical` failed, solange die Allowlist nicht eingefroren ist.
- [ ] Step 3: Allowlist einfrieren (aus Ist-Daten, Stand W), Doku-Absatz schreiben.
- [ ] Step 4: Test gruen; `python3 -m pytest tests/test_routing_tool_definitions.py tests/test_routing_overlap.py -q` gruen.
- Akzeptanz: AC1 (dokumentiert) und AC4 (Guard) erfuellt.
- Commit: `test(routing): guard canonical keywords and example languages`

### Task 13: DE/EN-Beispiele fuer Pilotrollen (Gate: Task 11, 12)

**Agent:** `developer`. **Depends on:** 12. **Files:** Modify `config/role-defaults.yaml` (Pilotrollen laut Spec; Struktur `examples: {Deutsch: [...], English: [...]}`; Eintrag `provider-expert` mit `addressability: name_only` laut Spec, D-H5 / Entscheidung 34), `tests/test_routing_tool_definitions.py` (neuer Test). **Interfaces:** Consumes `get_routing_rules(..., language=...)` (Signatur in `delegation_table.py` vor Umsetzung lesen; `:219`-Test zeigt den Parameter).
- [ ] Step 1: Test (fail) `test_pilot_roles_render_language_specific_examples`: fuer jede Pilotrolle liefert `get_routing_rules` mit `language="Deutsch"` andere Beispiele als mit `"English"`; `keywords` identisch.
- [ ] Step 2: `python3 -m pytest tests/test_routing_tool_definitions.py -k pilot -q` -> failed.
- [ ] Step 3: Daten ergaenzen; `python3 scripts/sync.py --validate`.
- [ ] Step 4: Test gruen; `python3 -m pytest tests/test_routing_tool_definitions.py tests/test_routing_lines_compact.py -q` gruen; ac01/Budget-Tests laufen (Orchestrator-Output wechselt), Re-Pin per Helper aus Task 6 mit Grund im Kommentar.
- Akzeptanz: AC3 (DE-Projekt bekommt DE-Beispiele, EN-Projekt EN, aus derselben Keyword-Quelle); AC5 (keine Coverage-Verluste); D-H5 (`provider-expert` als `name_only` registriert).
- Commit: `feat(routing): add German and English examples for pilot roles`

---

## Block E: #778 und #1014 Design/XL (Gate-only)

### Task 14: #778 Concept (Spec-Gate)

**Agent:** `concept-specifier`, `concept-reviewer`, User. **Depends on:** —. **Files:** Create `docs/concepts/cross-cutting-findings-778.md`. **Interfaces:** Produces je Finding F-1..F-6 eine Disposition (umsetzen/verwerfen/abspalten) mit file:line-Beleg im aktuellen Stand.
- [ ] Step 1: F-1 (Referenzstandard-Feld), F-2 (Boundary zentral; Belege: `requirements.md`/`ideation.md` "Boundary to planner"), F-3 (`config/review-rules/*.yaml` fuer alle Review-Rollen), F-4 (MCP-Bedarf), F-6 (`provider-expert` -> Entscheidung 34, D-H5; `intern-developer` nie echte Arbeit) einzeln gegen den Code pruefen.
- [ ] Step 2: Concept mit Dispositionen; Umsetzungstasks entstehen erst nach `Status: APPROVED` in einem Folgeplan.
- Akzeptanz: Concept enthaelt eine Tabelle F-1..F-6 mit Disposition und Beleg; `Status: APPROVED` durch User. Keine Template-Aenderung in diesem Plan.
- Commit: `docs: add concept for cross-cutting role findings (#778)`

### Task 0: #1014 Concept, dann Spec (XL-Gate)

**Agent:** `concept-specifier`, `concept-reviewer`, User. **Depends on:** Task 14 (gemeinsamer Hintergrund: #1014 setzt die Linie von #778 fort). **Files:** Create `docs/concepts/evidence-discipline-1014.md`, `docs/specs/2026-11-11-evidence-discipline-1014-spec.md`. **Interfaces:** Produces freigegebene Spec; Folgeplan je Sequenzschritt (Issue: Step 1 P5+P7, Step 2 P1, Step 3 P3+P4, Step 4 P2+P6+P8; je ein Folgeplan, nicht Teil dieses Plans; Entscheidung 17 gilt fuer Phase H).
- [ ] Step 1: Concept: Rollenliste je Muster (Issue verweist auf `UEBERGREIFENDE-MUSTER.md`, nicht im Repo, nicht verifiziert), Dedupe-Check gegen expandierten Text (Substitutionsbloecke wie `{{PROMPT_INJECTION_DEFENSE_BLOCK}}`), Abgrenzung zu PR #1013 (gemergt).
- [ ] Step 2: Spec je Sequenzschritt: Dateiliste (`agents/1-generic/<rolle>.md` + `tests/routing-llm-eval/catalog.behavior.yaml`), Version-Bumps, Golden-Fixture-Rebaseline nur fuer eingefrorene Rollen (`tests/fixtures/slimming-golden/`), Akzeptanzkriterien aus dem Issue (u.a. `python3 scripts/gen_promptfoo_config.py --check` frisch; `tests/test_agents_frontmatter.py`, `tests/test_agent_eval_framework.py`, `tests/test_contract_labels.py`, `tests/test_context_compact_mode.py` gruen).
- [ ] Step 3: Review + `Status: APPROVED`; danach separater Folgeplan (nicht Teil dieses Plans).
- Akzeptanz: Concept und Spec vorhanden, Spec-Zeile `Status: APPROVED`. Roadmap-Konsequenz: P1-P8 querschnittlich offen bleibt bis Folgeplaene laufen; #1014 wird hier nicht geschlossen.
- Commit (ein Commit, Entscheidung 17): `docs: add concept and spec for evidence discipline (#1014)`

---

## Block F: #960 (L, Spec zuerst)

### Task 16: Spec `model_range` (Spec-Gate)

**Agent:** `concept-specifier`, `concept-reviewer`, User. **Depends on:** —. **Files:** Create `docs/specs/2026-11-11-model-range-960-spec.md`. **Interfaces:** Produces Spec, Folgeplan danach.
- [ ] Step 1: Ist-Stand pruefen (nichts gebaut laut Roadmap; verifizieren per `Grep model_range`), Betroffene Stellen aus dem Issue (`config/role-defaults.yaml`, `config/project-config.schema.json`, `scripts/lib/roles.py`, `agents/1-generic/orchestrator.md` §4, `scripts/lib/sync_pipeline.py`, `config/tier-presets.yaml`) gegen W lesen und Anker in der Spec belegen.
- [ ] Step 2: Spec: Mapping S/M/L/XL -> Tier-Stufe, Klammerung, `tier_override`-Interaktion, Schema `min <= max`, Opt-in-Rueckwaertskompatibilitaet, Akzeptanzkriterien aus dem Issue.
- [ ] Step 3: Review + `Status: APPROVED`.
- Akzeptanz: Spec mit `Status: APPROVED`; Implementierung erst im Folgeplan.
- Commit: `docs: add spec for tier-range model routing (#960)`

---

## Block G: #1158/#1159 Reste (S, je Punkt direkt)

### Task 18: K-01/K-13 verifizieren und per Test absichern (#1158)

**Agent:** `tester`. **Depends on:** — (nach Phase E/F rebasen, siehe Abhaengigkeiten). **Files:** Create `tests/test_dod_gating_rendered.py`. **Interfaces:** Consumes die Render-Fixture aus `tests/test_ac01_render_identity.py::_make_project`; Preset `rapid-prototyping` (`config/dod-presets.yaml:54-55`, `DOD_REQ_TRACEABILITY=false`).
- [ ] Step 1: Test (zuerst als Messung): rendert ein Projekt mit Preset `rapid-prototyping` und assertet fuer `agents_dir/orchestrator`-Datei, dass `"No feature without REQ-ID"` und `"No code without tests"` nicht vorkommen (K-01); die Zeilen im Template liegen bei `agents/1-generic/orchestrator.md:385-386`. Erwartung: gruen, falls K-01 nur ein veralteter Render war. Rot -> echter Befund, in Spec/Issue melden, Task stoppt.
- [ ] Step 2: K-13: Mit `Grep` nach dem Schalter suchen, der bei `config.py` und `standalone.py` unterschiedliche Defaults hat (kandidat: Pipeline/Spec-Plan-Schalter `spec-plan-*`, siehe `dod.py:281,374`); gefundenen Unterschied als Test festschreiben oder im Issue als nicht reproduzierbar dokumentieren (Kommentar-Text als Datei bereitstellen).
- [ ] Step 3: `python3 -m pytest tests/test_dod_gating_rendered.py -q` und `python3 scripts/sync.py --validate`.
- Akzeptanz: Test gruen (K-01 belegt) und K-13 entweder per Test belegt oder mit Beleg als "nicht reproduzierbar" an das Issue uebergeben (Kommentar durch Phase-A/User, nicht hier).
- Commit: `test(dod): assert rapid-prototyping render has no REQ/test mandates`

### Task 17: K-16, K-17 (Doku), #1159

**Agent:** `documenter`. **Depends on:** —. **Files:** Modify `.meta-config/project.yaml` (Zeile 260ff, Kategorien-Liste), CLAUDE.md-Abschnitt "Eigene Notizen" (Sync ueberschreibt ihn nicht, siehe Kopfkommentar in `CLAUDE.md`). **Interfaces:** keine.
- [ ] Step 1: K-17: Kategorien (`project.yaml:260`, gerendert ueber `templates/context/partials/project-metadata.md:48`) mit den Ueberschriften aus `docs/REQUIREMENTS.md` (Z. 9, 26, 34, 42, 51, 84, 100, 110) abgleichen; im Zweifel `project.yaml` anpassen (Doku-Seite bleibt Quelle der Wahrheit). Reihenfolge der Entscheidung in der PR-Notiz.
- [ ] Step 2: K-16: Ein Satz unter "Eigene Notizen": dieses Meta-Repository hat kein `.claude/3-project/`.
- [ ] Step 3: `python3 scripts/sync.py` und `python3 scripts/sync.py --validate`; Diff der generierten `CLAUDE.md` prueft nur den Kategorienblock.
- Akzeptanz: `Grep` der Kategorienamen aus `project.yaml` findet je einen gleichnamigen `## `-Abschnitt in `docs/REQUIREMENTS.md`; `--validate` ohne neuen Fehler.
- Commit: `docs: align requirement categories and note missing 3-project (#1159)`

### Task 15: K-12 verifizieren und abschliessen

**Agent:** `tester`. **Depends on:** —. **Files:** Modify `tests/test_provider_agnostic_dispatch.py` oder neue `tests/test_mcp_registry_key_unread.py`. **Interfaces:** Consumes `config/project-config.schema.json:1160`.
- [ ] Step 1: Test (gruen erwartet): Schema-Beschreibung von `mcp-registry` enthaelt `"DEPRECATED"`; Quellcode unter `scripts/lib/` liest `config["mcp-registry"]`/`.get("mcp-registry")` nirgends (nur Log-Labels `mcp-registry/...` und `mcp-registry →`).
- [ ] Step 2: `python3 -m pytest tests/test_mcp_registry_key_unread.py -q` -> gruen. Rot -> es gibt einen Leser; dann K-12 als "Doku vs. Code" im Issue belassen.
- Akzeptanz: Test gruen, K-12 mit Evidenz abschliessbar.
- Commit: `test(schema): pin mcp-registry as deprecated and unread (#1159)`

### Task 22: F-PA1 provider-neutrale Namen

**Agent:** `senior-developer`. **Depends on:** Phase C (isolation/sync_pipeline-Aenderungen) gemergt. **Files:** Modify `scripts/lib/isolation.py` (`:725`, `:1156`, `:1751`), `scripts/lib/cli_commands.py` (`:239-245`, `:324-344`), `scripts/lib/sync_pipeline.py` (`:91-95`, `:893`, `:1573`), `tests/test_orchestrator_topology_entrypoint.py`, `tests/test_issue_1020_gate_rollback.py`, `tests/test_opencode_main_chat_entry_point.py`, `tests/test_runtime_gate_wiring.py`, `tests/test_opencode_v2_surface.py`, `tests/test_opencode_runtime_gate.py`. **Interfaces:** Produces `sync_runtime_gate`, `rollback_runtime_gate`, `reconcile_surface_gate` (gleiche Signaturen wie die bisherigen Funktionen, vor dem Rename in `isolation.py` ablesen). Kein Verhaltenswechsel. Klasse S: rein mechanisch.
- [ ] Step 1: Test (fail) `test_isolation_exports_neutral_names`: `hasattr(lib.isolation, "sync_runtime_gate")` usw.; `test_no_opencode_named_gate_functions_in_generic_loop`: `cli_commands.py` und `sync_pipeline.py` enthalten die Zeichenfolgen `opencode_runtime_gate`/`opencode_surface_gate` nicht mehr.
- [ ] Step 2: Befehl `python3 -m pytest tests/test_provider_agnostic_dispatch.py -q` Basis gruen notieren; neue Tests rot.
- [ ] Step 3: Rename in Quelle und Tests; **keine** Alias-Funktionen (Alias wuerde die Namenslast behalten). Kommentar-/Docstring-Verweise `isolation._opencode_runtime_gate_entries` in `consistency/topology.py:97` und `consistency/orchestrator_strict.py:88` nur umbenennen, wenn die Funktion selbst umbenannt wird (nicht Teil dieses Tasks).
- [ ] Step 4: `python3 -m pytest tests/test_opencode_runtime_gate.py tests/test_opencode_v2_surface.py tests/test_issue_1020_gate_rollback.py tests/test_runtime_gate_wiring.py tests/test_provider_agnostic_dispatch.py tests/test_ac01_render_identity.py -q` gruen; volle Suite gruen.
- Akzeptanz: 39 Fundstellen umbenannt, ac01-Hashes unveraendert (kein Render-Effekt).
- Commit: `refactor(isolation): use provider-neutral gate function names`

### Task 23: F-PA2 Provider-Literale als Dict-Keys

**Agent:** `tester`, `developer`. **Depends on:** — (Test-Teil sofort). **Files:** Modify `scripts/lib/external_tools_drift.py` (`:187-189`), `scripts/lib/providers.py` (`:358`), `tests/test_provider_agnostic_dispatch.py`. **Interfaces:** Consumes `lib.providers.load_providers_config`; Default-Provider bleibt `"Claude"` (`providers.py:563`, `rules.py:583`, `setup.py:235`).
- [ ] Step 1: Tests (fail) in `tests/test_provider_agnostic_dispatch.py` (Muster `test_no_provider_literal_usage_in_lib` `:363`): `test_external_tools_drift_defaults_are_config_driven`: Standardpfade fuer `hooks_dir`/`rules_dir`/`commands_dir` werden aus `config/ai-providers.yaml` gelesen, nicht aus Literalen; `test_default_provider_is_consistent`: alle Default-Stellen (`providers.py:563`, `rules.py:583`, `setup.py:235`) liefern denselben Wert wie ein gemeinsamer Zugriff (Konstante oder Config-Key `default-provider`).
- [ ] Step 2: `python3 -m pytest tests/test_provider_agnostic_dispatch.py -q` -> neue Tests failed.
- [ ] Step 3: Implementieren: Literal-Keys durch Config-Lookup ersetzen. Falls der Lookup die Funktionssignatur aendert, in der Task-Notiz festhalten.
- [ ] Step 4: Test gruen, `python3 -m pytest tests/test_external_tools_drift.py -q` (falls vorhanden; Existenz nicht verifiziert) gruen, `python3 scripts/sync.py --validate`.
- Akzeptanz: Provider-agnostischer Dispatch-Test deckt beide Stellen ab.
- Commit: `refactor(providers): drop provider literals from drift defaults`

### Task 24: F-OC2 verifizieren

**Agent:** `tester`. **Depends on:** — . **Files:** Modify `tests/test_provider_agnostic_dispatch.py` oder passende Opencode-Schema-Testdatei. **Interfaces:** Consumes die Opencode-Allow-Liste in `config/ai-providers.yaml` (Roadmap-Anker `~381-394`; veraltet moeglich, per `Grep max_tokens` neu lokalisieren) und die Doku-Liste (`steps, top_p, disable, prompt`).
- [ ] Step 1: Allow-Liste und Doku-Liste lesen; Test `test_opencode_allow_list_matches_documented_keys` schreiben (Doku-Liste aus der Zieldatei geparst).
- [ ] Step 2: Test laufen lassen. Gruen: Doku stimmt, F-OC2 mit Evidenz abschliessbar. Rot: Doku an Allow-Liste angleichen (Doku-Zeile aendern, nicht die Liste).
- Akzeptanz: Test gruen, Listen identisch.
- Commit: `docs(opencode): align documented allow-list with schema (#1159)`

---

## Block H: #1167 REQ-ID-Format (M)

### Task 19: Spec (Spec-Gate)

**Agent:** `concept-specifier`, `concept-reviewer`, User. **Depends on:** Entscheidung 34 (D-H4, Format `REQ-<AREA>-<NN>`). **Files:** Create `docs/specs/2026-11-11-req-id-format-1167-spec.md`. **Interfaces:** Produces Spec mit Regex-Konstante und Liste aller zu aendernden Stellen (Abschnitt "Abweichung zur Roadmap" Nr. 13 als Ausgangspunkt, Belege neu lesen).
- [ ] Step 1: Alle REQ-Stellen per `Grep REQ-ID|REQ-xxx` in `agents/1-generic/`, `config/role-defaults.yaml`, `config/conventions-presets.yaml`, `docs/REQUIREMENTS.md:4` inventarisieren (107 Treffer in 39 Dateien in `agents/1-generic`, Stand W).
- [ ] Step 2: Spec: ein Format (D-H4), eine Scope-Definition, Gating auf `DOD_REQ_TRACEABILITY`, Validator-Verhalten (still bei aus, ERROR bei an und fehlerhaft), Abgrenzung zu #1158 K-01 (Task 18) und #339.
- [ ] Step 3: Review + `Status: APPROVED`.
- Akzeptanz: `Status: APPROVED`; Tasks 20-21 sonst nicht ausfuehrbar.
- Commit: `docs: add spec for unified REQ-ID format (#1167)`

### Task 20: Validator `--validate` (Gate: Task 19)

**Agent:** `tester`, `developer`. **Depends on:** 19. **Files:** Create `scripts/lib/consistency/req_format.py`, `tests/test_req_id_format.py`; Modify die Stelle, an der die vorhandenen Consistency-Checks registriert werden (in `scripts/lib/consistency/` per `Read` des Pakets bzw. `Grep spec_plan` ermitteln; Registrierung nicht verifiziert). **Interfaces:** Produces `check_req_ids(config: dict, paths: Sequence[Path]) -> List[str]` (Fehlermeldungen); leer, wenn `req-traceability` aus.
- [ ] Step 1: Tests (fail): `test_malformed_req_id_fails_when_traceability_on`; `test_malformed_req_id_ignored_when_off`; `test_valid_ids_pass_both_states`; Testdaten: tmp-`REQUIREMENTS.md` mit `REQ-CMD-01` (gueltig) und `REQ-1` (ungueltig) gemaess D-H4 (`REQ-<AREA>-<NN>`, Ziffernzahl O-H2).
- [ ] Step 2: `python3 -m pytest tests/test_req_id_format.py -q` -> failed.
- [ ] Step 3: Implementieren, registrieren; Preset-Zustand ueber `DOD_REQ_TRACEABILITY`/`dod.py` lesen (keine zweite Quelle).
- [ ] Step 4: Tests gruen; `python3 scripts/sync.py --validate` meldet im Repo (Preset `rapid-prototyping`) nichts Neues.
- Akzeptanz: beide Preset-Zustaende getestet (AC4 des Issues).
- Commit: `feat(validate): check REQ-ID format when traceability is on (#1167)`

### Task 21: Template-/Preset-Gating (Gate: Task 19)

**Agent:** `developer`. **Depends on:** 19, 20 (Format-Konstante). **Files:** Modify `agents/1-generic/validator.md` (Z. 38-39, 53 ungated), `agents/1-generic/bug-feature-analyzer.md` (Z. 42, 84, 134), `agents/1-generic/requirements.md`, `agents/1-generic/se-requirements.md`, `agents/1-generic/se-developer.md`, `agents/1-generic/api-specialist.md`, `config/conventions-presets.yaml`, `config/role-defaults.yaml` (Zeilen laut Spec); je Agent-Datei `version:` minor erhoehen. **Interfaces:** Consumes `{{#if DOD_REQ_TRACEABILITY}}`.
- [ ] Step 1: Test (fail) in `tests/test_req_id_format.py`: Rendering mit Preset `rapid-prototyping` enthaelt in den betroffenen Agenten keine REQ-Mandate (Grep auf `REQ-ID`/`REQ-xxx` im gerenderten Text); mit Preset mit Traceability an enthaelt es genau das kanonische Format.
- [ ] Step 2: Test laeuft rot auf `validator.md`/`bug-feature-analyzer.md`.
- [ ] Step 3: Bloecke gaten, Format vereinheitlichen; `python3 scripts/sync.py --validate`.
- [ ] Step 4: Test gruen; `python3 -m pytest tests/test_agents_frontmatter.py tests/test_ac01_render_identity.py tests/test_context_budgets.py -q`; Re-Pin per Helper (Task 6) mit Grund.
- Akzeptanz: Gating-Grep im Rendering mit `rapid-prototyping` leer.
- Commit: `fix(templates): gate REQ-ID wording on DOD_REQ_TRACEABILITY (#1167)`

---

## Frische-Check-Referenzen

- #969, #977, #1161, #1115, #1014, #778, #779, #780, #960, #1167, #1158, #1159, #1086i, #1013, #1081, #1085c, #1182, #1183, #1208, #1210, #1217, #1218, #1169, #1181, #1186, #1187, #1188, #1141, #339, #885
- `docs/superpowers/plans/2026-11-10-backlog-roadmap.md`
- `docs/superpowers/plans/2026-11-11-phase-c-1086i-context-split.md`
- `docs/superpowers/plans/2026-11-11-phase-d-guards-hooks.md` (Owner `hook_json_get_many`, Entscheidung 28)
- `config/provider-capabilities.yaml` (Capability-Flag, O-H1; nicht gelesen)
- origin/main `9aa0e0c0` (PR #1218): Rebase-Pruefung aller Anker
- `docs/specs/2026-10-11-context-profiles-spec.md`
- `scripts/lib/eval_gate.py`, `scripts/run_role_routing_eval.py`, `scripts/lib/context_profile_gate.py`
- `tests/test_eval_gate.py`, `tests/test_eval_baseline_schema.py`, `tests/test_context_profile_gate.py`
- `scripts/lib/context_report.py`, `tests/test_context_budgets.py`, `tests/test_ac01_render_identity.py`
- `scripts/lib/context.py`, `scripts/lib/sync_pipeline.py`, `scripts/lib/generated_file_drift.py`, `scripts/sync.py`
- `scripts/lib/agents.py`, `scripts/lib/delegation_table.py`, `scripts/lib/isolation.py`, `scripts/lib/cli_commands.py`
- `scripts/lib/rules.py`, `scripts/lib/providers.py`, `scripts/lib/external_tools_drift.py`, `scripts/lib/setup.py`, `scripts/lib/standalone.py`, `scripts/lib/config.py`, `scripts/lib/dod.py`, `scripts/lib/mcp.py`, `scripts/lib/mcp_provider_config.py`
- `hooks/1-generic/lib/hook_common.sh`, `hooks/1-generic/orchestrator-guard-impl.sh`, `hooks/1-generic/repo-containment-impl.sh`, `hooks/1-generic/dod-push-check.sh`, `hooks/1-generic/lifecycle-check.sh`, `hooks/1-generic/sync-on-config-change.sh`
- `tests/test_hook_common_lib.py`, `tests/test_generated_file_drift.py`, `tests/test_managed_index_alignment.py`, `tests/test_cleanup_preview_cli.py`, `tests/test_routing_tool_definitions.py`, `tests/test_routing_overlap.py`, `tests/test_routing_keyword_overlap_check.py`, `tests/test_provider_agnostic_dispatch.py`, `tests/test_opencode_runtime_gate.py`, `tests/test_opencode_v2_surface.py`, `tests/test_issue_1020_gate_rollback.py`, `tests/test_runtime_gate_wiring.py`, `tests/test_orchestrator_topology_entrypoint.py`, `tests/test_opencode_main_chat_entry_point.py`
- `config/role-defaults.yaml`, `config/project-config.schema.json`, `config/dod-presets.yaml`, `config/conventions-presets.yaml`, `config/ai-providers.yaml`, `config/pricing-overlay.yaml`
- `agents/1-generic/orchestrator.md`, `agents/1-generic/validator.md`, `agents/1-generic/bug-feature-analyzer.md`, `agents/1-generic/provider-expert.md`, `agents/1-generic/principal-developer.md`, `agents/1-generic/senior-developer.md`
- `templates/context/agents-managed.md`, `rules/1-generic/branch-guard.md`, `rules/2-platform/agent-meta-conventions.md`, `docs/REQUIREMENTS.md`, `.meta-config/project.yaml`, `docs/concepts/branch-guard-known-limits.md`
- Neu (geplant): `scripts/measure_context_repin.py`, `tests/test_context_repin_helper.py`, `tests/test_routing_language_guard.py`, `tests/test_dod_gating_rendered.py`, `tests/test_req_id_format.py`, `tests/test_mcp_registry_key_unread.py`, `scripts/lib/consistency/req_format.py`, `docs/specs/2026-11-11-context-token-1161-spec.md`, `docs/specs/2026-11-11-evidence-discipline-1014-spec.md`, `docs/specs/2026-11-11-routing-language-779-780-spec.md`, `docs/specs/2026-11-11-model-range-960-spec.md`, `docs/specs/2026-11-11-req-id-format-1167-spec.md`, `docs/concepts/evidence-discipline-1014.md`, `docs/concepts/cross-cutting-findings-778.md`
- Symbole: `evaluate_gate`, `mcnemar_exact`, `estimate_cost`, `run_with_approval`, `compute_metrics`, `compute_case_outcomes`, `build_baseline`, `validate_baseline`, `_as_candidate`, `measure_artifacts`, `_IST_FULL`, `_IST_COMPACT`, `format_repin_block`, `_managed_dirs_for_prune`, `prune_sync_backups`, `_backup_context_file`, `hook_json_get`, `hook_json_get_many`, `_select_examples`, `get_routing_rules`, `_sync_opencode_runtime_gate`, `rollback_opencode_runtime_gate`, `reconcile_opencode_surface_gate`, `check_req_ids`

## Nicht verifiziert

- Nichts wurde ausgefuehrt (keine Tests, kein `--validate`, kein Render). Alle "gruen erwartet"/"rot erwartet"-Angaben sind Annahmen aus dem gelesenen Code.
- Es gab kein Bash-Werkzeug: Zeilenlaengen, Dateigroessen und Zaehlungen stammen aus `Read`/`Grep`; `Grep` lief ueber das Verzeichnis, einzelne Zaehlungen (z.B. 28 `hook_json_get`-Aufrufe) sind Trefferzahlen pro Datei.
- Gerenderte Dateien (`.claude/agents/`, `AGENTS.md`) liegen in W nicht im Repo; K-01 gegen gerenderten Output, `name_index`-Duplikate (#1161 Pkt 1) und Token-Zahlen des Issues nicht nachgemessen.
- Inhalt von `tests/test_routing_overlap.py` und `tests/test_routing_keyword_overlap_check.py` nicht gelesen (IT-3/IT-6/IT-7-Status nur aus Dateiexistenz).
- `config/provider-capabilities.yaml`, `config/review-rules/`, `config/tier-presets.yaml`, `scripts/lib/roles.py`: nicht gelesen. Welcher Capability-Schluessel D-H2 traegt, ist offen.
- Registrierungsstelle der Consistency-Checks (Task 20) nicht ermittelt; `scripts/check_plan_refs.py` existiert nicht in W.
- `.claude/skills/conventions/SKILL.md` ist in W nicht auffindbar; Task 6 nutzt stattdessen `rules/2-platform/agent-meta-conventions.md:84`.
- Flag-Namen von `run_role_routing_eval.py` (Task 5) nur teilweise gelesen (`--estimate-only`, `--approval`, `--repeat`, `--price-date`, `--price-source`, `--out-dir`); Rest vor Ausfuehrung in `build_parser` (`:830`) pruefen.
- `UEBERGREIFENDE-MUSTER.md` (#1014) nicht im Repo; 79-Rollen-Review-Grundlage nicht pruefbar.
- #1014, #960: Roadmap-Verdikt (nichts gebaut) fuer #960 nur durch fehlende Task-Evidenz, nicht per `Grep model_range` bestaetigt.
- `tests/test_external_tools_drift.py` (Task 23 Step 4) Existenz nicht geprueft.
- Task 10: Suite-Namen fuer Guard-Tests nicht aufgelistet.
- Rebase auf origin/main `9aa0e0c0` (PR #1218) nicht durchgefuehrt; alle file:line-Anker stammen aus `a3d65da4` und sind nach dem Rebase neu zu pruefen.
- Phase-D-Plan nur per Grep auf `#1169`/`hook_json_get` gelesen; D-Task-Nummern 5-7 und 6 (optional) nicht vollstaendig geprueft.
- `config/provider-capabilities.yaml` nicht gelesen (O-H1).

## Self-Review

- Kein TBD/TODO/Platzhalter im ausfuehrbaren Teil. Bewusst nicht ausformuliert: #1161 Pkt 2 (Task 10b, nach Spec), Folgepläne zu #1014, #778, #960 (erst nach `Status: APPROVED`).
- Abdeckung je Issue genau einmal: #969 -> Tasks 1-5; #1115 -> 6; #1161 -> 7 (Pkt 4), 8 + 10 (Pkt 2; Pkt 5 in Phase D Task 5-7, H-Restmigration Task 10; Pkt 1 gebaut, Pkt 3 Restmessung in Task 8); #1014 -> Task 0; #778 -> 14; #779/#780 -> 11-13; #960 -> 16; #1167 -> 19-21; #1158-Rest -> 18; #1159-Rest -> 15 (K-12), 17 (K-16, K-17), 22 (F-PA1), 23 (F-PA2), 24 (F-OC2); #977 nur Querverweis (Phase A).
- Spec-Gates: Task 0, 8, 11, 14, 16, 19 (sechs). #969 nutzt die bestehende APPROVED Spec.
- Signaturen aus W belegt: `evaluate_gate` (`eval_gate.py:331`), `run_with_approval` (`:245`), `estimate_cost` (`:124`), `compute_metrics` (`run_role_routing_eval.py:186`), `build_baseline` (`:287`), `measure_artifacts` (`context_report.py:130`), `prune_sync_backups` (`generated_file_drift.py:199`), `hook_json_get` (`hook_common.sh:63`), `_select_examples` (`delegation_table.py:229`). Neue Signaturen sind als "Produces" markiert.
- Plan-Template: Task-Nummern nicht fortlaufend sortiert (0, 14 nach Block-Logik); `pipeline_stages` im Frontmatter zeigt auf Schritt 2 (Implementierung nach Gate).
- Entscheidungen 17-34 eingearbeitet: 17 (ein Phase-PR, ein Commit je Task; Task 0 und 10 auf je einen Commit), 18/19 (Reihenfolge), 28 (Task 9 entfaellt, Owner Phase D; Task 10 Restmigration), 29 (Task 8 Pkt 2), 34 (D-H3 Task 12, D-H4 Tasks 19-21, D-H5 Task 13). 25: keine Trailer-Vorgabe in diesem Plan.
- Task-Zaehlung: nummeriert 0-24 (25), davon aktiv 24; Task 9 entfaellt. Gate-Tasks: 0, 8, 11, 14, 16, 19 (sechs) plus Phase-D-Abnahme vor Task 10.
- Offene Punkte: O-H1 bis O-H5 unter "Offene Entscheidungen (neu, ungeklaert)"; nichts davon geraten.
