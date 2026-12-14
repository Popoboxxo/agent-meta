# HACS Integration Development

Verbindlicher Ablauf für die Entwicklung von Home-Assistant-Custom-Components, die über
**HACS** (Home Assistant Community Store) distribuiert werden. Der `hacs-developer` trägt
die kompakten Always-on-Anker; dieser Skill ist die vollständige Referenz (Workflow,
eiserne Regeln mit Begründung/Fehlerklasse, Meta-Datei-Skelett, Test-Trick, Debugging).

## Live-Referenzen dieses Projekts

| Bezug | Wert |
|---|---|
| Integrations-Repo (dieses Projekt) | `{{platform.hacs.integration_repo_url}}` |
| Referenz-Repo (z.B. home-assistant/core) | `{{platform.hacs.reference_repo_url}}` |
| Projekt-Skills (Entwicklung + Review-Gegenstück) | `{{platform.hacs.project_skills}}` |
| Dev-Instanz (Home Assistant) | `{{platform.hacs.dev_instance_url}}` |
| Components-Pfad im Integrations-Repo | `{{platform.hacs.custom_components_path}}` |

**Wenn die Werte oben leer sind oder noch unaufgelöste `platform.hacs.*`-Platzhalter
enthalten:** die Werte fehlen bzw. sind in `.claude/platform-config.yaml` des Projekts
nicht gesetzt (sync.py warnt dazu in `sync.log`). Fallback: Repo-URLs via `git remote -v`
prüfen, Dev-Instanz und Skills beim User erfragen — und die Werte in
`.claude/platform-config.yaml` nachtragen, damit der nächste Sync sie einarbeitet.

## 7-Schritte-Workflow (Reihenfolge zwingend)

1. **Ist-Analyse live per API** — Recherche gegen die Live-Referenzen (Integrations-Repo,
   Referenz-Repo, Projekt-Skills), inkl. Live-Abfrage der Dev-Instanz. Nie aus
   Erinnerung antizipieren: bestehende Entities, Versionen und Entity-Generationen
   zuerst am echten System prüfen.
2. **Konzept** — Name/Domain nach der Domain-Regel (snake_case, **keine Bindestriche**;
   `iot_class` gehört nur ins `manifest.json`, nie ins `hacs.json`), Entity-Schema
   (`unique_id` + `device_info` ab Entity #1), Migrationspfad falls Bestands-Entries
   existieren.
3. **Logik in HA-freie Module** — Reine Logik (Aggregation, Fenster, Serialisierung)
   ohne `homeassistant`-Import. Das ist die Grundlage der Unit-Tests (Test-Trick unten).
4. **Bauen** — Implementierung im Repo-Layout (siehe `hacs-developer`); Meta-Dateien
   und CI von Tag 1: `hacs.json`, `manifest.json`, `strings.json`/`translations/`,
   **Brand-Assets (`brand/icon.png`)** und CI (Skelett unten). Ein fehlendes Icon ist
   ein Aufnahme-Blocker, kein Kosmetik-Thema.
5. **Tests grün** — HA-freie Unit-Tests komplett grün; danach **Pre-Release-E2E** auf
   der Dev-Instanz (Integration manuell installiert/kopiert: laden, Setup-Flow,
   Entities prüfen).
6. **Release-Dreiklang** — Commit → Tag → echtes GitHub Release mit Changelog.
   Tag ↔ `manifest.version` synchron. HACS verteilt nur echte Releases.
   Tag-Format: Stable `v1.2.3`, Beta `v1.3.0b0` als Pre-Release — Details im
   Abschnitt Release-Naming-Best-Practice unten.
7. **Erst dann: Dev-Test & Alt-Cleanup** — HACS kann nur freigegebene Versionen
   ausliefern: der **HACS-Update-Test** (Update von der Vorgängerversion auf der
   Dev-Instanz) und der **Alt-Entity-Cleanup** laufen **nach** dem Release-Dreiklang,
   nie davor. Nach einer Entity-ID-Migration zusätzlich Pflicht:
   - **Orphan-Check als Set-Diff:** erwartete `unique_id`s gegen
     `er.async_entries_for_config_entry(...)` vergleichen — nie über `hass.states`
     (Orphans haben keinen State und erscheinen in der UI als `restored`).
   - **`statistics_meta`-Cleanup:** das Entfernen eines Config-Entries lässt
     Statistics-Zeilen zurück; sie pro Person/Gerät mit aufräumen.
   - **Alt-Entity-Cleanup:** verwaiste Alt-Entities entfernen — Device-Ansicht prüfen,
     nicht nur Entitäten-Liste; entfernen statt umbiegen, `unique_id` wird nie geändert.
   Das Ergebnis in der Post-Release-Abnahme dokumentieren.

## Eiserne Regeln (Begründung + Fehlerklasse)

### Releases

| Regel | Begründung | Fehlerklasse bei Verstoß |
|---|---|---|
| Tag allein reicht nicht — Release-Dreiklang (Commit → Tag → echtes GitHub Release mit Changelog) | HACS verteilt ausschließlich echte GitHub Releases, keine bloßen Tags | HACS zeigt kein Update; User bleibt auf Alt-Version |
| Tag ↔ `manifest.version` synchron (z.B. `v1.2.3` ↔ `"version": "1.2.3"`) | Release-Asset und Integrations-Selbstauskunft müssen übereinstimmen | Installierte Version meldet Alt-Stand; Update-Erkennung kaputt |
| `manifest.VERSION` nur mit registriertem `async_migrate_entry`-Handler erhöhen | HA ruft beim Entry-Update den Migrator für die neue VERSION auf | `Migration handler not found` beim User-Update |
| Entity-ID-Migration: Migrations-Block **ganz oben** in Release-Notes und `CHANGELOG.md`, nicht unter „Changes“ — „Entity IDs change in this version“ mit Vorher/Nachher-Muster und betroffenen Entity-Klassen | User scannen nur die ersten Zeilen; eine Breaking-ID-Änderung, die wie ein Feature liest, entdecken sie erst, wenn Automatisierungen still nicht mehr feuern | Support-Last, stille Automations-Brüche, „hat vor dem Update funktioniert“-Reports |
| Entity-ID-Migration: README-Callout-Box „Entity IDs from `<version>`“ mit derselben Pattern-Tabelle | Das README ist der erste Ort, den User nach einem Update nachschlagen; Release-Notes scrollen weg | User bauen Dashboards gegen die alten IDs neu |
| Entity-ID-Migration: dokumentierter Recovery-Pfad (Vorgängerversion wiederherstellen, welche `.storage`-Datei vorher zu sichern ist, erwarteter Zustand danach: alte IDs zurück, Entry auf alter Version) | Eine fehlgeschlagene Migration macht den Entry unbrauchbar; ohne Recovery bleibt nur „auf den Fix warten“ | User verlieren die Integration für Tage; manche installieren neu und verlieren die History |
| Entity-ID-Migration: MINOR-Release mit Breaking IDs ist eine bewusste Entscheidung und in den Release-Notes als solche zu begründen (warum MINOR, User-Impact, was den Impact klein hält) | Die Versionsnummer ist ein Versprechen; eine stille Abweichung untergräbt die SemVer-Regel, die das Framework selbst einfordert | User vertrauen Versionsnummern nicht mehr; die MAJOR-Regel wird nicht mehr durchsetzbar |
| Fehlgeschlagene Migration = P0-Klasse, kein normaler Bug: das Release wird noch am selben Tag durch einen PATCH ersetzt, dessen Release-Notes den Failure-Mode benennen | Der Entry lädt gar nicht — jede Entity dieser Person/jedes Geräts fehlt in der UI | User warten auf einen unbestimmten Fix, während ihre Integration tot ist |
| Recovery/Backup für geteilte Test-Instanzen: HA stoppen, **alle** `.storage`-Dateien auf dem Host kopieren (nicht nur die der Domain), neu starten | Die Registry ist eine einzige geteilte Datei über alle Domains; ein Teil-Backup lässt sich nicht sicher restoren | Restore einer Datei korrumpiert die geteilte Registry unverwandter Integrationen |

### Entities

| Regel | Begründung | Fehlerklasse bei Verstoß |
|---|---|---|
| `unique_id` + `device_info` ab Entity #1 | Nachträglich ergänzen erzeugt bei HA komplett neue Entity-IDs — der Alt-Bestand bleibt verwaist | Entity-Generation-Chaos; verwaiste Duplikat-Entities |
| `unique_id` nie ändern | HA koppelt Automatisierungen, Dashboards und History an die unique_id | Beim Update wird jede betroffene Entity neu angelegt; User-Setup bricht |
| `suggested_object_id` auf den englischen Namen pinnen (`has_entity_name` + `translation_key` für den lokalisierten Anzeigenamen) | HA >= 2026.9 erzeugt object_ids für Sprachen in `NATIVE_ENTITY_IDS` (u.a. Deutsch) aus der lokalisierten Übersetzung statt aus dem Englischen — ohne Pinning wechselt object_id/entity_id mit der Systemsprache | entity_id ändert sich/verwaist bei Sprachwechsel — gleiche Schadensklasse wie die `unique_id`-Regel, nur über einen anderen Mechanismus (`unique_id` != object_id) |
| Plattform == Dateiname (`PLATFORMS`-Eintrag `<name>` braucht `<name>.py`) | HA lädt Plattform-Module per Dateinamen | `ModuleNotFoundError: custom_components.<domain>.<platform>` |

### Architektur

| Regel | Begründung | Fehlerklasse bei Verstoß |
|---|---|---|
| Entry-Daten pro Entry in `entry.runtime_data` (typisiert: `type MyConfigEntry = ConfigEntry[MyData]`) | IQS-Bronze-Regel `runtime-data` fordert per-Entry-Zustand am typisierten ConfigEntry, `strict-typing` (Platinum) verlangt die Typisierung (Quelle: contributors.home-assistant.io/core/quality-scale/rules/runtime-data/ und .../strict-typing/, Stand 2026-12-13) | Untypisierter Zugriff → `AttributeError`/`None` nach Reload bzw. mypy-strict-Verstoß |
| `hass.data[DOMAIN]` ausschließlich als Cross-Entry-Registry / Services-Index (z. B. `hass.data[DOMAIN][entry_id]` oder die Menge aller Entries) | Services und Diagnostics brauchen Zugriff über Entries hinweg | Services finden keine Daten, wenn der Index fehlt |
| Dynamische Anzahl (beliebig viele Config-Entries, keine Singleton-Annahme) | HA erlaubt mehrere Entries derselben Integration | Zweiter Entry überschreibt den ersten; Setup bricht bei Reload |
| On-read statt Reset-Job (Fenster/Aggregate beim Lesen berechnen) | Reset-Services/Automations sind Zombies nach Restart und verlieren Zustand | Datenverlust bei Restart; tote Reset-Automations im System |

### Flows

| Regel | Begründung | Fehlerklasse bei Verstoß |
|---|---|---|
| Nie blockierend validieren (kein synchrones I/O im Config-Flow) | Blocking Calls frieren den HA-Event-Loop ein | UI friert ein / Event-Loop blocked |
| Korrigierbares in Options-Flow (nicht `entry.data`) | Einstellungen müssen ohne Neuaufsetzen änderbar sein | User muss Integration löschen + neu anlegen |
| Strukturelle Daten explizit in `entry.data` schreiben | Implizite Abhängigkeiten brechen Reproduzierbarkeit und Migration | Setup-Reproduzierbarkeit kaputt; Migration verliert Daten |

### Datenschutz

| Regel | Begründung | Fehlerklasse bei Verstoß |
|---|---|---|
| Diagnostics ohne Geheimnisse/Gesundheitsdaten | Der Diagnostics-Download geht ins öffentliche GitHub Issue | Secret-Leak im Issue-Tracker |
| Exporte nie nach `/config/www` | `/www` ist über den HA-Webserver öffentlich erreichbar | Datenleck über HTTP |
| Tokens zentral speichern (Storage/Entry-Data, nicht verteilt) | Verteilte Tokens landen in Entity-Attributen und Logs | Token im State-Objekt/Log sichtbar |

## Integration Quality Scale — Abdeckung

Die Matrix **referenziert** die bereits bestehenden Gates dieser Datei und der HACS-Agenten
(`hacs-developer`, `hacs-code-reviewer`) — sie dupliziert sie nicht. Grundlage sind die
**54 Integration-Quality-Scale-Regeln (20 Bronze / 10 Silver / 21 Gold / 3 Platinum)**,
Quelle `contributors.home-assistant.io/core/quality-scale/rules/` (Stand 2026-12-13). Die Tabelle
nennt die für diesen Slice relevanten Regeln; `nicht abgedeckt` heißt: das Framework prüft die
Regel nirgends, es gilt `(Freigabe-Vorbehalt)` — keine Aussage ohne Freigabe. Kein DoD-Flag, kein
neues Gate: die Matrix dokumentiert, was schon steht.

| IQS-Regel | Stufe | Status im Framework | Fundstelle |
|---|---|---|---|
| `config-flow` | Bronze | abgedeckt — Config-/Options-Flow-Regeln, `config_flow` im `manifest.json` | `### Flows :94-100` |
| `entity-unique-id` | Bronze | abgedeckt — `unique_id` + `device_info` ab Entity #1, `unique_id` nie ändern | `### Entities :80-81`; `agents/2-platform/hacs-code-reviewer.md:19` |
| `has-entity-name` | Bronze | abgedeckt — `_attr_has_entity_name = True` + `_attr_translation_key`, Namens-Literal absolut verboten | `### Sprache, Namen & Identität :175-189`; `agents/2-platform/hacs-code-reviewer.md:27` |
| `entity-translations` | Gold | abgedeckt — Anzeigename aus `strings.json`/`translations` unter `entity.<platform>.<translation_key>.name` | `:650-652`; `agents/2-platform/hacs-code-reviewer.md:27` |
| `runtime-data` | Bronze | abgedeckt — typisierter `ConfigEntry`, `hass.data[DOMAIN]` nur als Cross-Entry-Index | `### Architektur :89` |
| `test-before-configure` | Bronze | abgedeckt — Validierung im Config-Flow vorgeschrieben, blockierendes I/O verboten | `### Flows :98` |
| `unique-config-entry` | Bronze | abgedeckt — `async_set_unique_id` + `_abort_if_unique_id_configured` | `agents/2-platform/hacs-developer.md:51`; `agents/2-platform/hacs-code-reviewer.md:23` |
| `brands` | Bronze | abgedeckt — `brand/icon.png` als Aufnahme-Pflicht der Store-Checkliste | `Publish-Checkliste (brand/icon.png) :469-473` |
| `strict-typing` | Platinum | nicht abgedeckt — kein `mypy`-strict-Gate im Framework, `.strict-typing`/`py.typed` fehlen | — (Freigabe-Vorbehalt) |
| `async-dependency` | Platinum | nicht abgedeckt — keine Vorgabe an async-fähige Library-Abhängigkeiten | — (Freigabe-Vorbehalt) |
| `inject-websession` | Platinum | nicht abgedeckt — keine Session-Injektion über den Config-Entry dokumentiert | — (Freigabe-Vorbehalt) |
| `devices` | Gold | nicht abgedeckt — kein Device-Registry-Abschnitt, nur `device_info` als Entity-Feld | — (Freigabe-Vorbehalt) |
| `diagnostics` | Gold | nicht abgedeckt — keine `diagnostics.py`-Plattform; der Abschnitt Datenschutz regelt nur die Redaktion, nicht die Plattform | — (Freigabe-Vorbehalt) |
| `test-coverage` | Silver | nicht abgedeckt — `> 95 %` je Modul ist Review-Prüfung, kein Maschinen-/hassfest-Gate | — (Freigabe-Vorbehalt) |

## Sprache, Namen & Identität

Ergänzt die eiserne Regel `suggested_object_id` (Tabelle Entities oben) um Referenz-Code
und die Etikette für eine geteilte Dev-Instanz.

**Object-ID-Pinning (Referenz-Implementierung):** `Popoboxxo/ha-health-o-mat`,
`custom_components/health_o_mat/entity.py`, Basisklasse `HealthOMatEntity`:

```python
@property
def suggested_object_id(self) -> str | None:
    """Objekt-IDs (Entity-ID-Suffixe) immer aus dem ENGLISCHEN Namen.

    HA >= 2026.9 erzeugt für Sprachen in NATIVE_ENTITY_IDS (u. a. Deutsch)
    Objekt-IDs in der Systemsprache — die IDs würden mit der Sprache
    wechseln (z. B. `melder_sehr_schlecht`). Wir pinnen die Suffixe auf
    Englisch: stabil, lesbar, sprachunabhängig. Der Anzeigename bleibt
    davon unberührt (folgt weiterhin der Systemsprache).
    """
    platform_data = self.platform_data
    if (
        platform_data is not None
        and type.__getattribute__(self.__class__, "name")
        is type.__getattribute__(Entity, "name")
    ):
        name = self._name_internal(
            self._object_id_device_class_name,
            getattr(platform_data, "default_language_platform_translations", None) or {},
        )
        if name is not UNDEFINED:
            return name
    return super().suggested_object_id
```

Kombiniert mit `has_entity_name = True` + `_attr_translation_key`: der **Anzeigename**
bleibt lokalisiert (folgt der Systemsprache), das **object_id/entity_id** ist auf
Englisch gepinnt — stabil und sprachunabhängig.

**Namenslokalisierung (Referenz-Implementierung):** Der Anzeigename kommt ausschließlich
aus den Übersetzungen — der Code trägt **kein** Namens-Literal:

```python
class HealthOMatPowerSensor(HealthOMatEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "power"
    # VERBOTEN (nicht lokalisierbar, bricht den Sprachwechsel):
    # _attr_name = "Leistung"
    # name = "Leistung"  # Property-Override mit Literal
```

| Regel | Begründung | Fehlerklasse |
|---|---|---|
| Jedes hartcodierte `_attr_name`/`name`-Literal ist **absolut verboten** — stattdessen `_attr_has_entity_name = True` + `_attr_translation_key`. Keine Ausnahme für `has_entity_name = False`. | Nur so zieht HA den Anzeigenamen aus `strings.json`/`translations` und respektiert den Sprachwechsel; ein Literal friert eine Sprache dauerhaft ein | `friendly_name` wechselt nicht mit der Systemsprache — identische Schadensklasse wie das Object-ID-Pinning (`unique_id` != object_id) |
| Für Konfig- und Diagnose-Entities ist `_attr_entity_category` zu setzen: `_attr_entity_category = "config"` bzw. `_attr_entity_category = "diagnostic"` (`EntityCategory.CONFIG` / `EntityCategory.DIAGNOSTIC`). | Konfig-/Diagnosewerte sind keine Messwerte und gehören nicht in die normale Entity-Liste; HA filtert kategorisierte Entities in Automationen und UI aus der Standardliste aus | **beobachtbar:** Konfig-/Diagnosewerte erscheinen als normale Entities und sind in Automationen nicht ausfilterbar |

**Master/Ableitung:** `strings.json` ist der englische Master; `translations/{de,en}.json`
sind abgeleitet (siehe Meta-Dateien-Skelett unten) — der Master trägt die Identität,
Übersetzungen tragen nur den zur Laufzeit angezeigten `friendly_name`.

**Erstregistrierungs-Regel:** Ohne das Pinning oben (oder auf HA < 2026.9) bestimmt die
zum Zeitpunkt der **Erstregistrierung** aktive Systemsprache das object_id dauerhaft —
Entities in der beabsichtigten Sprache erstregistrieren, eine spätere Umbenennung ist
ein Breaking Change (vgl. `unique_id` nie ändern, Tabelle Entities oben).

**Rename = Breaking Change:** Jede Änderung, die die `entity_id`-Erzeugung verschiebt
(`entity_id`, `original_name`, `translation_key`, Object-ID-Pinning), ist ein Breaking
Change → **MAJOR** + **💥-Eintrag mit Migrationshinweis** (Entity-Registry-Migration
unten, `manifest.VERSION`-Bump; Release-Naming-Best-Practice). Für den Umgang mit dem
Alt-Bestand gilt der Verweis auf den **Post-Release-Orphan-Cleanup** in Workflow-Schritt
7: verwaiste Alt-Entities werden erst **nach** dem Release entfernt, nie durch Ändern der
`unique_id`.

**Etikette auf einer geteilten Dev-Instanz** (mehrere Integrationen/Domains auf derselben
Home-Assistant-Instanz):

| Aspekt | Regel |
|---|---|
| Sync (Neustart, ~10–30s) | Pro-Domain sicher — die Registry der anderen Domains bleibt erhalten |
| Reset | Destruktiv für **alle** Domains auf der Instanz — vorher koordinieren, nicht ungefragt ausführen |
| `unique_id` | Akkumuliert dauerhaft in der geteilten Registry über alle Domains hinweg — nie ändern (Tabelle Entities oben) |
| Systemsprache wechseln | Instanzweiter Blast-Radius: rendert `friendly_name`s **aller** Domains neu und riskiert Erstregistrierungen laufender Arbeiten anderer Domains — vorher koordinieren |
| Tokens/State | Nie committen oder zwischen Domains kopieren |

### Entity-Registry-Migration bei Umbenennung

Ein Rename ändert **nie** die `unique_id` (eiserne Regel Entities oben). Geschrieben wird
ausschließlich `entity_id` (`new_entity_id`) über den HA-Entity-Registry-Helper
`er.async_migrate_entries`, aufgerufen **innerhalb** des registrierten
`async_migrate_entry`-Handlers, zusammen mit einem `manifest.VERSION`-Bump
(Breaking → MAJOR, siehe Release-Naming-Best-Practice unten). Das ist **nicht** das
`entry.data → entry.options`-Rezept weiter oben: dort wandern Entry-Daten, hier werden
Entity-Registry-Einträge umbenannt.

**Die Registry ist nie sauber (#1106):** User benennen Entities um, vergeben Areas, benennen
Devices um, löschen und erzeugen Config-Entries neu und editieren `entity_id`s von Hand. Eine
Migration muss für diese Population korrekt sein, nicht für die frische Instanz des
Entwicklers.

| Regel | Begründung | Fehlerklasse bei Verstoß |
|---|---|---|
| **Identität nie aus einer angenommenen sauberen Registry ableiten.** Kein fester Präfix, keine feste Entity-Anzahl: Anker aus dem Ist-Bestand berechnen und dann validieren. | Die Registry einer echten Installation sieht nie aus wie eine frische | Ein Outlier kippt die globale Annahme → Migration bricht für den ganzen Entry ab (dieser Incident) |
| **Ein Anker/Präfix braucht ≥ 2 unabhängige Entities.** Kandidaten-Tokens pro Entity ableiten, nur Tokens mit Support ≥ 2 behalten, dann per Majority trimmen. | Ein Anker aus einer Entity ist statistisch nicht von einem Zufall zu unterscheiden; ein Outlier ohne gemeinsames Token muss zu „ignoriert“ degradieren, nie zu „kein Anker“ | Anker kollabiert auf leer → `device_slug_ambiguous` für jede Entity → Entry unbrauchbar |
| **Überlebt kein Anker, kein globaler Hard-Fail.** Pro Entity via `unique_id` entscheiden und un-anchorisierte Entities warnen. | Eine teilweise, aber wiederholbare Migration ist reparierbar; ein blockierter Entry ist es nicht | Integration lädt nicht; alle Entities des Entries verschwinden auf einmal |
| **User-customised Entities sind keine Migrationskandidaten.** Weicht die `entity_id` vom Muster ab (hand-umbenannt), als `custom_entity_id` warnen und überspringen. | Eine hand-umbenannte `entity_id` ist eine bewusste User-Entscheidung; Zurückbenennen zerstört Automatisierungen/Dashboards, Als-Fehler-Behandeln blockiert alles andere | Entweder bricht die Migration ab (schlimmer) oder die User-Umbenennung wird still zurückgedreht (auch ein Break) |
| **„Fail-closed“ ist für echte Mehrdeutigkeit reserviert** — ≥ 2 Kandidaten mit gleichem Support und kein Majority-Gewinner. Ein einzelner ungewöhnlicher Record ist keine Mehrdeutigkeit (`device_slug_ambiguous` nur dann). | Fail-closed schützt Daten nur bei echter Mehrdeutigkeit; ein False Positive macht aus einem kosmetischen Edge Case einen Ausfall | Über-triggerndes Fail-closed = Availability-Incident aus einem Datenqualitäts-Nit |
| **Migrationen laufen pro Config-Entry, ein fehlschlagender Entry stoppt die anderen nicht.** HA ruft `async_migrate_entry` pro Entry; `False`/Exception lässt die übrigen Entries unangetastet. | Multi-Entry-Integrationen (ein Entry pro Person/Gerät/Account) scheitern unabhängig | Operator hält es für einen globalen Fehler und rollt mehr zurück als nötig, oder hält es für Erfolg und übersieht den kaputten Entry |
| **`unique_id` und `original_name` bleiben unverändert.** Die Migration schreibt nur `new_entity_id`; `original_name` nur, wenn die *Absicht* ein Display-Rename ist, abgeleitet aus dem `translation_key`, nie aus einem Literal. | `unique_id` ist die Identität, an der Recorder, Statistics und Automatisierungen hängen; `original_name` steuert die nächste `entity_id`-Ableitung | Umbenannte Identität → neue Entities bei jedem Neustart, verwaiste History |
| **Idempotenz:** ein zweiter Lauf über eine migrierte Registry ist ein No-op (kein Re-Rename, kein Versionswechsel, kein Warn-Spam). | Entries werden re-importiert, aus Backup restauriert oder nach Teil-Rollback doppelt migriert | Zweiter Lauf „benennt“ eine korrekte Entity auf sich selbst oder ein falsches Ziel um |
| **Versions-Bump nur bei vollständigem Erfolg** — nie pro Entity, nie vor dem Registry-Write. | HA ruft den Migrator nur für eine ältere Version auf; ein vorzeitiger Bump macht eine fehlgeschlagene Migration permanent | Stille Halb-Migration; nur ein manueller Registry-Fix hilft |
| **Kollision ist ein Skip, kein Move.** Ist das Ziel belegt, behält die Quelle ihre ID und wird gemeldet; keine `_2`-Variante. | Auto-Suffixe weichen vom deterministischen Ziel ab und brechen die Mapping-Tabelle beim nächsten Lauf | Instabile IDs; der zweite Lauf leitet erneut ein anderes Ziel ab |
| **Feld-Erhalt wird asserted, nicht angenommen** — der Test prüft, dass `entity_category`, `labels`, `aliases`, `area_id`, `hidden_by`, `disabled_by` den Rename überleben (Regel: #1102, Test: dieses Issue). | `async_migrate_entries` erhält nur, was der Callback nicht überschreibt; ein Callback mit vollem Dict verliert User-Anpassungen still | User verliert Labels/Areas/Aliases, bis eine Automatisierung bricht |
| **Genau ein aggregiertes `_LOGGER.warning` pro Entry**, das die übersprungenen Paare (`old_entity_id → Grund`) listet — keine Zeile pro Entity, keine Exception pro Entity. | Ein Log-Flood verdeckt die echte Ursache; eine Summary + Paarliste ist greppbar und support-freundlich | Undiagnostizierbare Incidents, Log-Spam, keine Reproduktionsdaten |
| **Repair-Issue (`ir.async_create_issue`) bei blockierten Entities** (Kollision/Registry-Fehler), statt nur `False` zurückzugeben. Das Issue nennt: welche Entities übersprungen wurden, warum, und was der User tun kann. Ein bewusster `custom_entity_id`-Skip blockiert nicht und erzeugt kein Repair-Issue. | HA zeigt Repair-Issues in der UI; ein `MIGRATION_ERROR` im Log ist für nicht-technische User unsichtbar | User sieht eine kaputte Integration ohne Hinweis auf Ursache oder Ausweg |
| **`MIGRATION_ERROR` ist definiert:** HA lädt den Entry **nicht** (`state.recoverable = False`), wiederholt nicht und entlädt nicht — nur ein Neustart (mit fester Version) oder ein manueller `.storage`-Fix hilft. | Ohne diesen Satz debuggt man den Integrations-Code statt den Entry-State | Verschwendete Diagnosezeit; falsche Fixes an einer Integration, die gar nicht geladen ist |
| **Recovery gehört zum Fehlerpfad**, nicht nur in die Release-Notes: dokumentierter `.storage`-Backup+Restore-Schritt und der erwartete Zustand danach (alte IDs zurück, Entry auf alter Version). | Geteilte/Live-Instanzen lassen sich nicht „einfach zurücksetzen“; User brauchen einen nicht-destruktiven Weg zurück | Improvisierte Recovery zerstört Registry-Daten anderer Integrationen |
| **`MIGRATION_ERROR` auf geteilten/live Instanzen ist ohne fremde Domains umkehrbar** — nur die betroffenen `.storage`-Dateien wiederherstellen, nie das ganze Verzeichnis. | Dev/Prod-Instanzen sind oft über mehrere Integrationen geteilt | Eine kaputte Migration löscht unverwandte Registry-Einträge |

```python
# custom_components/<domain>/__init__.py
from __future__ import annotations

import logging
from collections import Counter

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

# Explicit map: unique_id -> new entity_id. Targets never come from display names;
# unique_id and original_name stay unchanged (a display rename is a separate intent).
_RENAMES = {
    "health_o_mat_power_old": "sensor.health_o_mat_power",
    "health_o_mat_energy_old": "sensor.health_o_mat_energy",
}
_ANCHOR_MIN_SUPPORT = 2  # an anchor token backed by one entity is a coincidence


def _tokens(entity_id: str) -> set[str]:
    return set(entity_id.split(".", 1)[1].split("_"))


def _derive_anchor(entity_ids: list[str]) -> str:
    """Majority-trimmed object-id prefix from the registry AS IT IS.

    Entities whose leading token is backed by < 2 entities are outliers and
    are dropped first; the anchor is the longest common token prefix of the
    rest, and every anchor token must still be backed by a majority of all
    entities. A single outlier therefore degrades to "ignored", never to
    "no anchor".
    """
    stems = [entity_id.split(".", 1)[1].split("_") for entity_id in entity_ids]
    support = Counter(stem[0] for stem in stems if stem)
    kept = [stem for stem in stems if stem and support[stem[0]] >= _ANCHOR_MIN_SUPPORT]
    anchor: list[str] = []
    for position in range(min((len(stem) for stem in kept), default=0)):
        column = Counter(stem[position] for stem in kept)
        token, count = column.most_common(1)[0]
        if count != len(kept) or count * 2 <= len(stems):
            break
        anchor.append(token)
    return "_".join(anchor) + "_" if anchor else ""


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """v1 -> v2: rename entities. Idempotent; one dirty entry never blocks the others."""
    if entry.version >= 2:
        return True  # idempotent: a second run over a migrated registry is a no-op

    registry = er.async_get(hass)
    own = er.async_entries_for_config_entry(registry, entry.entry_id)
    anchor = _derive_anchor([reg_entry.entity_id for reg_entry in own])
    if not anchor:
        # No anchor survives -> per-entity decision via unique_id, never a global hard fail.
        _LOGGER.warning(
            "Anchor supported by < %d entities in %s - deciding per entity",
            _ANCHOR_MIN_SUPPORT,
            entry.entry_id,
        )

    skipped: list[str] = []  # "old_entity_id -> reason", aggregated into ONE warning
    collisions: list[str] = []  # target entity_ids that are taken
    blocked = False  # collision / registry error: repair issue, no version bump

    def _rename(reg_entry: er.RegistryEntry) -> dict[str, str] | None:
        nonlocal blocked
        new_entity_id = _RENAMES.get(reg_entry.unique_id)
        if new_entity_id is None:
            return None
        if reg_entry.entity_id == new_entity_id:
            return None  # already migrated
        if anchor and not reg_entry.entity_id.split(".", 1)[1].startswith(anchor):
            # Deviates from the registry-derived pattern: the user's rename wins.
            skipped.append(f"{reg_entry.entity_id} -> custom_entity_id (user-renamed)")
            return None
        if not anchor and not _tokens(reg_entry.entity_id) & _tokens(new_entity_id):
            # No anchor: per-entity fallback against the integration's own target pattern.
            skipped.append(f"{reg_entry.entity_id} -> custom_entity_id (user-renamed)")
            return None
        if registry.async_get(new_entity_id) is not None or not hass.states.async_available(new_entity_id):
            skipped.append(f"{reg_entry.entity_id} -> collision:{new_entity_id}")
            collisions.append(new_entity_id)
            blocked = True
            return None
        # Rename field only - never entity_category/labels/aliases/area_id/hidden_by/disabled_by.
        return {"new_entity_id": new_entity_id}

    try:
        await er.async_migrate_entries(hass, entry.entry_id, _rename)
    except ValueError as err:
        skipped.append(f"registry -> error:{err}")
        blocked = True

    if skipped:
        # ONE aggregated warning per entry - never one line per entity.
        _LOGGER.warning("Entity migration %s skipped: %s", entry.entry_id, "; ".join(skipped))

    issue_id = f"migration_blocked_{entry.entry_id}"
    if blocked:
        ir.async_create_issue(
            hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.ERROR,
            translation_key="migration_blocked",
            translation_placeholders={"entities": ", ".join(collisions or list(_RENAMES.values()))},
        )
        # No bump. False => MIGRATION_ERROR: the entry is NOT loaded (state.recoverable = False),
        # no retry and no unload - only a HA restart (with a fixed version) or a .storage fix helps.
        return False

    # Resolved collision: clear the stale repair issue (no-op if none exists).
    ir.async_delete_issue(hass, DOMAIN, issue_id)
    hass.config_entries.async_update_entry(entry, version=2)
    return True
```

Rezept-Regeln:

- `async_migrate_entries` ist eine Coroutine — **immer `await`en**. Ohne `await` läuft die
  Migration nie, und der Version-Bump markiert den Entry trotzdem als migriert.
- Version-Bump (`async_update_entry(entry, version=...)`) genau einmal, **nach** dem `await`
  und nur im Erfolgsfall — nie bei Kollision oder `ValueError`. `data`/`options`/`version`
  in **einem** `async_update_entry`-Aufruf schreiben (nie getrennte Aufrufe); `entry.version = N`
  ist verboten (wirft `AttributeError`, schon in HA 2026.2.3 — `version` steht in
  `UPDATE_ENTRY_CONFIG_ENTRY_ATTRS`).
- Zielnamen kommen aus der expliziten `unique_id`-Map. „User-umbenannt“ wird **pro Entity**
  entschieden: `custom_entity_id`-Warnung, Skip (`None`), nicht überschrieben, **kein**
  Fehlschlag (der Bump läuft weiter). Grenze: eine User-Umbenennung, die einen Ziel-Token
  behält (z. B. `sensor.health_o_mat_my_power`), ist von einer Alt-ID nicht unterscheidbar
  und wird auf das Ziel zurückbenannt.
- Der Anker wird **aus der Registry abgeleitet** (`_derive_anchor`), nie als Konstante
  angenommen: nur Tokens mit Support ≥ 2 (`_ANCHOR_MIN_SUPPORT`), per Majority getrimmt,
  Abbruch an der ersten Spalte ohne Majority. Ohne überlebenden Anker gibt es **eine**
  Warnung; die Migration entscheidet per Entity anhand des Ziel-Musters weiter und sperrt
  den Bump **nicht**. `device_slug_ambiguous` nur bei echter Mehrdeutigkeit (≥ 2 gleich
  starke Kandidaten, kein Majority-Gewinner) melden.
- Gebumpt wird, wenn keine Kollision und kein `ValueError` auftrat (dann ist jede gemappte
  Entity am Ziel oder bewusst als user-umbenannt übersprungen); kein Repair-Issue,
  Rückgabe `True`.
- Skips werden in **einem** aggregierten `_LOGGER.warning` pro Entry gesammelt
  (`old_entity_id → Grund`), nie pro Entity geloggt.
- Kollision (`registry.async_get(target)` belegt oder `states.async_available` false):
  Callback gibt `None` zurück, Warnung, **ein** Repair-Issue, Rückgabe `False`. HA wirft sonst
  `ValueError` beim Rename; auch dieser Fall wird gefangen und genauso behandelt.
  `False` setzt den Entry auf `MIGRATION_ERROR` (`state.recoverable = False`): der Entry wird
  **nicht geladen**, `async_unload`/Reload werfen `OperationNotAllowed` (HA
  `config_entries.py`), ein Retry gibt es nur nach HA-Neustart bzw. HA-Update, nicht nach dem
  Beheben im UI. Recovery: HA stoppen, betroffene `.storage`-Dateien aus dem Backup
  zurückholen (nie das ganze Verzeichnis), HA starten.
- Der Callback liefert nur `new_entity_id`/`original_name` — Metadaten des Users bleiben erhalten.
- Konvergent: teilmigrierte Entries (Ziel bereits erreicht) liefern `None`; nach Kollision/
  `ValueError` führt ein Neustart die Migration zu Ende. Nach dem Bump ist der Lauf ein No-op
  (Versions-Guard).
- Erfolgspfad: vor dem Bump `ir.async_delete_issue(...)` mit derselben `issue_id` — ein
  aufgelöster Konflikt entfernt das Repair-Issue.
- Das Repair-Issue braucht einen `translation_key`-Eintrag (`migration_blocked`) unter
  `issues` in `strings.json` (und `translations/<lang>.json`).
- Tests: `async_migrate_entries` mit `AsyncMock` mocken und `assert_awaited_once()`
  prüfen; ein einfaches `MagicMock` für `async_migrate_entries` ist **verboten** (verschluckt das
  fehlende `await` und lässt den Fehler grün durchlaufen). Callback aus `mock.call_args.args[2]` ziehen und direkt aufrufen.
- Grenze: `hass.states.async_available` ist während des Setups nur Best-Effort (wiederhergestellte
  States kommen erst nach `EVENT_HOMEASSISTANT_START`); die Registry-Prüfung ist maßgeblich.
- Device-Registry (falls genutzt): laut #1102 (beobachtet auf HA 2026.8/2026.9, nicht gegen
  HA-Quelle verifiziert) ist `async_get_device(identifiers=...)` deprecated zugunsten
  `async_get_device_by_identifier((DOMAIN, entry.entry_id), entry.entry_id)` (Entfernung 2027.8).

`manifest.json`: `"version": "2.0.0"` (Breaking), GitHub-Release mit 💥-Entry und
Migrationshinweis. Verwaiste Alt-Entities werden erst im **Post-Release-Cleanup**
(Workflow-Schritt 7) entfernt — nie durch Ändern der `unique_id`.

## Repairs und Issue-Registry

Ein Repair-Issue ist der einzige Kanal, der einen nicht-technischen User erreicht: HA zeigt
es unter „Reparaturen“ in der UI, eine Log-Zeile sieht nur, wer die Logs liest. Die Wahl des
Kanals ist deshalb eine Entscheidungsregel, keine Stilfrage:

| Signal | Kanal | Begründung |
|---|---|---|
| Zustand ist user-aktionierbar und von der Integration selbst **nicht** behebbar (belegte `entity_id`, Kollision, unbrauchbare Entry-Daten, fehlendes Token) | Repair-Issue (`ir.async_create_issue`) | Nur der User kann den Konflikt auflösen; ohne Issue bleibt die Integration still funktionslos oder halb migriert |
| Zustand heilt beim nächsten Lauf von selbst (zu schwacher Anker, einzelne Entity übersprungen, Retry erfolgreich) | genau **eine** aggregierte Log-Warnung | Ein Issue, das sich selbst erledigt, ist Rauschen und wird weggeklickt — die Warnung bleibt greppbar |
| Betriebsdiagnose ohne User-Aktion (Rechenzeit, Payload-Größe, Cache) | Debug-Log | Kein Handlungsbedarf, kein UI-Eintrag |

**Muster (belegt):** `ir.async_create_issue(...)` mit Pflicht-`translation_key` — der Text
kommt aus `strings.json`, nie als Literal im Code:

```python
from homeassistant.helpers import issue_registry as ir

issue_id = f"migration_blocked_{entry.entry_id}"  # stabil und pro Entry eindeutig
ir.async_create_issue(
    hass,
    DOMAIN,
    issue_id,
    is_fixable=False,  # User löst den Konflikt; die UI zeigt keine Integrations-Aktion
    severity=ir.IssueSeverity.ERROR,
    translation_key="migration_blocked",
    translation_placeholders={"entities": ", ".join(collisions)},
)
```

`issue_id` ist der Schlüssel, unter dem dasselbe Issue später wieder gelöscht wird — nie aus
Anzeigetexten ableiten. `severity=ir.IssueSeverity.ERROR` markiert den blockierenden Fall;
die Skala liefert `ir.IssueSeverity`, dieser Abschnitt schreibt nur `ERROR` vor.

**`ir.async_delete_issue(...)` gehört in den Erfolgspfad.** Wird der Konflikt behoben, das
Issue aber nicht gelöscht, steht es dauerhaft in der UI — der User hält die Integration für
weiterhin kaputt. Der Aufruf ist idempotent (No-op, wenn kein Issue existiert) und läuft vor
dem Erfolgs-`return` bzw. dem Version-Bump:

```python
ir.async_delete_issue(hass, DOMAIN, issue_id)
```

**`issues`-Block in `strings.json`:** jeder `translation_key` braucht dort einen Eintrag mit
`title` und `description` (Master `strings.json` englisch, `translations/<lang>.json`
lokalisiert — Skelett im Abschnitt Meta-Dateien-Skelett unten). Fehlt der Eintrag, zeigt die
Repairs-UI den rohen `translation_key`.

**Verweis statt Duplikat:** der Kollisions- und `MIGRATION_ERROR`-Fall ist oben in
`### Entity-Registry-Migration bei Umbenennung` (Rezept-Regeln) vollständig beschrieben —
inklusive `is_fixable=False`, dem einen aggregierten Warn-Log, der Rückgabe `False` und dem
Recovery-Pfad. Dieser Abschnitt verallgemeinert das Muster für Repairs **außerhalb** des
Migrationspfads (fehlendes Token, unbrauchbare Options, dauerhaft nicht erreichbare Quelle)
und wiederholt den Fehlerpfad nicht: dort nachschlagen.

Ein Bezeichner `IssueError` ist in den geprüften Quellen nicht belegt `(unverifiziert)` — Muster ist `ir.async_create_issue`.

Geprüfte Grundlage ist die IQS-Gold-Regel `repair-issues` (Stand 2026-12-13): sie nennt
`ir.async_create_issue(...)` mit `ir.IssueSeverity.ERROR` und einen Pflicht-`translation_key`
— keinen eigenen Bezeichner für Fehlerzustände im Repairs-Pfad. Wer einen solchen Namen in
Code oder Doku findet, prüft ihn gegen die HA-Quelle, bevor er ihn als Vertrag übernimmt.

## Release-Naming-Best-Practice

Verbindliches Naming für Tags, `manifest.version` und GitHub-Releases — ergänzt die
eisernen Regeln Releases um Format- und Lifecycle-Details. HACS leitet die Version aus
dem Tag des letzten echten GitHub Releases ab und vergleicht Versionen mit
AwesomeVersion (PEP-440), nicht per String-Parsing — Formatfehler führen zu
`Invalid version` bzw. kaputter Update-Erkennung.

| Regel | Begründung | Fehlerklasse bei Verstoß |
|---|---|---|
| Stable-Tags als `vMAJOR.MINOR.PATCH`; der `v`-Prefix gehört **nur** in den Tag | `v1.2.3` ist Tag-Konvention, keine Semantic Version | `v` in `manifest.version` → `Invalid version` (hassfest/HACS-Validation) |
| `manifest.version` = bare SemVer **ohne** `v`, exakt dem Tag-Suffix entsprechend (`v1.2.3` ↔ `"version": "1.2.3"`) | Release-Asset und Integrations-Selbstauskunft müssen zeichenidentisch sein; Versionsvergleiche laufen über AwesomeVersion (PEP-440) | Abweichung → installierte Version meldet Alt-Stand; Sortier-/Update-Erkennung kaputt |
| Beta-/Pre-Release-Tags als `vX.Y.Zb<N>` (z.B. `v1.3.0b0`) und das GitHub-Release als **pre-release** flaggen; `manifest.version` entspricht exakt dem Tag-Suffix (`v1.3.0b0` ↔ `"version": "1.3.0b0"`) | PEP-440-Beta-Suffix `b<N>` sortiert korrekt vor dem Stable-Release; HACS 2.0 liefert Pre-Releases nur über die `switch.<repo>_pre_release`-Entity (default OFF) aus | Beta ohne pre-release-Flag → alle User bekommen die Beta via Update-Check |
| Promotion beta→stable = neuer Release (`v1.3.0`), nie den Tag mutieren; Tags/Releases sind immutable — nie verschieben, löschen, wiederverwenden | HACS cacht Versionen; verschobene/gelöschte Tags bleiben in bestehenden Installationen referenziert | Tag-Reset/Mutation → User bleiben auf Alt-Stand; Update-Check findet die Version nicht mehr |
| Release-Notes-Mindeststruktur: Summary + ✨ New features + 💥 Breaking changes (je mit Migration-Hinweis; Breaking-Notes sind bei MAJOR Pflicht wegen der Migrator-Regel) + Full-Changelog-Link; optional zusätzlich `CHANGELOG.md` | HACS zeigt die letzten Releases in der Update-Auswahl; User entscheiden anhand der Notes über das Update | Fehlende Breaking-Notes → User aktualisieren ohne Migrationshinweis; Setup bricht beim Update |
| SemVer-Disziplin: MAJOR = Breaking, MINOR = Feature, PATCH = Fix; `unique_id`-/Entity-Änderungen sind **immer** breaking → MAJOR; eine MINOR-Version mit Breaking Entity-ID-Änderung ist nur als bewusste, in den Release-Notes begründete Ausnahme zulässig; `v0.x` nicht ohne Hinweis als „stabil" deklarieren | Entity-Änderungen erzeugen bei HA neue Entity-IDs (eiserne Regel Entities) — für Bestands-User zwingend Breaking | Entity-Änderung als MINOR/PATCH → User verlieren stillschweigend Entities und Automatisierungen |

Quellen:

- <https://hacs.xyz/docs/publish/start> — „If the repository uses GitHub releases, the tag name from the latest release is used to set the remote version. Just publishing tags is not enough, you need to publish releases."
- <https://hacs.xyz/docs/use/entities/switch> — HACS 2.0 Pre-Release-Mechanik (GitHub pre-release-Flag → `switch.<repo>_pre_release`, default OFF); Beispiel-Tags `v1.0.0`, `v2.0.0b0`
- <https://developers.home-assistant.io/docs/versioning> — HA nutzt PEP-440-Suffixe (`b<N>` für Betas); Versionsvergleich via AwesomeVersion, kein String-Parsing
- <https://semver.org/#is-v123-a-semantic-version> — FAQ: `v1.2.3` ist keine Semantic Version (der `v`-Prefix ist reine Tag-Konvention)
- <https://github.com/hacs/integration/releases> — Vorbild für die Release-Notes-Struktur (What's Changed / ✨ New features / 💥 Breaking changes / Full Changelog)

## Publish-Checkliste (vor dem ersten Store-Release)

HACS nimmt ein Repository nur auf, wenn die Meta-Ebene stimmt — unabhängig von der
Code-Qualität der Integration. Pflicht ist, was der HACS-Validator prüft; Komfort ist,
was nur die Store-Seite hübscher macht.

- [ ] **Repo-Description gesetzt** — Pflicht: GitHub-Feld `description` ausfüllen.
      Repositories ohne Description werden vom HACS-Validator abgelehnt.
- [ ] **Repo-Topics gesetzt** — Pflicht: GitHub-Feld `topics` füllen (üblich:
      `home-assistant`, `hacs`, `integration`, `custom-component`). Ohne Topics wird
      das Repository ebenfalls abgelehnt.
- [ ] **`brand/icon.png` vorhanden** — Pflicht: entweder lokal unter
      `custom_components/<domain>/brand/icon.png` **oder** als Listung im
      [brands-Repo](https://github.com/home-assistant/brands). HACS prüft **nur die
      Existenz** von `icon.png`; die 256×256/512×512-Vorgabe ist
      brands-Repo-Spezifikation, kein HACS-Check.
- [ ] **Echtes GitHub Release, nicht nur Tag** — die beiden Doku-Stellen widersprechen
      sich: `hacs.xyz/docs/publish/integration/` nennt Releases „preferred but not
      required", `hacs.xyz/docs/publish/include/` verlangt mindestens ein Release für
      die Store-Aufnahme. Für die Aufnahme gilt die strengere Lesart: Release anlegen
      (Tag-Format und Pre-Release-Flag: Abschnitt Release-Naming-Best-Practice).
- [ ] **`iot_class` nicht in `hacs.json`** — gehört ausschließlich ins `manifest.json`
      (eiserne Regel, Abschnitt `manifest.json` oben).
- [ ] **`manifest.json`-Pflichtfelder vollständig** — mindestens `domain`,
      `documentation`, `issue_tracker`, `codeowners`, `name`, `version` (hassfest).
- [ ] **OSI-Lizenz im Repo** — Pflicht für die Aufnahme; `LICENSE` im Repo-Root.
- [ ] **Issues enabled und Repo aktiv** — Pflicht: das Repository muss erreichbar und
      die Issue-Funktion eingeschaltet sein.
- [ ] **`my.home-assistant.io`-Badge im README** — Komfort, **keine** Anforderung.
      Erzeugt einen „Add to my Home Assistant"-Link für die Installation.

Quellen der Checkliste (Abruf 2026-12-13): <https://hacs.xyz/docs/publish/integration/>,
<https://hacs.xyz/docs/publish/include/>,
<https://raw.githubusercontent.com/home-assistant/brands/master/README.md>.

## Meta-Dateien-Skelett (händisch anlegen — kein Generator)

Die Skelette sind Vorlagen zum Abtippen und ans Projekt anzupassen. Es gibt keinen
Generator — Dateien nicht blind übernehmen.

### Verzeichnis-Layout (Auszug)

```
custom_components/<domain>/
├── manifest.json                ← domain, name, version, codeowners, config_flow,
│                                  documentation, issue_tracker, iot_class
├── __init__.py                  ← async_setup_entry / async_unload_entry, runtime_data
├── brand/icon.png               ← Brand-Asset (Pflicht für die HACS-Aufnahme)
├── icons.json                   ← Entity-Icons (i18n)
├── strings.json                 ← Translation-Master
└── translations/{de,en}.json
```

`brand/icon.png` ist **Pflicht** für die HACS-Aufnahme: entweder lokal unter
`custom_components/<domain>/brand/icon.png` **oder** als Listung im
[brands-Repo](https://github.com/home-assistant/brands). Lokal hat ab HA 2026.3
Vorrang. HACS prüft **nur die Existenz** von `icon.png`; die 256×256/512×512-Vorgabe
ist brands-Repo-Spezifikation, kein HACS-Check. Weitere Assets (`logo.png` u.ä.) sind
optional. Im brands-Repo ist `custom_integrations/<domain>/` **legacy** (Core nutzt
`core_integrations/<domain>/`) — neue Listings dort nicht mehr anlegen.

### `hacs.json` (Repo-Root)

```json
{
  "name": "Human readable integration name",
  "render_readme": true,
  "homeassistant": "2024.1.0",
  "hide_default_branch": true,
  "country": "DE",
  "persistent_directory": "my_integration",
  "zip_release": true,
  "filename": "my_integration.zip"
}
```

`name` ist Pflicht. `homeassistant` = unterstützte HA-Minimalversion.
`render_readme` ist **schema-akzeptiert, aber undokumentiert** — HACS liest den Key,
die Publish-Doku führt ihn nicht. Alle übrigen Keys sind **optional, projektabhängig**;
die Beispielwerte oben sind Platzhalter, keine Empfehlung:

| Key | Bedeutung |
|---|---|
| `hide_default_branch` | blendet den Default-Branch in der HACS-Versionsauswahl aus |
| `zip_release` | Release wird als ZIP-Asset verteilt — **nur zusammen mit `filename`** |
| `filename` | Dateiname des ZIP-Assets im Release |
| `country` | Länder-Filter; **String oder Array** von ISO-3166-1-alpha-2 (die HACS-Doku ist hier widersprüchlich) |
| `persistent_directory` | Verzeichnis, das Updates überlebt (nur Integrationen) |

Semantik im Zweifel gegen <https://hacs.xyz/docs/publish/integration/> prüfen, nicht
raten: ein ungültiger Key lässt die HACS-Validierung fehlschlagen.

### `custom_components/<domain>/manifest.json`

```json
{
  "domain": "snake_case_domain",
  "name": "Human readable name",
  "version": "0.1.0",
  "codeowners": ["@your-github-user"],
  "config_flow": true,
  "documentation": "https://github.com/your-org/your-integration",
  "issue_tracker": "https://github.com/your-org/your-integration/issues",
  "iot_class": "cloud_polling",
  "requirements": []
}
```

`iot_class` gehört **nur hierhin**, nie ins `hacs.json`. `version` muss beim Release
dem Git-Tag entsprechen (eiserne Regel Releases).

### Migrations-Rezept: `entry.data` → `entry.options`

Konkretisiert die eiserne Regel „`manifest.VERSION` nur mit registriertem
`async_migrate_entry`-Handler erhöhen" (Tabelle Releases oben) für den häufigsten Fall:
strukturelle Daten bleiben in `entry.data`, editierbare Daten wandern verlustfrei nach
`entry.options`. Worked example: `Popoboxxo/ha-health-o-mat`, `config_flow.py`.

| Version | `entry.data` | `entry.options` |
|---|---|---|
| v1 | alles (inkl. editierbarer Werte) | leer |
| v2 | nur strukturelle Daten (z.B. Host, Domain-Identität) | editierbare Werte (z.B. Schwellwerte, Intervalle) |

```python
# custom_components/<domain>/__init__.py
STRUCTURAL_KEYS = {"host"}  # Beispiel: an das eigene Schema anpassen

async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Migrate an old entry.data layout to the current version."""
    if entry.version == 1:
        new_data = {k: v for k, v in entry.data.items() if k in STRUCTURAL_KEYS}
        new_options = {
            **entry.options,
            **{k: v for k, v in entry.data.items() if k not in STRUCTURAL_KEYS},
        }
        hass.config_entries.async_update_entry(
            entry, data=new_data, options=new_options, version=2
        )
    return True
```

### `custom_components/<domain>/strings.json` (Master) + `translations/{de,en}.json`

Master `strings.json` ist **englisch** (hassfest-Konvention) — der Master trägt die
Identität, allein `translations/*.json` tragen die lokalisierten Anzeigewerte:

```json
{
  "config": {
    "step": {
      "user": {
        "title": "Set up connection",
        "data": { "host": "Host or IP address" }
      }
    },
    "error": { "cannot_connect": "Connection failed" }
  },
  "options": {
    "step": {
      "init": { "data": { "scan_interval": "Update interval (seconds)" } }
    }
  },
  "entity": {
    "sensor": {
      "power": { "name": "Power" }
    }
  },
  "issues": {
    "migration_blocked": {
      "title": "Entity migration blocked",
      "description": "The target entity IDs of {entities} are already taken, so the migration stopped. Rename or delete the conflicting entities and restart Home Assistant."
    }
  }
}
```

Abgeleitet `translations/de.json` (nur Anzeige-Werte; die Identität bleibt im Master).
Der `entity`-Key muss exakt zum `_attr_translation_key` der Entity passen. Der
`issues`-Block wird 1:1 mitübersetzt (gleicher `translation_key`, gleiche
`{placeholders}`) — `title`/`description` sind die Texte, die die Repairs-UI rendert:

```json
{
  "config": {
    "step": {
      "user": {
        "title": "Verbindung einrichten",
        "data": { "host": "Host oder IP-Adresse" }
      }
    },
    "error": { "cannot_connect": "Verbindung fehlgeschlagen" }
  },
  "entity": {
    "sensor": { "power": { "name": "Leistung" } }
  }
}
```

Master ist `strings.json` (englisch); `translations/de.json` und `translations/en.json`
sind abgeleitet und bei jeder Änderung mitzupflegen (hassfest prüft die Konsistenz).
`entity.<platform>.<translation_key>.name` trägt den lokalisierten Anzeigenamen
(z.B. `entity.sensor.power.name` für `_attr_translation_key = "power"`); die
`entity_id` bleibt davon unberührt.

### `custom_components/<domain>/icons.json`

Icon-Translations: das Icon wird je Entity (über den `translation_key`) gesetzt statt
pauschal pro Entity-Klasse — Quelle:
contributors.home-assistant.io/core/quality-scale/rules/icon-translations/ (Stand 2026-12-13).

```json
{
  "entity": {
    "sensor": {
      "power": { "default": "mdi:flash" }
    },
    "number": {
      "threshold": { "default": "mdi:tune", "range": { "min": 0, "max": 100 } }
    }
  }
}
```

`default` ist Pflicht und trägt das Basis-Icon; `state` ist optional und liefert Icons je
Zustand; `range` gilt nur für numerische Entities und pinnt das Icon an den Wertebereich.
Der Key-Pfad ist `entity.<platform>.<translation_key>` — identisch zum
`_attr_translation_key` der Entity.

`icons.json` ist **zusätzlich** zu `strings.json`/`translations/` — kein Ersatz:
`strings.json` trägt Namen und Texte, `icons.json` nur Icons. Die `entity_id` bleibt davon
unberührt.

### `.github/workflows/validate.yml`

```yaml
name: Validate

on:
  push:
    branches: [main]
  pull_request:
  release:
    types: [published]

jobs:
  validate-hacs:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: HACS validation
        uses: hacs/action@main
        with:
          category: integration

  validate-hassfest:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: hassfest validation
        uses: home-assistant/actions/hassfest@master

  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: Install lint tooling
        run: |
          python -m pip install --upgrade pip
          pip install ruff mypy homeassistant
      - name: ruff check
        run: ruff check .
      - name: ruff format
        run: ruff format --check .
      - name: mypy strict
        run: mypy --strict custom_components
```

CI von Tag 1 (eiserne Regel: `hacs/action` + `hassfest`). Der Job `lint` ist Pflicht ab
dem ersten Commit: `ruff check .`, `ruff format --check .` und `mypy --strict` laufen
gegen `custom_components` — Typisierung ist `mypy --strict`, kein zweiter Typer.

### `pyproject.toml` (Lint & Typing)

```toml
[tool.ruff]
line-length = 100
target-version = "py312"

[tool.ruff.lint]
select = ["E", "F", "I", "UP", "B", "ASYNC"]

[tool.mypy]
strict = true
files = ["custom_components/<domain>"]
```

`[tool.ruff]` hält Format und Lint deckungsgleich mit dem CI-Job (`line-length` als
einzige Wahrheit, `target-version` = unterstützte HA-Python-Version). `[tool.mypy]`
schaltet `strict` projektweit; `files` begrenzt die Prüfung auf die Integration, damit
`mypy --strict` ohne Pfadangabe genau dieses Paket prüft. Keine Versionspins im
Snippet: die Tool-Versionen kommen aus der CI-Installation, nicht aus dem Repo.

## Test-Trick: pytest ohne Home-Assistant-Installation

Die Harness-Wahl folgt der Testart — der Fake-Package-Trick unten bleibt für HA-freie
Logik gültig, er wird nicht ersetzt:

| Testart | Harness | Begründung |
|---|---|---|
| HA-freie Logik (Fenster, Serialisierung, Parser) | Fake-Package/Stub über `sys.modules` (Rezept unten) | Kein HA-Import im Spiel, die Tests laufen ohne HA-Installation in Millisekunden |
| Config-Flow / Migration / Repairs | `pytest-homeassistant-custom-component` mit `MockConfigEntry`, `enable_custom_integrations` und `asyncio_mode = auto` | Nur dieser Harness liefert `hass`-Fixture und Entry-Setup; Config-Flow, Migration und Issue-Registry sind ohne ihn nicht testbar |
| E2E (echter HA-Start, UI-Klickpfad) | Dev-Instanz mit installierter Integration | Registry, Store und Recorder spielen nur im echten HA zusammen |

`asyncio_mode = auto` gehört in die `pyproject.toml`/`pytest.ini` des Integrations-Repos,
`enable_custom_integrations` als Fixture in die betroffenen Flow-, Migrations- und
Repairs-Tests.

Reine Logik-Module importieren kein `homeassistant` (Workflow-Schritt 3). Der
Integrations-Code selbst schon — für seine Tests wird HA via Fake-Package in
`sys.modules` geladen, bevor die Integration importiert wird:

```python
# tests/conftest.py
"""Fake-Home-Assistant-Package: pytest läuft ohne echte HA-Installation."""
import sys
from unittest.mock import MagicMock

# Nur greifen, wenn homeassistant wirklich fehlt (echte Installation -> echter Import)
try:
    import homeassistant  # noqa: F401
except ImportError:
    _FAKE_MODULES = [
        "homeassistant",
        "homeassistant.core",
        "homeassistant.config_entries",
        "homeassistant.const",
        "homeassistant.exceptions",
        "homeassistant.helpers",
        "homeassistant.helpers.entity",
        "homeassistant.helpers.entity_platform",
        "homeassistant.helpers.update_coordinator",
        "homeassistant.helpers.storage",
        "homeassistant.helpers.service",
        "homeassistant.helpers.config_validation",
        "homeassistant.util",
        "homeassistant.util.dt",
    ]
    for _mod in _FAKE_MODULES:
        sys.modules.setdefault(_mod, MagicMock())
```

Wichtig:

- **Jedes in der Integration importierte `homeassistant.*`-Sub-Modul** muss in der
  Liste stehen — ein einzelner Fake für `homeassistant` allein genügt nicht, weil
  `from homeassistant.helpers.entity import Entity` das Sub-Modul als eigenes Modul
  im `sys.modules` erwartet. Liste pflegen, wenn neue Imports dazukommen.
- `voluptuous` ist ein pip-Paket ohne HA-Abhängigkeit → echt installieren
  (z.B. in `tests/requirements.txt`), **nicht** faken.
- Die Tests mocken anschließend gezielt `hass`, `coordinator`, `store`; auf der
  Mock-Struktur kann die HA-freie Logik (Fenster, Serialisierung) echte Assertions
  bekommen statt nur Smoke-Tests.

## Debugging-Checkliste: „Es geht nicht"

In dieser Reihenfolge durchgehen:

1. **Alte Entity-Generation?** Device-Ansicht prüfen (nicht nur Entitäten-Liste) —
   verwaiste Alt-Entities sind Post-Release-Alt-Cleanup (Workflow-Schritt 7).
2. **`ModuleNotFoundError: custom_components.<domain>.<platform>`** → Plattform-Datei
   fehlt oder Plattform-Name ≠ Dateiname (eiserne Regel Entities).
3. **`Migration handler not found`** → `manifest.VERSION` ohne registrierten
   Migrator erhöht (eiserne Regel Releases).
4. **Migration nicht gelaufen / Entry lädt nicht?** → Reihenfolge: Registry-Einträge
   des Entries → deren `unique_id`/`entity_id` gegen das erwartete Mapping →
   Entry-`version` + `state` (`recoverable`) → Log auf `MIGRATION_ERROR`. `state`
   zuerst zu prüfen ist immer falsch (Registry ist autoritativ, States/Logs sind
   Sekundärsignale).
5. **HACS zeigt kein Update?** → Echtes GitHub-Release statt nur Tag vorhanden?
   Tag ↔ `manifest.version` synchron? (eiserne Regel Releases).
6. **Setup bricht sofort ab?** → Syntax-/Import-Fehler in EINER Plattform-Datei
   killt die ganze Integration (alle Plattformen teilen den `__init__`-Import).
7. **Services finden nichts / Entry-Zustand fehlt?** → Beide Muster prüfen:
   `entry.runtime_data` (Entry-Zustand, typisiert) gesetzt? Und `hass.data[DOMAIN]` als
   Cross-Entry-Index für Services/Diagnostics gefüllt? (eiserne Regel Architektur).
8. **Unit-Tests grün, aber auf der Instanz falsch?** → Reihenfolge respektiert?
   Logik HA-frei testen; E2E vor Release manuell, HACS-Update-Test erst nach dem
   Release-Dreiklang (Workflow-Schritte 5–7).
