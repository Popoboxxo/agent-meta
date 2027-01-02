---
pipeline_stages:
  implement: 2
status: APPROVED
date: 2027-01-01
spec-id: SPEC-intent-routing-manifest
klasse: L
---
# Intent-Routing Etappe 3 (Fragmente) Implementation Plan

> Status: APPROVED
> Freigabe: 2027-01-01 durch den Nutzer, übermittelt von der zuweisenden Session. Implementierung und Merge je Etappe bleiben eigene Freigabe. Übersicht, Reihenfolge, offene Entscheidungen (OE-n): `docs/plans/2027-01-01-intent-routing-stages-2-9-overview-plan.md`.

**Goal:** Projektrollen, freigegebene Skills und aktive Plugins bekommen Routing-Zeilen. Projekte ergänzen Trigger über `routing-extensions`, ohne Framework-Listen zu kopieren.

**Architecture:** Ein neues Modul `scripts/lib/routing_fragments.py` sammelt die Einträge aller Quellen und prüft ihre Hülle. Der Resolver mischt sie in der Reihenfolge Eigentümer, Plugins, Erweiterung, Override.

**Tech Stack:** Python 3.9, Stdlib + PyYAML, pytest, Vanilla JS in `docs/ui/admin-ui.html`.

**Spec:** `docs/specs/2026-12-31-intent-routing-manifest-spec.md` (Status APPROVED; IC-3 bis IC-8, IC-10, IC-11, Migration, Stufe 3)

## Kopf der Etappe

| Punkt | Wert |
|---|---|
| Ziel | Fragmente für Skills, Plugins und Projekte mit festem Schema und geschützten Triggern |
| Hängt ab von | Etappe 2. Vor Beginn: eigenes Issue zu R5 (`AGENT_ALLOWLIST` kennt keine Projektrollen), Task 1 |
| PR #1885 | gemergt (324842ac); Task 6 schreibt denselben Schreibweg (`_locked_project_config`) |
| Issues | #1878 (Vorschau verdeckt Bedienelemente) vorab, weil die Ansicht hier neue Zeilen bekommt |
| AC | 3 (Zeilen der Stufe), 8, 9, 10 erneut, 15 (Projektrollen-Altform), 16–21, 28, 32 (Funktionen der Stufe), 33 |
| Budget (IC-10) | höchstens 100 Bytes im engsten Profil |
| Risiko | mittel: neue Abbrüche für ungültige `project-roles.<r>.routing`; ein Skill oder Plugin kann Anfragen an sich ziehen (geschützte Trigger, Review) |
| Aufwand | L, rund 20 Dateien, etwa 14 bis 18 Agentenläufe |
| Rückweg | Git-Revert. Projekte, die schon `routing-extensions` nutzen, müssen den Schlüssel nicht entfernen: Ohne diese Etappe liest ihn niemand |

## Global Constraints

- **Routing:** Alle Implementierungs-/Review-/Commit-Loops laufen über den `orchestrator`; der Main Chat reicht nur den Brief ein und dispatcht keine Worker direkt.
- Fragmente stehen nur in `config/skills-registry.yaml`, `config/plugin-catalog.yaml` oder im Projekt. Kein Lesen aus `external/`.
- `scripts/lib/active_set.py` und `scripts/lib/runtime_gate.py` bleiben unverändert (AC-8). Kein Fragment vergibt Rechte.
- Die Entry-Dateien wachsen nicht (AC-9): `get_active_agents_data` liest weiter nur Framework-Daten.
- `selections`, `path-groups` und `complexity` sind in Fragmenten bis 6a beziehungsweise 6c `routing.field-not-allowed`.
- Python 3.9, Stdlib + PyYAML, kein Providername im Vergleich, kein Importzyklus. Neues Modul unter 600 Zeilen.
- Testaufruf: `python3 -m pytest -p no:homeassistant <Dateien>`; volle Suite nur in der CI.

## File Structure

| Datei | Zweck | Task |
|---|---|---|
| Create `scripts/lib/routing_fragments.py` | Quellen sammeln, Hülle prüfen, geschützte Trigger | 2 |
| Create `tests/test_routing_fragments.py` | Verträge der Quellen | 2, 3 |
| Modify `scripts/lib/routing_manifest.py` | Eintragsarten, Mischung, Overrides für Projekt- und Skill-Rollen | 2, 3 |
| Modify `scripts/lib/{delegation_table,intent_routing,model_resolution}.py` | Ziele, Quellen in der Detaildatei, `size_class` der Projektrolle | 3 |
| Modify `scripts/lib/plugin_lifecycle.py`, `scripts/lib/registry_query.py` | Overlay-Regel `framework_ids` | 4 |
| Modify `config/skills-registry.yaml`, `config/plugin-catalog.yaml` | erste Fragmente | 5 |
| Modify `config/project-config.schema.json`, `scripts/admin-server.py` | `routing-extensions`, `project-roles.<r>.routing` | 6 |
| Modify `docs/ui/admin-ui.html` | Herkunft je Feld | 7 |
| Create `scripts/lib/consistency/routing_fragments_check.py` | alle Fragmente prüfen, fehlende Wrapper melden | 5 |
| Modify `scripts/consistency-check.py`, `scripts/lib/sync_pipeline.py`, `scripts/lib/cli_commands.py` | Einhängen der Prüfungen, Übergabe des Modells | 5 |
| Modify Doku, `CHANGELOG.md` | Anleitung, Referenz | 8 |

**Echte Fundstellen (`origin/main` @ 5d34fc0c):** `validate_catalog_overrides` in `scripts/lib/plugin_lifecycle.py:244`; Aufrufer `scripts/lib/registry_query.py:101`, `:110`, `scripts/admin-server.py:8858`, `:9453`, `:9477` und `tests/test_plugin_lifecycle_1523.py:217`; `_skill_is_active` in `scripts/lib/skills.py:150`; `resolve_active_mcp_servers` in `scripts/lib/registry_query.py:153`, `resolve_active_external_tools` `:336`; `_report_foreign_role` in `scripts/lib/routing_manifest.py:428`; `_ALLOWED_FIELDS` in `scripts/lib/project_roles.py`; `PROJECT_WRITABLE_SECTIONS` in `scripts/admin-server.py:315`; `projectRole` im Schema bei Zeile 5686.

**Befund beim Lesen, hier mit behoben (Task 4):** `load_plugin_catalog` prüft bei einem Inline-Overlay mit dem Hüllschlüssel `plugins:` den inneren Teil, mischt aber die Hülle (`_deep_merge(catalog, inline)`). Ein Plugin aus dieser Form landet damit unter der ID `plugins`. Nur gelesen, nicht ausgeführt; der rote Test belegt es oder widerlegt es.

## Interfaces

**Konsumiert (Etappe 2):** `load_routed_roles`, `framework_routing_model`, `validate_routing_entry`, `find_not_for_cycles`, `RoutingModel`.

**Produziert:**

```python
# scripts/lib/routing_fragments.py
@dataclass(frozen=True)
class RoutingSource:
    name: str                 # "skill:<id>" | "plugin:<id>" | "project" | "extension"
    kind: str                 # "skill" | "plugin" | "project-role" | "extension"
    path: str                 # Fundort des Eintrags, z. B. "plugins.playwright.routing.roles.e2e-tester"
    role: str
    entry: Mapping[str, Any]
    info: Mapping[str, Any]   # nur Eigentümer: short_desc, description, workflow_tier, handoff

@dataclass(frozen=True)
class CollectedSources:
    sources: tuple[RoutingSource, ...]   # Eigentümer, dann Plugins nach ID, dann Erweiterung
    errors: tuple[str, ...]
    warnings: tuple[str, ...]
    known_roles: frozenset[str]          # alle Skill-Rollen des Registers, auch inaktive

def collect_sources(agent_meta_root: Path, project_root: Path, config: Mapping[str, Any],
                    *, framework_roles: Collection[str], everything: bool = False) -> CollectedSources: ...
def protected_hits(texts: Iterable[str], protected: Mapping[str, Sequence[str]]) -> list[tuple[str, str]]: ...

# scripts/lib/routing_manifest.py
RoutingModel.skill_targets: tuple[str, ...] = ()      # neues Feld mit Standardwert
# validate_routing_entry: kind zusätzlich "skill", "project-role", "contribution"
# model.sources: "tester.triggers" -> "framework, plugin:x, extension" | "override" | "skill:<id>" | "project"

# scripts/lib/plugin_lifecycle.py
def validate_catalog_overrides(overrides: object, *, source: str, framework_ids: Collection[str]) -> None: ...

# scripts/lib/consistency/routing_fragments_check.py
def check_routing_fragments(agent_meta_root: Path) -> list[Finding]: ...
def check_routing_targets(project_root: Path, active_providers: Sequence[str],
                          capabilities: Mapping[str, Mapping], active_set, *, model) -> list: ...
```

`framework_routing_model` liefert ab hier auch alle Skills und Plugins (`everything=True`). Etappe 4 und 5 bauen darauf.

## Parallelisierungs-Matrix

```mermaid
flowchart TD
  W1["Welle 1: Task 1"] --> W2["Welle 2: Task 2 und 4"] --> W3["Welle 3: Task 3"]
  W3 --> W4["Welle 4: Task 5 und 6"] --> W5["Welle 5: Task 7"] --> W6["Welle 6: Task 8"] --> W7["Welle 7: Task 9"]
```

| Welle | Tasks | parallel_with | conflicts_with | Batch-Größe |
|---|---|---|---|---|
| 1 | task-1 | — | — | 1 |
| 2 | task-2, task-4 | task-2, task-4 | task-4 mit task-6 | 2 |
| 3 | task-3 | — | — | 1 |
| 4 | task-5, task-6 | task-5, task-6 | task-6 mit task-4 | 2 |
| 5 | task-7 | — | — | 1 |
| 6 | task-8 | — | — | 1 |
| 7 | task-9 | — | — | 1 |

## Phasen- und PR-Grenzen

| Phase | PR | Tasks | Gate |
|---|---|---|---|
| P3 | PR-S3, Branch `feat/intent-routing-fragments` (Hinweis: Etappe 3 wird laut Nutzerauftrag auf dem bestehenden Branch `feat/intent-routing-manifest` umgesetzt, PR #1892, wie Etappe 2) | task-1 bis task-9 | alle `Verification:` grün beobachtet; Zuwachs gemessen und höchstens 100 Bytes; Issue zu R5 existiert; offene Befunde: keine |

## Task-Übersicht

| # | Task | Agent | Phase | Depends on | Parallel with | Conflicts with | Commit |
|---|---|---|---|---|---|---|---|
| 1 | Issue zu R5 | feedback | P3 | — | — | — | — |
| 2 | Quellen sammeln und prüfen | senior-developer | P3 | task-1 | task-4 | — | `feat: collect routing fragments` |
| 3 | Mischung und Ausgabe | senior-developer | P3 | task-2 | — | — | `feat: merge routing fragments into the model` |
| 4 | Overlay-Regel | developer | P3 | task-1 | task-2 | task-6 | `feat: guard routing in catalog overlays` |
| 5 | Erste Fragmente und Prüfungen | developer | P3 | task-3 | task-6 | — | `feat: route registered skills and plugins` |
| 6 | Schema und Admin-API | developer | P3 | task-3, task-4 | task-5 | task-4 | `feat(admin): accept routing extensions` |
| 7 | UI: Herkunft je Feld | developer | P3 | task-6 | — | — | `feat(admin-ui): show routing sources` |
| 8 | Doku | documenter | P3 | task-7 | — | — | `docs: explain routing fragments` |
| 9 | Push und PR | git | P3 | task-8 | — | — | — |

### Task 1: Issue zu R5

**Agent:** feedback
**Files:**
- Modify: — (nur GitHub)
**Interfaces:** Risiko R5. **Produces:** Issue-Nummer für den PR-Text. **Consumes:** —
**Depends on:** —
**Parallel with:** —
**Conflicts with:** —
**Phase:** P3
**PR:** PR-S3
**Review-Findings:** —
**Verification:** `gh issue list --search "AGENT_ALLOWLIST project roles"` → genau ein offenes Issue

- [x] Step 1: Bestehendes Issue suchen; sonst anlegen: Projektrollen fehlen in `_plugin_agent_allowlist` (`scripts/lib/runtime_gate.py`), ihnen sind im Opencode-Plugin laut Vorlage `edit` und `shell` verwehrt; Lösungsvorschlag nennt beide Wege (Projektrollen mit eigenem Rechtefeld oder dokumentierte Grenze).

**Beleg (Task 1):** verified: `gh issue list --search "AGENT_ALLOWLIST project roles" --state open` → genau ein offenes Issue, [#1893](https://github.com/Popoboxxo/agent-meta/issues/1893).

### Task 2: Quellen sammeln und prüfen

**Agent:** senior-developer
**Files:**
- Create: `scripts/lib/routing_fragments.py` — Sammeln, Hülle, geschützte Trigger
- Create: `tests/test_routing_fragments.py` — Quellen und Fehlerfälle
- Modify: `scripts/lib/routing_manifest.py` — `_FIELDS`, Grenzen je Art
**Interfaces:** IC-3, IC-4, IC-7. **Produces:** `collect_sources`, `RoutingSource`, `protected_hits`. **Consumes:** `load_external_skills_config`, `_skill_is_active`, `load_plugin_catalog`, `resolve_active_mcp_servers`, `resolve_active_external_tools`, `_normalize_enabled_config`.
**Depends on:** task-1
**Parallel with:** task-4
**Conflicts with:** —
**Phase:** P3
**PR:** PR-S3
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_fragments.py tests/test_import_acyclicity.py` → vorher `ModuleNotFoundError`, danach grün

- [x] Step 1: Tests schreiben (rot). Skill- und Plugin-Daten kommen über Monkeypatch, damit der Test nicht an echten Fragmenten hängt.

```python
# tests/test_routing_fragments.py
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))

from lib import routing_fragments as rf  # noqa: E402

_ROLES = ("developer", "tester", "e2e-tester", "security-auditor")
_SKILL = {"triggers": ["Gridfinity"], "examples": {"de": ["Plane ein Raster."]}}


def _fragment(role, entry, **extra):
    return {"schema": 1, "roles": {role: entry}, **extra}


@pytest.fixture
def collect(monkeypatch, tmp_path):
    def run(config=None, *, skills=None, plugins=None, everything=False):
        monkeypatch.setattr(rf, "load_external_skills_config",
                            lambda _root: {"repos": {}, "skills": skills or {}})
        monkeypatch.setattr(rf, "load_plugin_catalog", lambda *_a, **_k: plugins or {})
        return rf.collect_sources(_ROOT, tmp_path, config or {}, framework_roles=_ROLES,
                                  everything=everything)
    return run


def _skill(entry=_SKILL, role="grid", fragment_role=None, **extra):
    return {"role": role, "approved": True, "enabled-by-default": True, "description": "Grid",
            "routing": _fragment(fragment_role or role, entry), **extra}


def _codes(messages):
    return [message.split(": ", 1)[0] for message in messages]


def test_active_approved_skill_is_an_owner(collect):
    found = collect(skills={"s": _skill()})
    assert found.errors == ()
    assert [(s.name, s.kind, s.role) for s in found.sources] == [("skill:s", "skill", "grid")]


@pytest.mark.parametrize("change,warnings", [
    ({"enabled-by-default": False}, []),
    ({"approved": False}, ["routing.skill-not-approved"]),
    ({"approved": "yes"}, ["routing.skill-not-approved"]),
])
def test_inactive_or_unapproved_skill_gives_no_source(collect, change, warnings):
    found = collect(skills={"s": {**_skill(), **change}})
    assert (found.sources, found.errors, _codes(found.warnings)) == ((), (), warnings)


def test_plugins_come_sorted_and_before_the_extension(collect):
    plugins = {pid: {"kind": "cli-tool", "routing": _fragment("tester", {"triggers": [trigger]})}
               for pid, trigger in (("zeta", "Zeta"), ("alpha", "Alpha"))}
    config = {"plugins": {"zeta": {"enabled": True}, "alpha": {"enabled": True}},
              "routing-extensions": _fragment("tester", {"triggers": ["Regressionslauf"]})}
    found = collect(config, plugins=plugins)
    assert [s.name for s in found.sources] == ["plugin:alpha", "plugin:zeta", "extension"]


@pytest.mark.parametrize("fragment,code", [
    ({"roles": {"tester": {"triggers": ["X1"]}}}, "routing.unsupported-schema"),
    ({"schema": 2, "roles": {"tester": {"triggers": ["X1"]}}}, "routing.unsupported-schema"),
    ({"schema": 1}, "routing.invalid-entry"),
    (None, "routing.invalid-entry"),
    ({"schema": 1, "roles": {"tester": None}}, "routing.invalid-entry"),
    ({"schema": 1, "roles": {"tester": {"triggers": ["X1"]}}, "selections": {}},
     "routing.field-not-allowed"),
    (_fragment("tester", {"triggers": ["X1"], "examples": ["y"]}), "routing.field-not-allowed"),
    (_fragment("tester", {"triggers": [f"T{n}" for n in range(5)]}), "routing.invalid-entry"),
    (_fragment("nobody", {"triggers": ["X1"]}), "routing.unknown-role"),
    (_fragment("developer", {"triggers": ["OWASP"]}), "routing.protected-trigger"),
])
def test_invalid_plugin_fragment(collect, fragment, code):
    found = collect({"plugins": {"p": {"enabled": True}}},
                    plugins={"p": {"kind": "cli-tool", "routing": fragment}})
    assert _codes(found.errors) == [code]
    assert found.sources == ()
    inactive = collect({"plugins": {"p": {"enabled": False}}},
                       plugins={"p": {"kind": "cli-tool", "routing": fragment}})
    assert inactive.errors == ()


@pytest.mark.parametrize("entry,code", [
    ({"triggers": ["Grid"]}, "routing.invalid-entry"),
    ({**_SKILL, "priority": 51}, "routing.invalid-entry"),
    ({**_SKILL, "size_class": "S"}, "routing.field-not-allowed"),
    ({**_SKILL, "triggers": ["OWASP."]}, "routing.protected-trigger"),
    ({**_SKILL, "examples": {"de": ["Starte ein Audit, sofort."]}}, "routing.protected-trigger"),
])
def test_invalid_skill_entry(collect, entry, code):
    assert _codes(collect(skills={"s": _skill(entry)}).errors) == [code]


def test_skill_may_only_describe_its_own_role(collect):
    found = collect(skills={"s": _skill(fragment_role="developer")})
    assert _codes(found.errors) == ["routing.field-not-allowed"]


@pytest.mark.parametrize("skills", [
    {"s": _skill(role="tester")},
    {"a": _skill(), "b": _skill()},
])
def test_two_owners_conflict(collect, skills):
    assert _codes(collect(skills=skills).errors) == ["routing.owner-conflict"]


def test_project_role_old_form_is_read_with_a_warning(collect):
    role = {"short_desc": "x", "routing": {"addressability": "keyword"},
            "routing_patterns": {"keywords": ["SEPA"], "examples": ["Prüfe SEPA."]}}
    found = collect({"project-roles": {"billing": role}})
    assert found.sources[0].entry == {
        "addressability": "keyword", "triggers": ["SEPA"], "examples": ["Prüfe SEPA."]}
    assert _codes(found.warnings) == ["config.deprecated-key"]
    assert "project-roles.billing.routing" in found.warnings[0]


def test_both_forms_at_once_are_an_error(collect):
    role = {"short_desc": "x", "routing": {"triggers": ["SEPA"]},
            "routing_patterns": {"keywords": ["SEPA"]}}
    assert _codes(collect({"project-roles": {"billing": role}}).errors) == ["routing.invalid-entry"]


@pytest.mark.parametrize("config", [
    {"routing-extensions": _fragment("developer", {"triggers": ["OWASP"]})},
    {"project-roles": {"billing": {"short_desc": "x", "routing": {
        "addressability": "keyword", "triggers": ["OWASP"]}}}},
])
def test_project_sources_may_take_protected_triggers_visibly(collect, config):
    found = collect(config)
    assert found.errors == ()
    assert _codes(found.warnings) == ["routing.protected-trigger"]
```

- [x] Step 2: Eintragsarten in `routing_manifest.py`

```python
_FIELDS = {
    "framework": ...,                       # unverändert
    "override": _OVERRIDE_FIELDS,
    "project-role": _OVERRIDE_FIELDS | {"direct_dispatch_order", "direct_dispatch_operation",
                                        "direct_dispatch_condition", "parallel"},
    "skill": frozenset({"triggers", "examples", "not_for", "priority", "intents"}),
    "contribution": frozenset({"triggers"}),
}
```

Zusatzregeln in `_entry_findings`: `skill` verlangt `triggers` und mindestens ein Beispiel und begrenzt `priority` auf 50; `contribution` verlangt `triggers`. `excluded` bleibt nur bei `framework` erlaubt. `schema` wird vor der Prüfung geprüft und entfernt (auch in `project-roles.<r>.routing`, dort optional).

- [x] Step 3: Modul. Kernstück ist eine gemeinsame Hüllenprüfung:

```python
_ENVELOPE = frozenset({"schema", "roles"})   # selections, path-groups: stage 6a; complexity: 6c


def _envelope_problem(fragment: object) -> tuple[str, str, str] | None:
    """``(field, code, text)`` of the first problem of a fragment, else ``None``."""
    if not isinstance(fragment, Mapping):
        return "", _INVALID, f"expected a mapping, got {_shown(fragment)}"
    extra = sorted(str(key) for key in fragment if key not in _ENVELOPE)
    if extra:
        return extra[0], _NOT_ALLOWED, "key is unknown or not allowed here"
    if type(fragment.get("schema")) is not int or fragment["schema"] != SCHEMA_VERSION:
        return ("schema", "routing.unsupported-schema",
                f"unsupported version {_shown(fragment.get('schema'))}, supported: {SCHEMA_VERSION}")
    if not isinstance(fragment.get("roles"), Mapping) or not fragment["roles"]:
        return "roles", _INVALID, "expected at least one role entry"
    return None


def protected_hits(
    texts: Iterable[str], protected: Mapping[str, Sequence[str]]
) -> list[tuple[str, str]]:
    """``(text, role)`` for every text that contains a protected trigger (IC-7)."""
    return [(text, role) for text in texts for role, triggers in sorted(protected.items())
            if any(match_triggers(text, trigger) in ("exact", "token") for trigger in triggers)]
```

Regeln beim Sammeln:

| Quelle | Aktiv | Rolle muss sein | Geschützter Treffer |
|---|---|---|---|
| `project-roles.<r>` | immer, Wirkung nur bei aktiver Rolle | eigener Schlüssel | WARNING |
| `skills.<id>.routing` | `_skill_is_active(id, cfg, _normalize_enabled_config(config.get("external-skills", {})))` und `approved is True` | `skills.<id>.role` | Fehler |
| `plugins.<id>.routing` | ID in MCP- oder Tool-Liste der aktiven Plugins | Framework-Rolle | Fehler, außer das Framework führt den Trigger für diese Rolle schon |
| `routing-extensions` | immer | Framework-, Projekt- oder Skill-Rolle | WARNING |

`everything=True` nimmt alle Skills mit `approved: true` und alle Plugins des Katalogs. Dieser Modus meldet zusätzlich Fehler in nicht freigegebenen Skills nicht. Zwei Eigentümer ergeben `routing.owner-conflict`; gemeldet wird die Rolle mit beiden Fundorten.

`routing_manifest.py` importiert `routing_fragments`; umgekehrt importiert `routing_fragments` `validate_routing_entry` erst in der Funktion. Alternativ wandern `_FIELDS` und die Eintragsprüfung nach `routing_fragments.py`. Die zweite Form ist vorzuziehen, sobald `routing_manifest.py` sonst 600 Zeilen überschreitet; `validate_routing_entry` bleibt dann als Re-Export am Ort der Spec.

- [x] Step 4: Tests grün, commit

**Beleg (Task 2):** verified: `python3 -m pytest -p no:homeassistant tests/test_routing_fragments.py tests/test_import_acyclicity.py` → 35 passed (vorher `ModuleNotFoundError`); Commit 3c3ea6c0. `_FIELDS` und die Eintragsprüfung sind nach `scripts/lib/routing_fragments.py` verschoben (596 Zeilen bei Task 2; nach Rework 598 Zeilen), `validate_routing_entry` bleibt als Re-Export in `scripts/lib/routing_manifest.py`; `tests/test_routing_source.py` hat `routing_fragments.py` in der Allowlist ergänzt.

### Task 3: Mischung und Ausgabe

**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/routing_manifest.py` — Quellen mischen, `_apply_role_override`, `skill_targets`
- Modify: `scripts/lib/delegation_table.py` — Ziele aus dem Modell
- Modify: `scripts/lib/intent_routing.py` — `not_for`, `orchestrator_only`, `sources` ohne Bedingung
- Modify: `scripts/lib/model_resolution.py` — `_role_size_class` für Projektrollen
- Modify: `tests/test_routing_manifest.py`, `tests/test_project_role_render_matrix.py`, `tests/test_project_role_active_set.py`, `tests/test_routing_detail_file.py`, `tests/test_active_role_call_sites.py` — Fälle
- Modify: `tests/fixtures/ac01-baseline/hashes.json` — nur die Detaildateien und abhängige Hash-Listen
**Interfaces:** IC-5, IC-6, IC-8. **Produces:** `RoutingModel.skill_targets`, Quellenangaben. **Consumes:** `collect_sources`.
**Depends on:** task-2
**Parallel with:** —
**Conflicts with:** —
**Phase:** P3
**PR:** PR-S3
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_manifest.py tests/test_project_role_render_matrix.py tests/test_project_role_active_set.py tests/test_routing_detail_file.py tests/test_active_role_call_sites.py tests/test_context_budgets.py` → vorher fehlen die Zeilen, danach grün

- [x] Step 1: Tests schreiben (rot)

```python
def test_extension_appends_and_framework_growth_stays_visible(monkeypatch):
    """AC-20: an extension adds, it does not freeze the framework list."""
    config = {**_config(), "routing-extensions": {
        "schema": 1, "roles": {"tester": {"triggers": ["Regressionslauf", "TDD"]}}}}
    before = _triggers(resolve_config(config), "tester")
    assert before[-1] == "Regressionslauf"
    assert [t.casefold() for t in before].count("tdd") == 1        # no duplicate
    grown = copy.deepcopy(_FRAMEWORK)
    grown["tester"]["routing"]["triggers"].append("Neuer Framework-Trigger")
    monkeypatch.setattr(rm, "load_routed_roles", lambda _root: grown)
    assert "Neuer Framework-Trigger" in _triggers(resolve_config(config), "tester")


def test_override_replaces_the_contribution_too():
    config = {**_config({"tester": {"triggers": ["Nur dieser"]}}), "routing-extensions": {
        "schema": 1, "roles": {"tester": {"triggers": ["Regressionslauf"]}}}}
    model = resolve_config(config)
    assert _triggers(model, "tester") == ["Nur dieser"]
    assert model.sources["tester.triggers"] == "override"


def test_plugin_trigger_disappears_with_the_plugin():
    config = {**_config(), "plugins": {"playwright": {"enabled": True}}}
    on = resolve_config(config)
    assert "Playwright" in _triggers(on, "e2e-tester")
    assert on.sources["e2e-tester.triggers"] == "framework, plugin:playwright"
    config["plugins"]["playwright"]["enabled"] = False
    assert "Playwright" not in _triggers(resolve_config(config), "e2e-tester")


def test_inactive_role_in_extension_warns_and_in_plugin_is_info():
    config = {**_config(), "roles": ["developer"], "plugins": {"playwright": {"enabled": True}},
              "routing-extensions": {"schema": 1, "roles": {"tester": {"triggers": ["X1"]}}}}
    model = resolve_config(config)
    assert _codes(model.warnings) == ["routing.inactive-role"]
    assert _codes(model.notes) == ["routing.inactive-role"]


def test_skill_role_can_be_overridden_and_is_a_target():
    config = {**_config({"home-organization-specialist": {"priority": 30}}),
              "external-skills": {"home-organization": {"enabled": True}}}
    model = resolve_config(config)
    assert (model.violations, model.warnings) == ((), ())
    assert model.skill_targets == ("home-organization-specialist",)
    assert "home-organization-specialist" in model.targets
    rules = get_routing_rules(_ROOT, config, {}, model=model)
    assert "home-organization-specialist" in rules["target_agents"]
    assert next(r for r in rules["rules"] if r["agent"] == "home-organization-specialist")["priority"] == 30
```

`test_plugin_trigger_…` und `test_skill_role_…` brauchen die Daten aus Task 5. Bis dahin laufen sie mit denselben Monkeypatches wie in `tests/test_routing_fragments.py`; Task 5 entfernt sie. `test_project_role_render_matrix.py` bekommt zu AC-16 einen Fall: Der vorhandene Probe-Sync enthält bei Claude, Opencode und Gemini je eine Zeile `<projektrolle>|…|` im Orchestrator; die Agent-Tabelle der Entry-Dateien bleibt gleich (AC-9).

- [x] Step 2: Reihenfolge im Resolver: Eigentümer, Plugins, Erweiterung, Override, dann Zyklusprüfung und Prüfung „Keyword-Rolle ohne Trigger und Beispiel“ auf dem Endstand.

```python
def _append_triggers(self, source: RoutingSource) -> None:
    routing = dict(self.roles[source.role].get("routing") or {})
    present = list(routing.get("triggers") or [])
    known = {trigger.casefold() for trigger in present}
    added = [t for t in source.entry["triggers"]
             if not (t.casefold() in known or known.add(t.casefold()))]
    if not added or _derive_addressability(self.roles[source.role])[0] != "keyword":
        return
    self.roles[source.role] = {
        **self.roles[source.role], "routing": {**routing, "triggers": present + added}}
    key = f"{source.role}.triggers"
    self.sources[key] = f"{self.sources[key]}, {source.name}" if key in self.sources else source.name
```

Hat eine Keyword-Rolle nur Beispiele und keinen Trigger, beginnt die Quelle mit dem Namen des Beitrags. `_apply_role_override` nimmt `base = self.roles[role]` statt `self.framework[role]`; `_report_foreign_role` behandelt nur noch wirklich unbekannte Namen und inaktive Skill-Rollen (WARNING `routing.inactive-role`).

- [x] Step 3: `get_routing_rules`: `target_agents` ist die Vereinigung aus den heutigen aktiven Namen und `model.skill_targets`, sortiert. `short_desc` und `workflow_tier` stammen bei Projekt- und Skill-Rollen aus `RoutingSource.info`.
- [x] Step 4: `_role_size_class` liest in dieser Reihenfolge: `routing-overrides.roles`, `routing.roles`, `project-roles.<r>.routing.size_class`, Framework. Der Override gilt jetzt auch für Projektrollen. Ein Test je Stufe in `tests/test_project_role_active_set.py`.
- [x] Step 5: `routing-details.md` zeigt je Rolle `not_for`, `orchestrator_only` und `sources`. Die Vergleichswerte in `tests/fixtures/ac01-baseline/hashes.json` ändern sich nur für die Detaildatei je Provider und die davon abhängigen `generated-file-hashes.json`; der Grund kommt ins „Rebaseline log“ von `tests/test_ac01_render_identity.py`. Die Regel dieser Datei (Schreiben nur auf sauberem `main`-Stand) vorher lesen und einhalten.
- [x] Step 6: AC-8 erneut: `_plugin_agent_allowlist` und die Dispatcher-Liste sind mit und ohne Fragmente gleich (`tests/test_routing_detail_file.py:139` um eine Projektrolle und einen Skill erweitern). AC-10 erneut: jede Zeichenklasse aus IC-7 in jedem Textfeld eines Fragments (Parametrisierung `_FORBIDDEN` wiederverwenden). AC-6: zwei Modelle mit umgekehrter Plugin-Reihenfolge in der Config liefern gleiche Regeln.
- [x] Step 7: Tests grün, commit

**Beleg (Task 3):** verified: `python3 -m pytest -p no:homeassistant tests/test_routing_manifest.py tests/test_project_role_render_matrix.py tests/test_project_role_active_set.py tests/test_routing_detail_file.py tests/test_active_role_call_sites.py tests/test_context_budgets.py` → 339 passed; zusätzlich 87 passed (`python3 -m pytest -p no:homeassistant tests/test_routing_fragments.py tests/test_import_acyclicity.py tests/test_routing_source.py tests/test_routing_lines_compact.py` → 87 passed). `tests/fixtures/ac01-baseline/hashes.json`: 10 Einträge für `routing-details.md` 2c07f4e4 → 689851b3, `generated-file-hashes.json` unverändert; Rebaseline-Log in `tests/test_ac01_render_identity.py`. Commit a1eeb1f1.

### Task 4: Overlay-Regel

**Agent:** developer
**Files:**
- Modify: `scripts/lib/plugin_lifecycle.py` — `validate_catalog_overrides`
- Modify: `scripts/lib/registry_query.py` — `load_plugin_catalog`
- Modify: `scripts/admin-server.py` — drei Aufrufer
- Modify: `tests/test_plugin_lifecycle_1523.py` — Fälle
**Interfaces:** IC-3, AC-19. **Produces:** Parameter `framework_ids`. **Consumes:** —
**Depends on:** task-1
**Parallel with:** task-2
**Conflicts with:** task-6
**Phase:** P3
**PR:** PR-S3
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_plugin_lifecycle_1523.py` → vorher `TypeError: unexpected keyword argument 'framework_ids'`, danach grün

- [x] Step 1: Tests schreiben (rot)

```python
def test_overlay_routing_only_for_project_plugins():
    routing = {"schema": 1, "roles": {"tester": {"triggers": ["X1"]}}}
    with pytest.raises(SyncError, match="PLUGIN_OVERRIDE_FORBIDDEN.*playwright.*routing-overrides"):
        validate_catalog_overrides(
            {"playwright": {"routing": routing}}, source="x", framework_ids={"playwright"})
    validate_catalog_overrides(
        {"my-tool": {"routing": routing}}, source="x", framework_ids={"playwright"})


def test_file_layer_cannot_open_the_inline_layer(tmp_path):
    """framework_ids is taken before any merge: a project plugin stays a project plugin."""
    (tmp_path / ".meta-config").mkdir()
    (tmp_path / ".meta-config" / "plugin-catalog.yaml").write_text(
        "my-tool: {kind: cli-tool}\n", encoding="utf-8")
    routing = {"schema": 1, "roles": {"tester": {"triggers": ["X1"]}}}
    for inline in ({"my-tool": {"routing": routing}}, {"plugins": {"my-tool": {"routing": routing}}}):
        catalog = load_plugin_catalog(REPO_ROOT, {"plugin-catalog": inline}, tmp_path)
        assert catalog["my-tool"]["routing"] == routing
        assert "plugins" not in catalog
```

- [x] Step 2: Umsetzen. In `load_plugin_catalog`: `framework_ids = frozenset(catalog)` direkt nach dem Laden des Framework-Katalogs; `_deep_merge(catalog, inline_plugins)` statt `inline`. Im Validator:

```python
        if "routing" in override and plugin_id in framework_ids:
            _fail("PLUGIN_OVERRIDE_FORBIDDEN",
                  f"{source}: plugin '{plugin_id}' sets 'routing'; use routing-overrides to "
                  "change the routing of a framework plugin")
```

- [x] Step 3: Die drei Admin-Aufrufer übergeben `framework_ids` aus `load_plugin_catalog(agent_meta_root)` ohne Projekt. `REPO_ROOT` in der Testdatei nachsehen und den dortigen Namen verwenden.
- [x] Step 4: Tests grün, commit

**Beleg (Task 4):** verified: `python3 -m pytest -p no:homeassistant tests/test_plugin_lifecycle_1523.py` → 58 passed (vorher 7 failed / 51 passed); Commit 816dcecc. Der Befund zur `plugins:`-Hülle in `load_plugin_catalog` ist bestätigt und behoben.

### Task 5: Erste Fragmente und Prüfungen

**Agent:** developer
**Files:**
- Modify: `config/skills-registry.yaml` — sieben `routing`-Blöcke
- Modify: `config/plugin-catalog.yaml` — `playwright`, `graphify`
- Create: `scripts/lib/consistency/routing_fragments_check.py` — zwei Prüfungen
- Modify: `scripts/consistency-check.py` — Einhängen in `_model_and_template_checks`
- Modify: `scripts/lib/sync_pipeline.py` — Einhängen in die Sync-End-Prüfungen
- Modify: `scripts/lib/cli_commands.py` — übergibt das Modell über `extra` an die Sync-End-Prüfungen (Step 4)
- Modify: `tests/test_routing_fragments.py`, `tests/test_sync_end_checks.py`, `tests/test_routing_keywords_language_neutral.py` — Fälle
**Interfaces:** IC-3, IC-6, IC-9 (Sprachregel), AC-17, AC-21. **Produces:** `check_routing_fragments`, `check_routing_targets`. **Consumes:** `collect_sources`, `framework_routing_model`.
**Depends on:** task-3
**Parallel with:** task-6
**Conflicts with:** —
**Phase:** P3
**PR:** PR-S3
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_fragments.py tests/test_sync_end_checks.py tests/test_routing_keywords_language_neutral.py` und `python3 scripts/consistency-check.py` → vorher fehlt das Modul, danach grün und 0 ERROR

- [x] Step 1: Tests schreiben (rot)

```python
def test_every_shipped_fragment_is_valid():
    found = rf.collect_sources(_ROOT, _ROOT / ".tmp" / "no-project", {},
                               framework_roles=load_roles_config(_ROOT)["roles"], everything=True)
    assert found.errors == ()
    assert {s.name for s in found.sources} == {
        "plugin:graphify", "plugin:playwright", "skill:home-organization",
        "skill:opengrid-openscad", "skill:reqogniloom-change-manager",
        "skill:reqogniloom-quality-auditor", "skill:reqogniloom-requirements-architect",
        "skill:reqogniloom-risk-analyst", "skill:reqogniloom-test-engineer"}


def test_missing_wrapper_of_an_active_skill_is_reported(tmp_path):
    model = SimpleNamespace(skill_targets=("grid",))
    capabilities = {"P": {"agents_dir": "agents", "agent_ext": ".md"}}
    found = check_routing_targets(tmp_path, ["P"], capabilities, None, model=model)
    assert [(f.severity.value, f.check) for f in found] == [("WARNING", "routing.target-missing")]
    (tmp_path / "agents").mkdir()
    (tmp_path / "agents" / "grid.md").write_text("x", encoding="utf-8")
    assert check_routing_targets(tmp_path, ["P"], capabilities, None, model=model) == []
```

Die Schlüssel `agents_dir` und `agent_ext` vor dem Schreiben gegen `merge_provider_mappings` prüfen.

- [x] Step 2: Daten. Trigger sind sprachneutral oder Fachbegriffe, damit `config/routing-language.yaml` keine neue Ausnahme braucht. Keiner enthält `Audit`, `Security`, `OWASP`, `Code Review` oder `Code-Qualität`.

| Quelle | Rolle | Trigger | Beispiel de | Beispiel en | Weiteres |
|---|---|---|---|---|---|
| `reqogniloom-change-manager` | change-manager | Change Request; Change Impact | Bewerte die Auswirkungen des Änderungsantrags CR-12. | Assess the impact of change request CR-12. | priority 40 |
| `reqogniloom-quality-auditor` | quality-auditor | Requirements Quality; Traceability Check | Prüfe, ob alle Anforderungen messbar formuliert sind. | Check whether every requirement is measurable. | priority 40 |
| `reqogniloom-requirements-architect` | requirements-architect | Requirements Architecture; Requirements Breakdown | Zerlege die Systemanforderungen in Teilsysteme. | Break the system requirements down into subsystems. | priority 40 |
| `reqogniloom-risk-analyst` | risk-analyst | FMEA; Risk Assessment | Erstelle eine FMEA für das Ladegerät. | Create an FMEA for the charger. | priority 40 |
| `reqogniloom-test-engineer` | test-engineer | Verification Plan; Test Case Design | Leite Verifikationsfälle aus den Anforderungen ab. | Derive verification cases from the requirements. | `not_for`: „Code-Tests schreiben“ → tester |
| `home-organization` | home-organization-specialist | Gridfinity; French Cleat; Underware | Plane ein Gridfinity-Raster für die Schublade. | Plan a Gridfinity layout for the drawer. | `not_for`: „Einzelteil ohne Rastersystem“ → openscad-developer |
| `opengrid-openscad` | opengrid-designer | OpenGrid; Multiconnect; QuackWorks | Erzeuge einen OpenGrid-Halter für die Wand. | Generate an OpenGrid wall holder. | priority 40 |
| `playwright` | e2e-tester | Playwright | — | — | Beitrag |
| `graphify` | explorer | Graphify | — | — | Beitrag |

Die Inhalte der sieben Skills liegen in externen Repos und wurden nicht gelesen. Die Trigger folgen Name und Beschreibung im Register. Die Trigger sind mit OE-6 (entschieden: A) bestätigt.

- [x] Step 3: `check_routing_fragments(root)` ruft `collect_sources(…, everything=True)` auf und macht aus jedem Fehler einen ERROR, dazu aus Verletzungen von `framework_routing_model`. Aufruf in `_model_and_template_checks` mit `_AGENT_META_ROOT`.
- [x] Step 4: `check_routing_targets` bekommt in `sync_pipeline.py` das Modell über das vorhandene Feld `extra` der Prüfliste; die Funktion, die die Liste baut, bekommt dafür den Parameter `model`. Übergeben wird `ctx.variables[ROUTING_MODEL_KEY]` in `scripts/lib/cli_commands.py` beim Aufruf um Zeile 3083; damit gehört `scripts/lib/cli_commands.py` zu den Dateien dieses Tasks. Im Probelauf ohne Schreiben entfällt die Prüfung, weil die Wrapper dort noch fehlen können.
- [x] Step 5: Zuwachs messen: `_measure` aus `tests/test_context_budgets.py` vor und nach dem Commit für den engsten Provider; Ergebnis in den PR-Text. Grenze 100 Bytes.
- [x] Step 6: Tests grün, commit

**Beleg (Task 5):** verified: `python3 -m pytest -p no:homeassistant tests/test_routing_fragments.py tests/test_sync_end_checks.py tests/test_routing_keywords_language_neutral.py` → 59 passed; `python3 scripts/consistency-check.py` → Exit 0 (verified am HEAD nach Rework: 43 WARN, 0 ERROR; zum Task-Commit-Stand 44 WARN); `python3 scripts/sync.py --validate` → Exit 0 (verified am HEAD nach Rework: 43 WARN + 4 WARN (`project.yaml`), 0 ERROR; zum Task-Commit-Stand 44 WARN + 4 WARN). Zuwachs mit `_measure` (Continue) vorher 443/30627/69204/31070 Bytes und nachher gleich → 0 Bytes (Grenze 100). Commit 5a38779a; die Monkeypatches der zwei Tests in `tests/test_routing_manifest.py` sind entfernt.

### Task 6: Schema und Admin-API

**Agent:** developer
**Files:**
- Modify: `config/project-config.schema.json` — `routing-extensions`, `projectRole.routing`
- Modify: `scripts/admin-server.py` — `PROJECT_WRITABLE_SECTIONS`, `RoutingService`, `_guard_routing_overrides_write`
- Modify: `tests/test_admin_routing_api.py`, `tests/test_admin_server.py`, `tests/fixtures/topology-golden/schema-property-paths.json` — Fälle und Schlüsselliste
**Interfaces:** IC-4, IC-11, AC-3, AC-5. **Produces:** schreibbarer Abschnitt `routing-extensions`; `get_model()["sources"]`. **Consumes:** Resolver; `_locked_project_config` aus PR #1885.
**Depends on:** task-3, task-4
**Parallel with:** task-5
**Conflicts with:** task-4
**Phase:** P3
**PR:** PR-S3
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_admin_routing_api.py tests/test_admin_server.py` → vorher HTTP 400 „section not writable“, danach grün

- [x] Step 1: Tests schreiben (rot)

```python
def _put(handler, section, data):
    handler._read_body = lambda: {"section": section, "data": data}
    handler._write_project_section()


def test_valid_extension_is_saved_and_shown_with_its_source(tmp_path):
    handler, captured = _make_handler(tmp_path)
    data = {"schema": 1, "roles": {"tester": {"triggers": ["Regressionslauf"]}}}
    _put(handler, "routing-extensions", data)
    assert handler.config_manager.read("project")["routing-extensions"] == data
    model = handler._routing_service().get_model()
    assert "Regressionslauf" in model["roles"]["tester"]["triggers"]
    assert model["sources"]["tester.triggers"] == "framework, extension"


@pytest.mark.parametrize("data", [
    {"roles": {"tester": {"triggers": ["X1"]}}},
    {"schema": 1, "roles": {"tester": {"priority": 70}}},
    {"schema": 1, "roles": {"tseter": {"triggers": ["X1"]}}},
])
def test_invalid_extension_is_rejected_and_nothing_is_written(tmp_path, data):
    handler, _captured = _make_handler(tmp_path)
    _put(handler, "routing-overrides", {"roles": {"tester": {"priority": 60}}})
    before = _project_file(tmp_path).read_bytes()
    with pytest.raises(ValueError, match="routing\\."):
        _put(handler, "routing-extensions", data)
    assert _project_file(tmp_path).read_bytes() == before
```

- [x] Step 2: Der Guard läuft, sobald sich einer der Abschnitte `routing-overrides`, `routing-extensions` oder `project-roles` ändert. Der Name `_guard_routing_overrides_write` bleibt, damit Tests und Aufrufer gleich bleiben. Die exakte Überschneidungsprüfung nimmt bis Etappe 4 die wirksamen Trigger des neuen Modells statt nur der Overrides.
- [x] Step 3: `DRAFT_SECTIONS` um `routing-extensions` erweitern (Vorschau). `get_model` setzt `source["roles.<r>.<feld>"]` weiter auf `default` oder `override`; die genaue Herkunft steht in `sources`.
- [x] Step 4: Schema: `routing-extensions` mit `schema`, `roles.<r>.triggers` (1–12); `projectRole.routing` mit denselben Schlüsseln wie die Eintragsart `project-role` plus `schema`, `additionalProperties: false`. Der vorhandene Gleichheitstest Schema gegen Validator (AC-5) wird über beide Blöcke parametrisiert.
- [x] Step 5: Tests grün, commit

**Beleg (Task 6):** verified: `python3 -m pytest -p no:homeassistant tests/test_admin_routing_api.py tests/test_admin_server.py` → 345 passed, 28 subtests; Regression: `python3 -m pytest -p no:homeassistant tests/test_routing_manifest.py tests/test_plugin_lifecycle_1523.py tests/test_import_acyclicity.py tests/test_orchestrator_topology_docs.py::test_schema_has_no_new_properties tests/test_admin_issue_1681_1685.py::test_all_writable_sections_reject_wrong_type_unchanged -q` → 391 passed; Commit 65ab3310. Die AC-5-Parametrisierung Schema gegen Validator für `routing-extensions` und `projectRole.routing` liegt in `tests/test_admin_routing_api.py`; `tests/fixtures/topology-golden/schema-property-paths.json` ist um `routing-extensions`, `routing-extensions.roles`, `routing-extensions.schema` ergänzt (über `_schema_property_paths()`).

### Task 7: UI: Herkunft je Feld

**Agent:** developer
**Files:**
- Modify: `docs/ui/admin-ui.html` — `viewProjectRouting`, `sourceBadge`
- Modify: `tests/test_admin_routing_api.py` — statische UI-Prüfung
**Interfaces:** IC-11, AC-32. **Produces:** Anzeige der Quellen. **Consumes:** `model.sources`.
**Depends on:** task-6
**Parallel with:** —
**Conflicts with:** —
**Phase:** P3
**PR:** PR-S3
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_admin_routing_api.py -k view` → vorher fehlt `sourceLabel`, danach grün; Browserprüfung bei 375, 1280 und 1440 px ohne verdeckte Bedienelemente

- [x] Step 1: Statischen Test schreiben (rot): Die Ansicht enthält `sourceLabel(`, liest `model.sources` und setzt kein `innerHTML`.
- [x] Step 2: Umsetzen

```javascript
  // "framework, plugin:playwright" -> "Framework + plugin playwright"
  const sourceLabel = (name, key) => {
    const raw = (model.sources || {})[`${name}.${key}`];
    if (!raw) return "Default";
    return raw.split(", ").map(part => {
      const [kind, id] = part.split(":");
      return id ? `${kind} ${id}` : kind[0].toUpperCase() + kind.slice(1);
    }).join(" + ");
  };
```

`sourceBadge` bekommt Rolle und Feld und zeigt `sourceLabel`; bei `override` bleibt der Text „Override“. Projekt- und Skill-Rollen stehen in derselben Tabelle, weil sie in `model.roles` liegen. Ihre Overrides und der Reset-Knopf funktionieren ohne Sonderweg. Eine eigene Eingabemaske für `routing-extensions` kommt erst in 8b.

- [x] Step 3: Test grün. Browserprüfung mit Playwright durch `e2e-tester`, Tastaturweg durch die Zeile einer Projektrolle.
- [x] Step 4: commit

**Beleg (Task 7):** verified: `python3 -m pytest -p no:homeassistant tests/test_admin_routing_api.py -k view` → 16 passed (vorher 1 failed); ganze Datei 92 passed; CSP-Test 54 passed (CSP-Hash erneuert). Browserprüfung durch `e2e-tester`: 375/1280/1440/1920 px je 0 überlappende interaktive Paare, Tastaturweg zu „Reset developer to default“ mit Enter bestanden, Konsole 0 Fehler; Commit 4f28ba03. Der V1-Fix #1878 kam als eigener Commit c67261df (`docs/ui/admin-ui.html`, `tests/test_ui_responsive_1593.py`; 7 passed, CSP 54 passed), weil die V1-Voraussetzung fehlte.

### Task 8: Doku

**Agent:** documenter
**Files:**
- Modify: `docs/guides/framework-reference.md` — Abschnitt 7 „Routing-Fragment schreiben“
- Modify: `docs/api/admin-ui-reference.md` — Abschnitt Routing
- Modify: `CHANGELOG.md` — neue Abbrüche und Zeilen aktiver Skills
- Modify: `docs/plans/2027-01-01-intent-routing-stage-3-plan.md` — Checkboxen und Belege
**Interfaces:** Migration. **Produces:** Anleitung. **Consumes:** Task 2 bis 7.
**Depends on:** task-7
**Parallel with:** —
**Conflicts with:** —
**Phase:** P3
**PR:** PR-S3
**Review-Findings:** —
**Verification:** `python3 scripts/consistency-check.py` → 0 ERROR; `python3 scripts/sync.py --validate` → Exit 0

- [x] Step 1: Anleitung mit je einem vollständigen Beispiel für Skill, Plugin, Projektrolle und `routing-extensions`, Grenzwerten, geschützten Triggern und dem Satz, dass Extension-Dateien kein Routing tragen
- [x] Step 2: CHANGELOG: aktive Skills bekommen Zeilen; `routing_patterns` in `project-roles` ist veraltet; ungültige Inhalte in `project-roles.<r>.routing` brechen den Sync ab
- [x] Step 3: Befehle ausführen, Ergebnis hier notieren, commit

**Beleg (Task 8):** verified: `python3 scripts/consistency-check.py` → Exit 0 (verified am HEAD nach Rework: 43 WARN, 0 ERROR; zum Task-Commit-Stand 44 WARN); `python3 scripts/sync.py --validate` → Exit 0 (verified am HEAD nach Rework: 43 WARN + 4 WARN (`project.yaml`), 0 ERROR; zum Task-Commit-Stand 44 WARN + 4 WARN); `python3 -m pytest -p no:homeassistant --basetemp=/var/tmp/opencode/pytest-task8 tests/test_docs_reference_freshness.py` → 9 passed. Die Doku-Änderungen stehen (`docs/guides/framework-reference.md` Abschnitt 7 „Routing-Fragment schreiben“, `docs/api/admin-ui-reference.md` Routing, `CHANGELOG.md`). Commit e3dbc835.

**Beleg (Review-Rework, 2027-01-01):** verified: `python3 -m pytest -p no:homeassistant --basetemp=/var/tmp/opencode/pytest-rework1 tests/test_orchestrator_topology_docs.py tests/test_orchestrator_compact_sections.py tests/test_template_slimming_equivalence.py tests/test_orchestrator_model_routing_render.py tests/test_model_range_render.py -q` → 70 passed; `python3 -m pytest -p no:homeassistant --basetemp=/var/tmp/opencode/pytest-rework2b tests/test_routing_fragments.py tests/test_import_acyclicity.py tests/test_routing_manifest.py tests/test_project_role_render_matrix.py tests/test_project_role_active_set.py tests/test_routing_detail_file.py tests/test_active_role_call_sites.py tests/test_context_budgets.py tests/test_admin_routing_api.py tests/test_admin_server.py tests/test_sync_end_checks.py tests/test_routing_keywords_language_neutral.py tests/test_plugin_lifecycle_1523.py -q` → 831 passed, 28 subtests; `python3 scripts/consistency-check.py` → Exit 0 (verified am HEAD nach Rework: 43 WARN, 0 ERROR); `python3 scripts/sync.py --validate` → Exit 0 (verified am HEAD nach Rework: 43 WARN + 4 WARN (`project.yaml`), 0 ERROR); `python3 scripts/sync.py --dry-run` → Exit 0. B-01 (Goldens neu gerendert, Grund `Playwright/Graphify plugin contribution, stage 3 IC-5/AC-18`), M-01 bis M-04, m-01 bis m-05 behoben. Re-Pin der Fixture-Digests über `python3 scripts/rebaseline.py --steps digests --reason ...` (Log-Eintrag); Commit 2eea6b77.

### Task 9: Push und PR

**Agent:** git
**Files:**
- Modify: — (nur Git)
**Interfaces:** —. **Produces:** PR-S3. **Consumes:** alle Commits.
**Depends on:** task-8
**Parallel with:** —
**Conflicts with:** —
**Phase:** P3
**PR:** PR-S3
**Review-Findings:** —
**Verification:** `gh pr checks` → alle Pflichtprüfungen grün

- [x] Step 1: Branch aktualisieren, pushen, PR mit Byte-Zuwachs und Issue-Nummer aus Task 1 öffnen; kein Merge ohne Freigabe
  **Beleg (Task 9):** verified: git push origin feat/intent-routing-manifest → d22abfc5; gh pr checks 1892 → test (3.9, 1), test (3.12, 1-3), subprocess-shard (3.9, 1-3), subprocess-shard (3.12, 1-3), scenarios (1-4), validate, validate-gate, changes (2x), issue-hygiene, orchestration-gate, Repowise review grün (refresh-durations skipping); PR #1892 aktualisiert (Stage-3-Abschnitt, Issue #1893, Byte-Zuwachs 0), kein Merge.

## Review Focus

1. **Skill mit `enabled` ohne `approved`:** Der Wrapper entsteht, eine Routing-Zeile nicht. Die WARNING muss beides erklären.
2. **Plugin im Projekt-Overlay:** gilt als Plugin, also Schutzliste mit Abbruch, nicht mit WARNING.
3. **Dedupe:** Ein Trigger, der nur durch Groß- und Kleinschreibung abweicht, darf nicht doppelt erscheinen.
4. **`name_only`-Rolle mit Beitrag:** bleibt ohne Trigger; kein Umschalten auf `keyword`.
5. **Fehlertext aus Fragmenten:** nur über `_shown` ausgeben, damit Steuerzeichen nicht in die Konsole gelangen.

## Live-Verifikation

- Task notiert nach dem Lauf `verified: <befehl> → <ergebnis>`; „grün angenommen" ist kein Beleg.
- Probe-Projekt mit einer Projektrolle, aktivem `playwright` und `home-organization`: Sync, danach Zeilen im Orchestrator von Claude, Opencode und Gemini ansehen.

## Self-Review

- Zehn Pflichtfelder je Task, `Files:` vor `Interfaces:`; Task 2 und 4 sowie 5 und 6 haben keine gemeinsame Datei.
- AC-16 bis AC-21 haben je genau einen Haupttask (Tabelle in der Übersicht).
- Nicht geprüft: Inhalt der externen Skill-Repos; ob weitere Validatoren den Schlüssel `routing` in Register oder Katalog ablehnen (erster roter Lauf von Task 5 zeigt es).
