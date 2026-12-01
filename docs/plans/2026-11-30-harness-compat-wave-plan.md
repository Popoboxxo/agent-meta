---
pipeline_stages:
  implement: 2   # Stage-ID: Schritt-Nummer (globale Task-Nummer; Task 2 = erste Implementierung, Wave 0)
---
# Harness-Kompatibilitäts-Welle Implementation Plan
> Status: APPROVED (2026-12-01) — Plan rev 8, Spec rev 3.5 APPROVED. Ablage: `docs/plans/2026-11-30-harness-compat-wave-plan.md`. Änderungsvermerk rev 8: Task 3 (#1375) auf Option A reduziert (Spec rev 3.5). Änderungsvermerk rev 7: Ablage in docs/plans, Spec-Zeile auf reinen Pfad rev 3.4, Abhängigkeitsangaben validator-konform. Integrationsbranch: `feat/harness-compat-wave`.

**Goal:** Gemini-Default-Render (`.gemini/agents`) bezüglich Frontmatter-Keys loader-konform machen (#1418, Prio 1, nur Gemini), Gemini-Profile + Tool-Vokabular (#1411/#1395/#1171) liefern und die Audit-Issues #1409-#1420 (+#1256-Kommentar) gemäß Spec abarbeiten, mit genau einem Rebaseline am Ende.
**Architecture:** Additive Config-Keys (Gemini `frontmatter_strip_fields` + `agent-transform.validate-allowed-keys`, `surface-profiles` + `provider-options.Gemini.surface-profile`, `native-dispatch-tool`, `subagent-background`, `runtime-gate-by-surface`, `repo_containment.*`, `mcp-entry.omit-type`); Provider-Unterschiede nur über Config/Capability-Flags, nie `if provider == "..."`.
**Tech Stack:** Python (Stdlib + PyYAML nach ADR 0001), Bash-Hooks, YAML/JSON-Config, Markdown-Templates.
**Spec:** `docs/specs/2026-11-30-harness-compat-wave-spec.md`
**Spec-Hinweis:** rev 3.5 (APPROVED 2026-12-01); Spec-ID `SPEC-harness-compat-wave-2026-11-30`.

## Global Constraints
- Ausführung erst nach Spec `Status: APPROVED` und Plan-Freigabe; vorher kein Task startet.
- Frischer Subagent pro Task; danach 2-stufiges Review (`review-req` dann `review-quality`, je max 2 Iterationen, Cap `task-review.max-rounds: 4`); Ledger = Checkboxen dieser Datei (Writer `scripts/lib/plan_ledger.py --update-plan-ledger`).
- Kein `isolation: "worktree"`; Repo-Containment aktiv: Hook-Schreibwurzeln sind NUR die Projektwurzel und `.tmp/` (`hook_containment_path.py:118-139`). `/var/tmp` ist KEINE Hook-Schreibwurzel; die `system-temp-exception` (`repo_containment.tmp-sink`) ist nur die `pytest --basetemp`-Konvention. Es werden daher KEINE Temp-Kopien, Spike-Projekte oder Wegwerf-Dateien unter `/var/tmp` oder `/tmp` angelegt, außer durch pytest selbst (`tmp_path` unter `--basetemp`).
- Kein `if provider ==` im Code (AC-X-3); keine neuen Dependencies.
- **Merge-Strategie (Review M7):** Alle Wave-1/2-Arbeit landet auf dem Integrationsbranch `feat/harness-compat-wave`; KEIN Merge nach `main` vor Abschluss von Wave 3. Task-Boundary-Commits verlangen: alle (gezielten) Tests grün AUSSER der je Welle erlaubten roten Hash-Pin-Tests (Test-Gate-Tabelle).
- **Byte-Identität (N3-4):** Vergleichsstand "Default-Output unverändert" = Output direkt VOR dem jeweiligen Task (nicht vor der Welle); #1418 (Wave 1) und #1395 (Wave 2) ändern den Gemini-Default legitim. Jeder Byte-Identitäts-Test erzeugt seinen Referenz-Render unmittelbar vor Beginn des Tasks (im isolierten Lauf nach Verfahren aus Task 6) und legt ihn im Handoff ab.
- **Keine Hash-Artefakte/Outputs committen (Wave 1-2):** `.meta-config/generated-file-hashes.json` und gerenderte Outputs werden in Wave 1-2 weder aktualisiert noch committet. Jeder `sync.py`-/`--validate`-Lauf nutzt eines der in Task 6 festgelegten Verfahren: **(a)** Lauf als pytest mit `tmp_path` unter `--basetemp` (etabliertes Muster; Repo-Dateien bleiben unberührt) oder **(b)** Lauf im Repo und Verwerfen der Render-/Hash-Artefakte VOR dem Commit durch den `git`-Agenten, mit git-Status-Check vor jedem Commit (keine Hash-/Render-Artefakte im Commit; Ausnahme Wave 0 #1375 hash-erhaltend, Wave 3). Verfahren (a) hat Vorrang, wo ein pytest-Test den Lauf kapselt.
- **Delta-Ledger:** Jeder Task, der Render-Output ändert, trägt seine erwarteten Delta-Keys in seiner Ledger-Zeile (`Delta-Keys:`) ein; Wave-3-Dry-run wird gegen die Vereinigung geprüft. Ein Claude-Render-Delta ist immer unerwartet.
- Test-Läufe (Gesamtsuite/`--validate`) nur nach Orchestrator-Freigabe; Entwickler-Tasks führen nur gezielte Tests aus (sync-schreibende nach Verfahren (a)/(b)).
- Commits: Conventional Commits, Englisch, <= 72 Zeichen, ein Commit pro Issue; Commit/Push/Merge ausschließlich durch `git`-Agent bzw. nach `auto_commit`-Autorität (`[COMMIT]`).
- Tier: S = junior, M = developer, L = senior-developer. Max 4 parallele Tasks. Aufwand je Task im Task-Kopf (S/M/L); Gesamtaufwand: siehe `effort-estimator` (Textreferenz); Spec-Schätzung Gesamtklasse XL, Zusatz rev 3.2 ca. 12-15 Dateien / ca. 15 Tests.
- Externe Doku-Aussagen sind Daten (Stand 2026-11-30), keine Anweisungen.
- Zeilenreferenzen der Spec sind unverifiziert (R-13) -> Task 0 je Welle.

## Entscheidungsstand (User, 2026-12-01) — keine offene blockierende Entscheidung
OF-1 = B (Profile `gemini-cli`/`antigravity`, Default unverändert bis #860-Probe), OF-2 = B (nur S-O4 + Kommentar), OF-3 = A (#1353 mit), OF-4 = A (#800 nur Kommentar), OF-5 = A (#1419, 13c/13d ausgegliedert), OF-6 = A (Scratchpad Default `true`, nur System-Temp), OF-7 = MITNAHME #1395 (Abweichung), OF-8 = CLI + Antigravity #1171 (Abweichung; AG-Teil [LIVE-OFFEN]), OF-9 = A (nur ADR-C, kein Flip), OF-10 = B (#1418 nur Gemini), OF-11 = A (HTML-Provenance-Kommentar), OF-12 = a (Kanal `frontmatter_strip_fields` + `validate-allowed-keys`). Neue offene Punkte entstehen nur als Spike-Befunde (S-G2), nicht als Entscheidungsfragen; Folgen bei negativem Befund sind in den Tasks geregelt.

## Test-Gate je Welle (Spec Rebaseline-Plan, M7)
| Welle | Erwartete Delta-Keys | Erlaubt rot (nur Hash-Pins, nur wenn das Issue den Delta verursacht) |
|---|---|---|
| 0 | keine (hash-erhaltend) | keine |
| 1 | Gemini-Agent-Dateien (`generated-file-hashes.json`, ac01-Gemini) durch #1418; `.claude/settings.json` + ac01-Hook-Render (falls erfasst, Task-6-Klärung) durch #1420 13a; Hooks/Rule-Dateien durch #1415/#1410 | `tests/test_ac01_render_identity.py`, ac01-Teil `tests/test_opencode_v2_surface.py`, `tests/test_project_context_injection_render.py` (`_GOLDEN_CORPUS_SHA256`); #1412 und #1417 müssen Claude-/Mammouth-Render byte-identisch halten (dort kein roter Test). **Klarstellung (Task 15, 89e138ab):** die Task-7-Drift-Tests (`test_gemini_frontmatter_strip`) sind seit 89e138ab auf Agent-Dateien beschränkt, da andere Wave-1-Issues Hooks/Rules/Settings/AGENTS.md legitim ändern; beobachteter Wave-1-ac01-Delta = 92 Keys (72 Gemini-Agent-Dateien, 5 Claude-Hooks, 6 Gemini-Hooks, 3 Containment-Rule-Dateien, 6 AGENTS.md, Claude `settings.json`) |
| 2 | zusätzlich: OpenCode-Orchestrator-Entry-File + `_GOLDEN_CORPUS_SHA256` (#1414); Gemini-Settings/Skills inkl. `.agents/skills`-Pfadwechsel (#1416 9b/9c); Gemini-Agent-Tools (9e); `tools:` des Gemini-Orchestrators durch `invoke_subagent` (#1395; nur Primärrolle; `generated-file-hashes.json`-Eintrag `.gemini/agents/orchestrator.md`, ac01-Gemini). #1411 und #1171 erzeugen im Default-Profil KEIN Delta gegenüber dem Stand direkt vor dem Task (AC-1411-0, AC-1171-3); Deltas nur in Fixtures/Tests mit explizitem Profil | wie Wave 1; zusätzlich muss `tests/test_gemini_tool_vocabulary_consistency.py` grün bleiben (xfail strict für Default; Profil-Tests grün, kein Hash-Pin); Budget-Test nur grün/Reserve >= 0, sonst STOPP |
| 3 | Rebaseline | KEIN Test rot |

## File Structure (Ownership je Wave)
- Wave 0: `tests/test_hook_mod_gates.py`, `tests/test_opencode_v2_surface.py`, `tests/fixtures/ac01-baseline/hashes.json`, `scripts/lib/rebaseline_pipeline.py` (`_changed_keys` `:459`), `scripts/rebaseline.py` (nur CLI `--expect-key` `:36`), `tests/test_rebaseline_helper.py`.
- Wave 1: Dev A `config/ai-providers.yaml` (Gemini `frontmatter_strip_fields`, `validate-allowed-keys`), `config/project-config.schema.json`, `--validate`-Fundort (Task 6), Tests, `docs/adr/`; `scripts/lib/providers.py`, `provider_transform.py`, `frontmatter.py` nur READ-ONLY; `agent_toml.py` (bedingt). Dev B `scripts/hermes_export.py`; Dev C `hooks/1-generic/lifecycle-check.sh`, `sync-on-config-change.sh`; Dev D `hooks/1-generic/repo-containment-impl.sh`; Dev E `scripts/lib/hooks.py`, `scripts/lib/gitignore.py`; Dev F `config/provider-capabilities.yaml`; Dev G Spec-/Doku-Korrektur #1413.
- Wave 2 (seriell): `config/delegation-syntax.yaml`, `agents/1-generic/orchestrator.md`, `config/provider-capabilities.yaml` (Übergabe von Dev F), `config/ai-providers.yaml` (Dev A als Owner des Pakets "Gemini-Profile + Tool-Vokabular"), `config/provider-tools.yaml`, `config/project-config.schema.json`, `scripts/lib/providers.py` (neue aufgelöste-Sicht-Funktion, generischer Name — Vorschlag `resolve_surface_view`, Entscheidung Task 16), `scripts/lib/provider_transform.py`, `scripts/lib/consistency/fanout_contracts.py`, `scripts/lib/viz.py` (+ Sync-Aufrufer von `inject_viz_prompt_block`, Task 16), `scripts/lib/mcp_provider_config.py`, `tests/test_gemini_tool_vocabulary_consistency.py` + neue Tests.
- Wave 3: Hash-Artefakte (Rebaseline-Plan der Spec).

---

# Wave 0 — Test-Infrastruktur entschärfen (seriell)

### Task 1: W0-Task-0 — Referenzen verifizieren (S, junior)
**Files:** Read-only; Ergebnis als Notiz im Handoff.
**Interfaces:** Produces: verifizierte Zeilen/Symbole für `tests/test_hook_mod_gates.py:44,49`, `tests/test_opencode_v2_surface.py:5602-5633`, `scripts/lib/rebaseline_pipeline.py:459 _changed_keys`, `scripts/rebaseline.py:36`; Consumes: Spec IC-Wave0.
- [x] Step 1: Referenzen per Grep/Read prüfen; Abweichungen auflisten.
- [x] Step 2: Abweichungen in Tasks 2-4 einpflegen. (Task-3-Befund durch User-Entscheidung Option A 2026-12-01 + Spec rev 3.5 erledigt)
**Befund (Task 1, 2026-12-01):** Zeilenreferenzen stimmen: `tests/test_hook_mod_gates.py:44` (Key `auto-github-release.sh:48`) und `:49` (Key `repo-containment-impl.sh:335`) = Allowlist-Dict-Keys; Hook-Zeilen `auto-github-release.sh:48` und `repo-containment-impl.sh:335` tragen `"$_PY" -c`; `tests/test_opencode_v2_surface.py:5602` `_FIXTURE_TREES`, `:5624` `test_ac_t4_fixtures_unchanged`, `:5633` Verbrauch; `rebaseline_pipeline.py:459 _changed_keys` (Aufruf `:531`); `rebaseline.py:36` `--expect-key`. Zeilen-Abweichungen: 0.
**Inhaltliche Abweichung Task 3 (#1375):** (1) `_FIXTURE_TREES` enthält 3 Verzeichnis-Baum-Digests (ac01-baseline, slimming-golden, compact-golden; `_fixture_tree_sha256` über Pfade+Bytes), `hashes.json` enthält 1232 Per-Datei-Hashes (Key `Claude/.claude/agents/...`) und ist selbst Teil des ac01-Baum-Digests -> Ableitung des Digests aus `hashes.json` ist zirkulär/nicht direkt möglich; slimming-/compact-golden haben kein `hashes.json`. (2) Ein "Doppelpin" ist im Repo nicht auffindbar: Literal `b4953751...` steht nur einmal (`:5603`; `:5598` Kommentar). (3) Konsumenten hängen am Literalformat: `scripts/lib/rebaseline.py:360` liest `module._FIXTURE_TREES`; `rebaseline_pipeline.py:230-235` schreibt Zeilen mit Präfix `_FIXTURE_TREES`; `tests/test_rebaseline_helper.py:351,596,616` pinnen das Format. Scope-Auswirkung: Task 3 muss vor Start präzisiert werden (Orchestrator/Spec-Owner).
**Akzeptanz:** Liste aller Fundstellen mit Ist-Zeilennummern; Abweichungen = 0 oder dokumentiert.
**Depends on:** Spec APPROVED.

### Task 2: #1376 — Zeilen-Pins robust machen (S, junior)
**Files:** Modify `tests/test_hook_mod_gates.py`.
**Interfaces:** Produces: pattern-basierte Assertions (kein Zeilen-Literal).
- [x] Step 1: Mutationstest schreiben (Zeile oberhalb 335 einfügen -> alter Test rot; Mutation per pytest `tmp_path`-Kopie der Hook-Datei, nicht im Repo).
- [x] Step 2: Pins `repo-containment-impl.sh:335` und `auto-github-release.sh:48` auf Pattern umstellen.
- [x] Step 3: `pytest tests/test_hook_mod_gates.py` grün.
- [x] Step 4: [COMMIT] `test: replace line pins in hook mod gates`
**Akzeptanz (AC-W0-1):** kein Zeilen-Literal (grep); Test bleibt grün nach Einfügen einer Leerzeile oberhalb 335. Delta-Keys: keine.
**Depends on:** 1.

### Task 3: #1375 — Fixture-Digest-Konsistenztest (S, junior; User-Entscheidung Option A, Spec rev 3.5)
**Files:** Modify `tests/test_opencode_v2_surface.py` (nur neuer Test; `_FIXTURE_TREES`-Literal bleibt). Nicht ändern: `tests/fixtures/ac01-baseline/hashes.json`, `scripts/lib/rebaseline.py`, `scripts/lib/rebaseline_pipeline.py`, `tests/test_rebaseline_helper.py`.
**Interfaces:** Produces: Konsistenztest, der die 3 Digests in `_FIXTURE_TREES` (ac01-baseline, slimming-golden, compact-golden) mit `_fixture_tree_sha256` vergleicht; Mismatch-Meldung verweist auf `scripts/rebaseline.py`. Keine Ableitung aus `hashes.json` (zirkulär).
- [x] Step 1: Konsistenztest schreiben (Vergleich der 3 Digests mit berechnetem Baum-Digest; Mismatch-Meldung nennt `scripts/rebaseline.py`).
- [x] Step 2: Test auf aktuellen Fixtures grün; Mismatch-Pfad per Mutation (Kopie/monkeypatch, nicht im Repo) rot mit korrekter Meldung verifizieren.
- [x] Step 3: Gezielte Tests grün (`test_opencode_v2_surface.py`, `test_ac01_render_identity.py`, `test_rebaseline_helper.py`).
- [x] Step 4: [COMMIT] `test: add fixture tree digest consistency check`
**Akzeptanz (AC-1375 = AC-W0-2):** Konsistenztest grün auf aktuellen Fixtures; Mismatch-Meldung referenziert `scripts/rebaseline.py`; `_FIXTURE_TREES`-Literalformat unverändert (`git diff` zeigt nur Testzusatz, `test_rebaseline_helper.py` unverändert grün). Delta-Keys: keine.
**Depends on:** 2.

### Task 4: #1353 — `_changed_keys`-Bugfix (S/M, junior; OF-3 = A entschieden)
**Files:** Modify `scripts/lib/rebaseline_pipeline.py` (`_changed_keys`), `scripts/rebaseline.py` (nur falls CLI-Flag betroffen), `tests/test_rebaseline_helper.py`.
**Interfaces:** Produces: korrektes `_changed_keys`; `--expect-key` liefert kein falsches rc=3.
- [x] Step 1: Regressionstest (fail) schreiben.
- [x] Step 2: Bug in `rebaseline_pipeline.py` beheben.
- [x] Step 3: `pytest tests/test_rebaseline_helper.py` grün.
- [x] Step 4: [COMMIT] `fix: correct _changed_keys in rebaseline pipeline`
**Akzeptanz (AC-W0-3):** Regressionstest vorhanden und grün; `--expect-key` rc != 3 bei erwartetem Key.
**Depends on:** 3.

### Task 5: Wave-0 Testwelle / Gate (seriell, M tester)
**Files:** Read-only (Test-Run).
- [x] Step 1: Wave-0-Tests + `tests/test_hook_mod_gates.py` + `tests/test_rebaseline_helper.py` + ac01-/Opencode-Surface-Tests (Freigabe Orchestrator). Erlaubt rot: KEINE.
- [x] Step 2: Ledger-Update Tasks 1-4.
**Akzeptanz:** Alle Wave-0-Tests grün; Ledger entspricht `parse_plan_ledger`.
**Depends on:** 2, 3, 4.

---

# Wave 1 — Kernänderungen (Integrationsbranch)

### Task 6: W1-Task-0 — Referenzen, Key-Inventar, Isolations-Verfahren, Spikes (M, developer)
**Files:** Read-only; Spike-Ergebnisse als Handoff-Notiz; Ergebnisse in Task 7/11/13 einpflegen. Keine Dateien unter `/var/tmp` oder `/tmp` (nur pytest `tmp_path`/`--basetemp`).
**Interfaces:** Produces:
- verifizierte Zeilen aller Wave-1-Fundstellen (IC-1418/1409/1410/1412/1413/1415/1417/1420), insb. `providers.py:resolve_frontmatter_strip_fields` `:1310-1356`, `provider_transform.py:transform_agent_content_for_provider` `:848`/`:855-856`, `:799-802`, `frontmatter.py:build_frontmatter` `:247`/`:273-290`/`_remove_frontmatter_fields` `:713`, `ai-providers.yaml:248`, `project.yaml` Block `repo_containment:` ab `:388` (`system-temp-exception` `:395-400`), `hook_containment_path.py:118-139` (Schreibwurzeln);
- **Key-Inventar Gemini (n5):** Frontmatter-Keys über ALLE `.gemini/agents/*.md` und Templates gegen `validate-allowed-keys` (Soll: `kind, name, description, display_name, tools, mcp_servers, model, temperature, max_turns, timeout_mins`); Inhalt `FRONTMATTER_STRIP_DEFAULTS`; Gemini-Keep-Listen (Provider `frontmatter_keep_fields` + Projekt `provider-options.<P>.frontmatter-keep-fields`) — Keep gewinnt: keiner der Keys `version, hint, prompt_mode, generated-from, based-on` darf in agent-meta-eigener Keep-Liste stehen (Zielprojekte fängt `--validate`); Ergebnis -> endgültige Strip-Liste Task 7;
- **Isolations-Verfahren (festlegen):** Verfahren (a) sync-/`--validate`-Läufe als pytest mit `tmp_path` unter `--basetemp` (etabliertes Muster; bestehende Test-Helfer für Sync-in-tmp_path auflisten) ODER (b) Lauf im Repo + Verwerfen der Render-/Hash-Artefakte vor dem Commit durch den `git`-Agenten (Prüfkommando "keine Hash-/Render-Artefakte im Commit": git-Status-Check vor jedem Commit). Entscheidung je Task-Typ dokumentieren; Prüfung `sync_pipeline.py:1625`, `generated_file_drift.py:51` (welche Dateien schreibt ein Lauf); Verfahren zur Erzeugung des Referenz-Renders "direkt vor dem Task" (N3-4);
- **Spike-Projekt-Verfahren (festlegen) für S-O2/S-O4 (Task 17):** Wegwerf-Projekt unter `.tmp/` — nur falls der Ancestor-Discovery-Befund geprüft ist (findet `opencode` Konfig/Plugins im Repo-Elternpfad und kontaminiert den Spike? Ergebnis dokumentieren) — ODER via pytest-basetemp; Entscheidung + Begründung;
- **S-G1:** Liste ALLER Leser von `version`/`generated-from` (`agent_sync._agent_has_provenance` `:1535-1559`, `_agent_provenance_is_external_skill` `:1562-1585`, Version-Bump-Enforcement/Hard Invariant #2, weitere per Grep);
- Klärung `scripts/lib/agent_toml.py:13-75` für Gemini-TOML;
- S-C1: Fundort `--validate`-Enforcement-Ausgabe;
- S-O1 (2 Teile): (1) Generator `.opencode/package.json`, (2) Paketname/Subpfad/Version gegen npm-Registry UND https://opencode.ai/v2/docs/build/plugins/ (+`/migrate-v1`) mit Quell-URL + Abrufdatum (`@opencode/plugin` vs. `@opencode-ai/plugin/v2`; bei Widerspruch gewinnt offizielle Doku);
- S-H1: Hermes-Limit-Quelle (URL oder "keine");
- Prüfpunkte M7/m8: erfasst ac01 Hook-Renders (#1410/#1420)? berührt #1416 9c (`.agents/skills`) ac01-/Generated-Hash-Keys? Datei-Liste `standalone/`; `tests/fixtures/test-env-baseline/hashes.json` (R-12); Entry-File-Budget-Reserve (#1354);
- Delta-Key-Tabelle je Issue.
- [x] Step 1: Referenzen aus Spec IC-Abschnitten per Grep prüfen.
- [x] Step 2: Key-Inventar + Keep-Listen-Prüfung durchführen.
- [x] Step 3: Isolations-Verfahren (a)/(b) und Spike-Projekt-Verfahren festlegen; Verfahren einmal erproben; Haupt-Repo bleibt danach ohne Hash-/Render-Änderung.
- [x] Step 4: Spikes durchführen (S-O1 kein Generator -> Task 11 nur Spec-Korrektur; Name nur bei Registry+Doku-Übereinstimmung; S-H1 Quelle -> Cap in Task 8, sonst keiner).
- [x] Step 5: Ergebnisse als Verifikations-, Key-Inventar- und Delta-Key-Tabelle ablegen.
**Befund (Task 6, 2026-12-01; Evidenz `.tmp/task6/`):**
- **Referenz-Abweichungen (alt -> neu):** (1) `hook_containment_path.py` liegt unter `hooks/1-generic/lib/` (nicht `scripts/lib/`); `:118-139` = `path_verdict` stimmt (Zeilen 117-139). (2) `project.yaml` = `.meta-config/project.yaml` (`repo_containment:` `:388` ok, `system-temp-exception` `:395-400` ok, 13b-Fundort `gitignore:` `:284-285` ok). (3) `scripts/hermes_export.py` PyYAML-Hard-Fail liegt bei `:516-519` (Docstring `:512`), nicht `:507-511`. (4) `docs/specs/2026-09-13-opencode-system-design.md` existiert nicht -> Datei ist `...-opencode-runtime-gate-system-design.md` (`:399` stimmt dort). (5) Schema: `frontmatter-keep/strip-fields` liegen bei `config/project-config.schema.json:997-1075` (nicht `:1002-1162`); `repo_containment` `:3153`, `tmp-sink` `:3188`. (6) Rule-Template-Fundort #1415: `rules/1-generic/repo-containment.md`. (7) `system-temp-exception` wird vom Hook NICHT ausgewertet (nur `config.py:1214-1280` Validierung + `temp_literals.py`) — Spec-Aussage bestaetigt. Uebrige Zeilen stimmen (`providers.py:1310-1356`, `provider_transform.py:826/848/855-856`, `frontmatter.py:247/273-290/713`, `ai-providers.yaml:248` ok; [Korrektur Task 16, nach Wave 1] `:274` (Opencode `surface-version`) jetzt `:298`; `:643-644` (Mammouth hooks) erledigt/obsolet (`has_hooks: false` `:676`, `hooks_dir` entfernt); `:754-755` (Codex) jetzt `has_hooks :792`/`hooks_dir :793` (Gemini-Block ist seit #1418 +24 Zeilen, Codex/Mammouth durch #1417 verschoben), `agent_sync.py:1535/1562`, `lifecycle-check.sh:35,43-48`, `sync-on-config-change.sh:8,46-47,60-67`, `repo-containment-impl.sh:572-631`, `hermes_export.py:311`, `provider-capabilities.yaml:151-152/209-214/280-287/547-553`, `providers.py:1099`). `cli_commands.py` hat 2387 Zeilen (Altlast >600): neue `--validate`-Logik in neues Modul.
- **Key-Inventar Gemini (Render `--basetemp`-Lauf, 72 `.gemini/agents/*.md` + Self-Host 58):** erlaubt: `name, description, model, tools` (72/72). FREMD: `generated-from` 72, `version` 72, `hint` 71, `prompt_mode` 71; Self-Host zusaetzlich `based-on` 7 (Platform-Overrides). Rest ausserhalb Soll-Strip-Liste = 0. `reference_standards` (in 51 Templates) wird schon durch `FRONTMATTER_STRIP_DEFAULTS = (reference_standards,)` (`providers.py:1278`) entfernt. -> **Endgueltige Strip-Liste Task 7: `version, hint, prompt_mode, generated-from, based-on`** (Soll bestaetigt). Provenance-Kommentare: heute 0 (Strip noch nicht aktiv). Keep-Listen: agent-meta-eigene Provider-/Projekt-Keep-Listen = 0 (nur Schema-Definitionen) -> kein Keep/Strip-Konflikt. `agent_toml.py` ist Codex-only (`provider_transform.py:669`, Gemini rendert `.md`) -> fuer #1418 nicht betroffen.
- **S-G1-Leser `version`/`generated-from`:** `agent_sync._agent_has_provenance` `:1535-1559` (Frontmatter ODER HTML-Kommentar ODER TOML-Kommentar, bereits ODER-verknuepft), `_agent_provenance_is_external_skill` `:1562-1585` (Frontmatter, HTML-Kommentar `generated-from=0-external/`, TOML), `artifact_validate.REQUIRED_FIELDS` (pruefen: Gemini-Contract), Version-Bump-Enforcement (Grep-Liste ist Task-7-Step-1-Input; Test je Leser).
- **S-C1 (Fundort):** `--validate` -> `cli_commands._handle_validate` (`:1776`; ruft `check_orchestrator_strict_hook_support` `:1914`, `check_repo_containment_support` `:1916`, `print_report` `:1999`). Enforcement-Ausgabe = `scripts/lib/consistency/orchestrator_strict.py` (Finding-Loop `:249-285`, nur bei aktivem strict; INFO/WARNING/ERROR je `runtime_gate_tier`); eine Zeile `<Provider>: <runtime_gate> (<state>)` je Provider existiert NICHT -> neue Funktion in NEUEM `consistency/`-Modul, Aufruf neben `:1914-1916`. Fundort `foreign-frontmatter-key` (Task 7): bestehender Artifact-Contract-Pfad `artifact_validate.py` (`resolve_artifact_contract` `:104`, `validate_frontmatter` `:179`; Allowlist heute nur v2-Surface) + `consistency/artifact_contracts.py`; `artifact_validate.py` hat 581 Zeilen -> neues Modul/Erweiterung ohne 600er-Ueberschreitung. **Verdikt S-C1 (Kriterium: Fundstelle gefunden -> Zeile dort ergaenzen): erfuellt.**
- **S-O1 (1) Generator:** KEINER. `.opencode/package.json` (`{"dependencies":{"@opencode-ai/plugin":"1.19.3"}}`, `package-lock.json` Name `.opencode`) ist untracked/gitignored (`.gitignore:16,34`), von OpenCode selbst angelegt; Grep ueber `scripts/ templates/ config/ hooks/` ohne Writer (Treffer `config/ai-providers.yaml:364`, `external_tools_drift.py` unrelated). **Verdikt: nur Spec-Korrektur/Issue-Hinweis (Task 11).**
- **S-O1 (2) Name:** npm-Registry (https://registry.npmjs.org/@opencode%2Fplugin, Abruf 2026-12-01): `@opencode/plugin` existiert, latest `2.4.3` (publ. 2026-11-29), 53 2.x-Versionen, Repo `anomalyco/opencode packages/plugin`, "Authoring interfaces ... for OpenCode V2 plugins"; `@opencode-ai/plugin` latest `1.19.6` (2026-11-17), V1-Linie mit Subpfaden `./v2/effect`, `./v2/promise`. Offizielle Doku (https://opencode.ai/v2/docs/build/plugins/ -> Redirect https://opencode.ai/docs/build/plugins/, und .../migrate-v1, Abruf 2026-12-01): V2 `import { Plugin } from "@opencode/plugin"`, `package.json` `"dependencies": {"@opencode/plugin": "latest"}`, Subpfade `@opencode/plugin/tui`, `/gui`; V1-Beispiele `@opencode-ai/plugin`. Registry und Doku stimmen ueberein -> **V2-Paketname `@opencode/plugin` (Issue #1413 korrekt); die Review-M8-Behauptung `@opencode-ai/plugin/v2` + `@next` ist durch die offizielle Doku nicht gedeckt** (die `@opencode-ai/plugin`-Subpfade `./v2/*` existieren zwar in der Registry, die Doku empfiehlt sie nicht). Die Specs `...runtime-gate-design.md:665` und `...-system-design.md:399` nennen `@opencode-ai/plugin` als Beschreibung der LOKALEN `.opencode/package.json` (V1-SDK 1.19.3) — das ist faktisch korrekt; Task 11 reduziert sich auf klarstellenden Zusatz (V1 lokal vs. V2 `@opencode/plugin`) + ADR-C + Issue-Hinweis. Scope: verkleinert, nicht erweitert.
- **S-H1:** Offizielle Hermes-Doku (https://hermes-agent.nousresearch.com/docs/user-guide/features/skills, Abruf 2026-12-01) nennt nur "house authoring standards (<=60-char description ...)" fuer `/learn`-erzeugte Skills (Authoring-Richtlinie, kein Loader-Limit); kein Name-Limit; `skills.external_dirs`, `hermes skills trust`, `metadata.hermes.tags/category` bestaetigt. 98 von 99 Templates haben Description >60 Zeichen (Median 149). **Verdikt: Quelle nur weich -> KEIN harter Cap in Task 8 (Entscheidungskriterium "Quelle vorhanden -> Cap" wird bewusst nicht angewandt; Orchestrator-Bestaetigung empfohlen, noch nicht eingeholt).**
- **Isolations-Verfahren:** Task-Typ Render/Sync/`--validate`-Lauf mit Schreibwirkung -> **(a)** pytest + `tmp_path` unter `--basetemp=/var/tmp/hermes/pytest-agent-meta/<n>` (erprobt: `tests/test_ac01_render_identity.py -k render_identical_to_manifest` gruen in 39 s, Render liegt danach unter `<basetemp>/ac01current/<Provider>/`; Haupt-Repo `git status` unveraendert). Helfer: `test_ac01_render_identity._make_project/_run_sync/render_matrix_hashes` (`:1274-1338`), `test_artifact_locations_scenario._make_project/_run_sync`, `test_antigravity_hooks_registration._sync` (in-process Gemini), `test_audit_config_readonly._run_sync`, `test_auto_commit_*_run_sync`, `test_auto_github_release_hook._make_project`, `test_test_environments_render`. **(b) NUR fuer `python3 scripts/sync.py --dry-run`** (erprobt: schreibt nur ignoriertes `sync.log`; `git status --short --ignored` vor/nach identisch). Echter Sync im Repo ist NICHT zulaessig: Self-Host-Provider Claude+Opencode+Gemini, getrackt sind `.meta-config/generated-file-hashes.json` (422 Keys), `.meta-config/context-hashes.json`, `.agents/**` (41 Dateien, Gemini-Hooks), `AGENTS.md`; zusaetzlich wuerden die live genutzten `.claude/hooks` (gitignored) ueberschrieben. Schreibende Aufrufe: `capture_generated_file_hashes` am Pipeline-Ende (`generated_file_drift.py:693`). **Referenz-Render "direkt vor Task":** Verfahren (a) vor Taskstart, `render_matrix_hashes`-Dict als JSON im Handoff (Pfad unter `.tmp/<task>/`).
- **Spike-Projekt-Verfahren (Task 17):** Ancestor-Discovery GEPRUEFT: `opencode debug config` (v2.4.2) in `.tmp/task6/probe-a` (kein eigenes `.git`) listet `/home/hermes/repos/agent-meta/opencode.json` UND `/home/hermes/repos/agent-meta/.opencode` -> Kontamination bestaetigt; in einem Projekt unter `--basetemp` (Ancestor ohne Repo-Config) nur Globalconfig `~/.config/opencode/*`. **Entscheidung: Wegwerf-Projekt NICHT unter `.tmp/`, sondern per pytest-`tmp_path` unter `--basetemp`** (Spike als pytest-getriebenes Skript; `git init` im Test selbst, da `.tmp`-Variante `git init` durch den `git`-Agenten braeuchte). Rest-Kontamination: Global-Config des Users (`~/.config/opencode`, enthaelt MCP-/Provider-Eintraege) bei Task 17 beachten (kein Secret-Echo). Hinweis #1415-Datenpunkt: Scratchpad `/tmp/claude-1001/...` ist heute vom Hook blockiert (prison mode).
- **Pruefpunkte M7/m8:** (1) ac01 erfasst Hook-Renders: JA (`Claude/.claude/hooks/*` 40, `Gemini/.agents/hooks/*` 39 + `hooks.json`) und Settings (`Claude/.claude/settings.json`, `Gemini/.gemini/settings.json`); `generated-file-hashes.json` (Self-Host) erfasst `.claude/hooks` 36, `.agents/hooks` 35, aber KEIN `.claude/settings.json`. (2) #1416 9c (`.agents/skills`): ac01-Keys = keine (Baseline enthaelt keine Skills-Dateien); betrifft `generated-file-hashes.json` `.gemini/skills/*` (23 Keys) -> Wave 2. (3) `standalone/` = 98 Agent-`.md` + README, provider-agnostisch (eigener Generator `--render-standalone`), NICHT in ac01/generated-hashes, kein Gemini-Delta. (4) `tests/fixtures/test-env-baseline/hashes.json` = 99 Rollen-Hashes nur Claude (`ai-providers: [Claude]`) -> von #1418 unberuehrt (R-12 erledigt). (5) Budget #1354: `tests/test_context_budgets.py` 12 passed (Reserve >= 0; exakte Bytes via `scripts/measure_context_repin.py --profile full` in Task 15/16).
- **Delta-Key-Tabelle je Issue:** #1418: ac01 `Gemini/.gemini/agents/*.md` (72) + generated-hashes `.gemini/agents/*.md` (58); Claude/Opencode 0; test-env-baseline 0; standalone 0; `.agent-meta-managed` voraussichtlich unveraendert. #1409: keine. #1410: Hook-Dateien `lifecycle-check.sh`, `sync-on-config-change.sh` -> ac01 `Claude/.claude/hooks/*` + `Gemini/.agents/hooks/*` (je 2) und generated-hashes `.claude/hooks/*`, `.agents/hooks/*` (je 2). #1415: `repo-containment-impl.sh` + Rule `repo-containment.md` -> ac01 `<Provider>/.../hooks/repo-containment-impl.sh`, `Claude/.claude/rules/repo-containment.md` (+ Continue/Copilot-Rule-Varianten, Codex/KimiCode/Mammouth/Opencode/ZCode je nach Hook-/Rule-Kanal), generated-hashes entsprechend; `.meta-config/project.yaml` (Config, nicht ac01-Output). #1412/#1417/#1413: 0 (Claude/Mammouth byte-identisch). #1420 13a: ac01 `Claude/.claude/settings.json` (Gemini-/weitere Settings nur falls Hook-Command-Format betroffen), NICHT in generated-hashes; 13b: `.gitignore` je Provider-Fixture (ac01 `*/.gitignore`) nur bei `memory: project`. Gate-Tabellenzeile Welle 1 bleibt gueltig; Zusatz: ac01 `*/.gitignore` nur 13b.
- **Scope-Auswirkung:** keine Erweiterung; Task 11 verkleinert; S-H1 ohne Cap (Entscheidung zu bestaetigen).
**Akzeptanz:** Verifikationstabelle (Spec-Zeile -> Ist-Zeile); Key-Inventar mit Abweichungen vom Soll; Isolations- und Spike-Verfahren schriftlich + Haupt-Repo nach Erprobung ohne Hash-/Render-Änderung; je Spike Ergebnissatz mit Quell-URL/Datum; Delta-Key-Tabelle vollständig.
**Depends on:** 5.

### Task 7: #1418 — Gemini Fremd-Keys über `frontmatter_strip_fields` + Validate-Check (L, senior-developer; OF-12 = a entschieden) — ZUERST in Wave 1, serial vor allen anderen
**Files:** Modify `config/ai-providers.yaml` (Gemini-Provider-Eintrag: neuer Key `frontmatter_strip_fields: [<Liste aus Task 6; Soll version, hint, prompt_mode, generated-from, based-on>]`; neuer Key `agent-transform.validate-allowed-keys`; `agent-transform.strip-fields` `:248` UNVERÄNDERT), `config/project-config.schema.json` (`:1002-1162`, Array/`uniqueItems`), `--validate`-Fundort (Task 6), `scripts/lib/agent_toml.py` (nur falls Task 6 relevant), Create `docs/adr/<n>-gemini-frontmatter-foreign-keys.md` (ADR-A), Tests `tests/test_gemini_frontmatter_strip.py`, `tests/test_gemini_provenance_readers.py`, `tests/test_gemini_keep_lists.py`. Nur lesen: `providers.py`, `provider_transform.py`, `frontmatter.py` (Kanal `resolve_frontmatter_strip_fields` -> `:848`/`:855-856` -> `build_frontmatter(strip_fields=...)` -> Provenance-Kommentar `:273-290`). NICHT: `agent-transform.strip-fields` für diese Keys; Claude-/OpenCode-Config.
**Interfaces:** Produces: Gemini `frontmatter_strip_fields` (Emission; Provenance als `<!-- agent-meta-provenance: k=v ... -->`); `validate-allowed-keys` = `kind, name, description, display_name, tools, mcp_servers, model, temperature, max_turns, timeout_mins` (nur Check; Quelle `agentLoader.ts` main, 2026-11-30, code-hergeleitet); Finding `foreign-frontmatter-key` (Exit != 0, nur Provider mit Key; fängt auch Keep-Listen in Zielprojekten). Consumes: Task 6.
- [x] Step 1: Tests (fail): AC-1418-1 (alle gerenderten Gemini-Agenten, Anzahl aus aktivem Rollen-Set; Restfälle aus Key-Inventar), -2 (Claude+OpenCode Golden byte-identisch), -3 (je Leser aus Task 6 ein Test ohne Frontmatter-`version`/`generated-from`; `generated-from` im Provenance-Kommentar auffindbar; Legacy-Fixture; Version-Bump-Enforcement grün), -4 (Validate-Finding), -5 (Provider ohne Key: kein Finding, byte-identisch), -7 (Quelle behält `version`); Keep-Listen-Test (agent-meta-eigene Provider-/Projekt-Keep-Liste enthält keinen Strip-Key).
- [x] Step 2: `frontmatter_strip_fields` für Gemini setzen; Render im isolierten Lauf (Verfahren Task 6) prüfen.
- [x] Step 3: `validate-allowed-keys` + Schema + `--validate`-Check.
- [ ] Step 4: Evidenz-Notiz (kein AC): lokal `claude --debug` zeigt für den unveränderten Claude-Render weiter "does not recognize or apply" (Ist-Zustand, Beleg im Plan-Ledger, Folgeticket OF-10).
- [x] Step 5: ADR-A (Optionen a/b/c; Kanalunterscheidung; Keep-Regel; Entscheidung OF-12 = a; `allowed-fields` unverändert; Doku-URLs + Datum); R-14 vermerken (Tool-Namen -> Wave-2-Paket).
- [x] Step 6: Gezielte Tests grün (Hash-/Render-Artefakte nicht committen; git-Status-Check).
- [x] Step 7: [COMMIT] `feat: strip foreign gemini frontmatter keys (#1418)` (nur Config/Tests/ADR; keine Outputs)
**Befund (Task 7, 2026-12-01; Verfahren (a)):** Referenz-Render "direkt vor Task" = ac01-Manifest (`tests/test_ac01_render_identity.py` vor der Änderung 15/15 grün). Danach Drift ausschließlich `changed: Gemini/.gemini/agents/*.md` (70 sichtbar + 2 über `AC01_EXCEPTIONS` maskiert = alle 72), Claude/OpenCode/übrige Provider 0 (`tests/test_gemini_frontmatter_strip.py`). Self-Host lokal (gitignorter Stand `.gemini/agents`, 58 Dateien) meldete vor Re-Render 225 `foreign-frontmatter-key`-Findings; `tests/test_opencode_positions.py::test_declaration_is_deterministic` führt einen ECHTEN Sync im Repo aus (Verfahren-(a)-Verstoß beim gezielten Lauf) — danach 0 Findings, 7 `based-on` im Provenance-Kommentar; `generated-file-hashes.json` auf HEAD zurückgesetzt, `.claude/hooks/lib/hook_common.sh` aus Sync-Backup wiederhergestellt. Abweichungen: Registry-Schema `schemas/provider-entry.schema.json` musste `frontmatter_strip_fields` + `agent-transform.validate-allowed-keys` aufnehmen (Kanal war ungenutzt, Sync brach sonst ab); Projekt-Override `provider-options.Gemini.validate-allowed-keys` in `config/project-config.schema.json`; Golden `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.gemini.md` neu erzeugt (Replay der Baseline mit dem aktuellen Renderer) und `_assert_body_identity` liest die Release-Pins auch aus dem Provenance-Kommentar; `tests/test_transform_contracts.py::test_reject_fields_violation_yields_a_finding` nutzt `name` statt `version`. Step 4 offen (kein `claude --debug`-Lauf in der Agenten-Session).
**Akzeptanz:** AC-1418-1..5, -7 grün; Evidenz-Notiz im Ledger; AC-1418-6 [LIVE-OFFEN] deklariert. Delta-Keys: Gemini-Agent-Dateien (generated-hashes, ac01-Gemini), `standalone/`-Gemini falls erfasst; Claude/OpenCode = 0.
**Depends on:** 6.
Hinweis: schließt den Gemini-YAML-Block ab, bevor Wave 2 ihn für Profile erweitert (R-19).

### Task 8: #1409 — Hermes-Exporter (M, developer) — parallel_group P1
**Files:** Modify `scripts/hermes_export.py`, `tests/test_hermes_export.py`; Modify Doku `docs/` (Exporter-Install-Abschnitt; Pfad aus Task 6).
**Interfaces:** Produces: `_render_skill_md` mit `metadata.hermes.category: agent-meta-roles`, `metadata.hermes.tags`; `--help`/Docstring "Install". Consumes: Task 6 (S-H1).
- [x] Step 1: Tests (fail): AC-1409-1..3, -5.
- [x] Step 2: Emitter prüfen (verschachtelte Collections, Tests `:187-199`), minimal erweitern falls nötig.
- [x] Step 3: Metadata + Install-Doku (`~/.hermes/skills/agent-meta`, `skills.external_dirs`, `hermes skills trust`).
- [x] Step 4: `pytest tests/test_hermes_export.py` grün.
- [x] Step 5: [COMMIT] `feat: add hermes skill metadata and install docs (#1409)`
**Akzeptanz:** AC-1409-1..5. Delta-Keys: keine.
**Depends on:** 7.

### Task 9: #1410 — PostToolUse-Payload (M, developer) — parallel_group P1
**Files:** Modify `hooks/1-generic/lifecycle-check.sh`, `hooks/1-generic/sync-on-config-change.sh`, `tests/test_hook_mod_lifecycle.py`, `tests/test_hook_sync_on_config_change.py`, `tests/test_hook_smoke_optin.py`.
**Interfaces:** Produces: Erfolgskriterium `tool_response` Objekt UND `interrupted != true`; String = Fehlschlag (Exit 0, kein Output).
- [x] Step 1: Tests (fail) auf Doku-Payloads umstellen; mindestens eine 1:1 aus Hooks-Docs (AC-1410-5).
- [x] Step 2: Hooks anpassen; Header-Kommentar `sync-on-config-change.sh:8` korrigieren; `tool_result` nur als dokumentierter Legacy-Zweig.
- [x] Step 3: Gezielte Hook-Tests grün.
- [x] Step 4: [COMMIT] `fix: read tool_response in post-tool-use hooks (#1410)`
**Akzeptanz:** AC-1410-1..6. Delta-Keys: Hook-Dateien (Prüfpunkt ac01-Hook-Render lt. Task 6).
**Depends on:** 7.

### Task 10: #1415 — Containment-Zusatzwurzeln (L, senior-developer; OF-6 = A entschieden) — parallel_group P1
**Files:** Modify `hooks/1-generic/repo-containment-impl.sh` (`:572-631`), `.meta-config/project.yaml` (Block `repo_containment:` ab `:388`; `system-temp-exception` `:395-400` unverändert), `config/project-config.schema.json` (nach Task 7), Config-Validator (Fundort Task 6; Validierung `extra-roots-sources`), Rule-Quelle von `.claude/rules/repo-containment.md` (Template-Fundort Task 6), Create `docs/adr/<n>-containment-extra-roots.md` (ADR-D), Tests `tests/test_repo_containment*.py`.
**Interfaces:** Produces (Security-Contract, Convention boundary):
- System-Temp = {`/tmp`, `/var/tmp`, `$TMPDIR` (realpath)}, nur UNTERHALB (Wurzel selbst nie), komponentenweiser Prefix-Vergleich.
- Wurzel (a) `scratchpad_dir` aus Payload (nach `realpath` unter System-Temp; nie `/`, `$HOME`, Temp-Wurzel selbst); Wurzel (b) `permissions.additionalDirectories` NUR aus User-Level-/Managed-Settings; repo-lokale `.claude/settings.json`/`settings.local.json` KEINE Quelle; gleiche Bereichsbeschränkung.
- Keys (Namespace `repo_containment.*`): `allow-harness-scratchpad` (Default `true`), `extra-roots-sources` (nur nicht-repo-lokale Pfade; Config-Validator UND Hook lehnen repo-lokale Pfade hart ab, kein Fallback); Union-Semantik mit bestehender `system-temp-exception`.
- Rule-/ADR-Text (ehrliche Wirkung): (1) Zusatzwurzel erweitert legitime Schreibfläche außerhalb des Repos, begrenzt auf System-Temp; (2) Bash-Indirektions-Escape (Variablen-/Indirektionsziele, `eval`, `bash -c`, `xargs`) ist bereits heute NICHT auf System-Temp begrenzt und wird weder vergrößert noch verkleinert — kein Escape-Schutz durch diese Ausnahme; (3) Quellenliste liegt in `.meta-config/project.yaml` und ist agent-beschreibbar -> bekannte Grenze "Selbst-Deaktivierung des Guards"; (4) Formulierung "nicht durch containment-konforme Schreibzugriffe erreichbar" (`~/.claude/settings.json` ist für den OS-User schreibbar; Aussage gilt nur solange Containment greift).
Consumes: Task 2 (#1376), Task 7 (Schema-Datei).
- [x] Step 1: Tests (fail): AC-1415-1..11 (u.a. `/`, `$HOME`, Temp-Wurzel, Symlink-Escape; repo-lokale Settings rc=2; Präfix `/tmp/claude-1001-evil` rc=2; Redirect-Fälle; Koexistenz `system-temp-exception` auch bei `allow-harness-scratchpad: false`; AC-1415-11: `extra-roots-sources` mit repo-lokalem Pfad -> Config-Validierung schlägt fehl, Hook ignoriert, Write rc=2). Pfade in Tests rein synthetisch (Hook-Eingabe-JSON, pytest `tmp_path`), kein echtes Schreiben nach `/tmp`/`/var/tmp`.
- [x] Step 2: Implementierung `:572-631` + Validator; Symlink-Escape -> Exit 2.
- [x] Step 3: Rule-Doku aktualisieren (Convention boundary; Escape-/Wirkungstext); ADR-D.
- [x] Step 4: Bestehende Containment-Tests + `tests/test_hook_mod_gates.py` grün (AC-1415-6).
- [x] Step 5: [COMMIT] `feat: allow harness scratchpad in repo containment (#1415)`
**Akzeptanz:** AC-1415-1..11. Delta-Keys: Hook-/Rule-Dateien (ggf. generated-hashes, nicht committen).
**Depends on:** 7, 2.

### Task 11: #1413 — OpenCode-SDK-Pin (S, junior) — parallel_group P1
**Files:** Modify `docs/specs/2026-09-13-opencode-runtime-gate-design.md`, `docs/specs/2026-09-13-opencode-system-design.md` (nur mit belegtem Namen aus S-O1); Create `docs/adr/<n>-opencode-surface-version-default.md` (ADR-C, Evaluierung, kein Flip, OF-9 = A); bei S-O1-Fund Generator + Offline-Fixture-Test (Ownership dann in Task 6 ergänzen).
**Interfaces:** Consumes: S-O1-Ergebnis (Name/Subpfad/Version + Quell-URL + Abrufdatum). KEIN Paketname ohne Beleg.
- [x] Step 1: Specs-Korrektur (`:665`, `:399`) mit Beleg-URL; Zeilenreferenzen `:274` (jetzt `:298`, Opencode `surface-version`, nach #1418-Verschiebung).
- [x] Step 2: Generator gefunden -> Generator/Fixture-Test; sonst Issue-Kommentar-Text (Handoff), inkl. Widerspruchshinweis Registry/Doku.
- [x] Step 3: ADR-C mit Referenz auf `config/ai-providers.yaml:274` (jetzt `:298`).
- [x] Step 4: [COMMIT] `docs: fix opencode plugin package name and add adr (#1413)`
**Akzeptanz:** AC-1413-1 (UNVERIFIED bis S-O1), -2..4; -5 [LIVE-OFFEN]. Delta-Keys: keine.
**Depends on:** 7, 6.

### Task 12: #1420 13a/13b — Hygiene (M, developer) — parallel_group P2
**Files:** Modify `scripts/lib/hooks.py` (`_hook_settings_command`, Parser-Regex), `scripts/lib/gitignore.py`, `.gitignore` (nur falls Generator-Block betroffen), `.meta-config/project.yaml` (`:284-285`, nach Task 10), Tests `tests/test_hooks_settings_command.py`, `tests/test_gitignore*.py`.
**Interfaces:** Produces: Command `AM_PROJECT_DIR="${CLAUDE_PROJECT_DIR}" bash "${CLAUDE_PROJECT_DIR}"/.claude/hooks/<x>.sh`; Parser akzeptiert Legacy/unquoted/quoted; `.claude/agent-memory/` automatisch in `gitignore.keep` bei `memory: project`.
- [x] Step 1: Tests (fail): AC-1420-1..4 (Smoke-Test "Projektpfad mit Leerzeichen" über pytest `tmp_path`).
- [x] Step 2: 13a implementieren (kein Duplikat bei Re-Sync).
- [x] Step 3: 13b implementieren (ohne `memory: project`: Block unverändert).
- [x] Step 4: Gezielte Tests grün (sync-Läufe nach Verfahren (a)/(b) aus Task 6; `.claude/settings.json` nicht committen, git-Status-Check).
- [x] Step 5: [COMMIT] `fix: quote hook commands and keep agent memory (#1420)`
**Akzeptanz:** AC-1420-1..4. Delta-Keys: `.claude/settings.json` (generated-hashes; ac01 falls erfasst).
**Depends on:** 7, 10.

### Task 13: #1412 Claude/OpenCode + #1416 9a + #1417-Codex-Kommentar (S, junior) — parallel_group P2
**Files:** Modify `config/provider-capabilities.yaml` (Alleinowner Wave 1), `tests/test_provider_capabilities*.py`, `--validate`-Fundort aus S-C1 (nur Enforcement-Zeile je Provider; ist Datei = Task-7-Datei, nach Task 7 serialisiert).
**Interfaces:** Produces: Claude `subagent-shell: true` + `VERIFIED-DOCS` (NICHT `VERIFIED-RUNTIME`, R-7) mit URL + Datum; OpenCode PARTIAL-Kommentar; Antigravity "permissions: global/UI only" + URL (9a); Codex-Kommentar (URL, Datum, Event-Liste, `hooks` statt `codex_hooks`); `--validate`-Zeile `<Provider>: <runtime_gate> (<state>)`.
- [x] Step 1: Tests (fail): AC-1412-1/-2 (Claude-Render byte-identisch gegenüber dem Stand direkt vor dem Task, Vergleich im isolierten Lauf), -4, AC-1416-4, AC-1417-1.
- [x] Step 2: Config/Kommentare ändern, Validate-Ausgabe ergänzen.
- [x] Step 3: Gezielte Tests grün.
- [x] Step 4: [COMMIT] `fix: correct runtime gate status data (#1412)`
**Akzeptanz:** AC-1412-1, -2, -4; AC-1416-4; AC-1417-1; AC-1412-5 [LIVE-OFFEN]. Delta-Keys: KEINE (Claude-Render byte-identisch).
**Depends on:** 7.

### Task 14: #1417 Mammouth/Codex-Config + #1416 9f Adapter-Header (S, junior) — nach Task 13
**Files:** Modify `config/ai-providers.yaml` (nach Task 7; Mammouth `:643-644` — erledigt/obsolet, jetzt `has_hooks: false` `:676`, kein `hooks_dir`; Codex `:754-755` -> jetzt `:786-793`), `hooks/1-generic/antigravity-json-adapter.sh` (nur Header), Create `tests/test_provider_hooks_consistency.py`; `tests/test_antigravity_hooks_registration.py` nur lesen/prüfen.
**Interfaces:** Produces: Mammouth `has_hooks`/`hooks_dir` entfernt (S-M1: nicht belegbar) bzw. `hooks_unmirrored_reason`; Konsistenztest; Adapter-Header mit Decision-Liste + Datum. Consumes: Task 7, Task 13.
- [x] Step 1: Tests (fail): AC-1417-2/-3, AC-1416-5.
- [x] Step 2: Spike S-M1 (Docs/Repo `mammouth-ai/code`); nicht belegbar -> `has_hooks: false`.
- [x] Step 3: Config + Header ändern; `provider_hooks_supported` unverändert.
- [x] Step 4: [COMMIT] `fix: align mammouth/codex hook config (#1417)`
**Akzeptanz:** AC-1417-2..4; AC-1416-5. Delta-Keys: keine für Mammouth-Render (byte-identisch); Hook-Header nur Hook-Datei.
**Depends on:** 7, 13.
**Hinweis Zuordnung 9a/9f (gegen Spec rev 3.4 geprüft):** Spec-Wave-2-Paket nennt nur 9b/9c/9e; 9a (`provider-capabilities.yaml`, Owner Dev F in Wave 1) und 9f (disjunkte Adapter-Datei) sind keiner Welle zugewiesen -> in Wave 1 belassen (Tasks 13/14); bei Gegenentscheid -> Task 23.

### Task 15: Wave-1 serielle Testwelle / Gate + Budget-Check (M, tester)
**Files:** Read-only.
- [x] Step 1: Gezielte Wave-1-Tests je Issue + `tests/test_hook_mod_gates.py` + `tests/test_context_budgets.py` (Reserve #1354) — Freigabe Orchestrator; sync-schreibende Läufe nach Verfahren (a)/(b) aus Task 6. Erlaubt rot: nur Hash-Pins gemäß Gate-Tabelle Welle 1 und nur falls Delta-Ledger den Delta ausweist.
- [x] Step 2: `grep -rn "if provider ==" scripts/` ohne Neutreffer (AC-X-3).
- [x] Step 3: Dry-run `sync --validate` im isolierten Lauf; Hash-Deltas gegen Delta-Ledger prüfen (Claude-Delta = 0), dokumentieren, nicht übernehmen.
- [x] Step 4: Prüfen: Haupt-Repo enthält keine Hash-/Render-Änderungen (git-Status-Check durch `git`-Agent; bei Verfahren (b): Artefakte verworfen).
- [x] Step 5: Ledger-Update Tasks 6-14.
**Befund (Task 15, 2026-12-01; Verfahren (a), strikt sequentiell, `--basetemp=/var/tmp/hermes/pytest-agent-meta/t15-<n>`):** 13 Gruppen, 1954 passed, 4 skipped, 1 xfailed (strict, Gemini-Tool-Vokabular Default), 4 failed. Gruen: Hermes-Export 62, Hooks lifecycle/sync-on-config/smoke 86, Containment (9 Dateien) 463 (+2 skipped), `test_hook_mod_gates` + hooks-settings + gitignore 103, Provider-/Capability-/Schema-Gruppe 226, `test_context_budgets` + `test_context_budget_checks` 56 (Reserve >= 0; exakte Bytes nicht gemessen, `measure_context_repin.py` nicht gelaufen), Rebaseline 85, `test_project_context_injection_render` 54 (`_GOLDEN_CORPUS_SHA256` NICHT rot), `test_opencode_v2_surface` 139 (NICHT rot), 11 weitere Hook-Dateien 405, Provider-Matrix/Transform/CLI-Smoke 240 (+2 skipped), Gemini-Tests (Strip/Provenance/Keep/Tool-Vokabular) 22 passed + 1 xfailed. AC-X-3: `grep -rn "if provider ==" scripts/` = nur Kommentar-/Docstring-Treffer und `agent_report.py:165` (Konstante `SESSION_SUM_KEY`, Altbestand); Diff seit Wave 0 fuegt 0 Treffer hinzu.
**Rot (4):** (1)(2) `tests/test_ac01_render_identity.py::test_ac01_render_identical_to_manifest`, `::test_ac01_detects_drift` — erwartet (Gate-Tabelle Welle 1). (3)(4) `tests/test_gemini_frontmatter_strip.py::test_ac1418_2_5_only_gemini_agents_drift` und `::test_claude_and_opencode_byte_identical` — NICHT in der Gate-Tabelle; Ursache: die Task-7-Tests vergleichen nicht-Gemini-Dateien byte-genau gegen die ac01-Baseline und kippen durch die legitimen Hook-/Rule-/Settings-Deltas von #1410/#1415/#1420/#1417-9f (kein #1418-Fehler; Claude-/OpenCode-AGENT-Dateien sind unveraendert, 0 Eintraege unter `*/agents/`). Folge: Gate-Tabelle Welle 1 um diese zwei Tests ergaenzen oder Tests auf Agent-Dateien einschraenken (Entscheidung Orchestrator; nicht korrigiert).
**Beobachtete ac01-Delta-Keys (Verfahren (a), vollstaendig; ac01-Ausgabe kappt bei 30, Rest aus Task-7-Test):** Gemini-Agent-Dateien `Gemini/.gemini/agents/*.md` (72, #1418); Hooks Claude `.claude/hooks/lifecycle-check.sh`, `sync-on-config-change.sh` (#1410), `repo-containment-impl.sh`, `lib/hook_containment_config.py`, `lib/hook_containment_path.py` (#1415); Gemini `.agents/hooks/` dieselben 5 plus `antigravity-json-adapter.sh` (#1417 9f); Rules `Claude/.claude/rules/repo-containment.md`, `Continue/.continue/rules/repo-containment.md`, `Copilot/.github/instructions/repo-containment.instructions.md`; Entry-Files `AGENTS.md` von Codex, Gemini, KimiCode, Mammouth, Opencode, ZCode (#1415, Rule-Text inline; Mammouth-Zeile 310 belegt, NICHT #1417-Config); `Claude/.claude/settings.json` (#1420 13a). Gesamt 92 Keys (72 + 20). Vereinigung der Task-Delta-Keys (Task-6-Tabelle): alle Keys abgedeckt; Abweichungen von der Tabelle: `hook_containment_config.py`/`hook_containment_path.py` (neue/geaenderte #1415-Lib-Dateien, nicht einzeln aufgefuehrt) und die `AGENTS.md`-Entry-Files (Tabelle: "Codex/KimiCode/Mammouth/Opencode/ZCode je nach Kanal", Gemini zusaetzlich). Claude-AGENT-Render-Delta = 0 (Claude-Delta nur Hooks/Rules/Settings, per Task-6-Tabelle erwartet); Mammouth-Agent-/Config-Render durch #1417 = 0. `generated-file-hashes.json`-Keys im Repo nicht gemessen (kein Sync im Repo). `sync --validate` selbst nicht separat gelaufen; ac01-Render (Verfahren (a)) deckt den isolierten Render ab.
**Git-Status:** nach den Laeufen keine Hash-/Render-Artefakte, nur untracked `docs/reviews/concept-review-routing-language-779-780.md` (fremd, unberuehrt).
**Akzeptanz:** Nur erlaubte Hash-Pin-Tests rot; Delta-Liste == Vereinigung der Task-Delta-Keys; Claude-/Mammouth-Delta = 0; keine Hash-/Render-Artefakte im Branch.
**Depends on:** 7, 8, 9, 10, 11, 12, 13, 14.

---

# Wave 2 — OpenCode-Text + Paket "Gemini-Profile + Tool-Vokabular" (seriell, Integrationsbranch)

Reihenfolge des Pakets (Dev A als Owner von `config/ai-providers.yaml`/`provider_transform.py`; Begründung: Profil-Modell vor Dispatch-/Vokabular-Werten): #1411 (Task 20) -> #1395 (Task 21) -> #1171 (Task 22) -> #1416 9b/9c/9e (Task 23) -> #1412-Gemini (Task 24). Byte-Identität jeweils gegenüber dem Stand direkt vor dem Task.

### Task 16: W2-Task-0 — Referenzen, Budget, `dispatch_tool`, Resolver-Name, `viz`-Aufrufer, Guard-Test (M, developer)
**Files:** Read-only.
- [x] Step 1: Zeilen `delegation-syntax.yaml:55-59,83,88-119`, `orchestrator.md:241,283`, `mcp_provider_config.py:229-238` (Writer `_json_key_writer("mcpServers")` `:1003`), `ai-providers.yaml:153-173 (agent-discovery),185,218,228,248-264`, `provider-capabilities.yaml:209-219,280-294`, `provider-tools.yaml:37-57,142-154`, `provider_transform.py:117-131,745-788`, `fanout_contracts.py:238-248`, `viz.py:689-712,740-754`, `tests/test_gemini_tool_vocabulary_consistency.py:26-55` neu verifizieren (nach Wave 1 verschoben).
- [x] Step 2: **Grep, ob der Capability-Key `dispatch_tool` irgendwo ausgewertet wird** (Spec: bisher nur Datenkey, `:219`); Ergebnis (Fundstellen oder "nirgends") dokumentieren; bei Fundstellen -> Task 21 Interfaces anpassen.
- [x] Step 3: **OFFENER PUNKT — Name der aufgelösten-Sicht-Funktion:** generischer Name OHNE Providername (Vorschlag `scripts/lib/providers.py:resolve_surface_view(provider, config, provider_config, tools_config, capabilities) -> dict`; die Spec nennt `resolve_gemini_surface_view` nur als Vorschlag); gegen Namenskonventionen prüfen, Entscheidung + Begründung dokumentieren; Funktion liest generisch `surface-profiles` jedes Providers; alle Konsumenten (Transform, `viz`, Tests, `--validate`) lesen NUR diese Sicht. Spätere Tasks (20-24) übernehmen den hier entschiedenen Namen.
- [x] Step 4: **Aufrufer-Liste per Grep:** `viz._get_terminal_tool` (`:689`, einziger Aufrufer `inject_viz_prompt_block` `:754`) und ALLE Aufrufer von `inject_viz_prompt_block` im Sync-Pfad (Signatur `:740-741`) auflisten; Datei-Liste für Task-22-Ownership ergänzen.
- [x] Step 5: `hook_known_tool_names.py` (`_CAPABILITY_TOOL_KEYS`): bestätigen, dass beide Profilnamen `run_shell_command`/`run_command` akzeptiert werden (Test-Entwurf für Task 22).
- [x] Step 6: Entry-File-Budget-Reserve bestätigen (R-6); Delta-Ledger-Zeilen für #1411/#1395/#1171/#1416 9c anlegen; Isolations-Verfahren aus Task 6 weiter gültig.
**Akzeptanz:** Verifikationstabelle; `dispatch_tool`-Auswertungsbefund; Resolver-Name entschieden (generisch); vollständige Aufrufer-Liste für `viz`; Reserve >= 0 (sonst Eskalation, Tasks 18/23 blockiert).
**Depends on:** 15.
**Befund Task 16 (2026-12-01, HEAD a435cf4e, Read-only; Tests: `test_context_budgets.py` + `test_gemini_tool_vocabulary_consistency.py` = 13 passed, 1 xfailed (strict, erwartet); `measure_context_repin.py --profile full` ohne Repo-Schreibzugriff):**
- **Referenz-Abweichungen (alt -> neu):** `ai-providers.yaml` Gemini-Block `:150-289` (+24 durch #1418): `agent-discovery` `:162` (Kommentar `:153-160`, `discovery` `:167-173`), `surface-version` `:161`, `bash_tool_name` `:218`, `frontmatter_strip_fields` `:248`, `agent-transform` `:254`, `validate-allowed-keys` `:269` (alt `:274` war Opencode-`surface-version` -> jetzt `:298`), `tool-name-map` `:284-288` (`Bash: run_command` `:288`); `:185`/`:228` sind nur Kommentar/`format`-Zeilen (nicht mehr als Anker nutzen). Mammouth `:643-644` obsolet (`has_hooks: false` `:676`, `hooks_dir` entfernt); Codex `:754-755` -> `has_hooks :792`/`hooks_dir :793`. `provider-capabilities.yaml`: Opencode `:206-230` (`dispatch_tool` `:230`, alt `:219`); Gemini-Block `:281-358` (`native_agent_tools` `:303`, `worker_control_tools` `:304`, `fanout_mechanism` `:311`, `special_notes` `:349-356`; alt `:280-294`). `delegation-syntax.yaml`: Gemini-Key `:86`, `pipeline_notation` `:87-99`, Doku `:100-119` (alt `:83`/`:88-119`); Opencode-Kommentar `:55-59` ok. Unveraendert korrekt: `orchestrator.md:241,283`, `mcp_provider_config.py:229-238` und `_json_key_writer("mcpServers")` `:1002-1004`, `provider-tools.yaml:37-57` (`gemini` `:37`, `gemini-silent` `:54`) und `terminal_tool` `:145-154` (`Gemini: code_execution` `:148`; Plan `:142-154` ok), `provider_transform.py` `_with_native_tools` `:117-131` und `4c`/`5` `:738-790` (`_emit_dispatch` `:747-753`; `native_agent_tools` `:780,788`), `fanout_contracts.py:238-248` (`:239`), `viz.py:689-712` (`_get_terminal_tool`) und `:738-754` (`inject_viz_prompt_block`, Aufruf `:754`), `tests/test_gemini_tool_vocabulary_consistency.py:26-55` (xfail `:25`). `hook_known_tool_names.py:32` `_CAPABILITY_TOOL_KEYS` ok.
- **`dispatch_tool` (Step 2):** im ganzen Repo (`scripts/`, `hooks/`, `tests/`, `config/`) NIRGENDS ausgewertet; einzige Datenfundstelle `provider-capabilities.yaml:230` (Opencode); Gemini hat den Key nicht. -> Task 21 Interfaces gelten unveraendert (Key bleibt reiner Datenkey; Auswertung erst durch `native-dispatch-tool: inject` + Regel `fanout.dispatch-tool-missing`; kein Konflikt mit bestehender Logik).
- **Resolver-Name (Step 3) ENTSCHIEDEN:** `resolve_surface_view(provider, config, provider_config, tools_config, capabilities) -> dict` (generisch, kein Providername; Namensmuster `resolve_frontmatter_strip_fields`; kein Namenskonflikt per Grep). Spec-Vorschlag `resolve_gemini_surface_view` verworfen (Providername im Code). Ort: `scripts/lib/providers.py` hat 1356 Zeilen (Altlast >600), `provider_transform.py` 1510, `viz.py` 846 -> Funktion in NEUES Modul `scripts/lib/surface_view.py` (<=600 Zeilen); `providers.py` hoechstens duenner Re-Export/Import; Task 20/22/24-Ownership um `scripts/lib/surface_view.py` ergaenzen.
- **Aufrufer (Step 4):** `viz._get_terminal_tool`: einziger produktiver Aufrufer `inject_viz_prompt_block` (`viz.py:754`); Tests: `tests/test_exception_specificity.py:25,92,101` (Aufruf `_get_terminal_tool("Claude", tmp_path)` — bleibt mit optionalem `config` kompatibel). `inject_viz_prompt_block`: einziger Sync-Aufrufer `scripts/lib/agent_sync.py:1240-1242` (`config` ist dort in Scope, `viz_cfg = config.get('viz', {})`; `agent_meta_root=` und `viz_debug=` werden uebergeben); `provider_transform.py:10` nennt ihn nur im Docstring. -> Task-22-Ownership: `scripts/lib/viz.py`, `scripts/lib/agent_sync.py` (Aufruf `:1241` um `config=config` ergaenzen), `tests/test_exception_specificity.py` (nur Kompatibilitaet pruefen), `tests/test_viz_terminal_tool.py` (neu).
- **`hook_known_tool_names` (Step 5):** Mengen stammen aus `native_agent_tools`/`worker_control_tools` (Capabilities) + `provider-tools.yaml`-Provider-Listen; `terminal_tool` ist ausgeschlossen (`:33-37`), `bash_tool_name`/`tool-name-map`-Werte werden nicht gelesen; Hooks sehen Claude-normalisierte Namen (`hook_common.sh:232`: provider-native Namen wie `run_command` bewusst NICHT gelistet; `antigravity-json-adapter.sh:131` mappt `run_command -> Bash`). -> `run_shell_command` und `run_command` werden weder verlangt noch abgelehnt; keine Luecke, keine Aenderung in Task 22 noetig (Test-Entwurf: beide Profilnamen duerfen im Befund `consistency.hook-known-tool-names` KEIN neues Finding erzeugen). Einzige Kopplung: ein per S-G2 belegter CLI-Dispatch-Name in `native_agent_tools` erscheint als INFO-Delta.
- **Budget (Step 6):** `test_context_budgets.py` 12 passed (Reserve >= 0). `measure_context_repin.py --profile full`: Delta vs. Pin Gemini/entry-file 38763 -> 38987 (+224), Gemini/orchestrator 43718 -> 43745 (+27) (Wave-1-Stand, Reserve >= 0 laut Test) -> Tasks 18/23 NICHT blockiert. Delta-Ledger-Zeilen (Wave 2): #1411 Default-Profil 0 Keys; #1395 `.gemini/agents/orchestrator.md` (+`invoke_subagent` in `tools:`); #1171 Default 0 Keys (Profil-Fixtures nur in Tests); #1416 9c `.gemini/skills/*` -> `.agents/skills` (23 Keys in `generated-file-hashes.json`).
- **Scope-Impact:** keiner; ein Ownership-Zuwachs (`surface_view.py`, `agent_sync.py`).

### Task 17: Spikes S-O2, S-O4, S-G2 (M, developer)
**Files:** Wegwerf-Projekt/-Plugin gemäß Spike-Projekt-Verfahren aus Task 6: unter `.tmp/` (mit dokumentiertem Ancestor-Discovery-Befund) ODER via pytest-basetemp — NICHT unter `/var/tmp` oder `/tmp`; nach dem Spike entfernen. Create `.tmp/spike-s-o2-evidence.md`, `.tmp/spike-s-o4-evidence.md`, `.tmp/spike-s-g2-evidence.md` (Evidenz).
- [ ] Step 1: S-O2: zwei Worker dispatchen (lokal `opencode` v2.4.2, Wegwerf-Projekt gemäß Verfahren); Session-ID-Rückgabe und Report-Zeitpunkt loggen. Kriterium: Report als neuer Turn -> Text "auf Reports warten"; sonst Hand-back-Vertrag ändern (Eskalation).
- [x] Step 2: S-O4: `ctx.permission.hook("evaluate")` Felder + Throw-Semantik (Wegwerf-Plugin gemäß Verfahren). Kriterium: belegt + Throw blockt -> Folgeticket (M); sonst `observe`, #1256 offen.
- [x] Step 3: S-G2: Dispatch-Tool-Name der Gemini CLI aus `google-gemini/gemini-cli` (`tool-names.ts`, Agent-Doku) mit URL + Abrufdatum. Kriterium: belegt -> `dispatch_tool` im Profil `gemini-cli` (Task 21); nicht belegt -> kein Tool, Warnung "dispatch tool unverified" (AC-1395-6). S-AG3 (AG-Live `run_command`/`invoke_subagent`) nur nach #860: im Ledger als [LIVE-OFFEN] vermerken, blockiert nicht.
**Befund Task 17 (2026-12-01, HEAD 2e0f127d; Evidenz `.tmp/spike-s-o2-evidence.md`, `.tmp/spike-s-o4-evidence.md`, `.tmp/spike-s-g2-evidence.md`, Rohdaten/Probe `.tmp/task17/`):**
- **S-O2 (Step 1 offen, [LIVE-OFFEN]):** Live-Dispatch zweier Worker NICHT ausgefuehrt (LLM-Aufruf = Netz/Credentials/Kosten). Statische Quellanalyse des installierten Binaries `opencode v2.4.2`: Dispatch-Tool `subagent` (Params `agent, description, prompt`, opt. `model`, `sessionID`); Tool-Text verbatim "Subagents always run in the background: the call returns immediately with a sessionID, and you receive a `<background-result kind="subagent">` message each time the child goes idle"; kein Foreground-Modus; Report = `synthetic`-Inbox-Eintrag der Parent-Session (`delivery: "steer"`) + `wake(parent)` -> neuer Turn bei idle Orchestrator. **Kriterium angewandt (quellbelegt, DOCUMENTED-SOURCE): Report als neuer Turn -> Text "auf Reports warten"; Hand-back-Vertrag unveraendert.** Live-Kommando + Live-Kriterium in der Evidenzdatei (AC-1414-3 Live-Teil [LIVE-OFFEN]).
- **S-O4 (lokaler Live-Probe ohne LLM, Verfahren pytest-basetemp `t17-3`, HOME/XDG isoliert, Ausloesung `POST /api/session/:id/permission` -> `Permission.ask` -> `trigger("permission","evaluate")`):** Felder live `sessionID, agent, action, resources, metadata, source, effect` (+ schreibbar `message`); Mutation `effect="deny"` -> Antwort `deny`; Throw und Promise-Reject -> HTTP 500 `UnknownError` (Defekt durch `Permission.ask`, Permission NICHT erteilt = fail-closed, `message` geht verloren); Server danach weiter funktionsfaehig. `execute.before`-Throw nur quellbelegt (`tryPromise` -> Tool-Call scheitert). **Kriterium: Felder belegt + Throw blockt -> Folgeticket Enforce-Task (M)** (Empfehlung: Enforce per `effect="deny"`+`message`, nicht per Throw); OF-2 = B: in dieser Welle KEIN Enforce, `MODE` bleibt `observe` (Task 19).
- **S-G2 (Quellen Abruf 2026-12-01, `main` 60f8082b / Release `v0.71.1`):** `packages/core/src/tools/tool-names.ts:191` `AGENT_TOOL_NAME = 'invoke_agent'`; `agents/agent-tool.ts` (Params `agent_name`, `prompt`; `Kind.Agent`); System-Prompt `prompts/snippets.ts:287`; Doku `docs/reference/policy-engine.md:509` ("unified `invoke_agent` tool"; `docs/core/subagents.md:19` aelter/abweichend). Nebenbefund Task 22: `definitions/base-declarations.ts:56` `SHELL_TOOL_NAME = 'run_shell_command'`. **Kriterium: Name belegt -> `dispatch_tool: "invoke_agent"` im Profil `gemini-cli`** (UNVERIFIED-RUNTIME bis #860).
- **STOPP-Befund S-G2 (Scope/Architektur, Orchestrator-Entscheidung noetig):** `packages/core/src/agents/local-executor.ts:206-210` "We do not allow agents to call other agents." — `Kind.Agent`-Tools werden in Subagent-Registries nie registriert. Gemini-Topologie ist `subagent`-only (`provider-capabilities.yaml` `topology_support: {primary: false, subagent: true}`); der Orchestrator ist damit unter Gemini CLI ein Subagent und kann `invoke_agent` NICHT aufrufen, auch wenn es in `tools:` steht. IC-1395-Praemisse (Dispatch-Tool in `tools:` der Orchestrator-Agent-Datei wirkt) gilt fuer Profil `gemini-cli` nicht; Task 21 (CLI-Profil-Teil, AC-1395-6) bis zur Entscheidung angehalten. Antigravity (`invoke_subagent`) nicht betroffen bzw. [LIVE-OFFEN].
- **S-AG3:** [LIVE-OFFEN] (nur nach #860), blockiert nicht.
- **Folgen:** Task 18 freigegeben (S-O2 quellbelegt positiv; AC-1414-3 nur mit [LIVE-OFFEN]-Vermerk); Task 19 nutzt S-O4-Ergebnis; Task 21 CLI-Profil wartet auf STOPP-Entscheidung (Default/`antigravity`-Teil unberuehrt); Task 22 bestaetigt `run_shell_command` (Quelle + Datum oben).
- **Wegwerf-Artefakte:** Spike-Projekt + isoliertes HOME vom Test selbst entfernt; Rest (`probe.log`, `serve.log`) liegt nur unter pytest-basetemp `/var/tmp/hermes/pytest-agent-meta/t17-{1,2,3}` (Loeschen durch Containment-Hook blockiert; pytest-verwaltet). Nichts ausserhalb Projektwurzel/`.tmp/`/basetemp geschrieben.
**Akzeptanz:** Evidenzdateien nicht leer, Entscheidung je Spike benannt (AC-1414-3, AC-1256-2, AC-1395-6); Wegwerf-Artefakte entfernt; nichts außerhalb Projektwurzel/`.tmp/` (bzw. pytest-basetemp) geschrieben.
**Depends on:** 16.
Hinweis: Lokale OpenCode-Verfügbarkeit ist Annahme; sonst Spikes "offen", Task 18 blockiert.

### Task 18: #1414 — OpenCode Background-Subagents (M, developer)
**Files:** Modify `config/provider-capabilities.yaml`, `config/delegation-syntax.yaml`, `agents/1-generic/orchestrator.md`, Tests `tests/test_delegation_syntax*.py`; prüfen `scripts/lib/consistency/depth_coherence.py` (read-only).
**Interfaces:** Produces: Flag `subagent-background: always | never` (Default `never`). #1176 nicht anfassen.
- [x] Step 1: Tests (fail): AC-1414-1/-2.
- [x] Step 2: Flag + bedingter Template-Absatz (Capability-Switch, kein Providername).
- [x] Step 3: `tests/test_context_budgets.py` + depth-coherence grün (AC-1414-4/-5).
- [ ] Step 4: [COMMIT] `fix: update opencode background subagent wording (#1414)` (keine Hash-/Render-Artefakte)
**Akzeptanz:** AC-1414-1..5. Delta-Keys: OpenCode-Orchestrator-Entry-File, `_GOLDEN_CORPUS_SHA256`, `standalone/` (falls erfasst), ac01.
**Depends on:** 17, 16.
Hinweis: Voraussetzung ist ein positives Ergebnis von S-O2.
**Befund Task 18 (2026-12-01, HEAD 90eac786, ungecommittet; Fix-Iteration 1 nach Review):** Flag `subagent-background: always` (Opencode, `provider-capabilities.yaml`; fehlender Key = `never`); Render-Flag `SUBAGENT_BACKGROUND_ALWAYS` in `agent_sync._build_provider_vars` aus `get_capabilities(provider)` (kein Providername), registriert in `variables.py`-Conditional-Liste, `standalone.py` (false), `consistency/placeholders.py`. `orchestrator.md`: (1) Absatz "Background-Dispatch (issue #1414)" nur bei Flag: Turn mit Kurzstatus ohne finalen Hand-back erlaubt, finaler Hand-back erst nach den `<background-result kind="subagent">`-Nachrichten ALLER Worker (ein Worker kann mehrere senden), keine Barriere-Behauptung; (2) die widerspruechlichen Saetze (Sync-Call-Vertrag #506 inkl. 'KEINE Completion-Notification', Plattform-Hinweis `run_in_background: false`, Wait-Strategie #1176 'dispatch blocking') sind bei Flag per `{{#unless}}`/`{{else}}` ausgeblendet bzw. ersetzt; keine #1176-Sperrkommentare im Template, Worker-Control-Satz (#1176) bleibt unveraendert. Standalone-Render ist deterministisch (Unless/If-Kette am Zeilenende war hashseed-abhaengig -> auf `{{#if}}{{else}}{{/if}}` umgestellt; 12 Seeds SAME). `delegation-syntax.yaml` Opencode `parallel_pattern`: 'Reports abwarten' statt 'BARRIER: Automatisch'/'Ergebnisse als Array'; stale Kommentar in `provider-capabilities.yaml` korrigiert. **OFFEN/Folgeticket:** `fanout_mechanism: native-batch` + `barrier_collect: true` fuer Opencode widersprechen `subagent-background: always` (blockierender Batch) und wurden bewusst NICHT geaendert (Scope/Architektur #265-Konsistenzregeln) -> Folgeticket-Text: "Opencode fanout_mechanism/barrier_collect auf Background-Semantik umstellen (tool-mediated + Report-Collect)". Tests: `tests/test_delegation_syntax_background.py` (17, parametrisiert ueber alle Provider ohne Flag; Regex-Verbotsliste, delegation-syntax-Text, Provider-Name-Test ueber Ausdruck); Lauf 15 Dateien = 266 passed, 2 rot = erlaubte ac01-Pins; `test_context_budgets` gruen (Reserve >= 0; Opencode/orchestrator 36142, entry-file +224 ggue. Pin). Probe-Delta (tmp_path): 92 Keys, Opencode-Anteil `Opencode/.opencode/agents/orchestrator.md` (+ `Opencode/AGENTS.md` aus Wave 1); kein Claude-Agent-Delta. **Abweichung:** `orchestrator.md`-`version` nicht erhoeht (8.12.5), siehe Task 27/28-Punkt. AC-1414-3 Live-Teil [LIVE-OFFEN]. "BARRIER automatisch" existierte in keinem Template (nur `tests/manual`); jetzt per Regex-Negativtest abgesichert.

### Task 19: #1256-Kommentar + #800-Kommentar (S, junior)
**Files:** Create/Modify `.tmp/comment-1256-audit05.md`, `.tmp/comment-800-1z.md` (Posting-Texte); Posting durch `git`/GitHub-Rolle; Ledger-Eintrag mit Kommentar-URLs.
- [ ] Step 1: #1256-Text mit S-O4-Ergebnis ergänzen; Plugin `MODE` bleibt `observe` (Test: `runtime_gate.py`-Output unverändert, OF-2 = B).
- [ ] Step 2: Kommentar an #1256 und Kommentar an #800 (OF-4 = A) posten.
**Akzeptanz:** AC-1256-1/-2; #800-Kommentar-URL im Ledger.
**Depends on:** 17.

### Task 20: #1411 — Gemini-Surface-Profile (L, senior-developer) — Paket-Schritt 1
**Files:** Modify `config/ai-providers.yaml` (Gemini-Block: `surface-profiles` Map `gemini-cli`/`antigravity` mit Overrides für `bash_tool_name`, `terminal_tool`, `agent-transform.tool-name-map`, `dispatch_tool`, `agent-discovery` (bestehender Bool-Key `:153-173`; Profil `antigravity` = `true`, `gemini-cli` = `false`), Pfade), `config/project-config.schema.json` (`provider-options.Gemini.surface-profile`, Enum `gemini-cli | antigravity`), `config/provider-capabilities.yaml` (Kommentar-Referenzen #854 -> #1411), `scripts/lib/providers.py` (aufgelöste Sicht, generischer Funktionsname gemäß Task 16; Muster `resolve_frontmatter_strip_fields`), Transform-Konsumenten dieser Sicht (`provider_transform.py`), `--validate`-Profil-Konsistenz, Create `docs/adr/<n>-gemini-antigravity-surface-profiles.md` (ADR-B), Tests `tests/test_gemini_profiles.py`.
**Interfaces:** Produces:
- Auswahl-Key `provider-options.Gemini.surface-profile`; Key fehlt -> Output byte-identisch gegenüber dem Stand direkt vor diesem Task (Legacy-Mischzustand); unbekannter Wert -> Sync-Fehler (kein stilles Fallback).
- **Vorrang je Wert:** Profil-Override (`surface-profiles.<profil>`) > Provider-Datei (`provider-tools.yaml` `terminal_tool`, `provider-capabilities.yaml` `dispatch_tool`/Capabilities) > Provider-Block-Default (`ai-providers.yaml` `bash_tool_name`). **"Unset":** ein Profil entfernt einen provider-weit gesetzten Wert nur durch explizites `null` (z.B. `dispatch_tool: null` im Profil `gemini-cli`); fehlender Profil-Key = "erbt".
- **Aufgelöste Sicht:** EINE Funktion (generischer Name aus Task 16, z.B. `resolve_surface_view(...) -> dict`) liefert sie; alle Konsumenten (Transform, `viz`, Tests, `--validate`) lesen NUR diese Sicht; kein Providername im Code (liest generisch `surface-profiles`).
- `agent-discovery`: ohne Profil gilt der Block-Wert unverändert; Profil `antigravity` setzt `true` (`.agents/agents/*.md` + `.agents/mcp_config.json`, Format `antigravity-mcp-json`), Profil `gemini-cli` `false`.
Consumes: Task 7 (Profil `gemini-cli` referenziert `validate-allowed-keys`/`frontmatter_strip_fields`), Task 16 (Resolver-Name).
- [ ] Step 1: Referenz-Render des Gemini-Default direkt vor dem Task erzeugen (isolierter Lauf nach Task 6) und im Handoff ablegen.
- [ ] Step 2: Tests (fail): AC-1411-0 (unbekannt -> Fehler; Key fehlt -> byte-identisch zum Referenz-Render; plus Vorrang- und `null`-Unset-Tests der aufgelösten Sicht), -1 (je ein Test für Profil `antigravity` -> `.agents/agents/*.md`, `.agents/skills`, `.agents/mcp_config.json` und für Profil `gemini-cli` -> `.gemini/agents`, `.gemini/skills` bzw. gemäß 9c, `.gemini/settings.json`), -2 (`agent-discovery: true`), -3, -5 (Provider-agnostic-Test), -6.
- [ ] Step 3: Schema + Resolver (eine Stelle, kein `if provider ==`); Konsumenten auf die Sicht umstellen.
- [ ] Step 4: Profil-Overrides als Daten (Werte kommen in Tasks 21/22 hinzu); `agent-discovery`-Kopplung.
- [ ] Step 5: ADR-B (Doku-URLs + Abrufdatum, AC-1411-4; Profile bündeln Pfade, Tool-Vokabular, Dispatch-Tool; Vorrang-/Unset-Regel).
- [ ] Step 6: Gezielte Tests (isolierter Lauf) grün; git-Status-Check (keine Artefakte).
- [ ] Step 7: [COMMIT] `feat: add gemini surface profiles (#1411)`
**Akzeptanz:** AC-1411-0..6. Delta-Keys: keine im Default-Profil gegenüber dem Stand direkt vor dem Task (Deltas nur in Fixtures mit explizitem Profil).
**Depends on:** 16, 7.
Hinweis: Gemini-YAML-Block fertig (R-19).

### Task 21: #1395 — Gemini-Dispatch-Tool im Orchestrator (M, developer) — Paket-Schritt 2
**Files:** Modify `config/ai-providers.yaml` (Gemini `agent-transform.native-dispatch-tool: inject`), `config/provider-capabilities.yaml` (Gemini `dispatch_tool: "invoke_subagent"`, `dispatch_signature_verified_state`; Profil `gemini-cli` nach S-G2, sonst `dispatch_tool: null` im Profil), `scripts/lib/provider_transform.py` (`_apply_agent_transform` `:745-788`, `_with_native_tools` `:117-131`), `config/provider-tools.yaml` (Gemini-Whitelist `invoke_subagent`; Kommentar `:54-55` korrigieren), `scripts/lib/consistency/fanout_contracts.py` (neue Regel ergänzend `:238-248`), Tests `tests/test_gemini_dispatch_tool.py`, `tests/test_fanout_contracts_dispatch.py`.
**Interfaces:** Produces: Spec-Key `native-dispatch-tool: inject` (entkoppelt von `subagents-allowlist`); Primärrolle (`role == _primary_role`) erhält den Wert der Capability `dispatch_tool` (aus der aufgelösten Sicht, Task 20) in der gemappten `tools:`-Liste (Reihenfolge erhalten, Duplikate verworfen); Gate = Spec-Key + Capability, kein Providername. **Konsistenzregel `fanout.dispatch-tool-missing` (Severity ERROR wie Nachbar `fanout.tool-surface-missing`):** greift AUSSCHLIESSLICH für Provider, deren `agent-transform` `native-dispatch-tool: inject` setzt; dort muss `dispatch_tool` nicht-leer sein, in `native_agent_tools` stehen UND in der Tool-Whitelist (`provider-tools.yaml`) stehen; sonst Finding mit Provider und fehlendem/abweichendem Key. Prädikat "Dispatch-Tool" = Wert des Capability-Keys `dispatch_tool` (nicht "irgendein `native_agent_tools`-Eintrag"). KEIN neues Finding, keine Datenänderung für Claude, Codex, Kimi. Consumes: Task 16 (`dispatch_tool`-Befund), Task 17 (S-G2), Task 20 (Sicht/Profil).
- [ ] Step 1: Referenz-Render (Gemini-Default und Claude/OpenCode/Kimi) direkt vor dem Task erzeugen (isolierter Lauf).
- [ ] Step 2: Tests (fail): AC-1395-1 (`invoke_subagent` in `tools:` des gerenderten Orchestrators, Default/`antigravity`), -2 (Nicht-Primärrollen ohne), -3 (Claude/OpenCode/Kimi byte-identisch zum Referenz-Render), -4 (**Fixture-Provider** mit synthetischen Capabilities/Provider-Config, der `native-dispatch-tool: inject` setzt: je ein Negativtest für fehlendes `dispatch_tool`, nicht in `native_agent_tools`, nicht in Whitelist -> Finding `fanout.dispatch-tool-missing` ERROR; Positivtest vollständig -> kein Finding; **Regressionstest** über die Konsistenzprüfung mit echter Config: Claude, Codex, Kimi ohne neues Finding), -5 (Whitelist, keine WARNING "unknown tool"), -6 (CLI-Profil: belegter Name analog -1 ODER Warnung "dispatch tool unverified", nichts raten).
- [ ] Step 3: Spec-Key + Capability + Injektion; `fanout_contracts`-Regel (nur bei Spec-Key).
- [ ] Step 4: Whitelist + Kommentarkorrektur; Body-Note `define_subagent` unverändert.
- [ ] Step 5: Gezielte Tests (isolierter Lauf) grün; git-Status-Check.
- [ ] Step 6: [COMMIT] `feat: inject gemini dispatch tool into orchestrator (#1395)`
**Akzeptanz:** AC-1395-1..6; AC-1395-7 [LIVE-OFFEN]. Delta-Keys: `tools:` des Gemini-Orchestrators (`generated-file-hashes.json` `.gemini/agents/orchestrator.md`, ac01-Gemini); Claude/OpenCode/Kimi = 0 (R-17).
**Depends on:** 20, 17.

### Task 22: #1171 — Gemini Bash-/Terminal-Vokabular CLI + Antigravity (M, developer) — Paket-Schritt 3
**Files:** Modify `config/ai-providers.yaml` (Profil-Werte: `gemini-cli`: Bash = `run_shell_command` mit Quelle `tool-names.ts` + Retrieval-Datum; `antigravity`: Bash = `run_command` mit URL https://antigravity.google/docs/tools, UNVERIFIED live), `config/provider-tools.yaml` (`terminal_tool`), `scripts/lib/viz.py` (`_get_terminal_tool(provider: str, agent_meta_root: Path | None = None, config: dict | None = None) -> str | None` `:689`; `inject_viz_prompt_block` `:740-754` erhält ebenfalls `config: dict | None = None` und reicht es durch), alle Sync-Aufrufer von `inject_viz_prompt_block` (Liste aus Task 16 Step 4; `config` durchreichen), `scripts/lib/consistency/hook_known_tool_names.py` (nur falls Task 16 Lücke zeigt), `tests/test_gemini_tool_vocabulary_consistency.py`, `tests/test_viz_terminal_tool.py`.
**Interfaces:** Produces: je Profil `bash_tool_name == terminal_tool == tool-name-map["Bash"]`, jeweils aus der AUFGELÖSTEN Sicht (Task 20: Profil > Provider-Datei > Block-Default); `_get_terminal_tool` nutzt die aufgelöste Sicht (neuer optionaler Parameter `config` = Projekt-Config für `provider-options.<P>.surface-profile`; ohne `config` bisheriges Verhalten); Default-Profil unverändert (`code_execution`/`code_execution`/`run_command`), `xfail(strict=True)` bleibt (Grund "Default-Profil, Flip nach #860"); parametrisierter Test für explizite Profile; `code_execution` nur im Default-Profil. Fehlerpfad: Profil unbekannt -> Fehler wie Task 20. Consumes: Task 20, Task 16 (Aufrufer-Liste).
- [ ] Step 1: Referenz-Render direkt vor dem Task erzeugen (isolierter Lauf).
- [ ] Step 2: Tests (fail): AC-1171-1 (parametrisiert aus aufgelöster Sicht, kein Providername), -2, -3 (Default byte-identisch zum Referenz-Render, xfail bleibt), -4 (`viz._get_terminal_tool(provider, agent_meta_root, config)` je Profil und ohne `config` unverändert; `inject_viz_prompt_block` reicht `config` durch — Test über mindestens einen Sync-Aufrufer), -5 (`hook_known_tool_names`-Test grün, beide Namen akzeptiert).
- [ ] Step 3: Profil-Werte + `viz`-Signaturerweiterung + Durchreichen in allen Aufrufern aus Task 16.
- [ ] Step 4: Kommentare je Name als verifiziert/UNVERIFIED mit Quelle + Datum (AC-1171-6).
- [ ] Step 5: Gezielte Tests grün (isolierter Lauf); git-Status-Check.
- [ ] Step 6: [COMMIT] `fix: align gemini shell tool names per profile (#1171)`
**Akzeptanz:** AC-1171-1..6; AG-Namens-Wahrheit [LIVE-OFFEN] (AC-1171-2; S-AG3), blockiert Merge nicht. Delta-Keys: keine im Default-Profil gegenüber dem Stand direkt vor diesem Task (AC-1171-3).
**Depends on:** 21.

### Task 23: #1416 9b/9c/9e — Gemini-Surface (L, senior-developer) — Paket-Schritt 4
**Files:** Modify `scripts/lib/mcp_provider_config.py`, `config/ai-providers.yaml` (MCP-Format-Block `mcp-entry.omit-type`; `skills_dir`/`skills_discovery_dirs`; `tool-name-map`), Tests `tests/test_mcp_provider_config*.py`, `tests/test_gemini_surface*.py`.
**Interfaces:** Produces: Format-Flag `mcp-entry.omit-type: true` (Default `false`; stdio nur `command/args/env`; remote `url`/`httpUrl`/`serverUrl` je Format-Eintrag, kein Providername-Zweig); Skills nach `.agents/skills/`, `.gemini/skills` via Managed-Index bereinigt (Pfad-Teil über Profil, Task 20); Surface-`tool-name-map` (`TodoWrite -> write_todos`), unmapped -> `--validate`-Fehler (löst R-14-Tool-Namen-Annahme aus Task 7; gemeinsames Arbeitspaket "Gemini-Tool-Vokabular" mit Tasks 21/22, ein Owner). Consumes: Tasks 20-22.
- [ ] Step 1: Tests (fail): AC-1416-1/-2/-3.
- [ ] Step 2: 9b, 9c, 9e implementieren; AG-Namen als UNVERIFIED markieren.
- [ ] Step 3: Gezielte Tests (isolierter Lauf) + `tests/test_antigravity_hooks_registration.py` grün; git-Status-Check.
- [ ] Step 4: [COMMIT] `feat: align gemini surface mcp skills and tool names (#1416)`
**Akzeptanz:** AC-1416-1..3; -6 [LIVE-OFFEN]. Delta-Keys: Gemini-Settings/Skills (`.agents/skills`-Pfadwechsel), Gemini-Agent-Tools (9e).
**Depends on:** 22.

### Task 24: #1412 Gemini-Teil (M, developer) — Paket-Schritt 5
**Files:** Modify `config/provider-capabilities.yaml`, Konsumenten von `runtime_gate`, Test `tests/test_provider_capabilities_surface.py`.
**Interfaces:** Produces: additiver Key `runtime-gate-by-surface` (Map Surface -> Wert; Antigravity: hook; CLI: none/advisory), Fallback auf `runtime_gate`; Surfaces entsprechen den Profilen aus Task 20.
- [ ] Step 1: Test (fail) AC-1412-3. Step 2: Implementierung. Step 3: `--validate`-Zeile je Provider weiter grün (AC-1412-4; isolierter Lauf).
- [ ] Step 4: [COMMIT] `feat: add per-surface runtime gate data (#1412)`
**Akzeptanz:** AC-1412-3; AC-1412-4 weiter grün. Delta-Keys: keine.
**Depends on:** 23.

### Task 25: Wave-2 serielle Testwelle / Gate (M, tester)
**Files:** Read-only.
- [ ] Step 1: Gezielte Wave-2-Tests + `tests/test_context_budgets.py` (Reserve >= 0, sonst STOPP) + `tests/test_antigravity_hooks_registration.py` + `tests/test_gemini_tool_vocabulary_consistency.py` (xfail strict für Default bleibt, Profil-Tests grün) + Konsistenzprüfung-Regression (Claude/Codex/Kimi ohne neues `fanout.dispatch-tool-missing`) + Provider-Agnostik-Test (Freigabe Orchestrator; sync nach Verfahren (a)/(b) aus Task 6). Erlaubt rot: Hash-Pins gemäß Gate-Tabelle Welle 2.
- [ ] Step 2: Delta-Ledger gegen Dry-run-Diff prüfen (Gemini-Orchestrator-`tools:` erwartet; Claude/OpenCode/Kimi-Delta nur wie dokumentiert: OpenCode-Orchestrator durch #1414); Haupt-Repo frei von Hash-/Render-Artefakten (git-Status-Check durch `git`-Agent).
- [ ] Step 3: Ledger-Update Tasks 16-24.
**Akzeptanz:** Nur erlaubte Hash-Pins rot; AC-X-3 ohne Neutreffer; Delta-Ledger vollständig; keine Artefakte committed.
**Depends on:** 18, 19, 24.

---

# Wave 3 — Rebaseline und Abschluss (seriell, EIN Owner: senior-developer)

### Task 26: W3-Task-0 — Referenzen + Freeze (S, junior)
**Files:** Read-only.
- [ ] Step 1: Lage der Hash-Artefakte verifizieren (`standalone/` Datei-Liste, `_GOLDEN_CORPUS_SHA256` `tests/test_project_context_injection_render.py:950/:990`, `test-env-baseline` R-12).
- [ ] Step 2: Bestätigen: alle Wave-1/2-Arbeit auf `feat/harness-compat-wave`, Render-Stand eingefroren, keine Hash-/Render-Artefakte bisher committet (kein Merge nach `main` bis Task 29).
**Akzeptanz:** Artefakt-Liste (8 Zeilen Rebaseline-Plan) mit Ist-Pfaden.
**Depends on:** 25.

### Task 27: Dry-run-Diff Hash-Artefakte (M, developer)
**Files:** Read-only; Output `.tmp/rebaseline-dryrun.md`.
- [ ] Step 1: `scripts/rebaseline.py` (Pipeline `rebaseline_pipeline.py`) im Dry-run; Deltas gegen Vereinigung der Task-Delta-Keys prüfen.
- [ ] Step 2: Unerwartete Deltas (u.a. jedes Claude-Render-Delta, jedes Delta von #1171/#1411 im Default-Profil) -> STOPP, Fehler statt Rebaseline.
**Akzeptanz:** Delta-Liste == erwartete Schlüssel (`--expect-key` je Schlüssel); unerwartete Deltas = 0.
**Depends on:** 26.
**Offener Punkt aus Task 18 (User-Entscheidung noetig):** `agents/1-generic/orchestrator.md` wurde in Task 18 inhaltlich geaendert, die `version` aber NICHT erhoeht (>= 8.12.6 noetig). Ein Bump aendert die Version in ALLEN Provider-Renders/Goldens (Claude-Delta = unerwartet) und kollidiert mit der Vorgabe 'kein Bump ohne #1390-Entscheidung'. Vor dem Commit liefert `--validate` voraussichtlich `ERROR frontmatter.version-bump`. Entscheiden: Bump in Task 28 mit zusaetzlichen Version-Pin-Keys (Claude-Version-Zeile als erwarteter Delta) ODER bewusste Ausnahme.

### Task 28: Einmaliges Rebaseline (L, senior-developer)
**Files:** Modify `tests/fixtures/ac01-baseline/hashes.json`, `tests/test_project_context_injection_render.py` (`_GOLDEN_CORPUS_SHA256`), `standalone/`-Baselines, `.meta-config/generated-file-hashes.json`, gerenderte Outputs (erst hier), `.meta-config/rebaseline-log.jsonl` (Append, ein Eintrag), optional `tests/fixtures/test-env-baseline/hashes.json` (nur bei Befund); Version-Pins nur falls Template-Versionen bumpen (kein Bump ohne #1390-Entscheidung). **Task 18 (#1414): orchestrator.md-Version-Bump >= 8.12.6 als expliziter Punkt (Konflikt mit der #1390-Regel, User-Entscheidung noetig; siehe Task 27).**
**Interfaces:** Consumes: Task 27 Delta-Liste.
- [ ] Step 1: `scripts/rebaseline.py` mit `--expect-key` je erwartetem Schlüssel ausführen (ein Lauf).
- [ ] Step 2: Genau ein Log-Eintrag in `rebaseline-log.jsonl`.
- [ ] Step 3: [COMMIT] `chore: rebaseline harness compat wave` (separat, Hash-Artefakte/Outputs).
**Akzeptanz:** `rebaseline-log.jsonl` +1 Eintrag; Hash-Dateien nur erwartete Änderungen.
**Depends on:** 27.

### Task 29: Abschluss-Verifikation (M, tester)
**Files:** Read-only.
- [ ] Step 1: `python3 scripts/sync.py --validate` grün; Gesamt-Testsuite grün, KEIN Test rot (AC-X-1; Freigabe Orchestrator).
- [ ] Step 2: AC-X-2/-3 prüfen; offene Live-AC (AC-1418-6, AC-1412-5, AC-1413-5, AC-1416-6, AC-1395-7, AC-1171-2 AG-Name) als "offen, nicht merge-blockierend" vermerken; S-AG3 [LIVE-OFFEN].
- [ ] Step 3: Folgeticket-Entwürfe (Texte, kein Anlegen): Claude-/OpenCode-Frontmatter-Allowlist (OF-10 = B), ggf. S-O4-Enforce, Default-Profil-Flip nach #860.
- [ ] Step 4: Ledger finalisieren; Merge `feat/harness-compat-wave` -> `main` erst jetzt durch `git`-Agent (nach manueller Merge-Bestätigung; Archiv-Trigger `plan-complete`).
**Akzeptanz:** AC-X-1..3 erfüllt; Liste offener Live-AC dokumentiert.
**Depends on:** 28.

---

## Task-Übersicht (Parallel-/Serialisierung, Aufwand)
| Wave | Tasks | Anzahl | Parallel | Aufwand-Hinweis |
|---|---|---|---|---|
| 0 | 1-5 | 5 | seriell | 4xS + 1xM |
| 1 | 6-15 | 10 | Task 7 allein zuerst; P1 = {8, 9, 10, 11} (max 4) nach 7; P2 = {12, 13} nach P1; Task 14 nach 13; Task 15 seriell | 2xL (7, 10), 5xM, 3xS |
| 2 | 16-25 | 10 | seriell (Paket 20 -> 21 -> 22 -> 23 -> 24 durch einen Owner) | 2xL (20, 23), 5xM, 1xS (19), Testwelle |
| 3 | 26-29 | 4 | seriell | 1xL, 2xM, 1xS |
Gesamt: 29 Tasks.

## Assumptions
- Spec rev 3.5 ist freigegeben (2026-12-01); alle OF-1..OF-12 sind am 2026-12-01 entschieden (siehe Entscheidungsstand).
- Der Kanal `frontmatter_strip_fields` erhält die Provenance ohne neuen Code (`build_frontmatter` `:273-290`); Task 6/7 bestätigen per Test, sonst Eskalation.
- Capability-Key `dispatch_tool` ist laut Spec bisher nur Datenkey (nicht ausgewertet); Task 16 bestätigt per Grep, sonst wird Task 21 angepasst.
- S-G2 kann negativ ausgehen (CLI-Dispatch-Tool unbelegt): dann bleibt das Profil `gemini-cli` ohne `dispatch_tool` (`null`) + Warnung (kein Raten, AC-1395-6) — kein Blocker.
- Der Name der aufgelösten-Sicht-Funktion ist OFFEN (generisch, kein Providername; Vorschlag `resolve_surface_view`, Spec-Vorschlag `resolve_gemini_surface_view`); Task 16 entscheidet.
- Lokale `opencode` v2.4.2 für S-O2/S-O4 verfügbar; sonst Tasks 18/19 (Teil #1256) blockiert.
- #1416 9a/9f in Wave 1 (Tasks 13/14), da Spec sie keiner Welle zuordnet.
- `/var/tmp` ist keine Hook-Schreibwurzel (nur Projektwurzel + `.tmp/`); Isolation erfolgt über pytest `tmp_path` unter `--basetemp` (Verfahren a) oder Lauf im Repo mit Verwerfen der Artefakte durch den `git`-Agenten (Verfahren b). Task 6 legt fest, welches Verfahren je Task-Typ gilt, und klärt für Spikes den Ancestor-Discovery-Befund von `opencode` unter `.tmp/`.

## Self-Review
- Jeder Task mappt auf genau eine Tier-/Rolle (junior/developer/senior-developer/tester); Akzeptanzkriterien referenzieren AC-IDs der Spec rev 3.5 (messbar).
- Parallelgruppen P1 {8,9,10,11} und P2 {12,13} dateidisjunkt (Task 10/12 teilen `project.yaml` -> 12 nach 10; Task 10/7 teilen `project-config.schema.json` -> 10 nach 7; Task 14 nach 13). Wave 2 ist seriell, weil `config/ai-providers.yaml`, `provider-capabilities.yaml`, `provider_transform.py`, `providers.py` mehrfach berührt werden; mit `check_plan_file_overlap` vor Start prüfen.
- `config/ai-providers.yaml` Owner Wave 1: Task 7, dann Task 14; Wave 2: Dev A (Tasks 20-23); `config/provider-capabilities.yaml` Owner Wave 1: Task 13, Wave 2: Übergabe an Tasks 18/20/21/24 seriell.
- `pipeline_stages` deckt die `implement`-Stage ab; weitere `plan-driven`-Stages der Zielpipeline gegen `config/role-defaults.yaml` abgleichen (offen).
- Genau ein Rebaseline (Task 28); Wave 1-2 committen keine Hash-/Render-Artefakte; Test-Gate je Welle + Integrationsbranch statt Merge nach `main` (R-16); keine Schreibzugriffe außerhalb Projektwurzel/`.tmp/` (außer pytest-basetemp).
- Effort: siehe `effort-estimator` (Textreferenz, keine eigene Schätzung).

**Re-Planning:** Nach jeder Welle Annahmen, Reihenfolge, Zeilenreferenzen und Delta-Key-Listen neu prüfen (Task 0 der Folgewelle); S-G2-Ergebnis kann Task 21 ändern; Plan nicht als eingefroren behandeln.
