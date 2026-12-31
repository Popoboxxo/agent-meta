# Model Source Allowlist — Spec

> Status: APPROVED (2026-12-31)
> Freigabe: 2026-12-31 (User) — Q1–Q8 wie empfohlen entschieden (alle A), bindend.
> Datum: 2026-12-31
> Issue: #1776
> Design: `docs/specs/2026-12-31-model-source-allowlist-design.md` (D1–D8, bindende Entscheidungen)
> Klasse: L (Bounded, 9–20 Dateien; Review-Loop); F7: öffentlicher Config-/Schema-Contract betroffen → vorgelagertes Design
> Trace-Anker: `spec-id: SPEC-model-source-allowlist`
> Sprache: Englisch (Projektdoku-Sprache)

## Problem / Ziel / Nicht-Ziele

### Problem

Nach #1774 gibt es nur einen positiven Ausschlussmechanismus (`orchestrator(.provider-overrides.<P>).ignore-tiers|ignore-free|ignore-preferred|ignore-local`; `scripts/lib/model_resolution.py:147-156,172-191`; `scripts/lib/config.py:2905-2910`). Ein Projekt kann nicht positiv sagen „nur lokale Quellen", „nur kostenlose Cloud-Quellen" oder „lokal + kostenlos": es müsste jede nicht erlaubte Quelle einzeln ignorieren, und jede neue Pool-Quelle wäre still erlaubt. Zusätzlich ist unklar, ob eine solche Politik auch die Orchestrator-eigene Modellauflösung (Pin/Routing) treffen soll.

### Ziel

1. Positive Quellen-Allowlist `orchestrator.allowed-sources` und `orchestrator.provider-overrides.<P>.allowed-sources` mit genau vier Quellklassen `tiers`, `free`, `preferred`, `local` (D1). Provider-Liste ersetzt die globale Liste vollständig; abwesend/`null` = unbeschränkt (backward compatible).
2. `allowed-sources` drückt `local-only` (`[local]`), `free-only` (`[free]`), `local+free` (`[local, free]`), `tiers-only` (`[tiers]`) und unbeschränkt (abwesend/`null`) aus.
3. `orchestrator.apply-to-orchestrator` (boolean, Default `false`, Provider pro Key geerbt) unterwirft optional auch die Orchestrator-eigene Modellauflösung (Stage-0-Pin und Orchestrator-Rolle) derselben Allowlist (D4).
4. Compile-to-ignore: Quellen außerhalb der Allowlist werden wie `ignore-<src>: true` behandelt (D2) — bestehende Auflösung, Fallbacks, Pool-Anzeige, A2A-Pool-Guard, `local-workers`, `local-delegation` und Security-/Empty-Pool-Guards wirken ohne neuen Auflösungspfad mit.
5. Harte Last-Validierung neuer Fehlercodes (`allowed-sources.invalid`, `.empty`, `.unknown-source`, `.flag-type`, `.ignore-conflict`, `.local-workers-conflict`, `.override-all-conflict`) plus bestehende Codes (`orchestrator-model.ignored-source`, `model-routing.empty-pool`, `local-workers.ignored-local`, `local-delegation.unresolved`).
6. Consistency: Provenienz-trennung (Allowlist-Ignore ist kein explizites Flag), erweiterte `model-routing.summary`, drei neue WARN-Checks.
7. Schema, Beispiel-Config, Admin-UI/Server-Parität, Doku, CHANGELOG, Tests.
8. BC: ohne neue Keys bleiben Modellauflösung, Prompt-Bytes, Validator-/Consistency-Ergebnisse identisch. Keine Template-Textänderung, kein neuer Platzhalter, kein Golden-Re-Pin.

### Nicht-Ziele

- Keine Änderung an `_TIER_SEQUENCE`, `_KNOWN_TIERS`, `config/tier-presets.yaml`, `model_range`-Klemme, `tier_override`-Semantik, `model-tiers`, `model-aliases` (OMR-Freeze, ADR 0010).
- Kein `paid`/`cloud`-Token, kein `all`-Token, keine Modell-ID-Allowlist.
- Keine Änderung an Katalog/Bibliothek/Discovery (`scripts/lib/model_catalog.py`, `scripts/lib/model_library.py`, `config/model-sources.yaml`, `--update-models`); „Quelle" meint Routing-Quellklasse, nicht Discovery-Quelle.
- Keine Harness-/Runtime-Interception, kein Config-Auto-Write zur Laufzeit; keine Änderung an Spawn-Limits, `classify_spawn_class`, `local-delegation`-Policy-Feldern oder an `model-inherit-main-chat` (dessen Scope-Enum ist ein eigenes Feature).
- Keine Template-/Prompt-Textänderung, keine neuen Platzhalter, kein Golden-Re-Pin (D6).

### Semantik der Quellklassen und Modi (normativ)

| Token | bedeutet | kompiliertes Ignore |
|---|---|---|
| `tiers` | Tier-/Preset-/`role-defaults`-/`model-tiers`-Pfad (inkl. `model_range`-Klemme) | `ignore-tiers` |
| `free` | `free-models`-Collector | `ignore-free` |
| `preferred` | `preferred-models`-Collector | `ignore-preferred` |
| `local` | `local-models`-Collector (localhost/self-hosted) | `ignore-local` |

- Die Allowlist beschränkt nur; sie fügt **keinen** Fallback hinzu (D1 der Local-Model-Routing-Spec bleibt: `local` ist nie automatischer Fallback). Konsequenz: `local+free` in `model-routing: static` nutzt local nur über einen expliziten lokalen Pfad (`local-workers: true`, `local`-Token in `model-overrides`/`tier-overrides`, `model-override-all: local`, `local-delegation` dynamisch, oder Pin mit `apply-to-orchestrator: true`); sonst greift der Collector-Fallback auf `free`.
- Effektive Ignore-Map = explizites Scope-Ignore **OR** Allowlist-Exklusion (Cross-Scope-Schnittmenge).
- `paid`/`cloud` existieren als Quelle nicht; ein Modell kann in einem Pool und zugleich in `model-tiers` stehen — die Quellenklasse folgt der Pool-Zugehörigkeit (konservative Reihenfolge `free` → `preferred` → `local`, sonst `tiers`).

## Interface Contracts

> Konvention: alle Codeänderungen provider-agnostisch ( kein `if provider == ...` ), datengetrieben, stdlib + PyYAML. Last-Validierung: `ERROR: <config_path>: <code>: <message>` auf stderr, alle Findings gesammelt, dann `sys.exit(1)`. Resolver/Consistency nutzen bestehende `SyncLog`-/Finding-Kanäle.

### IC-1 — Resolver (`scripts/lib/model_resolution.py`)

```python
_SOURCE_ALLOWLIST_TOKENS: tuple[str, ...] = ("tiers", "free", "preferred", "local")
_ALLOWLIST_SOURCE_IGNORE_KEYS: dict[str, str] = {
    "tiers": "ignore-tiers",
    "free": "ignore-free",
    "preferred": "ignore-preferred",
    "local": "ignore-local",
}

def resolve_source_allowlist(project_config: dict, provider: str) -> dict:
    """Return {"allowed-sources": list[str] | None, "apply-to-orchestrator": bool}.

    Per-key precedence: orchestrator.provider-overrides.<P> > orchestrator > default.
    allowed-sources: absent/null in both scopes -> None (unrestricted); a provider
    list REPLACES the global list wholly (no merge). Defensive normalization (never
    raises): non-list value -> None; non-string entries dropped; unknown tokens are
    excluded from the effective list (load validation owns the error).
    apply-to-orchestrator: the first scope in which the key is present decides;
    literal boolean True/False -> that value; any present non-boolean -> False
    (fail-closed); absent in both scopes -> False (default).
    """

def resolve_effective_routing_scope(project_config: dict, provider: str,
                                    *, apply_allowlist: bool = True) -> dict:
    """resolve_routing_scope(...) plus compiled allowlist ignore flags.

    With apply_allowlist=True and allowed-sources is not None, every source token
    not in the list sets its ignore key True in the returned mapping.
    Explicit scope flags stay unchanged; resolve_routing_scope itself is untouched
    (explicit flags only, used by the explicit-flag consistency checks).
    """

def resolve_model_collectors(provider: str, provider_config: dict,
                             project_config: dict,
                             *, apply_allowlist: bool = True) -> dict:
    """Existing return keys plus additive "allowlist": {
        "allowed": list[str] | None,
        "excluded": list[str],   # tokens excluded by the allowlist for this provider
    }.
    "ignore" holds the EFFECTIVE booleans (explicit OR allowlist-derived) when
    apply_allowlist is True; with apply_allowlist=False "ignore" holds the explicit
    flags only and "allowlist"["excluded"] == [].
    """

def _resolve_tier_to_model(tier_or_alias, provider, provider_config,
                           project_config=None, *, apply_allowlist: bool = True) -> str
def _collector_fallback(provider, provider_config, project_config, role,
                        log=None, *, apply_allowlist: bool | None = None) -> str
def has_routing_effective_tiers(provider, provider_config, project_config,
                                *, apply_allowlist: bool = True) -> bool
```

Behavior contract:

- **Rollenabhängige Anwendung:** Worker-Rollen und alle Pool-Sichten (Collectors für `variables.py`, Consistency, `delegation_syntax.py`, Last-Validierung) nutzen `apply_allowlist=True` (Default). Die Orchestrator-Rolle (`role == ORCHESTRATOR_ROLE`) — `_resolve_orchestrator_pin`, `_resolve_orchestrator_pin`-Aufruf aus `resolve_model`, `_resolve_model_raw` für `orchestrator`, `_collector_fallback` für `orchestrator` — nutzt `apply_allowlist = resolve_source_allowlist(project_config, provider)["apply-to-orchestrator"]`.
- **`_resolve_orchestrator_pin`:** Pin in `_SOURCE_TOKENS` → effektiv ignoriert (Orchestrator-Sicht) ⇒ `SyncError("orchestrator-model.ignored-source: …")`; Pin in `_KNOWN_TIERS`/Legacy-Alias, während `tiers` in der Orchestrator-Sicht exkludiert ist ⇒ `orchestrator-model.ignored-source`; konkrete Modell-ID unverändert (explizites Literal). Leerer/ignorierter Collector bleibt `orchestrator-model.unresolved` (bestehend).
- **`_resolve_model_raw`:** `ignore_tiers` und `allow_local_for_security` aus der effektiven Scope-Sicht (Worker: Allowlist; Orchestrator: `apply-to-orchestrator`); Token-`local`-Pfade, `local-workers`, `model-override-all`-Pfad unverändert in der Reihenfolge — nur die Exklusion wirkt über die effektive Scope-Sicht / Collector-`ignore`.
- **`_collector_fallback`:** Kandidaten `free + preferred` aus der effektiven Collector-Sicht ⇒ exkludierte Quellen liefern keine Kandidaten; kein neuer Fallback, kein Cross-Fallback zu `local`. Leeres Ergebnis ⇒ `""` + bestehende Warnung (`model-source.unmapped`/`model-tier.unmapped`).
- **`has_routing_effective_tiers`:** nutzt effektives `ignore-tiers` (Default `apply_allowlist=True`).
- **`resolve_model_collectors`-Metadaten:** `allowlist.excluded` listet die durch die Allowlist (nicht durch explizite Flags) exkludierten Tokens in kanonischer Reihenfolge `tiers, free, preferred, local`; `allowlist.allowed` ist `None` oder die effektive Liste.
- **`local-delegation`/D10:** nutzt die effektive Worker-Sicht; `local` exkludiert ⇒ `ignore-local` effektiv ⇒ bestehende Ablehnung `ignored-local` im §4b-Vertrag (kein neuer Reason, keine Textänderung, keine Session-Ausnahme).
- **`classify_spawn_class`:** unverändert (Klassen unverändert; Collector-Pools reflektieren die Allowlist bereits über `resolve_model_collectors`).
- **`_classify_model_source(provider, provider_config, project_config, model_or_token) -> str | None`** (neuer Helfer in `model_resolution.py`, für Validierung und Consistency): Token in `_SOURCE_TOKENS` → dieser Token; Token in `_KNOWN_TIERS`/Legacy-Alias → `"tiers"`; konkrete ID → Mitgliedschaft in den Provider-Pools in konservativer Reihenfolge `free` → `preferred` → `local`, sonst Mapping in `model-tiers`/aktivem Preset/`provider-tier-overrides` → `"tiers"`, sonst `None` (unklassifiziert); defensiv, wirft nie.
- Kein neues Modul, keine Provider-Namensbranche, stdlib + PyYAML.

### IC-2 — Schema (`config/project-config.schema.json`)

| Pfad | Typ | Default | Regeln |
|---|---|---|---|
| `orchestrator.allowed-sources` | array \| null, Items enum `tiers\|free\|preferred\|local` | `null` | `uniqueItems: true`, `minItems: 1`; `null`/abwesend = unbeschränkt; Beschreibung nennt die Modi local-only/free-only/local+free |
| `orchestrator.apply-to-orchestrator` | boolean | `false` | provider-scope erbt pro Key; nur echtes JSON-Boolean |
| `orchestrator.provider-overrides.<P>.allowed-sources` | wie global | erbt (Ersetzung) | Provider-Liste ersetzt die globale Liste vollständig |
| `orchestrator.provider-overrides.<P>.apply-to-orchestrator` | boolean | erbt pro Key | Provider-Wert gewinnt |

`schemas/provider-entry.schema.json` bleibt unverändert (kein Registry-Key).

### IC-3 — Load-Validierung (`scripts/lib/config.py`)

Konstanten additiv:

```python
_ALLOWLIST_SOURCES = ("tiers", "free", "preferred", "local")
_ALLOWLIST_IGNORE_KEYS = ("ignore-tiers", "ignore-free", "ignore-preferred", "ignore-local")
# _ROUTING_PROJECT_KEYS += "allowed-sources", "apply-to-orchestrator"
```

Erweiterung von `_validate_model_routing(config, config_path, provider_config, active_set)`:

1. **Shape pro Scope** (`_routing_scopes` = global + jeder `provider-overrides.<P>`):
   - `allowed-sources` vorhanden und nicht `None`: kein `list` → `allowed-sources.invalid`; leere Liste → `allowed-sources.empty`; nicht-String-Eintrag oder Duplikat → `allowed-sources.invalid`; Token nicht in `_ALLOWLIST_SOURCES` → `allowed-sources.unknown-source` (Meldung nennt die vier erlaubten Tokens).
   - `apply-to-orchestrator` vorhanden und kein literales Boolean (Python `bool`; `"true"`/`"false"`-Strings, `0`/`1`, `null`, Liste, Mapping abgelehnt) → `allowed-sources.flag-type`.
   - `allowed-sources` vorhanden (auch `null`? nein: nur wenn Key gesetzt ist, Wert beliebig) **und** irgendein Key aus `_ALLOWLIST_IGNORE_KEYS` im selben Scope gesetzt → `allowed-sources.ignore-conflict` (eine Meldung pro Scope, nennt die kollidierenden Keys).
2. **Effektive Prüfungen pro targeted Provider**:
   - **Pin** (bestehende Codes): `apply = resolve_source_allowlist(config, provider)["apply-to-orchestrator"]`; Pin in `_SOURCE_TOKENS` und effektiv ignoriert in der Orchestrator-Sicht → `orchestrator-model.ignored-source`; Pin in `_KNOWN_TIERS`/Alias, während `tiers` in der Orchestrator-Sicht exkludiert ist → `orchestrator-model.ignored-source`; unverändert `orchestrator-model.unresolved`/`global-nonportable`/`double-pin`/`conflict`.
   - **`local-workers`**: effektives `local-workers: true` + effektive Allowlist schließt `local` aus → NEU `allowed-sources.local-workers-conflict` (vor `local-workers.ignored-local`; explizites `ignore-local: true` bleibt `local-workers.ignored-local`). Übrige `local-workers.*`-Prüfungen unverändert auf effektiver Sicht.
   - **`model-override-all.<P>`** nicht leer: `src = _classify_model_source(...)`; `src is not None` und `src` von der effektiven Worker-Allowlist ausgeschlossen → NEU `allowed-sources.override-all-conflict`; `src is None` → kein Last-Fehler (Consistency-Warnung).
   - **`model-inherit-main-chat.<P>`** truthy + effektive Allowlist vorhanden → kein Last-Fehler (Consistency-Warnung `model-source-allowlist.inherit-shadow`).
   - **Pool-Prüfungen** (`model-routing.empty-pool`, `model-routing.security-local-only`, `model-routing.security-free-only`) laufen auf der effektiven Collector-`ignore`/Pools (durch D2 automatisch korrekt); `_routing_project_configured` erkennt die neuen Keys über `_ROUTING_PROJECT_KEYS`.
3. Alle Findings gesammelt ausgeben, `sys.exit(1)`; Validatoren werfen nie bei malformed Werten (Admin-400-Pfad).

### IC-4 — Consistency (`scripts/lib/consistency/model_routing.py`)

- **Explizit getrennt von Allowlist:** die Flag-Findings `model-routing.ignore-static` und `model-routing.ignore-dead` prüfen `resolve_routing_scope` (explizite Flags) statt der effektiven Collector-`ignore`; allowlist-exkludierte Quellen erzeugen dort kein Finding (die Information steht in `model-routing.summary`). Pool-/Security-Prüfungen nutzen weiter die effektive Sicht.
- **`model-routing.summary`** (erweitert): wenn `allowed-sources` (global oder Provider) gesetzt ist, wird `allowlist=<komma-getrennte erlaubte Tokens>` angehängt; Projekte ohne neue Keys unverändert.
- Neue Checks (WARNING/INFO, nie ERROR, nie Duplikat der IC-3-Codes, kein Finding ohne neue Keys):
  - `model-source-allowlist.inherit-shadow` (WARNING): Allowlist effektiv vorhanden und `model-inherit-main-chat.<P>` aktiv (heute `true`; unter dem künftigen Scope-Enum `all`) — das Modell wird zur Laufzeit geerbt und ist nicht allowlist-gebunden.
  - `model-source-allowlist.unclassified-override` (WARNING): `model-override-all.<P>`-Literal ist keiner Quelle zuzuordnen (`_classify_model_source` → `None`).
  - `model-source-allowlist.literal-override` (WARNING): eine explizite statische Per-Rolle-Zuweisung (Provider-/flaches `model-overrides`, `tier-overrides`, `role-defaults`) löst auf ein Modell einer ausgeschlossenen Pool-Quelle auf (eine Meldung pro Provider, nennt Rollen).

### IC-5 — Driver/Render (`scripts/lib/agent_sync.py`, `scripts/lib/variables.py`)

- `_MODEL_ROUTING_DRIVER_KEYS` additiv um `"allowed-sources"` und `"apply-to-orchestrator"` erweitert; `_model_routing_driven` meldet dadurch true (bestehende Schleife über alle Scopes), Provider-Flags/Pool-Block werden pro Provider berechnet.
- `variables.py` braucht keine Codeänderung: `_active_pool_sources`/`_model_pool_block`/`_model_routing_flags` lesen `resolve_model_collectors` (effektives Ignore) → exkludierte Quellen verschwinden aus den Pool-Zeilen, `ORCH_DYNAMIC_LOCAL` wird bei exkludiertem `local` false.
- **Kein** neuer Platzhalter, keine Template-/Rule-Textänderung, kein Template-Version-Bump, kein Golden-Re-Pin.

### IC-6 — Admin/UI/Doku

- `scripts/admin-server.py`: der bestehende Pre-Write-Guard (`_guard_orchestrator_model_routing_write`) ruft `_validate_model_routing` → die neuen Codes erscheinen automatisch als HTTP 400; keine Codeänderung erwartet, Tests verpflichtend.
- `docs/ui/admin-ui.html`:
  - General-Panel: „Allowed sources"-Checkbox-Gruppe (`tiers`, `free`, `preferred`, `local`): keine angehakt ⇒ Key abwesend (= unbeschränkt); ≥1 angehakt ⇒ Array in kanonischer Reihenfolge `tiers, free, preferred, local` (nie leeres Array). „Apply to orchestrator"-Checkbox: angehakt ⇒ `true`, nicht angehakt ⇒ Key gelöscht (Default `false`).
  - Provider-Overrides-Panel: gleiche Gruppe mit Inherit-Semantik: keine angehakt ⇒ Key abwesend (globale Liste erben); angehakt ⇒ explizites Array ersetzt global. `apply-to-orchestrator`-Checkbox mit per-Key-Inherit (nicht angehakt = abwesend = erben).
  - Unbekannte Keys bleiben beim Laden/Speichern erhalten (clone-on-load).
- Doku: `docs/api/admin-ui-reference.md` (Unterabschnitt im Orchestrator-Routing-Bereich), `templates/configs/agent-meta.config.example.yaml` (kommentiertes `allowed-sources`/`apply-to-orchestrator` global + Provider-Beispiel mit local-only/free-only/local+free), `CHANGELOG.md`-Eintrag.

## Datenfluss

`project.yaml` → `load_config` → `_validate_model_routing` (harte Shape-/Konflikt-Codes) → `resolve_source_allowlist(provider)` → `resolve_effective_routing_scope` (explizite Ignore OR Allowlist-Exklusion) → `resolve_model_collectors` (`ignore` effektiv + `allowlist`-Metadaten) → Konsumenten: `resolve_model`/`_resolve_orchestrator_pin`/`_resolve_model_raw`/`_collector_fallback` (Rolle: Worker = Allowlist, Orchestrator = `apply-to-orchestrator`), `variables.py` Pool-Block/Flags, `delegation_syntax.resolve_model_override`, `consistency/model_routing.py`, Admin-Pre-Write-Guard.

## Acceptance Criteria (nummeriert, testbar)

1. `orchestrator.allowed-sources: [local]` → `resolve_source_allowlist` liefert `{"allowed-sources": ["local"], "apply-to-orchestrator": False}`; `resolve_model_collectors(...)["ignore"] == {tiers: True, free: True, preferred: True, local: False}`; `["allowlist"]["excluded"] == ["tiers", "free", "preferred"]`.
2. `[free]` → nur `free` aktiv; `[local, free]` → `local`+`free` aktiv, `tiers`/`preferred` exkludiert; `[tiers]` → nur Tier-Pfad aktiv (`free`/`preferred`/`local` exkludiert).
3. Abwesend/`null` (global und Provider) → `{"allowed-sources": None, "apply-to-orchestrator": False}`; Collector-`ignore`, Modellauflösung, Pool-Block, Validierungs- und Consistency-Ausgabe identisch zum Baseline (BC-Test).
4. Provider-Liste ersetzt global vollständig: global `[local]`, Provider `[free]` → Provider-Effektivliste `[free]`.
5. `apply-to-orchestrator`: Provider gewinnt pro Key, abwesend erbt global, beidseitig abwesend → `False`; nicht-Boolean in Config → Load-ERROR `allowed-sources.flag-type`; Resolver fail-closed `False`.
6. Shape-Codes: kein Listenwert → `allowed-sources.invalid`; `[]` → `allowed-sources.empty`; unbekanntes Token (z. B. `paid`, `all`) → `allowed-sources.unknown-source`; Duplikat/Nicht-String → `allowed-sources.invalid`; jeweils `exit 1` mit `ERROR: …` auf stderr.
7. Same-Scope-Konflikt: global `allowed-sources` + global `ignore-free: true` → `allowed-sources.ignore-conflict`; analog im Provider-Block; cross-scope (global `ignore-free: true`, Provider `allowed-sources: [local, free]`) gültig und `ignore-free` bleibt effektiv `True` (Schnittmenge).
8. `local-workers: true` + Allowlist ohne `local` → `allowed-sources.local-workers-conflict`; mit explizitem `ignore-local: true` → bestehendes `local-workers.ignored-local`; mit Allowlist inkl. `local` + aktivem Local-Pool → gültig, Worker lösen lokales Modell auf.
9. `local` exkludiert + `local-delegation.mode != off` → bestehendes `local-delegation.unresolved`; kein neuer Code.
10. `model-override-all.<P>: local` + Allowlist ohne `local` → `allowed-sources.override-all-conflict`; Tier-Token bei exkludiertem `tiers` → derselbe Code; konkrete ID, die Mitglied eines exkludierten Pools ist → derselbe Code; unklassifiziertes Literal → kein Last-Fehler.
11. `model-inherit-main-chat.<P>: true` + Allowlist → Last gültig; Consistency-WARN `model-source-allowlist.inherit-shadow`; kein ERROR.
12. Pin: `provider-overrides.<P>.model: local` mit Allowlist `[free]` + `apply-to-orchestrator: false` → gültig (Pin löst auf); mit `apply-to-orchestrator: true` → `orchestrator-model.ignored-source`; Tier-Pin `powerful` mit `apply-to-orchestrator: true` und `tiers` exkludiert → `orchestrator-model.ignored-source`.
13. Worker-Auflösung: `allowed-sources: [local]` + `local-workers: true` + gefülltem `local-models` (+ Security-Opt-in wo nötig) → Worker-Rollen lösen lokales Modell auf; `allowed-sources: [local]` ohne lokalen Pfad und mit Projekt-Routing-Keys → `model-routing.empty-pool` (bestehender Code).
14. `_collector_fallback` liefert nie ein Modell einer exkludierten Quelle und fügt keinen Fallback hinzu: mit Allowlist `[local]` ohne lokalen Pfad ergibt ein Tier-Token `""` + bestehende Unmapped-Warnung (kein `free`/`preferred`-Pick, kein stiller externer Fallback).
15. A2A `resolve_model_override` lehnt ein `model_override` ab, dessen Modell nur einem exkludierten Pool angehört (effektive Collector-`ignore`), ohne neuen Codepfad.
16. Rollen-Plumbing: Worker-Rollen nutzen `apply_allowlist=True`, die Orchestrator-Rolle `apply-to-orchestrator`; `has_routing_effective_tiers` nutzt default die Worker-Sicht.
17. Render: mit gesetztem `allowed-sources` aktiviert der Driver-Key den Merge, und `ORCH_MODEL_POOL_BLOCK` listet nur erlaubte aktive Quellen; ohne neue Keys sind die Prompt-Bytes identisch zum Baseline (BC-Test).
18. Consistency: allowlist-abgeleitete Ignore erzeugen kein `model-routing.ignore-static`/`model-routing.ignore-dead` als explizite Flags; `model-routing.summary` nennt die Allowlist; `model-source-allowlist.literal-override` warnt bei Per-Rolle-Literalen aus exkludierten Pools.
19. Admin-UI: General- und Provider-Panel editieren beide Keys mit der dokumentierten Unset-/Inherit-Semantik; kein Haken ⇒ Key entfernt; nie leeres Array; unbekannte Keys überleben Round-Trip.
20. Admin-Server-Guard: ungültige `allowed-sources` (`[]`, unbekanntes Token, falscher Flag-Typ) → HTTP 400 mit passendem Code-Text, `project.yaml` byte-unverändert; gültiger Write persistiert.
21. Schema: `orchestrator.allowed-sources` und `provider-overrides.<P>.allowed-sources` sind array/null mit enum `tiers|free|preferred|local`, `uniqueItems`, `minItems: 1`; `apply-to-orchestrator` ist boolean. Die Defaults (`allowed-sources: null`, `apply-to-orchestrator: false`) gelten nur für den GLOBALEN Scope; der Provider-Override-Scope trägt keinen Schema-Default und erbt pro Key (explizites Provider-`allowed-sources: null` setzt die globale Liste auf unbeschränkt zurück; explizites `false` überschreibt ein globales `true`).
22. D10: bei exkludiertem `local` bleibt eine Runtime-Lokaldelegations-Instruktion mit bestehendem `ignored-local` abgelehnt; keine §4b-Textänderung, keine neue BC-Ausnahme.
23. Doku: `docs/api/admin-ui-reference.md`, `templates/configs/agent-meta.config.example.yaml`, `CHANGELOG.md` beschreiben Keys, Semantik und Modi (local-only/free-only/local+free); `docs/INDEX.md` listet Design, Spec und Plan.
24. Provider-agnostisch (kein `if provider == …`), stdlib + PyYAML, OMR-Freeze unberührt (`_TIER_SEQUENCE`, `_KNOWN_TIERS`, `tier-presets.yaml`, `model_range`, `tier_override`, `model-tiers`, `model-aliases`).

## Offene Fragen (Q-Liste mit Empfehlung)

**Q1–Q8 sind mit der Freigabe 2026-12-31 wie empfohlen entschieden (bindend).**

| ID | Frage | Entscheidung (2026-12-31, User: wie empfohlen) |
|---|---|---|
| Q1 | Quellklassen und Token-Raum: nur `tiers\|free\|preferred\|local`? Kein `paid`/`cloud`, kein `all`? | Ja, genau vier Tokens; abwesend/`null` = unbeschränkt; `paid`/`cloud`/`all` → `allowed-sources.unknown-source`. Preis-/Katalogklassifikation ist nicht Routing-Schicht (#1609/#1720). |
| Q2 | `allowed-sources` ↔ `ignore-*`: harter Konflikt oder Schnittmenge? | Im selben Scope harter Fehler `allowed-sources.ignore-conflict` (jedes gesetzte `ignore-*` neben `allowed-sources`); über Scopes Schnittmenge. |
| Q3 | `local-workers: true` ohne `local` in der Allowlist: eigener harter Fehler oder bestehender `local-workers.unresolved`-Pfad? | Eigener harter Fehler `allowed-sources.local-workers-conflict`; explizites `ignore-local` bleibt `local-workers.ignored-local`. |
| Q4 | `apply-to-orchestrator` (Default/Inherit) mit `model-inherit-main-chat`/`model-override-all`: | Default `false`, per Key geerbt; inherit (bool `true`, künftig `all`) → WARN `model-source-allowlist.inherit-shadow`; `model-override-all` klassifiziert in ausgeschlossene Quelle → harter Fehler `allowed-sources.override-all-conflict` unabhängig von `apply-to-orchestrator`; unklassifiziertes Literal → WARN. |
| Q5 | D10-Runtime-Instruktionen: Session-Ausnahme oder keine? | Keine Ausnahme; Allowlist gewinnt; Ablehnung über bestehendes `ignored-local` (kein Prompt-Text-/Golden-Change). |
| Q6 | Per-Rolle-Literale (`model-overrides.<P>.<role>`, flaches `model-overrides.<role>`, `tier-overrides.<role>`, `role-defaults`): hart oder nur warnen? | Nur Consistency-WARN `model-source-allowlist.literal-override` (explizite Bindung, keine Quellenwahl); kein harter Fehler. |
| Q7 | Ist `tiers` ein vollwertiger Allowlist-Eintrag? | Ja (Tier-/Preset-/`role-defaults`-Pfad; Ausschluss kompiliert zu `ignore-tiers`). |
| Q8 | Kompatibilität mit `model-inherit-scope` (off\|all\|orchestrator, APPROVED 2026-12-29, Plan `geplant`): | Implementierung liest den Inherit-Zustand über den zentralen Helper, falls vorhanden (Shadow nur bei `all`), sonst heutige Bool-Semantik; nicht blockieren. |

## Risiken

| ID | Risiko | Mitigation |
|---|---|---|
| R1 | Allowlist-Exklusion erscheint als explizites Ignore-Flag in Consistency | Provenienz `allowlist.excluded`; Flag-Checks nutzen explizite Scope-Flags (IC-4, AC 18) |
| R2 | Overlap mit `model-inherit-main-chat`/`model-override-all` unklar | Matrix AC 10–12; inherit nur WARN, klassifiziertes override-all hart |
| R3 | `model-inherit-scope`-Feature ändert Bool-Semantik | zentraler Inherit-Helfer, Shadow nur bei `all` (Q8) |
| R4 | „local+free" in `static` nutzt kein local | Semantik-Abschnitt + Beispiel-Config; Allowlist fügt nie Fallback hinzu (AC 13/14) |
| R5 | Prompt-Bytes ändern sich für Projekte mit neuem Key | gewollt; BC-Test ohne Key (AC 3/17) |
| R6 | Zwei Ignore-Mechanismen im selben Scope | harter Fehler `allowed-sources.ignore-conflict` (AC 7) |
| R7 | Unklassifizierte Literale umgehen die Allowlist | dokumentiert (D7), WARN `model-source-allowlist.unclassified-override`/`literal-override` |
| R8 | Bestehende Tests pinnen `ignore`-Shape oder Fehlermeldungen | gezielte Testanpassung nur wo neue Additivfelder (`allowlist`-Key) erwartet werden; BC-Tests bleiben |
| R9 | Paralleler offener Draft-PR #1833 (feat/intent-routing-1a) berührt `scripts/lib/model_resolution.py`, `scripts/lib/config.py`, `config/project-config.schema.json` sowie `CHANGELOG.md` und `docs/INDEX.md` | Vor der Umsetzung Merge-Reihenfolge/Rebase gegen #1833 klären; dieser Doku-PR ist additiv (3 neue Dateien + INDEX-Zeilen) |
