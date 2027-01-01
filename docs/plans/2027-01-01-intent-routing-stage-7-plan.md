---
pipeline_stages:
  implement: 2
status: APPROVED
date: 2027-01-01
spec-id: SPEC-intent-routing-manifest
klasse: M
---
# Intent-Routing Etappe 7 (Inhalte schärfen) Implementation Plan

> Status: APPROVED
> Freigabe: 2027-01-01 durch den Nutzer, übermittelt von der zuweisenden Session. Implementierung und Merge je Etappe bleiben eigene Freigabe. Übersicht, Reihenfolge, offene Entscheidungen (OE-n): `docs/plans/2027-01-01-intent-routing-stages-2-9-overview-plan.md`.
**Goal:** Wo heute mehrere Rollen passen, nennt der Orchestrator eine Grenze und das richtige Ziel. Jede Keyword-Rolle hat Beispiele auf Deutsch und Englisch.

**Architecture:** Fast nur Daten: `not_for` und `examples` im Manifest, `resolved_by` in der Kollisions-Baseline. Code ändert sich nur im Katalog-Generator, der Beispiele je Sprache heute falsch liest. Im Orchestrator kommt die Erklärung des fünften Felds dazu.

**Tech Stack:** Python 3.9, Stdlib + PyYAML, pytest.

**Spec:** `docs/specs/2026-12-31-intent-routing-manifest-spec.md` (Status APPROVED; IC-4, IC-9, IC-10, IC-15, DECISION 10, Stufe 7)

## Kopf der Etappe

| Punkt | Wert |
|---|---|
| Ziel | elf Rollen mit `not_for`, 87 englische Beispiele, aufgelöste Kollisionen, neuer Katalog |
| Hängt ab von | 2, 4, 5 und 6b (gemergt) |
| PR #1885 | gemergt (324842ac); er ändert Trigger und damit Kollisionen |
| Issues | keins zugeordnet |
| AC | 27, 28, 33 |
| Budget (IC-10) | höchstens 400 + E Bytes am Orchestrator des engsten Providers |
| Risiko | mittel: Das Budget reicht in der langen Fassung rechnerisch nicht (OE-26). Ob ein LLM die Grenzen beachtet, zeigt erst ein Lauf aus Etappe 9 |
| Aufwand | M, rund 9 Dateien ohne erzeugte, etwa 7 bis 10 Agentenläufe, 5 Tasks |
| Rückweg | je Projekt `routing-overrides.roles.<r>.not_for: []`; insgesamt Git-Revert |

## Global Constraints

- **Routing:** Alle Implementierungs-/Review-/Commit-Loops laufen über den `orchestrator`; der Main Chat reicht nur den Brief ein und dispatcht keine Worker direkt.
- Trigger, Prioritäten und Flags bleiben unverändert. Vorhandene deutsche Beispiele bleiben wörtlich und an erster Stelle.
- Der Wortlaut zurückgehaltener Fälle (`heldout`) kommt in keine Route. Die 24 Kernfälle und 12 Umschreibungen aus Etappe 5 ändern sich nicht.
- `|`, `;` und Zeilenumbrüche sind in `when` und in Beispielen verboten (IC-7).
- Kein LLM-Lauf.
- Kein neuer Pin in `tests/test_context_budgets.py` ohne Zustimmung des Nutzers.
- Erzeugte Dateien nur per `python3 scripts/sync.py` und Generator. Testaufruf: `python3 -m pytest -p no:homeassistant <Dateien>`.

## File Structure

| Datei | Zweck | Task |
|---|---|---|
| Modify `config/routing/manifest.yaml` | `examples` je Sprache, `not_for` | 2, 3 |
| Modify `scripts/gen_role_routing_eval_catalog.py` | Beispiele je Sprache lesen | 2 |
| Modify `tests/routing-llm-eval/roles/catalog.generated.yaml`, `tests/routing-llm-eval/roles/promptfooconfig.generated.yaml` | neu erzeugt | 2 |
| Create `tests/test_routing_content.py` | Verträge der Inhalte | 2, 3 |
| Modify `tests/test_role_routing_eval_catalog.py` | Beispiele je Sprache, `heldout`-Schutz | 2 |
| Modify `config/routing/collision-baseline.yaml`, `tests/test_routing_collisions.py` | `resolved_by`, kleinerer Pin | 3 |
| Modify `agents/1-generic/orchestrator.md` | fünftes Feld | 3 |
| Modify `tests/routing-llm-eval/roles/catalog.manual.yaml` | `not` an zwei vorhandenen Fällen | 3 |
| Modify `docs/guides/framework-reference.md`, `CHANGELOG.md` | Doku | 4 |

**Echte Fundstellen (`origin/main` @ 5d34fc0c):** `_patterns` `scripts/gen_role_routing_eval_catalog.py:86`, Beispiel-Fälle `:166-168`, Kollisionsfälle `:175-183`; `_select_examples` `scripts/lib/delegation_table.py:247`, `get_routing_rules` `:307` (Standard `language="en"`); Flag-Erklärung `agents/1-generic/orchestrator.md:141`, `not_for` in der Match-Reihenfolge `:149`; `test_ac62_every_keyword_and_example_is_covered` `tests/test_role_routing_eval_catalog.py:74`; die Fälle `m-coll-audit-sec-*` `tests/routing-llm-eval/roles/catalog.manual.yaml:60` und `:79`.

**Gezählt:** `addressability: keyword` steht 88-mal in `config/role-defaults.yaml`. Der Schlüssel `English:` kommt genau einmal vor (`:376`, `tester`). Alle anderen Rollen haben eine einfache Liste mit deutschen Texten. Es fehlen also **87** englische Beispiele, nicht rund 70.

**Fehler im heutigen Generator:** `_patterns` macht aus einem Mapping eine Liste seiner Schlüssel. Im Katalog stehen deshalb für `tester` die Anfragen „Deutsch“ und „English“ (`catalog.generated.yaml:537-551`). Mit 88 Mappings wäre der ganze Katalog falsch, und `examples[0]` in den Kollisionsfällen bräche ab. Task 2 behebt das. Derselbe Fehler steckt in `test_heldout_wording_is_not_copied_into_the_routes` aus Etappe 5, das nur die Schlüssel vergliche.

**Abweichung von der Dateiliste der Spec:** Sie nennt weder den Generator noch `orchestrator.md`. Beide sind nötig, siehe oben und OE-11.

## Interfaces

**Konsumiert:** `framework_routing_model`, `find_not_for_cycles`, `routing_budget_warning` (2); `find_collisions`, `is_resolved`, `load_collision_baseline`, `open_entry_counts` (4); `trigger_situation`, `owned_triggers`, `check_scenarios` (5); Katalogfälle mit `group` und `core` (5).

**Produziert:** keine neue öffentliche Funktion. Neu ist die Form der Daten: `routing.examples` ist bei jeder Keyword-Rolle des Frameworks `{de: [...], en: [...]}`. Im Generator liefert `_patterns(info)` als zweiten Wert `[(sprache, text), …]`. Erzeugte Fälle heißen `rx-<rolle>-NN` (deutsch) und `rx-<rolle>-en-NN` (englisch).

## Neue offene Entscheidungen

Alle OE-n dieses Abschnitts sind am 2027-01-01 vom Nutzer entschieden (Ergebnis siehe Übersicht: alle A, außer OE-21 = B).

| ID | Widerspruch und Fundort | Optionen | Empfehlung | Etappe | Blockiert Start |
|---|---|---|---|---|---|
| OE-26 | AC-27 verlangt für **jede** Zeile der Tabelle ein `not_for`. IC-10 lässt Einträge weichen, wenn das Budget nicht reicht. Die Einträge brauchen in der langen Fassung 416 Bytes, die Erklärung des Felds 41, zusammen 457 von 400 + E | A: kurze Texte (379 Bytes, Tabelle in Task 3); reicht auch das nicht, entscheidet der Nutzer über Weglassen oder einen Pin. B: Einträge nach IC-10 weglassen, AC-27 gilt als erfüllt | **A**: AC-27 ist das Abnahmekriterium. B würde es still abschwächen | 7 | nein, Task 1 misst; danach erst bei Bedarf |
| OE-27 | AC-27: „zugehörige Paare haben einen Eintrag mit `resolved_by`“. Nicht jede Zeile hat ein Triggerpaar, und ein Eintrag ohne Paar ist laut IC-9 ein Fehler | A: gemeint sind vorhandene Paare zwischen den zwei Rollen der Zeile. B: für jede Zeile ein Paar erzwingen | **A**: B hieße, Trigger nur für einen Eintrag zu erfinden | 7 | nein |
| OE-28 | Der PR soll die Trigger-Lage vorher und nachher zeigen. `trigger_situation` wertet nur Trigger aus. `not_for` und Beispiele ändern daran nichts; nur „mehrdeutig, aufgelöst“ steigt | A: diese Zahl zeigen und `irreführend` unverändert lassen. Bleibt ein Kernfall irreführend, steht er als Vorschlag für neue Trigger im PR-Text. B: Trigger hier mit ändern | **A**: Trigger wurden mit #1885 abgestimmt; jede Änderung verschiebt Kollisionen und Budget | 7 | nein |

Schon entschieden vorgeschlagen und hier angewendet, jeweils Option A: OE-2 (Inhalte erst hier), OE-3 (kein Eintrag für `quick-fix` und `bugfix`, solange kein Paar besteht), OE-4 (Zusatzzeile Security-Audit), OE-8 (Verbrauch der Korrektur auf E anrechnen), OE-11 (Erklärung hier). OE-4 ist am 2027-01-01 entschieden (A): der Eintrag bei `code-reviewer` bleibt, ebenso seine Testzeile und die 36 Bytes; die Zusatzzeile Security-Audit trägt Etappe 5, Task 7 in die Spec nach.

## Parallelisierungs-Matrix

```mermaid
flowchart TD
  W1["Welle 1: Task 1"] --> W2["Welle 2: Task 2"] --> W3["Welle 3: Task 3"] --> W4["Welle 4: Task 4"] --> W5["Welle 5: Task 5"]
```

| Welle | Tasks | parallel_with | conflicts_with | Batch-Größe |
|---|---|---|---|---|
| 1 | task-1 | — | — | 1 |
| 2 | task-2 | — | — | 1 |
| 3 | task-3 | — | — | 1 |
| 4 | task-4 | — | — | 1 |
| 5 | task-5 | — | — | 1 |

Kein Parallelbetrieb: Task 2 und 3 ändern dieselbe Manifestdatei.

## Phasen- und PR-Grenzen

| Phase | PR | Tasks | Gate |
|---|---|---|---|
| P7 | PR-S7, Branch `feat/intent-routing-content` | task-1 bis task-5 | alle `Verification:` grün beobachtet; Budget und Trigger-Lage vorher und nachher im PR-Text; offene Befunde: keine |

Diese Etappe kann neben 6c laufen. Gemeinsame Dateien sind `CHANGELOG.md` und `docs/guides/framework-reference.md`; der zweite PR löst das beim Rebase.

## Task-Übersicht

| # | Task | Agent | Phase | Depends on | Parallel with | Conflicts with | Commit |
|---|---|---|---|---|---|---|---|
| 1 | Budget und Lage messen | tester | P7 | — | — | — | — |
| 2 | Beispiele in zwei Sprachen | developer | P7 | task-1 | — | — | `feat: add English routing examples` |
| 3 | Abgrenzungen und Kollisionen | developer | P7 | task-2 | — | — | `feat: add not_for boundaries to the routing manifest` |
| 4 | Doku | documenter | P7 | task-3 | — | — | `docs: describe routing boundaries` |
| 5 | Push und PR | git | P7 | task-4 | — | — | — |

### Task 1: Budget und Lage messen

**Agent:** tester
**Files:**
- Modify: — (nur Messung, Ergebnis unter „Messung“ und im PR-Text)
**Interfaces:** IC-10, IC-15, OE-8, OE-26. **Produces:** freie Bytes, Lage vorher. **Consumes:** —
**Depends on:** —
**Parallel with:** —
**Conflicts with:** —
**Phase:** P7
**PR:** PR-S7
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_context_budgets.py` → vorher und nachher grün, drei Messzeilen liegen vor

- [ ] Step 1: Freie Bytes des Orchestrators für Continue, Gemini und Claude notieren: `gemessen: <provider> orchestrator ist=<n> grenze=<n> frei=<n>`.
- [ ] Step 2: E aus dem PR-Text der Etappe 1b übernehmen und den Verbrauch der Routen-Korrektur abziehen (OE-8). Der Rahmen ist der kleinere Wert aus `400 + E` und `frei`.
- [ ] Step 3: Entscheiden: Rahmen ab 457 → lange Fassung. Ab 379 → kurze Fassung. Darunter → anhalten und den Nutzer nach OE-26 fragen; Task 2 läuft trotzdem, weil Beispiele deutsche Orchestratoren nicht vergrößern.
- [ ] Step 4: `python3 scripts/run_role_routing_eval.py --check` ausführen und die Ausgabe als „vorher“ sichern.

### Task 2: Beispiele in zwei Sprachen

**Agent:** developer
**Files:**
- Modify: `config/routing/manifest.yaml` — `examples` der 88 Keyword-Rollen
- Modify: `scripts/gen_role_routing_eval_catalog.py` — Sprache je Beispiel
- Modify: `tests/routing-llm-eval/roles/catalog.generated.yaml`, `tests/routing-llm-eval/roles/promptfooconfig.generated.yaml` — neu erzeugt
- Create: `tests/test_routing_content.py` — Beispiele, Zeilenlänge
- Modify: `tests/test_role_routing_eval_catalog.py` — Abdeckung, `heldout`
**Interfaces:** IC-4, IC-10, IC-15, AC-27 (erster Satz), AC-28. **Produces:** `examples` als `{de, en}`. **Consumes:** `framework_routing_model`.
**Depends on:** task-1
**Parallel with:** —
**Conflicts with:** —
**Phase:** P7
**PR:** PR-S7
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_content.py tests/test_role_routing_eval_catalog.py tests/test_routing_language_guard.py tests/test_routing_scenarios.py tests/test_context_budgets.py` → vorher fehlen 87 Rollen, danach grün

- [ ] Step 1: Tests schreiben (rot)

```python
# tests/test_routing_content.py
"""Contents of the routing manifest: examples per language and boundaries (AC-27)."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from lib.routing_manifest import framework_routing_model  # noqa: E402


@pytest.fixture(scope="module")
def model():
    return framework_routing_model(ROOT)


def _keyword_roles(model):
    return {name: info["routing"] for name, info in model.roles.items()
            if (info.get("routing") or {}).get("addressability") == "keyword"}


def test_every_keyword_role_has_examples_in_both_languages(model):
    roles = _keyword_roles(model)
    assert len(roles) >= 88
    gaps = [name for name, routing in roles.items()
            if not isinstance(routing.get("examples"), dict)
            or sorted(routing["examples"]) != ["de", "en"]
            or not all(routing["examples"].values())]
    assert gaps == []


def test_examples_are_not_copied_between_languages(model):
    same = [name for name, routing in _keyword_roles(model).items()
            if set(routing["examples"]["de"]) & set(routing["examples"]["en"])]
    assert same == []


@pytest.mark.parametrize("language", ["de", "en"])
def test_mean_role_line_fits_in_both_languages(model, language):
    """English projects show the English example; the default test sees one language only."""
    from lib.agents import render_routing_lines
    from lib.delegation_table import get_routing_rules
    from lib.intent_routing import routing_budget_warning

    rules = get_routing_rules(ROOT, {}, {}, model=model, language=language)["rules"]
    assert routing_budget_warning(render_routing_lines(rules, [], [])) is None


def test_english_examples_do_not_point_at_another_role(model):
    """An example whose words only hit other roles would teach the wrong route."""
    from lib.routing_scenarios import owned_triggers, trigger_situation

    triggers = owned_triggers(model, {})
    wrong = {name: trigger_situation(text, {name}, triggers)
             for name, routing in _keyword_roles(model).items()
             for text in routing["examples"]["en"]
             if trigger_situation(text, {name}, triggers)[0] == "irreführend"}
    assert wrong == {}
```

```python
# tests/test_role_routing_eval_catalog.py
def test_examples_become_cases_with_their_own_language():
    from scripts.lib.routing_source import load_routed_roles

    cases = [c for c in _generated_cases() if "source_example" in c]
    assert {(c["role"], c["lang"], c["task"]) for c in cases} == {
        (role, lang, text)
        for role, info in load_routed_roles(REPO_ROOT).items()
        if info["routing"]["addressability"] == "keyword"
        for lang, texts in info["routing"]["examples"].items() for text in texts}


@pytest.mark.parametrize("examples,expected", [
    (["A"], [("de", "A")]), ({"de": ["A"], "en": ["B", "C"]}, [("de", "A"), ("en", "B"), ("en", "C")]),
    (None, []),
])
def test_patterns_read_both_forms_of_examples(examples, expected):
    assert gen._patterns({"routing": {"triggers": ["T"], "examples": examples}}) == (["T"], expected)


def test_heldout_wording_is_not_copied_into_the_routes():        # replaces the version of stage 5
    from scripts.lib.routing_source import load_routed_roles

    held = {c["task"].casefold() for c in _manual_cases() if c.get("heldout")}
    assert len(held) == 12
    for info in load_routed_roles(REPO_ROOT).values():
        examples = info["routing"].get("examples") or []
        texts = sum(examples.values(), []) if isinstance(examples, dict) else examples
        assert not held & {text.casefold() for text in texts}
```

`test_ac62_every_keyword_and_example_is_covered` liest ab jetzt `gen._patterns(info)` und vergleicht `(rolle, text)` ohne die Sprache. Die Ladefunktion für Fälle heißt so, wie Etappe 5 sie angelegt hat.

- [ ] Step 2: Generator

```python
def _patterns(info: dict) -> tuple:
    """Return ``(triggers, [(lang, example), ...])``; a plain list counts as German."""
    routing = info.get("routing") or {}
    examples = routing.get("examples") or []
    if not isinstance(examples, dict):
        examples = {"de": examples}
    return list(routing.get("triggers") or []), [
        (lang, text) for lang, texts in examples.items() for text in texts]
```

Die Schleife über Beispiele:

```python
        counts: dict = defaultdict(int)
        for lang, example in examples:
            counts[lang] += 1
            infix = "" if lang == "de" else f"{lang}-"
            add(f"rx-{name}-{infix}{counts[lang]:02d}", name, "example", lang, example, name,
                source_example=example)
```

In den Kollisionsfällen wird `examples[0]` zu `examples[0][1]`. Die deutschen Beispiele stehen zuerst, die Texte dort bleiben also gleich. Liest Etappe 2 in `_patterns` schon `load_routed_roles`, bleibt deren Quelle; nur die Rückgabe ändert sich.

- [ ] Step 3: Beispiele. Je Rolle wird die Liste zu `examples: {de: [<bisherige Texte, unverändert>], en: [<Text der Tabelle>]}`. `tester` hat beides und bleibt.

| Rolle | `en` |
|---|---|
| developer | Do a small refactor in cache.py and add the missing option. |
| junior-developer | Correct the typo in the help text of one file. |
| senior-developer | Solve the cross-cutting race condition in the cache layer. |
| requirements | Record these requirements and assign a REQ-ID. |
| ideation | Develop a product idea for the plugin system. |
| planner | Write an implementation plan with concrete steps. |
| e2e-tester | Run an end-to-end test of the login flow in the browser. |
| test-executor | Run the existing test suite and report the counts. |
| validator | Check the code against the requirements and the DoD checklist. |
| documenter | Update the README and the internal docs. |
| security-auditor | Run a security audit and look for leaked secrets. |
| dependency-auditor | Check every dependency for outdated and vulnerable packages. |
| ai-security-guardian | Check the AI-generated code for fake packages and phantom endpoints. |
| agent-meta-scout | Scout for new skills and roles in the ecosystem. |
| prompt-engineer | Shorten the prompt of this agent without losing rules. |
| prompt-governor | Run a prompt audit for banned patterns. |
| agent-meta-manager | Upgrade agent-meta in this project and sync again. |
| release | Create the release with its changelog. |
| git | Commit the changes on a feature branch. |
| meta-feedback | Send this as meta-feedback to the framework maintainers. |
| docker | Start the Docker containers for local work. |
| log-analyzer | Analyse the error logs of the last session. |
| incident-responder | Production outage: coordinate the response and find the root cause. |
| feedback | File this bug as a GitHub issue. |
| bug-feature-analyzer | Do a triage of the new bug report. |
| openscad-developer | Create a parametric OpenSCAD model of a gear. |
| se-requirements | Capture the stakeholder needs as L1 requirements. |
| se-architect | Do the decomposition of the black box into white boxes. |
| se-critic | Run the SE critic on this architecture decision. |
| se-interface-mgr | Do an SE interface check of the contracts between both components. |
| se-termination | Run the SE termination check for this cell. |
| se-component-requirements | Derive the SE component requirements from the L2 architecture. |
| se-junior-developer | Implement this trivial SE leaf with one interface. |
| se-developer | Implement the SE leaf with two to four interfaces. |
| se-senior-developer | Implement the complex leaf at the SE boundary. |
| se-test-engineer | Design the SE test levels for the right side of the V-model. |
| se-testreviewer | Do an SE test review and look for missing edge cases. |
| se-verifier | Do the SE verification of the integrated system against its specification. |
| se-validator | Do the SE validation of the user journey with the stakeholders. |
| se-integration-and-test-manager | Choose the SE integration strategy and coordinate the test levels. |
| code-reviewer | Do a code review of this merge request. |
| concept-reviewer | Do a design review of this concept and list the risks. |
| concept-specifier | Write the interface contracts and acceptance criteria for this change. |
| concept-architect | Compare the trade-off between both component boundaries. |
| ui-ux-designer | Create a UI mockup for the settings screen. |
| design-system-architect | Turn the brand colours into design tokens. |
| frontend-component-engineer | Build the React component from the screen spec. |
| api-specialist | Write the OpenAPI contract for the new endpoint. |
| database-engineer | Design the database schema and its migration. |
| devops-engineer | Set up the CI/CD pipeline for this repository. |
| sre-engineer | Define the SLO and the error budget for this service. |
| app-lifecycle-governor | Check app ownership and the deprecation plan. |
| technical-writer | Write a getting started tutorial for new users. |
| proofreader | Do the proofreading of this text: spelling and punctuation. |
| copyeditor | Do the copyediting of this article: style and flow. |
| data-engineer | Build a data pipeline from the shop into the warehouse. |
| accessibility-specialist | Check this component for WCAG and screen reader support. |
| refactoring-specialist | Plan the legacy modernization of this module in safe steps. |
| product-manager | Do the prioritization of the backlog for the coming sprint. |
| performance-optimizer | Remove the performance bottleneck in the slow query. |
| export-manager | Export the report to Confluence. |
| effort-estimator | Estimate the effort for this feature. |
| explorer | Explore the codebase and show the impact of this change, read-only. |
| claude-expert | How do I configure hooks in Claude Code? |
| gemini-expert | How do I register agents in Gemini? |
| opencode-expert | How do I set the model in Opencode? |
| continue-expert | How do I configure agents in Continue? |
| copilot-expert | How do I set up agents in GitHub Copilot? |
| mammouth-expert | How do I use the plan mode in Mammouth Code? |
| knowledge-curator | Extend the wiki schema with a new concept type. |
| knowledge-ingestor | Ingest this new source into the wiki. |
| knowledge-querier | Run a knowledge query: what do we know about the A2A protocol? |
| knowledge-linter | Run a knowledge lint for orphans and outdated claims. |
| knowledge-indexer | Bring the catalogue of our collected articles up to date. |
| knowledge-gardener | Repair dead links and merge duplicate tags in our collected articles. |
| knowledge-migrator | Do the wiki migration of our existing guides. |
| frontend-reviewer | Do a frontend review of these components for SSR problems. |
| backend-reviewer | Do a backend review and look for silent failures. |
| database-reviewer | Do an SQL review of this migration for injection risks. |
| ui-reviewer | Do a UI review of the settings screen for consistency. |
| llm-evaluator | Build an eval suite with rubrics for this prompt change. |
| rag-engineer | Choose the chunking strategy and measure recall@k. |
| ai-governance-engineer | Map the AI system to the EU AI Act and write the model card. |
| ai-observability-engineer | Measure the task success rate and reasoning quality of this agent. |
| fraud-risk-assessor | Do a fraud risk assessment of our payment process. |
| risk-based-audit-planner | Build the audit universe for this quarter and justify the priorities. |
| control-framework-assessor | Assess our controls against COSO and ITGC. |

Kommt eine Keyword-Rolle durch eine frühere Etappe oder #1885 hinzu, nennt der Test sie. Meldet `test_english_examples_do_not_point_at_another_role` ein Beispiel, wird der Text umformuliert, nicht der Trigger.

- [ ] Step 4: `python3 scripts/gen_role_routing_eval_catalog.py` ausführen. Erwartet: 87 neue Fälle `rx-…-en-01`, bei `tester` zwei englische und zwei berichtigte deutsche. Steigt danach `irreführend` in `--check`, liegt das an einem neuen Beispiel und wird wie in Step 3 behoben. Die Baseline steigt nicht.
- [ ] Step 5: `python3 scripts/sync.py`. Erwartet: In diesem Repo (Sprache Deutsch) ändert sich kein Orchestrator, nur `routing-details.md`, falls dort die Sprache eine Rolle spielt. Erzeugte Vergleichsdateien mit englischer Ausgabe zeigen die neuen Beispiele; das Diff lesen und erst dann übernehmen.
- [ ] Step 6: Tests grün, commit

### Task 3: Abgrenzungen und Kollisionen

**Agent:** developer
**Files:**
- Modify: `config/routing/manifest.yaml` — `not_for` bei elf Rollen
- Modify: `config/routing/collision-baseline.yaml` — `resolved_by`
- Modify: `tests/test_routing_collisions.py` — `OPEN_BASELINE_ENTRIES` senken
- Modify: `agents/1-generic/orchestrator.md` — fünftes Feld, Version
- Modify: `tests/routing-llm-eval/roles/catalog.manual.yaml` — `not` an `m-coll-audit-sec-de` und `-en`
- Modify: `tests/test_routing_content.py` — Tabelle der Stufe 7
**Interfaces:** IC-4, IC-7, IC-8, IC-9, IC-10, AC-27, AC-28, OE-3, OE-4, OE-11, OE-26, OE-27. **Produces:** Grenzen im Routing-Block. **Consumes:** `is_resolved`, `find_not_for_cycles`, Kernfälle.
**Depends on:** task-2
**Parallel with:** —
**Conflicts with:** —
**Phase:** P7
**PR:** PR-S7
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_content.py tests/test_routing_collisions.py tests/test_routing_manifest.py tests/test_routing_scenarios.py tests/test_role_routing_eval_catalog.py tests/test_context_budgets.py tests/test_routing_tool_definitions.py tests/test_opencode_dispatch_form_1344.py` → vorher fehlen zwölf Abgrenzungen, danach grün

- [ ] Step 1: Tests schreiben (rot)

```python
# tests/test_routing_content.py
import yaml

# (role that steps back, role that takes over, core scenario group of stage 5)
BOUNDARIES = [
    ("senior-developer", "concept-architect", "system-design"),
    ("developer", "feedback", "bug-report"),
    ("feedback", "bug-feature-analyzer", "issue-triage"),
    ("ui-ux-designer", "concept-architect", "system-not-ui"),
    ("ui-ux-designer", "concept-reviewer", "concept-review"),
    ("documenter", "technical-writer", "external-docs"),
    ("technical-writer", "release", "release-notes"),
    ("tester", "test-executor", "run-tests"),
    ("accessibility-specialist", "e2e-tester", "browser-a11y"),
    ("knowledge-migrator", "knowledge-gardener", "wiki-cleanup"),
    ("planner", "product-manager", "sprint-planning"),
    ("code-reviewer", "security-auditor", None),            # OE-4, no core scenario
]


def _delegates(model, role):
    return [case.get("delegate_to") for case in model.roles[role]["routing"].get("not_for") or []]


@pytest.mark.parametrize("role,target,group", BOUNDARIES)
def test_boundary_exists_and_matches_its_core_scenario(model, role, target, group):
    assert target in _delegates(model, role)
    catalog = ROOT / "tests" / "routing-llm-eval" / "roles" / "catalog.manual.yaml"
    cases = yaml.safe_load(catalog.read_text(encoding="utf-8"))["cases"]
    if group:
        assert {c["expected"]["target"] for c in cases if c.get("group") == group} == {target}


def test_no_other_boundaries_and_no_cycle(model):
    from lib.routing_manifest import find_not_for_cycles

    entries = {role: info["routing"]["not_for"] for role, info in model.roles.items()
               if (info.get("routing") or {}).get("not_for")}
    assert {(role, target) for role in entries for target in _delegates(model, role)} == {
        (role, target) for role, target, _ in BOUNDARIES}
    assert find_not_for_cycles(entries) == []


def _unresolved(model, pipelines, owners):
    from lib.consistency import routing_collisions as rc

    entries = {entry["pair"]: entry for entry in rc.load_collision_baseline(ROOT)}
    return [c.pair for c in rc.find_collisions(model, pipelines)
            if {c.left[0], c.right[0]} == set(owners)
            and not rc.is_resolved(c, entries.get(c.pair, {}), model)]


@pytest.mark.parametrize("role,target,_group", BOUNDARIES)
def test_existing_pairs_of_a_boundary_are_resolved(model, role, target, _group):      # OE-27
    assert _unresolved(model, {}, (role, target)) == []


def test_fix_pipelines_share_no_open_signal(model):                                  # OE-3
    from lib.pipelines import load_quality_pipelines

    pipelines = {name: pipeline for name, pipeline in load_quality_pipelines(ROOT).items()
                 if name in ("quick-fix", "bugfix")}
    assert len(pipelines) == 2
    assert _unresolved(model, pipelines, ("pipeline:quick-fix", "pipeline:bugfix")) == []


def test_orchestrator_explains_the_fifth_field():
    text = (ROOT / "agents" / "1-generic" / "orchestrator.md").read_text(encoding="utf-8")
    assert "`Rolle|Flags|Trigger|Beispiel[|not:Fall>Ziel;…]`" in text
    assert "(`not:` = `not_for`)" in text
```

`import yaml` kommt zu den Importen am Dateianfang.

- [ ] Step 2: Einträge im Manifest. Welche Spalte gilt, entscheidet Task 1.

| Rolle | `when` lang | `when` kurz | `delegate_to` | Bytes lang / kurz |
|---|---|---|---|---|
| senior-developer | Systementwurf | Entwurf | concept-architect | 36 / 30 |
| developer | Bug nur melden | nur melden | feedback | 28 / 24 |
| feedback | Issue triagieren | Triage | bug-feature-analyzer | 42 / 32 |
| ui-ux-designer | System statt Oberfläche | Systeme | concept-architect | 47 / 30 |
| ui-ux-designer | Konzept prüfen | Konzept prüfen | concept-reviewer | 33 / 33 |
| documenter | externe Leser | extern | technical-writer | 35 / 28 |
| technical-writer | Release Notes | Release Notes | release | 26 / 26 |
| tester | nur ausführen | nur ausführen | test-executor | 33 / 33 |
| accessibility-specialist | Browserlauf | Browserlauf | e2e-tester | 27 / 27 |
| knowledge-migrator | Wiki aufräumen | Wiki aufräumen | knowledge-gardener | 39 / 39 |
| planner | Sprint planen | Sprint | product-manager | 34 / 27 |
| code-reviewer | Security-Audit | Security | security-auditor | 36 / 30 |
| **Summe** | | | | **416 / 359** |

Die Bytes sind von Hand gezählt: `|not:` je Rolle, `;` zwischen zwei Fällen, `>` vor dem Ziel, Umlaute doppelt. Zeilen inaktiver Rollen kosten nichts. Form im Manifest:

```yaml
  ui-ux-designer:
    not_for:
      - {when: "System statt Oberfläche", delegate_to: concept-architect}
      - {when: "Konzept prüfen", delegate_to: concept-reviewer}
```

- [ ] Step 3: `orchestrator.md` §3: Aus `` `Rolle|Flags|Trigger|Beispiel` `` wird `` `Rolle|Flags|Trigger|Beispiel[|not:Fall>Ziel;…]` `` und hinter „Flags:“-Erklärung von `prio` kommt `` (`not:` = `not_for`) ``. Zusammen 41 Bytes. In der kurzen Fassung entfällt der Zusatz in Klammern (20 Bytes bleiben), weil Schritt 2 der Match-Reihenfolge `not_for` schon erklärt; dann entfällt auch die letzte Testzeile. Die Version steigt um eine Nebenversion. Betroffene Vergleichsdateien (`tests/fixtures/topology-golden/`, `tests/fixtures/slimming-golden/`, `tests/fixtures/compact-golden/`, `tests/fixtures/ac01-baseline/hashes.json`) und `standalone/agents/orchestrator.md` nach dem im jeweiligen Test genannten Weg erneuern und das Diff lesen: nur §3 darf sich ändern.
- [ ] Step 4: `python3 scripts/lib/consistency/routing_collisions.py --write`, dann für jedes Paar zwischen den zwei Rollen einer Zeile `resolved_by: not_for` eintragen. Vorher je Paar prüfen, ob der Fall das Paar wirklich meint: `is_resolved` verlangt nur **irgendein** `not_for` zwischen den Rollen. Passt es nicht, steht `resolved_by: accepted` mit Grund. Danach `OPEN_BASELINE_ENTRIES` auf die neuen, kleineren Zahlen setzen.
- [ ] Step 5: `quick-fix` und `bugfix`: Besteht nach #1885 kein gemeinsames Signal mehr, gibt es nichts einzutragen. Besteht ein Paar, bekommt es `resolved_by: accepted` mit dem Grund „beide fragen vor dem Start nach“.
- [ ] Step 6: In den beiden Fällen `m-coll-audit-sec-*` kommt `not: [code-reviewer]` zu `expected`. Neue Fälle sind nicht nötig; die Kernfälle aus Etappe 5 decken die übrigen Zeilen ab.
- [ ] Step 7: `python3 scripts/sync.py`, dann `python3 scripts/run_role_routing_eval.py --check`. Erwartet: `irreführend` unverändert, „mehrdeutig, aufgelöst“ gestiegen oder gleich. Die übrigen Zahlen in `trigger-baseline.yaml` mit neuem Datum nachtragen.
- [ ] Step 8: Budget messen wie in Task 1. Liegt der Zuwachs über dem Rahmen, auf die kurze Fassung wechseln; reicht auch sie nicht, anhalten und fragen (OE-26).
- [ ] Step 9: Tests grün, commit

### Task 4: Doku

**Agent:** documenter
**Files:**
- Modify: `docs/guides/framework-reference.md` — Grenzen zwischen ähnlichen Rollen, Beispiele je Sprache
- Modify: `CHANGELOG.md` — neue Grenzen, Wirkung auf Projekte, berichtigter Katalog
- Modify: `docs/plans/2027-01-01-intent-routing-stage-7-plan.md` — Checkboxen
**Interfaces:** IC-4. **Produces:** Anleitung. **Consumes:** Task 1 bis 3.
**Depends on:** task-3
**Parallel with:** —
**Conflicts with:** —
**Phase:** P7
**PR:** PR-S7
**Review-Findings:** —
**Verification:** `python3 scripts/consistency-check.py` → 0 ERROR; `python3 scripts/sync.py --validate` → Exit 0

- [ ] Step 1: Tabelle „Anfrage, Ziel, wer zurücktritt“ aus dem Manifest schreiben, dazu wie ein Projekt eine Grenze ändert oder mit `not_for: []` entfernt.
- [ ] Step 2: CHANGELOG: Projekte sehen neue `not:`-Felder im Orchestrator und englische Projekte neue Beispiele. Ist das Ziel im Projekt nicht aktiv, entfällt nur das Ziel, die Grenze bleibt.
- [ ] Step 3: Befehle ausführen, Ergebnisse notieren, commit

### Task 5: Push und PR

**Agent:** git
**Files:**
- Modify: — (nur Git)
**Interfaces:** —. **Produces:** PR-S7. **Consumes:** alle Commits.
**Depends on:** task-4
**Parallel with:** —
**Conflicts with:** —
**Phase:** P7
**PR:** PR-S7
**Review-Findings:** —
**Verification:** `gh pr checks` → alle Pflichtprüfungen grün

- [ ] Step 1: Branch aktualisieren, nach dem Rebase `sync.py` und Generator wiederholen, Budget erneut messen, pushen, PR öffnen; kein Merge ohne Freigabe
- [ ] Step 2: PR-Text: Budgettabelle, Trigger-Lage je Kernfall vorher und nachher, Zahl aufgelöster Paare, weiterhin irreführende Kernfälle als Vorschlag (OE-28)

## Messung

| Größe | Vorher (Task 1) | Nachher (Task 3) |
|---|---|---|
| Orchestrator Continue, Gemini, Claude | in Task 1 eintragen | in Task 3 eintragen |
| Trigger-Lage je Klasse, aufgelöste Fälle | in Task 1 eintragen | in Task 3 eintragen |
| Offene Kollisionen je Regel | Pin aus Etappe 4 | neuer Pin |

Rechnung ohne Messung: lang 416 + 41 = 457 Bytes, kurz 359 + 20 = 379 Bytes, wenn alle elf Rollen aktiv sind.

## Review Focus

1. **Grenze trifft zu viel:** `senior-developer` setzt weiter Architektur um; nur der reine Entwurf geht weg. Die kurze Fassung „Entwurf“ ist hier die schwächste.
2. **Kette:** `developer` → `feedback` → `bug-feature-analyzer` und `documenter` → `technical-writer` → `release` sind gewollt und kreisfrei.
3. **Falsch aufgelöst:** Ein `not_for` zwischen zwei Rollen löst technisch jedes ihrer Paare; der Mensch prüft jedes einzeln.
4. **Katalog:** keine Anfrage „Deutsch“ oder „English“ mehr.
5. **Kein Trigger** hat sich geändert: `git diff` der Manifestdatei zeigt keine Zeile mit `triggers`.

## Live-Verifikation

- Task notiert nach dem Lauf `verified: <befehl> → <ergebnis>`; „grün angenommen" ist kein Beleg.
- Im erzeugten Orchestrator dieses Repos steht `not:` nur bei Rollen aus der Tabelle.
- Probe-Projekt unter `.tmp/` mit `COMMUNICATION_LANGUAGE: English`: Die Rollenzeilen zeigen die englischen Beispiele, kein `routing.budget`.

## Self-Review

- Zehn Pflichtfelder je Task, `Files:` vor `Interfaces:`. Alle Tasks laufen nacheinander.
- AC-Abdeckung: 27 (Task 2 Beispiele, Task 3 Grenzen und Paare), 28 (Task 1, 2, 3), 33 (keine neue Laufzeitdatei; der Generator bleibt bei Stdlib und PyYAML).
- Jede Zeile der Spec-Tabelle außer „Bug beheben“ steht in `BOUNDARIES`; für diese verlangt die Spec kein Mittel.
- Nicht geprüft: welche Kollisionspaare nach #1885 bestehen; ob `--check` aus Etappe 5 auch erzeugte Fälle zählt; ob die englischen Beispiele wirklich keinen falschen Trigger treffen (nur gelesen, der Test entscheidet); Wert von E. Der Code in diesem Plan ist nicht gelaufen.
