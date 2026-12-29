---
pipeline_stages:
  implement: 1          # Stage `implement` (plan-driven) -> Schritt 1 = Task 1 (Agent: senior-developer); Tasks 1-8 sind der PR-Umfang von #1427
status: umgesetzt
date: 2026-12-05
klasse: L
branch: fix/shared-skills-1427-2026-12-05
base-commit: 06360472d81549387b3a98e165f5606a21dc746b
issue: "#1427"
spec-id: SPEC-shared-skills-1427
closes:
  - "#1427"
---

# Shared `.agents/skills` Between Gemini and Codex (#1427) — Implementation Plan

> Status: geplant (2026-12-05). Spec: `docs/specs/2026-12-05-1427-shared-skills-spec.md`
> (`Status: APPROVED`, Revision 3). Branch `fix/shared-skills-1427-2026-12-05`,
> Basis `06360472d81549387b3a98e165f5606a21dc746b`.
>
> **Sequencing (bindend):** Dieser PR muss **vor #1432** (Gemini-Default-Profil-Flip)
> gemergt werden. Sonst macht der Flip die Schreib-Kollision zum Default
> (read-time Drift + last-writer-wins), und AC-1427-1 gilt nur noch für
> `antigravity`, nicht mehr für den ausgelieferten Standard. Kein Merge von #1432
> gegen einen Branch ohne diesen Fix.

**Goal:** Zwei Provider, die sich eine aufgelöste `skills_dir` teilen, rendern die
kollidierenden Lazy-Rule-Bodies **byte-identisch** (A), und `--validate` meldet jede
künftige Divergenz als `shared-skills-conflict`-ERROR (C). Der Regel-Renderer wird zu
einer reinen Funktion von `(provider, config, provider entry, capabilities)`, damit der
Gate dem Writer nicht hinterherlaufen kann.

**Architecture:** Vier Schichten, strikt von unten nach oben: (1) pfadbasierter
Shared-Target-Prädikat `shared_skills.py` (keine Provider-Literale, nur
Pfad-Gleichheit); (2) ein einziger Render-Seam `render_skill_channel_bodies` in
`rules.py`, aus dem der Writer nur noch schreibt und den der Gate unverändert aufruft;
(3) ein `Severity.ERROR`-Gate in `--validate`, das über `ctx.variables`/`ctx.active_set`
denselben Variablen-Bundle sieht wie der Writer; (4) ein Guard-Test, der aufgelöste
Pfade statt der Roh-Registry sweept. Der Tier-Bundle-Umzug in `_merged_rule_vars` ist
die Voraussetzung dafür, dass (3) überhaupt sehen kann, was (2) schreibt.

**Tech Stack:** Python 3.9 (Stdlib + PyYAML), pytest (`--basetemp` außerhalb des
Trees), `scripts/sync.py` als CLI, `scripts/rebaseline.py` als Rebaseline-Helper,
YAML-Registry/-Presets, Markdown-Regelquellen.

**Spec:** docs/specs/2026-12-05-1427-shared-skills-spec.md

**Issue:** #1427    **Status:** geplant
**Branch:** fix/shared-skills-1427-2026-12-05
**Base:** 06360472d81549387b3a98e165f5606a21dc746b

**Spec-ID (Trace-Anker):** `SPEC-shared-skills-1427`

**Estimated effort:** `effort-estimator` (Textverweis, keine eigene Schätzung) — Klasse
L, 14 Spec-Dateien plus ein abgeleiteter Golden-Digest. Kritischer Pfad ist Task 2
(Tier-Umzug, Blast Radius über 8+5 Testdateien) und Task 8 (Rebaseline-Diff-Gate), nicht
Task 1. Tasks 1, 6, 7 sind vom Rest entkoppelt und parallelisierbar.

**Assumptions:**

1. `python3 scripts/sync.py --check` ist auf `06360472` Exit 0. Wenn nicht: Baseline
   rot, **STOP** und Meldung — kein Rebaseline auf rotem Stand.
2. Das Self-Host-Repo hat **kein** Shared-Target (`.meta-config/project.yaml:6-9`:
   Claude, Opencode, Gemini; kein `surface-profile`, kein Codex). Der In-Repo-Sync
   beweist daher Byte-Identität nur für die privaten Verzeichnisse; die
   Shared-Pair-Gleichheit beweist ausschließlich der Scratch-/Matrix-Render aus Task 4
   (T2).
3. `.claude/*`, `.gemini/`, `.opencode/` sind gitignored (`.gitignore:13,15,32,35`), ihre
   generierten Skill-Bodies erscheinen also **nicht** im CI-Drift-Gate. Getrackt und
   damit drift-relevant sind `.meta-config/generated-file-hashes.json`,
   die AC-01-Fixture und jeder Fall, in dem der Body doch in `AGENTS.md`/`CLAUDE.md`
   leckt (unter `rules-preset: lazy` darf er das nicht — Task 8 prüft es).
4. `tests/fixtures/ac01-baseline/hashes.json` liegt **innerhalb** des
   `_FIXTURE_TREES["ac01-baseline"]`-Digests (`tests/test_opencode_v2_surface.py:5623-5635`),
   also ändert Task 8 zusätzlich genau **ein** Digest-Literal. Weicht ein zweiter
   Digest ab, ist das ein Befund und kein Rebaseline.
5. Kein Provider-Literal in neuem Code: `tests/test_provider_agnostic_dispatch.py:276,363`
   sind unverändert grün (AC-1427-5).

**Re-planning:** Nach Task 2 prüfen, ob die 8 Re-Verify-Dateien wirklich unverändert
sind (empirisch, nicht laut Spec-Liste). Nach Task 4 prüfen, ob T2 im Scratch-Render
wirklich grün ist, ohne den Gate. Nach Task 8 prüfen, ob der Diff exakt die 12 Hashes
+ 1 Digest umfasst. Nach jedem Task: Annahmen (1)-(5) gegen den Baum prüfen, Plan
anpassen statt einfrieren.

## Global Constraints

- **Scope geschlossen:** die 14 Spec-Dateien plus fünf begründete Zusätze:
  `tests/test_shared_skills_targets.py` (T1 — Unit-Sitz des neuen Moduls),
  `tests/test_skill_channel_write_text.py` (IC-6 ist ohne eigenen Test nicht prüfbar),
  `tests/test_rules_skill_channel.py` (T3-Renderer-Parität; die Spec listet die Datei
  unter „tier unchanged, kein Edit erwartet" — der Edit ist trotzdem nötig, weil der
  Renderer dort importiert und geprüft wird),
  `tests/test_runtime_gate_wiring.py` (T2 — von der Spec als „Additional verification
  duty" benannt) und `tests/test_opencode_v2_surface.py` (abgeleiteter Golden-Digest,
  Annahme 4). Das sind 19 deklarierte Dateien, dazu `tests/test_shared_skills_wiring.py`
  (im T5-Review ergänzt: die Spec vergibt T14 die `variables`-Plumbing-Note und §C1.7
  verbietet `None` als Gate-Aufruf), die Plan- und Spec-Dokumente sowie eine von
  `scripts/rebaseline.py` angehängte Zeile in `.meta-config/rebaseline-log.jsonl`
  (dokumentiert in `docs/howto/rebaseline.md`, Präzedenz `fab3f7aa`) — zusammen 23
  Einträge, davon 20 Code-/Config-/Test-Dateien. Kein `config/ai-providers.yaml`, kein
  `config/provider-capabilities.yaml`, kein `sync_pipeline.py`-`provider_variables`, kein
  `.meta-config/context-hashes.json`, kein `VERSION`/`CHANGELOG.md`, keine
  Golden-Fixtures `slimming-golden`/`compact-golden`.
- **Ein Renderer, zwei Nutzer:** `render_skill_channel_bodies` schreibt **nichts** und
  emittiert **keine** Log-Action. Nur `write_skill_channel_text` schreibt. Der Gate ruft
  ausschließlich den Renderer, nie das Dateisystem des Zielprojekts (ADR-4).
- **Ein Seam:** Die Discovery-Auflösung existiert genau einmal,
  `_effective_entry_for_render(pc)` (IC-9). Weder `resolve_skills_targets` noch der
  Renderer noch der Gate lösen ein zweites Mal auf.
- **Gate-Parameter sind Pflicht:** `variables` = `ctx.variables`,
  `active_set` = `ctx.active_set`. `None` ist kein gültiger Gate-Aufruf (sonst literal
  `{{A2A_MAX_DEPTH}}`/`{{A2A_T_SIZE_LIMIT}}`, §C1.3 der Spec).
- **Tier-Bundle-Umzug nur in `_merged_rule_vars`:** niemals in `provider_variables`, nie
  im Overlay. Das A2.1-Overlay liegt **nach** `_merged_rule_vars` und **innerhalb** des
  Renderers.
- **Rollback-Regel (Spec §Rollback):** A2.1-Overlay und §A2.2-Tier-Bundle nur **gemeinsam**
  oder **gar nicht** zurücknehmen. Overlay ohne Bundle ist sicher und sichtbar (T15),
  Bundle ohne Overlay ist die stille Falsch-Negativ-Klasse.
- **TDD-Reihenfolge:** je Task Test zuerst rot, dann implementieren, dann grün, dann
  Commit. Rot-Beleg im Task protokollieren.
- **pytest-basetemp außerhalb des Trees:** jeder Aufruf mit
  `--basetemp=/tmp/opencode/pytest-1427-<task>-<phase>`; pro Parallelgruppe ein eigenes
  Verzeichnis. Ein Basetemp im Repo ist verboten (ADR-03, `docs/RELEASE_GATES.md:463`).
- **Commits:** Conventional Commits, Englisch, Imperativ, ≤ 72 Zeichen, kein BOM
  (Subject ab Byte 0 mit dem Typ). `git add` nur mit expliziten Pfaden; Secret-Scan vor
  jedem Commit, ein Finding blockiert. Push/Tag/Branch ausschließlich `git`-Rolle.
- **Kein `isolation: "worktree"`**; Arbeit direkt im Ausführungsverzeichnis.

## File Structure

```
scripts/lib/
  shared_skills.py                     Create   IC-1..IC-3 + IC-9 (T1)
  rules.py                             Modify   Tier-Bundle (T2), Render-Extraktion (T3), Overlay (T4)
  skill_channel.py                     Modify   write_skill_channel_text extrahiert (T3)
  consistency/shared_skills.py         Create   CHECK_SHARED_SKILLS + check_shared_skills_conflict (T5)
  cli_commands.py                      Modify   --validate-Verdrahtung mit ctx.variables/ctx.active_set (T5)
rules/1-generic/
  lifecycle-tasks.md                   Modify   provider-neutrale Zeile 3 (T4)
config/
  rules-presets.yaml                   Modify   neutrale lifecycle-tasks skill-description (T4)
tests/
  test_shared_skills_targets.py        Create   IC-1..3,9 + T10 (T1)
  test_runtime_gate_wiring.py          Modify   Tier-Bundle ohne Caller-Bundle (T2)
  test_rules_skill_channel.py          Modify   Renderer-/Writer-Parität, T14-Vorstufe (T3)
  test_skill_channel_write_text.py     Create   IC-6 Log-Zeilen byte-identisch (T3)
  test_shared_skills_conflict.py       Create   T2 (T4), erweitert um T1,T3-T5,T9,T11-T16 (T5)
  test_rule_variables.py               Modify   T8 invertiert, T7 Preset-Description (T4)
  test_provider_hooks_config.py        Modify   aufgelöster Sweep + _DOCUMENTED_SHARED_PATHS (T6)
docs/providers/
  multi-provider.md                    Modify   geteiltes Skills-Verzeichnis + Default-Caveat (T7)
  codex.md                             Modify   Querverweis auf Gemini/antigravity (T7)
.meta-config/
  generated-file-hashes.json           Modify   3 Keys (T8)
tests/fixtures/ac01-baseline/
  hashes.json                          Modify   9 Keys (T8)
tests/
  test_opencode_v2_surface.py          Modify   1 _FIXTURE_TREES-Literal (T8, abgeleitet)
```

## Ownership-Matrix

| Datei | Task | Konflikt |
|---|---|---|
| `scripts/lib/shared_skills.py` | T1 | exklusiv |
| `tests/test_shared_skills_targets.py` | T1 | exklusiv |
| `tests/test_runtime_gate_wiring.py` | T2 | exklusiv (nur T2; die übrigen Tests der Datei bleiben unverändert) |
| `scripts/lib/rules.py` | T2, T3, T4 | **kollidierend → strikt sequenziell** |
| `tests/test_provider_hooks_config.py` | T6 | exklusiv |
| `docs/providers/multi-provider.md`, `docs/providers/codex.md` | T7 | exklusiv |
| `scripts/lib/skill_channel.py` | T3 | exklusiv |
| `tests/test_rules_skill_channel.py` | T3 | exklusiv |
| `tests/test_skill_channel_write_text.py` | T3 | exklusiv |
| `rules/1-generic/lifecycle-tasks.md`, `config/rules-presets.yaml`, `tests/test_rule_variables.py` | T4 | exklusiv |
| `tests/test_shared_skills_conflict.py` | T5 (Create) | exklusiv (T5 legt die Datei an; kein anderer Task schreibt sie) |
| `scripts/lib/consistency/shared_skills.py`, `scripts/lib/cli_commands.py` | T5 | exklusiv |
| `.meta-config/generated-file-hashes.json`, `tests/fixtures/ac01-baseline/hashes.json`, `tests/test_opencode_v2_surface.py` | T8 | exklusiv |

**`scripts/lib/rules.py` — hunk-disjunkte Absicht, damit ein Reviewer die Grenze sieht:**

| Task | Hunk-Bereich | Absicht |
|---|---|---|
| T2 | `_merged_rule_vars` (Signatur `:239-248`, Rumpf-Ende `:344-358`) | nur `provider_config`-Kwarg + Tier-Bundle-Update. **Keine** Änderung an `sync_embedded_rule_files`/`sync_rules`. |
| T3 | `sync_embedded_rule_files` (`:491-593`) | nur Aufspaltung in `render_skill_channel_bodies` + Thin-Writer; Rumpf der `_merged_rule_vars`-Aufrufe unverändert. |
| T4 | `render_skill_channel_bodies` (neu aus T3) | nur das 4-Zeilen-Overlay nach `_merged_rule_vars`. |

T2, T3, T4 werden **nie** parallel dispatcht, auch nicht teilweise. Ein Reviewer, der
in T3 einen `GATE_*`-Eintrag oder in T4 eine Signaturänderung sieht, lehnt ab
(Hunk-Grenze verletzt).

## Barrier-Gruppen

| Gruppe | Tasks | Begründung |
|---|---|---|
| G1 (parallel) | T1 ∥ T6 ∥ T7 | Datei-Disjunktheit geprüft; T6 liest **kein** neues Modul aus T1 (nur `surface_view.apply_surface_profiles`, `sync_pipeline.resolve_discovery_paths`, `config/ai-providers.yaml`), T7 ist docs-only, T1 legt nur ein neues Modul an, das noch niemand importiert. |
| G2 | T2 | allein: der Blast-Radius-Nachweis braucht einen ruhigen Tree und einen eigenen Render-Snapshot (keine parallelen Schreiber/Pytest-Läufe). |
| G3 | T3 | hängt an T2 (Tier-Bundle) und T1 (Seam). |
| G4 | T4 | hängt an T3 (Renderer) und T1 (Prädikat). |
| G5 | T5 | hängt an T1, T3, T4. |
| G6 | T8 | hängt an T4 (einzige Content-Änderung, die Hashes bewegt); muss der letzte Commit sein. |

**Strikt geordnet:** T1 → T4 → T5, T2 → T3 → T4, T4 → T8. T1 kann nur deshalb parallel
zu T6/T7 laufen, weil T6 nichts aus T1 importiert — wenn der Implementer diese Annahme
nicht bestätigt (z. B. weil er den Sweep gegen `shared_skills` schreiben will), fällt
T6 in G3 und verliert die Parallelität, ohne den Plan zu brechen.
`max-parallel-agents` bleibt die Obergrenze; G1 ist die einzige Gruppe mit > 1 Task.

## Übersicht

| # | Task | Agent | Depends on | Acceptance criteria |
|---|---|---|---|---|
| 1 | T1 — Prädikat und Seam `shared_skills.py` | senior-developer | — | neue Testdatei grün; Shared-Pfad `.agents/skills -> [Codex, Gemini]`; `--check`/`--validate` Exit 0; kein Import in `rules.py` |
| 2 | T2 — Tier-Bundle in `_merged_rule_vars` | senior-developer | — | Render-Snapshot-Diff leer; 9+5 Re-Verify-Dateien vor/nach identisch; `GATE_*` auch bei `variables=None` |
| 3 | T3 — ein Render-Seam + Thin-Writer | senior-developer | 1, 2 | Render-Snapshot-Diff leer; Renderer-Dict == Datei-Bytes; keine Log-Action aus dem Renderer |
| 4 | T4 — Neutralisierung (Overlay, Regeltext, Description) | senior-developer | 1, 3 | zwei kollidierende Stems byte-identisch, kein `{{` im Body; invertierter `test_rule_variables` grün |
| 5 | T5 — Gate `shared-skills-conflict` in `--validate` | senior-developer | 1, 3, 4 | T1-T5/T9/T11-T16 grün; T12 und T15 beweisen die Ursache; `--validate` Exit 0 im Self-Host |
| 6 | T6 — Guard-Test-Blindstelle (aufgelöster Sweep) | tester | — | Kollisionsmenge gemessen; drei Fehlerrichtungen belegt; `_COLLISION_PATH_KEYS` unverändert |
| 7 | T7 — Doku der geteilten Ownership (AC-4) | technical-writer | — | sieben D1-Punkte auffindbar; Default-Caveat im Text; kein toter Datei:Zeile-Verweis |
| 8 | T8 — Rebaseline 12 Keys + 1 Digest, CI-Parität | senior-developer | 4 | Diff = exakt 3 + 9 Keys + 1 Digest; Drift-Gate leer; `--fail-on-p0` und `--validate` Exit 0 |

## Verifikationskommandos (gelten für alle Tasks)

```bash
cd /home/hermes/repos/agent-meta/.tmp/worktrees/1427
export PYTEST_BASETEMP=/tmp/opencode/pytest-1427

# 1) gezielte Tests (Basetemp ausserhalb des Trees, pro Task eigenes Suffix)
python3 -m pytest -q tests/test_shared_skills_targets.py --basetemp=$PYTEST_BASETEMP-t1-red

# 2) Drift (read-only, darf nur den erwarteten Task-Diff zeigen)
python3 scripts/sync.py --check

# 3) Repo-weite Konsistenz inkl. neuem Gate
python3 scripts/sync.py --validate

# 4) CI-Paritaet (Task 8, und vor jedem Push). ACHTUNG: --fail-on-p0 ist ein
#    SCHREIBENDER Sync (nur der Exit-Code ist opt-in), kein Mess-Schritt --
#    Reihenfolge wie in .github/workflows/validate.yml:137-152.
python3 scripts/sync.py --fail-on-p0
python3 scripts/sync.py
test -z "$(git status --porcelain -- . ':(exclude).meta-config')" && echo "DRIFT-GATE: OK"
python3 scripts/sync.py --validate

# 5) Render-Snapshot fuer Byte-Identitaet (T2/T3/T4; schreibt nur gitignorierte Pfade)
python3 scripts/sync.py --init > /tmp/opencode/1427-sync-t3.log 2>&1
find .claude/skills .gemini/skills .opencode/skills -name 'SKILL.md' | sort \
  | xargs sha256sum > /tmp/opencode/1427-render-t3-before.txt
diff -u /tmp/opencode/1427-render-t3-before.txt \
        /tmp/opencode/1427-render-t3-after.txt
```

`--check` ist ein Lese-Pfad (erzwingt Dry-Run) und `--validate` schreibt nicht in
den Projekt-Render (nur `sync.log`); `--init`, `--fail-on-p0` und der Plain-Sync
schreiben dagegen den vollen Provider-Render plus die `.meta-config`-Sidecars.
Kein Provider-Literal in neuen Assertions.

> **Correction (post-implementation, review finding #1474):** die früheren
> Fassungen dieses Blocks stellten `--fail-on-p0` in Schritt 4 als CI-Paritäts-
> *Messung* vor den schreibenden Sync und behaupteten, `--check` und `--validate`
> seien die einzigen Lese-Pfade. Beides war irreführend: `--fail-on-p0` ist ein
> Modifier auf dem Plain-Sync (`scripts/sync.py:455`), der ausschließlich den
> Exit-Code ändert und den vollen Schreibpfad durchläuft. Die Reihenfolge oben
> entspricht jetzt exakt `validate.yml` (Generate → Drift-Gate → `--validate`)
> und `sync.py --validate` steht wieder im Rezept.

---

### Task 1: `scripts/lib/shared_skills.py` — Prädikat und Seam (fundament, verhaltensneutral)

**Files:**
- Create: scripts/lib/shared_skills.py
- Create: tests/test_shared_skills_targets.py

**Interfaces:** Produces `resolve_skills_targets(config: dict, provider_config: dict, agent_meta_root: Path) -> dict[str, str]` (IC-1), `shared_skills_dirs(targets: Mapping[str, str]) -> dict[str, list[str]]` (IC-2), `skills_dir_is_shared(targets: Mapping[str, str], provider: str) -> bool` (IC-3), `_effective_entry_for_render(pc: dict) -> dict` (IC-9). Consumes `providers.resolve_providers(config, provider_config)` (`scripts/lib/providers.py:904`), `providers.load_providers_config` (`:348`), lazy `sync_pipeline.resolve_discovery_paths` (`scripts/lib/sync_pipeline.py:437-466`).

**Agent:** senior-developer
**Depends on:** —

- [x] Step 1: Tests schreiben (rot) in `tests/test_shared_skills_targets.py`:
  `test_shared_skills_dirs_returns_only_two_plus_claimants` (T3-Form),
  `test_single_provider_is_not_shared` (T4-Form: `{"ai-providers": ["Codex"]}` →
  `skills_dir_is_shared` False), `test_partially_migrated_registry_is_order_independent`
  (T10: `{Codex: resolved, Gemini: raw}` == `{Codex: resolved, Gemini: resolved}`,
  zusätzlich umgekehrte Reihenfolge), `test_provider_claiming_one_path_twice_counts_once`,
  `test_malformed_input_never_raises` (`None`, `[]`, `{"Gemini": "x"}`, fehlendes
  `skills_dir`), `test_effective_entry_for_render_is_idempotent` (zweifach angewandt ==
  einfach), `test_effective_entry_for_render_returns_non_mapping_unchanged`.
- [x] Step 2: Rot belegen:
  `python3 -m pytest -q tests/test_shared_skills_targets.py --basetemp=$PYTEST_BASETEMP-t1-red`
  (erwartet `ModuleNotFoundError`/`ImportError`).
- [x] Step 3: Implementieren. Regeln aus Spec §A1 wörtlich: (a) effektive
  Provider-Menge über `resolve_providers` (nicht `is_provider_active` allein), `[]` bei
  `TypeError`/`ValueError`; (b) **jeder** Eintrag wird selbst über
  `resolve_discovery_paths` aufgelöst, der Caller-Eintrag ist **nicht** autoritativ
  (Partiell-Migration-Falle `sync_pipeline.py:861-862`), Lazy-Import im Funktionsrumpf;
  (c) `skills_dir` fehlend/leer → Eintrag überspringen; (d) `shared_skills_dirs` nur bei
  ≥ 2 verschiedenen Providern, Provider-Liste sortiert; (e) unbekannter Provider →
  `False`; (f) nie werfen; (g) kein Modul-Cache. `_effective_entry_for_render(pc)` ist
  der **einzige** Auflösungs-Seam (IC-9), non-mapping → unverändert zurück.
- [x] Step 4: Grün + Neutralitätsbeweis:
  `python3 -m pytest -q tests/test_shared_skills_targets.py --basetemp=$PYTEST_BASETEMP-t1-green`,
  dann `grep -rn "shared_skills" scripts/` → **nur**
  `scripts/lib/shared_skills.py` (kein Import in `rules.py`/`cli_commands.py`); dieser
  Nachweis ist die Zusicherung „noch kein Verhalten geändert".
- [x] Step 5: `python3 scripts/sync.py --check` (Exit 0, kein Diff) und
  `python3 scripts/sync.py --validate` (Exit 0).
- [x] Step 6: Commit `feat(sync): add shared skills target predicate`.

**Acceptance:** Neue Testdatei grün; `resolve_skills_targets` liefert für
`{Codex: raw, Gemini: raw}` mit `antigravity` genau einen Shared-Pfad
`.agents/skills -> ["Codex", "Gemini"]`; `--check` und `--validate` unverändert Exit 0;
`grep -rn "shared_skills" scripts/lib/rules.py` leer.

**Review:** `code-reviewer` — Kriterium: kein Provider-Literal, kein Modul-Cache, keine
zweite Discovery-Auflösung, alle sieben IC-Randfälle durch je einen Test belegt.

---

### Task 2: Tier-Bundle in `_merged_rule_vars` (der riskanteste Task — Nachweis zuerst)

**Files:**
- Modify: scripts/lib/rules.py
- Modify: tests/test_runtime_gate_wiring.py

**Interfaces:** Produces `_merged_rule_vars(agent_meta_root: Path, project_root: Path, config: dict, provider: str, pc: dict, variables: dict | None, *, active_set, provider_config: dict | None = None) -> dict` mit zusätzlich `ENFORCEMENT_TIER`, `GATE_ENFORCED`, `GATE_PARTIAL`, `GATE_ADVISORY`, `RUNTIME_GATE_PLUGIN_MODE` (IC-4). Consumes `providers.effective_runtime_gate_tier` (`providers.py:1180`), `providers.runtime_gate_vars` (`:1254`), `providers.load_provider_capabilities`, `providers.load_providers_config`.

**Agent:** senior-developer
**Depends on:** —

- [x] Step 0 (**Blast Radius zuerst, vor jeder Änderung**): Baseline einfrieren —
  (a) Render-Snapshot des In-Repo-Syncs nach
  `/tmp/opencode/1427-render-t2-before.txt` (Kommandoblock oben), (b) Pytest-Baseline
  der 8 Re-Verify-Dateien mit `--basetemp=$PYTEST_BASETEMP-t2-before`:
  `tests/test_orchestrator_topology_render_parity.py`,
  `tests/test_a2a_instance_wording.py`,
  `tests/test_orchestrator_topology_global_flags.py`,
  `tests/test_repo_containment_resolve.py`, `tests/test_rules_skill_channel.py`,
  `tests/test_embed_rules_channel.py`, `tests/test_compact_rule_channels.py`,
  `tests/test_continue_rule_frontmatter.py`, zusätzlich
  `tests/test_runtime_gate_wiring.py` (Spec §Blast Radius, „Additional verification
  duty"). (c) Zusätzlich empirisch die **fünf** „weitere Caller" prüfen
  (`test_platform_hacs_preset.py`, `test_managed_index_alignment.py`,
  `test_rules_required_suffix.py`, `test_context_compact_mode.py`,
  `test_embed_rules_channel.py`) — die Liste der Spec ist **nicht** erschöpfend, sondern
  Ausgangspunkt. Ein rotes Ergebnis in dieser Baseline ist eine vorbestehende Rotstelle:
  **STOP**, melden, nicht in Task 2 hineinrechnen.
- [x] Step 1: Neuen Test (rot) in `tests/test_runtime_gate_wiring.py` ergänzen — die
  Spec (§Blast Radius, „Additional verification duty") benennt genau diese Datei als
  den Ort, an dem die nun geweakene Prämisse sichtbar gemacht wird; kein zweiter
  Test-Sitz für denselben Seam:
  `test_tier_vars_reach_rule_render_without_caller_bundle` — ruft
  `_merged_rule_vars(agent_meta_root, project_root, config, provider, pc, None,
  active_set=the_active_set, provider_config={})` und
  assertiert `ENFORCEMENT_TIER in {"advisory","permission"}` sowie die vier
  `GATE_*`-Keys als Strings. Zusätzlich
  `test_merged_rule_vars_empty_provider_config_does_not_reload`:
  `provider_config={}` löst **keinen** Fallback-Load aus (IC-4: leere Mapping ≠ `None`),
  `provider_config=None` schon (monkeypatch auf `load_providers_config` zählt Aufrufe).
  `test_tier_vars_reach_rule_render` (`:182-192`) bleibt bestehen und wird um einen
  Docstring-Satz ergänzt, der auf den neuen Invarianten-Ort zeigt (Spec: „no behaviour
  assertion changes").
- [x] Step 2: Rot belegen (`$PYTEST_BASETEMP-t2-red`).
- [x] Step 3: Implementieren — genau der Spec-Block §A2.2: die beiden Helper zu dem
  bereits vorhandenen funktionslokalen `from .providers import load_provider_capabilities,
  load_providers_config` (`rules.py:280`) hinzufügen; Registry-Fallback **nur** bei `None`
  (`load_providers_config(agent_meta_root, config)`, nicht die profil-lose Variante von
  `:292`); `provider_vars.update(runtime_gate_vars(pc, registry.get(provider, {}),
  config, tier=tier))`. Beide Call-Sites (`:540-543`, `:631`) übergeben die bereits
  gehaltene Registry als `provider_config=provider_config`. Kein weiterer Hunk.
- [x] Step 4: Byte-Identität beweisen: Render-Snapshot „after" und `diff -u` gegen
  „before" → **leer**. `python3 scripts/sync.py --check` → Exit 0. Dann die Pytest-Liste
  aus Step 0 mit `$PYTEST_BASETEMP-t2-after` wiederholen. Jede Abweichung ist Evidenz
  gegen die Byte-Identität (**R13**): melden, Test nicht anpassen.
- [x] Step 5: Commit `refactor(rules): resolve runtime gate tier inside rule vars`.

**Acceptance:** `diff` der beiden Render-Snapshots leer; alle 9 + 5 Testdateien aus Step 0
vor/nach identisch grün; `--check` Exit 0; der neue Test zeigt `GATE_*` auch bei
`variables=None`, und `provider_config={}` lädt die Registry nicht nach.

**Review:** `code-reviewer` — Kriterium: Hunk-Grenze eingehalten (nur
`_merged_rule_vars`, Signaturen der Writer unverändert), `provider_config={}` vs. `None`
korrekt unterschieden, keine Provider-Literale, `diff`-Beleg im Commit-Body.

**Risiken / Rollback:** R13 (Test-Churn verdeckt echte Regression) →
Step-0-Baseline + „rot = Befund"-Regel. R15 (Registry-Shape liefert still ein
schwächeres Tier) → der `{}`-vs-`None`-Test. Rollback: diesen Commit allein
zurücknehmen ist sicher **nur solange** das A2.1-Overlay noch nicht existiert (Task 4);
ab Task 4 gilt Spec §Rollback Punkt 2 (beide oder keines).

---

### Task 3: Ein einziger Render-Seam (`render_skill_channel_bodies`) + Thin-Writer

**Files:**
- Modify: scripts/lib/rules.py
- Modify: scripts/lib/skill_channel.py
- Modify: tests/test_rules_skill_channel.py
- Create: tests/test_skill_channel_write_text.py

**Interfaces:** Produces `render_skill_channel_bodies(agent_meta_root: Path, project_root: Path, config: dict, provider: str, provider_config: dict | None, variables: dict | None, log: SyncLog, *, active_set) -> dict[str, str]` (IC-5, gibt finalen SKILL.md-Text inkl. Frontmatter), `skill_channel.write_skill_channel_text(rule_stem: str, text: str, skills_target_dir: Path, project_root: Path, log: SyncLog, dry_run: bool, src_label: str) -> None` (IC-6). Consumes `shared_skills._effective_entry_for_render` (lazy), `_merged_rule_vars` (T2), `skill_channel.build_skill_frontmatter/resolve_skill_description/write_skill_channel_rule` (bestehend), `collect_rule_sources`, `provider_opts_skip`, `rule_opts_lazy_channel`, `substitute`, `strip_inactive_conditional_blocks`.

**Agent:** senior-developer
**Depends on:** 1, 2

- [x] Step 1: Render-Snapshot „before" nach
  `/tmp/opencode/1427-render-t3-before.txt` (Kommandoblock) — das ist der
  Abnahmemaßstab für Byte-Identität.
- [x] Step 2: Tests schreiben (rot):
  - `tests/test_skill_channel_write_text.py`:
    `test_write_skill_channel_text_matches_write_skill_channel_rule_bytes` (gleicher
    Stem/Inhalt → identische Datei-Bytes), `test_write_skill_channel_text_log_lines_are_identical`
    (`WRITE`/`note_unchanged`-Zeilen aus zwei `SyncLog`-Captures vergleichen),
    `test_write_skill_channel_text_dry_run_writes_nothing`,
    `test_write_skill_channel_text_rejects_escaping_stem` (`safe_path`-`ValueError`).
  - `tests/test_rules_skill_channel.py`:
    `test_render_skill_channel_bodies_matches_written_files` (Renderer-Dict ==
    on-disk Bytes nach `sync_embedded_rule_files` im `tmp_path`-Projekt) —
    das ist die Vorstufe von T14 für die private Provider-Menge,
    `test_render_skill_channel_bodies_returns_empty_without_lazy_channel`,
    `test_render_skill_channel_bodies_emits_no_log_action`.
- [x] Step 3: Rot belegen (`$PYTEST_BASETEMP-t3-red`).
- [x] Step 4: Implementieren:
  (a) `render_skill_channel_bodies` in `rules.py` — Reihenfolge exakt §C1.2:
  `lazy_skill_channel`-Gate + `skills_dir`-Guard (`:526-536`), `_merged_rule_vars`
  (`:540-543`), Effektiv-Eintrag via lazy `from .shared_skills import
  _effective_entry_for_render`, `collect_rule_sources`, `provider_opts_skip`,
  `rule_opts_lazy_channel`, `substitute` + `strip_inactive_conditional_blocks`,
  `build_skill_frontmatter(rule_stem, resolve_skill_description(opts, body), body)`.
  (b) `sync_embedded_rule_files` wird Thin-Writer: Dict holen, `skills_target_dir`
  anlegen, pro Stem `write_skill_channel_text`, dann Cleanup/Index-Tail (`:585-593`)
  unverändert. (c) `write_skill_channel_text` in `skill_channel.py` extrahiert den
  Schreib-/Log-Rumpf von `write_skill_channel_rule` (`:92-116`) **verbatim**;
  `write_skill_channel_rule` bleibt für seine anderen vier Caller unverändert.
- [x] Step 5: Byte-Identität: Render-Snapshot „after", `diff -u` gegen „before" →
  **leer**. `python3 scripts/sync.py --check` → Exit 0.
- [x] Step 6: Grün:
  `python3 -m pytest -q tests/test_skill_channel_write_text.py tests/test_rules_skill_channel.py tests/test_embed_rules_channel.py tests/test_managed_index_alignment.py --basetemp=$PYTEST_BASETEMP-t3-green`
- [x] Step 7: Commit `refactor(rules): extract a single skill channel renderer`.

**Acceptance:** Render-Snapshot-Diff leer; `--check` Exit 0; Renderer-Dict ==
Datei-Bytes in `tmp_path`; `write_skill_channel_rule`-Caller (`mcp.py`,
`external_tools.py`, `context.py`) unberührt grün; `render_skill_channel_bodies`
emittiert keine Log-Action.

**Review:** `code-reviewer` — Kriterium: Renderer ist rein (keine Writes, keine
Action-Logs), Discovery-Auflösung nur über IC-9, `write_skill_channel_rule`-Semantik
byte-identisch erhalten, Hunk-Grenze zu T2 (kein `GATE_*` in diesem Task).

**Risiken / Rollback:** Ein doppelt gewrapptes Frontmatter (Renderer +
`write_skill_channel_rule`) würde jedes SKILL.md verändern → der Render-Snapshot-Diff
fängt es. Rollback: Commit allein zurücknehmen; keine Datenmigration.

---

### Task 4: Die Neutralisierung (Overlay + Regeltext + Description + invertierter Test)

**Files:**
- Modify: scripts/lib/rules.py
- Modify: rules/1-generic/lifecycle-tasks.md
- Modify: config/rules-presets.yaml
- Modify: tests/test_rule_variables.py
- Create: tests/test_shared_skills_conflict.py

**Interfaces:** Consumes `shared_skills.resolve_skills_targets`, `shared_skills.skills_dir_is_shared` (T1), `render_skill_channel_bodies` (T3), `variables._FALSE_DEFAULT_CONDITIONALS` (`GATE_NEUTRAL`-Registrierung), `rules/1-generic/a2a-delegation-gates.md:97-103` (neutrale Branch, unverändert). Produces das A2.1-Overlay im Renderer; T2 in `tests/test_shared_skills_conflict.py`.

**Agent:** senior-developer
**Depends on:** 1, 3

- [x] Step 1: Tests schreiben (rot):
  - `tests/test_rule_variables.py:38` **invertieren** (nicht löschen): neuer Test
    `test_lifecycle_tasks_rule_has_no_provider_scoped_pending_tasks_placeholder` —
    Regeltext enthält **kein** `{{PENDING_TASKS_FILE}}` und keinen Provider-Pfad
    (`.claude/`, `.codex/`, `.gemini/`); der Key verschwindet aus
    `REQUIRED_VARIABLES`.
  - `tests/test_rule_variables.py`: T7-Form
    `test_no_preset_skill_description_contains_a_provider_path` — lädt
    `config/rules-presets.yaml`, läuft `presets.*.*['skill-description']` und
    assertiert `re.search(r"\.(claude|codex|gemini|opencode|continue|github|mammoth|zcode|kimi)", value) is None`.
    Kommentarzeilen (`:8`, `:100`, `:103`) sind keine Values und werden nicht geprüft.
    (T7 wird hier geparkt statt in einer neuen Datei, damit der 14-Dateien-Scope hält.)
  - `tests/test_shared_skills_conflict.py` (Create, nur T2):
    `test_shared_pair_renders_identical_rule_bodies` — Scratch-Projekt mit
    `ai-providers: [Codex, Gemini]` + `provider-options.Gemini.surface-profile: antigravity`,
    beide Bodies über `render_skill_channel_bodies` rendern; assertiert Byte-Gleichheit
    für `a2a-delegation-gates` und `lifecycle-tasks` und
    `"{{" not in body`.
- [x] Step 2: Rot belegen (`$PYTEST_BASETEMP-t4-red`): erwartet mindestens eine
  divergierende Body-Gleichheit (`GATE_NEUTRAL` fehlt) und der invertierte
  `test_rule_variables`-Test grün-mit-alter-Regel → rot.
- [x] Step 3: Implementieren:
  - `rules.py`: im Renderer **nach** `_merged_rule_vars` und vor
    `collect_rule_sources`/Substitution:
    `targets = resolve_skills_targets(config, provider_config, agent_meta_root)`;
    `if skills_dir_is_shared(targets, provider): merged_vars.update({"GATE_NEUTRAL": "true", "GATE_ENFORCED": "false", "GATE_PARTIAL": "false", "GATE_ADVISORY": "false"})`.
    Lazy-Import aus `shared_skills`. `ENFORCEMENT_TIER` bleibt im Dict (die neutrale
    Branch referenziert es nicht).
  - `rules/1-generic/lifecycle-tasks.md:3`: neutrale Formulierung
    „Beim Start prüfen: existiert die in diesem Provider-Kontext genannte
    pending-tasks-Datei?".
  - `config/rules-presets.yaml:134`: `skill-description: "Use at session start or when
    a pending-tasks file exists — covers pending-task handling."`
- [x] Step 4: Grün: T2-Test, `test_rule_variables.py`, `test_rules_skill_channel.py`,
  `test_rules_required_suffix.py`, `test_continue_rule_frontmatter.py` mit
  `--basetemp=$PYTEST_BASETEMP-t4-green`.
- [x] Step 5: Neutralitäts-Nachweis im Self-Host-Render: Render-Snapshot „after" und
  `diff` gegen `/tmp/opencode/1427-render-t3-before.txt` — erwartet **Änderungen genau
  in** `<provider>/lifecycle-tasks/SKILL.md` für Claude/Gemini/Opencode (Body ohne
  Platzhalter) und **keine** Änderung an `a2a-delegation-gates` (kein Shared-Target im
  Self-Host). Jede weitere Abweichung ist ein Befund.
- [x] Step 6: Commit `fix(rules): neutralise shared skill bodies for co-located providers`.

**Acceptance:** T2 grün (zwei kollidierende Stems byte-identisch, kein `{{` im Body);
invertierter `test_rule_variables`-Test grün; T7-Test grün; Self-Host-
Snapshot-Diff zeigt ausschließlich `lifecycle-tasks`; `--check` Exit 0.

**Review:** `code-reviewer` + `validator` — Kriterium: Overlay liegt nach
`_merged_rule_vars` und nur im Renderer; `ENFORCEMENT_TIER` nicht entfernt; Regeltext
verliert nur den Provider-Pfad, keine Semantik; Description enthält keinen Pfad.

**Risiken / Rollback:** R1 (Override-Familie bleibt divergent) → bewusst dem Gate
überlassen (T5, T13), **nicht** allowlisten. R5 (Consumer sieht zwei neu geschriebene
Bodies) → erwartet, einmalig, Release-Notiz. Rollback: Overlay allein zurücknehmen ist
sicher (T15 zeigt dann `a2a-delegation-gates`); Bundle allein zurücknehmen ist
verboten (Spec §Rollback 2).

---

### Task 5: Der Gate (`--validate` → `shared-skills-conflict`)

**Files:**
- Create: scripts/lib/consistency/shared_skills.py
- Modify: scripts/lib/cli_commands.py
- Modify: tests/test_shared_skills_conflict.py

**Interfaces:** Produces `CHECK_SHARED_SKILLS: str = "shared-skills-conflict"` (IC-7), `check_shared_skills_conflict(agent_meta_root: Path, provider_config: dict, config: dict, variables: dict | None, active_set) -> list[Finding]` (IC-8). Consumes `shared_skills.resolve_skills_targets/shared_skills_dirs`, `rules.render_skill_channel_bodies`, `consistency.report.Finding/Severity`, `providers.load_providers_config` (profil-angewandt), `rule_channels.reads_native_rules` + `merged_caps` für den Unrenderable-Fall.

**Agent:** senior-developer
**Depends on:** 1, 3, 4

- [x] Step 1: Tests schreiben (rot) in `tests/test_shared_skills_conflict.py`:
  T1 (synthetische Registry, divergente Bodies → genau ein
  `Finding(ERROR, "shared-skills-conflict")`), T3 (disjunkte `skills_dir`s → `[]`),
  T4 (ein Provider → nicht shared), T5 (Stem nur bei einem Anbieter → kein Finding),
  T12 (**Seam-gezielt:** echte Auflösung ungepatcht → 0 Findings;
  `monkeypatch.setattr(shared_skills, "_effective_entry_for_render", lambda pc: pc)`
  → genau der `artifact-locations`-Stem als Finding; `resolve_discovery_paths`
  selbst **nicht** patchen), T13 (Provider-scoped Override →
  ERROR mit Pfad, Stem, Provider-Gruppe), T14 (Gate-Render == Writer-Dateien byte für
  byte für jeden Anbieter eines Shared-Pfads **und** `"{{" not in body`), T15
  (Overlay per Monkeypatch auf No-Op → Gate meldet `a2a-delegation-gates` für das
  ausgelieferte Paar), T16 (Shared-Pfad mit native-rules-`channel: skill`-Claimant →
  genau ein ERROR, kein stilles Überspringen), T9
  (`--validate`-Exit non-zero bei Gate-ERROR; falls kein deterministischer divergenter
  Fixture existiert, auf der Finding-Liste assertieren und das im Docstring sagen),
  T11 (kein `channel: skill`-Stem der Presets referenziert `PIPELINE_DETAILS_DIR`
  oder `ROUTING_DETAILS_PATH`).
- [x] Step 2: Rot belegen (`$PYTEST_BASETEMP-t5-red`).
- [x] Step 3: Implementieren — Modul nach IC-8/§C1.3: pro Pfad aus
  `shared_skills_dirs(targets)` jeden Anbieter rendern, **Schnittmenge** der Stems
  byte-weise vergleichen, ein ERROR je `(path, stem)`; unrenderable Claimant → ein
  ERROR je `(path, provider)`; `file="config/ai-providers.yaml"`; Meldung nennt
  ausdrücklich den Rule-Channel-Scope; Eingabedefekte → `[]` bzw. Stem überspringen;
  `SyncError` aus dem Render **nicht** schlucken.
- [x] Step 4: Verdrahtung in `scripts/lib/cli_commands.py` nach
  `check_surface_tool_names` (`:1949-1950`), exakt §C1.7: neuer Name
  `_shared_provider_config = _load_shared_registry(agent_meta_root, config)` (profil-
  angewandt; **nicht** das profil-lose `_provider_config` von `:1894` wiederverwenden),
  `try/except Exception` mit `{}` (Präzedenz `:1944-1948`), Aufruf mit
  `ctx.variables` und `ctx.active_set`.
- [x] Step 5: Grün (`$PYTEST_BASETEMP-t5-green`) inkl. T14-Vergleich, dann
  `python3 scripts/sync.py --validate` → Exit 0 und **keine** `shared-skills-conflict`-Zeile
  im Self-Host-Report (kein Shared-Target).
- [x] Step 6: Laufzeit messen (R3): `time python3 scripts/sync.py --validate` und die
  Zahl im Commit-Body nennen; erwartet deutlich unter 1 s Zusatz für 9 Provider × 23
  Stems.
- [x] Step 7: Commit `feat(validate): fail on divergent bodies in a shared skills dir`.

**Acceptance:** Alle T-Tests grün; T12 beweist „grün **wegen** der Auflösung" (ungepatcht
0 Findings, gepatchter Seam genau 1); T15 beweist „grün **wegen** Bundle + Overlay";
`--validate` Exit 0 im Self-Host; `grep -n "_shared_provider_config" scripts/lib/cli_commands.py`
zeigt Definition + Nutzung und **kein** Wiederverwenden von `_provider_config`.

**Review:** `code-reviewer` + `validator` — Kriterium: nur ein Rendering-Pfad (kein
zweiter Resolver), Fehlervertrag „Eingabedefekt still / Render-`SyncError` laut"
eingehalten, Label `shared-skills-conflict` wortgleich, zwei Registry-Namen korrekt
getrennt.

**Risiken / Rollback:** R2 (Gate-Scope = Rule-Channel-Stems) → Meldungstext + T16
fail-closed. R8/R12 (ERROR auf Override-Konfigurationen) → gewollt, Release-Notiz nennt
die drei Override-Familien und die zwei Remedies. R16 (zwei Registries) → Namensvertrag.
Rollback: Commit zurücknehmen; der Gate verschwindet, `--validate` bleibt sonst gleich.

---

### Task 6: Guard-Test-Blindstelle (aufgelöster Sweep + Allowlist + Stale-Guard)

**Files:**
- Modify: tests/test_provider_hooks_config.py

**Interfaces:** Consumes `surface_view.declared_surface_profiles` (`:68-73`), `surface_view.apply_surface_profiles` (`:130-151`), `sync_pipeline.resolve_discovery_paths` (`:437-466`), `config/ai-providers.yaml`. Produces `_surface_variants(entry) -> list[str | None]`, `_resolved_entry(entry, variant) -> dict`, `_DOCUMENTED_SHARED_PATHS: dict[str, set[str]]` (IC-10).

**Agent:** tester
**Depends on:** —

- [x] Step 1 (**messen, nicht annehmen**): Wegwerf-Skript unter
  `/tmp/opencode/1427-collision-probe.py` (nicht im Repo) berechnet über alle neun
  Provider × (`None` + deklarierte Surface-Profile) für `_COLLISION_PATH_KEYS` die Menge
  `{path: {provider_a, provider_b}}` und gibt sie sortiert aus. Ergebnis im Task-Log festhalten und
  explizit gegen die Vorhersage der Spec (`{".agents/skills": {"Codex","Gemini"}}`)
  stellen: **gleich** oder **abweichend mit Begründung**. Jede zusätzliche Kollision
  bekommt einen eigenen Allowlist-Eintrag **mit Reason** — niemals einen bestehenden
  Eintrag erweitern, niemals `_COLLISION_PATH_KEYS` ändern, um eine Kollision zu
  verstecken.
  **Hergeleitete Vorhersage (aus dem Baum abgelesen, nicht gemessen):**
  `resolve_discovery_paths` overlayt nur `agents_dir`, `rules_dir`, `skills_dir`
  (`sync_pipeline.py:398`), und `_COLLISION_PATH_KEYS` führt `rules_dir` nicht. Also
  können sich durch die Auflösung höchstens `agents_dir` und `skills_dir` ändern.
  Gemini/`antigravity` → `agents_dir: .agents/agents` (gegen Codex `.codex/agents`,
  Claude `.claude/agents`, … keine Kollision) und `skills_dir: .agents/skills`
  (gegen Codex `.agents/skills:998` → **Kollision**). Die übrigen Gemini-Discovery-
  Pfade (`hooks_dir .agents/hooks:319`, `hooks_config_file .agents/hooks.json:320`)
  sind Top-Level-Einzelansprüche und nicht discovery-gesteuert. Erwartete Menge daher
  `{".agents/skills": {"Codex","Gemini"}}`; jede Abweichung ist ein Befund.
- [x] Step 2: Tests schreiben (rot): `_collect_sweep_paths` auf aufgelöste Pfade
  umstellen (Name und Rückgabeform bleiben), `_surface_variants`/`_resolved_entry`
  ergänzen, Aufrufstellen `:168-180` unverändert lassen. `_DOCUMENTED_SHARED_PATHS`
  einführen; der Sweep scheitert in **drei** Richtungen: unbekannter Pfad, falsche
  Provider-Menge (**nicht** Teilmenge), stale Eintrag. Neue Tests:
  `test_documented_shared_paths_have_no_stale_entries`,
  `test_collision_sweep_ignores_allowlisted_shared_path_and_fails_elsewhere`
  (synthetische Owners-Map).
- [x] Step 3: `test_codex_cross_tool_skills_dir_is_codex_only`
  (`:205-213`) umschreiben zu
  `test_codex_cross_tool_skills_dir_is_a_documented_shared_path`: `Codex.skills_dir ==
  ".agents/skills"`; aufgelöste Claimants exakt `["Codex", "Gemini"]` (Gemini nur via
  `antigravity`); `_DOCUMENTED_SHARED_PATHS == {".agents/skills": {"Codex","Gemini"}}`.
  Alle anderen Assertions der Datei bleiben (`:168-180`, `:183-192`, `:195-202`).
- [x] Step 4: Grün: `python3 -m pytest -q tests/test_provider_hooks_config.py
  tests/test_gemini_profiles.py --basetemp=$PYTEST_BASETEMP-t6-green` (letztere, weil
  `:180` die `.agents/skills`-Auflösung pinnt — die beiden Tests dürfen sich nicht mehr
  widersprechen).
- [x] Step 5: Commit `test(providers): sweep resolved surfaces for path collisions`.

**Acceptance:** Sweep sieht `.agents/skills → {Codex, Gemini}` (nur unter
`antigravity`); drei Fehlerrichtungen durch je einen Test belegt; stale-Guard-Test grün;
jede nicht-allowlistete Kollision lässt den Test scheitern (provoziert mit einer
synthetischen Map und wieder zurückgenommen).

**Review:** `code-reviewer` — Kriterium: Messung vor Allowlist, exakte Mengen-Gleichheit
statt Teilmenge, `_COLLISION_PATH_KEYS` unverändert, keine abgeschwächte
Bestandsassertion.

**Risiken / Rollback:** R6 (Stale-Guard bricht künftige Änderungen) → gewollt. Wenn die
Messung eine zweite Kollision zeigt: **nicht** allowlisten, sondern als Befund melden
(sie wäre ein neuer Defekt, nicht Teil von #1427). Rollback: Testdatei-Commit
zurücknehmen; kein Produktivcode betroffen.

---

### Task 7: Dokumentation der geteilten Verzeichnis-Ownership (AC-4)

**Files:**
- Modify: docs/providers/multi-provider.md
- Modify: docs/providers/codex.md

**Interfaces:** Consumes nichts aus dem Code (docs-only); referenziert
`scripts/lib/skills.py:57-87`, `scripts/lib/sync_pipeline.py:1308-1342`,
`scripts/lib/skill_channel.py:150-197`, `config/ai-providers.yaml`
→ `providers.Codex.skills_dir`, `:200`, `:279`.
Produces die sieben D1-Punkte inkl. Default-Profil-Caveat.

**Agent:** technical-writer
**Depends on:** —

- [x] Step 1: In `docs/providers/multi-provider.md` (Abschnitt `## Stale-Tracking`,
  `:523-555`) einen Unterabschnitt „Geteiltes Skills-Verzeichnis" für die sieben
  D1-Punkte ergänzen: (1) ein `.agent-meta-managed` pro physischem Verzeichnis, nicht
  pro Provider; (2) jeder Writer merged nur in seinem Stem-Namespace; (3) die Union
  aller Writer schützt einen lebenden Eintrag; (4) entfernt wird nur, was kein Writer
  mehr beansprucht; (5) `.agents/skills` gehört `Codex` und `Gemini` **nur** unter
  `antigravity`, deren Rule-Channel-Bodies per Design byte-identisch sind (AC-1427-1);
  (6) **Default-Profil-Caveat**: ohne `surface-profile` schreibt Gemini
  `.gemini/skills`, Codex `.agents/skills`, und der Gemini-CLI liest weiterhin den
  `.agents`-**Alias** — also Codex-Bodies, die in dieser Konfiguration **nicht**
  byte-identisch sind; der Alias ist Vendor-Verhalten und nicht abschaltbar, #1432 ist
  die sequenzierte Schließung; (7) Erkennung ist `--validate`
  (`shared-skills-conflict`), Scope = Rule-Channel-Stems, und
  `_DOCUMENTED_SHARED_PATHS` ist die maschinenlesbare Kopie von Punkt 5.
- [x] Step 2: In `docs/providers/codex.md` Querverweise von der Skills-Zeile (`:57`) und
  dem Skills-Abschnitt (`:127`, `:237`) auf `Gemini`/`antigravity` als Co-Claimant plus
  der Default-Profil-Caveat in **einem** Satz. Kurz halten — das Modell lebt an einer
  Stelle.
- [x] Step 3: Prüfen, dass kein Link ins Leere zeigt:
  `python3 -m pytest -q tests/ --collect-only` ist hier nicht nötig; stattdessen
  `grep -n "shared-skills-conflict\|multi-provider.md\|codex.md" docs/providers/*.md`
  und die Datei:Zeile-Referenzen gegen den Baum verifizieren
  (`scripts/lib/skills.py:57-87`, `sync_pipeline.py:1308-1342`,
  `skill_channel.py:150-197`).
- [x] Step 4: Commit `docs(providers): document shared skills dir ownership`.

**Acceptance:** Alle sieben D1-Punkte im Text auffindbar (Stichwort-Grep auf
„agent-meta-managed", „antigravity", „Alias", „#1432", „shared-skills-conflict");
`codex.md` nennt Gemini als Co-Claimant und den Caveat in einem Satz; keine
Datei:Zeile-Referenz zeigt ins Leere.

**Review:** `documenter` — Kriterium: Default-Caveat steht **im Text**, nicht nur im
Changelog; „byte-identical" ist auf `antigravity` gescoped; keine Behauptung, die
`.gemini/skills`-Lesbarkeit sei modelliert (R9 bleibt offen).

**Risiken / Rollback:** Eine zu starke Formulierung („Gemini liest Codex-Bodies
immer") wäre falsch für das Default-Profil → Punkt 6. Rollback: Doku-Commit
zurücknehmen, unabhängig von Code-Commits.

---

### Task 8: Rebaseline (12 Keys + 1 Digest) und CI-Parität

**Files:**
- Modify: .meta-config/generated-file-hashes.json
- Modify: tests/fixtures/ac01-baseline/hashes.json
- Modify: tests/test_opencode_v2_surface.py

**Interfaces:** Consumes `scripts/rebaseline.py` (`docs/howto/rebaseline.md:23,29`), `lib/rebaseline_pipeline.step_ac01` (`:166-187`), `step_digests` (`:264-285`). Produces die eingefrorenen 12 Hash-Keys + 1 `_FIXTURE_TREES`-Literal.

**Agent:** senior-developer
**Depends on:** 4

> **Correction (post-implementation, review finding #1475):** Step 1 was correct about the
> *expected* key set, but it took "measure without writing" as a full-delta promise. For
> `generated-file-hashes.json` and `context-hashes.json` the check-only run could not report
> those keys at all — the dry run returned before every hash write funnel, so the payload was
> discarded by construction, not mis-read. The key counts below were therefore produced by a
> *writing* rebaseline, not by Step 1. The measurement now exists: `sync.py --hash-report`
> reports the payload a dry run would have written, and `rebaseline.py --check-only` derives
> the same key delta as a write run, or fails with `cannot measure: <paths>`.

- [x] Step 1: Messen ohne Schreiben:
  `python3 scripts/rebaseline.py --check-only --root . --reason "#1427 shared skills"`.
  Erwartet: genau **3** Keys in `.meta-config/generated-file-hashes.json` (`:11`
  `.claude/skills/lifecycle-tasks/SKILL.md`, `:170`
  `.gemini/skills/lifecycle-tasks/SKILL.md`, `:318`
  `.opencode/skills/lifecycle-tasks/SKILL.md`) und genau **9** Keys in
  `tests/fixtures/ac01-baseline/hashes.json`
  (`:156` Claude-Rule, `:408` Continue-Rule, `:524` Copilot-Instructions, plus die
  sechs `AGENTS.md`-Keys `:282` Codex, `:743` Gemini, `:843` KimiCode, `:968` Mammouth,
  `:1096` Opencode, `:1224` ZCode).
- [x] Step 2: **STOP-Bedingung prüfen.** Weicht die gemessene Menge ab (mehr Keys,
  andere Keys, ein `a2a-delegation-gates`-Key, ein `context-hashes.json`-Key, ein
  `slimming-golden`/`compact-golden`-Literal), dann **nicht** schreiben: melden und
  untersuchen. Rebaseline niemals erweitern, um einen unbeabsichtigten Render-Diff
  grün zu machen.
- [x] Step 3: Schreiben:
  `python3 scripts/rebaseline.py --root . --reason "#1427 shared skills: neutral lifecycle-tasks body and description"`.
  Der Helper patcht zusätzlich `_FIXTURE_TREES["ac01-baseline"]`
  (`tests/test_opencode_v2_surface.py`), weil `hashes.json` **im** Fixture-Baum liegt
  (Annahme 4). Genau **ein** Literal darf sich ändern; `slimming-golden` und
  `compact-golden` müssen unverändert bleiben.
- [x] Step 4: Diffs prüfen:
  `git diff --stat` und `git diff -- tests/fixtures/ac01-baseline/hashes.json`
  (nur die 9 Keys), `git diff -- .meta-config/generated-file-hashes.json` (nur die
  3 Keys), `git diff -- tests/test_opencode_v2_surface.py` (nur das
  `ac01-baseline`-Literal).
- [x] Step 5: **CI-Parität** — exakt die Reihenfolge aus `.github/workflows/validate.yml:135-152`:
  `python3 scripts/sync.py --fail-on-p0` (voller **schreibender** Sync — das Flag ist
  nur der Exit-Code, #1474; Exit 0),
  `python3 scripts/sync.py` (voller Sync),
  `test -z "$(git status --porcelain -- . ':(exclude).meta-config')"` (**muss leer sein**),
  `python3 scripts/sync.py --validate` (Exit 0). Zeigt das Drift-Gate `AGENTS.md`,
  `CLAUDE.md` oder eine `.claude/skills/*`-Datei, ist das ein unerwarteter Leak des
  Bodies in den Embedded-Channel (**Befund**, nicht committen). Alle dabei erzeugten
  getrackten Änderungen gehören in **diesen** Commit, sonst ist CI rot.
  (Korrektur #1474: der Schritt ist keine Messung vor dem Sync — `--fail-on-p0`
  schreibt dieselbe Menge wie der Plain-Sync.)
- [x] Step 6: Ziel-Pins grün:
  `python3 -m pytest -q tests/test_ac01_render_identity.py tests/test_opencode_v2_surface.py::test_ac_t4_fixtures_unchanged tests/test_generated_file_drift.py tests/test_generated_file_drift_e2e.py tests/test_managed_index_alignment.py --basetemp=$PYTEST_BASETEMP-t8-green`
  (`test_generated_file_drift.py` und `test_generated_file_drift_e2e.py` existieren am
  Baum und pinnen `.meta-config/generated-file-hashes.json`;
  `test_managed_index_alignment.py` schützt den merge-mode-Index gegen ein
  versehentliches Neu-Schreiben.)
- [x] Step 7: Commit `chore: rebaseline shared skills render (#1427)` — die drei
  Dateien in **einem** Commit, damit der Branch nicht in einem rot-gepinnten Zustand
  landet.

**Acceptance:** `--check-only` und geschriebener Diff stimmen überein; Diff umfasst
exakt 3 + 9 Keys + 1 Digest-Literal; Drift-Gate leer; `--fail-on-p0` und `--validate`
Exit 0; AC-01- und Fixture-Digest-Tests grün.

**Review:** `validator` — Kriterium: Diff-Menge == vorhergesagte Menge, kein
`a2a`-Key, kein Context-Hash, keine Golden-Fixture, Drift-Gate-Beleg im Commit-Body.

**Risiken / Rollback:** Ein zu breiter Rebaseline maskiert einen Render-Fehler →
Step 2/4. Ein zu enger Rebaseline lässt CI rot → Step 5. Rollback: Commit zurücknehmen;
die Hashes sind regenerierbar, kein Datenverlust (Merge-Mode-Index heilt sich beim
nächsten Sync).

---

## Per-Task-Risiken und Rollback-Hebel (Übersicht)

| Task | Hauptrisiko | Hebel |
|---|---|---|
| T1 | Prädikat löst anders auf als der Writer | ein Seam (IC-9), T10-Partiell-Migration-Test |
| T2 | stiller Byte-Diff bei `variables=None`-Callern (R13) | Snapshot-Diff + „rot = Befund"; Rollback nur vor T4 |
| T3 | doppeltes Frontmatter / Log-Zeilen-Drift | Render-Snapshot + `write_skill_channel_text`-Paritätstest |
| T4 | eindimensionale Neutralisierung (R1) | T2 beweist das Paar, T13 fängt Overrides; Overlay ohne Bundle ist sichtbar, Bundle ohne Overlay verboten |
| T5 | falscher Registry-Name reproduziert die Blindstelle (R16) | Namensvertrag + T12 (gepatchter Seam) |
| T6 | Allowlist versteckt eine echte Kollision (R6) | Messung vor Allowlist, exakte Mengen-Gleichheit, drei Fehlerrichtungen |
| T7 | überzogene Aussage für das Default-Profil (R11) | Punkt 6 explizit, Scope `antigravity` |
| T8 | Rebaseline maskiert Render-Fehler | `--check-only` + STOP-Bedingung + Drift-Gate |

**Globaler Rollback (Spec §Rollback):** Der Change ist ein einziges PR-Set ohne
Datenmigration. Rücknahme des Commit-Sets nimmt Gate, Renderer, Overlay, Tier-Bundle und
beide Hash-Baselines gemeinsam zurück. Consumer: Submodule-Pointer zurück, der nächste
Sync schreibt die zwei Bodies wieder provider-spezifisch (einmalige `--check`-Drift).
`.agent-meta-managed` nie von Hand anfassen — merge-mode, selbstheilend.

## Definition of Done

| AC | Erfüllt durch | Beweis |
|---|---|---|
| AC-1427-1 (identische Bodies für die ausgelieferte Konfiguration, sonst `--validate`-Konflikt) | T2 (Tier-Bundle), T3 (ein Renderer), T4 (Overlay + Regeltext), T5 (Gate) | T2-Test (T4) + T1/T13 (T5) + `python3 scripts/sync.py --validate` Exit 0 im Self-Host |
| AC-1427-2 (Tests für Gemini+Codex und Antigravity) | T4 (T2), T5 (T12), T6 (Sweep + Exception-Test) | `test_shared_pair_renders_identical_rule_bodies`, `test_*_discovery_resolution*` (T12), `test_codex_cross_tool_skills_dir_is_a_documented_shared_path` |
| AC-1427-3 (Sweep + Codex-Exklusivität auf die dokumentierte Ausnahme; nichts sonst geschwächt) | T6 | aufgelöster Cross-Product-Sweep, `test_documented_shared_paths_have_no_stale_entries`, unveränderte Bestandsassertions |
| AC-1427-4 (`.agent-meta-managed`-Ownership dokumentiert) | T7 | manueller Read von `docs/providers/multi-provider.md` (Stale-Tracking) und `docs/providers/codex.md` (`:57`,`:127`,`:237`); D1-Punkte 1-7 |
| AC-1427-5 (kein neues Provider-Literal im Dispatch) | T1, T5, T6 | `tests/test_provider_agnostic_dispatch.py:276,363` unverändert grün + Code-Read beider neuer Module |
| AC-1427-6 (Gate und Writer können nicht driften) | T3, T5 | T14: Renderer-Dict == Datei-Bytes, `"{{" not in body` |

Zusätzlich: `python3 scripts/sync.py --fail-on-p0` Exit 0, Drift-Gate leer,
`python3 scripts/sync.py --validate` Exit 0, Diff-Menge == 23 Einträge (14 Spec-Dateien +
`tests/test_shared_skills_targets.py`, `tests/test_skill_channel_write_text.py`,
`tests/test_rules_skill_channel.py`, `tests/test_runtime_gate_wiring.py`,
`tests/test_opencode_v2_surface.py`, `tests/test_shared_skills_wiring.py`
(T5-Wiring-Guard für §C1.7, im Review ergänzt: die Spec vergibt T14 die
`variables`-Plumbing-Note und §C1.7 verbietet `None`, damit die Closed-Scope-Aussage
nicht überzogen ist) sowie Plan- und Spec-Dokument und die
`.meta-config/rebaseline-log.jsonl`-Zeile aus `scripts/rebaseline.py`, Präzedenz
`fab3f7aa`; das sind 20 Code-/Config-/Test-Dateien).

## Self-Review

- Jeder Task mappt auf genau eine Rolle: T1/T2/T3/T4/T5/T8 `senior-developer`,
  T6 `tester`, T7 `technical-writer`.
- Jedes Akzeptanzkriterium ist messbar: Exit-Code, leerer `diff`, Findings-Zahl,
  Key-Menge, `grep`-Trefferzahl — kein „funktioniert korrekt".
- `Files:` ist vollständig und die Besitzmengen sind disjunkt **außer**
  `scripts/lib/rules.py` (T2/T3/T4) und `tests/test_shared_skills_conflict.py` (T4/T5).
  Beide Ketten sind explizit sequenziell; T2→T3→T4 und T1→T4→T5 sind als `Depends on:`
  hinterlegt.
- Barrieren: G1 = T1 ∥ T6 ∥ T7 (disjunkt, T6 importiert nichts aus T1); T2 allein
  (bewusst ohne Vorgänger, damit der Blast-Radius-Nachweis nicht mit laufenden
  Parallel-Läufen kollidiert); T3, T4, T5, T8 strikt geordnet.
- `pipeline_stages.implement: 1` deckt die einzige `plan-driven`-Stage der Pipeline ab
  (`config/role-defaults.yaml:2719-2729`); Schritt 1 der Übersicht ist `senior-developer`.
- Kein Provider-Literal in neuem Produktivcode; die einzigen Provider-Mengen sind die
  dokumentierte Ausnahme-Konstante (C2.4) und Test-Daten.
- Abweichungen von der Spec sind benannt: T7-Test liegt in `tests/test_rule_variables.py`
  (14-Dateien-Scope), `tests/test_shared_skills_conflict.py` wird von T4 angelegt und von
  T5 erweitert, `tests/test_runtime_gate_wiring.py` trägt den Tier-Bundle-Test (Spec
  benennt sie als „Additional verification duty"), `tests/test_rules_skill_channel.py`
  bekommt die Renderer-Parität entgegen der „kein Edit"-Erwartung, und
  `tests/test_opencode_v2_surface.py` kommt als abgeleiteter Digest-Träger hinzu.
- Rebaseline ist als 12 Keys + 1 Digest mit `--check-only`-Vorlauf und STOP-Bedingung
  festgeschrieben; kein Rebaseline ist ein Schritt „um Tests grün zu machen".
- Keine Leer-`Interfaces:`-Zeile, kein Platzhalter-Token, keine offene Task-Lücke.
