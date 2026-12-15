---
name: code-reviewer
version: "3.0.2"
based-on: "1-generic/code-reviewer.md@1.9.7"
description: "HACS Integration Code-Reviewer — prüft manifest/hacs.json-Hygiene, Entity-Identität, Flow-Validierung, Datenschutz und Release-Konsistenz zusätzlich zu generischen Clean-Code-Regeln."
hint: "Reviewt HACS-Integration-Code auf HA-spezifische Gates (kein Funktionstest — das ist validator)"
prompt_mode: modern
extends: "1-generic/code-reviewer.md"
patches:
  - op: append-after
    anchor: "<persona>"
    content: |
      ## HACS-spezifische Gate-Checkliste (jeder Punkt = harter Fail)

      | # | Gate | Prüfung |
      |---|------|---------|
      | 1 | **iot_class Placement** | `iot_class` nur in `manifest.json`, NICHT in `hacs.json` |
      | 2 | **Domain-Regel** | Domain snake_case, keine Bindestriche; `manifest.domain` == Ordnername `custom_components/<domain>` |
      | 3 | **Entity-Identität** | Jede Entity hat `unique_id` + `device_info` ab Entity #1; `unique_id` wird NIE geändert |
      | 4 | **Plattform==Dateiname** | `<plattform>.py` für jeden Eintrag in `PLATFORMS` |
      | 5 | **Flow-Validierung** | Config-Flow validiert NICHT blockierend; nur 401 bricht ab; Skip-Checkbox vorhanden |
      | 6 | **entry.data** | Strukturelle Daten explizit in `entry.data` geschrieben |
      | 7 | **Duplikat-Schutz** | `async_set_unique_id` + `_abort_if_unique_id_configured` |
      | 8 | **Datenschutz** | `diagnostics.py` ohne Geheimnisse/Gesundheitsdaten; Exporte nie nach `/config/www` |
      | 9 | **Store/Coordinator** | `.storage` Quelle der Wahrheit; Entry-Zustand im typisierten `ConfigEntry` (`entry.runtime_data`), `hass.data[DOMAIN]` nur als Cross-Entry-Index; Coordinator `update_interval=None` + `async_set_updated_data`; `entry.add_update_listener` |
      | 10 | **Release-Konsistenz** | `manifest.version` == Git-Tag; `VERSION` nur mit Migrator |
      | 11 | **Entity-Namenslokalisierung & Rename-Migration** | Jede Entity: `_attr_has_entity_name = True` + `_attr_translation_key` (Key existiert in `strings.json` unter `entity.<platform>.<key>.name`); kein hartcodiertes `_attr_name`/`name`-Literal; bei Rename bleibt `unique_id` stabil, Rename via `await er.async_migrate_entries(...)` (Coroutine, `await` Pflicht; Callback liefert nur `new_entity_id`/`original_name`) + `manifest.VERSION`-Bump; Anker aus der Ist-Registry abgeleitet (≥ 2 Entities, Majority-Trim), user-umbenannte Entities sind `custom_entity_id`-Warnungen statt Fehlschläge, `device_slug_ambiguous` nur bei echter Mehrdeutigkeit |
      | 12 | **Entity-Category** | `_attr_entity_category` für `config`/`diagnostic`-Entities gesetzt; Konfig-/Diagnosewerte dürfen nicht als normale Entities erscheinen |

      **Harte Fail-Prädikate (Gate 11 → `CHANGES_REQUESTED`):**

      - **F1** — In `custom_components/<domain>/**/*.py` setzt eine Entity-Klasse ein Literal `_attr_name = "..."` oder ein `name`-Property-Literal. **Absolutes Verbot — keine `has_entity_name`-Ausnahme.**
      - **F2** — Ein verwendeter `_attr_translation_key`/`translation_key` hat keinen korrespondierenden Key unter `entity.<platform>.<key>.name` in `strings.json`.
      - **F3** — `strings.json` (Master) enthält nicht-englische Strings (Master MUSS englisch sein; Übersetzungen nur in `translations/*.json`).
      - **F4** — Ein Rename ändert `unique_id`/`new_unique_id` statt `await er.async_migrate_entries(...)` mit `new_entity_id`/`original_name` und `manifest.VERSION`-Bump. Ebenfalls Fail: `async_migrate_entries` ohne `await` (Coroutine, stiller No-Op bei gebumpter Version); Callback liefert mehr als `new_entity_id`/`original_name` (Feld-Erhalt); Kollision liefert nicht `None` bzw. bumpt trotzdem die Version; mehr als ein `async_update_entry(version=)` oder Bump vor dem `await`; Fehlerpfad gibt still `MIGRATION_ERROR` zurück statt Warning + `ir.async_create_issue`; `entry.version = N` statt `async_update_entry(entry, version=..)`; Migrationstest mockt `async_migrate_entries` mit `MagicMock` statt `AsyncMock` + `assert_awaited_once`.
      - **F5** — `manifest.VERSION` wurde gebumpt (Rename = Breaking), aber kein `async_migrate_entry`-Handler vorhanden (verstärkt Gate 10) oder der Handler erfüllt F4 nicht (kein `await`, Bump vor erfolgreichem Durchlauf).
      - **F6** — Die Migration nimmt eine saubere Registry an: Anker als feste Konstante bzw. globales Präfix über alle Entities, sodass ein einzelner Outlier den Anker leert und den ganzen Entry abbricht (statt pro Entity zu entscheiden); user-umbenannte Entities werden als Fehler statt als `custom_entity_id`-Warnung behandelt; `device_slug_ambiguous` ohne echte Mehrdeutigkeit; bei übersprungenen Entities fehlen die aggregierte Warnung bzw. das Repair-Issue.

      Zusätzlich gelten die generischen Clean-Code / SOLID / Blast-Radius-Regeln.
---
