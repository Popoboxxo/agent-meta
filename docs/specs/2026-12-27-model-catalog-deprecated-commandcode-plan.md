# Spec + Umsetzungsplan: models.dev `deprecated` filtern + Modellquellen vereinheitlichen (Admin-UI, Fleet-Server-UI, Discovery)

- **Status:** Proposed (Umsetzungsplan, bereit zur Implementierung)
- **Datum:** 2026-12-27
- **Scope:** agent-meta (Admin-Server, Admin-UI, Fleet-Server-UI, Model-Discovery, Config)
- **Umsetzung:** bewusst in **2 PRs** (aufeinander aufbauend)

## 1. Kontext / Problem

Aktuell gibt es zwei getrennte Modell-Pfade mit Drift:

1. **Admin-UI / models.dev-Pfad** (`scripts/admin-server.py`):
   - lädt models.dev-Katalog (`_load_models_dev_data()`, Cache/SDK-Snapshot/Live-Fetch) und baut Vorschläge (`_suggestions_from_models_dev()`).
   - iteriert Modelle ungefiltert und reicht sie durch — **`status: "deprecated"` wird nicht ausgewertet**.
   - `model-source-preference` (`registry` | `modelsdev`, pro Provider, in `.meta-config/project.yaml`) existiert bereits.
   - `PROVIDER_MODELSDEV_SLUGS` ist hart codiert (Claude/Gemini/Opencode/Copilot).
2. **Discovery/Registry** (`scripts/lib/model_discovery.py`):
   - nutzt **nicht** models.dev, sondern Anthropic-Docs/Fallback + OpenRouter (hart auf `anthropic/*` gefiltert) + OpenCode-Go-Endpunkt.
   - Sichtbarkeit über `config/model-curation.yaml` (`blacklist`/`disabled`), kein `status`-Konzept.
3. **Fleet-Server-UI** (`docs/ui/fleet-ui.html`):
   - hat aktuell keine models.dev-/model-source-Steuerung.

Zusätzlich existiert `commandcode` im models.dev-Katalog, ist in agent-meta aber nicht als Quelle gemappt.

### Live-Evidenz (models.dev, 2026-12-27, read-only)

| models.dev-Provider | total | deprecated | Beispiel |
|---|---:|---:|---|
| `opencode-go` | 56 | 22 | space-bunny, longcat-2.0, hy4-preview |
| `opencode` | 166 | 70 | gemini-3-pro, claude-opus-4-1 |
| `anthropic` | 18 | 2 | claude-opus-4-5, claude-opus-4-5-20251101 |
| `openai` | 41 | 12 | gpt-4o, gpt-4.1-mini, gpt-5.3-codex |
| `google` | 37 | 7 | gemini-2.5-pro, gemini-2.5-flash |
| `moonshotai` | 6 | 3 | kimi-k2.6, kimi-k2.7-code |
| `deepseek` | 4 | 2 | deepseek-v4-flash, deepseek-v4-flash-vision-exp |
| `commandcode` | 91 | 0 | — (vorhanden, nicht verdrahtet) |

## 2. Verbindliche Entscheidungen

1. **Zwei PRs**, aufeinander aufbauend (nicht ein Wurf).
2. **`commandcode` ist nur eine Modell-Quelle**, **kein** agent-meta-Provider.
   - Kein Eintrag in `config/ai-providers.yaml`.
   - Keine model-tiers, keine role-defaults-Zuordnung, keine Rollenauflösung.
   - Nur Mapping/Source-Auswahl/Suggestions/Discovery-Quelle.
3. **Deprecated-Handling:** Einträge mit `status == "deprecated"` werden standardmäßig ausgeblendet, sind aber per **„Veraltete anzeigen“**-Schalter/Flag in **Admin-UI und Fleet-Server-UI** einblendbar (Debug/Kompatibilität).
4. **Beide PRs berücksichtigen Fleet-Server-UI** explizit (keine Admin-only-Lösung).
5. **Keine Verhaltensüberraschung:** bestehende Configs ohne neuen Block verhalten sich wie bisher (abgesehen vom gewollten deprecated-Filter).

## 3. Nicht-Ziele

- Kein Upstream-Fix in Hermes (separates Thema).
- Kein Umbau der Tier-/Rollen-Semantik.
- Kein „commandcode als Provider“ in `config/ai-providers.yaml`.
- Keine Netzabhängigkeit in Unit-Tests.
- Kein stilles Umschalten bestehender Projekt-Defaults.

## 4. Begriffe / Semantik

- **deprecated:** `str(entry.get("status") or "").strip().lower() == "deprecated"`.
- **Nicht deprecated:** fehlender/leerer/unbekannter Status (defensiv als nicht-deprecated behandeln; nie fälschlich verstecken).
- **include_deprecated:** Default `false`. Bei `true` deprecated anzeigen/liefern, aber sichtbar als deprecated markieren.
- **Modell-Quelle (source):** Herkunft von Modellkatalog-Daten (z. B. models.dev:opencode-go, models.dev:commandcode, registry, anthropic-docs, openrouter-anthropic, opencode-go-direct).
- **Provider (agent-meta):** Eintrag in `config/ai-providers.yaml` inkl. Tiers/Rollen-Mapping. `commandcode` ist das NICHT.

## 5. Soll-Spezifikation

### S1 Gemeinsame Filter-/Normalisierungslogik
- Eine gemeinsame Funktion/Modul filtert models.dev-Einträge nach `status`.
- Filter wird von Admin-UI-Backend und (in PR2) Discovery genutzt.
- Keine Mutation von Cache-Payloads.
- Payload für UI enthält Status-Information (`status`, `deprecated`-Bool), damit Badge/Toggle konsistent sind.

### S2 Konfiguration
- Framework-Default + Projekt-Override.
- Projekt überschreibt Framework.
- Bestehendes `model-source-preference` bleibt kompatibel.
- Neues Konfigurationsfeld (PR2) für aktivierte Quellen + `include_deprecated` (global/pro Quelle wie nötig).

### S3 Admin-UI
- Toggle „Veraltete anzeigen“ (Default aus).
- Deprecated-Einträge nur bei aktivem Toggle sichtbar, dann mit Badge.
- commandcode als **Modell-Quelle** sichtbar/auswählbar (nicht als Provider).

### S4 Fleet-Server-UI
- Gleiche Semantik wie Admin-UI.
- Toggle „Veraltete anzeigen“.
- commandcode als Modell-Quelle sichtbar/auswählbar.
- Keine eigene abweichende Filterlogik.

### S5 Discovery
- Nutzt gemeinsame Source-/Filter-Schicht (PR2).
- Frischt/discovered nur aktivierte/benötigte Quellen.
- commandcode kann als Quelle aktiviert werden, ohne Provider zu sein.

## 6. PR 1 (Quick-Fix, sicherer Minimalumfang)

**Branch-Vorschlag:** `fix/model-catalog-deprecated-commandcode`  
**Ziel:** Sofortiger Nutzen ohne Architektur-Umbau.

### 6.1 Lieferumfang

1. Gemeinsamer kleiner Helper `scripts/lib/model_catalog.py`:
   - `model_status(entry) -> str`
   - `is_deprecated_model(entry) -> bool`
   - `filter_modelsdev_models(models: dict, *, include_deprecated=False) -> dict`
   - `filter_modelsdev_provider_node(node: dict, *, include_deprecated=False) -> dict`
   - rein, ohne Mutation, defensiv bei non-dict.
2. `scripts/admin-server.py`:
   - `PROVIDER_MODELSDEV_SLUGS` um commandcode-Quelle erweitern (`commandcode -> commandcode`); Key-Schreibweise konsistent zum UI/Lookup.
   - `_suggestions_from_models_dev(..., include_deprecated=False)` filtert deprecated default.
   - Suggestions-Items um `status`/`deprecated` ergänzen.
   - `_handle_get_models_dev()` akzeptiert `include_deprecated` (query/bool), filtert Ausgabe (nicht Cache).
   - `_handle_get_model_suggestions()` reicht `include_deprecated` durch.
   - commandcode als reine Quelle abrufbar (kein Eintrag in Provider-Liste / kein ai-providers.yaml).
3. `docs/ui/admin-ui.html`:
   - Toggle „Veraltete anzeigen“ (Default aus).
   - Übergibt `include_deprecated` an API.
   - Deprecated-Badge.
   - commandcode als Modell-Quelle auswählbar/sichtbar.
4. `docs/ui/fleet-ui.html`:
   - Toggle „Veraltete anzeigen“ (gleiche Semantik).
   - Falls Modelldaten angezeigt/geladen werden: `include_deprecated` durchreichen + Badge.
   - commandcode als unterstützte/wählbare Modell-Quelle sichtbar (nur Quelle).
5. Tests:
   - `tests/test_model_catalog.py` neu.
   - Erweiterungen in `tests/test_admin_server.py` für Filter, include_deprecated, commandcode-Quelle.

### 6.2 Dateiliste PR 1

- neu: `scripts/lib/model_catalog.py`
- neu: `tests/test_model_catalog.py`
- ändern: `scripts/admin-server.py`
- ändern: `docs/ui/admin-ui.html`
- ändern: `docs/ui/fleet-ui.html`
- ggf. anpassen: `tests/browser/test_models_page.py`

### 6.3 Umsetzungsschritte PR 1

1. **Baseline:** betroffene Tests sammeln (`--collect-only -k "models_dev or model_source or suggestions"`), aktuellem Verhalten bestätigen.
2. **Helper bauen** (`model_catalog.py`) + Unit-Tests.
3. **Backend-Filter** in `_suggestions_from_models_dev` und `_handle_get_models_dev` einbauen; Cache nicht mutieren.
4. **commandcode-Quelle** im models.dev-Mapping/Lookup ergänzen (nur Quelle, nicht Provider).
5. **Admin-UI** Toggle + Badge + commandcode-Quelle.
6. **Fleet-UI** Toggle + Badge/Param-Durchreichung + commandcode-Sichtbarkeit.
7. **Tests/Smoke** ausführen, PR öffnen.

### 6.4 Testplan PR 1

**Automatisiert:**
```bash
python -m py_compile scripts/admin-server.py scripts/lib/model_catalog.py
pytest -q tests/test_model_catalog.py
pytest -q tests/test_admin_server.py -k "models_dev or model_source or suggestions"
```

**Unit-Fälle (Pflicht):**
- deprecated wird default ausgefiltert.
- `include_deprecated=True` liefert deprecated.
- fehlender Status => nicht ausgefiltert.
- `beta`/unbekannt => nicht ausgefiltert.
- Input wird nicht mutiert.
- commandcode-Quelle liefert Suggestions (Fixture).
- Cache bleibt vollständig; nur Response gefiltert.

**Manueller Smoke:**
- Admin-Server starten (Logdatei, nicht Pipe), Readiness per HTTP 200 prüfen.
- `/api/models-dev` ohne Flag: keine deprecated.
- `/api/models-dev?include_deprecated=1`: deprecated vorhanden + markiert.
- `/api/model-suggestions` für commandcode/opencode/anthropic.
- Admin-UI: Toggle aus/an.
- Fleet-UI: Toggle sichtbar und gleiche Semantik.

### 6.5 Akzeptanzkriterien PR 1

- [ ] Default: keine `status==deprecated` in Suggestions und models.dev-Antworten.
- [ ] `include_deprecated=true/1`: deprecated erscheinen markiert.
- [ ] Toggle „Veraltete anzeigen“ in Admin-UI.
- [ ] Toggle/Control in Fleet-UI vorhanden, gleiche Semantik.
- [ ] `commandcode` als models.dev-Quelle nutzbar, ohne `config/ai-providers.yaml`-Änderung.
- [ ] `model-source-preference` rückwärtskompatibel.
- [ ] Curation blacklist/disabled weiterhin wirksam.

### 6.6 Risiken PR 1

- Fleet-UI hat derzeit keinen bestehenden models.dev-Block: Toggle muss an realen Datenfluss oder klaren UI-Block gebunden sein.
- Falsche Namensschreibung bei commandcode darf bestehende Provider-Lookups nicht brechen.
- Filter darf nicht in den Cache schreiben.

## 7. PR 2 (Refactor, gemeinsame Schicht + Config + volle Fleet-UI)

**Branch-Vorschlag:** `refactor/model-source-catalog-unified`  
**Basis:** PR 1 (oder danach auf dessen Stand rebasen)  
**Ziel:** Eine Wahrheit für Quellen/Discovery/Filter + projekt-/frameworkweite Steuerung.

### 7.1 Lieferumfang

1. **Source-Registry / Resolver** (`scripts/lib/model_catalog.py` erweitern oder `scripts/lib/model_sources.py` neu):
   - Framework-Defaults laden.
   - Projekt-Override laden/mergen (Projekt gewinnt).
   - Effektive Config auflösen: `include_deprecated`, enabled sources, source defs.
   - Helper: `filter_modelsdev_payload(...)`, `modelsdev_slug_for(...)`, `iter_enabled_discovery_sources(...)`.
2. **Framework-Default-Config** `config/model-sources.yaml` (neu):
   - bekannte Quellen inkl. `commandcode` (`kind: modelsdev`, `modelsdev_slug: commandcode`, `provider: null`).
   - `commandcode` default disabled (opt-in), da nur Quelle.
   - `defaults.include_deprecated: false`.
3. **Projekt-Override-Schema/Handling**:
   - `.meta-config/project.yaml` kompatibel erweitern (`model-catalog` Block).
   - `PROJECT_WRITABLE_SECTIONS`/Schema/Validation passend erweitern.
4. **Admin-Server**:
   - ersetzt harte Slug-/Source-Listen durch Resolver.
   - neue/erweiterte Endpunkte: `GET/POST /api/model-catalog` (effective + persist).
   - bestehende model-source Endpunkte bleiben kompatibel.
   - models-dev/suggestions nutzen enabled sources + include_deprecated.
5. **Discovery** (`scripts/lib/model_discovery.py`):
   - liest effektive Source-Konfiguration.
   - fragt nur aktivierte Quellen ab.
   - nutzt shared Filter/Normalisierung.
   - unterstützt commandcode als models.dev-Quelle (wenn aktiviert), ohne Provider-Anlage.
   - behält Guards (z. B. MIN_MODELS_TO_WRITE) und klare Warnungen.
6. **Admin-UI**:
   - Panel für Modellquellen (enabled_sources) + Toggle „Veraltete anzeigen“.
   - Persistenz serverseitig.
   - commandcode klar als „nur Modell-Quelle“ markiert.
7. **Fleet-Server-UI**:
   - vollwertige Source-Auswahl + Toggle „Veraltete anzeigen“.
   - gleiche Endpunkte/gleiche Semantik, keine Parallel-Filterlogik.

### 7.2 Vorgeschlagene `config/model-sources.yaml` (Ausgangspunkt)

```yaml
version: 1
defaults:
  include_deprecated: false
sources:
  opencode-go:
    label: "OpenCode Go (models.dev)"
    kind: modelsdev
    modelsdev_slug: opencode-go
    enabled: true
    discovery_adapter: opencode_go_api
  anthropic:
    label: "Anthropic (models.dev / docs)"
    kind: modelsdev
    modelsdev_slug: anthropic
    enabled: true
    discovery_adapter: anthropic_docs
  google:
    label: "Google (models.dev)"
    kind: modelsdev
    modelsdev_slug: google
    enabled: false
  github-copilot:
    label: "GitHub Copilot (models.dev)"
    kind: modelsdev
    modelsdev_slug: github-copilot
    enabled: false
  commandcode:
    label: "CommandCode (models.dev, nur Modell-Quelle)"
    kind: modelsdev
    modelsdev_slug: commandcode
    enabled: false
    provider: null
  openrouter-anthropic:
    label: "OpenRouter (anthropic)"
    kind: discovery_adapter
    enabled: true
```

*Hinweis:* Defaults vor Implementierung gegen bestehendes reales Verhalten abgleichen (keine Regression).

### 7.3 Projekt-Override (Beispiel)

```yaml
model-catalog:
  include_deprecated: false
  enabled_sources:
    - opencode-go
    - commandcode
  source_overrides:
    commandcode:
      enabled: true
model-source-preference:
  Opencode: modelsdev
```

Semantik:
- `model-catalog` fehlt => Framework-Defaults.
- Projekt überschreibt Framework.
- unbekannte Quellen: ignorieren + warnen (kein Crash).
- `commandcode` bleibt Quelle (kein ai-providers-Eintrag).

### 7.4 Umsetzungsschritte PR 2

1. **Resolver + Config-Format** einführen (read-only, rückwärtskompatibel).
2. **Admin-Server** auf Resolver umstellen (Endpoints/Validation/Whitelist).
3. **Admin-UI** auf neuen Endpoint + serverseitige Persistenz umbauen.
4. **Fleet-UI** gleichziehen (volle Source-Auswahl + Toggle, gleiche Endpunkte).
5. **Discovery** auf enabled sources + shared Filter umstellen.
6. **Tests/Smoke** inkl. Discovery-Mocks (Call-Counts) und Config-Precedence.
7. **Doku** (`docs/`/Konfigbeispiel) aktualisieren.

### 7.5 Dateiliste PR 2

- neu/ändern: `scripts/lib/model_catalog.py` (oder `model_sources.py`)
- neu: `config/model-sources.yaml`
- ändern: `scripts/admin-server.py`
- ändern: `scripts/lib/model_discovery.py`
- ändern: `docs/ui/admin-ui.html`
- ändern: `docs/ui/fleet-ui.html`
- ändern: `config/project-config.schema.json` (falls vorhanden)
- ändern: Tests (`tests/test_admin_server.py`, `tests/test_model_catalog.py`, Discovery-Tests)
- ggf. docs: Admin/Fleet/Config-Doku

### 7.6 Testplan PR 2

**Automatisiert:**
```bash
python -m py_compile scripts/admin-server.py scripts/lib/model_discovery.py scripts/lib/model_catalog.py
pytest -q tests/test_model_catalog.py
pytest -q tests/test_admin_server.py -k "models_dev or model_source or suggestions or model_catalog"
pytest -q tests -k "model_discovery or model_catalog"
```

**Pflichtfälle:**
- Precedence: Framework-Default < Projekt-Override.
- `include_deprecated` default false, override true wirkt.
- Nur enabled_sources werden abgefragt (Adapter-Mock call count).
- commandcode enabled => erscheint/merged; disabled => nicht.
- commandcode hat `provider: null`/keine ai-provider-Wirkung.
- Legacy-Projekt ohne `model-catalog` unverändert.
- `model-source-preference` weiterhin gültig.
- Admin-UI und Fleet-UI nutzen gleiche Semantik (mindestens API-Ebene nachweisbar).

**Manueller Smoke:**
- Admin-UI: Quellen togglen, commandcode aktivieren, deprecated-toggle, persistiert nach Reload.
- Fleet-UI: gleiche Checks.
- Discovery Dry-Run/gezielter Lauf mit aktivierten Quellen.

### 7.7 Akzeptanzkriterien PR 2

- [ ] Eine gemeinsame Source-/Filter-Schicht (kein Fleet-Sonderweg).
- [ ] enabled_sources steuert Fetch/Refresh/Discovery.
- [ ] Framework-Default + Projekt-Override (Projekt gewinnt).
- [ ] Admin-UI + Fleet-UI: Source-Auswahl + „Veraltete anzeigen“.
- [ ] commandcode nutzbar als reine Modell-Quelle, nicht in `config/ai-providers.yaml`.
- [ ] Deprecated default aus, Toggle einblendbar.
- [ ] Rückwärtskompatibel ohne `model-catalog`.

### 7.8 Risiken PR 2

- `PROJECT_WRITABLE_SECTIONS`/Schema nicht erweitert => UI-Save fehlschlägt.
- Discovery-Refactor ändert Provider-Mix bei falschen Defaults.
- Fleet-API-Pfad getrennt => versehentliche Parallel-Logik.
- ID-Namespace für commandcode muss konsistent zur Registry-Konvention definiert werden.

## 8. Querschnitt-Checkliste

- [ ] Keine Mutation von Cache-Payloads.
- [ ] `include_deprecated` default überall `false`.
- [ ] `commandcode` niemals in `config/ai-providers.yaml` einfügen.
- [ ] UI-Texte klar: „Modell-Quelle“, nicht „Provider“.
- [ ] Keine internen Hostnamen/IPs in PR-Text/Commits.
- [ ] PR1 mergen/reviewen, PR2 rebasen.

## 9. Handover

- PR1 ist der verbindliche Sofortfix (Filter + Toggle + commandcode-Quelle + Fleet-UI berücksichtigt).
- PR2 liefert die saubere gemeinsame Konfig-/Discovery-Schicht.
- Offene Produktentscheidung nach PR2: ob `commandcode` im Framework-Default aktiviert oder opt-in bleibt (Plan: opt-in, Default disabled).
