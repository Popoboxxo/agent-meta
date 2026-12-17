# Hot-Load von Provider-Model-Katalogen (#1609) — Spec

> Status: APPROVED (2026-12-17) · `spec-id: SPEC-model-catalog-hotload`
> Issue: #1609 · Datum: 2026-12-17 · Basis: Worktree `feat/1609-model-catalog-hotload`
> Klassifikation: **L** (Katalog-Modul, Adapter, Admin-Routen/UI, Discovery, OpenCode-Writer, Fleet, Tests) — kein Produktivcode.
> Rev. 3: Re-Review `CHANGES_REQUESTED` (4 major, 5 minor, 2 info) eingearbeitet; siehe `## Änderungen Rev.3`.

## Problem / Ziel / Nicht-Ziele

### Problem

Modell-Kataloge erreichen die lauffähige CLI schneller als `agent-meta`: `model_discovery.py:44-49` kennt vier URL-Konstanten (`OPENROUTER_URL`, `OPENCODE_ZEN_URL` `:45` — bewusst ungenutzt, Docstring `:701-702`, `OPENCODE_GO_URL`, `ANTHROPIC_DOCS_URL`), `discover_models(_project_root)` `:697`; `config/ai-providers.yaml` konfiguriert 9 Provider (Claude `:2`, Gemini `:196`, Opencode `:533`, Continue `:777`, Copilot `:862`, Mammouth `:939`, Codex `:1064`, ZCode `:1161`, KimiCode `:1232`); `admin-server.py:195-200` mappt vier davon auf models.dev-Slugs, der SDK-Snapshot-Cache (`:3809-3815`) gilt unbefristet. Provider-eigene Kataloge (inkl. Partner wie `commandcode` unter OpenCode) werden nicht gelesen; `providers.<id>.models` in `opencode.json` wird nicht geschrieben (`templates/configs/OPENCODE.settings-template.json`); Fleet kennt weder Katalog-Route noch Refresh-Kommando (`fleet-server.py:708-723`, `fleet_client.py:80-83`).

### Ziel

1. **Provider-agnostischer Katalogpfad** (`scripts/lib/provider_catalog.py`, NEU): Adapter-Registry (modelsdev, runtime, provider-api, registry, static), Prozess-Cache mit TTL, paralleles Fetching mit Gesamtbudget.
2. **Neustartfreier Refresh** über `GET /api/model-catalog` und `POST /api/model-catalog/refresh` (alle oder `?provider=<Name>`); `POST /api/models-dev/refresh` bleibt kompatibel und invalidiert beide Caches.
3. **OpenCode vollständig**: Union aus models.dev (`opencode-go`) **und** Runtime-/Provider-Katalog (z. B. `commandcode`), IDs nach der bestehenden Registry-Konvention je Quelle, `hidden`/deprecated gefiltert.
4. **Opt-in Hot-Write** fehlender Modelle in den managed Block `providers.<ns>.models` der Projekt-`opencode.json(c)` (idempotent, additiv, nur JSON/JSONC, kein Reformatieren).
5. **Admin-UI**: Katalog-Sektion mit Quelle/Stale je Provider in `viewModels`, „↻ alle Provider“, Datalists ohne Reload.
6. **Discovery/Registry** über dieselben Adapter; nicht live abgedeckte Provider explizit `static_only`.
7. **Fleet**: Read-only-Katalogzusammenfassung + verteilter Refresh-Anstoß.

### Nicht-Ziele

- Keine Änderung an Routing-/Kosten-Entscheidungen, Tier-Auflösung, Preispolitik oder `model-tiers`-Semantik.
- Keine Provider-Neanlage, kein UI-Redesign, kein Hintergrund-Polling (D1), keine Änderung von „SDK primary, API fallback“ im Normalpfad.
- Keine Ablösung bestehender Mechanismen (`model-catalog`, `free-models`, `preferred-models`, Registry-IDs).
- Kein Schreiben in globale Nutzer-Konfigurationen (`~/.config/...`).
- **Kein automatisches Entfernen** hot-geladener Keys (D7, R-8) — Rückbau manuell.

## Interface Contracts

### IC-1 — Config-Vertrag (`config/ai-providers.yaml`, `.meta-config/project.yaml`)

**Root-Block `model-catalog`** — Geschwister von `providers:` auf Dokument-Ebene:

```yaml
model-catalog:
  http-timeout: 5.0      # Sekunden je Einzel-Fetch
  total-budget: 8.0      # Gesamt-Deadline für get_all_catalogs/refresh
  adapters:
    opencode-runtime: {type: runtime, command: opencode}       # command Default "opencode"
    commandcode:
      type: provider-api
      url: "https://api.commandcode.ai/provider/v1/models?view=client"
      namespace: commandcode
      format: opencode-provider-v1   # id, display.label, context_length, pricing ($/1M), reasoningEfforts, hidden, minimumPlan, aliases
```

> **Abgrenzung:** der Provider-Key `model-catalog` (Liste statischer IDs, z. B. KimiCode `ai-providers.yaml:1241-1247`) ist ein **anderer, unveränderter** Key auf Provider-Ebene; der Root-Block liegt eine Ebene höher.

**Provider-Keys:** `modelsdev-slug` (String), `catalog-sources` (Liste), `catalog-namespaces` (Liste von Namespace-/Registry-Slugs), `catalog-write-target` (String **oder** Liste von Strings, IC-5).

**`catalog-sources`-Grammatik** — Token, Priorität = Listenreihenfolge:

| Token | Bedeutung |
|---|---|
| `modelsdev` | models.dev-Katalog über `modelsdev-slug` |
| `runtime:<adapter-id>` | Adapter aus `model-catalog.adapters` mit `type: runtime` |
| `provider-api:<adapter-id>` | Adapter aus `model-catalog.adapters` mit `type: provider-api` |
| `registry` | `config/generated/model-registry.json` (nicht-live Fallback) |
| `static` | statische Listen aus `ai-providers.yaml` (nicht-live Fallback) |

Normalisierung: `sources` = **Basisnamen** in Listenreihenfolge, dedupliziert (erstes Vorkommen gewinnt); `runtime`/`provider-api` verlieren die `<id>`-Suffixe. `<adapter-id>` muss mit passendem `type` existieren, sonst entfällt das Token und der Provider-`error` trägt `unknown adapter: <adapter-id>` (übrige Tokens laufen weiter). Fehlt `catalog-sources` oder ist sie leer → `sources = ["static"]`. `modelsdev-slug` ersetzt die Ableitung von `PROVIDER_MODELSDEV_SLUGS` (`admin-server.py:195-200`); das Dict bleibt als abgeleitete Kompatibilitäts-Fassade.

**Abdeckungstabelle (verbindlich für AC1/AC6/AC8)** — `live` = ≥1 Live-Adapter, `registry_live` = ≥1 Discovery-Adapter (`runtime`/`provider-api`):

| Provider | `modelsdev-slug` | `catalog-sources` | `catalog-namespaces` | `live` | `registry_live` | `static_only` | statische Einträge |
|---|---|---|---|---|---|---|---|
| Claude | `anthropic` | `[modelsdev]` | `[anthropic]` | ja | nein | nein | ja (`model-tiers:138`) |
| Gemini | `google` | `[modelsdev]` | `[google]` | ja | nein | nein | ja (`:475`) |
| Opencode | `opencode-go` | `[modelsdev, runtime:opencode-runtime, provider-api:commandcode]` | `[opencode-go, commandcode]` | ja | ja | nein | ja (`:749`,`:767`,`:772`) |
| Continue | — | `[static]` | — | nein | nein | ja | **nein** (`model-tiers: {}` `:841`) |
| Copilot | `github-copilot` | `[modelsdev]` | `[github-copilot]` | ja | nein | nein | ja (`:924`) |
| Mammouth | — | `[static]` | — | nein | nein | ja | ja (`:1028`) |
| Codex | — | `[static]` | — | nein | nein | ja | ja (`:1135`) |
| ZCode | — | `[static]` | — | nein | nein | ja | ja (`:1211`) |
| KimiCode | — | `[static]` | — | nein | nein | ja | ja (6 IDs, `:1241-1247`) |

`catalog-write-target` setzt **ausschließlich Opencode**; fehlt der Key, ist der Writer für diesen Provider inaktiv (IC-5, Schritt 2).

**Projekt-Opt-in (D3) — nur dieser eine Schalter, kein Provider-Key:** `.meta-config/project.yaml` → `model-catalog-hotload: true|false`, Default `false`; neu in `PROJECT_WRITABLE_SECTIONS` (`admin-server.py:261`) und `config/project-config.schema.json` (`type: boolean`, `default: false`).

### IC-2 — Modul `scripts/lib/provider_catalog.py` (NEU)

```python
LIVE_SOURCES = ("modelsdev", "runtime", "provider-api")
FALLBACK_SOURCES = ("registry", "static")
SOURCE_ORDER = LIVE_SOURCES + FALLBACK_SOURCES     # erlaubte source/sources-Werte
CACHE_TTL_SECONDS: float = 3600.0                  # D1: 1 h je (provider, source)
ERROR_TTL_SECONDS: float = 60.0                    # Negativ-Cache (Muster admin-server.py:5504)
CATALOG_HTTP_TIMEOUT: float = 5.0
CATALOG_TOTAL_BUDGET_SECONDS: float = 8.0

class CatalogAdapterError(Exception):
    def __init__(self, code: str, message: str = "") -> None: ...

def is_unanimously_namespaced(ids: Collection[str], provider_slug: str) -> bool: ...
def resolve_registry_model_id(ids_by_provider: Mapping[str, Collection[str]],
                              provider_slug: str, raw_id: str) -> str: ...

@dataclass(frozen=True)
class CatalogEntry:
    id: str; raw_id: str; name: str
    provider: str                                       # Namespace-/Registry-Slug, NICHT der Framework-Provider
    context_length: int | None = None
    input_cost: float | None = None                     # USD / 1M Tokens
    output_cost: float | None = None
    hidden: bool = False; deprecated: bool = False
    minimum_plan: str | None = None                     # Metadatum (OQ-1), kein Filter
    aliases: tuple[str, ...] = ()

@dataclass
class SourceStatus:
    source: str; ok: bool; stale: bool; count: int
    fetched_at: str; error: str | None = None           # "<code>: <message>", IC-2 „Fehlerformat“

@dataclass
class ProviderCatalog:
    provider: str                  # Framework-Provider, z. B. "Opencode"
    source: str                    # GENAU sources[0] — ein Enum-Wert, nie gejoint
    sources: list[str]             # normalisiert, Prioritätsreihenfolge, dedupliziert
    models: list[CatalogEntry]
    fetched_at: str                # min() der erfolgreichen Quellen, sonst Versuchszeit
    stale: bool                    # OR über alle Quellen
    error: str | None              # Join "<source>: <SourceStatus.error>", s. Fehlerformat
    static_only: bool              # keine Quelle aus LIVE_SOURCES
    live: bool                     # ≥1 Quelle aus LIVE_SOURCES
    registry_live: bool            # ≥1 Quelle aus ("runtime", "provider-api")
    catalog_version: str           # sha256[:12] über sortierte ids
    source_status: list[SourceStatus]

@dataclass
class CatalogContext:
    root: Path; providers_config: Mapping[str, Any]
    project_config: Mapping[str, Any] = field(default_factory=dict)
    timeout: float = CATALOG_HTTP_TIMEOUT; total_budget: float = CATALOG_TOTAL_BUDGET_SECONDS
    force: bool = False                                           # RVW2-03: Refresh-Semantik
    now: float | None = None                                      # Test-Injektion
    exclude_sources: frozenset[str] = frozenset()                 # Discovery: {"registry","modelsdev"}
    resolve_registry_id: Callable[[str, str], str] | None = None  # (slug, raw) -> id
    modelsdev_loader: Callable[[bool], Mapping[str, Any] | None] | None = None  # force -> payload

class CatalogAdapter(Protocol):
    source: str
    def fetch(self, provider: str, ctx: CatalogContext, *, force: bool = False) -> list[CatalogEntry]: ...

def register_adapter(source: str, adapter_id: str, factory: Callable[[dict, str], CatalogAdapter]) -> None
def configured_providers(providers_config) -> list[str]
def sources_for(provider: str, providers_config) -> list[str]
def adapter_coverage(providers_config) -> list[dict[str, Any]]
def get_catalog(provider: str, ctx: CatalogContext) -> ProviderCatalog
def get_all_catalogs(ctx: CatalogContext, providers: Sequence[str] | None = None) -> list[ProviderCatalog]
def refresh(provider: str | None, ctx: CatalogContext) -> list[ProviderCatalog]
def clear_cache(provider: str | None = None, source: str | None = None) -> None
```

**ID-Konventionen je Adapter (RVW-03 / RVW2-02)**

| Adapter | `id` | `provider` (Namespace) | Quelle |
|---|---|---|---|
| `modelsdev` | `ctx.resolve_registry_id(slug, raw)`; ohne Resolver `raw` | `modelsdev-slug` | `ctx.modelsdev_loader(force)` → `_load_models_dev_data` |
| `runtime` | `<namespace>/<raw>` | Adapter-`namespace` | `opencode_model_catalog.probe_runtime` (IC-5) |
| `provider-api` | `<namespace>/<raw>` | Adapter-`namespace` | Adapter-URL, `format: opencode-provider-v1` |
| `registry` | `id` verbatim | `entry["provider"]` | `config/generated/model-registry.json` |
| `static` | verbatim | Provider-Name | `model-catalog`, `model-tiers`, `free-models`, `preferred-models` |

Kein pauschaler `provider/`-Prefix: `anthropic`-Einträge bleiben bare (`claude-fable-5-1`), `opencode-go`-Einträge bleiben `opencode-go/<raw>` (Regressions-AC in AC3/AC8). **`CatalogEntry.provider` ist der Namespace-/Registry-Slug** (`opencode-go`, `commandcode`, `anthropic`) und die alleinige Grundlage des Writer-Zielblocks (IC-5).

**Gemeinsamer ID-Resolver (RVW2-02):** `provider_catalog.resolve_registry_model_id` / `is_unanimously_namespaced` sind **pure** Funktionen (keine I/O, kein Import von `admin-server`) und setzen exakt die Semantik von `ModelsService._resolve_registry_model_id` (`admin-server.py:4153-4190`) um: (1) bare ID existiert → bare; (2) **jede** Registry-ID dieses Slugs ist namensraum-präfixiert → `<slug>/<raw>`; (3) sonst bare. `ModelsService._resolve_registry_model_id` bleibt als dünner Wrapper (Signatur und Verhalten unverändert, `ids_by_provider` weiterhin optional) und delegiert an die pure Funktion; Admin und Discovery nutzen damit dieselbe Implementierung, ohne dass `scripts/lib` den Admin-Server importiert.

**Adapter-Verfügbarkeit je Kontext (RVW2-02):**

| Aufrufer | `modelsdev_loader` | `resolve_registry_id` | `exclude_sources` |
|---|---|---|---|
| Admin-Server (`ModelsService._catalog_context`) | gesetzt (IC-3) | `self._resolve_registry_model_id` | ∅ |
| `discover_models` | **nicht gesetzt** (`None`) | nicht gesetzt | `{"registry", "modelsdev"}` |

Regel: Token ohne verfügbaren Adapter (kein Adapter registriert **oder** `modelsdev` ohne `modelsdev_loader`) erscheint **nicht** in `sources`; die Quelle wird mit `SourceStatus(ok=False, error="adapter not registered")` geführt. `exclude_sources` entfernt die Quelle dagegen vollständig (kein `source_status`-Eintrag, keine Fehlermeldung).

**`registry`-Adapter (RVW-09, nicht-live):** liest `config/generated/model-registry.json` über `io.load_json_file(path, on_error="default", default={})` (Muster `model_discovery.py:779`), kein Cache; Filter `entry["provider"] ∈ catalog-namespaces`, ohne diesen Key `[modelsdev-slug]`, ohne beides `[]` + `error="no registry namespace configured"`; Datei fehlt/kaputt → `[]` + `error="registry unavailable"`. **Kein Selbstbezug:** `discover_models` ruft `get_all_catalogs` mit `exclude_sources` auf (IC-4). `static_only` wird durch `registry` nicht aufgehoben (`registry ∉ LIVE_SOURCES`).

**`static`-Adapter:** liest `model-catalog`, `model-tiers`, `free-models`, `preferred-models`, dedupliziert; leere Menge → `models: []` + `error="empty catalog"` (nie stilles `[]` ohne Grund). Nicht-leere Menge → Einträge sichtbar, `error is None` (RVW2-01; KimiCode 6 IDs, Continue leer).

**`modelsdev`-Adapter:** ruft ausschließlich `ctx.modelsdev_loader(force)`; der Adapter selbst kennt weder SDK-Snapshot noch Admin-Caches. `force=False` → Loader nutzt den Normalpfad („SDK primary, API fallback“, TTL 1 h nur für `source == "api"`, SDK-Snapshot ohne TTL); `force=True` → Loader überspringt den SDK-Zweig und `_load_models_dev_data` vollständig und liefert `_load_from_models_dev_api()` (IC-3), Fehler → `CatalogAdapterError("api-unavailable", <detail>)`.

**Union/Merge (D2):** Deduplizierung über `id`; Preis-Konflikt → `modelsdev` gewinnt (`input_cost`/`output_cost`), übrige Metadaten des ersten Vorkommens bleiben; Reihenfolge = `sources`-Reihenfolge; `catalog_version` = `sha256("\\n".join(sorted(ids)))[:12]`.

**Teilausfall (RVW-11):** `fetched_at` = Minimum der `fetched_at` **erfolgreicher** Quellen (keine erfolgreiche Quelle → Versuchszeit); `stale` = OR; `error` nach dem Fehlerformat unten; Modelle erfolgreicher Quellen bleiben sichtbar; `source_status` trägt je Quelle `ok/stale/count/error`.

**Fehlerformat (RVW2-11, einheitlich):** jede Fehlerzeichenkette ist `"<code>: <message>"`, wobei `<message>` bei reiner Code-Aussage entfällt (`"empty catalog"`, `"timeout"`, `"http-500"`, `"budget exhausted"`, `"adapter not registered"`, `"registry unavailable"`). `SourceStatus.error` trägt dieses Format; `ProviderCatalog.error` = `"; "`-Join von `"<source>: <SourceStatus.error>"` (z. B. `"runtime: timeout; provider-api: http-500"`). Dieselbe Grammatik gilt für `HotloadResult.error`/`skipped_reason` und `HotloadResult`-Response-Felder (IC-3/IC-5).

**Cache/Fehlerpfade:** Fresh-Cache `(provider, source) → (result, ts)` prozessweit, `now - ts < CACHE_TTL_SECONDS`; abgelaufen + Erfolg → neuer Wert, `stale: false`; Fehler mit Cache → alter Wert, `stale: true`, `error` je Quelle; Fehler ohne Cache → `[]`, `error`, Negativ-Cache für `ERROR_TTL_SECONDS`; kein Exception-Durchschlag an Handler; `refresh(provider=None)` leert alle Einträge, `refresh("Unbekannt")` → `ValueError("unknown provider: <name>")`.

**Force (RVW2-03):** `refresh()` setzt `ctx.force = True` auf dem übergebenen Kontext und reicht `force=True` an **jeden** `fetch()`-Aufruf durch. `force=True` bedeutet: kein Cache-Read, kein Negativ-Cache-Read, kein `stale`-Fallback auf abgelaufene Werte; Erfolg überschreibt den Cache mit `stale=false`; Fehler liefert `[]` + `error` und lässt einen vorhandenen Cache-Wert unangetastet (modelsdev: nach `_invalidate_models_dev_caches()` existiert keiner → `[]` + `error`). `get_catalog`/`get_all_catalogs` respektieren `ctx.force` ebenso (ein Aufruf mit `force=True` verhält sich wie `refresh`).

**Timeout & Budget (RVW-05):** `get_all_catalogs`/`refresh` fetchen Provider **parallel** über `concurrent.futures.ThreadPoolExecutor` (stdlib, `max_workers = min(8, len(providers))`); Quellen eines Providers laufen sequenziell in Prioritätsreihenfolge mit `per_fetch_timeout = min(ctx.timeout, verbleibendes_budget)`; bei erschöpftem Budget restliche Quellen mit `error="budget exhausted"` übersprungen (Cache-Werte bleiben gültig). `ctx.timeout` wird an **alle** Fetcher durchgereicht: `model_discovery.fetch_*` erhalten einen optionalen Keyword-Parameter `timeout: float = HTTP_TIMEOUT`, `_load_from_models_dev_api(timeout: float = 30.0)` (`:3902`, heute ohne Parameter) ebenso, `_load_models_dev_data(force_refresh: bool = False, timeout: float = 30.0)` reicht ihn weiter.

### IC-3 — Admin-Routen (`scripts/admin-server.py`)

Registrierung: `GET` in `_GET_EXACT_ROUTES` (nach `:4694`), `POST` in `_POST_EXACT_ROUTES` (nach `:4742`).

| Route | Handler (NEU) | Semantik |
|---|---|---|
| `GET /api/model-catalog[?provider=<Name>]` | `_handle_get_model_catalog` | `200 {"generated_at", "providers": [ProviderCatalog-as-dict]}`; unbekannter Provider → `400 {"error": "unknown provider: <name>"}` |
| `POST /api/model-catalog/refresh[?provider=<Name>]` | `_handle_post_model_catalog_refresh` | `200 {"refreshed_at", "providers": [{"provider","source","sources","count","fetched_at","stale","static_only","catalog_version","error"?,"hotload"?}]}`; Adapterfehler je Provider bleiben `200`; unbekannter Provider → `400` |

**Namenskonvention (RVW-07):** alle Katalogfelder **snake_case** in jeder Schicht (Admin-API, Fleet-Wire, UI) — `catalog_version`. Die im Issue genannte Schreibweise `catalogVersion` ist abgelöst (`fleet-status-v1` ist selbst durchgehend snake_case, `fleet_protocol.py:203`).

**ModelsService-Methoden (NEU):** `_catalog_context(force: bool = False) -> CatalogContext` (root, `ai-providers.yaml`, Projekt-Config, `resolve_registry_id=self._resolve_registry_model_id`, `modelsdev_loader=self._modelsdev_loader`); `_get_catalog(provider=None) -> dict`; `_refresh_catalog(provider=None) -> dict`; `_suggestions_from_catalog(provider_name) -> list[dict]` (`{id, name, provider, context_length?, minimum_plan?}`, `hidden`/deprecated gefiltert); `_invalidate_models_dev_caches() -> None`.

**`_modelsdev_loader(force: bool)` (RVW2-03):** `force=True` → direkt `self._load_from_models_dev_api()` (kein `_load_models_dev_data`-Aufruf, damit `_load_from_sdk_snapshot` `:3851` nachweislich nicht läuft); `force=False` → `self._load_models_dev_data()`. Rückgabe `None`, wenn der API-Loader leer liefert.

**`_invalidate_models_dev_caches()` (RVW-04):** löscht unter einem modulweiten `threading.Lock` **atomar** `_models_dev_cache`, `_models_dev_cache_ts`, `_models_dev_error` (Klasse `ModelsService`) **und** ruft `provider_catalog.clear_cache(source="modelsdev")`; der Fetch läuft **außerhalb** des Locks. Aufrufer: `POST /api/model-catalog/refresh` **und** `POST /api/models-dev/refresh` (`:5542`), letzterer behält seine Response-Form.

**`_handle_get_model_suggestions` (`:6079`):** Response bleibt `{"provider","source","models"}` mit `source ∈ {"modelsdev","registry"}`; neu ist `"catalog": {"source","sources","stale","error"?}`. Für effektive Quelle `modelsdev` liefert `_suggestions_from_catalog` die Union inkl. Runtime/provider-api; bei leerem Ergebnis bleibt der Fallback auf `_suggestions_from_registry` (`:4082`). Der Docstring (`:6080-6084`, „EXCLUSIVELY from that provider's centrally-configured source … un-mixed results“) wird auf die Union-Semantik umgeschrieben (AC9).

**Hot-Write-Haken:** nach erfolgreichem Refresh ruft der Handler IC-5 auf, wenn Projekt-Opt-in `model-catalog-hotload is True` **und** der Provider `catalog-write-target` deklariert; Response ergänzt `"hotload": {"enabled","written_ids","skipped_reason","target_file","error"}` (RVW2-05 — `error` gehört ins Response-Objekt, weil AC4 `secret-scan-failed` verlangt).

**System-Audit (AC6):** `GET /api/model-catalog` liefert `static_only`/`live`/`error` je Provider; `viewSystemAudit` (`admin-ui.html:6276`) rendert daraus eine Coverage-Liste — `static-only` ist Status, kein Befund.

### IC-4 — Discovery (`scripts/lib/model_discovery.py`)

- `discover_models(_project_root: str | None = None) -> dict[str, Any]` (`:697`) behält Signatur/Rückgabe; intern `CatalogContext(root, ...)` mit **`exclude_sources=frozenset({"registry", "modelsdev"})`**, ohne `modelsdev_loader` und ohne Resolver; `get_all_catalogs(ctx, providers=[p for p in configured_providers(...) if registry_live])`.
- **Discovery-Kontext (RVW2-02):** registriert **keinen** admin-server/modelsdev-Adapter; laufen nur `runtime`-/`provider-api`-Adapter der Provider mit `registry_live` (Tabelle IC-1 → ausschließlich Opencode). `registry` ist über `exclude_sources` ausgeschlossen. Die **bestehende `fetch_*`-Menge bleibt unverändert**: `fetch_anthropic_models` (`:588`), `fetch_openrouter_models` (`:252`, `ALLOWED_OPENROUTER_PROVIDER_PREFIXES` `:244`), `fetch_opencode_go_models` (`:363`) werden weiterhin aufgerufen und `timeout=ctx.timeout` durchgereicht.
- **Katalog-Ergänzung (nur additiv):** je `registry_live`-Provider werden die `CatalogEntry.id`s (`<namespace>/<raw>`) an die legacy-Menge **angehängt**, dedupliziert über exakte `id` (erstes Vorkommen gewinnt) mit `provider = CatalogEntry.provider`; kein Entfernen, kein Umschreiben, kein zusätzlicher `provider/`-Prefix. Registry-IDs bleiben verbatim.
- Unverändert: Blacklist `_load_blacklist:670`, OpenRouter-Dot/Dash-Normalisierung (`:746-750`), `MIN_MODELS_TO_WRITE`-Guard (`:772-790`, greift auf die Gesamtmenge — Anhängen kann sie nie unterschreiten), Schreibpfad `:766-795`.
- `adapter_coverage()` klassifiziert `discovery: "adapter" | "display-only" | "static-only"` (`adapter` = `registry_live`, `display-only` = `live` ohne `registry_live`, `static-only` = kein Live-Adapter).
- Hot-Write nach Discovery nur bei `model-catalog-hotload is True` und Provider mit `catalog-write-target` (IC-5).

### IC-5 — OpenCode-Writer `scripts/lib/opencode_model_catalog.py` (NEU)

```python
@dataclass
class RuntimeProbeResult:
    models: list[tuple[str, str]]     # [(namespace, raw_id)]
    origin: str                       # "cli" | "project-file" | "none"
    error: str | None = None          # z. B. "no runtime catalog"
@dataclass
class HotloadResult:
    enabled: bool; provider: str; written_ids: list[str]
    skipped_reason: str | None = None; target_file: str | None = None; error: str | None = None
def probe_runtime(project_root: Path, provider_config: Mapping[str, Any], *, timeout: float = 5.0) -> RuntimeProbeResult: ...
def resolve_settings_target(project_root: Path, provider_config: Mapping[str, Any]) -> Path | None: ...
def hotload_provider_models(project_root: Path, provider: str, provider_config: Mapping[str, Any],
                            catalogs: Sequence[ProviderCatalog], *,
                            project_config: Mapping[str, Any] | None = None,
                            log: SyncLog | None = None,
                            backup: Callable[[Path], str] | None = None) -> HotloadResult: ...
def _get_model_pointer(document: dict, namespace: str, raw_id: str) -> object: ...          # NEU
def _set_model_pointer(document: dict, namespace: str, raw_id: str, value: object) -> bool: ...  # NEU
```

**Writer-Pfad ohne dotted-path (RVW-02):** `providers.<ns>.models.<raw>` wird **nie** über `_get_path`/`_set_path` (`opencode_v2_config.py:650-682`, `path.split(".")`) adressiert. `_set_model_pointer` greift direkt auf `document["providers"][ns]["models"][raw_id]` zu — `raw_id` ist **ein** Schlüssel. Managed-State-Keys sind JSON-Pointer `"/providers/<ns>/models/<escaped>"` (`~`→`~0`, `/`→`~1`; `.` und `:` bleiben Literale). `merge_managed_path(path, …)` bleibt nutzbar (nutzt `path` nur im Warning-Text, `:255`), erhält aber den Pointer-String; `_get_path`/`_set_path`/`_delete_path` bekommen ihn nie.

**Ziel-Namespace und Schlüssel (RVW2-04):** `ns = entry.provider` (Namespace-/Registry-Slug aus `CatalogEntry.provider`), JSON-Key = `entry.raw_id`. Die ID `commandcode/claude-opus-4.9` landet also als `providers.commandcode.models["claude-opus-4.9"]`, `opencode-go/kimi-k2.6` als `providers.opencode-go.models["kimi-k2.6"]` — **kein** Präfix im Schlüssel, **kein** gesplitteter Schlüssel.

**`catalog-write-target`-Grammatik (RVW2-04):**

| Wert | Bedeutung |
|---|---|
| `providers-models` | alle `catalog-namespaces` des Providers, deren `providers.<ns>`-Block existiert |
| `providers-models:<ns>` | Allowlist; mehrfach als YAML-Liste (`- providers-models:commandcode`) oder als ein String mit Komma-Liste |

**Ablauf:**

1. **Opt-in-Gate:** `model-catalog-hotload is True`, sonst `HotloadResult(enabled=False, written_ids=[])` ohne I/O.
2. **Write-Target:** mindestens ein gültiges `catalog-write-target`, sonst `skipped_reason="no write target declared"`; unbekannte Form → `skipped_reason="invalid write target: <wert>"`.
3. **Namespace-Menge:** Allowlist → Schnitt(`catalog-namespaces`, Allowlist) in `catalog-namespaces`-Reihenfolge; `providers-models` → alle `catalog-namespaces`. Allowlist-Slug ohne `catalog-namespaces`-Eintrag → `skipped_reason="namespace not configured: <ns>"` (kein Schreiben).
4. **Block-Existenz:** geschrieben wird **nur** in bereits existierende `providers.<ns>`-Blöcke (Objekt). Fehlt der Block → dieser Namespace wird übersprungen, `skipped_reason="provider-block-missing: <ns>"`; existierende Blöcke werden trotzdem geschrieben (`written_ids` und `skipped_reason` koexistieren, Skips `"; "`-gejoint).
5. **Zielauflösung:** `settings_file` (`opencode.json`, `ai-providers.yaml:573`) mit Suffix `.json`/`.jsonc` (fehlt `.json`, gilt `.jsonc`); sonst `mcp-config.committed-file` mit `.json`; kein JSON-Ziel → `skipped_reason="unsupported settings format"`; keine Datei → `"no settings file"`.
6. **Format-Guard (RVW-14)** — jeder Fall ist ein Skip, nie ein Rewrite:

   | Bedingung | `skipped_reason` |
   |---|---|
   | `read_json_lenient` liefert `None` (`io.py:437-453`) | `unparseable settings file` |
   | Text beginnt mit BOM | `bom-present` |
   | `strip_jsonc_comments(text) != text` | `jsonc-comments-present` |
   | `re.search(r",\s*[}\]]", text)` | `trailing-comma-present` |
   | `json.dumps(obj, indent=2, ensure_ascii=False) + "\n" != text` | `formatting-not-canonical` |

   Der Writer schreibt nur kanonisches JSON — byte-identisch zum Serialisierer des Managed-Writers (`opencode_v2_config.py:869`), damit Idempotenz und Nutzerformatierung garantiert sind.
7. **Konflikt:** `build_managed_keys` (`:484`) deklariert `providers.<ns>` als Ganzobjekt → `skipped_reason="provider-owned-by-project-option"`.
8. **Diff:** fehlend = `raw_id` nicht in `providers.<ns>.models` und `(ns, raw_id)` nicht in `probe_runtime` (wirksam bei `origin=="cli"`). Wert je ID: `{"name": <display name>}` + optional `"limit": {"context": …}` / `"cost": {"input": …, "output": …}` nur wenn im Katalog vorhanden (OQ-2).
9. **Schreiben:** `io.write_checked(path, content, log, rel, allow_secrets=<allow-committed-secrets>, config=project_config)`; `log is None` → `SyncLog()` (`scripts/lib/log.py:9`; `write_checked` verlangt ein `SyncLog`, `io.py:614-624`). `backup` optional: der Admin-Handler übergibt `ConfigManager._backup` (`admin-server.py:1713`), `discover_models` überlässt Backups dem Sync-Backup. `SyncError` (Secret-Scan/Containment) → `HotloadResult(written_ids=[], error="secret-scan-failed: <detail>")`. State via `isolation._write_state(state_path, state, dry_run, "model_catalog")`, Pfad aus `opencode_state_path` (`:420`) durch `isolation.safe_path`.
10. **Idempotenz:** zweiter Lauf → `written_ids == []`, Datei byte-identisch.

**Runtime-Probe (RVW-12):** `shutil.which("opencode")` → `subprocess.run([exe, "models"], timeout=timeout, capture_output=True, text=True)`, zeilenweise `<namespace>/<raw>` (unparsebare Zeilen übersprungen), `origin="cli"`; sonst Projekt-Settingsdatei (`providers.<id>.models`), `origin="project-file"`; sonst `origin="none"` + `error="no runtime catalog"`. Keine globalen Nutzer-Configs; Fehler nie als Exception.

**Rückbau (RVW2-08, D7):** injizierte Keys werden **nie automatisch entfernt** — weder beim Abschalten des Opt-ins noch beim Verschwinden eines Modells aus dem Katalog. Der State-Namespace `model_catalog` macht den Rückbau nachvollziehbar (manuell: Keys löschen oder Datei aus dem Backup zurückspielen). Ein automatischer Cleanup ist ausdrücklich Nicht-Ziel und würde eine eigene Freigabe brauchen.

### IC-6 — Fleet (`scripts/fleet-server.py`, `scripts/lib/fleet_client.py`, `scripts/lib/fleet_protocol.py`)

- **Protokoll:** `WRITE_COMMANDS` (`fleet_protocol.py:42`) += `"refresh-models"`; `fleet-command-v1`-Enum (`:204`) += `"refresh-models"` (Schema-Test in AC8).
- **Heartbeat:** `fleet-status-v1` (`:203`) erhält optional `model_catalog` (Array, `maxItems` 64) — rein additiv (R-5). Item-Felder **feldweise** begrenzt (RVW2-07): `provider` String ≤64 · `source` String ≤64 · `count` Integer ≥0 · `fetched_at` String ≤200 · `catalog_version` String ≤16.
- **Client:** `build_status()` (`fleet_client.py:606`) ergänzt `model_catalog` aus `provider_catalog.get_all_catalogs` in `try/except` — ein Katalogfehler bricht den Heartbeat nie.
- **Fleet-Route (NEU):** `_api` (`:708`) → `GET /api/model-catalog[?instance=<id>]` (Dashboard-Token/OIDC via `_api_principal` `:725`, Viewer-Level 2) → `200 {"catalog": [...], "instances": [{"instance_id", "model_catalog": [...]}], "generated_at"}` aus `status.model_catalog` der Instanz-Zeilen; unbekannte Instanz → `404 unknown_instance` (`ERROR_STATUS`, `:77`). Fleet holt selbst keine Provider-Kataloge (D4).
- **Refresh-Kommando:** `_command` (`:772`) akzeptiert `type: "refresh-models"`, `args: {"provider": "<FrameworkProvider>"|null}`. Gates bindend in dieser Reihenfolge (`check_write_gates` `:1419-1465`): Rolle Level 3 (`:783` → `403 insufficient_role`), Write-Token (`401 write_reauth_required`), Tombstone (`403 instance_revoked`), `403 write_disabled` ohne `allow_remote_write: true`, `409 instance_offline` bei Liveness `offline|never`, dann `428 confirmation_required` ohne gültigen `confirm_nonce` (Body `{confirm_nonce, expires_in}`). Zustellung `/v1/poll` (`:692`), Bestätigung `/v1/ack`.
- **Handler:** `validate_write_args` (`fleet_client.py:834`) akzeptiert `refresh-models` (Args-Objekt mit genau dem Key `provider`: `str` ≤64 oder `null`, sonst `("invalid_args", …)`); `admin-server._fleet_write_handlers()` (`:7750`) += `"refresh-models": _fleet_refresh_models_handler` → `provider_catalog.refresh` + IC-5 bei Opt-in, Ack `{provider, source, count, error?}`.
- **Allowlist:** `REMOTE_WRITE_ALLOWLIST` (`fleet_client.py:80`) += `"model-catalog-hotload"` (Projekt-Abschnitt, in `PROJECT_WRITABLE_SECTIONS`); `REMOTE_NEVER_WRITABLE` unverändert.
- **Dashboard (`docs/ui/fleet-ui.html`):** Ansicht „Model Catalogs“ liest `GET /api/model-catalog` (Fetch-Helfer `apiRequest`, `:472`), Button „Refresh models“ → `/api/instances/<id>/commands` (`:762`).

### IC-7 — Admin-UI (`docs/ui/admin-ui.html`)

- **State:** `viewModels` (`:11307`) erhält im State-Objekt (`:11310-11332`) `catalog: null` (`{generated_at, providers: […]}` aus `GET /api/model-catalog`) und den Loader `loadCatalog()`; Aufnahme in `Promise.all([...])` (`:12047`) neben `loadRegistry` (`:12020`) und `loadModelsDev` (`:12023`).
- **Sektion + Badges:** in `render()` (`:11343`) nach der Source-Zeile (`:11366`) je konfiguriertem Provider: Badge(s) aus `sources`, `stale`-Marker, `error`-Text, Modellzahl, `catalog_version` (12 Zeichen). Keine client-seitige Provider→Slug-Map — die Anzeige kommt aus der API.
- **„↻ alle Provider“:** Button neben dem bestehenden models.dev-`↻` (`:11364`) → `await api.post("/api/model-catalog/refresh", {})`, dann `loadCatalog()`, `loadRegistry()`, `loadModelsDev()`, `render()` — kein Seitenreload; Fehler im Badge, nicht als Alert.
- **Datalists:** `viewProjectProviderTierOverrides` (`:10116`) lädt Suggestions beim Mount (`/api/model-suggestions`, `:10143-10160`); da IC-3 Runtime-/provider-api-IDs aufnimmt, erscheinen neue IDs beim nächsten Mount ohne Reload. `viewProviderTiers` (`:12391`) und `viewTierPresets` (`:12548`) folgen demselben Muster (`:12442`, `:12769`); kein neuer Client-Cache.
- **System-Audit:** `viewSystemAudit` (`:6276`) rendert die Coverage aus `/api/model-catalog`.

## Datenfluss

```
ai-providers.yaml: providers.* (modelsdev-slug | catalog-sources | catalog-namespaces | catalog-write-target)
                   root model-catalog (adapters | http-timeout | total-budget)
        ▼
sources_for() ──► normalisierte sources (Priorität, dedupliziert, minus exclude_sources)
        │  ThreadPoolExecutor: Provider parallel, Quellen je Provider sequenziell, Budget 8 s
        │  force=True (nur refresh): kein Cache-Read, modelsdev-Loader → _load_from_models_dev_api
        ├─ modelsdev   → ctx.modelsdev_loader(force) (SDK-Primary/API-Fallback, TTL 1 h nur API)
        │                id = resolve_registry_model_id(slug, raw)  (bare Anthropic, opencode-go namespaced)
        ├─ runtime     → probe_runtime() → opencode models CLI | Projekt-opencode.json
        ├─ provider-api→ konfigurierte URL (commandcode), id = <namespace>/<raw>, hidden/deprecated gefiltert
        ├─ registry    → model-registry.json, Filter catalog-namespaces   (nie im Discovery-Pfad)
        └─ static      → model-catalog / model-tiers / free-models / preferred-models
        ▼
Merge: dedupe per id, Preis-Vorrang modelsdev, fetched_at=min(ok), stale=OR, error je Quelle, source_status[]
        ├─► GET /api/model-catalog ─────► admin-ui state.catalog (Sektion, Badges), viewSystemAudit
        ├─► POST /api/model-catalog/refresh ──► beide models.dev-Caches atomar leeren → force-Fetch
        │        └─► (Opt-in model-catalog-hotload:true) hotload_provider_models
        │                 └─► opencode.json(c) providers.<ns>.models[<raw_id>] (nur existierende Blöcke,
        │                     nur fehlende IDs, JSON-Pointer-State)
        ├─► /api/model-suggestions ────► Datalists (Tier-Overrides, Tier-Presets) + catalog{source,sources}
        └─► discover_models ───────────► model-registry.json (legacy-IDs verbatim + Opencode-Katalog-IDs additiv)

Fleet: build_status() → fleet-status-v1.model_catalog ──► GET /api/model-catalog (Fleet aggregiert)
       Dashboard „Refresh models“ ──► POST /api/instances/<id>/commands (Gates 403/409/428) ──► /v1/poll
       Instanz /v1/poll ──► _fleet_refresh_models_handler ──► refresh() ──► Ack /v1/ack
```

## Acceptance Criteria

**AC1 — Katalog-Blick pro Provider (IC-1, IC-2, IC-3).** Given konfigurierte Provider, when `GET /api/model-catalog` (optional `?provider=Opencode`), then `200` mit je Provider `{provider, source, sources, models[], fetched_at, stale, error?, static_only, live, registry_live, catalog_version, source_status[]}`; `sources` ist dedupliziert in Prioritätsreihenfolge und enthält nur `{modelsdev, runtime, provider-api, registry, static}`, **`source == sources[0]`** (genau ein Wert). **Zwei getrennte static-Fälle (RVW2-01):** (a) Provider ohne Live-Quelle **mit** statischen Einträgen (Mammouth, Codex, ZCode, KimiCode) → `sources == ["static"]`, `source == "static"`, `static_only: true`, `models` = 6 statische KimiCode-IDs bzw. die Tier-Werte, `error is None`; (b) Provider ohne Live-Quelle **und** ohne statische Einträge (Continue, `model-tiers: {}`) → `models: []`, `static_only: true`, `error == "static: empty catalog"`. Unbekannter `?provider=` → `400`. Ein Test darf nie `models: []` **und** `error: null` gleichzeitig für einen static-only-Provider fordern.

**AC2 — Refresh ohne Neustart (IC-2, IC-3).** Given laufender Admin-Server mit gesetztem `ModelsService._models_dev_cache` (`source: "sdk"`) **und** gesetztem `provider_catalog`-Cache für `(Opencode, modelsdev)`, when `POST /api/model-catalog/refresh?provider=Opencode`, then sind beide Caches geleert/ersetzt, `ctx.force` ist `True` und an `CatalogAdapter.fetch(..., force=True)` durchgereicht, `_load_from_models_dev_api` wurde aufgerufen (`_load_from_sdk_snapshot` `:3851` **nicht** — per Monkeypatch-Assertion), die Antwort trägt `{provider, source, sources, count, catalog_version, error?}` mit `source == "modelsdev"`; kein Neustart; `POST /api/models-dev/refresh` behält seine Antwortform und invalidiert dieselben zwei Caches. Gegenprobe: `GET /api/model-catalog` (ohne Force) ruft den SDK-Zweig weiterhin zuerst.

**AC3 — OpenCode vollständig, ID-Konvention je Quelle (IC-1, IC-2).** Given Fixture mit models.dev-`opencode-go` und Provider-API `commandcode` (inkl. `hidden: true`, `deprecated: true`, `minimumPlan`, `$/1M`), when der Katalog für `Opencode` gebaut wird, then `sources == ["modelsdev","runtime","provider-api"]`, `source == "modelsdev"`, IDs namespaced (`opencode-go/…`, `commandcode/…`), `CatalogEntry.provider` = `opencode-go` bzw. `commandcode`, `hidden`/deprecated fehlen, Preis-Konflikt → models.dev, `minimum_plan` bleibt. Given Registry mit bare `anthropic`- und namespaced `opencode-go`-IDs, when die Adapter `id`s auflösen, then bleibt `claude-fable-5-1` bare und `opencode-go/<raw>` namespaced (kein `provider/`-Prefix); `provider_catalog.resolve_registry_model_id` liefert für dieselben Eingaben exakt die Ausgaben von `ModelsService._resolve_registry_model_id` (Äquivalenztest, inkl. gemischt-namespaced Anthropic-Fall).

**AC4 — Hot-Write für OpenCode (IC-5).** Given `model-catalog-hotload: true`, Provider mit `catalog-write-target: providers-models` und kanonischer Projekt-`opencode.json` mit `providers.commandcode.models.claude-opus-4.8`, `providers.opencode-go` (leerer `models`-Block) plus fremdem `providers.other`, when `hotload_provider_models` mit fehlenden IDs `commandcode/claude-opus-4.9`, `commandcode/agent.v2:beta`, `opencode-go/kimi-k2.6` läuft, then entstehen genau drei **vollständige Schlüssel**: `providers.commandcode.models["claude-opus-4.9"]`, `["agent.v2:beta"]` und `providers.opencode-go.models["kimi-k2.6"]` (kein Namespace-Präfix im Schlüssel, kein `{"claude-opus-4": {"9": …}}`), `claude-opus-4.8` und `providers.other` bleiben unverändert, zweiter Lauf schreibt nichts (byte-identisch). **Fehlender Block:** ohne `providers.opencode-go` wird nur `commandcode` geschrieben und `skipped_reason == "provider-block-missing: opencode-go"`; ohne jeden passenden Block bleibt `written_ids == []`. **Allowlist:** `catalog-write-target: [providers-models:commandcode]` schreibt `opencode-go` nicht. **Skips:** ohne Opt-in keine Datei-I/O (`enabled: false`); ohne `catalog-write-target` → `no write target declared`; `.yaml`/`.toml`-Ziel → `unsupported settings format`; `//`-Kommentar → `jsonc-comments-present`; Trailing Comma → `trailing-comma-present`; BOM → `bom-present`; abweichende Formatierung → `formatting-not-canonical`; Konflikt mit `provider-options.<P>.providers.<ns>` → `provider-owned-by-project-option`; Secret-Scan-Fehler → `HotloadResult.error == "secret-scan-failed: …"` **und** im Refresh-Response `hotload.error` gesetzt, Datei unverändert.

**AC5 — Admin-UI zeigt es (IC-7).** Given geöffnete Models-&-Pricing-Seite (`viewModels`), when „↻ alle Provider“, then `POST /api/model-catalog/refresh`, danach `GET /api/model-catalog` + `GET /api/models` + `GET /api/models-dev`; `state.catalog`/`state.registry`/`state.modelsDev` aktualisiert und `render()` ohne Seitenreload; je Provider sind `source`/`sources` als Badge, `stale`/`error` und Modellzahl sichtbar; der bestehende models.dev-`↻` bleibt funktionsfähig. When danach `viewProjectProviderTierOverrides` erneut geöffnet wird, then enthalten die Datalists die neuen IDs (Fetch beim Mount), inklusive Runtime-/provider-api-Einträgen.

**AC6 — Abdeckung ehrlich (IC-1, IC-2, IC-4).** Given alle 9 Provider, when `adapter_coverage()` und `GET /api/model-catalog`, then entspricht jeder Provider genau einer Zeile der IC-1-Tabelle (`live`/`registry_live`/`static_only`/statische Einträge). **Discovery (RVW2-02):** `discover_models()` ergänzt den Katalog **nur** für `registry_live`-Provider (Opencode) um `runtime`-/`provider-api`-IDs; die bestehende Fetcher-Menge (anthropic, openrouter-anthropic, opencode-go) bleibt vollständig und unverändert, Registry-IDs bleiben verbatim; `get_all_catalogs` läuft mit `exclude_sources == {"registry","modelsdev"}` (Monkeypatch-Assertion), ein modelsdev-Adapter ist im Discovery-Kontext nicht registriert. System-Audit zeigt `static-only` als Status, nicht als Fehlerbefund.

**AC7 — Fleet (IC-6).** Given Fleet-Server mit Dashboard-Token und einer Instanz mit `allow_remote_write: true`, Liveness `online` und `model_catalog`-Summary im Heartbeat, when `GET /api/model-catalog`, then `200` mit `{catalog, instances, generated_at}` und je Provider `{provider, source, count, fetched_at, catalog_version}` ohne Fleet-Neustart; unbekannte Instanz → `404 unknown_instance`; das Heartbeat-Schema erzwingt die Feldlimits (provider 64, source 64, fetched_at 200, catalog_version 16, count Integer ≥0). When `POST /api/instances/<id>/commands` mit `type: "refresh-models"`, then ohne `allow_remote_write` `403 write_disabled`, bei Liveness `offline|never` `409 instance_offline`, ohne `confirm_nonce` `428 confirmation_required` mit frischem Nonce, mit gültigem Nonce Zustellung über `/v1/poll` und Bestätigung über `/v1/ack` (`{provider, source, count, error?}`); `put-config` mit `model-catalog-hotload` nur bei Allowlist-Treffer; unbekannter Kommandotyp weiter `400 unknown_command`; `refresh-models` steht im `fleet-command-v1`-Enum.

**AC8 — Tests (alle ICs).** Neue Fixture-Tests ohne Netz: Adapter-Parsing inkl. `commandcode` (`hidden`, `minimumPlan`, `$/1M`, `aliases`); 9-Provider-Abdeckungstabelle; **AC1-Split** (static mit Einträgen ohne `error`, static leer mit `empty catalog`); ID-Konvention (bare Anthropic + namespaced `opencode-go`) als Regressionstest plus Resolver-Äquivalenz (pure Funktion vs. `ModelsService._resolve_registry_model_id`); TTL 1 h + Negativ-Cache 60 s; **Force** (`fetch(force=True)` → Cache-Read übersprungen, API-Loader statt SDK); Union/Merge/Preis-Vorrang; **Teilausfall** (ein Adapter ok, einer `stale`, einer `error` → `fetched_at` = min der erfolgreichen, `stale` = OR, `error` je Quelle im Format `"<source>: <code>"`, erfolgreiche Modelle sichtbar, `source_status` vollständig); Timeout/Budget (drei Adapter je `ctx.timeout` → Antwort < `total_budget + 2 s`; 9 Provider offline → dito); Writer-Idempotenz, Pointer-Schlüssel mit `.`/`/`/`:` und alle Format-Guard-Fälle inkl. `read_json_lenient`-Roundtrip, **Namespace-Mapping** (`ns`/`raw_id`), `provider-block-missing` und Allowlist-Variante; Fleet-Route/-Kommando/Gates/Allowlist/Schema-Enum **mit Feldlimits**; Admin-Routen inkl. Kompatibilität von `/api/models-dev/refresh` und `/api/model-suggestions`; bestehende Model-/Admin-/Fleet-Tests grün.

**AC9 — Doku nachgezogen.** `docs/api/admin-ui-reference.md`, `docs/api/fleet-api-reference.md`, `docs/plans/audit-admin-ui-model-loading.md` („umgesetzt/abgelöst“) beschreiben Routen, Config-Keys (`model-catalog`, `catalog-sources`, `catalog-namespaces`, `catalog-write-target`, `model-catalog-hotload`), den Kommandotyp `refresh-models` und das einheitliche Fehlerformat; der Docstring von `_handle_get_model_suggestions` (`admin-server.py:6080-6084`) ist auf die Union-Semantik umgeschrieben (die Invariante „EXCLUSIVELY from that provider's centrally-configured source“ gilt nicht mehr); die Spec-Zeile wird in `docs/INDEX.md` (§ specs) geführt.

## Offene Fragen + Risiken

### Offene Fragen

- **OQ-1 (minimumPlan):** `minimum_plan` wird als Metadatum aufgenommen und in der UI markiert, **nicht** gefiltert (Plan-Berechtigung setzt der Server durch). Vor Plan bestätigen.
- **OQ-2 (OpenCode-Modellobjekt) — Vor-Plan-Probe:** exakte Feldstruktur von `providers.<ns>.models.<raw>` (`name`/`limit`/`cost`) ist unverifiziert; Probe gegen OpenCode 2.5.1. **Fallback:** minimales Objekt `{"name": …}` (IC-5, Schritt 8) — kein Fehlerfall.
- **OQ-3 (`opencode models`-Format) — Vor-Plan-Probe:** Zeilenformat `<namespace>/<raw>` vs. JSON ist nicht dokumentiert. **Fallback:** unparsebare Zeilen werden übersprungen; ohne verwertbare Zeile gilt der `project-file`-Pfad, bei dessen Fehlen `origin="none"` + `error="no runtime catalog"`.
- **OQ-4 (Fleet-Allowlist-Key):** als Projekt-Abschnitt `model-catalog-hotload` interpretiert (Issue: „freigegebener Katalog-Key“); ein Katalogdaten-Schreibpfad über Fleet ist nicht Teil dieser Spec.
- **OQ-5 (models.dev-Slugs):** belegt sind nur `anthropic`, `google`, `opencode-go`, `github-copilot`; für Continue, Mammouth, Codex, ZCode, KimiCode wird **kein** Slug erfunden (IC-1-Tabelle: `static`).
- **OQ-6 (Katalog-Ergänzung in der Registry):** die neuen `runtime`-/`provider-api`-IDs erscheinen additiv neben den legacy-IDs (z. B. `opencode-go/<raw>` doppelt, aber identisch) — ob der Registry-Writer die Quelle je Eintrag markieren soll, bleibt dem Plan überlassen (kein Verhaltensunterschied).

### Annahmen (D1–D7, einwendbar)

| ID | Entscheidung | Kontext → Konsequenz (ADR-Kurzform) |
|---|---|---|
| D1 | Expliziter Refresh-Endpunkt + 1-h-TTL je Adapter, kein Polling | Polling offline-feindlich → deterministischer Cache, explizite Aktion, `stale`-Flag |
| D2 | Union `modelsdev` ∪ Runtime-/Provider-Katalog; models.dev = Preis-Autorität | Partner-Modelle fehlen in models.dev → Sichtbarkeit ohne Preis-Konflikt |
| D3 | Hot-Write nur per Projekt-Opt-in `model-catalog-hotload` (Default aus), **kein** Provider-Schalter | Nutzerdaten in der Datei → genau ein Schalter, additiv, idempotent |
| D4 | Fleet: Read-only-Summary + Refresh-Kommando, keine Katalog-Autorität | Instanzen holen selbst → Fleet aggregiert Heartbeats, verteilt Anstoß |
| D5 | `source` = Primär-Adapter, `sources` = normalisierte Liste | ein Feld kann nicht Enum und Join zugleich sein → eindeutige Semantik |
| D6 | Writer schreibt nur kanonisches JSON/JSONC, sonst Skip | Umformatieren verlöre Formatierung/Kommentare → Skip ist sichtbar und verlustfrei |
| D7 | Writer entfernt nie automatisch; Rückbau manuell | Löschen ohne Eigentums-Nachweis könnte Nutzerkeys treffen → additive Garantie, dokumentierter Rückbau |

### Risiken

- **R-1 Managed-Key-Konflikt:** `build_managed_keys` (`opencode_v2_config.py:484`) kann `providers.<ns>` als Ganzobjekt verwalten; der Writer überspringt den Namespace statt Nutzerwerte zu überschreiben.
- **R-2 Privacy/Subprozess:** Runtime-Probe startet lokales `opencode`-CLI (Timeout 5 s, nur stdout), liest sonst nur Projektdateien; Fehler nie als Exception.
- **R-3 Offline/Netzlast:** 5-s-Timeout je Fetch, 8-s-Gesamtbudget, 60-s-Negativ-Cache; blockierte Worker-Threads sind Daemon-Threads und werden nicht hart abgebrochen — die Antwort ist gedeckelt, der Thread läuft aus. `force` umgeht den Cache bewusst (ein Refresh = ein Netzaufruf je Quelle).
- **R-4 Writer-Skips bei Nutzerformatierung:** nicht-kanonisches JSON wird nicht geschrieben (D6); betroffene Projekte sehen `formatting-not-canonical` und müssen einmalig formatieren.
- **R-5 Fleet-Schema-Kompatibilität:** `model_catalog` optional/additiv mit Feldlimits; alte Instanzen und bestehende Fleet-Tests dürfen nicht brechen.
- **R-6 Scope/Trace:** 3 PRs (Katalog+Admin, Discovery+Writer, Fleet); AC1–AC9 bleiben über PR-Grenzen tracebar.
- **R-7 Runtime-Scope:** ohne `opencode`-CLI im PATH ist der Installations-Katalog (`~/.config/opencode/…`, im Issue Quelle der 93 `commandcode`-Modelle) bewusst nicht lesbar (Determinismus/Privacy) — AC3 gilt dann nur für den Projektdatei-Anteil; der Fehler ist explizit (`no runtime catalog`), nicht still.
- **R-8 Writer-Konkurrenz (RVW2-09):** Hot-Write und Managed-Writer (`opencode_v2_config.py:868-890`) schreiben dieselbe Datei per Read-Modify-Write mit getrennten State-Namespaces (`model_catalog` vs. Managed-Keys); `io.write_checked` (`io.py:614-624`) prüft nur Byte-Gleichheit, hat **kein** CAS/keine mtime-Prüfung. Maßnahme: Hot-Write läuft nur im Admin-/Discovery-Pfad und **nie parallel zu einem laufenden `sync.py`** (Bediener-Invariante, im Plan als Vorbedingung festhalten); der Writer liest unmittelbar vor dem Schreiben und schreibt die Datei in **einem** `write_checked`-Aufruf (kein Teil-Schreiben); ein gleichzeitiger Sync-Lauf kann den Hot-Write verlieren (nicht umgekehrt) — dokumentiert, nicht still.
- **R-9 Kein Rückbau (RVW2-08):** abgeschaltetes Opt-in oder aus dem Katalog verschwundene Modelle lassen injizierte Keys stehen (D7); Projekte, die den Writer testen, müssen den Rückbau manuell einplanen.

## Trace-Anker: spec-id: SPEC-model-catalog-hotload

## Änderungen Rev.3

| Finding | Auflösung in Rev.3 |
|---|---|
| RVW2-1609-01 major | AC1 in zwei static-Fälle getrennt: mit Einträgen (KimiCode/Mammouth/Codex/ZCode) → `models` gefüllt, `error is None`; leer (Continue, `model-tiers: {}`) → `models: []`, `error == "static: empty catalog"`; IC-1-Tabelle um Spalte „statische Einträge“ erweitert |
| RVW2-1609-02 major | IC-4: Discovery-Kontext ohne modelsdev-Adapter/Resolver, `exclude_sources={"registry","modelsdev"}`, nur `runtime`/`provider-api` für `registry_live`-Provider, `fetch_*`-Menge unverändert; neuer purer Resolver `resolve_registry_model_id`/`is_unanimously_namespaced` in `provider_catalog`, Admin-Wrapper delegiert; AC6 umformuliert + AC8-Äquivalenztest |
| RVW2-1609-03 major | `CatalogContext.force: bool = False`, `CatalogAdapter.fetch(..., *, force: bool = False)`, `refresh()` setzt `force=True` und reicht durch; modelsdev-Adapter über `ctx.modelsdev_loader(force)` → bei `force` direkt `_load_from_models_dev_api`; Force-Cache-Regeln; AC2 daran gebunden |
| RVW2-1609-04 major | `ns = CatalogEntry.provider`, JSON-Key = `raw_id`; Schreiben nur in existierende `providers.<ns>`-Blöcke, sonst `skipped_reason="provider-block-missing: <ns>"`; `catalog-write-target` = `providers-models` \| `providers-models:<ns>` (mehrfach); AC4 um opencode-go und fehlenden Block erweitert |
| RVW2-1609-05 minor | Hotload-Response um `error` ergänzt (IC-3, AC4) |
| RVW2-1609-06 minor | Zitate korrigiert: `discover_models(_project_root)` (`:697`), vier URL-Konstanten inkl. `OPENCODE_ZEN_URL` (`:45`, Docstring `:701-702`), `apiRequest` (`fleet-ui.html:472`), `_load_from_models_dev_api` (`:3902`), `_load_from_sdk_snapshot` (`:3851`) |
| RVW2-1609-07 minor | Fleet-Limits feldweise: provider 64, source 64, fetched_at 200, catalog_version 16, count Integer ≥0 |
| RVW2-1609-08 minor | Rückbau als akzeptierte Konsequenz dokumentiert (IC-5 „Rückbau“, D7, R-9, Nicht-Ziel) |
| RVW2-1609-09 minor | R-8: Lock/Reihenfolge zum Managed-Writer (gemeinsame Datei, getrennte State-Namespaces, `write_checked` ohne CAS, nie parallel zum Sync, ein Schreibvorgang) |
| RVW2-1609-10 info | AC9: Docstring-Invariante von `_handle_get_model_suggestions` (`:6080-6084`) ausdrücklich mitzuziehen |
| RVW2-1609-11 info | Ein Fehlerformat definiert (`"<code>: <message>"`; `ProviderCatalog.error` = Join `"<source>: <…>"`), gilt für `SourceStatus`, `ProviderCatalog`, `HotloadResult`, Response-Felder |
