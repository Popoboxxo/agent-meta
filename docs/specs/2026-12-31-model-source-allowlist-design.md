# Model Source Allowlist — Design

> Status: Entwurf (2026-12-31)
> Datum: 2026-12-31
> Issue: #1776
> Spec: `docs/specs/2026-12-31-model-source-allowlist-spec.md`
> Klasse: L (Bounded + vorgelagertes Design; F7-Zusatzkriterium: öffentlicher Config-/Schema-Contract betroffen)
> Vorgänger: `docs/specs/2026-12-07-orchestrator-model-routing-spec.md`, `docs/specs/2026-12-26-local-model-routing-spec.md`, `docs/specs/2026-12-29-model-inherit-scope-spec.md`

## 1. Problem und Evidenz (Verified Baseline)

Nach #1774 existiert ein positiver Ausschlussmechanismus (`ignore-tiers`/`ignore-free`/`ignore-preferred`/`ignore-local`), aber kein positiver Einschlussmechanismus: ein Projekt kann nicht sagen „nur lokale Quellen", „nur kostenlose Cloud-Quellen" oder „lokal + kostenlos". Es müsste jede nicht erlaubte Quelle einzeln ignorieren, und neue Quellen (z. B. ein künftiger Pool) wären still erlaubt.

Anker im Stand `origin/main` (`236d4ef`):

- Quellentokens und Scope-Defaults: `scripts/lib/model_resolution.py:34` (`_SOURCE_TOKENS = {free, preferred, local}`), `:147-156` (`_ROUTING_SCOPE_DEFAULTS` inkl. `ignore-tiers`/`ignore-free`/`ignore-preferred`/`ignore-local`), `:172-191` (`resolve_routing_scope`, per-Key-Präzedenz Provider > global > Default).
- Collector-Auflösung: `_collector_entries` `:616-643`, `resolve_model_collectors` `:646-671`, `_active_collector_models` `:674-682`, `has_routing_effective_tiers` `:738-749`.
- Auflösung: `_collector_fallback` `:801-833` (free+preferred, `local` ist nie automatischer Fallback), `_resolve_orchestrator_pin` `:836-894`, `resolve_model` `:897-944`, `_resolve_model_raw` `:1098+`.
- Last-Validierung: `scripts/lib/config.py:2905-2910` (`_ROUTING_IGNORE_FLAGS`), `:2914-2931` (`_ROUTING_PROJECT_KEYS`), `_validate_model_routing` ab `:3659` (Pin-`ignored-source`, Empty-Pool, Security-Pool-Guards, `local-workers.*`-Konflikte).
- Consistency: `scripts/lib/consistency/model_routing.py` (`_IGNORE_SOURCES`, `model-routing.ignore-static`, `model-routing.ignore-dead`, `model-routing.summary`).
- Render/Driver: `scripts/lib/variables.py:641-...` (`_active_pool_sources`, Pool-Block) liest die Collector-`ignore`-Map; `scripts/lib/agent_sync.py:789` (`_MODEL_ROUTING_DRIVER_KEYS`), `:817` (`_model_routing_driven`).
- A2A-Pool-Guard: `scripts/lib/delegation_syntax.py:885-888`, `:929+` (`resolve_model_override`) nutzt dieselbe Collector-`ignore`-Map.
- Admin: `scripts/admin-server.py:8652+` (`_guard_orchestrator_model_routing_write` ruft die CLI-Validatoren), `docs/ui/admin-ui.html:8356-8376` (General-Panel), `:8567-8577` (Provider-Overrides-Panel).
- Nicht Routing-Quellen (Abgrenzung): `config/model-sources.yaml` (Discovery-Quellen wie `models.dev`-Slugs), `scripts/lib/model_catalog.py`, `scripts/lib/model_library.py` (#1609/#1720) sowie `config/pricing-overlay.yaml`/`config/model-curation.yaml` sind Katalog-/Bibliotheks-Schichten. Sie liefern keine Routing-Quelle und werden von diesem Feature nicht verändert.

## 2. Entscheidungen (D1–D8)

| ID | Entscheidung | Begründung |
|---|---|---|
| D1 | **Vier Quellklassen**: `tiers`, `free`, `preferred`, `local` — genau die bestehenden OMR-Pool-Quellen (`_POOL_SOURCES`). | „Quelle" ist im Routing bereits definiert (Collector bzw. Tier-Pfad). Kein `paid`/`cloud` (keine autoritative Klassifikation in der Routing-Schicht; Preise/Kuration sind Katalogmetadaten), kein `all`-Token (abwesend/`null` = unbeschränkt, keine zweite Schreibweise). |
| D2 | **Compile-to-ignore**: Die Allowlist wird in die bestehende `ignore`-Logik kompiliert (`allowed` fehlt → Quelle wird wie `ignore-<src>: true` behandelt). Kein neuer Auflösungspfad. | Ein einziger Enforce-Punkt; free/preferred/local-Fallback, `has_routing_effective_tiers`, Pool-Block, A2A-Guard, `local-delegation`, `local-workers` und die bestehenden Empty-Pool-/Security-Guards wirken automatisch mit. Kein stiller externer Fallback, weil ignorierte Quellen leer sind. |
| D3 | **Provider-Override ersetzt die globale Liste vollständig** (kein Merge), wie `resolve_routing_scope` per Key. `apply-to-orchestrator` wird per Key geerbt (Provider > global > `false`). | Konsistent mit der bestehenden Scope-Mechanik; keine Überraschungs-Union. |
| D4 | **`apply-to-orchestrator` Default `false`**: die Allowlist beschränkt Worker- und Pool-Auflösung; die Orchestrator-eigene Modellauflösung (Stage-0-Pin, Orchestrator-Rolle) bleibt frei. `true` unterwirft Pin/Routing derselben Allowlist. | Issue-Default; der Orchestrator darf ein externes/bezahltes Modell nutzen, während Worker lokal/free laufen. |
| D5 | **Konfliktmodell**: im selben Scope sind `allowed-sources` und jedes `ignore-*`-Key-Signal ein harter Fehler (`allowed-sources.ignore-conflict`); über Scopes hinweg gilt Schnittmengen-Semantik (`effective ignore = explizites ignore OR allowlist-exkludiert`). `local-workers: true` + `local` exkludiert = harter Fehler. `model-override-all` mit ausgeschlossener Quelle = harter Fehler; `model-inherit-main-chat` = Warnung. | Ein Scope = ein Mechanismus (eindeutig, testbar); Cross-Scope bleibt ausdrucksstark (global ignore, Provider-Allowlist). |
| D6 | **D10 Runtime-Instruktionen übersteuern die Allowlist nie**; keine Session-Ausnahme. Die exkludierte Quelle kompiliert zu `ignore-local` → bestehende Ablehnung `ignored-local` im §4b-Vertrag. | Kein `allowed-sources`-Bypass durch Prosa-Instruktionen; kein neuer Prompt-Text, keine neue BC-Ausnahme, keine Golden-Re-Pins. |
| D7 | **Explizite per-Rolle-Literale** (`model-overrides.<P>.<role>`, flaches `model-overrides.<role>`, `tier-overrides.<role>`, `role-defaults.<role>.model`) sind explizite Bindung, keine Quellenwahl: hart nur für `model-override-all` (Blast) und für Quellentokens; klassifizierbare Literale in ausgeschlossenen Pools erzeugen die Consistency-Warnung `model-source-allowlist.literal-override`. | Vermeidet eine Klassifikationspflicht über alle Modellpfade und BC-Brüche; die Warnung macht den Rest sichtbar. |
| D8 | **Enforcement-Punkte**: Last-Validierung (hart, `ERROR … exit 1`), Resolver/Pools (effektive Sicht), Consistency (WARN/INFO), Admin-Pre-Write-Guard (HTTP 400 über dieselbe Validierung), gerenderte Pool-Zeilen (über Collector-`ignore`). **Keine** Harness-/Runtime-Interception; OMR-Freeze bleibt unberührt. | Convention boundary wie im Bestand; ein Dispatch-Parameter oder Handedit außerhalb der Config wird nicht abgefangen (dokumentiert). |

## 3. Quellen-Matrix

| Allowlist-Token | kompiliertes Ignore | Pool/Pfad | Wirkung bei Ausschluss |
|---|---|---|---|
| `tiers` | `ignore-tiers: true` | `model-tiers`/Presets/`model_range`-Pfad | Tier-Auflösung aus; `_collector_fallback` über aktive Collectors; `model_range`-Klemme greift nicht (bestehendes `ignore-tiers`-Verhalten) |
| `free` | `ignore-free: true` | `free-models` | Collector-Fallback/`orchestrator-decides`-Pool ohne free |
| `preferred` | `ignore-preferred: true` | `preferred-models` | Collector-Fallback/`orchestrator-decides`-Pool ohne preferred |
| `local` | `ignore-local: true` | `local-models` | `local`-Token leert, `local-workers`/`local-delegation`/D10-Konflikt bzw. Ablehnung, A2A-Pool ohne local |

Kanonische Modi als Config-Ausdruck (abwesend/`null` = unbeschränkt):

| Modus | `allowed-sources` |
|---|---|
| local-only | `[local]` |
| free-only | `[free]` |
| local+free | `[local, free]` |
| tiers-only | `[tiers]` |
| unbeschränkt | abwesend oder `null` |

## 4. Datenfluss

```
project.yaml               scripts/lib/config.py                 scripts/lib/model_resolution.py
orchestrator.allowed-sources ─► _validate_model_routing (hart) ─► resolve_source_allowlist (pro Provider)
orchestrator.apply-to-orchestrator      │                              │
                                        │                              ▼
                                        │                    resolve_effective_routing_scope
                                        │                    (explizite Ignore OR Allowlist-Exklusion)
                                        │                              │
                                        │                              ▼
                                        │                    resolve_model_collectors
                                        │                    (ignore effektiv + allowlist-Metadaten)
                                        │                              │
        ┌───────────────────────────────┴──────────────────────────────┼───────────────────────────────┐
        ▼                               ▼                              ▼                               ▼
 resolve_model / Pin /            variables.py:                 delegation_syntax.py:          consistency/model_routing.py
 _collector_fallback              _active_pool_sources /        resolve_model_override         (WARN/INFO, Provenienz)
 (Rolle: Worker vs.               Pool-Block (prompt)           (A2A-Pool-Guard)               + admin-server Pre-Write-Guard
  Orchestrator via                                                                               (ruft _validate_model_routing)
  apply-to-orchestrator)
```

## 5. Risiken

| ID | Risiko | Mitigation |
|---|---|---|
| RD1 | Allowlist-Exklusion wird in `ignore-static`/`ignore-dead` als „explizites Ignore-Flag" fehlinterpretiert | Provenienz: `collectors["allowlist"]["excluded"]`; Consistency nutzt für Flag-Findings die expliziten Scope-Flags, für Pool-Findings die effektive Ignore-Map |
| RD2 | `apply-to-orchestrator` und `model-inherit-main-chat`/`model-override-all` überlagern sich unklar | Explizite Matrix in der Spec (AC 10–12); inherit = WARN, override-all klassifiziert = harter Fehler, unklassifiziert = WARN |
| RD3 | `model-inherit-scope` (off\|all\|orchestrator, APPROVED 2026-12-29, noch nicht umgesetzt) ändert die bool-Semantik | Vertrag liest den Inherit-Zustand über einen zentralen Helfer; unter `all` gilt die Shadow-Warnung, unter `orchestrator` bleiben Worker beschränkt (kein Konflikt) |
| RD4 | „local+free" in `static` liefert kein local (kein lokaler Fallback) und wirkt überraschend | Spec-Abschnitt Semantik + Beispiel-Config: local braucht einen lokalen Pfad (`local-workers`, `local`-Override, `local-delegation`, Pin mit `apply-to-orchestrator`); Allowlist fügt nie einen Fallback hinzu |
| RD5 | Prompt-Bytes ändern sich für Projekte mit neuem Key (Pool-Block ohne ausgeschlossene Quellen) | gewollt (neuer Key); ohne Key byte-identisch (BC-Test) |
| RD6 | Zwei Ignore-Mechanismen im selben Scope erzeugen widersprüchliche Konfiguration | Harter Fehler `allowed-sources.ignore-conflict` (D5) |

## 6. Out of scope

- Keine Änderung an `_TIER_SEQUENCE`, `_KNOWN_TIERS`, `config/tier-presets.yaml`, `model_range`-Klemme, `tier_override`-Semantik, `model-tiers`, `model-aliases` (OMR-Freeze, ADR 0010).
- Kein `paid`/`cloud`-Token, kein `all`-Token, keine Modell-ID-Allowlist.
- Keine Katalog-/Bibliotheks-/Discovery-Änderungen (`model_catalog.py`, `model_library.py`, `config/model-sources.yaml`, `--update-models`).
- Keine Harness-/Runtime-Interception, kein Config-Auto-Write zur Laufzeit, keine Änderung an Spawn-Limits/`classify_spawn_class`, keine neuen Prompt-Platzhalter, keine Template-Textänderung, kein Golden-Re-Pin.
- Keine Änderung an `model-inherit-main-chat` (dessen Scope-Enum ist ein eigenes Feature).
