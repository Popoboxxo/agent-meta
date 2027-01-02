---
pipeline_stages:
  implement: 1
status: APPROVED
date: 2027-01-01
spec-id: SPEC-intent-routing-manifest
klasse: XL
---
# Intent-Routing Etappe 2 (Manifest) Implementation Plan

> Status: APPROVED
> Freigabe: 2027-01-01 durch den Nutzer, übermittelt von der zuweisenden Session. Implementierung und Merge je Etappe bleiben eigene Freigabe. Übersicht, Reihenfolge, offene Entscheidungen (OE-n): `docs/plans/2027-01-01-intent-routing-stages-2-9-overview-plan.md`.

**Goal:** Trigger, Beispiele, Abgrenzungen, Vorrang und Intents aller Framework-Rollen stehen in einer Datei. `not_for` ist nutzbar. Die gerenderten Agenten- und Baseline-Dateien bleiben byteidentisch (AC-13); geänderte Kopien der geänderten Konventionsregel sind die dokumentierte Ausnahme (Task 3, Step 7).

**Architecture:** Ein Blattmodul `scripts/lib/routing_source.py` lädt das Manifest und mischt seine Felder in `roles.<r>.routing`. Alle Leser nehmen dieses Ergebnis oder das `RoutingModel`. Der Resolver prüft zusätzlich `not_for`.

**Tech Stack:** Python 3.9, Stdlib + PyYAML, pytest.

**Spec:** `docs/specs/2026-12-31-intent-routing-manifest-spec.md` (Status APPROVED; DECISION 1 und 3, IC-2 bis IC-8, IC-10, Migration, Stufe 2)

## Kopf der Etappe

| Punkt | Wert |
|---|---|
| Ziel | eine Quelle für Zuständigkeiten, `not_for` verfügbar, `config/routing/intents.yaml` entfernt |
| Hängt ab von | 1b (gemergt); Routen-Korrektur (Branch `feat/intent-routes-correction`) muss vorher gemergt sein, sonst zwei Umzüge derselben Zeilen |
| PR #1885 | gemergt (324842ac); nur Task 7 (Admin) fasst dieselbe Datei an |
| Issues | keins blockiert; #1875 und #1876 vorab (Übersicht) |
| AC | 1 und 3 für `not_for`, 13, 14, 15 (Zeile `size_class`), 24, 28 (Warnung), 33, 61 für `delegate_to: pipeline:<name>` |
| Budget (IC-10) | 0 Bytes; gerenderte Agenten- und Baseline-Dateien byteidentisch, Ausnahme: die Kopien der geänderten Konventionsregel (Task 3, Step 7) |
| Risiko | mittel: viele Leser und Testdateien; die Ausgabe ist aber vollständig per Hash-Vergleich prüfbar |
| Aufwand | XL, rund 45 Dateien, etwa 14 bis 18 Agentenläufe (8 Umsetzung, 8 Review, Rest Nacharbeit) |
| Rückweg | Git-Revert des PR. Wer danach schon `routing-overrides.roles.<r>.not_for` nutzt, muss den Schlüssel entfernen |

## Global Constraints

- **Routing:** Alle Implementierungs-/Review-/Commit-Loops laufen über den `orchestrator`; der Main Chat reicht nur den Brief ein und dispatcht keine Worker direkt.
- Python 3.9, nur Stdlib + PyYAML, kein Vergleich mit einem Providernamen, kein Importzyklus auf Modulebene (`tests/test_import_acyclicity.py`).
- Kein `not_for`-Inhalt in dieser Etappe (OE-2). Kein Text in `agents/1-generic/orchestrator.md` ändert sich.
- `tests/fixtures/ac01-baseline/hashes.json` und `tests/fixtures/topology-golden/` bleiben unverändert, mit einer Ausnahme: `schema-property-paths.json`, falls der neue Schema-Schlüssel dort erscheint.
- `scripts/lib/runtime_gate.py` und `scripts/lib/active_set.py` lesen weiter nur `config/role-defaults.yaml`. Beide Dateien bleiben unverändert.
- Erzeugte Dateien nur per `python3 scripts/sync.py`. Tests gezielt, volle Suite nur in der CI.
- Testaufruf immer: `python3 -m pytest -p no:homeassistant <Dateien>`.
- Meldungsformat: `"<code>: <quelle>: <pfad>: <text>"`.

## File Structure

| Datei | Zweck | Task |
|---|---|---|
| Create `scripts/lib/routing_source.py` | Lader, Feldliste, Mischung, Ortsprüfung (Blattmodul, unter 200 Zeilen) | 1, 3 |
| Create `config/routing/manifest.yaml` | `schema`, `intents`, `roles` | 3 |
| Create `tests/test_routing_source.py` | Lader und Ortsprüfung | 1, 3 |
| Create `docs/adr/0027-intent-routing-manifest.md` | Ortsentscheidung | 8 |
| Delete `config/routing/intents.yaml` | geht im Manifest auf | 3 |
| Modify `scripts/lib/{delegation_table,hermes_plugin,routing_manifest,agents,intent_routing,config,model_resolution,sync_pipeline}.py`, `scripts/lib/consistency/active_set_refs.py`, `scripts/hermes_export.py`, `scripts/gen_role_routing_eval_catalog.py`, `scripts/admin-server.py` | Leser und Prüfung | 2–7 |
| Modify `config/role-defaults.yaml`, `config/project-config.schema.json` | Umzug, neuer Override-Schlüssel | 3, 4 |
| Modify `rules/2-platform/agent-meta-conventions.md`, `docs/api/admin-ui-reference.md`, `docs/guides/framework-reference.md`, `docs/INDEX.md`, `CHANGELOG.md` | Doku | 3, 8 |

**Echte Fundstellen (`origin/main` @ 5d34fc0c, gelesen):** `INTENTS_FILE` in `scripts/lib/routing_manifest.py:44`; `_has_routing_patterns` und `_derive_addressability` in `scripts/lib/delegation_table.py:81` und `:88`; `get_routing_rules` `:307`; `render_routing_lines` in `scripts/lib/agents.py:463`; `render_routing_detail` in `scripts/lib/intent_routing.py:173`; `_role_size_class` in `scripts/lib/model_resolution.py:1260`; `build_hermes_routes` in `scripts/lib/hermes_plugin.py`; `check_keyword_overlap` in `scripts/lib/consistency/active_set_refs.py:473`; `pipeline_users` in `scripts/admin-server.py:4474`.

**Abweichung zur Spec-Dateiliste:** `role_config.py` liest `routing_patterns` nicht; die Datei bleibt unverändert. `hermes_export.py` liegt unter `scripts/`, nicht unter `scripts/lib/`. Die zwölf Szenario-Asserts (`tests/scenarios/asserts/76-*` bis `86-*`, `118-*`) rufen nur `get_routing_rules(root, {}, {})` auf und lesen `routing_patterns` nicht; sie laufen ohne Änderung, solange der Aufruf ohne Modell das Manifest liest.

## Interfaces

**Konsumiert:** `RoutingModel`, `resolve_routing_model`, `validate_routing_entry`, `routing_write_errors` (`scripts/lib/routing_manifest.py`); `match_triggers`, `text_problem` (`scripts/lib/routing_text.py`); `load_roles_config` (`scripts/lib/role_config.py`).

**Produziert:**

```python
# scripts/lib/routing_source.py  (importiert nur .io und .role_config)
MANIFEST_FILE = "config/routing/manifest.yaml"
SCHEMA_VERSION = 1
MANIFEST_FIELDS = ("triggers", "examples", "not_for", "priority", "intents")
def load_routing_manifest(agent_meta_root: Path) -> dict: ...            # SyncError bei Fehler
def load_routed_roles(agent_meta_root: Path) -> dict[str, dict]: ...     # Felder unter ["routing"]
def manifest_location_findings(
    roles: Mapping[str, Any], manifest: Mapping[str, Any]) -> list[tuple[str, str, str]]: ...

# scripts/lib/routing_manifest.py  (re-exportiert load_routing_manifest, Name laut Spec)
def framework_routing_model(agent_meta_root: Path) -> RoutingModel: ...  # alle Rollen aktiv
def find_not_for_cycles(entries: Mapping[str, Sequence[Mapping]]) -> list[tuple[str, ...]]: ...

# scripts/lib/intent_routing.py
def routing_budget_warning(block: str) -> str | None: ...

# scripts/admin-server.py
def delegate_users(roles: Any, prefix: str, pipeline: str) -> list[str]: ...
```

**Datenform ab hier:** Alle Felder eines Eintrags liegen unter `model.roles[<rolle>]["routing"]`. `routing_patterns` gibt es nur noch als Altform in `project-roles` (Etappe 3 liest sie). `RoutingModel` behält die Felder `warnings` und `detail_file` aus Etappe 1a (OE-1).

## Parallelisierungs-Matrix

```mermaid
flowchart TD
  W1["Welle 1: Task 1"] --> W2["Welle 2: Task 2"] --> W3["Welle 3: Task 3"]
  W3 --> W4["Welle 4: Task 4"]
  W4 --> W5["Welle 5: Task 5 und 6"] --> W6["Welle 6: Task 7"] --> W7["Welle 7: Task 8"] --> W8["Welle 8: Task 9"]
```

| Welle | Tasks | parallel_with | conflicts_with | Batch-Größe |
|---|---|---|---|---|
| 1 | task-1 | — | — | 1 |
| 2 | task-2 | — | — | 1 |
| 3 | task-3 | — | — | 1 |
| 4 | task-4 | — | — | 1 |
| 5 | task-5, task-6 | task-5, task-6 | — | 2 |
| 6 | task-7 | — | — | 1 |
| 7 | task-8 | — | — | 1 |
| 8 | task-9 | — | — | 1 |

## Phasen- und PR-Grenzen

| Phase | PR | Tasks | Gate |
|---|---|---|---|
| P2 | PR-S2, Branch `feat/intent-routing-manifest` | task-1 bis task-9 | alle `Verification:` grün beobachtet; `git diff --stat origin/main -- tests/fixtures/ac01-baseline` leer; offene Befunde: keine |

## Task-Übersicht

| # | Task | Agent | Phase | Depends on | Parallel with | Conflicts with | Commit |
|---|---|---|---|---|---|---|---|
| 1 | Lader und Mischung | senior-developer | P2 | — | — | — | `feat: add routing manifest loader` |
| 2 | Leser umstellen | senior-developer | P2 | task-1 | — | — | `refactor: read routing fields from one place` |
| 3 | Daten umziehen | developer | P2 | task-2 | — | — | `feat: move routing data into manifest` |
| 4 | `not_for` | senior-developer | P2 | task-3 | — | — | `feat: support not_for routing exclusions` |
| 5 | `routing.budget` | developer | P2 | task-4 | task-6 | — | `feat: warn about oversized routing lines` |
| 6 | Vorrang von `size_class` | developer | P2 | task-4 | task-5 | — | `fix: prefer routing-overrides size_class` |
| 7 | Löschschutz für Pipelines | developer | P2 | task-5, task-6 | — | — | `feat(admin): protect delegated pipelines` |
| 8 | Abnahme, ADR, Doku | documenter | P2 | task-7 | — | — | `docs: describe routing manifest` |
| 9 | Push und PR | git | P2 | task-8 | — | — | — |

### Task 1: Lader und Mischung

**Agent:** senior-developer
**Files:**
- Create: `scripts/lib/routing_source.py` — Lader, Feldliste, Mischung
- Create: `tests/test_routing_source.py` — Vertrag des Laders
**Interfaces:** IC-3. **Produces:** `load_routing_manifest`, `load_routed_roles`, `MANIFEST_FIELDS`. **Consumes:** `load_yaml_file`, `load_roles_config`.
**Depends on:** —
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** PR-S2
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_source.py tests/test_import_acyclicity.py` → vor Schritt 2 `ModuleNotFoundError`, danach grün
- verified: `python3 -m pytest -p no:homeassistant tests/test_routing_source.py tests/test_import_acyclicity.py` → 11 passed

- [x] Step 1: Test schreiben (rot)

```python
# tests/test_routing_source.py
import sys
from pathlib import Path

import pytest
import yaml

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))

from lib import routing_source as rs  # noqa: E402
from lib.io import SyncError  # noqa: E402


def _root(tmp_path, manifest, roles=None):
    (tmp_path / "config" / "routing").mkdir(parents=True)
    (tmp_path / "config" / "role-defaults.yaml").write_text(
        yaml.safe_dump({"roles": roles or {"a": {"routing": {"addressability": "keyword"}}}}),
        encoding="utf-8")
    if manifest is not None:
        (tmp_path / rs.MANIFEST_FILE).write_text(manifest, encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize("text,code", [
    ("roles: {}\nintents: {}\n", "routing.unsupported-schema"),
    ("schema: 2\nroles: {}\nintents: {}\n", "routing.unsupported-schema"),
    ("schema: true\nroles: {}\nintents: {}\n", "routing.unsupported-schema"),
    ("schema: 1\nroles: []\nintents: {}\n", "routing.invalid-entry"),
    ("schema: 1\nroles: {}\nintents: {fix: 3}\n", "routing.invalid-entry"),
    ("schema: [\n", "routing.missing-entry"),
])
def test_unusable_manifest_is_an_error(tmp_path, text, code):
    with pytest.raises(SyncError, match=code):
        rs.load_routing_manifest(_root(tmp_path, text))


def test_manifest_fields_land_in_the_routing_block(tmp_path):
    root = _root(tmp_path, "schema: 1\nintents: {fix: Bugfix}\n"
                           "roles:\n  a: {triggers: [X1], priority: 60}\n")
    assert rs.load_routed_roles(root)["a"]["routing"] == {
        "addressability": "keyword", "triggers": ["X1"], "priority": 60}


def test_result_is_a_copy(tmp_path):
    root = _root(tmp_path, "schema: 1\nintents: {}\nroles:\n  a: {triggers: [X1]}\n")
    rs.load_routed_roles(root)["a"]["routing"]["triggers"].append("X2")
    assert rs.load_routed_roles(root)["a"]["routing"]["triggers"] == ["X1"]
```

- [x] Step 2: Umsetzen

```python
# scripts/lib/routing_source.py
"""Loads config/routing/manifest.yaml and merges it into the role register (IC-3)."""
from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .io import SyncError, load_yaml_file
from .role_config import load_roles_config

MANIFEST_FILE = "config/routing/manifest.yaml"
SCHEMA_VERSION = 1
# These fields live in the manifest; rights and model fields stay in role-defaults.yaml.
MANIFEST_FIELDS = ("triggers", "examples", "not_for", "priority", "intents")


def _error(code: str, text: str) -> SyncError:
    return SyncError(f"{code}: framework: {MANIFEST_FILE}: {text}")


def load_routing_manifest(agent_meta_root: Path) -> dict:
    """Return the validated top level of the manifest; raises ``SyncError``."""
    try:
        data = load_yaml_file(
            Path(agent_meta_root) / MANIFEST_FILE, default=None, on_error="raise")
    except Exception as error:  # noqa: BLE001 - one code for every unreadable file
        raise _error("routing.missing-entry", str(error)) from error
    if data is None:
        raise _error("routing.missing-entry", "file is missing or empty")
    if not isinstance(data, Mapping):
        raise _error("routing.invalid-entry", "expected a mapping")
    if type(data.get("schema")) is not int or data["schema"] != SCHEMA_VERSION:
        raise _error("routing.unsupported-schema",
                     f"unsupported version {data.get('schema')!r}, supported: {SCHEMA_VERSION}")
    for key in ("intents", "roles"):
        if not isinstance(data.get(key), Mapping):
            raise _error("routing.invalid-entry", f"{key}: expected a mapping")
    if not all(isinstance(text, str) for text in data["intents"].values()):
        raise _error("routing.invalid-entry", "intents: every value must be a text")
    return dict(data)


def load_routed_roles(agent_meta_root: Path) -> dict[str, dict]:
    """Framework roles with their manifest fields merged into ``routing``."""
    entries = load_routing_manifest(agent_meta_root)["roles"]
    roles = load_roles_config(agent_meta_root).get("roles") or {}
    for role, info in roles.items():
        entry = entries.get(role)
        if isinstance(info, dict) and isinstance(entry, Mapping):
            info["routing"] = {**(info.get("routing") or {}), **entry}
    return roles
```

`load_yaml_file` liefert je Aufruf neue Daten, `load_roles_config` eine Kopie. Ein Cache ist nicht nötig: Ein Sync baut das Modell einmal.

- [x] Step 3: Solange das Manifest fehlt (bis Task 3), liest `load_routed_roles` die Altform. Dieser Zweig trägt den Kommentar `# removed with the data move` und entfällt in Task 3:

```python
    if not (Path(agent_meta_root) / MANIFEST_FILE).exists():
        roles = load_roles_config(agent_meta_root).get("roles") or {}
        for info in roles.values():
            patterns = info.get("routing_patterns") or {}
            info.setdefault("routing", {}).update({
                field: patterns[key]
                for field, key in (("triggers", "keywords"), ("examples", "examples"))
                if key in patterns})
        return roles
```

- [x] Step 4: Test grün
- [x] Step 5: commit

### Task 2: Leser umstellen

**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/delegation_table.py` — `_has_routing_patterns`, `get_routing_rules`
- Modify: `scripts/lib/routing_manifest.py` — `_flat_entry`, `_merge_entry`, `_triggers`, `_is_unreachable_keyword_role`, `_load_framework`
- Modify: `scripts/lib/hermes_plugin.py` — `build_hermes_routes`
- Modify: `scripts/hermes_export.py` — Lesen der Trigger bei Zeile 362
- Modify: `scripts/lib/consistency/active_set_refs.py` — `check_keyword_overlap`
- Modify: `scripts/gen_role_routing_eval_catalog.py` — `_patterns`, `generate_catalog`
- Modify: `scripts/admin-server.py` — `RoutingService.get_model`, `_routing_overlap_findings`, `_guard_routing_overrides_write`
- Modify: `tests/test_routing_manifest.py` — Helfer `_triggers`, Vergleiche auf `routing_patterns`
- Modify: `tests/test_routing_keyword_overlap_check.py` — Monkeypatch-Ziel
- Modify: `tests/test_routing_source.py` — statischer Lesertest
**Interfaces:** AC-13. **Produces:** Datenform `roles[r]["routing"]["triggers"]`. **Consumes:** `load_routed_roles`.
**Depends on:** task-1
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** PR-S2
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_source.py tests/test_routing_manifest.py tests/test_routing_keyword_overlap_check.py tests/test_routing_tool_definitions.py tests/test_hermes_export.py tests/test_admin_routing_api.py tests/test_role_routing_eval_catalog.py tests/test_import_acyclicity.py` → vorher scheitert `test_no_reader_of_the_old_form`, danach grün
- verified: dieselbe Acht-Datei-Liste → 465 passed

- [x] Step 1: Statischen Test schreiben (rot, nennt heute sieben Dateien)

```python
def test_no_reader_of_the_old_form():
    """AC-13: only the legacy form of project roles may still be read."""
    allowed = {"project_roles.py", "delegation_table.py", "routing_source.py"}
    hits = {path.name for path in (_ROOT / "scripts").rglob("*.py")
            if "routing_patterns" in path.read_text(encoding="utf-8")}
    assert hits <= allowed
```

- [x] Step 2: `delegation_table.py`. Der Import von `routing_source` ist auf Modulebene erlaubt, weil `routing_source` nur `io` und `role_config` importiert.

```python
def _has_routing_patterns(role_info: dict) -> bool:
    """Keyword-addressable per SPEC §3.4: non-empty triggers or examples."""
    routing = role_info.get("routing")
    routing = routing if isinstance(routing, dict) else {}
    legacy = role_info.get("routing_patterns")  # old form of project roles
    legacy = legacy if isinstance(legacy, dict) else {}
    return bool(routing.get("triggers") or routing.get("examples")
                or legacy.get("keywords") or legacy.get("examples"))
```

In `get_routing_rules`: `roles = load_routed_roles(agent_meta_root) if model is None else model.roles`, dann `keywords = routing.get("triggers")` und `_select_examples(routing.get("examples"), …)`. `name_only`-Rollen liefern auch ohne Modell keine Regel, weil sie im Framework keine Trigger tragen.

- [x] Step 3: `routing_manifest.py`. `_flat_entry(info)` wird zu `info.get("routing") or {}`. `_PATTERN_KEYS` wird zu `_DISPATCH_FIELDS = ("triggers", "examples", "not_for")`.

```python
def _merge_entry(role_info: Mapping[str, Any], entry: Mapping[str, Any]) -> dict:
    """Return a copy of ``role_info`` with the entry's fields replaced."""
    routing = {**_mapping(role_info.get("routing")), **copy.deepcopy(dict(entry))}
    merged = {**role_info, "routing": routing}
    if _derive_addressability(merged)[0] == "name_only":
        for field in _DISPATCH_FIELDS:
            routing.pop(field, None)
    return merged
```

- [x] Step 4: Die übrigen Leser lesen `routing.triggers` aus `load_routed_roles(root)`. In `admin-server.py` wird die Framework-Seite zu `base = load_routed_roles(root)[name]["routing"]`; `framework_patterns` wird `bool(base.get("triggers") or base_examples)`. `_routing_overlap_findings` tauscht künftig `lib.routing_source.load_routed_roles` aus; der Import in `check_keyword_overlap` bleibt deshalb innerhalb der Funktion. Dieser Austausch entfällt ganz in Etappe 4.
- [x] Step 5: Tests grün
- [x] Step 6: commit

### Task 3: Daten umziehen

**Agent:** developer
**Files:**
- Create: `config/routing/manifest.yaml` — Einträge aller Keyword-Rollen, 16 Intents
- Delete: `config/routing/intents.yaml` — geht im Manifest auf
- Modify: `config/role-defaults.yaml` — `routing_patterns`, `routing.priority`, `routing.intents` entfernen
- Modify: `scripts/lib/routing_source.py` — Übergangszweig entfernen, `manifest_location_findings`
- Modify: `scripts/lib/routing_manifest.py` — `_load_framework`, `check_framework`, `_load_intents`, `framework_routing_model`
- Modify: `tests/test_routing_source.py`, `tests/test_routing_manifest.py` — Ortsprüfung, Vollständigkeit, Kopie der Framework-Daten
- Modify: `tests/test_role_addressability_coverage.py`, `tests/test_new_role_checklist_doc.py`, `tests/test_placeholder_grace_and_derivation.py`, `tests/test_routing_tool_definitions.py`, `tests/test_routing_overlap.py`, `tests/test_routing_language_guard.py`, `tests/test_routing_keywords_language_neutral.py`, `tests/test_routing_examples_language.py`, `tests/test_routing_priority.py`, `tests/test_routing_lines_compact.py`, `tests/test_role_routing_eval_catalog.py`, `tests/test_knowledge_engine.py`, `tests/test_meta_doctor_role.py`, `tests/test_meta_optimizer_role.py`, `tests/test_name_only_entry_table_exclusion.py`, `tests/test_sync_end_checks.py`, `tests/test_template_integrity_checks.py`, `tests/test_hermes_export.py`, `tests/test_admin_routing_api.py` — lesen `load_routed_roles` oder kopieren das Manifest
- Modify: `tests/test_pipeline_editing.py` — Fixture `api` kopiert zusätzlich das Manifest
- Modify: `rules/2-platform/agent-meta-conventions.md` — Zeile 113 nennt das Manifest
**Interfaces:** IC-3, IC-4, DECISION 1. **Produces:** Manifest, `framework_routing_model`, `manifest_location_findings`. **Consumes:** Task 1 und 2.
**Depends on:** task-2
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** PR-S2
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_source.py tests/test_routing_manifest.py tests/test_pipeline_editing.py tests/test_ac01_render_identity.py tests/test_role_addressability_coverage.py tests/test_new_role_checklist_doc.py tests/test_active_role_call_sites.py` → vorher scheitern die neuen Tests, danach grün; `git diff --stat origin/main -- tests/fixtures/ac01-baseline` → leer
- verified: `python3 -m pytest -p no:homeassistant` mit derselben Sieben-Datei-Liste → 485 passed; `git diff --stat origin/main -- tests/fixtures/ac01-baseline` → leer; AC-14: 16 Intents, 104 Rollen, Rohdiffs nur Sprachschlüssel-Umbenennungen `Deutsch`/`English` → `de`/`en`, normiert 0 Unterschiede; Sync-Notiz: `.meta-config/generated-file-hashes.json` hat 6 Einträge geändert: 3 `conventions/SKILL.md` (geänderte Konventionsregel, dokumentierte Ausnahme zu Step 7) und 3 `admin-ui/SKILL.md` (vorbestehender Sidecar-Drift auf `main` seit `2555cdd8`); ohne sie schlägt `--check` fehl

- [x] Step 1: Tests schreiben (rot)

```python
def test_framework_manifest_is_complete_and_in_the_right_place():
    roles = load_roles_config(_ROOT)["roles"]
    assert rs.manifest_location_findings(roles, rs.load_routing_manifest(_ROOT)) == []


@pytest.mark.parametrize("info,entry,path,code", [
    ({"routing": {"addressability": "keyword", "triggers": ["X1"]}}, {"triggers": ["X1"]},
     "roles.a.routing.triggers", "routing.field-not-allowed"),
    ({"routing": {"addressability": "keyword"}, "routing_patterns": {}}, {"triggers": ["X1"]},
     "roles.a.routing_patterns", "routing.field-not-allowed"),
    ({"routing": {"addressability": "keyword"}}, {"triggers": ["X1"], "size_class": "L"},
     "roles.a.size_class", "routing.field-not-allowed"),
    ({"routing": {"addressability": "keyword"}}, None, "roles.a", "routing.missing-entry"),
    ({"routing": {}}, {"triggers": ["X1"]}, "roles.a", "routing.missing-entry"),
])
def test_field_in_the_wrong_file_is_an_error(info, entry, path, code):
    found = rs.manifest_location_findings({"a": info}, {"roles": {"a": entry} if entry else {}})
    assert [(p, c) for p, c, _text in found] == [(path, code)]


def test_manifest_entry_without_a_role_is_unknown():
    found = rs.manifest_location_findings({}, {"roles": {"ghost": {"triggers": ["X1"]}}})
    assert [c for _p, c, _t in found] == ["routing.unknown-role"]


def test_intents_moved_completely():
    assert not (_ROOT / "config" / "routing" / "intents.yaml").exists()
    assert sorted(rs.load_routing_manifest(_ROOT)["intents"]) == [
        "data", "design", "docs", "estimate", "fix", "git", "implement", "knowledge",
        "meta", "ops", "plan", "review", "security", "spec", "test", "triage"]
```

- [x] Step 2: Vergleichswert festhalten. Vor dem Umzug `{rolle: routing mit Triggern}` aus `load_routed_roles` und `resolve_abstract_tier`-Ergebnisse aller 104 Rollen sowie `_plugin_agent_allowlist(root)` und `_plugin_roles_by_addressability(root, "excluded")` nach `.tmp/routing-before.json` schreiben. Nach dem Umzug erneut lesen und vergleichen. Die Datei wird nicht committet; das Ergebnis steht im PR-Text (AC-14).
- [x] Step 3: Umzug je Rolle: `keywords` → `triggers`, `examples` unverändert, Sprachschlüssel `Deutsch`/`English` → `de`/`en`, dazu `routing.priority` und `routing.intents`. Reihenfolge der Rollen wie in `role-defaults.yaml`. Der Kopf des Manifests nennt beide Dateien und wer welche Felder besitzt.
- [x] Step 4: Ortsprüfung

```python
def manifest_location_findings(
    roles: Mapping[str, Any], manifest: Mapping[str, Any]
) -> list[tuple[str, str, str]]:
    """``(path, code, text)`` for every field or entry in the wrong file."""
    entries, findings = manifest["roles"], []
    for role in entries:
        if role not in roles:
            findings.append((f"roles.{role}", "routing.unknown-role",
                             "has no entry in config/role-defaults.yaml"))
    for role, info in roles.items():
        routing, entry = info.get("routing") or {}, entries.get(role)
        if "routing_patterns" in info:
            findings.append((f"roles.{role}.routing_patterns", "routing.field-not-allowed",
                             f"moved to {MANIFEST_FILE}"))
        findings += [(f"roles.{role}.routing.{field}", "routing.field-not-allowed",
                      f"belongs to {MANIFEST_FILE}")
                     for field in MANIFEST_FIELDS if field in routing]
        findings += [(f"roles.{role}.{field}", "routing.field-not-allowed",
                      "belongs to config/role-defaults.yaml")
                     for field in (entry if isinstance(entry, Mapping) else ())
                     if field not in MANIFEST_FIELDS]
        if "addressability" not in routing:
            findings.append((f"roles.{role}", "routing.missing-entry",
                             "addressability must be set in config/role-defaults.yaml"))
        elif routing["addressability"] == "keyword" and not isinstance(entry, Mapping):
            findings.append((f"roles.{role}", "routing.missing-entry",
                             f"a keyword role needs an entry in {MANIFEST_FILE}"))
    return findings
```

- [x] Step 5: Resolver. `_load_framework` nutzt `load_routed_roles`, `_load_intents` die `intents` des Manifests; `INTENTS_FILE` entfällt. `check_framework` meldet die Ortsbefunde als Verletzung. `_load_intents` und `_load_framework` fangen `SyncError` weiterhin ab und melden den enthaltenen Text, ohne das Präfix zu verdoppeln.

```python
def framework_routing_model(agent_meta_root: Path) -> RoutingModel:
    """Model of the framework itself: every role counts as active, no project input."""
    root = Path(agent_meta_root)
    nowhere = root / ".tmp" / "no-project"
    active = compute_active_set({}, root, nowhere, warn_sink=[])
    everyone = dataclasses.replace(active, roles=frozenset(load_roles_config(root)["roles"]))
    return resolve_routing_model(root, nowhere, {}, everyone)
```

`compute_active_set` wird in der Funktion importiert, falls sonst ein Zyklus entsteht.

- [x] Step 6: Tests und Regelzeile umstellen. `test_name_only_roles_have_no_routing_patterns` heißt künftig `test_name_only_roles_have_no_triggers`; Regel und `tests/test_new_role_checklist_doc.py` nennen denselben Namen. Tests mit eigener Kopie des Framework-Verzeichnisses brauchen jetzt auch `config/routing/manifest.yaml`: bekannt sind `tests/test_pipeline_editing.py` (Fixture `api`), `tests/test_placeholder_grace_and_derivation.py:350`, `tests/test_template_integrity_checks.py:83`, `tests/test_routing_manifest.py:556`. Weitere findet `git grep -ln "role-defaults.yaml" -- tests`.
- [x] Step 7: `python3 scripts/sync.py` im Repo ausführen; `git status --short` darf nur die Regeldatei-Kopien aus der geänderten Konventionsregel zeigen. Das ist die dokumentierte Ausnahme von AC-13: die gerenderten Agenten- und Baseline-Dateien (`tests/fixtures/ac01-baseline`) bleiben byteidentisch, nur die Kopien der geänderten Regel (`rules/2-platform/agent-meta-conventions.md`) ändern sich.
- [x] Step 8: Tests grün, commit

`tests/test_project_role_active_set.py` und `tests/test_project_role_render_matrix.py` nutzen die Altform für Projektrollen. Sie bleiben hier unverändert grün; Etappe 3 ergänzt sie.

### Task 4: `not_for`

**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/routing_manifest.py` — Feld, Ziele, Zyklus
- Modify: `scripts/lib/delegation_table.py` — Regelobjekt
- Modify: `scripts/lib/agents.py` — fünftes Feld
- Modify: `scripts/lib/intent_routing.py` — Detaildatei
- Modify: `scripts/lib/sync_pipeline.py` — eigener Code je INFO-Meldung
- Modify: `config/project-config.schema.json` — `routing-overrides.roles.<r>.not_for`
- Modify: `tests/test_routing_manifest.py`, `tests/test_routing_lines_compact.py`, `tests/test_routing_detail_file.py`, `tests/test_sync_end_checks.py` — Fälle
**Interfaces:** IC-4, IC-5, IC-6, IC-8. **Produces:** `find_not_for_cycles`, `rule["not_for"]`. **Consumes:** `match_triggers`.
**Depends on:** task-3
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** PR-S2
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_manifest.py tests/test_routing_lines_compact.py tests/test_routing_detail_file.py tests/test_sync_end_checks.py tests/test_ac01_render_identity.py` → vorher `routing.field-not-allowed` für `not_for`, danach grün
- verified: `python3 -m pytest -p no:homeassistant` mit derselben Fünf-Datei-Liste → 324 passed; `scripts/lib/routing_manifest.py` 597 Zeilen; Zusatz-Fix `a7b34a20` (`fix: keep ineffective routing overrides inert`): `tests/test_admin_routing_api.py` 74 passed, `tests/test_ui_batch_4_1593_1594.py` 80 passed, `tests/test_routing_manifest.py tests/test_routing_detail_file.py` 262 passed

- [x] Step 1: Tests schreiben (rot)

```python
NOT_FOR = [{"when": "Bug nur melden", "delegate_to": "feedback"}]


def test_not_for_override_reaches_the_rule():
    model = resolve(roles={"developer": {"not_for": NOT_FOR}})
    assert (model.violations, model.warnings) == ((), ())
    rules = get_routing_rules(_ROOT, _config(), {}, model=model)["rules"]
    assert next(r for r in rules if r["agent"] == "developer")["not_for"] == NOT_FOR


@pytest.mark.parametrize("target", ["nobody", "developer", "orchestrator", "pipeline:nope"])
def test_unknown_self_or_orchestrator_delegate_aborts(target):
    model = resolve(roles={"developer": {"not_for": [{"when": "Bug melden", "delegate_to": target}]}})
    assert _codes(model.violations) == ["routing.unknown-delegate"]


@pytest.mark.parametrize("value", [
    "x", [{}], [{"when": "x"}], [{"when": "a;b"}], [{"when": "ok", "then": "x"}],
    [{"when": "ok", "delegate_to": None}], [{"when": f"Fall {n}"} for n in range(4)]])
def test_malformed_not_for_override_is_in_grace(value):
    model = resolve(roles={"developer": {"not_for": value}})
    assert not model.violations
    assert _codes(model.warnings) == ["routing.invalid-entry"]


@pytest.mark.parametrize("chain", [
    {"developer": "tester", "tester": "developer"},
    {"developer": "tester", "tester": "feedback", "feedback": "developer"}])
def test_chain_for_the_same_case_is_a_cycle(chain):
    model = resolve(roles={role: {"not_for": [{"when": "Bug melden", "delegate_to": target}]}
                           for role, target in chain.items()})
    assert _codes(model.violations) == ["routing.not-for-cycle"]
    assert all(role in model.violations[0] for role in chain)


def test_mutual_references_for_different_cases_are_fine():
    model = resolve(roles={
        "developer": {"not_for": [{"when": "Bug nur melden", "delegate_to": "feedback"}]},
        "feedback": {"not_for": [{"when": "Fehler beheben", "delegate_to": "developer"}]}})
    assert model.violations == ()


def test_inactive_delegate_drops_only_the_target():
    config = {**_config({"developer": {"not_for": NOT_FOR}}), "roles": ["developer", "tester"]}
    infos = []
    rules = get_routing_rules(_ROOT, config, {}, model=resolve_config(config), info_sink=infos)
    rule = next(r for r in rules["rules"] if r["agent"] == "developer")
    assert rule["not_for"] == [{"when": "Bug nur melden"}]
    assert len(infos) == 1 and "feedback" in infos[0]
```

```python
# tests/test_routing_lines_compact.py
def test_not_for_is_a_fifth_field_only_when_set():
    rule = {"agent": "developer", "tier": "required", "keywords": ["Bugfix"], "examples": ["Baue X."]}
    with_cases = {**rule, "not_for": [
        {"when": "Bug nur melden", "delegate_to": "feedback"}, {"when": "Nur planen"}]}
    assert render_routing_lines([rule], [], []) == "developer|req|Bugfix|Baue X.\n"
    assert render_routing_lines([with_cases], [], []) == (
        "developer|req|Bugfix|Baue X.|not:Bug nur melden>feedback;Nur planen\n")
```

- [x] Step 2: Validator. `not_for` kommt in `_OVERRIDE_FIELDS`.

```python
def _not_for_problem(value: object) -> str | None:
    if not isinstance(value, list) or len(value) > 3:
        return f"expected a list of at most 3 cases, got {_shown(value)}"
    for case in value:
        if not isinstance(case, Mapping) or not {"when"} <= set(case) <= {"when", "delegate_to"}:
            return f"every case needs 'when' and may have 'delegate_to', got {_shown(case)}"
        problem = _bounded_text_problem(case["when"], 2, 60)
        if problem is None and "delegate_to" in case and not isinstance(case["delegate_to"], str):
            problem = f"delegate_to: expected a role or pipeline:<name>, got {_shown(case['delegate_to'])}"
        if problem:
            return problem
    return None
```

`_entry_findings` bekommt den Parameter `known_targets` und meldet je unbekanntem Ziel `("not_for", "routing.unknown-delegate", …)` mit dem ähnlichsten Namen (`difflib`). Der Aufrufer übergibt `bekannte Rollen und "pipeline:<name>" ohne die Rolle selbst und ohne "orchestrator"`. Dadurch braucht es keine Sonderfälle. Im Override gilt `routing.unknown-delegate` als Verletzung ohne Frist, `routing.invalid-entry` bleibt in der Frist.

- [x] Step 3: Zyklus, geprüft auf dem Endstand nach `apply_overrides`

```python
def find_not_for_cycles(
    entries: Mapping[str, Sequence[Mapping[str, Any]]],
) -> list[tuple[str, ...]]:
    """Role chains that hand the same case back to their start (IC-6)."""
    cycles: set[tuple[str, ...]] = set()

    def walk(role: str, case: str | None, trail: tuple[str, ...]) -> None:
        for item in entries.get(role, ()):
            target = item.get("delegate_to")
            if not target or (case is not None and
                              match_triggers(case, item["when"]) not in ("exact", "token")):
                continue
            if target == trail[0]:
                pivot = trail.index(min(trail))
                cycles.add(trail[pivot:] + trail[:pivot])
            elif target not in trail:
                walk(target, item["when"], (*trail, target))

    for role in sorted(entries):
        walk(role, None, (role,))
    return sorted(cycles)
```

- [x] Step 4: Ausgabe. In `get_routing_rules`: Ein Ziel bleibt, wenn es eine aktive Keyword-Rolle ist oder `pipeline:<name>` in den übergebenen Pipelines mit Signalen steht. Sonst entfällt nur `delegate_to`. Alle entfallenen Ziele ergeben genau eine INFO-Zeile in `info_sink`. `rule["not_for"]` fehlt ohne Fälle; damit bleibt auch das JSON-Format byteidentisch. Ist `info_sink` nicht gesetzt, entsteht keine Meldung.
- [x] Step 5: `scripts/lib/sync_pipeline.py:2948` schreibt heute alle `info_messages` mit dem Code `routing.examples-language-fallback`. Beginnt eine Meldung mit einem anderen `routing.`-Code, nimmt der Schreiber den Teil vor dem ersten `": "`. Der Test liegt neben `test_stage_drains_info_messages` in `tests/test_sync_end_checks.py:155`.
- [x] Step 6: `routing-details.md` bekommt die Zeilen `not_for`, `orchestrator_only` und `sources`. **Nur wenn** `not_for` oder eine Quelle ungleich `framework` vorliegt, sonst ist die Ausgabe nicht byteidentisch (AC-13). `orchestrator_only` erscheint nur bei `true` und gemeinsam mit einer dieser zwei Angaben. Die volle Form ohne Bedingung kommt in Etappe 3 (dort sind Änderungen an der Detaildatei erlaubt).
- [x] Step 7: Schema ergänzen; `_EFFECT_VALUES` in `tests/test_routing_manifest.py` bekommt `"not_for": [{"when": "Nur ausführen", "delegate_to": "test-executor"}]` (AC-1). Der Test `test_role_key_that_is_not_allowed_is_an_error` verliert den Fall `not_for`.
- [x] Step 8: Tests grün, commit

### Task 5: `routing.budget`

**Agent:** developer
**Files:**
- Modify: `scripts/lib/intent_routing.py` — `routing_budget_warning`
- Modify: `scripts/lib/config.py` — Aufruf nach dem Rendern je Provider
- Modify: `tests/test_context_budgets.py` — Grenzfall und Framework-Stand
**Interfaces:** IC-10, AC-28. **Produces:** `routing_budget_warning`. **Consumes:** `_INTENT_ROUTING_TOOL_DEFS`.
**Depends on:** task-4
**Parallel with:** task-6
**Conflicts with:** —
**Phase:** P2
**PR:** PR-S2
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_context_budgets.py -k routing_budget` → vorher `ImportError`, danach grün
- verified: `python3 -m pytest -p no:homeassistant tests/test_context_budgets.py -k routing_budget` → 2 passed; volle `tests/test_context_budgets.py` → 18 passed

- [x] Step 1: Test schreiben (rot)

```python
def test_routing_budget_names_the_five_longest_lines():
    from lib.intent_routing import routing_budget_warning

    lines = [f"role-{n}|req|{'x' * (130 + n)}|" for n in range(8)]
    block = "\n".join(lines + ["pipeline:p|" + "y" * 900]) + "\n"
    warning = routing_budget_warning(block)
    assert warning.startswith("routing.budget: ")
    assert [f"role-{n}" in warning for n in range(8)] == [False] * 3 + [True] * 5
    assert routing_budget_warning("role-a|req|" + "x" * 128 + "|\n") is None   # exactly 140 bytes
    assert routing_budget_warning("") is None


def test_routing_budget_framework_lines_stay_within_the_mean():
    """AC-28: in this repo an exceeded mean is a test failure."""
    from lib.agents import render_routing_lines
    from lib.delegation_table import get_routing_rules
    from lib.intent_routing import routing_budget_warning
    from lib.routing_manifest import framework_routing_model

    rules = get_routing_rules(REPO_ROOT, {}, {}, model=framework_routing_model(REPO_ROOT))["rules"]
    assert routing_budget_warning(render_routing_lines(rules, [], [])) is None
```

- [x] Step 2: Umsetzen

```python
ROUTING_LINE_MEAN_BYTES = 140


def routing_budget_warning(block: str) -> str | None:
    """``routing.budget`` when the mean role line exceeds the limit (IC-10)."""
    sizes = {line.split("|", 1)[0]: len(line.encode("utf-8"))
             for line in block.splitlines()
             if "|" in line and not line.startswith("pipeline:")}
    if not sizes or sum(sizes.values()) <= ROUTING_LINE_MEAN_BYTES * len(sizes):
        return None
    longest = sorted(sizes, key=lambda role: (-sizes[role], role))[:5]
    return (f"routing.budget: mean routing line is {sum(sizes.values()) // len(sizes)} bytes "
            f"(limit {ROUTING_LINE_MEAN_BYTES}); longest: "
            + ", ".join(f"{role} ({sizes[role]})" for role in longest))
```

- [x] Step 3: In `build_variables` je Provider mit Kompaktformat aufrufen, Meldungen als Menge sammeln, an `unmapped` anhängen. Nichts wird gekürzt. Bei `format: json` erfolgt keine Prüfung, weil es dort keine Zeilen gibt.
- [x] Step 4: Tests grün, commit

### Task 6: Vorrang von `size_class`

**Agent:** developer
**Files:**
- Modify: `scripts/lib/model_resolution.py` — `_role_size_class`
- Modify: `scripts/lib/routing_manifest.py` — `check_deprecated_keys`
- Modify: `tests/test_routing_manifest.py` — Wirkung und Warnung
**Interfaces:** Migration Zeile `routing.roles.<r>.size_class`, AC-15. **Produces:** Vorrang `routing-overrides` vor `routing`. **Consumes:** —
**Depends on:** task-4
**Parallel with:** task-5
**Conflicts with:** —
**Phase:** P2
**PR:** PR-S2
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_manifest.py -k size_class` → vorher gewinnt `routing`, danach grün
- verified: `python3 -m pytest -p no:homeassistant tests/test_routing_manifest.py -k size_class` → 11 passed; volle `tests/test_routing_manifest.py` → 253 passed; `scripts/lib/routing_manifest.py` 596 Zeilen nach dem Helfer-Umzug

- [x] Step 1: Test schreiben (rot)

```python
def test_size_class_override_beats_the_legacy_section():
    both = {"model_range": MODEL_RANGE_DEFAULT,
            "routing": {"roles": {"git": {"size_class": "S"}}},
            "routing-overrides": {"roles": {"git": {"size_class": "XL"}}}}
    legacy = {key: both[key] for key in ("model_range", "routing")}
    assert _model_range_bracket("git", both, _ROOT) == ("powerful", "max")
    assert _model_range_bracket("git", legacy, _ROOT) == ("nano", "balanced")
    warnings = resolve_config({**_config(), "routing": legacy["routing"]}).warnings
    assert _codes(warnings) == ["config.deprecated-key"]
    assert "routing-overrides.roles.git.size_class" in warnings[0]
```

- [x] Step 2: Reihenfolge der Schleife auf `("routing-overrides", "routing") if entry else ("routing",)` ändern. `check_deprecated_keys` warnt je Rolle mit `size_class` unter dem obersten Schlüssel `routing`. Der Code ist `config.deprecated-key`, damit ein Altwert nie ein Routing-Speichern abweist (gleiche Regel wie bei `admin-ui.auto-sync-on-save`).
- [x] Step 3: Tests grün, commit

Dateihinweis: `routing_manifest.py` gehört in dieser Welle nur Task 6, `config.py` und `intent_routing.py` nur Task 5.

### Task 7: Löschschutz für Pipelines

**Agent:** developer
**Files:**
- Modify: `scripts/admin-server.py` — `delegate_users`, `pipeline_users`, `_project_save_errors`
- Modify: `tests/test_pipeline_editing.py` — zwei Fälle
**Interfaces:** AC-61, IC-16. **Produces:** `delegate_users`. **Consumes:** `load_routing_manifest`, `_assert_unused`.
**Depends on:** task-5, task-6
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** PR-S2
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_pipeline_editing.py -k delegate` → vorher HTTP 200, danach HTTP 409 mit Nutzerpfad
- verified: `python3 -m pytest -p no:homeassistant tests/test_pipeline_editing.py -k delegate` → 2 passed (rot vorher: HTTP 200); volle `tests/test_pipeline_editing.py` → 197 passed

- [x] Step 1: Tests schreiben (rot), mit den vorhandenen Helfern der Klasse `Api`

```python
def test_delegate_users_names_every_entry():
    roles = {"planner": {"not_for": [{"when": "Bug beheben", "delegate_to": "pipeline:bugfix"}]},
             "broken": {"not_for": "x"}, "other": None}
    assert admin_server.delegate_users(roles, "routing-overrides.roles", "bugfix") == [
        "routing-overrides.roles.planner.not_for"]
    assert admin_server.delegate_users(None, "x", "bugfix") == []


def test_delegated_custom_pipeline_cannot_be_removed(api: Api):
    """Project: removing a custom pipeline that not_for points at answers 409."""
    api.write_project(yaml.safe_dump({
        "project": {"name": "demo"},
        "quality-pipelines": {"custom-pipelines": {"mine": {"stages": [STAGE]}}},
        "routing-overrides": {"roles": {"planner": {"not_for": [
            {"when": "Eigener Ablauf", "delegate_to": "pipeline:mine"}]}}}}, sort_keys=False))
    before = api.snapshot()
    status, reply = api.save_section({})
    assert status == 409
    assert reply["used_by"] == ["routing-overrides.roles.planner.not_for"]
    assert api.snapshot() == before
```

- [x] Step 2: Umsetzen

```python
def delegate_users(roles: Any, prefix: str, pipeline: str) -> list[str]:
    """Routing entries whose ``not_for`` hands over to ``pipeline``."""
    target = f"pipeline:{pipeline}"
    users = []
    for role, entry in _as_dict(roles).items():
        cases = _as_dict(entry).get("not_for")
        if isinstance(cases, list) and any(
                isinstance(case, dict) and case.get("delegate_to") == target for case in cases):
            users.append(f"{prefix}.{role}.not_for")
    return users
```

`pipeline_users` ergänzt die Treffer aus `routing-overrides.roles` des Projekts und aus `roles` des Manifests. `_project_save_errors` ergänzt sie beim Wegfall eigener oder abgeschalteter Pipelines. Das Manifest wird über `load_routing_manifest(root)` gelesen; ein unlesbares Manifest ergibt HTTP 400 mit dem Text des Fehlers.

- [x] Step 3: Tests grün, commit

### Task 8: Abnahme, ADR, Doku

**Agent:** documenter
**Files:**
- Create: `docs/adr/0027-intent-routing-manifest.md` — Entscheidung DECISION 1 mit Alternativen
- Modify: `docs/INDEX.md` — Zeile für den ADR
- Modify: `docs/api/admin-ui-reference.md` — Zeile 149 nennt das Manifest statt `intents.yaml`
- Modify: `docs/guides/framework-reference.md` — Zeile 374 und Abschnitt 7: Feldorte
- Modify: `CHANGELOG.md` — Eintrag unter Unreleased
- Modify: `docs/plans/2027-01-01-intent-routing-stage-2-plan.md` — Checkboxen und Belege
**Interfaces:** AC-13, AC-14. **Produces:** Doku. **Consumes:** Ergebnisse aus Task 3.
**Depends on:** task-7
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** PR-S2
**Review-Findings:** —
**Verification:** `python3 scripts/consistency-check.py` → 0 ERROR; `python3 scripts/sync.py --validate` → Exit 0; `python3 scripts/sync.py --check` → Exit 0 direkt nach einem Sync
- verified: `python3 scripts/consistency-check.py` → Exit 0, 0 ERROR (44 Warnungen); `python3 scripts/sync.py --validate` → Exit 0 (4 Warnungen); `python3 scripts/sync.py --check` → Exit 0 (0 action(s), 506 unchanged, 67 skipped, 10 Warnungen); Probe-Projekt `.tmp/probe-stage2`: `sync.py --config … --init` → Exit 0 (206 action(s), 1 unchanged, 36 skipped), `sync.py --config … --check` → Exit 0 (0 action(s), 185 unchanged, 42 skipped)
- Review-Fix-Runde: B1, B2, M1–M3 und kleinere Punkte behoben; `scripts/lib/routing_manifest.py` hat 595 Zeilen (Grenze 600). Review-Ergebnis: erste Review CHANGES_REQUESTED (2 blocking, 3 major), Fix-Commit `e2b252de`, zweite Review APPROVED_WITH_RECOMMENDATIONS, Validator-Nachprüfung PASS.

- [x] Step 1: Nächste freie ADR-Nummer prüfen (`ls docs/adr`; 0015 ist laut Complexity-Spec reserviert, 0026 war am 2027-01-01 die höchste)
- [x] Step 2: ADR, Index, Referenz, Anleitung, CHANGELOG schreiben. Der CHANGELOG nennt: neuer Ort der Felder, `not_for` in `routing-overrides`, `routing.budget`, `routing.roles.<r>.size_class` veraltet.
- [x] Step 3: Die drei Befehle ausführen, Ergebnis in diesen Plan notieren
- [x] Step 4: commit

### Task 9: Push und PR

**Agent:** git
**Files:**
- Modify: — (nur Git)
**Interfaces:** —. **Produces:** PR-S2. **Consumes:** alle Commits.
**Depends on:** task-8
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** PR-S2
**Review-Findings:** —
**Verification:** `gh pr checks` → alle Pflichtprüfungen grün
- verified: Branch `feat/intent-routing-manifest` gepusht (`origin/main` unverändert 80333e62, kein Rebase); PR #1892 https://github.com/Popoboxxo/agent-meta/pull/1892 geöffnet; `python3 scripts/sync.py --check` → Exit 0; `gh pr checks` zum Erstellungszeitpunkt pending.

- [x] Step 1: Branch `feat/intent-routing-manifest` auf aktuellen `origin/main` bringen
- [x] Step 2: PR mit Vergleichsergebnis aus Task 3 Schritt 2 öffnen; kein Merge ohne Freigabe

## Review Focus

1. **Stiller Verlust beim Umzug:** Eine Rolle ohne übertragene Beispiele fiele im Text kaum auf. Abgesichert durch Vergleich aller 104 Rollen (Task 3) und den Hash-Test.
2. **Import auf Modulebene:** `delegation_table` darf nie `routing_manifest` importieren, nur `routing_source`.
3. **Zyklus mit Selbstbezug in der Mitte der Kette:** A → B → C → B darf keine Endlosschleife ergeben; `target not in trail` fängt es. Der Zyklus wird von B aus gemeldet.
4. **`routing-details.md` byteidentisch:** neue Zeilen nur unter der Bedingung aus Task 4.
5. **Zu großes Modul:** `routing_manifest.py` hat 557 Zeilen und darf 600 nicht überschreiten. Reicht das nicht, wandert `find_not_for_cycles` nach `routing_text.py`.

## Live-Verifikation

- Task notiert nach dem Lauf `verified: <befehl> → <ergebnis>`; „grün angenommen" ist kein Beleg.
- Nach Task 3: Sync in diesem Repo und in einem Probe-Projekt; `sync.py --check` endet mit Exit 0.

## Self-Review

- Jeder Task nennt genau eine Rolle, zehn Pflichtfelder, `Files:` vor `Interfaces:`.
- Task 5 und 6 haben keine gemeinsame Datei.
- AC-13, 14, 15, 24, 28, 61 haben je genau einen Haupttask (Tabelle in der Übersicht).
- Nicht geprüft: ob Tests außerhalb der Liste die alte Form lesen; die CI zeigt es.
