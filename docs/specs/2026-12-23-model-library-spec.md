# Modell-Bibliothek: --update-models Master/Consumer — Spec
> Status: APPROVED (2026-12-23) — Nutzerentscheidungen Q1-Q5 und Freigabeantworten zu OQ-1 bis OQ-4 eingearbeitet

## Problem / Ziel / Nicht-Ziele

Problem (belegt, siehe "Ist-Zustand"):
- `--update-models` ruft `discover_models()` ohne Root-Argument; Root = Framework-Verzeichnis (`scripts/lib/model_discovery.py:908-912`). Im Consumer ist das das Submodul `.agent-meta/` -> der Lauf schreibt `.agent-meta/config/generated/model-registry.json` (`:965-993`) und macht das Submodul dirty.
- Der Opt-in-Hotload (`model-catalog-hotload`) liest `project.yaml` relativ zum Framework-Root (`:828`, `:854`) -> im Consumer wirkungslos.
- Der Admin kennt eine Consumer-Datei `.meta-config/generated/model-registry.json` (`admin-server.py:4431`, `:6744`), die nur der Admin-UI dient, die Framework-Registry komplett ersetzt statt ergaenzt (`:4436-4442` first-wins) und vom Sync/Katalog nicht gelesen wird (`provider_catalog.py:618-620`).
- Admin schreibt Preise (`pricing-overlay.yaml`: `admin-server.py:6688`, `:6921`, `:6976`) und Sperrlisten (`model-curation.yaml`: `:4337-4349`, `:6806`) ueber `resolve_asset` ins Framework-Submodul.

Ziel:
1. Master (`agent_meta_root == project_root`): `--update-models` schreibt die Framework-Registry (ohne host-lokale Provider, s. "Host-lokale Provider") und meldet per Report fehlende/veraltete Tier-Modelle; Tier-Aenderungen bleiben manuell (Q1).
2. Consumer: Framework/Submodul wird NIE beschrieben. `--update-models`, Admin-UI-Preise und Admin-UI-Sperrlisten schreiben ausschliesslich in eine projektlokale Bibliothek.
3. Je Projekt ein Schalter `model-library.source: global | local`:
   - `local` (Default, strikt Opt-in fuer Upstream, Q3): nur die eigene Bibliothek, keine Upstream-Einmischung, per `--update-models` aktualisierbar.
   - `global`: Framework-Modelle gelten; eigene Eintraege aus `project.yaml` gelten zusaetzlich und gewinnen bei gleicher ID (Q5).
4. `agent-meta-manager` kann die Bibliothek erklaeren, verwalten, diagnostizieren und Fehler korrigieren (Zusatzanforderung), im Consumer ohne je ins Framework zu schreiben.

Nicht-Ziele: Aenderung der Tier-Preset-Semantik (`tier-presets`, `provider-tier-overrides` bleiben); neue Fetcher/Provider; Aenderung am Anthropic-Parser/Fallback; automatische Tier-Default-Aenderung durch Discovery (auch nicht im Master); Fix des 0-USD-Preisfehlers opencode-go (anderer Branch, nur Voraussetzung); Auto-Cleanup dirty Submodule.

## Ist-Zustand (path:line)

| Frage | Befund |
|---|---|
| Einstieg | `scripts/sync.py:1057` Flag; `scripts/lib/cli_commands.py:754-758` `discover_models()` ohne Argument, Early-Return vor Config-/Projekt-Aufloesung |
| Liest | OpenRouter (nur `anthropic`), OpenCode-Go-Endpoint, platform.claude.com (Fallback `ANTHROPIC_FALLBACK_MODELS` `model_discovery.py:95`), Katalog-Adapter `runtime`/`provider-api` (`:779-819`), Blacklist `config/model-curation.yaml` (`:703-727`) |
| Schreibt | NUR `config/generated/model-registry.json` (`:965-993`, atomar; Schutz <10 Modelle `:971-989`) und optional Hotload nach `catalog-write-target` (`:841-883`, Gate `model-catalog-hotload: true`) |
| Nicht geschrieben | `config/tier-presets.yaml`, `config/ai-providers.yaml` (`model-tiers`, `free-models`, `preferred-models`), `config/pricing-overlay.yaml`. opencode-go liefert hart `0.0` (`:431-439`); Overlay (`admin-server.py:4469-4470`) ueberschreibt nur bei vorhandenem Eintrag |
| Master/Consumer | `agent_meta_root == project_root` = Self-Hosting (`scripts/lib/config.py:3088-3112`); Admin: `agent_meta_root != root` (`admin-server.py:6734`, `:2915-2927`); `cli_commands.py:878-880` leitet `project_root` aus Config-Pfad ab |
| Projektlokale Mechanismen | `tier-presets` (lokal ueberschreibt global, `delegation_syntax.py:853-861`), `tier-preset`, `provider-tier-overrides`, `model-overrides` (`config.py:2429-2465`), `model-catalog-hotload` (Schema `project-config.schema.json:679`), `default-model-source` (`:670`) |
| Doctor | `sync.py:714` `--doctor`; Health-Checks in `scripts/lib/doctor.py` (Konstanten `HEALTH_*` `:60-63`, `_check_framework_checkout` `:341`, `_check_version_drift` `:448`); Known-Issues-Registry `config/known-issues.yaml` |
| Manager | `agents/1-generic/agent-meta-manager.md` Version `2.2.0`; §8c `--update-models`, §10b-10d Doctor-Triage, §0 Submodule Protection, §3 Bestaetigungspflicht |
| Nicht vorhanden | Lokale Bibliothek mit eigenen Eintraegen; Moduswahl; Sync-Verbraucher der lokalen Registry; lokale Preis-/Sperrlisten-Dateien |

## Design (kleinste vollstaendige Loesung)

### Dateien / Schluessel (alle unter `<project_root>/.meta-config/`)
| Datei | Rolle |
|---|---|
| `generated/model-registry.json` | lokale Bibliothek (Modelle inkl. Preise aus Fetch), committbar, von `--update-models` geschrieben |
| `pricing-overlay.yaml` | lokale Preise (Admin-UI schreibt hierher) |
| `model-curation.yaml` | lokale Sperrlisten (Admin-UI schreibt hierher) |
| `generated/model-library-base.json` | Merge-Basis fuer `--adopt-upstream` |
| `project.yaml: model-library.source` | `global` \| `local`; Default bei fehlendem Schluessel/Block = `local` |
| `project.yaml: model-library.entries` | `[ {id, provider, name?, input_cost_api?, output_cost_api?, context_length?} ]`, handgepflegt, von `--update-models` nie angefasst |

Master hat keine lokale Ebene: Dateien bleiben `config/generated/model-registry.json`, `config/pricing-overlay.yaml`, `config/model-curation.yaml`.

### Master vs. Consumer (ein Helfer)
`model_discovery.resolve_library_target(agent_meta_root, project_root) -> tuple[Path, bool]` = (Zielpfad Registry, is_master). Master: `<root>/config/generated/model-registry.json`; Consumer: `<project_root>/.meta-config/generated/model-registry.json`. `cli_commands._build_context` loest `project_root` (+ Projekt-Config) VOR `--update-models` auf (Autodetect wie `:878-880`). Hotload liest `project.yaml` aus dem PROJEKT-Root (Fix Consumer-No-op).

### Effektive Bibliothek (Merge, niedrig -> hoch, Schluessel `id`)
Modus `local` (Consumer):
1. lokale Registry (+ lokales Preis-Overlay, lokale Sperrliste)
2. `model-library.entries` (gewinnt)
Framework-Registry/-Overlay/-Curation werden NICHT gelesen.

Modus `global` (Consumer):
1. Framework-Registry (+ Framework-Overlay/-Curation)
2. lokale Registry (+ lokales Overlay/Sperrliste) — falls vorhanden
3. `model-library.entries` (gewinnt immer)
(Q5: eigene Eintraege ergaenzen und gewinnen bei gleicher ID.)

Master: Framework-Dateien (Stufe 1); `model-library.entries` im Master-`project.yaml` wirken wie in `global`.

Neu `model_discovery.load_effective_registry(agent_meta_root, project_root, project_config) -> list[dict]`; Verbraucher: `provider_catalog.RegistryAdapter.fetch` (`:618`) und `admin-server._collect_models` (`:4431-4442`, ersetzt first-wins), Preis-Overlay-Laden (`:4395-4470`, `:4632-4686`) und Curation-Laden (`:4337-4349`) lesen dieselbe Aufloesung (`resolve_overlay_paths`). Fehlerpfad: defekte/fehlende Quelle -> naechste Stufe, Warnung, nie Exception.

### Erst-Sync-Seeding (auch Bestandsprojekte)
Consumer im Modus `local` (explizit oder Default) und lokale Registry fehlt: der Sync legt EINMALIG an (Log-Zeile je Datei):
- `.meta-config/generated/model-registry.json` = Kopie der Framework-Registry zum Sync-Zeitpunkt,
- `.meta-config/pricing-overlay.yaml` und `.meta-config/model-curation.yaml` = Kopie der Framework-Dateien (falls vorhanden).
Vorhandene lokale Dateien werden nie ueberschrieben. Schreibort ist ausschliesslich `.meta-config/`; Seeding erfolgt nicht in `--dry-run`/`--validate`. Fehlt auch die Framework-Registry: leere Bibliothek + Warnung (Doctor-Befund), kein Abbruch.
Das Seeding ist keine Upstream-Uebernahme im Sinn von Q3: es friert den Stand ein (heutiges Verhalten bleibt bis zum Seed-Zeitpunkt erhalten), danach kommt kein Upstream mehr.

### Upstream-Uebernahme im Modus `local`
Kein automatischer Pfad. Der Sync nennt die Zahl der Framework-Modelle, die der lokalen Bibliothek fehlen ("upstream model(s) not adopted (model-library.source: local)").
Bewusste Uebernahme (OQ-1):
- Dauerhaft: Moduswechsel auf `global` (kein Datenverlust, lokale Dateien bleiben als Stufe 2).
- Einmalig: `sync.py --update-models --adopt-upstream` importiert Framework-Modelle, -Preise und -Sperrlisten in die lokale Bibliothek, ohne Netzabruf. `model-library.entries` und `source` in `project.yaml` bleiben byte-identisch, das Projekt bleibt `local`.
  - Modelle: Framework gewinnt bei gleicher ID, nur lokal vorhandene Modelle bleiben.
  - Preise/Sperrlisten: 3-Wege-Merge gegen `.meta-config/generated/model-library-base.json` (Stand der letzten Kopie). Vom Nutzer geaenderte oder geloeschte Werte bleiben, unveraenderte folgen dem Framework. Fehlt die Basis, gelten alle lokalen Werte als Nutzerwerte.
  - Im Master und im Modus `global`: Exit 1. Defekte lokale Datei: Exit 1, nichts geschrieben.
Wechsel `global -> local`: lokale Registry fehlt -> Seeding wie oben (aus aktuellem Framework-Stand); lokale Registry vorhanden -> bleibt unveraendert.

### `--update-models` je Modus
- Master: schreibt `config/generated/model-registry.json` (Schutz <10 Modelle bleibt); danach Drift-Report `tier-models-not-in-registry` auf stdout/`--json`: Modell-IDs aus `config/tier-presets.yaml` und `config/ai-providers.yaml` (`model-tiers`, `free-models`, `preferred-models`), die in der frischen Registry fehlen; Exit-Code unveraendert (Report ist Info). Tier-Dateien werden nie geschrieben (Q1).
- Consumer `local`: Live-Fetch (gleiche Fetcher, gleiche Framework-Curation-Logik entfaellt: es gilt die lokale Sperrliste) -> schreibt NUR die lokale Registry; `entries` bleiben unangetastet; Hotload mit Projekt-Root.
- Consumer `global`: Live-Fetch -> schreibt ebenfalls NUR die lokale Registry (Stufe 2, wirkt ueber Framework-Stufe). Das Framework wird nie beschrieben, kein Framework-Upgrade durch den Lauf.
- Guard (alle Consumer-Laeufe): Zielpfad muss unter `project_root` und ausserhalb `agent_meta_root` liegen, sonst Exit 1, nichts geschrieben.

### Host-lokale Provider
Die Adapterquelle `runtime` (`opencode models`) listet, was die CLI DIESES Rechners kennt (Login, lokale Provider wie `strata*`). Der Master-Lauf schliesst sie aus (`_HOST_LOCAL_SOURCES`). `commandcode/*` kommt weiterhin aus dem oeffentlichen Katalog `provider-api:commandcode`; `opencode/*` kam nur aus der Runtime-Abfrage und entfaellt. Im Consumer bleibt `runtime` erlaubt: seine Bibliothek gehoert dem Projekt.

### Fehlende Tier-Modelle (OQ-4)
Modus `local`: Sync-Warnung (eine Zeile) und Doctor-Befund `tier-model-missing`, nie ein Abbruch. Provider, deren `catalog-namespaces` in der Bibliothek nicht vorkommen, werden uebersprungen: Fuer sie gibt es keine Discovery-Quelle.

### Admin-UI (Consumer)
- "Update models" (`_handle_post_models_update` `:6736-6749`): GitHub-Download ersetzen durch denselben CLI-Lauf (`sync_executor._run(["--update-models"])`); `clear_override` (`:6757`) bleibt.
- Preis-Schreibpfade (`:6688`, `:6921`, `:6976`) und Sperrlisten-Pfad (`:6806`, `:4337`): im Consumer Ziel `.meta-config/pricing-overlay.yaml` bzw. `.meta-config/model-curation.yaml` statt `resolve_asset(root,"config")`; im Master unveraendert. Gemeinsamer Helfer `resolve_writable_asset(kind) -> Path`, der im Consumer nie einen Pfad unter `agent_meta_root` liefert.
- UI zeigt/aendert `model-library.source` (Schreiben in `project.yaml` ueber vorhandenen Config-Schreibpfad); Moduswechsel loest Sync-Hinweis, kein Auto-Sync.

### Doctor + agent-meta-manager (Zusatzanforderung)
Doctor: neuer Health-Check `doctor.health.model-library` in `scripts/lib/doctor.py` (neben `HEALTH_*`, Registrierung im Health-Lauf wie `_check_version_drift`). Befunde (nur Consumer, im Master nur Punkt 5):
1. ERROR/WARNING `submodule-dirty`: `git -C <agent_meta_root> status --porcelain -- config/generated config/pricing-overlay.yaml config/model-curation.yaml` nicht leer (Altlast frueherer Laeufe). Suggestion: nach Pruefung `git -C .agent-meta checkout -- <Dateien>`, dann `--update-models` erneut.
2. WARNING `local-library-missing|corrupt|too-small` (Modus `local`, Registry fehlt/defekt/<10 Modelle). Suggestion: Sync (Seeding) bzw. `--update-models`.
3. WARNING `tier-model-missing`: Tier-/Preset-Modell-ID nicht in effektiver Bibliothek (relevant bei `local`, da Tiers dem Framework folgen). Suggestion: `--update-models`, Eintrag in `entries`, oder `model-library.source: global`.
4. INFO `mode-report`: aktiver Modus, Anzahl Modelle je Stufe, Anzahl `entries` mit ID-Kollision (Override aktiv).
5. WARNING (Master) `tier-models-not-in-registry` (Wiederverwendung des Drift-Reports).
`known-issues.yaml`: ein Eintrag fuer Punkt 1 (Bestandsfehler, `fixed-in` = Release dieses Features).

Manager `agents/1-generic/agent-meta-manager.md`: Version `2.2.0` -> `2.3.0` (additiv). Neuer Abschnitt "8d. Model library (local/global)" (Platzhalter `{{AGENT_META_REL_PATH}}` wie §8c) mit:
- Erklaeren: Modi, Dateien, Merge-Reihenfolge, Default `local`, Unterschied Master/Consumer.
- Verwalten: Modus waehlen (`project.yaml`), `--update-models`, eigene `entries` pflegen — alles nur in `.meta-config/`; nie Dateien unter `{{AGENT_META_REL_PATH}}config/` schreiben.
- Diagnostizieren: `sync.py --doctor --json` -> Befunde `doctor.health.model-library` lesen und deuten (§10b).
- Korrigieren: Fix-Rezepte je Befund; jede schreibende Aktion nach §3-Bestaetigung; Folge-Sync real ausfuehren (nicht nur `--validate`).
- §8c anpassen: "rewrites config/generated/model-registry.json" gilt nur im Master; im Consumer lokale Bibliothek.
- §19 Themenindex: Zeile "Modell-Bibliothek -> §8d".
Ausnahme (OQ-3): Der Manager darf veraenderte Submodul-Dateien (Befund 1) zuruecksetzen, nur nach Nutzerbestaetigung UND Sicherung der Werte.

## Interface Contracts
- `scripts/lib/model_discovery.py:discover_models(_project_root: str | None = None, *, output_path: Path | None = None) -> dict` — rueckwaertskompatibel; Zielpfad im Framework bei Consumer -> `SyncError` (Exit 1).
- `scripts/lib/model_discovery.py:resolve_library_target(agent_meta_root: Path, project_root: Path) -> tuple[Path, bool]`.
- `scripts/lib/model_discovery.py:load_effective_registry(agent_meta_root: Path, project_root: Path, project_config: dict) -> list[dict]` — nie raise.
- `scripts/lib/model_discovery.py:resolve_overlay_paths(agent_meta_root: Path, project_root: Path, project_config: dict) -> dict[str, list[Path]]` — Schluessel `pricing`, `curation`; Lesereihenfolge niedrig->hoch.
- `scripts/lib/model_discovery.py:seed_local_library(agent_meta_root: Path, project_root: Path) -> list[Path]` — idempotent, ueberschreibt nie, gibt geschriebene Pfade zurueck; Aufruf aus dem Sync (nicht Dry-Run).
- `scripts/lib/model_discovery.py:tier_models_missing(agent_meta_root: Path, registry: list[dict]) -> list[dict]` — Drift-Report.
- `scripts/lib/cli_commands.py:_build_context` — `--update-models` nach Projekt-Root-Aufloesung; Report-Ausgabe (Master) auch in `--json`.
- `config/project-config.schema.json` — `model-library` {`source` enum[global,local] (Default `local`), `entries[]` (Pflicht id+provider)}; `additionalProperties: false`.
- `scripts/lib/provider_catalog.py:RegistryAdapter.fetch` (`:618`) — nutzt `load_effective_registry`.
- `scripts/admin-server.py:_collect_models`, `_handle_post_models_update`, Preis-/Curation-Handler, neuer Helfer `resolve_writable_asset`.
- `scripts/lib/doctor.py` — `HEALTH_MODEL_LIBRARY = "doctor.health.model-library"`, `_check_model_library(project_root, agent_meta_root, config) -> list[DoctorFinding]`.
- `agents/1-generic/agent-meta-manager.md` — Frontmatter `version: "2.3.0"`, neuer §8d.
- Fehlerpfade: Registry <10 Modelle -> nicht ueberschreiben (bestehend); `source` ungueltig -> Schema-Fehler; Netz-Fehler -> Exit-Code wie bisher.

## Datenfluss
Fetcher (Netz) -> dedupe + Sperrliste (je Modus: Framework-Curation im Master, lokale im Consumer) -> Ziel: Master `config/generated/` | Consumer `.meta-config/generated/` -> `load_effective_registry` (Stufen je Modus) -> Katalog-Adapter / Admin-UI / Doctor -> Modell-Picker. Admin-Preise/Sperrlisten -> `.meta-config/*.yaml` (Consumer) bzw. `config/*.yaml` (Master). Erst-Sync: Framework-Dateien -> (einmalige Kopie) -> `.meta-config/`. Persistenz: Registry-/Overlay-/Curation-Dateien + `project.yaml`.

## Acceptance Criteria
1. Given Master, When `sync.py --update-models`, Then nur `config/generated/model-registry.json` geaendert (Hash vorher/nachher); `tier-presets.yaml`/`ai-providers.yaml` unveraendert — `discover_models`.
2. Given Master und Tier-Modell-ID fehlt in frischer Registry, When `--update-models`, Then Report nennt die ID (`tier-models-not-in-registry`), Exit-Code unveraendert — `tier_models_missing`.
3. Given Consumer mit Submodul, Modus `local` oder `global`, When `--update-models`, Then `git -C .agent-meta status --porcelain` leer und `.meta-config/generated/model-registry.json` geschrieben — `resolve_library_target`.
4. Given Consumer und Zielpfad unter `agent_meta_root`, Then Exit 1, nichts geschrieben.
5. Given Projekt ohne `model-library`-Schluessel, When Sync/`resolve`, Then effektiver Modus = `local`, keine Framework-Registry als Quelle ausser Seed — `load_effective_registry`.
6. Given Consumer `local` ohne lokale Dateien (auch Bestandsprojekt), When erster realer Sync, Then Registry, Overlay und Curation sind aus Framework kopiert (Log-Zeile je Datei); Given Dry-Run/`--validate`, Then nichts geschrieben; Given erneuter Sync, Then Dateien unveraendert — `seed_local_library`.
7. Given `local` und neue Framework-Version mit neuer ID Z, When Sync, Then Z nicht in effektiver Bibliothek, Ausgabe enthaelt "nicht uebernommen"-Zeile.
8. Given `global`, When Framework-Registry enthaelt ID Y, Then Y in effektiver Bibliothek; Given `entries` mit ID Y, Then Eintrag aus `entries` gewinnt (Preis/Name), Framework-Datei unveraendert.
9. Given `local` und `entries` mit ID X und gleiche ID X im Fetch, When `--update-models`, Then `entries` in `project.yaml` byte-identisch und X-Wert aus `entries` effektiv.
10. Given Consumer mit `model-catalog-hotload: true`, When `--update-models`, Then Hotload liest `project.yaml` des PROJEKTS.
11. Given defekte lokale Registry, When `load_effective_registry`, Then Warnung, Fallback auf naechste Stufe (global: Framework; local: nur `entries`), kein Abbruch.
12. Given Admin-UI im Consumer, When Preis oder Sperrliste gespeichert, Then Aenderung steht in `.meta-config/pricing-overlay.yaml` bzw. `.meta-config/model-curation.yaml`, Submodul unveraendert; im Master weiterhin in `config/` — `resolve_writable_asset`.
13. Given Admin-UI im Consumer, When "Update models", Then CLI-Lauf, kein GitHub-Download; `_collect_models` zeigt Modus-Merge.
14. Given Moduswechsel `global -> local` ohne lokale Registry, When Sync, Then Seed aus aktuellem Framework-Stand; mit vorhandener lokaler Registry unveraendert.
15. Given Doctor im Consumer mit dirty Submodul-Altlast, Then Befund `submodule-dirty` mit Suggestion; Given `local` + fehlende Registry, Then `local-library-missing`; Given Tier-ID fehlt, Then `tier-model-missing`; Given gesunder Zustand, Then nur `mode-report` (INFO) — `model_library_findings`.
16. Given `agent-meta-manager`-Template, Then Version `2.3.0`, §8d vorhanden mit Erklaeren/Verwalten/Diagnostizieren/Korrigieren, §8c Master-Hinweis, §19-Zeile, keine Anweisung zum Schreiben unter `{{AGENT_META_REL_PATH}}config/`; generierter Manager (Consumer-Render) enthaelt §8d.
17. Given Projekt ohne `model-library` und ohne Admin-Aktion, Then Sync-Artefakte (generierte Agenten) byte-identisch zu vorher, solange lokale Seed-Kopie = Framework-Stand (Regression).

18. Given `local` und Framework-Aenderungen, When `--update-models --adopt-upstream`, Then Framework-Modelle/-Preise/-Sperrlisten importiert, Nutzerwerte, lokale Modelle und `project.yaml` unveraendert — `adopt_upstream`.
19. Given Master und `runtime`-Adapter liefert host-lokale Modelle, When `--update-models`, Then keines davon in der Framework-Registry — `_HOST_LOCAL_SOURCES`.
20. Given `local` und Tier-ID fehlt, When Sync, Then Warnung, Exit-Code unveraendert.

## Testplan
- `tests/test_model_discovery.py` (erweitern; Master-/Consumer-Fixture mit `.agent-meta/`, Fetcher per monkeypatch): AC 1-4, 9-11, 14.
- Neu `tests/test_model_library_merge.py`: AC 5-8, 17 (Merge-Tabelle je Modus, Default, Seeding inkl. Dry-Run/Idempotenz).
- `tests/test_admin_model_catalog.py`: AC 12-13.
- Neu `tests/test_doctor_model_library.py`: AC 15 (tmp-Git-Submodul-Fixture fuer dirty).
- Schema-Test `model-library` (`source`-Enum, `entries` Pflichtfelder, Default).
- Template-Test (bestehende Template-/Frontmatter-Tests): AC 16, Version-Bump.
- Regression: `python3 scripts/sync.py --validate`, `test_opencode_model_catalog.py`, `test_ui_1609_model_catalog.py`.
- Grober Umfang: ~8 Dateien Code (model_discovery, cli_commands, sync.py/Seeding-Aufruf, provider_catalog, admin-server, doctor, Schema, known-issues) + 1 Template + ~5 Testdateien.

## Entschiedene Fragen + Risiken
- OQ-1: `--update-models --adopt-upstream` ist Teil der Spec (einmaliger, bewusster Import).
- OQ-2: Default `local` ueberall, auch fuer neue Projekte. Bestandsprojekte werden eingefroren (Sync-Hinweis + CHANGELOG).
- OQ-3: Reset im Submodul erlaubt, nur nach Bestaetigung und Sicherung.
- OQ-4: Sync-Warnung + Doctor-Befund, kein Abbruch.
- Risiken: (a) Reihenfolge-Umbau in `cli_commands` (Projekt-Root vor `--update-models`); (b) bestehende Admin-Override-Registry wechselt von "ersetzt" zu "Stufe 2/lokale Bibliothek" (Sync-Hinweis einmalig); (c) Fetch im Consumer liefert opencode-go mit 0 USD bis Fix im anderen Branch (lokales Overlay-Seed kann das fuer lokale Projekte tragen); (d) Dirty-Submodul-Altlast bleibt bis Doctor-Fix; (e) Overlay-Key-Format ist uneinheitlich (`admin-server.py:4686`) — Merge muss beide Formate lesen.

## Umsetzungsnotizen (Abweichungen von den Interface Contracts)
- Pfad-/Merge-/Seed-Logik liegt in `scripts/lib/model_library.py`, nicht in `model_discovery.py`: `provider_catalog` wird von `model_discovery` importiert, sonst entstuende ein Importzyklus.
- `discover_models(..., project_root=, project_config=)` statt `output_path=`: Das Ziel wird immer aus den Wurzeln abgeleitet, ein freier Pfad kann nicht ins Framework zeigen.
- `resolve_overlay_paths` heisst `layer_paths(kind, ...)` und gilt auch fuer die Registry.
- Der Health-Befund erscheint unter `sync.py --health`; `--doctor` meldet den Known-Issue `model-library-submodule-dirty`. Dessen `fixed-in` bleibt `null`: Die Altlast ueberlebt das Upgrade, ein gesetztes Release wuerde den Befund genau dann abschalten.
- Sperrlisten sind im Modus `global` die Vereinigung beider Ebenen; ein vom Framework deaktiviertes Modell laesst sich dort nicht per Admin-UI aktivieren (HTTP 409).
- Ein Framework-Checkout, der selbst Submodul ist, gilt nie als Master (Exit 1).
- Merge-Tests, Discovery und Doctor liegen gemeinsam in `tests/test_model_library.py`.

## Trace-Anker: spec-id: SPEC-model-library-update-models
