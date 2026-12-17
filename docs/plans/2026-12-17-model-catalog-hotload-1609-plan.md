---
plan-id: model-catalog-hotload-1609
pipeline_stages:
  implement: 1   # Stage `implement` (plan-driven) -> T1 der Task-Übersicht; T2..T6 im selben Slot
status: complete
date: 2026-12-17
rev: "1"
spec-id: SPEC-model-catalog-hotload
issue: "#1609"
klasse: L
closes:
  - "#1609"
---

# Model-Catalog Hot-Load (#1609) Implementation Plan

> Status: APPROVED (2026-12-17) — Freigabe durch den User-Auftrag „alle repo issues umgesetzt“; Spec APPROVED.
> Rev. 1 (2026-12-17): Ersterstellung gegen Spec Rev. 3 (`Status: APPROVED (2026-12-17)`).
> Issue: #1609 · Datum: 2026-12-17 · Klassifikation: **L** · Branch: `feat/1609-model-catalog-hotload`
> Basis: Worktree `.tmp/wt-1609`, `VERSION` = `2.0.0-beta.17`.
> **Trace-Anker:** `spec-id: SPEC-model-catalog-hotload`

**Goal:** Einen provider-agnostischen Modell-Katalogpfad (`scripts/lib/provider_catalog.py`) mit
1-h-TTL-Cache, Negativ-Cache (60 s) und explizitem Refresh ohne Neustart einführen; OpenCode als
Union aus models.dev + Runtime + Provider-API (`commandcode`) vollständig abbilden; fehlende
Modelle nur per Projekt-Opt-in (`model-catalog-hotload`) additiv und idempotent in die Projekt-
`opencode.json(c)` schreiben; Discovery/Registry, Admin-Routen/-UI, Fleet-Route/-Kommando und Doku
darauf aufsetzen. Default aus: ohne Opt-in keine Schreibzugriffe.

**Architecture:** Neues Adapter-Modul `provider_catalog.py` (Adapter-Registry, `CatalogEntry`,
`SourceStatus`, `ProviderCatalog`, `CatalogContext`, purer ID-Resolver, `ThreadPoolExecutor` für
Provider-Parallelität, Quellen je Provider sequenziell mit Gesamtbudget 8 s). Neues Writer-Modul
`opencode_model_catalog.py` (Runtime-Probe `opencode models`, JSON-Pointer-State, Format-Guard,
`_set_model_pointer` ohne dotted-path). Admin-Server konsumiert beide über `ModelsService`-Methoden
und zwei neue Routen; `model_discovery` hängt Katalog-IDs additiv an die Legacy-Menge an; Fleet
verschickt nur Summary im Heartbeat und das Kommando `refresh-models`.

**Tech Stack:** Python 3.11 (Stdlib, PyYAML als dokumentierte Ausnahme — ADR 0001), pytest,
`sync.py --validate`, `scripts/consistency-check.py`, `scripts/doc-index-check.py`, HTML/JS-Inline
in `docs/ui/*.html`, YAML/JSON-Schema.

**Spec:** `docs/specs/2026-12-17-model-catalog-hotload-1609-spec.md` (`spec-id: SPEC-model-catalog-hotload`, Rev. 3)

## Plan-Entscheidungen (OQ-Reste, bindend)

- **P1 — `minimumPlan`:** wird als `CatalogEntry.minimum_plan` (String|None) aufgenommen und in
  `_suggestions_from_catalog` als `minimum_plan` mitgegeben; **kein Filter** nach Plan.
- **P2 — OpenCode-Modellobjekt (OQ-2):** minimal `{"name": <display name>}`; `"limit"` nur wenn
  **beide** Werte `context` (aus `context_length`) und `output` (aus dem Katalog ableitbar) vorhanden
  sind; `"cost"` nur wenn **beide** Preise `input` und `output` vorhanden sind; fehlt ein Partner,
  entfällt der jeweilige Block (Probe OpenCode 2.5.1: `{"name": …}` gültig; `limit` braucht
  `context`+`output`, `cost` braucht `input`+`output`).
- **P3 — CLI-Parsing (OQ-3):** `opencode models` zeilenweise; jede Zeile am **ersten `/`** splitten
  (`namespace, raw = line.split("/", 1)`), unparsebare/leere Zeilen (kein `/`, leere Seite,
  führendes Whitespace-Zeichen) skippen; `subprocess.run(..., timeout=timeout)` mit Default 5 s;
  keine Exception nach außen; verwertbare Zeilen → `origin="cli"`.
- **P4 — Registry-Quellmarkierung (OQ-6):** keine neue Quellmarkierung je Registry-Eintrag; bestehende
  Registry-IDs bleiben **verbatim**; Katalog-IDs werden nur additiv angehängt (Dedupe über exakte `id`).

## Global Constraints

- **Default aus = keine Datei-I/O.** Ohne `model-catalog-hotload: true` schreibt kein Pfad; der
  Writer liefert `HotloadResult(enabled=False, written_ids=[])` ohne Dateizugriff.
- **Einheitliches Fehlerformat:** jede Fehlerzeichenkette `"<code>: <message>"` (ohne `message` bei
  reiner Code-Aussage); `ProviderCatalog.error` = `"; "`-Join von `"<source>: <SourceStatus.error>"`.
- **snake_case überall** (Admin-API, Fleet-Wire, UI): `catalog_version`, nie `catalogVersion`.
- **Kein `provider/`-Prefix** pauschal; IDs je Adapter wie IC-2-Tabelle (`anthropic` bare,
  `opencode-go/<raw>`, `commandcode/<raw>`); `CatalogEntry.provider` = Namespace-Slug.
- **Writer schreibt nur kanonisches JSON** (`json.dumps(obj, indent=2, ensure_ascii=False) + "\n"`);
  jeder Format-Abweichungsfall ist ein Skip, nie ein Rewrite; kein automatisches Entfernen (D7).
- **Dotted-path-Verbot:** `_get_path`/`_set_path`/`_delete_path` sehen nie einen Modell-Pointer oder
  Modell-ID; State-Keys sind JSON-Pointer (`~`→`~0`, `/`→`~1`).
- **R-8 Bediener-Invariante:** Hot-Write läuft nur im Admin-/Discovery-Pfad und nie parallel zu einem
  laufenden `sync.py`; Writer liest unmittelbar vor dem Schreiben und schreibt in **einem**
  `write_checked`-Aufruf.
- **Keine neue Abhängigkeit** außer Stdlib + PyYAML; keine `if provider == "Name"`-Verzweigung —
  Auflösung ausschließlich über `catalog-sources`/Adapter-Konfiguration.
- **Netzfreie Tests:** alle Adapter-/Writer-/Fleet-/Admin-Tests laufen mit Fixtures/Monkeypatch,
  kein Live-Request, kein `opencode`-CLI-Zwang (Probe via Fake-`subprocess.run`/`shutil.which`).
- **Kein Worktree-Subagent:** alle Subagenten arbeiten direkt im vorhandenen Worktree
  `.tmp/wt-1609`; `isolation: "worktree"` ist verboten.
- **Test-Kommando:** `python3 -m pytest <dateien> -q --basetemp=/var/tmp/agent-meta-pytest-1609`;
  Abschluss `python3 scripts/sync.py --validate`, `python3 scripts/consistency-check.py`,
  `python3 scripts/doc-index-check.py`.
- **Ein Commit je logischer Scheibe** (siehe „Commit-/PR-Schnitt“), Conventional Commits, Englisch,
  erste Zeile ≤ 72 Zeichen, kein BOM, Tests grün vor dem Commit; Datei-Ownership strikt disjunkt je
  Parallelgruppe.

## File Structure

**Neu:** `scripts/lib/provider_catalog.py` (IC-2: Konstanten, Dataclasses, pure ID-Resolver, Adapter-Registry, `configured_providers`, `sources_for`, `adapter_coverage`, `get_catalog`, `get_all_catalogs`, `refresh`, `clear_cache`; T1) · `scripts/lib/opencode_model_catalog.py` (IC-5: `RuntimeProbeResult`, `HotloadResult`, `probe_runtime`, `resolve_settings_target`, `hotload_provider_models`, `_get_model_pointer`, `_set_model_pointer`; T2) · `tests/test_provider_catalog.py` (AC1/AC3/AC6/AC8; T1) · `tests/test_opencode_model_catalog.py` (AC4/AC8; T2) · `tests/test_fleet_model_catalog.py` (AC7/AC8; T3) · `tests/test_admin_model_catalog.py` (AC1/AC2/AC3/AC6/AC8; T4) · `tests/test_ui_1609_model_catalog.py` (AC5/AC9; T5)

**Geändert:**

- `config/ai-providers.yaml` — IC-1: Root `model-catalog` (`http-timeout`, `total-budget`, `adapters.opencode-runtime`, `adapters.commandcode`), Provider-Keys `modelsdev-slug`, `catalog-sources`, `catalog-namespaces`, `catalog-write-target` (nur Opencode) (T1)
- `scripts/lib/model_discovery.py` — IC-4: `discover_models` Katalog-Ergänzung, `timeout`-Keyword für `fetch_*` (T2)
- `config/project-config.schema.json` — `model-catalog-hotload` (boolean, default false); `templates/configs/project.yaml.example`, `howto/configs/project.yaml.example` — `model-catalog-hotload: false`-Abschnitt (T2)
- `scripts/lib/fleet_protocol.py` — `WRITE_COMMANDS` + `"refresh-models"`, `fleet-command-v1`-Enum, `fleet-status-v1.model_catalog` (additiv, feldweise Limits) (T3)
- `scripts/lib/fleet_client.py` — `build_status` `model_catalog`, `validate_write_args` `refresh-models`, `REMOTE_WRITE_ALLOWLIST` (T3)
- `scripts/fleet-server.py` — `GET /api/model-catalog`, `_command` `refresh-models` (T3)
- `scripts/admin-server.py` — IC-3 (Routen, `ModelsService`-Methoden, Cache-Invalidierung, `_modelsdev_loader`, `_handle_get_model_suggestions`-Union+Docstring, Loader-Timeouts), `PROJECT_WRITABLE_SECTIONS`, `_fleet_write_handlers`-Eintrag (T4)
- `docs/ui/admin-ui.html` — IC-7 (`viewModels` State/Loader/Badges/Button, System-Audit); `docs/ui/fleet-ui.html` — IC-6 Dashboard „Model Catalogs“ + „Refresh models“ (T5)
- `docs/api/admin-ui-reference.md`, `docs/api/fleet-api-reference.md`, `docs/plans/audit-admin-ui-model-loading.md` — AC9; `docs/INDEX.md` — Spec-/Plan-Zeile + Zähler (T5)
- `docs/plans/2026-12-17-model-catalog-hotload-1609-plan.md` — dieser Plan (vor T1; Status in T6)

## Task-Übersicht

| # | Task | Agent | Depends on | Acceptance |
|---|---|---|---|---|
| T1 | Katalog-Kern: `provider_catalog.py` + Config-Vertrag | `senior-developer` | — | AC1, AC3, AC6, AC8 |
| T2 | OpenCode-Writer + Discovery + Opt-in-Config | `senior-developer` | T1 | AC3, AC4, AC6, AC8 |
| T3 | Fleet: Protokoll, Client, Server-Route, Kommando | `senior-developer` | T1 | AC7, AC8 |
| T4 | Admin-Server-Katalogschicht + Fleet-Write-Handler | `senior-developer` | T1, T2, T3 | AC1, AC2, AC3, AC4-Response, AC6, AC8 |
| T5 | Admin-/Fleet-UI + Doku + Index | `developer` | T2, T3, T4 | AC5, AC6-Audit, AC9 |
| T6 | Abschluss: Gesamtsuite, Validierung, Review | `senior-developer` | T5 | AC8, AC9, DoD |

## Ausführungsreihenfolge und Parallelgruppen

1. **T1** zuerst (alle anderen Tasks importieren `provider_catalog` oder dessen Config-Keys).
2. **PG-A = {T2, T3}** parallel nach T1 — Datei-Disjunktheit geprüft:
   - T2: `scripts/lib/opencode_model_catalog.py`, `scripts/lib/model_discovery.py`,
     `config/project-config.schema.json`, `templates/configs/project.yaml.example`,
     `howto/configs/project.yaml.example`, `tests/test_opencode_model_catalog.py`,
     `tests/test_model_discovery.py`
   - T3: `scripts/lib/fleet_protocol.py`, `scripts/lib/fleet_client.py`, `scripts/fleet-server.py`,
     `tests/test_fleet_model_catalog.py`, `tests/test_fleet_protocol.py`, `tests/test_fleet_client.py`
   - Schnittmenge: **leer**. T3 nutzt nur `provider_catalog.get_all_catalogs` (T1) und die IC-6-Typen;
     T2 nutzt nur T1. Kein Task schreibt in die Dateien des anderen.
3. **T4** nach T2 und T3 (einziger Eigentümer von `scripts/admin-server.py`; nimmt IC-3 **und** den
   Fleet-Write-Handler aus IC-6 auf, daher nach T3).
4. **T5** nach T2, T3, T4 (UI konsumiert Admin-Routen und Fleet-Route; Doku referenziert
   Kommando/Config; `docs/INDEX.md` zuletzt, damit Zähler/Zeilen aller neuen Seiten stehen).
5. **T6** Abschluss (volle Suite, Validierung, Review, Plan-Status).

## Tasks

### Task T1: Katalog-Kern `provider_catalog.py` und Config-Vertrag (IC-1, IC-2)

**Files:** Create `scripts/lib/provider_catalog.py`; Modify `config/ai-providers.yaml`; Create `tests/test_provider_catalog.py`
**Interfaces:**
- **Produces:** `LIVE_SOURCES`, `FALLBACK_SOURCES`, `SOURCE_ORDER`, `CACHE_TTL_SECONDS = 3600.0`,
  `ERROR_TTL_SECONDS = 60.0`, `CATALOG_HTTP_TIMEOUT = 5.0`, `CATALOG_TOTAL_BUDGET_SECONDS = 8.0`;
  `CatalogAdapterError(code, message="")`; `is_unanimously_namespaced`,
  `resolve_registry_model_id`; Dataclasses `CatalogEntry`, `SourceStatus`, `ProviderCatalog`,
  `CatalogContext` (Felder exakt IC-2, inkl. `force`, `now`, `exclude_sources`,
  `resolve_registry_id`, `modelsdev_loader`); `CatalogAdapter` Protocol; `register_adapter`,
  `configured_providers`, `sources_for`, `adapter_coverage`, `get_catalog`, `get_all_catalogs`,
  `refresh`, `clear_cache`; fünf Adapter (`modelsdev`, `runtime`, `provider-api`, `registry`,
  `static`); Modul-Hook `_runtime_probe(project_root, provider_config, timeout)` (lazy Import von
  `opencode_model_catalog.probe_runtime`, für T1-Tests monkeypatchbar); Root-Block `model-catalog`
  und Provider-Keys gemäß IC-1-Abdeckungstabelle (9 Provider, nur Opencode `catalog-write-target:
  providers-models`, Opencode-Sources `[modelsdev, runtime:opencode-runtime,
  provider-api:commandcode]`, `catalog-namespaces: [opencode-go, commandcode]`).
- **Consumes:** `config/ai-providers.yaml` (bestehend), `scripts/lib/io.py`
  (`load_json_file(path, on_error="default", default={})`), `scripts/lib/model_discovery.py`
  (`HTTP_TIMEOUT`, `fetch_*` nur als Namen für `timeout`-Durchreichung in T2).
**Depends on:** — · **Parallel:** —

- [x] Step 1: `tests/test_provider_catalog.py` **rot** schreiben:
  - Config-Vertrag: `config/ai-providers.yaml` lädt mit Root-Block `model-catalog` (Geschwister von
    `providers`), `adapters.opencode-runtime`/`adapters.commandcode`; alle 9 Provider haben
    `catalog-sources`/`catalog-namespaces` gemäß IC-1-Tabelle; Provider-Key `model-catalog`
    (KimiCode) bleibt unverändert.
  - `sources_for`: Normalisierung (`runtime:opencode-runtime` → `runtime`, `provider-api:commandcode`
    → `provider-api`, Dedupe erstes Vorkommen, leere/fehlende Liste → `["static"]`, unbekannte
    Adapter-ID → Token entfällt + Provider-`error` enthält `unknown adapter: <id>`).
  - Adapter-Parsing Fixtures ohne Netz: `provider-api`/`commandcode`-Format
    (`id`, `display.label`, `context_length`, `pricing` $/1M als `input_cost`/`output_cost`,
    `reasoningEfforts`, `hidden`, `deprecated`, `minimumPlan`→`minimum_plan`, `aliases`), `hidden`
    und `deprecated` gefiltert; `runtime` via gemocktem `_runtime_probe` → `id=<ns>/<raw>`,
    `provider=<ns>`; `static` aus `model-catalog`/`model-tiers`/`free-models`/`preferred-models`
    (KimiCode 6 IDs → `error is None`; Continue `model-tiers: {}` → `models == []` +
    `error == "static: empty catalog"`); `registry` (Filter `catalog-namespaces`, fehlende Datei →
    `registry unavailable`, kein Namespace → `no registry namespace configured`).
  - `modelsdev`-Adapter: `ctx.modelsdev_loader(force)` wird mit `force=True/False` aufgerufen;
    ohne Loader → nicht in `sources`, `SourceStatus(ok=False, error="adapter not registered")`.
  - ID-Konvention: `resolve_registry_model_id`/`is_unanimously_namespaced` (bare ID → bare;
    alle IDs namensraum-präfixiert → `<slug>/<raw>`; gemischt → bare); `anthropic` bleibt bare,
    `opencode-go` namespaced.
  - Union/Merge: Dedupe über `id`, Preis-Konflikt → modelsdev, `catalog_version ==
    sha256("\n".join(sorted(ids)))[:12]`, `fetched_at = min(ok)`, `stale = OR`, Teilausfall
    (`error` je Quelle `"<code>"` bzw. `"<code>: <message>"`, `ProviderCatalog.error` =
    `"<source>: <error>; ..."`), `source == sources[0]`.
  - Cache: TTL 1 h (`now` injiziert), abgelaufen + Fehler mit Cache → alter Wert `stale=True`,
    Negativ-Cache 60 s, `clear_cache`, `refresh("Unbekannt")` → `ValueError("unknown provider:
    Unbekannt")`.
  - Force: `refresh()` setzt `force=True` und reicht es an `fetch(..., force=True)` durch; kein
    Cache-Read, kein Negativ-Cache-Read, kein stale-Fallback; Fehler lässt Cache unangetastet.
  - Budget/Parallelität: drei Adapter mit künstlichem Sleep je `ctx.timeout` → Antwort <
    `total_budget + 2 s`; erschöpftes Budget → `error="budget exhausted"` für Restquellen;
    `adapter_coverage()` liefert je Provider genau die IC-1-Zeile (`live`, `registry_live`,
    `static_only`, `discovery` `"adapter"|"display-only"|"static-only"`).
- [x] Step 2: Config `config/ai-providers.yaml` erweitern (Root-Block + Provider-Keys; bestehende
  Provider-Keys unverändert; KimiCode-Provider-Key `model-catalog` bleibt).
- [x] Step 3: `scripts/lib/provider_catalog.py` implementieren: Dataclasses/Konstanten, pure
  Resolver, Adapter-Registry + alle fünf Adapter, Merge/Fehlerformat, Cache-TTL/Negativ-Cache,
  `force`-Semantik, `ThreadPoolExecutor(max_workers=min(8, len(providers)))` mit sequenziellen
  Quellen je Provider und `per_fetch_timeout = min(ctx.timeout, verbleibendes_budget)`.
  `runtime`-Adapter ruft ausschließlich `_runtime_probe`; `static`-Adapter liest die vier Keys;
  `registry` nutzt `io.load_json_file(..., on_error="default", default={})`.
- [x] Step 4: `python3 -m pytest tests/test_provider_catalog.py -q --basetemp=/var/tmp/agent-meta-pytest-1609` → grün.
- [x] Step 5: Commit `feat: add provider catalog adapters and config`.

**Acceptance:** AC1 (Feldvertrag `ProviderCatalog`, `source == sources[0]`, beide static-Fälle),
AC3 (ID-Konvention, Union, `hidden`/deprecated-Filter, Preis-Vorrang, `minimum_plan` bleibt),
AC6 (9-Provider-Abdeckungstabelle), AC8 (Adapter-Parsing, TTL/Negativ-Cache, Force, Teilausfall,
Timeout/Budget als Fixture-Tests).

**Verify:** `python3 -m pytest tests/test_provider_catalog.py -q --basetemp=/var/tmp/agent-meta-pytest-1609`

### Task T2: OpenCode-Writer, Discovery-Anschluss und Opt-in-Config (IC-4, IC-5, D3)

**Files:** Create `scripts/lib/opencode_model_catalog.py`; Modify `scripts/lib/model_discovery.py`;
Modify `config/project-config.schema.json`; Modify `templates/configs/project.yaml.example`;
Modify `howto/configs/project.yaml.example`; Create `tests/test_opencode_model_catalog.py`;
Modify `tests/test_model_discovery.py`
**Interfaces:**
- **Produces:** `RuntimeProbeResult(models, origin, error)`; `HotloadResult(enabled, provider,
  written_ids, skipped_reason, target_file, error)`; `probe_runtime(project_root,
  provider_config, *, timeout=5.0)`; `resolve_settings_target(project_root, provider_config)`;
  `hotload_provider_models(project_root, provider, provider_config, catalogs, *,
  project_config=None, log=None, backup=None)`; `_get_model_pointer(document, namespace, raw_id)`;
  `_set_model_pointer(document, namespace, raw_id, value)`; `discover_models` unveränderte
  Signatur/Rückgabe mit additiver Katalog-Ergänzung; `timeout: float = HTTP_TIMEOUT` an
  `fetch_anthropic_models`/`fetch_openrouter_models`/`fetch_opencode_go_models`; Schema-Key
  `model-catalog-hotload` (`type: boolean`, `default: false`).
- **Consumes:** `provider_catalog` (T1: `CatalogContext`, `get_all_catalogs`, `configured_providers`,
  `ProviderCatalog`, `CatalogEntry`), `scripts/lib/io.py` (`read_json_lenient`,
  `strip_jsonc_comments`, `write_checked`, `load_json_file`), `scripts/lib/isolation.py`
  (`_write_state`, `safe_path`), `scripts/lib/opencode_v2_config.py` (`merge_managed_path`,
  `build_managed_keys`, `opencode_state_path`), `scripts/lib/log.py` (`SyncLog`),
  `scripts/lib/errors.py` (`SyncError`).
**Depends on:** T1 · **Parallel:** PG-A (mit T3)

- [x] Step 1: `tests/test_opencode_model_catalog.py` **rot** schreiben:
  - `probe_runtime` (P3): Fake `shutil.which`/`subprocess.run` mit
    `"opencode-go/kimi-k2.6\ncommandcode/claude-opus-4.9\nbroken-line\n\n"` → zwei Einträge
    `[("opencode-go","kimi-k2.6"),("commandcode","claude-opus-4.9")]`, `origin="cli"`, `error is None`;
    Timeout/`FileNotFoundError` → keine Exception; kein CLI + Projektdatei mit `providers.*.models`
    → `origin="project-file"`; sonst `origin="none"`, `error="no runtime catalog"`;
    Timeout-Default 5 s wird an `subprocess.run(..., timeout=5.0)` übergeben.
  - `resolve_settings_target`: `.json`/`.jsonc` aus `settings_file`, `.yaml`/`.toml` → `None`;
    `mcp-config.committed-file` mit `.json`; fehlende Datei → `None`.
  - `hotload_provider_models` AC4-Kern: Opt-in `False` → `enabled=False`, `written_ids==[]`, keine
    Datei-I/O (Mock-Assertion); kanonische `opencode.json` mit `providers.commandcode.models.claude-opus-4.8`,
    leerem `providers.opencode-go.models`, `providers.other`; fehlende IDs
    `commandcode/claude-opus-4.9`, `commandcode/agent.v2:beta`, `opencode-go/kimi-k2.6` → genau drei
    Schlüssel `["claude-opus-4.9"]`, `["agent.v2:beta"]`, `["kimi-k2.6"]` ohne Namespace-Präfix;
    `claude-opus-4.8` und `providers.other` byte-identisch; zweiter Lauf `written_ids==[]`, Datei
    byte-identisch; Wert-Objekt gemäß P2 (`{"name": …}`, `limit` nur mit `context`+`output`,
    `cost` nur mit `input`+`output`; fehlender Partner → Block entfällt).
  - Block-/Allowlist-/Skip-Fälle: fehlender `providers.opencode-go` →
    `skipped_reason == "provider-block-missing: opencode-go"` und `commandcode` geschrieben; kein
    passender Block → `written_ids==[]`; `catalog-write-target: [providers-models:commandcode]`
    schreibt `opencode-go` nicht; unbekannte Form → `invalid write target: <wert>`; kein Ziel →
    `no write target declared`; Allowlist-Slug ohne `catalog-namespaces` →
    `namespace not configured: <ns>`; `yaml`/`toml` → `unsupported settings format`; keine Datei →
    `no settings file`; `read_json_lenient is None` → `unparseable settings file`; BOM →
    `bom-present`; `//`-Kommentar → `jsonc-comments-present`; Trailing Comma →
    `trailing-comma-present`; nicht-kanonisch → `formatting-not-canonical`; Konflikt mit
    `provider-options.<P>.providers.<ns>` → `provider-owned-by-project-option`; `SyncError` aus
    `write_checked` → `error == "secret-scan-failed: <detail>"`, Datei unverändert.
  - Pointer: `_set_model_pointer`/`_get_model_pointer` mit `/`, `.`, `:` im `raw_id`; State-Key
    `/providers/<ns>/models/<escaped>` (`/`→`~1`, `~`→`~0`, Punkt/Doppelpunkt literal); `_get_path`/
    `_set_path`/`_delete_path` werden nie aufgerufen (Monkeypatch-Assertion auf
    `opencode_v2_config._get_path`/`_set_path`); State-Namespace `model_catalog`.
  - `tests/test_model_discovery.py` **rot** ergänzen: Discovery ruft `get_all_catalogs` mit
    `exclude_sources == {"registry","modelsdev"}` (Monkeypatch-Assertion), kein `modelsdev`-Adapter
    im Discovery-Kontext; bestehende `fetch_*`-Menge bleibt vollständig; Opencode bekommt
    `commandcode/...`/`opencode-go/...` additiv, bestehende IDs verbatim, Dedupe exakt `id`,
    `MIN_MODELS_TO_WRITE`/Blacklist/Normalisierung unverändert; Hot-Write nur bei Opt-in.
- [x] Step 2: `config/project-config.schema.json` um `model-catalog-hotload` (`type: boolean`,
  `default: false`) ergänzen; beide `project.yaml.example` mit kommentiertem `model-catalog-hotload:
  false`-Abschnitt ergänzen.
- [x] Step 3: `scripts/lib/opencode_model_catalog.py` implementieren (Ablauf IC-5 Schritte 1–10,
  JSON-Pointer-State, Format-Guard exakt in der Reihenfolge der Tabelle, `write_checked` mit
  `log or SyncLog()`, `backup` optional, P2-Wertobjekt).
- [x] Step 4: `scripts/lib/model_discovery.py` anpassen: `discover_models` erzeugt `CatalogContext`
  mit `exclude_sources=frozenset({"registry","modelsdev"})`, `resolve_registry_id=None`,
  `modelsdev_loader=None`, ruft `get_all_catalogs` nur für `registry_live`-Provider, hängt
  `CatalogEntry.id`s additiv an; `fetch_*`-Signaturen um `timeout: float = HTTP_TIMEOUT` erweitern
  und `ctx.timeout` durchreichen; Hot-Write-Haken bei Opt-in + `catalog-write-target`.
- [x] Step 5: `python3 -m pytest tests/test_opencode_model_catalog.py tests/test_model_discovery.py tests/test_issue_conventions_schema.py -q --basetemp=/var/tmp/agent-meta-pytest-1609` → grün
  (das Schema-Assert `model-catalog-hotload` mit `type: boolean`/`default: false` steht in
  `tests/test_opencode_model_catalog.py`; `test_issue_conventions_schema.py` sichert, dass der
  Schema-Bestand unverändert valide bleibt).
- [x] Step 6: `python3 scripts/sync.py --validate` → rc 0.
- [x] Step 7: Commit `feat: add opencode model catalog writer and discovery`.

**Acceptance:** AC3 (Runtime-/provider-api-IDs in Discovery nur Opencode), AC4 (Hot-Write
vollständig, inkl. Skips und Allowlist), AC6 (Discovery-Kontext per Monkeypatch belegt, Registry-IDs
verbatim, keine neuen Fetcher), AC8 (Writer-Idempotenz, Pointer-Schlüssel, Format-Guards,
Namespace-Mapping, Opt-in-Gate).

**Verify:** `python3 -m pytest tests/test_opencode_model_catalog.py tests/test_model_discovery.py tests/test_issue_conventions_schema.py -q --basetemp=/var/tmp/agent-meta-pytest-1609`

### Task T3: Fleet-Protokoll, -Client und -Server-Route (IC-6)

**Files:** Modify `scripts/lib/fleet_protocol.py`; Modify `scripts/lib/fleet_client.py`;
Modify `scripts/fleet-server.py`; Create `tests/test_fleet_model_catalog.py`;
Modify `tests/test_fleet_protocol.py`; Modify `tests/test_fleet_client.py`
**Interfaces:**
- **Produces:** `WRITE_COMMANDS` enthält `"refresh-models"`; `fleet-command-v1`-Enum enthält
  `"refresh-models"`; `fleet-status-v1` optionales `model_catalog` (Array, `maxItems 64`) mit
  feldweisen Limits `provider ≤64`, `source ≤64`, `count` Integer ≥0, `fetched_at ≤200`,
  `catalog_version ≤16`; `build_status()` ergänzt `model_catalog` aus
  `provider_catalog.get_all_catalogs` in `try/except`; `validate_write_args` akzeptiert
  `refresh-models` (Args-Objekt mit genau `provider`: `str ≤64` oder `null`); Fleet-Route
  `GET /api/model-catalog[?instance=<id>]` (Dashboard-Token/OIDC, Viewer-Level 2) →
  `{"catalog": [...], "instances": [{"instance_id", "model_catalog": [...]}], "generated_at"}`,
  unbekannte Instanz → `404 unknown_instance`; `_command` akzeptiert `type: "refresh-models"` mit
  Gates in Reihenfolge `403 insufficient_role` → `401 write_reauth_required` → `403
  instance_revoked` → `403 write_disabled` → `409 instance_offline` → `428
  confirmation_required` (Body `{confirm_nonce, expires_in}`); `REMOTE_WRITE_ALLOWLIST` +=
  `"model-catalog-hotload"`; `REMOTE_NEVER_WRITABLE` unverändert.
- **Consumes:** `provider_catalog.get_all_catalogs` (T1), bestehende Fleet-Mechanik
  (`check_write_gates`, `/v1/poll`, `/v1/ack`, `_api`, `_api_principal`, `ERROR_STATUS`),
  `PROJECT_WRITABLE_SECTIONS` (T4).
**Depends on:** T1 · **Parallel:** PG-A (mit T2)

- [x] Step 1: Tests **rot** in `tests/test_fleet_protocol.py`/`tests/test_fleet_client.py`/
  `tests/test_fleet_model_catalog.py`:
  - Schema: `fleet-status-v1` akzeptiert `model_catalog` (optional) und lehnt Felder außerhalb der
    Limits ab (provider 65, source 65, fetched_at 201, catalog_version 17, count -1, 65 Items);
    `fleet-command-v1`-Enum enthält `refresh-models`; unbekannter Kommandotyp weiter abgelehnt.
  - `validate_write_args`: `{"provider": "Opencode"}`, `{"provider": null}` gültig; Extra-Key,
    Nicht-String, String >64, fehlender Key → `invalid_args`.
  - `build_status` mit gemocktem `provider_catalog`: `model_catalog` gefüllt; Exception im Katalog
    bricht Heartbeat nicht (Feld fehlt/leer, Payload valide).
  - Fleet-Route: `GET /api/model-catalog` mit Dashboard-Token/Viewer-Level → `200` mit `catalog`,
    `instances`, `generated_at` je Provider `{provider, source, count, fetched_at, catalog_version}`;
    `?instance=<id>` filtert; unbekannte Instanz → `404 unknown_instance`; unzureichende Rolle → 403.
  - Kommando: `POST` `refresh-models` durch alle Gates (`allow_remote_write: false` → `403
    write_disabled`; Liveness `offline`/`never` → `409 instance_offline`; ohne `confirm_nonce` →
    `428 confirmation_required` mit frischem Nonce; mit gültigem Nonce Zustellung über `/v1/poll`,
    Ack über `/v1/ack`); `put-config` mit `model-catalog-hotload` nur bei Allowlist-Treffer.
- [x] Step 2: `scripts/lib/fleet_protocol.py` erweitern (`WRITE_COMMANDS`, Enums, `fleet-status-v1`-
  Schema rein additiv mit feldweisen Limits).
- [x] Step 3: `scripts/lib/fleet_client.py` erweitern (`build_status` `model_catalog`,
  `validate_write_args`, `REMOTE_WRITE_ALLOWLIST`).
- [x] Step 4: `scripts/fleet-server.py` erweitern (`_api`-Route, `_command`-Annahme);
  bestehende Routen/Gates unverändert lassen.
- [x] Step 5: `python3 -m pytest tests/test_fleet_model_catalog.py tests/test_fleet_protocol.py tests/test_fleet_client.py tests/test_fleet_server.py tests/test_fleet_write.py tests/test_fleet_write_gate.py -q --basetemp=/var/tmp/agent-meta-pytest-1609` → grün.
- [x] Step 6: Commit `feat: add fleet model catalog route and refresh command`.

**Acceptance:** AC7 (Route, Gates, Schema-Enum, Feldlimits, `put-config`-Allowlist), AC8
(Fleet-Tests inkl. Limits, bestehende Fleet-Tests grün).

**Verify:** `python3 -m pytest tests/test_fleet_model_catalog.py tests/test_fleet_protocol.py tests/test_fleet_client.py tests/test_fleet_server.py tests/test_fleet_write.py tests/test_fleet_write_gate.py -q --basetemp=/var/tmp/agent-meta-pytest-1609`

### Task T4: Admin-Server-Katalogschicht und Fleet-Write-Handler (IC-3, IC-6-Handler)

**Files:** Modify `scripts/admin-server.py`; Create `tests/test_admin_model_catalog.py`
**Interfaces:**
- **Produces:** Routen `GET /api/model-catalog[?provider=<Name>]` (`_handle_get_model_catalog`) und
  `POST /api/model-catalog/refresh[?provider=<Name>]` (`_handle_post_model_catalog_refresh`) in
  `_GET_EXACT_ROUTES`/`_POST_EXACT_ROUTES`; `ModelsService._catalog_context(force=False)`,
  `_get_catalog(provider=None)`, `_refresh_catalog(provider=None)`,
  `_suggestions_from_catalog(provider_name)`, `_modelsdev_loader(force)`,
  `_invalidate_models_dev_caches()`; `_resolve_registry_model_id` delegiert an
  `provider_catalog.resolve_registry_model_id`; `PROVIDER_MODELSDEV_SLUGS` bleibt als abgeleitete
  Kompatibilitäts-Fassade aus `modelsdev-slug`; `PROJECT_WRITABLE_SECTIONS` +=
  `"model-catalog-hotload"`; `_load_from_models_dev_api(timeout: float = 30.0)`,
  `_load_models_dev_data(force_refresh: bool = False, timeout: float = 30.0)` reichen Timeout;
  `_handle_get_model_suggestions` Response `{"provider","source","models","catalog":
  {"source","sources","stale","error"?}}` + Docstring auf Union-Semantik umgeschrieben;
  `_fleet_write_handlers()` += `"refresh-models": _fleet_refresh_models_handler` → Ack
  `{provider, source, count, error?}`; Refresh-Response ergänzt `"hotload":
  {"enabled","written_ids","skipped_reason","target_file","error"}`.
- **Consumes:** `provider_catalog` (T1), `opencode_model_catalog.hotload_provider_models` (T2),
  `fleet_client.validate_write_args`/`fleet_protocol` (T3), `model_discovery.discover_models` (T2),
  `ConfigManager._backup`, `_load_models_dev_data`/`_load_from_models_dev_api`/`_load_from_sdk_snapshot`
  (bestehend), `io.read_json_lenient`/`write_checked`.
**Depends on:** T1, T2, T3 · **Parallel:** —

- [x] Step 1: `tests/test_admin_model_catalog.py` **rot** schreiben:
  - AC1: `GET /api/model-catalog` → `200 {"generated_at","providers":[...]}`; je Provider alle
    Felder aus AC1, `source == sources[0]`; `?provider=Opencode` filtert; unbekannter Provider →
    `400 {"error": "unknown provider: <name>"}`; beide static-Fälle (KimiCode gefüllt/`error None`,
    Continue leer/`error == "static: empty catalog"`).
  - AC2: `POST /api/model-catalog/refresh?provider=Opencode` leert `ModelsService._models_dev_cache`
    (gesetzt mit `source: "sdk"`) **und** `provider_catalog`-Cache `(Opencode, modelsdev)`;
    Monkeypatch-Assertion: `_load_from_models_dev_api` aufgerufen, `_load_from_sdk_snapshot`
    **nicht**; `CatalogAdapter.fetch` erhält `force=True`; Antwort `{provider, source, sources,
    count, catalog_version, error?}` mit `source == "modelsdev"`; `POST /api/models-dev/refresh`
    behält Antwortform und leert dieselben zwei Caches; Gegenprobe: `GET /api/model-catalog` ruft
    `_load_from_sdk_snapshot` weiter zuerst.
  - AC3-Integration: Suggestions für Opencode liefern Union inkl. `commandcode/...` (Fixture),
    `hidden`/deprecated gefiltert, `minimum_plan` durchgereicht; leeres Ergebnis → Registry-Fallback;
    Docstring von `_handle_get_model_suggestions` enthält nicht mehr die
    „EXCLUSIVELY … un-mixed results“-Invariante.
  - AC4-Response: Opt-in an → `hotload`-Objekt im Refresh-Response; Secret-Scan-Fehler →
    `hotload.error == "secret-scan-failed: …"` und Datei unverändert; Opt-in aus → `hotload.enabled
    is False`.
  - AC7-Handler: `_fleet_refresh_models_handler({"provider": "Opencode"})` → Ack
    `{provider, source, count, error?}`; Opt-in → Hot-Write aufgerufen; `{"provider": null}` → alle.
  - AC6: `GET /api/model-catalog` liefert `static_only`/`live`/`error` je Provider.
- [x] Step 2: `_load_from_models_dev_api`/`_load_models_dev_data` um `timeout` erweitern
  (Default 30.0) und durchreichen; `_invalidate_models_dev_caches` mit modulweitem
  `threading.Lock` (atomar `_models_dev_cache`/`_models_dev_cache_ts`/`_models_dev_error` +
  `provider_catalog.clear_cache(source="modelsdev")`; Fetch außerhalb des Locks);
  `POST /api/models-dev/refresh` nutzt sie.
- [x] Step 3: `ModelsService`-Methoden implementieren (`_catalog_context`, `_get_catalog`,
  `_refresh_catalog`, `_modelsdev_loader`, `_suggestions_from_catalog`,
  `_resolve_registry_model_id`-Delegation, `PROVIDER_MODELSDEV_SLUGS`-Fassade);
  `_handle_get_model_suggestions` auf Union + `catalog`-Objekt + neuen Docstring umstellen.
- [x] Step 4: Routen in `_GET_EXACT_ROUTES`/`_POST_EXACT_ROUTES` registrieren; Handler
  `_handle_get_model_catalog` (200/400), `_handle_post_model_catalog_refresh` (Refresh + Opt-in-
  Hotload-Haken + `hotload`-Response, Fehler je Provider bleiben 200); `PROJECT_WRITABLE_SECTIONS`
  ergänzen; `_fleet_refresh_models_handler` + `_fleet_write_handlers`-Eintrag.
- [x] Step 5: `python3 -m pytest tests/test_admin_model_catalog.py tests/test_admin_server.py tests/test_admin_tier_presets_update.py -q --basetemp=/var/tmp/agent-meta-pytest-1609` → grün.
- [x] Step 6: Commit `feat: expose model catalog admin routes and fleet handler`.

**Acceptance:** AC1 (Routen/Response/Feldvertrag/400), AC2 (beide Caches, Force, SDK-Gegenprobe,
`/api/models-dev/refresh`-Kompatibilität), AC3 (`source == "modelsdev"`, Suggestions-Union),
AC4-Response (`hotload` inkl. `error`), AC6 (`static_only`/`live`/`error` in API), AC8
(Admin-Routen + `/api/model-suggestions`-Kompatibilität, bestehende Admin-Tests grün).

**Verify:** `python3 -m pytest tests/test_admin_model_catalog.py tests/test_admin_server.py -q --basetemp=/var/tmp/agent-meta-pytest-1609`

### Task T5: Admin-/Fleet-UI, Doku und Index (IC-6-Dashboard, IC-7, AC9)

**Files:** Modify `docs/ui/admin-ui.html`; Modify `docs/ui/fleet-ui.html`;
Modify `docs/api/admin-ui-reference.md`; Modify `docs/api/fleet-api-reference.md`;
Modify `docs/plans/audit-admin-ui-model-loading.md`; Modify `docs/INDEX.md`;
Create `tests/test_ui_1609_model_catalog.py`
**Interfaces:**
- **Produces:** `viewModels`-State um `catalog: null`/`loadCatalog()` erweitert, Aufnahme in
  `Promise.all` bei `:12047`; Provider-Sektion mit Badges aus `sources`, `stale`-Marker, `error`,
  Modellzahl, `catalog_version` (12 Zeichen); Button „↻ alle Provider“ → `await
  api.post("/api/model-catalog/refresh", {})`, danach `loadCatalog()`, `loadRegistry()`,
  `loadModelsDev()`, `render()` ohne Seitenreload, Fehler im Badge; bestehender models.dev-`↻`
  bleibt; `viewSystemAudit` rendert Coverage aus `/api/model-catalog` (`static-only` = Status);
  Datalists (Tier-Overrides/Tier-Presets) ohne neuen Client-Cache (Fetch beim Mount);
  `fleet-ui.html`: Ansicht „Model Catalogs“ (`GET /api/model-catalog` via `apiRequest`) +
  Button „Refresh models“ → `/api/instances/<id>/commands` (`refresh-models`); Doku-Dateien
  beschreiben Routen, Config-Keys (`model-catalog`, `catalog-sources`, `catalog-namespaces`,
  `catalog-write-target`, `model-catalog-hotload`), Kommandotyp `refresh-models`, Fehlerformat;
  `audit-admin-ui-model-loading.md` als „umgesetzt/abgelöst“ markiert; `docs/INDEX.md` führt
  Spec- und Plan-Zeile mit korrekten Zählern.
- **Consumes:** Admin-Routen (T4), Fleet-Route/Kommando (T3), Config-Keys (T1/T2), IC-7-Detail
  (Spec).
**Depends on:** T2, T3, T4 · **Parallel:** —

- [x] Step 1: `tests/test_ui_1609_model_catalog.py` **rot** schreiben (statische HTML/Text-Asserts):
  `admin-ui.html` enthält `loadCatalog`, `catalog: null`, `/api/model-catalog/refresh`,
  „↻ alle Provider“, `catalog_version`, `viewSystemAudit`-Coverage-Bezug; bestehende models.dev-
  Refresh-Aufrufe unverändert vorhanden; `fleet-ui.html` enthält „Model Catalogs“,
  `/api/model-catalog`, `refresh-models`; Doku-Dateien nennen alle fünf Config-Keys, beide
  Admin-Routen, die Fleet-Route, den Kommandotyp und das Fehlerformat `"<code>: <message>"`;
  `docs/plans/audit-admin-ui-model-loading.md` trägt „umgesetzt/abgelöst“; `docs/INDEX.md`
  enthält `specs/2026-12-17-model-catalog-hotload-1609-spec.md` und
  `plans/2026-12-17-model-catalog-hotload-1609-plan.md`.
- [x] Step 2: `docs/ui/admin-ui.html` gemäß IC-7 erweitern (State zuerst, Loader, Promise.all,
  Sektion/Badges, Button, System-Audit; keine client-seitige Provider→Slug-Map).
- [x] Step 3: `docs/ui/fleet-ui.html` gemäß IC-6-Dashboard erweitern.
- [x] Step 4: `docs/api/admin-ui-reference.md`, `docs/api/fleet-api-reference.md`,
  `docs/plans/audit-admin-ui-model-loading.md` nachziehen; `docs/INDEX.md` (Spec- und Plan-Zeile,
  Zähler) aktualisieren.
- [x] Step 5: `python3 -m pytest tests/test_ui_1609_model_catalog.py -q --basetemp=/var/tmp/agent-meta-pytest-1609` → grün.
- [x] Step 6: `python3 scripts/doc-index-check.py` → rc 0; `python3 scripts/consistency-check.py` → keine neuen Findings.
- [x] Step 7: Commit `docs: document model catalog routes and update admin and fleet ui`.

**Acceptance:** AC5 (UI-State/Loader/Badges/Button/Datalists/System-Audit), AC6 (Coverage als
Status), AC9 (alle drei Doku-Dateien, Docstring-Invariante aus T4, Spec-Zeile in `docs/INDEX.md`).

**Verify:** `python3 -m pytest tests/test_ui_1609_model_catalog.py -q --basetemp=/var/tmp/agent-meta-pytest-1609` und `python3 scripts/doc-index-check.py`

### Task T6: Abschluss — Gesamtsuite, Validierung, Review (AC8, AC9, DoD)

**Files:** Modify `docs/plans/2026-12-17-model-catalog-hotload-1609-plan.md` (nur Status/Checkboxen)
**Interfaces:** **Produces:** Gesamt-Verifikation; keine neuen Produkt-Symbole. **Consumes:** alle
Artefakte aus T1–T5.
**Depends on:** T5 · **Parallel:** —

- [x] Step 1: `python3 -m pytest tests/ -q --basetemp=/var/tmp/agent-meta-pytest-1609` → volle Suite grün (keine Regression in Model-/Admin-/Fleet-Tests).
- [x] Step 2: `python3 scripts/sync.py --validate` → rc 0; `python3 scripts/consistency-check.py` → keine neuen Findings; `python3 scripts/doc-index-check.py` → rc 0.
- [x] Step 3: AC1–AC9 gegen die Task-Acceptances durchgehen; fehlende Abdeckung nur als Fix im
  zuständigen Task-File (Ownership beachten) nachziehen und betroffene Tests erneut laufen lassen.
- [x] Step 4: Plan-Checkboxen und `status: complete` setzen; Commit `chore: mark model catalog hotload plan complete`.

**Acceptance:** AC8 (alle neuen Fixture-Tests ohne Netz, bestehende Tests grün), AC9 (Doku
nachgezogen), DoD (Code komplett, Konventionen/Conventional Commits, keine Regressionen).

**Verify:** `python3 -m pytest tests/ -q --basetemp=/var/tmp/agent-meta-pytest-1609 && python3 scripts/sync.py --validate && python3 scripts/consistency-check.py && python3 scripts/doc-index-check.py`

## Commit-/PR-Schnitt

**Ein PR** für #1609 auf Branch `feat/1609-model-catalog-hotload`; **5 logische Commits** in
Ausführungsreihenfolge (Abweichung von der vorgeschlagenen Reihenfolge „catalog core, admin+discovery,
fleet“: `admin-server.py` ist gemeinsamer Eigentümer von Admin-Routen (T4) und Fleet-Write-Handler
(T4), daher landen Admin-Routen und Fleet-Handler zusammen im letzten Feature-Commit; Discovery
hängt an T2):

1. `docs: add model catalog hotload spec and plan` — Spec + dieser Plan (T0)
2. `feat: add provider catalog adapters and config` — T1
3. `feat: add opencode model catalog writer and discovery` — T2
4. `feat: add fleet model catalog route and refresh command` — T3
5. `feat: expose model catalog admin routes and docs` — T4 + T5 (Admin-Server + UI + Doku + Index)

T6 committet nur noch `chore: mark model catalog hotload plan complete` (optional vor Merge).
Commit-Regeln: Conventional Commits, Englisch, erste Zeile ≤ 72 Zeichen, kein UTF-8-BOM; Secret-
Scan läuft über den `pre-commit`-Hook (`python3 scripts/sync.py --scan-staged`). Kein Push/Tag/
Branch-Management durch Entwickler-Rollen — das bleibt beim `git`-Agenten.

## Self-Review

- Jeder Task mappt auf genau eine Rolle (`senior-developer` T1–T4/T6, `developer` T5); jede
  Acceptance referenziert AC1–AC9 und ist per Test oder Kommando messbar.
- Datei-Ownership: T2- und T3-Dateilisten sind disjunkt (PG-A); `scripts/admin-server.py` gehört
  ausschließlich T4, `docs/INDEX.md` ausschließlich T5, der Plan T6 (Status). Keine Datei in zwei
  parallelen Tasks.
- `pipeline_stages: {implement: 1}` zeigt auf T1; alle Tasks laufen im selben Implement-Slot.
- Keine Platzhalter/TBD; P1–P4 lösen die OQ-Reste verbindlich; jede Task nennt konkrete
  pytest-Dateien, Commands und Commit-Message.
- Trace-Anker `spec-id: SPEC-model-catalog-hotload` und `Spec:`-Pfad vorhanden; R-8-Invariante
  (kein paralleler `sync.py`, ein `write_checked`, manueller Rückbau) in Global Constraints
  festgehalten.
