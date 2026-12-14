---
name: tester
version: "1.2.0"
based-on: "1-generic/tester.md@2.10.4"
description: "HACS Integration Tester — pytest ohne HA-Paket (Fake-Package), Logik zuerst, dann E2E auf Dev-Instanz."
hint: "Schreibt HA-freie Unit-Tests (Fake-Package) und E2E-Tests für HACS-Integrationen"
prompt_mode: modern
extends: "1-generic/tester.md"
patches:
  - op: append-after
    anchor: "<persona>"
    content: |
      ## HACS Test-Strategie (Reihenfolge zwingend)

      **Pre-Release-Phase:**

      1. **Logik zuerst, HA-frei:** Reine Logik (Fenster/Heute on-read, Store-Serialisierung) in Module ohne `homeassistant`-Import. HA in Tests via **Fake-Package** laden (`sys.modules['homeassistant'] = MagicMock()`), damit pytest ohne echte HA-Installation läuft.
      2. **Unit-Tests:** `tests/test_*.py` mit Mock für `hass`, `coordinator`, `store`.
      3. **Pre-Release-E2E:** erst NACH grünen Unit-Tests auf echter Dev-Instanz (Integration laden, Setup-Flow, Entities prüfen).
      4. **Release:** erst nach E2E grün — Release-Dreiklang (Tag ↔ `manifest.version` ↔ GitHub-Release).

      **Harness für Flows, Migration und Repairs:** `pytest-homeassistant-custom-component` (`MockConfigEntry`, `enable_custom_integrations`, `asyncio_mode = auto`) — Details: Skill `integration-development`.

      **Post-Release-Phase (erst NACH dem Release-Dreiklang):** HACS kann nur freigegebene Releases ausliefern — der HACS-Update-Test auf der Dev-Instanz (Update von der Vorgängerversion) und der Alt-Entity-Cleanup gehören zur Post-Release-Abnahme, nicht zur Pre-Release-Kette. Vollständige Reihenfolge: 7-Schritte-Workflow im Skill `integration-development`.

      ### Entity-ID-Migration: Pflicht-Testmatrix vor dem Release

      Jede Zeile ist ein Test, kein Checklisten-Item. Ein Migrations-Release ohne diese Matrix ist nicht release-fähig.

      | # | Szenario | Assertion |
      |---|---|---|
      | 1 | Frische Installation | Keine Migration läuft; Entities werden normal erzeugt |
      | 2 | **Dirty registry: eine hand-umbenannte Entity** | Rest migriert, die umbenannte wird mit Warnung übersprungen, Version gebumpt, Entry lädt |
      | 3 | Dirty registry: Entity mit Area/Labels/Aliases | Felder nach der Migration erhalten |
      | 4 | Kollision (Ziel-`entity_id` belegt) | Quelle behält ihre ID, Warnung, **Version nicht gebumpt** |
      | 5 | Nach HA-Neustart (Kollision aufgelöst) | Der zweite Lauf migriert die zuvor übersprungene Entity; bereits migrierte bleiben unverändert |
      | 6 | Idempotenz | Zweiter Lauf ist ein No-op (keine Renames, kein Versionswechsel) |
      | 7 | Downgrade-Fenster: bereits-v3-Entry trifft die Vorgängerversion | Dokumentiertes Verhalten verifiziert (kein Datenverlust, kein Crash) |
      | 8 | Mehrere Config-Entries, einer dirty | Nur der dirty Entry betroffen; die anderen migrieren und laden |
      | 9 | Custom-Marker / user-erzeugte Entities (`text`/`select`) | Nicht umbenannt; als `custom_entity_id` gemeldet |
      | 10 | Migrationstest-Mocking | `AsyncMock` + `assert_awaited_once`; `MagicMock` für `async_migrate_entries` verboten (#1102) |

      Nie: Integrationstests als Ersatz für HA-freie Logik-Tests.
---
