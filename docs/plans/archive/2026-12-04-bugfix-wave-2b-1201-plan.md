---
pipeline_stages:
  implement: 1   # Stage `implement` (plan-driven) -> Schritt 1 = Task 1 (Agent: developer); Tasks 1-4 sind der PR-B-Umfang
status: umgesetzt (2026-12-04)
date: 2026-12-04
spec-id: SPEC-bugfix-wave-2-2026-12-04
klasse: L
branch: fix/bugfix-wave-2b-2026-12-04
base-commit: 74e2eeb4
closes:
  - "#1201"
---

# Bugfix-Welle 2 / PR-B (#1201) — Implementation Plan

> Status: geplant (2026-12-04). Spec-ID: `SPEC-bugfix-wave-2-2026-12-04`. Branch
> `fix/bugfix-wave-2b-2026-12-04`, Basis `74e2eeb4` (nach Merge von PR-A). **Nur PR-B
> (#1201)**: 12 Dateien (4 Source/Config, 4 Test, 2 Golden-Fixture, 2 Hash-Manifest).
> `#1428`/PR-A und `#1430` sind ausdrücklich nicht Teil dieses Plans.
>
> Alle Datei:Zeilen-Angaben der Spec sind symbolisch; sie wurden für diesen Plan am
> Arbeitsbaum inhaltlich nachgeprüft (Ergebnis unter „Spec-Drift (V0)"). Ein
> `git rev-parse` war in dieser Session nicht ausführbar; die Zeilenanker stimmen mit
> dem Inhalt am Arbeitsbaum überein.

**Goal:** Kein Emissionspfad des Frameworks erzeugt mehr ein Label-Literal der Form
`<axis>: <value>`. Der `GIT_ISSUE_NAMING_BLOCK` bleibt dreizeilig und für
`_split_git_issue_naming_block` konsumierbar; die Presets deklarieren keinen
Label-Namespace mehr; ein Legacy-Projekt-Override wird sanft neutralisiert und genau
einmal pro `build_variables()`-Aufruf gewarnt. Die plattformprojektierte Taxonomie
(`ISSUE_TAXONOMY_TABLE`, `project_label`) bleibt die einzige Quelle echter Label-Namen.

**Architecture:** Drei kleine, unabhängige Eingriffe ohne neuen Layer (Spec IC-1201-1..4,
ADR-4/ADR-5): (a) `conventions._render_git_issue_naming` bekommt einen Fallback —
Namespace nicht-leer und ohne `": "` wird wie bisher emittiert, sonst die neutrale Zeile;
(b) `issue_conventions._LEGACY_GIT_LABEL_MAP` (der Splitter-Fallback im
`issue-conventions`-Disabled-Modus) trägt exakt dieselbe neutrale Zeile;
(c) `config._build_convention_variables` warnt einmalig, wenn ein Projekt-Override noch
`labels.namespace` mit `": "` setzt. Die Presets verlieren ihre drei `labels:`-Blöcke,
damit der Default still bleibt. Renderer-Ausgabe bleibt **genau drei Zeilen**
(`agent_sync.py:204-227`), die Titel- und Closing-Zeile sind byte-identisch.

**Tech Stack:** Python 3.9 (Stdlib + PyYAML), pytest, YAML-Presets
(`config/conventions-presets.yaml`), Markdown-Block-Renderer, `scripts/sync.py` als CLI,
`scripts/rebaseline.py` als Rebaseline-Helper.

**Spec:** docs/specs/2026-12-04-bugfix-wave-2-spec.md

**Spec-ID (Trace-Anker):** `SPEC-bugfix-wave-2-2026-12-04`

**Estimated effort:** `effort-estimator` (Textverweis, keine eigene Schätzung) — Klasse L
über 12 Dateien, aber drei Zeilen-Logik-Änderungen plus ein Rebaseline-Zyklus. Der
kritische Pfad ist Task 4 (Rebaseline + Diff-Gate), nicht die Code-Änderung; Tasks 1-2
sind je ein Commit-fähiger, kleiner Eingriff.

**Assumptions:** (1) `python3 scripts/sync.py --check` ist auf `74e2eeb4` Exit 0 — wenn
nicht, ist das eine Baseline-Rotstelle und **kein** PR-B-Problem (STOP, Meldung an den
Orchestrator). (2) Im Self-Host-Repo setzt `.meta-config/project.yaml:387` nur
`conventions-preset: default` und keinen `conventions.issues.labels`-Override
(verifiziert), daher warnt der Self-Host-Lauf nicht. (3) Es existiert kein weiterer
Konsument des Legacy-Literals außer `_LEGACY_GIT_LABEL_MAP` und dem Preset-Default
(verifiziert per Grep über `scripts/`, `tests/`, `agents/`). (4) Die beiden
Golden-Fixtures sind Freeze-Fixtures und werden **nicht** von `sync.py` geschrieben;
`git-payload-attribution/git.md` wird von `test_git_sentinel_gh_scope.py:291-293` gegen
den Live-Render verglichen, `slimming-golden/git.md` von
`test_template_slimming_equivalence.py:1604`. (5) `_FIXTURE_TREES` und die beiden
`hashes.json` werden ausschließlich vom Rebaseline-Helper geschrieben
(`rebaseline_pipeline.py:163-285`), nie von Hand.

**Re-Planning:** Nach Task 2 prüfen, ob der Default-Render wirklich still ist (keine
Warnung bei `build_variables({}, REPO_ROOT)`), nach Task 3, ob die Fixture-Bytes
wirklich dem Render entsprechen (nicht geraten), nach Task 4, ob der Diff exakt die
12 Dateien umfasst. Nach jedem Task: Annahmen (1)-(5) gegen den Baum prüfen, Plan
anpassen statt einfrieren.

## Global Constraints

- **Scope geschlossen:** genau die 12 Dateien aus Spec §„Dateiliste PR-B (#1201), 12".
  Kein `conftest.py`, kein zusaetzliches Fixture, kein `VERSION`/`CHANGELOG.md`/
  `agent-meta-version` (kein Bump, ADR-6), keine `docs/ui/admin-ui.html`-Änderung.
- **Block bleibt dreizeilig (R5):** `_split_git_issue_naming_block` verlangt exakt drei
  `\n`-getrennte Zeilen mit den Präfixen `**Issue-Titel-Format:** `, `**Labels:** `,
  `**Closing-Keywords:** `. Eine zweizeilige Ausgabe würde den Custom-Override-Pfad
  still auf die Konstante zurückfallen lassen.
- **Neutrale Zeile, wortgleich (IC-1201-1/-2):**
  `**Labels:** exactly one label per issue type from the project's label taxonomy.`
  Kein Backtick, kein `": "`, kein Rohwert. Dieselbe Zeile in Renderer-Fallback und
  `_LEGACY_GIT_LABEL_MAP`; ein Test pinnt die Gleichheit.
- **Namespace-Regel unverändert für Custom-Werte (ADR-4):** nicht-leer **und** ohne
  `": "` wird weiter als ``**Labels:** `<namespace>` (Namespace-Label je Issue-Type).``
  emittiert — der Admin-UI-Consumer-Pin
  (`tests/test_admin_ui_conventions_overrides_section.py:13,16`) bleibt gültig.
- **Warnung einmal pro `build_variables()`-Aufruf (F10):** nicht „pro Sync-Lauf";
  `build_variables` läuft auch im Test-Repo-Pfad (`cli_commands.py:285-286`). Read-only,
  kein Config-Schreibzugriff, keine Fehler-/Exit-Code-Änderung.
- **Kein `type: ` im Labels-Block (AC-1201.1):** die Titel-Zeile
  (`` `<type>: <description>` ``) enthält kein `"type: "`-Substring (Winkelklammer), ist
  aber ausdrücklich ausgenommen; die Assertion prüft nur benannte Zeilen, nie den
  Gesamttext ohne Kontext.
- **TDD-Reihenfolge:** je Task Test zuerst rot, dann implementieren, dann grün, dann
  Commit. Rot-Beleg ist Pflicht und wird im Task protokolliert.
- **Datei-Ownership:** `tests/test_issue_label_namespace.py` wird von Task 1 (Create)
  und Task 2 (Modify) berührt, `scripts/lib/*` je genau einmal. Die Berührung ist über
  `Depends on:` strikt sequenziell, nie in einer Parallelgruppe.
- **Commit-Struktur (Spec §PR-/Commit-Struktur):** drei Commits — `fix(conventions): …`
  (Task 1), `fix(config): …` (Task 2), `chore: refresh git render hashes, fixtures and
  ac01 baseline` (Task 3+4). Zwischen Commit 1 und Commit 3 sind die Golden-/Digest-Pins
  **absichtlich rot** (der Rebaseline-Zyklus ist per Spec der letzte Commit); der
  Branch-Zustand nach Task 4 ist grün (AC-1201.6/.7). Nicht in diesem Zwischenzustand
  pushen.
- **Commits:** Conventional Commits, Englisch, Imperativ, ≤ 72 Zeichen, kein BOM
  (erste Zeile ab Byte 0 mit dem Typ); `git add` nur mit expliziten Pfaden. Secret-Scan
  vor jedem Commit; ein Finding blockiert.
- **Kein `isolation: "worktree"`**; Arbeit direkt im Projektverzeichnis. Push/Tag/Branch
  ausschließlich `git`-Rolle.

## File Structure

```
config/
  conventions-presets.yaml                 Modify   drei labels:-Blöcke entfernen (T1)
scripts/lib/
  conventions.py                           Modify   Neutral-Fallback + Konstante (T1)
  issue_conventions.py                     Modify   _LEGACY_GIT_LABEL_MAP (T1)
  config.py                                Modify   Einmal-Warnung (T2)
tests/
  test_issue_conventions_golden.py         Modify   GIT_FRAGMENT neutral (T1)
  test_issue_label_namespace.py            Create   neue Pins (T1), Warnung/F11 (T2)
  fixtures/slimming-golden/git.md          Modify   Labels-Zeile neutral (T3)
  fixtures/git-payload-attribution/git.md  Modify   Labels-Zeile neutral (T3)
  fixtures/ac01-baseline/hashes.json       Modify   9 git-Einträge (T4, Tool)
  test_opencode_v2_surface.py              Modify   2 _FIXTURE_TREES-Digests (T4, Tool)
  test_project_context_injection_render.py Modify   _GOLDEN_CORPUS_SHA256-Pin (T4, Hand)
.meta-config/
  generated-file-hashes.json               Modify   3 git.md-Hashes (T4, Tool)
```

Zeilenanker am Arbeitsbaum (geprüft, siehe „Spec-Drift (V0)"):

| Datei | Anker | Inhalt |
|---|---|---|
| `config/conventions-presets.yaml` | `58-59`, `95-96`, `127-128` | drei `labels:` / `namespace: "type: {type}"`-Blöcke |
| `scripts/lib/conventions.py` | `277-292` | `_render_git_issue_naming`, `:285` liest, `:290` emittiert |
| `scripts/lib/issue_conventions.py` | `822` | `_LEGACY_GIT_LABEL_MAP` |
| `scripts/lib/config.py` | `3653-3661`, `3683-3689` | `_conv_log`, `resolve_conventions`, Render-Loop |
| `scripts/lib/agent_sync.py` | `204-227`, `230-260` | Splitter (3-Zeilen-Vertrag), Overlay (unverändert) |
| `tests/test_issue_conventions_golden.py` | `94-102`, `133-135` | `GIT_FRAGMENT` + Byte-Identitäts-Pin |
| `tests/fixtures/slimming-golden/git.md` | `158` | `**Labels:** exactly one label per issue type from the project's label taxonomy.` |
| `tests/fixtures/git-payload-attribution/git.md` | `152` | dito |
| `tests/fixtures/ac01-baseline/hashes.json` | `38, 227, 328, 476, 663, 790, 890, 1027, 1155` | 9 git-Einträge (7 `git.md` + Codex `git.toml` + Copilot `git.agent.md`; `227` = Codex `git.toml`, `476` = Copilot `git.agent.md`) |
| `.meta-config/generated-file-hashes.json` | `54, 213, 361` | `.claude`/`.gemini`/`.opencode` `git.md` |
| `tests/test_opencode_v2_surface.py` | `5613-5617` | `_FIXTURE_TREES` (ac01-baseline, slimming-golden) |

## Übersicht

| # | Step | Agent | Depends on | Acceptance criteria |
|---|---|---|---|---|
| 1 | Renderer-Fallback + Legacy-Konstante + Presets + Golden-Fragment | developer | — | AC-1201.1/.3/.4/.5 grün; Block 3-zeilig; Default still |
| 2 | Einmal-Warnung in `_build_convention_variables` | developer | 1 | AC-1201.2 grün; genau eine Warnung je `build_variables`-Aufruf |
| 3 | Golden-Fixtures auf die neutrale Zeile | developer | 2 | AC-1201.6 (Fixture-Zeilen) grün; `git-payload-attribution` == Live-Render |
| 4 | Rebaseline (9+3 Hashes, 2 Digests, 1 Golden-Pin) + Voll-Gates | developer | 3 | AC-1201.6/.7/.8 grün; Delta = genau 12 Dateien |

---

### Task 1: Neutral-Fallback im Renderer, Legacy-Konstante, Presets ohne Namespace

**Files:**
- Modify: config/conventions-presets.yaml
- Modify: scripts/lib/conventions.py
- Modify: scripts/lib/issue_conventions.py
- Modify: tests/test_issue_conventions_golden.py
- Create: tests/test_issue_label_namespace.py

**Agent:** developer
**Depends on:** —

**Interfaces:** Produces: `conventions._NEUTRAL_GIT_LABEL_LINE: str`,
`conventions._render_git_issue_naming(spec: dict) -> str` (Signatur unverändert, Ausgabe
weiter 3 Zeilen) und `issue_conventions._LEGACY_GIT_LABEL_MAP: str` mit identischem Wert
(IC-1201-1/-2/-4). Consumes: `agent_sync._split_git_issue_naming_block(block)`
(`agent_sync.py:204-227`, 3-Zeilen-/Präfix-Vertrag),
`conventions.load_conventions_presets(agent_meta_root)`
(`conventions.py:34-40`), `config.build_variables(config, agent_meta_root)`
(`config.py:3696`).

- [x] Step 0: Baseline notieren — `python3 scripts/sync.py --check` (erwartet Exit 0) und
      `rtk git status --porcelain` (erwartet: nur diese Plandatei untracked). Nicht-Null
      bei `--check` ⇒ STOP, Baseline-Rotstelle melden, kein Rebaseline in PR-B.
- [x] Step 1: Tests schreiben (rot) in `tests/test_issue_label_namespace.py`
      (Modulkopf wie `tests/test_issue_language.py:1-16`; Imports
      `from lib.config import build_variables`,
      `from lib.conventions import _render_git_issue_naming, load_conventions_presets`,
      `from lib.issue_conventions import _LEGACY_GIT_LABEL_MAP`,
      `REPO_ROOT = Path(__file__).resolve().parent.parent`; zwei Konstanten
      `NEUTRAL_LABELS_LINE` und `LEGACY_LABELS_LINE` wortgleich zur Spec):
      - `test_disabled_git_block_uses_neutral_label_line` — AC-1201.1:
        `variables, _ = build_variables({}, REPO_ROOT)`, `block =
        variables["GIT_ISSUE_NAMING_BLOCK"]`, `labels = block.split("\n")[1]`;
        `labels == NEUTRAL_LABELS_LINE`; `"type: " not in labels`; kein Backtick-Token
        der Form `<axis>: <value>` (Regex auf dem Labels-String, z. B.
        `re.search(r"\x60[a-z-]+: <[a-z-]+>\x60", labels) is None`);
        `LEGACY_LABELS_LINE not in block`.
      - `test_disabled_git_block_lines_stay_splitter_compatible` — R5: `len(
        block.split("\n")) == 3`; Präfixe `**Issue-Titel-Format:** `, `**Labels:** `,
        `**Closing-Keywords:** `; die Titel-Zeile enthält weiter
        `` `<type>: <description>` ``.
      - `test_custom_namespace_without_colon_space_is_rendered` — AC-1201.3:
        `config = {"conventions": {"issues": {"labels": {"namespace": "kind/{type}"}}}}`,
        `build_variables(config, REPO_ROOT)`, Labels-Zeile ==
        ``"**Labels:** `kind/<type>` (Namespace-Label je Issue-Type)."``.
      - `test_legacy_git_label_map_equals_neutral_line` — IC-1201-2-Ein-Quelle-Pin:
        `_LEGACY_GIT_LABEL_MAP == NEUTRAL_LABELS_LINE`.
      - `test_presets_declare_no_issue_label_namespace` — AC-1201.4:
        `presets = load_conventions_presets(REPO_ROOT)`; für `default`, `calver`,
        `conventional-strict`: `assert not (presets[name]["issues"].get("labels")
        or {}).get("namespace")`.
- [x] Step 2: `python -m pytest -q tests/test_issue_label_namespace.py` — Fehlschlag
      belegen (AssertionError auf der Labels-Zeile zählt als Rot-Beleg).
- [x] Step 3: Implementieren:
      - `scripts/lib/conventions.py`: Modulkonstante
        `_NEUTRAL_GIT_LABEL_LINE = "**Labels:** exactly one label per issue type from the
        project's label taxonomy."` direkt über `_render_git_issue_naming`; in der
        Funktion `labels = spec.get("labels")`, `raw = (labels.get("namespace") if
        isinstance(labels, dict) else "") or ""`, `namespace = raw.replace("{", "<")
        .replace("}", ">")`; dann
        `labels_line = (f"**Labels:** `{namespace}` (Namespace-Label je Issue-Type)."
        if namespace and ": " not in namespace else _NEUTRAL_GIT_LABEL_LINE)`; die
        Rückgabe emittiert `labels_line` an Stelle von Zeile 290. Titel-/Types-/Keyword-
        Pfad unverändert (F11: `labels: null` ⇒ neutral, kein `AttributeError`).
      - `scripts/lib/issue_conventions.py:822`: `_LEGACY_GIT_LABEL_MAP` auf denselben
        String setzen, mit Kommentar `# #1201: single source is
        conventions._NEUTRAL_GIT_LABEL_LINE` (kein Cross-Import, Modul-Zyklus vermeiden;
        die Gleichheit pinnt der Test aus Step 1).
      - `config/conventions-presets.yaml`: die drei `labels:`-Blöcke (`:58-59`, `:95-96`,
        `:127-128`) entfernen; `title_format`, `types`, `closing_keywords`, `language`
        bleiben unverändert (IC-1201-4).
      - `tests/test_issue_conventions_golden.py`: `GIT_FRAGMENT` (`:94-102`) auf die
        neutrale Labels-Zeile umstellen (Titel- und Closing-Zeile byte-identisch lassen).
        `test_git_overlay_keeps_custom_conventions_override` (`:157-171`) **nicht**
        ändern: es speist einen vorab gesplitteten synthetischen Block direkt in den
        Splitter, nicht durch den Renderer.
- [x] Step 4: `python -m pytest -q tests/test_issue_label_namespace.py
      tests/test_issue_conventions_golden.py tests/test_issue_conventions_role_blocks.py
      tests/test_issue_conventions_resolver.py` — grün (AC-1201.5-Regression:
      `test_gitlab_type_uses_double_colon` `:334`, `test_github_uses_slash` `:351`
      bleiben unverändert grün).
- [x] Step 5: `python -m pytest -q tests/test_conventions_migration_invariant.py
      tests/test_admin_ui_conventions_overrides_section.py
      tests/test_variable_builder_active_set.py` — grün (Block weiterhin vorhanden,
      Consumer-Pin weiter gültig). Bewusste Invarianten-Abweichung
      (`test_conventions_migration_invariant.py:1-6` vs. `:81-87`) im Commit-Body
      benennen.
- [x] Step 6: Commit: `fix(conventions): stop emitting legacy label namespaces`.

**Akzeptanz:** AC-1201.1, .3, .4, .5 grün; Block 3-zeilig mit den drei Präfixen;
`_LEGACY_GIT_LABEL_MAP` == Renderer-Fallback; Self-Host-Render ohne Warnung.
Erwartet rot ab hier (bis Task 4): `tests/test_template_slimming_equivalence.py`,
`tests/test_git_sentinel_gh_scope.py::test_golden_c_matches_variant_c_render`,
`tests/test_opencode_v2_surface.py::test_ac_t4_fixtures_unchanged`,
`tests/test_ac01_render_identity.py` (beide Tests `test_ac01_render_identical_to_manifest`
und `test_ac01_detects_drift`),
`tests/test_project_context_injection_render.py::test_golden_gate_file_untouched_by_this_issue`.

---

### Task 2: Einmal-Warnung für Legacy-Projekt-Override

**Files:**
- Modify: scripts/lib/config.py
- Modify: tests/test_issue_label_namespace.py

**Agent:** developer
**Depends on:** 1

**Interfaces:** Produces: Warnpfad in `config._build_convention_variables(variables,
config, agent_meta_root, active_set=None) -> None` (IC-1201-3); genau eine
`SyncLog.warning`-Zeile pro Aufruf, die `issue-conventions` und `#1201` enthält.
Consumes: `conventions.resolve_conventions(config, agent_meta_root) -> dict`
(`conventions.py:43-92`, liefert den effektiven `issues`-Spec inkl.
Projekt-Override), `SyncLog.warning(message, p0=False)` (`log.py:59-61`, druckt auf
`stderr` und dedupliziert je Instanz).

- [x] Step 1: Tests schreiben (rot) in `tests/test_issue_label_namespace.py`:
      - `test_legacy_override_renders_neutral_line_and_warns_once(capsys)` — AC-1201.2:
        `config = {"conventions": {"issues": {"labels": {"namespace": "type: {type}"}}}}`,
        **ein** `variables, _ = build_variables(config, REPO_ROOT)`; Labels-Zeile ==
        `NEUTRAL_LABELS_LINE`; `LEGACY_LABELS_LINE not in variables[
        "GIT_ISSUE_NAMING_BLOCK"]`; `err = capsys.readouterr().err`;
        `lines = [l for l in err.splitlines() if "#1201" in l]`; `len(lines) == 1`;
        `"issue-conventions" in lines[0]`.
      - `test_null_labels_render_neutral_without_crash` — F11:
        `_render_git_issue_naming({"title_format": "{type}: {description}", "types":
        ["feat"], "labels": None, "closing_keywords": ["Fixes"]})` liefert 3 Zeilen,
        Labels-Zeile == `NEUTRAL_LABELS_LINE`, kein `AttributeError`.
      - `test_default_build_emits_no_label_warning(capsys)` — Non-Regression:
        `build_variables({}, REPO_ROOT)`, `capsys.readouterr().err` enthält kein
        `#1201` (Presets deklarieren nichts mehr).
- [x] Step 2: `python -m pytest -q tests/test_issue_label_namespace.py -k "warn or null
      or no_label_warning"` — Fehlschlag belegen (fehlende stderr-Zeile / `TypeError`
      auf `None.get` zählen).
- [x] Step 3: Implementieren in `scripts/lib/config.py` **einmal** in
      `_build_convention_variables`, direkt nach dem `try/except` um
      `resolve_conventions` (`:3657-3661`) und vor dem Render-Loop (`:3683`):
      `_issues_spec = _resolved_conventions.get("issues")`;
      `_labels = _issues_spec.get("labels") if isinstance(_issues_spec, dict) else None`;
      `_namespace = ((_labels.get("namespace") if isinstance(_labels, dict) else "") or "")`;
      `if isinstance(_namespace, str) and ": " in _namespace: _conv_log.warning(
      f"conventions.issues.labels.namespace='{_namespace}': legacy label namespace is
      ignored — label names come from issue-conventions (#1201)")`. Kein
      `raise`, kein Schreibzugriff, keine Änderung an `variables`. Docstring der
      Funktion um den Warngrund ergänzen.
- [x] Step 4: `python -m pytest -q tests/test_issue_label_namespace.py
      tests/test_issue_language.py tests/test_conventions_migration_invariant.py
      tests/test_variable_builder_active_set.py` — grün.
- [x] Step 5: `python3 scripts/sync.py --check` — Exit 1 mit ausschließlich den
      `git.md`-Render-Diffs (erwartet, Rebaseline folgt in Task 4);
      stderr enthält **keine** `#1201`-Warnung (Self-Host hat keinen Override).
- [x] Step 6: Commit: `fix(config): warn on legacy issue label namespaces`.

**Akzeptanz:** AC-1201.2 grün; genau eine Warnung mit `issue-conventions` und `#1201`
je `build_variables`-Aufruf; Default-Lauf still; `labels: null` crasht nicht.

---

### Task 3: Golden-Fixtures auf die neutrale Labels-Zeile

**Files:**
- Modify: tests/fixtures/slimming-golden/git.md
- Modify: tests/fixtures/git-payload-attribution/git.md

**Agent:** developer
**Depends on:** 2

**Interfaces:** Produces: beide Freeze-Fixtures byte-gleich zum neuen Render
(`:158` bzw. `:152` tragen `NEUTRAL_LABELS_LINE`). Consumes: den Render aus Task 1
(`build_variables({}, REPO_ROOT)` + `agent_sync._apply_role_issue_convention_overrides`
+ `variables.substitute`/`strip_inactive_conditional_blocks`), verglichen in
`test_git_sentinel_gh_scope.py:291-293` (`test_golden_c_matches_variant_c_render`) und
`test_template_slimming_equivalence.py:1604`
(`test_golden_equivalence_and_normalization_marking`).

- [x] Step 1: Rot-Beleg abholen:
      `python -m pytest -q tests/test_git_sentinel_gh_scope.py` (rot:
      `test_golden_c_matches_variant_c_render`, Fixture trägt die Legacy-Zeile) und
      `python -m pytest -q tests/test_template_slimming_equivalence.py -k
      golden_equivalence` (rot: `git`-Diff genau auf der Labels-Zeile). Beide Ausgaben
      im Ledger notieren; wenn der Diff **mehr** als die Labels-Zeile zeigt ⇒ STOP
      (unerwartete Render-Drift melden, nicht die Fixture nachziehen).
- [x] Step 2: Fixture-Bytes aus dem Render ableiten, nicht raten. Einmalig im
      Repo-Root, Ausgabe prüfen und die eine Labels-Zeile in beiden Dateien ersetzen
      (Zeilenanker `tests/fixtures/slimming-golden/git.md:158`,
      `tests/fixtures/git-payload-attribution/git.md:152`):
      `python - <<'PY'`-Block mit
      `build_variables({}, Path.cwd())` → `_apply_role_issue_convention_overrides` →
      `substitute`/`strip_inactive_conditional_blocks` auf
      `agents/1-generic/git.md`, dann `[l for l in text.splitlines() if
      l.startswith("**Labels:**")]` ausgeben. Restliche Zeilen beider Fixtures bleiben
      unverändert (Frontmatter-Pins, Sentinel-Zeilen, Payload-Attribution-Blöcke).
- [x] Step 3: `python -m pytest -q tests/test_git_sentinel_gh_scope.py
      tests/test_template_slimming_equivalence.py -k "golden or sentinel"` — grün.
      Zusätzlich `python -m pytest -q tests/test_git_payload_attribution.py` — grün
      (die dort per Import geteilten `SCOPE_C`/`BASH_RULE_C`-Literale sind unberührt).
- [x] Step 4: Erwartet weiter rot (Task 4):
      `python -m pytest -q
      tests/test_opencode_v2_surface.py::test_ac_t4_fixtures_unchanged` — Rot-Beleg
      notieren (`slimming-golden`-Digest driftet).
- [x] Step 5: Commit (gemeinsam mit Task 4, Spec-Commit 3): kein eigener Commit;
      Änderungen bleiben bis zum Rebaseline staged-fähig liegen.

**Akzeptanz:** beide Fixtures tragen die neutrale Zeile; `git-payload-attribution/git.md`
ist byte-gleich zum Live-Render; `slimming-golden/git.md` weicht in genau einer Zeile vom
Vorstand ab.

---

### Task 4: Rebaseline (Hashes + Tree-Digests) und Voll-Gates

**Files:**
- Modify: .meta-config/generated-file-hashes.json
- Modify: tests/fixtures/ac01-baseline/hashes.json
- Modify: tests/test_opencode_v2_surface.py
- Modify: tests/test_project_context_injection_render.py

**Agent:** developer
**Depends on:** 3

**Interfaces:** Produces: konsistente Pin-Artefakte für den neuen `git`-Render —
3 `git.md`-Einträge in `.meta-config/generated-file-hashes.json`, 9 git entries
(7 `.md` + Codex `git.toml` + Copilot `git.agent.md`) in
`tests/fixtures/ac01-baseline/hashes.json`, 2 `_FIXTURE_TREES`-Digests
(`ac01-baseline`, `slimming-golden`) in `tests/test_opencode_v2_surface.py:5613-5617`,
plus die Neufestlegung von `_GOLDEN_CORPUS_SHA256` in
`tests/test_project_context_injection_render.py:950` (Golden-Corpus-Pin über
`slimming-golden/git.md`).
Consumes: `scripts/rebaseline.py` (Schritte `ac01`, `standalone`, `sync`, `topology`,
`digests`, `ceilings`; `rebaseline_pipeline.py:52-54`, Diff-Gate
`rebaseline.CLASS_ALLOWLIST:178-189`).

- [x] Step 1: `python3 scripts/rebaseline.py --check-only --reason "#1201"` — Diff-Gate
      lesen. Erwartet: `tests/fixtures/ac01-baseline/hashes.json` mit **genau** 9
      geänderten git-Einträgen (7 `git.md`: Claude, Continue, Gemini, KimiCode, Mammouth,
      Opencode, ZCode; plus Codex `git.toml` und Copilot `git.agent.md`),
      `.meta-config/generated-file-hashes.json` mit **genau** 3
      (`.claude`, `.gemini`, `.opencode`), `tests/test_opencode_v2_surface.py` mit
      **genau** 2 Digest-Literalen. Jede andere Zeile/Datei ⇒ STOP und als Drift melden
      (nicht mit breitem `--expect` freischalten). Erwartet rot an dieser Stelle:
      `tests/test_ac01_render_identity.py::test_ac01_render_identical_to_manifest` und
      `tests/test_ac01_render_identity.py::test_ac01_detects_drift` (beide gegen die alte
      `hashes.json`) sowie
      `tests/test_project_context_injection_render.py::test_golden_gate_file_untouched_by_this_issue`
      (`_GOLDEN_CORPUS_SHA256` gegen den geänderten `slimming-golden`-Corpus).
- [x] Step 2: `python3 scripts/rebaseline.py --check-only` muss zusätzlich
      `tests/fixtures/slimming-golden/git.md` und
      `tests/fixtures/git-payload-attribution/git.md` als Hand-Edit erkennen; falls das
      Gate sie blockiert, mit exakt diesen zwei Pfaden freigeben:
      `--expect tests/fixtures/slimming-golden/git.md
      --expect tests/fixtures/git-payload-attribution/git.md`. Kein `standalone/**`,
      kein `CLAUDE.md`/`AGENTS.md` im Delta (sonst STOP).
- [x] Step 3: Schreiben: `python3 scripts/rebaseline.py --reason "#1201: git render
      drops the legacy label namespace" --expect
      tests/fixtures/slimming-golden/git.md --expect
      tests/fixtures/git-payload-attribution/git.md` — Exit 0. Danach
      `rtk git status --porcelain` prüfen: genau die 12 Dateien dieses Plans; neu
      angelegtes `.meta-config/rebaseline-log.jsonl` **nicht** `git add`en (nicht Teil
      des Commit-Sets, kein versioniertes Artefakt).
- [x] Step 3b: `_GOLDEN_CORPUS_SHA256` (`tests/test_project_context_injection_render.py:950`)
      neu festlegen — den Ist-Wert mit dem modul-eigenen Helper `_golden_corpus_digest()`
      berechnen (nicht raten) und ausschließlich das Literal ersetzen.
- [x] Step 4: AC-1201.6-Kommando wortgleich:
      `python -m pytest -q tests/test_issue_conventions_golden.py
      tests/test_issue_label_namespace.py tests/test_issue_conventions_role_blocks.py
      tests/test_admin_ui_conventions_overrides_section.py
      tests/test_git_sentinel_gh_scope.py
      tests/test_opencode_v2_surface.py::test_ac_t4_fixtures_unchanged
      tests/test_opencode_v2_surface.py::test_fixture_tree_digests_consistent
      tests/test_project_context_injection_render.py::test_golden_gate_file_untouched_by_this_issue`
      — grün.
- [x] Step 5: AC-1201.7/.8: `python3 scripts/sync.py --check` Exit 0;
      `python3 scripts/sync.py --validate` Exit 0 ohne `placeholder`-Findings;
      `python3 scripts/sync.py --validate-spec-plan` ohne neues ERROR (WARNINGs sind
      dokumentierbar, DoD-Flag `spec-plan-traceability` ist aus).
- [x] Step 6: `python -m pytest -q` (Vollsuite) — Ergebnis protokollieren; bereits auf
      `74e2eeb4` rote Tests als Baseline-Rotstellen ausweisen, keine davon hier fixen.
- [x] Step 7: Commit: `chore: refresh git render hashes, fixtures and ac01 baseline`
      (enthält die Dateien aus Task 3 und Task 4).

**Akzeptanz:** AC-1201.6, .7, .8 grün; `--check` und `--validate` Exit 0; Delta exakt
12 Dateien, kein Bump, kein Render-Artefakt außerhalb der Liste.

---

## Spec-Drift (V0-Ergebnis)

Alle Zeilenanker der Spec treffen am Arbeitsbaum zu. Die folgenden Punkte sind
Konkretisierungen (kein Widerspruch) und für die Ausführung verbindlich:

1. `agent_sync.py:251-258` ist tatsächlich `:251-260` (der Overlay-Rumpf inkl.
   `merged_vars.update(legacy)`); die beschriebene Semantik stimmt. `agent_sync.py` wird
   in PR-B **nicht** geändert (nicht in der 12er-Liste).
2. Spec-Datei 5 (`tests/test_issue_conventions_golden.py`) nennt die betroffenen Stellen
   nicht: konkret `GIT_FRAGMENT` (`:94-102`) und
   `test_git_issue_block_byte_identical_when_disabled` (`:133-135`).
   `test_git_overlay_keeps_custom_conventions_override` (`:157-171`) bleibt unverändert —
   es prüft den Splitter mit einem synthetischen, vorab gesplitteten Block, nicht den
   Renderer.
3. `tests/test_issue_conventions_role_blocks.py:187-193` prüft nur die **Template**-Freiheit
   von `` `type: <type>` ``; der Test bleibt grün ohne Änderung und ist damit ein
   Regressions-Pin, kein Änderungsziel.
4. Die Kopplung, die Datei 8 (`git-payload-attribution/git.md`) erzwingt, ist
   `test_git_sentinel_gh_scope.py:291-293`: der Test vergleicht die Fixture gegen den
   Live-Render (`_render_git` → `build_variables({}, _REPO_ROOT)`), also **byte-gleich**.
   Die Spec nennt nur die Zeile `:152`; die Gleichheit ist der eigentliche Zwang.
5. Die Kopplung für Datei 7 (`slimming-golden/git.md`) ist
   `test_template_slimming_equivalence.py:1604`
   (`test_golden_equivalence_and_normalization_marking`, ein Test über alle 58 Rollen,
   nicht per `-k <role>` selektierbar). AC-1201.6 listet diese Datei nicht; Task 3 führt
   sie deshalb als zusätzliches Gate.
6. `pipeline_stages`-Werte müssen **int** sein: `pipelines.parse_plan_ref:687-696`
   castet `int(v)` und verwirft den ganzen Block bei einem nicht-numerischen Wert
   (Folge: `fallback_agent`). Der Plan schreibt daher `implement: 1` — Schritt 1 der
   Übersicht ist `developer`, damit löst die Stage auf `developer` auf. Ein literaler
   Wert `implement: developer` würde den Block still verwerfen.
7. `_LEGACY_GIT_LABEL_MAP` (`issue_conventions.py:822`) und
   `_render_git_issue_naming` (`conventions.py:277-292`) sind heute zwei unabhängige
   Literale. Die Spec fordert keinen gemeinsamen Import; der Plan pinnt die Gleichheit
   per Test (Task 1, `test_legacy_git_label_map_equals_neutral_line`), statt einen
   Modul-Zyklus zu riskieren.
8. `.meta-config/rebaseline-log.jsonl` existiert im Baum nicht; der Helper legt sie an
   (`rebaseline_pipeline.py:315`) und `CLASS_ALLOWLIST:185` toleriert sie im Diff-Gate.
   Sie ist **kein** versioniertes Artefakt und nicht Teil des Commit-Sets.
9. Die Titel-Zeile enthält mit `` `<type>: <description>` `` keinen `"type: "`-Substring
   (nach `type` folgt `>`), daher ist die AC-1201.1-Negativprüfung auf der Labels-Zeile
   scharf und braucht keine Ausnahmelogik.
10. `docs/concepts/2026-08-18-convention-profiles.md:190` zitiert die Legacy-Zeile als
    historisches Beispiel. Die Datei ist **kein** Render-Artefakt und nicht in der
    12er-Liste — sie bleibt in PR-B unverändert (Scope geschlossen, kein Doku-Refresh).
    Grep über `Namespace-Label` liefert außerhalb der 12 Dateien nur diese Concept-Datei
    und die Spec selbst.

## Self-Review

- **AC-Abdeckung:** AC-1201.1 → T1 (`test_disabled_git_block_uses_neutral_label_line`,
  Golden-Fragment) + T3 (Render in den Fixtures); .2 → T2
  (`test_legacy_override_renders_neutral_line_and_warns_once`); .3 → T1
  (`test_custom_namespace_without_colon_space_is_rendered`); .4 → T1
  (`test_presets_declare_no_issue_label_namespace`); .5 → T1 Step 4 (bestehende
  Resolver-Pins `:334`/`:351`); .6 → T3 (Fixture-Zeilen) + T4 Step 4 (Kommando
  wortgleich); .7 → T4 Step 1-3; .8 → T4 Step 5. Jedes AC hat mindestens einen Task und
  einen benannten Test bzw. ein benanntes Kommando.
- **Rollen:** Task 1-4 `developer` (in `allowed_agents` der `implement`-Stage:
  `role-defaults.yaml:2725-2729`), `pipeline_stages.implement: 1` → Schritt 1 =
  `developer`. Kein Task ohne Agent.
- **Ownership:** 12 Dateien, jede genau einem Task zugeordnet. Die einzige
  Mehrfachberührung (`tests/test_issue_label_namespace.py`: T1 Create, T2 Modify) ist
  über `Depends on:` strikt sequenziell, also in keiner Parallelgruppe.
- **Interfaces:** jeder Task nennt Produces/Consumes mit Datei, Symbol und Signatur;
  keine leeren `Interfaces:`-Blöcke.
- **Rot-Belege:** T1 Step 2, T2 Step 2, T3 Step 1/4, T4 Step 1 sind echte
  Fehlschlag-Beobachtungen vor der jeweiligen Änderung; kein Task ist „grün
  angenommen".
- **Keine Platzhalter:** jede Datei, jedes Symbol und jede Commit-Message ist
  ausgeschrieben; kein offener Marker.
- **Traceability:** `**Spec:** docs/specs/2026-12-04-bugfix-wave-2-spec.md` (reiner Pfad,
  vom Validator über `(project_root / ref).exists()` geprüft,
  `consistency/spec_plan.py:409-431`) plus `spec-id: SPEC-bugfix-wave-2-2026-12-04` im
  Frontmatter und im Kopf; Task ↔ AC ↔ Test in Übersicht und je Task.
- **Grenze:** `#1428`/PR-A, `#1430`, `#1418`, `#1374` werden nicht berührt; kein
  Versions-Bump; kein Rebaseline außerhalb der `git`-Renders.
