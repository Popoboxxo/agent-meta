---
pipeline_stages:
  implement: 4
status: DRAFT
date: 2026-11-11
base-commit: a3d65da4
roadmap: docs/superpowers/plans/2026-11-10-backlog-roadmap.md
phase: F
issues: [1188, 1201, 1202, 1203, 1204, 1211]
branch: feat/phase-f-label-taxonomy
---

# Phase F: Label-Taxonomie (Wrapper-Plan um #1188) Implementation Plan

> Status: DRAFT
> Base: `origin/main a3d65da4` | Roadmap Phase F (Welle 3) | Issues #1188, #1201, #1202, #1203, #1204, #1211

**Goal:** Reihenfolge, PR-Schnitt und Abhängigkeiten der sechs Phase-F-Issues festlegen, ohne den APPROVED Plan zu #1188 zu duplizieren. Der Kern (#1188) wird per Task-ID des bestehenden Plans ausgeführt; die Kinder (#1201-#1204) bekommen eigene, kleine TDD-Tasks; #1211 bleibt bis zum Pilot-Gate gesperrt.
**Architecture:** Drei Blöcke. (1) #1203 vorab (S, unabhängig vom Kern, muss vor Kern-T21 landen). (2) Kern #1188 = Referenz auf `docs/plans/2026-11-09-issue-label-taxonomy-plan.md` T1-T30. (3) Kinder #1201/#1202/#1204 nach dem Kern (nutzen Resolver, `ISSUE_*`-Platzhalter und die Admin-UI-Sektion). #1211 nicht ausführbar (Pilot-Gate).
**Tech Stack:** Python 3.9+ (stdlib + PyYAML), pytest, YAML-Presets, Markdown-Templates mit Platzhaltern, Vanilla-JS in `docs/ui/admin-ui.html`.
**Spec:** #1188 (Kern, #1201 Teil "Projektion", #1202 Priority-Träger, #1204 Teil 2): `docs/specs/2026-11-09-issue-label-taxonomy-spec.md` (`Status: APPROVED`, 2026-11-09). Kinder-Addendum (#1201 Migration, #1202 Priority/Severity/Status): keine, siehe Task 0 Spec-Gate. #1203, #1204 Teil 1: Klasse S, keine Spec.

Abhängigkeiten/Wellen (Roadmap Abschnitt 3): Welle 3, hängt ab von E (#1186, Templates/Preset-Dateien) und A/B/C (CI grün, Dateikonflikte `admin-server.py`/`admin-ui.html`). Parallel zu D, mit Reihenfolge-Kette unten.

## Reihenfolge-Kette (verbindlich)

- Freigegebene Kette (Plan #1188 `## Global Constraints`, Wave-Reihenfolge): `#1187 -> #1186 -> #1188 -> #1181`, danach `#1141`.
- Konsequenz: **Phase E (#1186, Artefaktorte) muss vor Phase F laufen**; E-Plan existiert zum Stand dieses Plans noch nicht (`docs/superpowers/plans/` enthält nur Phase A-D, C-1086i). Phase F wartet auf E-Merge.
- Phase D Strom A (#1181) braucht **nach** Phase F-Kern (#1188). Phase D (`docs/superpowers/plans/2026-11-11-phase-d-guards-hooks.md:277`) führt dies als offene Entscheidung D-neu-2 (Empfehlung (a): D-Strom A erst nach F-Kern). Dieser Plan folgt (a): F-Kern ist Vorgänger von D-Strom A, nicht parallel. Kinder #1201/#1202/#1204 blockieren #1181 nicht.
- #1141 (Phase C, Schema) liegt laut Kette **hinter** #1188, in der Roadmap aber in Welle 2 (vor F). Konfliktfläche `config/project-config.schema.json`: siehe Abweichung 3 und Offene Entscheidung F-neu-2.

## Global Constraints

- Python 3.9-kompatibel (kein `X | Y`-Typsyntax ohne `from __future__ import annotations`, kein `match`); nur stdlib + PyYAML.
- Provider-agnostisch: Verzweigung über Config-Keys/Capability-Flags (`scoped-labels`, `labels`, `issue-forms`), nie `if provider == "Name"`; Alias `Codeberg` nur als Daten in `config/issue-adapters.yaml`.
- Commits: Englisch, Conventional Commits, Subject <= 72 Zeichen, ein Commit pro Task, kein BOM; Bodies später als Datei.
- Kein `isolation: "worktree"`; Tests via `python3 -m pytest <datei>::<test>`; Gesamtprüfung `python3 scripts/sync.py --validate`.
- Keine Aktivierung von `issue-conventions` in `.meta-config/project.yaml` dieses Repos (Golden-Test AC-9 bleibt beweiskräftig).
- Eine Konfliktfläche = ein Task: `docs/ui/admin-ui.html` (Kern T26/T27, #1204), `scripts/sync.py` (#1203, Kern T21), `scripts/lib/consistency/issue_labels.py` (Kern T23, #1202) strikt sequentiell.
- Kern wird **nicht** neu geplant: Ausführung gemäß Plan #1188 inkl. dessen Constraints (Transport-Härtung H-1..H-7, Prune nur über Manifest, kein Auto-Commit).

## Klassifikation

| Issue | Klasse | Begründung | Spec |
|---|---|---|---|
| #1188 | XL | 30 Tasks, 3 Module, Schema, UI | APPROVED, Plan APPROVED (`docs/plans/2026-11-09-issue-label-taxonomy-plan.md`). Referenz |
| #1203 | S | ein Flag-Rename mit Alias, Parser-Test, Doku | entfällt |
| #1201 | M | Preset-Default + Migrationswarnung + Projektion | Task 0 (Addendum), Projektionsteil durch #1188-Spec abgedeckt |
| #1202 | M | Priority-Kanonisierung, Platzhalter, Consistency-Regel; `status`/`severity` offen | Task 0 (Addendum) |
| #1204 | S (Teil 1), nach Kern M (Teil 2) | UI-Hinweis + `language` ins Feldset; Umbau auf neue Sektion | Teil 1 entfällt; Teil 2 durch Kern-T26 abgedeckt |
| #1211 | M (verfrüht) | Default-Flip + Löschung `LEGACY_ROLE_BLOCKS`; Pilot-Zyklus fehlt | blockiert, siehe unten |

## PR-Schnitt

Roadmap: "Eine Phase = ein PR". Der Kern (30 Tasks, 8 Meilensteine im Referenzplan) ist dafür zu groß; Phase F wird daher geschnitten (neue Entscheidung F-neu-1, Empfehlung unten):

| PR | Inhalt | Tasks | Abhängt von |
|---|---|---|---|
| F-PR1 | #1203 Flag-Disambiguierung | Task 1 | E gemergt (nur Ordnung), sonst frei |
| F-PR2 | #1188 Kern | Referenzplan T1-T30 (Meilenstein-Schnitt dort), Wrapper-Task K | F-PR1, E |
| F-PR3 | #1202 + #1201 | Task 0, Task 3, Task 2 | F-PR2 (T5, T9, T23) |
| F-PR4 | #1204 | Task 4 (Teil 1 darf nach F-PR1 und vor Kern-T26 laufen, Teil 2 nach F-PR2) | s. Task 4 |
| (gesperrt) | #1211 | kein Task | Pilot-Zyklus, Entscheidung F-neu-3 |

## File Structure

- Modify: `scripts/sync.py` — `--backup-label` + Alias `--label` (`:456-457`), Hilfetext (Task 1).
- Modify: `scripts/lib/cli_commands.py` — `_handle_backup` liest `args.label` (`:1046`); Warnung bei `--label` ohne `--backup` (Task 1).
- Modify: `docs/api/cli-reference.md` — `--label` (`:209`) -> `--backup-label` (Task 1).
- Modify: `scripts/lib/backup.py` — Usage-Docstring (`:18`) (Task 1).
- Create: `tests/test_sync_cli_flag_disjoint.py` — Parser-Test Task 1.
- Modify: `config/conventions-presets.yaml` — `labels.namespace` in drei Presets (`:56,93,125`) (Task 2).
- Modify: `scripts/lib/conventions.py` — `_render_git_issue_naming` (`:277-292`), Migrationswarnung (Task 2).
- Create: `tests/test_conventions_issue_namespace.py` — Task 2.
- Create/Modify: `scripts/lib/issue_conventions.py` (vom Kern geliefert) — `render_priority_table()` (Task 3).
- Modify: `scripts/lib/consistency/placeholders.py` — `ISSUE_PRIORITY_TABLE` in `_BUILTIN_VARS` (Task 3).
- Modify: `agents/1-generic/meta-feedback.md` (`:48`), `agents/1-generic/bug-feature-analyzer.md` (`:93-97`, `:117`) — Task 3.
- Modify: `scripts/lib/consistency/issue_labels.py` (vom Kern) — Regel `template.duplicate-priority-definition` (Task 3).
- Create: `tests/test_issue_priority_canonical.py` — Task 3.
- Modify: `docs/ui/admin-ui.html` — `DOMAIN_FIELDS.issues` (`:4198-4203`) (Task 4).
- Create: `tests/test_admin_ui_conventions_inert_fields.py` — Task 4.
- Create: `docs/specs/2026-11-11-issue-label-children-spec.md` — Task 0.

## Frische-Check vor Ausführung

Roadmap-Zeilenanker stammen von `a41745ed`; hier gegen Worktree-Stand `a3d65da4` geprüft (Abschnitt `Abweichung zur Roadmap`). `check_plan_refs.py` vor Start gegen origin/main laufen lassen (Existenz nicht verifiziert).

## Stand des Kerns in W (Teilumsetzung geprüft)

Geglobt in W: `scripts/lib/issue_*.py` und `config/issue-*.yaml` ergeben **keinen** Treffer. `scripts/sync.py` kennt nur `--label` (`:456`), kein `--labels`. `_render_git_issue_naming` rendert weiter `namespace` roh (`scripts/lib/conventions.py:285,290`). `ISSUE_LANGUAGE` ist die einzige Issue-Variable in `config.py:2720`. Ergebnis: Kern ist **nicht** (auch nicht teilweise) umgesetzt; Roadmap-Verdikt "kein Code" stimmt.

---

### Task 0: Spec schreiben + Freigabe-Gate (Kinder-Addendum #1201/#1202)

**Agent:** `requirements` · **Depends on:** — · **Größe:** S
**Files:** Create `docs/specs/2026-11-11-issue-label-children-spec.md`
**Interfaces:** Consumes `docs/specs/2026-11-09-issue-label-taxonomy-spec.md` (Achsen, D2, D15); Produces Spec-ID `SPEC-issue-label-children-2026-11-11`.

- [ ] Step 1: Spec schreibt (a) #1201: GitHub-/GitLab-Projektion pro Adapter (Konflikt Issue-Text `bug` vs. Plan-K-7 `type/bug`, siehe Abweichung 2), Migrationswarnung für `type: {type}`; (b) #1202: eine kanonische Priority-Definition P0-P3 je Klasse (BUG/FEATURE/USER-ERROR/FINDING), Platzhalter `{{ISSUE_PRIORITY_TABLE}}`, neue Regel `template.duplicate-priority-definition`; (c) `severity`/`status`-Achse nur, wenn Entscheidung F-neu-4 sie freigibt.
- [ ] Step 2: Review-Gate: `Status: APPROVED` durch User. Ohne Freigabe sind Task 2 und Task 3 **nicht ausführbar**.
- [ ] Step 3: Commit `docs: add spec for label taxonomy children 1201 1202`.

### Task 1: #1203 Flag-Disambiguierung `--backup-label` (S, vor Kern-T21)

**Agent:** `developer` · **Depends on:** — (muss vor Referenzplan T21 mergen) · **Größe:** S
**Files:** Modify `scripts/sync.py`, `scripts/lib/cli_commands.py`, `docs/api/cli-reference.md`, `scripts/lib/backup.py`; Create `tests/test_sync_cli_flag_disjoint.py`
**Interfaces:** Consumes `_build_arg_parser() -> argparse.ArgumentParser` (`scripts/sync.py:217`), `_handle_backup(ctx: _SyncContext) -> None` (`scripts/lib/cli_commands.py:1032`), `args.label` (`:1046`). Produces `--backup-label TEXT` (dest `label`), `--label` als deprecated Alias mit stderr-Warnung. `allow_abbrev=False` bereits gesetzt (`scripts/sync.py:223`).

- [ ] Step 1: Test schreiben (fail), `tests/test_sync_cli_flag_disjoint.py`:
  - `test_no_two_long_options_differ_only_by_trailing_s`: alle `option_strings` aus `_build_arg_parser()._actions` sammeln; Assertion: für jedes Paar `a, b` gilt nicht `a + "s" == b`.
  - `test_backup_label_sets_label`: `_build_arg_parser().parse_args(["--backup", "--backup-label", "x"]).label == "x"`.
  - `test_legacy_label_alias_still_parses`: `parse_args(["--backup", "--label", "x"]).label == "x"`.
  - `test_label_without_backup_warns`: `--label x` ohne `--backup` löst über den Handler/Validator eine Warnung auf stderr aus (capsys, Text enthält `--backup`).
  - `test_label_alias_warns_once_on_stderr`: Warnung enthält `--backup-label`.
- [ ] Step 2: Implementieren: `add_argument("--backup-label", "--label", dest="label", ...)` ist für die Warnung zu wenig; stattdessen eigener `--backup-label` und `--label` mit `dest="legacy_label"`, Normalisierung in einer kleinen Funktion `_normalize_label_flags(args)` analog `_normalize_check_dry_run` (`scripts/sync.py:811`), Aufruf in `main()` (`:808-811`-Block). `--help`-Text von `--backup` (`:455`) auf `--backup-label` umstellen.
- [ ] Step 3: `docs/api/cli-reference.md:209` und `scripts/lib/backup.py:18` auf `--backup-label` umstellen; `tests/test_cli_smoke_multi_provider.py:101` nutzt `--label` weiter (Alias) und bleibt unverändert grün.
- [ ] Step 4: Verifikation: `python3 -m pytest tests/test_sync_cli_flag_disjoint.py` grün; `python3 -m pytest tests/test_cli_smoke_multi_provider.py` grün; `python3 scripts/sync.py --validate` ohne Fehler.
- [ ] Step 5: Commit `fix: rename sync --label to --backup-label with alias`.

Hinweis zum Referenzplan: T21 Step 2 verlangt "`--label` nicht umbenennen" und der Test `test_help_distinguishes_label_and_labels` bleibt gültig. Nach Task 1 ist die Umbenennung bereits erledigt; der T21-Test prüft nur noch, dass `--labels` ein eigener, eindeutig beschriebener Schalter ist (siehe Abweichung 4).

### Task K: Kern #1188 ausführen (Referenz, kein neuer Inhalt)

**Agent:** `senior-developer` · **Depends on:** Task 1, Phase E gemergt · **Größe:** XL
Ausführung nach `docs/plans/2026-11-09-issue-label-taxonomy-plan.md`: T1 bis T30 in der dortigen Reihenfolge und Meilenstein-Schnitt (Abschnitt "Kritische Tasks", `:1177`). Wrapper-Pflichten:

- [ ] Step 1: Vor Start Freshness-Check: Basis des Referenzplans ist `aaed14c2`, Ziel ist aktueller origin/main; Zeilenanker des Referenzplans (z.B. `scripts/lib/config.py:2673-2734`, `scripts/sync.py:757-787`, `scripts/admin-server.py:234-259`) neu prüfen.
- [ ] Step 2: `pipeline_stages` des Referenzplans bleibt dort ungebunden; ein Pipeline-Lauf über Phase F nutzt dieses Frontmatter (`implement: 4`) und delegiert an die T-Blöcke.
- [ ] Step 3: Nach T21 und T25: `python3 scripts/sync.py --validate` und `python3 -m pytest tests/test_issue_labels_cli.py tests/test_issue_conventions_golden.py` grün (Namen laut Referenzplan File Structure).
- [ ] Step 4: Beim Kern vermerkte Kinder-Nicht-Ziele einhalten: T14 löst #1201 nicht, T26 ändert die alte Conventions-View nicht (Referenzplan F-1/F-4, `:1154,1157`).
- Acceptance: alle 30 Tasks des Referenzplans abgehakt, `enabled: false` byte-identisch (AC-9, Golden-Test), kein Token in Ausgaben (AC-8).

### Task 3: #1202 Priority kanonisch (M, nach Kern-T9/T13/T23, Spec-Gate Task 0)

**Agent:** `developer` · **Depends on:** Task 0 (APPROVED), Task K (T9, T13, T23) · **Größe:** M
**Files:** Modify `scripts/lib/issue_conventions.py`, `scripts/lib/consistency/placeholders.py`, `scripts/lib/consistency/issue_labels.py`, `agents/1-generic/meta-feedback.md`, `agents/1-generic/bug-feature-analyzer.md`; Create `tests/test_issue_priority_canonical.py`
**Interfaces:** Produces `render_priority_table(resolved) -> str` (Signatur-Stil der Kern-Renderer aus T9; exakte Signatur nach Kern-T9 gegen den dann existierenden Code lesen, hier **nicht** verifizierbar, siehe Nicht verifiziert), Platzhalter `{{ISSUE_PRIORITY_TABLE}}`, Check-ID `template.duplicate-priority-definition`. Consumes Kern: `priority`-Achse (`priority.values.<P>.description`).

- [ ] Step 1: Tests (fail): `test_priority_table_lists_p0_to_p3`; `test_meta_feedback_has_no_priority_literal` (Template enthält `{{ISSUE_PRIORITY_TABLE}}`, keine Zeile `Severity: P0-P3`; Ist: `meta-feedback.md:48`); `test_bfa_matrix_replaced_by_placeholder` (Ist: Tabelle `bug-feature-analyzer.md:93-97`, Output-Contract `:117`); `test_duplicate_priority_definition_rule_fires` (Template mit lokaler P0-P3-Tabelle + verfügbarem Block => Finding `template.duplicate-priority-definition`); `test_placeholder_registered` (in `_BUILTIN_VARS`); `test_incident_responder_and_template_auditor_untouched` (`incident-responder.md:72,126`, `template-auditor.md:114` bleiben, kein Fund).
- [ ] Step 2: Implementieren. `severity`-/`status`-Achse **nicht** (Entscheidung F-neu-4).
- [ ] Step 3: Verifikation: `python3 -m pytest tests/test_issue_priority_canonical.py tests/test_issue_labels_consistency.py tests/test_issue_conventions_golden.py` grün (Golden unverändert: `enabled:false` byte-identisch, daher Legacy-Pfad via `LEGACY_ROLE_BLOCKS`); `python3 scripts/sync.py --validate`.
- [ ] Step 4: Commit `feat: add canonical issue priority table placeholder`.

### Task 2: #1201 Namespace-Default und Migrationswarnung (M, nach Task 3, Spec-Gate Task 0)

**Agent:** `developer` · **Depends on:** Task 0 (APPROVED), Task K (T5, T7, T14) · **Größe:** M
**Files:** Modify `config/conventions-presets.yaml`, `scripts/lib/conventions.py`; Create `tests/test_conventions_issue_namespace.py`
**Interfaces:** Consumes `_render_git_issue_naming(spec: dict) -> str` (`scripts/lib/conventions.py:277`), Preset-Schlüssel `issues.labels.namespace` (`config/conventions-presets.yaml:56,93,125`, jeweils `"type: {type}"`), Kern-Projektion (T7). Produces: Preset-Default ohne `": "`, Warnung bei Alt-Wert.

- [ ] Step 1: Tests (fail): `test_no_label_name_contains_colon_space` (alle drei Presets, gerenderter Block); `test_github_projection_pinned` und `test_gitlab_projection_pinned` (pro Adapter exakter Soll-String aus der freigegebenen Spec, Wert aus Task 0 Entscheidung zu `bug` vs. `type/bug`); `test_legacy_namespace_value_warns_not_silent` (Projekt-Override `type: {type}` => Warnung im Log, Wert wird nicht still übernommen); `test_single_axis_value_documented`.
- [ ] Step 2: Presets (drei Stellen) auf den Spec-Wert; `_render_git_issue_naming` darf das Label nicht mehr als freie Namespace-Prosa rendern, sondern aus dem Resolver, sobald `issue-conventions.enabled: true`; bei `false` bleibt Ausgabe byte-identisch außer dem Default-Wert. **Achtung:** Preset-Wert ändern verändert `GIT_ISSUE_NAMING_BLOCK` für Projekte mit `enabled: false` => AC-9 des Kerns betrifft das nur, wenn die Golden-Tests `GIT_ISSUE_NAMING_BLOCK` pinnen; Test `tests/test_conventions_migration_invariant.py` vorher lesen (nicht verifiziert, ob er den Wert pinnt; Entscheidung F-neu-5).
- [ ] Step 3: Verifikation: `python3 -m pytest tests/test_conventions_issue_namespace.py tests/test_conventions_migration_invariant.py tests/test_conventions_platform_cascade.py`; `python3 scripts/sync.py --validate`.
- [ ] Step 4: Commit `fix: replace type namespace label default with axis projection`.

### Task 4: #1204 Admin-UI inerte `issues.*`-Felder (S/M, zweistufig)

**Agent:** `developer` · **Depends on:** Teil 1: Task 1 (nur Ordnung); Teil 2: Task K (T26) · **Größe:** S + M
**Files:** Modify `docs/ui/admin-ui.html`; Create `tests/test_admin_ui_conventions_inert_fields.py`
**Interfaces:** Consumes `DOMAIN_FIELDS` (`docs/ui/admin-ui.html:4189`, `issues` in `:4198-4203`: `title_format`, `types`, `labels.namespace`, `closing_keywords`), `viewProjectConventionsOverrides` (`:4156`), `saveProjectSection("conventions", ...)`. Consumer des einzigen wirksamen Feldes: `variables["ISSUE_LANGUAGE"]` aus `issues.language` (`scripts/lib/config.py:2720-2722`). Einziger Renderer-Consumer der vier Felder: `_render_git_issue_naming` (`scripts/lib/conventions.py:277`, aufgerufen `:132`).

- [ ] Step 1 (Teil 1): Tests (fail): `test_issues_domain_fields_include_language` (Eintrag `[["language"], "language", "scalar"]` in `DOMAIN_FIELDS.issues`, Regex/Text-Parse der HTML-Datei); `test_inert_fields_marked_documentation_only` (Hinweistext "documentation only" für die vier Felder); Wert-Test: jedes `DOMAIN_FIELDS`-Feld hat einen Consumer-Eintrag in einer Test-Liste (`ISSUE_LANGUAGE` für `language`, `GIT_ISSUE_NAMING_BLOCK` für die vier anderen), sonst Fehler.
- [ ] Step 2: `DOMAIN_FIELDS.issues` um `language` erweitern, Hinweis-Badge für die vier Felder.
- [ ] Step 3 (Teil 2, nach Kern-T26): View auf die neue Taxonomie-Sektion verweisen oder `issues`-Domain aus der Overrides-View entfernen (Entscheidung F-neu-6; plant nur den entscheidungsfreien Teil 1 vor).
- [ ] Step 4: Verifikation: `python3 -m pytest tests/test_admin_ui_conventions_inert_fields.py tests/test_contract_labels.py`; `python3 scripts/sync.py --validate`.
- [ ] Step 5: Commit `fix: mark inert issues fields and expose issues.language in UI`.

### #1211 — kein Task (gesperrt)

Blockiert durch #1188-Kern **und** Pilot-Kriterium aus Issue (ein Release-Zyklus mit `enabled: true` in einem Pilotprojekt, Issue #1211 Kriterium 1). Beides ist heute nicht erfüllt/prüfbar. Nur Vorbereitung ohne Code: nach F-PR2 Kommentar im Issue mit Verweis auf Referenzplan K-1/F-5 und die vier ACs. Ausführung (Default-Flip, `LEGACY_ROLE_BLOCKS`-Löschung, Template-Cleanup in **einem** Change) erst nach Entscheidung F-neu-3.

## Abweichung zur Roadmap

1. Roadmap: "Phase F, 6 Issues, ein PR". Befund: Kern allein hat 30 Tasks; Schnitt in vier PRs nötig (Entscheidung F-neu-1).
2. #1201 Issue-Text: GitHub-Projektion `bug` (flach), Referenzplan K-7 und F-1 (`:1154`): `type/…`. Widerspruch zwischen Issue-AC "GitHub = `bug`" und Plan; Task 0 muss das klären.
3. Roadmap Welle 2 setzt #1141 (Phase C) vor F; Kette im Referenzplan: `#1188 -> #1181 -> #1141`. #1141 steht dort **nach** #1188. Konfliktfläche `config/project-config.schema.json`.
4. Roadmap: "#1203 prospektiv, erst nach #1188-Umsetzung". Befund: `--label` existiert heute (`scripts/sync.py:456`), das Issue verlangt Entscheidung "vor oder mit der Einführung" von `--labels` (Issue #1203, Related). Plan zieht #1203 **vor** den Kern.
5. Roadmap/Issue #1204 nennt `docs/ui/admin-ui.html:4157`; Anker real: `viewProjectConventionsOverrides` `:4156`, `DOMAIN_FIELDS` `:4189-4204`. Issue-Anker `:4197-4202` verschoben um +1/+2 (`:4198-4203`).
6. Roadmap: #1201 Anker `conventions-presets.yaml:56,93,125` bestätigt. Issue #1201: `conventions.py:285,290` bestätigt.
7. Roadmap #1211 "verfrüht, blockiert durch #1188" bestätigt, zusätzlich Pilot-Gate (Issue-Text Kriterium 1).
8. Referenzplan `:1313-1316`: "#1201-#1204 werden nicht zugeordnet, solange die Titel nicht abgeglichen sind." Abgleich hier: #1201=F-1, #1202=F-2, #1203=F-3, #1204=F-4, #1211=F-5 (Titel/Beleg stimmen mit den Issue-Dumps überein). Der Referenzplan bleibt unverändert; Zuordnung gilt nur in diesem Wrapper.

## Offene Entscheidungen (neu)

1. **F-neu-1: PR-Schnitt.** (a) Empfehlung: vier PRs wie oben (F-PR1..4), Kern nach seinen Meilensteinen. (b) ein Phasen-PR, widerspricht der Praxis bei 30 Tasks.
2. **F-neu-2: #1141 vs. #1188 Reihenfolge** (Schema-Datei). (a) Empfehlung: Kette des Referenzplans (#1188 vor #1141), Phase C zieht #1141 aus Welle 2 heraus. (b) #1141 zuerst, dann #1188-T1 gegen das neue Schema rebasen.
3. **F-neu-3: #1211 Pilot.** (a) Empfehlung: Issue offen lassen, bis ein Pilotprojekt einen Release-Zyklus gelaufen ist. (b) Pilot-Gate streichen (Issue-Hinweis "Change the priority if the pilot gate is dropped").
4. **F-neu-4: #1202 `severity`/`status`-Achse.** Widerspricht D2 (drei Achsen) und D15 (Triage-Labels sind Nicht-Taxonomie) im Referenzplan. (a) Empfehlung: nicht modellieren, nur Priority kanonisieren; `severity` bleibt Incident-intern. (b) Spec-Revision mit vier/fünf Achsen.
5. **F-neu-5: #1201 Preset-Wert-Änderung bei `enabled: false`.** (a) Empfehlung: Default-Wert ändern und Golden-Test bewusst anpassen (Warnung dokumentieren). (b) Wert erst mit #1211-Flip ändern.
6. **F-neu-6: #1204 Teil 2.** (a) Empfehlung: `issues`-Domain aus der Overrides-View entfernen (nur `release`), Verweis auf neue Sektion. (b) Alte View auf die neue Taxonomie umbauen.

Bis zur Entscheidung sind nur entscheidungsfreie Teile ausführbar: Task 1, Task K (Referenzplan), Task 4 Teil 1.

## Frische-Check-Referenzen

- docs/plans/2026-11-09-issue-label-taxonomy-plan.md
- docs/specs/2026-11-09-issue-label-taxonomy-spec.md
- docs/specs/2026-11-11-issue-label-children-spec.md
- docs/superpowers/plans/2026-11-10-backlog-roadmap.md
- docs/superpowers/plans/2026-11-11-phase-d-guards-hooks.md
- scripts/sync.py
- scripts/lib/cli_commands.py
- scripts/lib/backup.py
- scripts/lib/config.py
- scripts/lib/conventions.py
- scripts/lib/issue_conventions.py
- scripts/lib/issue_adapters.py
- scripts/lib/consistency/placeholders.py
- scripts/lib/consistency/issue_labels.py
- config/conventions-presets.yaml
- config/issue-adapters.yaml
- config/project-config.schema.json
- docs/api/cli-reference.md
- docs/ui/admin-ui.html
- agents/1-generic/meta-feedback.md
- agents/1-generic/bug-feature-analyzer.md
- agents/1-generic/incident-responder.md
- agents/1-generic/template-auditor.md
- tests/test_sync_cli_flag_disjoint.py
- tests/test_conventions_issue_namespace.py
- tests/test_issue_priority_canonical.py
- tests/test_admin_ui_conventions_inert_fields.py
- tests/test_cli_smoke_multi_provider.py
- tests/test_conventions_migration_invariant.py
- tests/test_conventions_platform_cascade.py
- tests/test_contract_labels.py
- tests/test_issue_labels_cli.py
- tests/test_issue_conventions_golden.py
- tests/test_issue_labels_consistency.py
- symbol: _build_arg_parser
- symbol: _handle_backup
- symbol: _render_git_issue_naming
- symbol: _normalize_check_dry_run
- symbol: DOMAIN_FIELDS
- symbol: viewProjectConventionsOverrides
- symbol: ISSUE_LANGUAGE
- symbol: GIT_ISSUE_NAMING_BLOCK
- symbol: ISSUE_PRIORITY_TABLE
- symbol: LEGACY_ROLE_BLOCKS
- symbol: _BUILTIN_VARS
- issue: 1141
- issue: 1181
- issue: 1186
- issue: 1187
- issue: 1188
- issue: 1201
- issue: 1202
- issue: 1203
- issue: 1204
- issue: 1211

## Nicht verifiziert

- Keine Ausführung von Code oder Tests; alle erwarteten Testergebnisse sind Vorhersagen.
- Ob `from scripts.sync import _build_arg_parser` in Tests ohne Seiteneffekte importierbar ist (andere Tests importieren `scripts.lib.*`, `scripts.sync` nicht geprüft); Fallback `importlib` oder Subprozess.
- Exakte Signatur von `render_priority_table` und Namen der Kern-Renderer: Kern-Code existiert nicht in W, Task 3 liest sie nach Kern-T9.
- Ob `tests/test_conventions_migration_invariant.py` `GIT_ISSUE_NAMING_BLOCK` byte-genau pinnt (Task 2).
- Ob Phase-E-Plan/-Merge existiert; E-Plan nicht in W vorhanden.
- Ob die Kern-Zeilenanker (`config.py:2673-2734`, `sync.py:757-787`, `admin-server.py:234-259`, `placeholders.py:114-123`) auf `a3d65da4` noch stimmen: nur `sync.py:456`, `conventions.py:277-292`, `config.py:2720`, `admin-ui.html:4156-4204`, `conventions-presets.yaml:56,93,125` selbst gelesen.
- Ob `test_contract_labels.py` etwas mit `DOMAIN_FIELDS` zu tun hat (Grep-Treffer, Inhalt nicht gelesen).
- Ob `docs/ui/admin-ui.html` im Test per Textparse prüfbar ist (Muster in vorhandenen Admin-UI-Tests nicht geprüft).
- Graphify-Hinweise der Umgebung nicht ausgeführt (Grep/Read direkt genutzt).

## Self-Review

- Jedes Phase-F-Issue genau einmal: #1188 (Task K), #1203 (Task 1), #1202 (Task 3), #1201 (Task 2), #1204 (Task 4), #1211 (gesperrt, kein Task).
- Spec-Gates: Task 0 (Kinder-Addendum); #1188 per Referenz auf APPROVED Spec.
- Kein TBD/TODO-Platzhalter; offene Punkte stehen unter "Offene Entscheidungen" bzw. "Nicht verifiziert".
- Signaturen mit Evidenz: `_build_arg_parser` (`scripts/sync.py:217`), `_handle_backup` (`scripts/lib/cli_commands.py:1032`), `_render_git_issue_naming` (`scripts/lib/conventions.py:277`); `render_priority_table` ist ausdrücklich als nach Kern-T9 zu verifizieren markiert.
- Reihenfolge E -> F-Kern -> D-Strom A (#1181) benannt.
