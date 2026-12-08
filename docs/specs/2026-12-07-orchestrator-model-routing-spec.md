# Orchestrator Model Routing (OMR) — Spec

> Status: APPROVED (2026-12-08) · Rev. 4 (Review Runde 3 eingearbeitet, 2026-12-08)
> Datum: 2026-12-07 (Rev. 3: 2026-12-08) | Basis: `main` @ `87f68a5e`, `VERSION` 2.0.0-beta.13 (Analyse begonnen auf `47f8e201`/beta.11; alle referenzierten Dateien unverändert)
> Klasse: **XL / Architectural** (>20 Dateien; öffentliche Contracts, Datenmodell/Schema, mehrere Subsysteme)
> Dokument: `docs/specs/2026-12-07-orchestrator-model-routing-spec.md`
> Review: `concept-reviewer` 2026-12-07 → `CHANGES_REQUESTED` (0 BLOCKER, 8 MAJOR, 15 MINOR, 1 INFO) → Rev. 2; Re-Review 2026-12-08 → `CHANGES_REQUESTED` (0 BLOCKER, 2 MAJOR, 4 MINOR, 1 INFO) → Rev. 3; Re-Review 3 2026-12-08 → `APPROVED` (0 MAJOR/BLOCKER, 4 MINOR, 1 INFO) → Rev. 4 (siehe „Review Runde 1–3")
> Entscheidungen (Nutzer, 2026-12-07): Registry-Defaults + Projekt ersetzt; harte Fehler bei Modellkonflikten; harte Fehler `inherit` × `orchestrator-decides`; Security-Free nur per Opt-in; `free` ist kein Tier; Capability `runtime_model_override` konservativ; Admin-UI im Scope; Gemini `model-literal` per Rollen-Ausnahme.

## Problem

Die Modellwahl in agent-meta ist heute vollständig statisch zur Sync-Zeit (`scripts/lib/roles.py:381-562`) und der Orchestrator hat keine Möglichkeit, das Modell einer Delegation zu bestimmen:

1. **Kein Orchestrator-eigener Modell-Pin.** Das Orchestrator-Modell kommt aus `role-defaults.yaml` (`orchestrator: model: balanced`, `config/role-defaults.yaml:8-21`) und wird von `model-inherit-main-chat` bzw. `model-override-all` überschrieben. Es gibt keinen Schlüssel, der das Orchestrator-Modell unabhängig davon fixiert.
2. **Keine Modell-Pools.** Tiers sind Einzelwerte (`model-tiers` = `stringMap`, `schemas/provider-entry.schema.json:299-301`); Listen kostenloser oder bevorzugter Modelle existieren nicht.
3. **Tier-Wahl je Delegation ist bislang Prosa.** Die Orchestrator-Rolle behauptet sie in ihrer Beschreibung (`config/role-defaults.yaml:13-15`), und `payload.tier_override` ist dokumentiert (`config/delegation-syntax.yaml:49-54`) — aber ausdrücklich dormant (`scripts/lib/delegation_syntax.py:596-602`, `rules/1-generic/a2a-delegation-gates.md:119`): kein Runtime-Dispatch-Parameter.
4. **Kein Runtime-Modell-Parameter ist verifiziert.** Kein Dispatch-Tool im Repo trägt einen belegten `model`-Parameter (`config/delegation-syntax.yaml`: Claude `:32`, Opencode `:78`, Gemini `:111`, Codex `:251`, ZCode `:284`, KimiCode `:313`, Mammouth `:221`, Continue `:140`, Copilot `:191`). Agent-Modelle kommen aus der Frontmatter der Agent-Datei.
5. **Stiller Fallback auf das Main-Chat-Modell.** `_resolve_tier_to_model()` liefert `""` für einen Tier, den der Provider nicht mapped (`scripts/lib/roles.py:310-312`); ein leeres Modell lässt `inject_model_field()` das Feld weglassen → Vererbung vom Main Chat. Bei `model-inherit-main-chat.Opencode: true` (`.meta-config/project.yaml:349-351`) gilt das heute für alle Opencode-Agenten. Das ist teuer, wenn das Main-Chat-Modell nicht `opencode-go/*` ist (`config/pricing-overlay.yaml:61-72` vs. `:86-161`).

## Ziel

Eine orthogonale, provider-agnostische Routing-Achse unter `orchestrator:`:

1. **Orchestrator-Modell fixieren** (`orchestrator.model` global und je Provider), unabhängig von `model-inherit-main-chat` und `model-override-all` (Konflikte sind harte Fehler).
2. **Modellwahl-Betriebsart** `orchestrator.model-routing: static | orchestrator-decides` (`static` Default).
3. **Drei Auswahlquellen**, einzeln und kombinierbar abschaltbar:
   - Tiers (bestehend, provider-spezifisch aufgelöst),
   - `free-models` (Liste, mehrere Einträge),
   - `preferred-models` (Liste, mehrere Einträge).
4. **Optionale Eignungsbeschreibung** je Sammler-Eintrag (`best_for`).
5. **Unabhängige Ignore-Schalter** `ignore-tiers`, `ignore-free`, `ignore-preferred` global und per Provider; jede Kombination ist zulässig, solange ein effektiver Pool übrig bleibt.
6. **Fallback bei leeren Tiers** (`model-tiers: {}`): die nicht ignorierten Sammler übernehmen.
7. **Lautes Degradieren**: `orchestrator-decides` ist nur mit verifizierter Runtime-Capability wirksam; sonst WARNUNG und statisches Verhalten.
8. **Keine Multi-Datei-Explosion**: genau ein Agent-Artefakt je Rolle und Provider.

## Nicht-Ziele

- Kein neuer Dispatch-Mechanismus und kein Provider-Name im Syncer.
- Kein Behaupten eines Runtime-Modell-Parameters ohne Probe (Capability bleibt UNVERIFIED).
- Keine Multi-Datei-Varianten (`developer--<model>.md`) und keine Änderung der Rollen-Registry.
- Keine Änderung der bestehenden `tier_override`-Semantik (Tiers only, dormant).
- Keine Änderung an `_TIER_SEQUENCE`, `model-tiers`, `model-aliases`.
- Keine automatische SE-Kaskade.
- Keine Laufzeit-Durchsetzung der Security-Guardrail (Prompt-Konvention wie `tier_override`, gleiche akzeptierte Grenze).
- Kein neuer Modell-Registry-Sync und keine Preisverifikation als Pflicht.

## Begriffe

| Begriff | Bedeutung |
|---|---|
| Quelle (source) | `tiers` \| `free` \| `preferred` |
| Sammler (collector) | `free-models` / `preferred-models` — Liste von `string` oder `{model, best_for}` |
| Routing-Scope | effektive Werte nach `provider-overrides.<P>` > global > Default, je Provider |
| Modell-Pin | `orchestrator.model` bzw. `provider-overrides.<P>.model` — fixiert nur die Orchestrator-Rolle |
| Effektiver Pool | Vereinigung der nicht ignorierten, nicht leeren Quellen eines Providers |
| Effektive Tiers | Provider-`model-tiers` oder Tiers des aktiven Presets (projektlokal inklusive) |
| Runtime-Capability | `runtime_model_override` in `config/provider-capabilities.yaml` (surface-skopiert) |

## Klassifikation

| Kriterium | Befund |
|---|---|
| Dateizahl | ~30–35 (Schemas, Registry, Capability, roles, provider_transform, config, variables, delegation_syntax, agent_sync, sync_pipeline, neues Consistency-Modul, A2A-Schema, Rule, orchestrator.md, Admin-UI HTML+Server, Example-Config, 5–7 Testdateien, 2 Szenarien, Registry, INDEX, CHANGELOG) |
| Contract | ja — `project.yaml`, Provider-Registry, `provider-capabilities`, Orchestrator-Prompt, A2A-Envelope |
| Datenmodell/Schema | ja — `orchestrator`-Block, `provider-entry.schema.json`, `a2a-handoff.schema.json` |
| Subsysteme | Config-Validierung, Modell-Auflösung, Agent-Render, Delegation/A2A, Consistency, Admin-UI, Tests/Docs |
| Ergebnis | **XL, Architectural** → Spec + Review-Loop + Approval, dann Plan |

## Architekturprüfung: Provider-Feasibility (Runtime-Spawn)

Kernbefund: „Orchestrator entscheidet das Modell pro Delegation" hat heute keinen Durchsetzungspunkt. Ein Runtime-Modell-Parameter ist nirgends im Repo verifiziert; die einzige dokumentierte Token-Liste ist Gemini/Antigravity `inherit|flash|pro` (`config/ai-providers.yaml:194-195`, live UNVERIFIED, #860). `flash_lite` ist im Repo nicht belegt (externe Behauptung, nicht übernommen).

| Provider | Dispatch-Surface | Runtime-`model` | Bewertung |
|---|---|---|---|
| Gemini (Antigravity-Surface) | `invoke_subagent("<agent>", "<task>")` | `inherit\|flash\|pro` dokumentiert, live UNVERIFIED | **einziger Kandidat**; Capability-Overlay `antigravity: supported true, UNVERIFIED` → degradiert bis Probe |
| Gemini (CLI-Surface) | kein Dispatch-Tool (Main Session dispatcht) | – | statisch |
| Claude | `Agent(subagent_type=…, prompt=…)` | nicht dokumentiert | statisch |
| Opencode | `subagent(agent=…, description=…, prompt=…)` | nur `agent` source-verifiziert (`config/provider-capabilities.yaml:236-243`) | statisch |
| Codex | `spawn_agent(agent_type=…, message=…)` | nicht dokumentiert | statisch |
| KimiCode | `Agent(…)` / `AgentSwarm(…)` | nicht dokumentiert | statisch |
| ZCode | `Agent(subagent_type=…, prompt=…)` | nicht dokumentiert | statisch |
| Mammouth | `@agent` | nicht dokumentiert | statisch |
| Continue / Copilot | `@agent` | nicht dokumentiert | statisch |

Konsequenzen:

- `orchestrator-decides` ist ein **Opt-in mit ehrlicher Degradation**: ohne effektive Capability bleibt die statische Auflösung; die Auswahl wird als Advisory-Policy gerendert, nie als erzwungene Modellwahl.
- Die bestehende **Rollen-/Tierwahl** (`junior-developer`/`developer`/`senior-developer`/`principal-developer` → unterschiedliche Modelle) ist der heute einzig wirksame „Orchestrator entscheidet"-Mechanismus; die Spec baut darauf auf.
- Sammler dienen (a) statischen Fallbacks (`free[0]`, `preferred[0]`), (b) dem Prompt-Pool inkl. `best_for`, (c) der Validierung gegen `model-format`, v2-Pattern und `model-catalog`.
- Die Orchestrator-Fixierung ist statisch über die Frontmatter lösbar; bei Gemini greift providerweit `model-literal: inherit` (`scripts/lib/provider_transform.py:727-732`) → Per-Rollen-Ausnahme `model-literal-overrides` (IC-2).

## Interface Contracts

### IC-1: Projekt-Config (`config/project-config.schema.json`)

Neue Keys unter `orchestrator.properties` (global) und `orchestrator.provider-overrides.<P>`:

```yaml
orchestrator:
  model: powerful                  # optional; global nur Tier/Legacy-Alias
  model-routing: static            # static (default) | orchestrator-decides
  ignore-tiers: false              # bool, default false
  ignore-free: false
  ignore-preferred: false
  allow-free-for-security: false   # Opt-in für Free-Only + Security-Rollen (global + per Provider)
  provider-overrides:
    Opencode:
      model: opencode-go/kimi-k3   # konkrete ID, free, preferred nur hier
      model-routing: orchestrator-decides
      ignore-tiers: true
      ignore-free: false
      ignore-preferred: true
      allow-free-for-security: false
      free-models:                 # ersetzt die Registry-Liste vollständig
        - model: opencode-go/deepseek-v4.1-flash
          best_for: "Schnelle Routine-Tasks, einfache Bugfixes, Suche"
        - opencode-go/qwen3.7-plus
      preferred-models:
        - model: opencode-go/deepseek-v4-pro
          best_for: "Komplexe Architektur, Security-Reviews, schwierige Bugs"
      model-literal-overrides:     # Provider-Literal je Rolle (Projekt-Override, IC-2)
        orchestrator: pro
```

Regeln:

- `free-models`/`preferred-models` existieren **nur** im Provider-Scope (global wären sie provider-ambig) und nur im Projekt als Override; Registry-Defaults siehe IC-2.
- `orchestrator.model` global ist ein Tier oder Legacy-Alias; konkrete Modell-IDs sowie `free`/`preferred` sind dort ERROR (`orchestrator-model.global-nonportable`), weil sie nicht für alle aktiven Provider gelten.
- Der globale `orchestrator`-Block hat `additionalProperties: true` (`config/project-config.schema.json:3125`); `provider-overrides` hat `additionalProperties: false` (`:3116`) → die Provider-Keys (inkl. `model-literal-overrides` als StringMap Rolle → Literal) **müssen** dort deklariert werden.
- Defaults ohne Keys: `static`, alle Ignore-Flags `false`, `allow-free-for-security: false`.

### IC-2: Provider-Registry (`config/ai-providers.yaml` + `schemas/provider-entry.schema.json`)

```yaml
# config/ai-providers.yaml, je Provider optional
free-models:
  - model: opencode-go/deepseek-v4.1-flash
    best_for: "Schnelle Routine-Tasks, einfache Bugfixes, Suche"
  - opencode-go/qwen3.7-plus
preferred-models:
  - model: opencode-go/deepseek-v4-pro
    best_for: "Komplexe Architektur, Security-Reviews, schwierige Bugs"
model-literal-overrides:      # optional (Framework-Default initial LEER): Rolle -> Literal
  orchestrator: pro           # Beispielwert; nur setzen, wenn die Runtime den Token akzeptiert
```

Schema-Patch (`providerEntry.additionalProperties` bleibt `false`):

```json
"definitions": {
  "modelChoice": {
    "oneOf": [
      { "type": "string", "minLength": 1 },
      { "type": "object", "required": ["model"], "additionalProperties": false,
        "properties": {
          "model": { "type": "string", "minLength": 1 },
          "best_for": { "type": "string", "minLength": 1, "maxLength": 120 }
        } }
    ]
  },
  "modelChoiceList": { "type": "array", "items": { "$ref": "#/definitions/modelChoice" } }
},
"properties": {
  "free-models": { "$ref": "#/definitions/modelChoiceList" },
  "preferred-models": { "$ref": "#/definitions/modelChoiceList" },
  "model-literal-overrides": {
    "type": "object", "additionalProperties": { "type": "string", "minLength": 1 }
  }
}
```

- `model-tiers` bleibt `stringMap`, `model-catalog` bleibt `stringList`.
- `model-literal-overrides.<role>` ist ein Literal (z. B. `pro`), wird wie `model-literal` verbatim emittiert und nur gegen das deklarierte Runtime-Token-Vokabular geprüft, wenn `runtime_model_override` es deklariert. **Scope:** Der Registry-Wert in `config/ai-providers.yaml` ist der Framework-Default und initial LEER (BC); der Projekt-Override liegt in `orchestrator.provider-overrides.<P>.model-literal-overrides` (IC-1) und gewinnt. Rollen werden gegen die Rollen-Registry validiert (`model-literal.unknown-role`, ERROR). Präzedenz in `provider_transform`: effektives `model-literal-overrides.<role>` > `model-literal` > `resolve_model()`.
- `double-pin` wird auf die **effektiven** Werte geschnitten: effektiver Pin (`provider-overrides.<P>.model` > `orchestrator.model`) UND effektives `model-literal-overrides.orchestrator` (Projekt > Registry) → ERROR (`orchestrator-model.double-pin`).
- Startbestückung der Sammler: nur Provider mit belegten 0-Kosten-Modellen (aktuell Opencode über `opencode-go/*`, `config/pricing-overlay.yaml:86-161`); alle anderen bleiben leer, bis ein kuratierter Katalog existiert.
- Merge-Regel: `provider-overrides.<P>.free-models` ersetzt die Registry-Liste vollständig („explicit wins wholly", Muster wie `project-context-injection` D5). Kein Append, kein Merge.

### IC-3: Runtime-Capability (`config/provider-capabilities.yaml`)

Jeder registrierte Provider MUSS die Basis-Keys tragen (Invariant-Test analog `route_intent_tool`/`subagent-shell`); `by-surface` ist optional und surface-profile-skopiert (Muster `runtime-gate-by-surface`, `config/provider-capabilities.yaml:325-327`):

```yaml
runtime_model_override:
  supported: false           # bool (Basis-Surface)
  verified_state: UNVERIFIED # VERIFIED-RUNTIME | DOCUMENTED | UNVERIFIED
  tool_param: null           # Name des Dispatch-Parameters, z.B. "model"
  value_kind: null           # "model-id" | "enum-token"
  token_map: {}              # tier/model -> Runtime-Token, nur nach Probe befüllen
  probe_ref: null            # Pflicht bei VERIFIED-RUNTIME (Pfad/Issue der Probe)
  by-surface:                # optional; Key = surface-profile-Name
    antigravity:
      supported: true
      verified_state: UNVERIFIED
      tool_param: model
      value_kind: enum-token
```

- Auflösung: `surface_view.resolve_runtime_model_capability(provider, config, provider_config, capabilities)` überlagert `by-surface.<selected-profile>` auf die Basis; ohne Auswahl bleibt die Basis.
- Effektiv-Prädikat: `supported is True and verified_state == "VERIFIED-RUNTIME"`. `DOCUMENTED` und `UNVERIFIED` degradieren laut.
- `VERIFIED-RUNTIME` ist nur gültig mit nicht-leerem `probe_ref` und, bei `value_kind: enum-token`, nicht-leerem `token_map`; der Invariant-Test erzwingt das.
- Gemini: Basis `supported: false` (CLI-Surface hat kein Dispatch-Tool), Antigravity-Overlay `supported: true`, `verified_state: UNVERIFIED`, `tool_param: model`, `value_kind: enum-token`, `token_map: {}` (keine geratenen Mappings; dokumentiert sind `inherit|flash|pro`).
- Alle anderen Provider: Basis `supported: false`, `verified_state: UNVERIFIED`, `tool_param: null`, `value_kind: null`, `token_map: {}`, `probe_ref: null`.
- Kein Provider-Name im Code: Konsumenten lesen nur diese Keys.

### IC-4: Modell-Auflösung (`scripts/lib/roles.py`)

- `_TIER_SEQUENCE` und `_KNOWN_TIERS` bleiben unverändert; `free`/`preferred` sind **Quellentokens**, kein Tier:

```python
_SOURCE_TOKENS = frozenset({"free", "preferred"})

def resolve_routing_scope(project_config: dict, provider: str) -> dict:
    """Effektive Routing-Werte: provider-overrides.<P> > orchestrator > Default."""

def resolve_model_collectors(provider: str, provider_config: dict,
                             project_config: dict) -> dict:
    """{free: [ModelEntry], preferred: [ModelEntry], ignore: {tiers, free, preferred}}.

    Registry-Liste wird durch die Projektliste ersetzt; jeder Eintrag läuft
    durch apply_model_format() (genau einmal) und die Format-Validierung.
    """

def has_routing_effective_tiers(provider: str, provider_config: dict,
                                project_config: dict) -> bool:
    """Routing-effektive Tiers: not ignore-tiers AND (Provider-model-tiers
    ODER Tiers des aktiven Presets, projektlokal inklusive)."""
```

`_resolve_model_raw()` wird quellenbewusst, in dieser Reihenfolge:

1. Orchestrator-Pin (nur Orchestrator-Rolle, siehe unten).
2. `model-override-all`, `model-inherit-main-chat` (unverändert, nur ohne Pin).
3. `model-overrides`, `role-defaults`, `tier-overrides`:
   - konkrete Modell-ID → unverändert zurückgeben;
   - Legacy-Alias (haiku/sonnet/opus) → bestehende `model-aliases`-Auflösung (`roles.py:314-322`), unabhängig von `ignore-tiers`;
   - Tier-Token → bei `ignore-tiers: true` nicht auflösen (Schritt 4), sonst unverändert weiter.
4. **`ignore-tiers: true` → Preset-Auflösung (`roles.py:479-562`), Provider-Tier-Overrides und se-focus-Upgrade entfallen**; das Tier-Token wird nicht aufgelöst.
5. Ohne `ignore-tiers`: bestehende Preset-/Registry-Auflösung unverändert.

`_resolve_tier_to_model()` behandelt Quellentokens:

- Token `free` → erster effektiver Free-Eintrag (wenn nicht ignoriert), sonst Preferred, sonst `""`.
- Token `preferred` → erster effektiver Preferred-Eintrag, sonst Free, sonst `""`.
- Reihenfolge Free vor Preferred (kostensicher; als offene Frage Q2 geführt).

Sammler-Fallback (ersetzt Regel 5 der Vorversion):

- Greift **nur**, wenn `has_routing_effective_tiers()` false ist (keine Tiers ODER `ignore-tiers: true`) und der Rollentoken kein konkreter Modellwert ist.
- Greift **nie** für die Orchestrator-Rolle mit Pin und **nie** für sicherheitskritische Rollen ohne `allow-free-for-security` (dann bleibt `""` + WARNUNG `model-routing.security-free-blocked`).
- Ein einzelner nicht gemappter Tier bei ansonsten vorhandenen Tiers → `""` + WARNUNG `model-tier.unmapped`, kein stilles Free-Downgrade.
- Ohne befüllte Quelle bleibt `""` (Legacy-Vererbung).

`resolve_model()` re-löst ein zurückgegebenes Tier-Token erneut über Registry-Tiers (`roles.py:374-377`). Unter `ignore-tiers` wird diese Re-Resolution übersprungen; Contract: der Raw-Resolver gibt dann nie ein nacktes Tier-Token zurück (konkrete ID, Sammler-Modell oder `""`). Beides ist getestet.

Orchestrator-Pin (`ORCHESTRATOR_ROLE = "orchestrator"`, Stufe 0 in `resolve_model()`):

- Effektiver Pin (`provider-overrides.<P>.model` > `orchestrator.model`) wird aufgelöst (Tier/Alias/ID), `apply_model_format()` genau einmal.
- Die Pin-Auflösung ist unabhängig von `ignore-tiers` und vom Sammler-Fallback: ein Tier-Pin wird auch bei `ignore-tiers: true` über die Provider-Tier-Tabelle aufgelöst; ohne Mapping gilt `orchestrator-model.unresolved`. Beide Fälle sind getestet.
- Der Pin umgeht `model-override-all` und `model-inherit-main-chat`; Konflikte sind harte Fehler (IC-5).
- Löst der Pin zu `""` auf → `SyncError` (IC-5 `orchestrator-model.unresolved`), nie stille Vererbung.
- Pin `free`/`preferred` bei ignorierter Quelle → IC-5 `orchestrator-model.ignored-source`.
- Bei effektivem `model-literal-overrides.orchestrator` (Projekt > Registry) gewinnt das Literal (IC-2) und ein effektiver Pin ist ein `double-pin`-Fehler.

`_upgrade_tier()` (se-focus): unverändert für echte Tiers; bei `ignore-tiers: true` kein Upgrade. Free-/Preferred-Einträge werden nie upgegradet.

Der `SyncError` im Resolver ist Defense-in-depth für Aufrufer außerhalb von `load_config` (Unit-Tests, Admin-Server); Owner der ERROR-Codes bleibt die Load-Time-Validierung (IC-5).

### IC-5: Validierung (`scripts/lib/config.py::_validate_model_routing`)

Aufgerufen aus `_validate_config()` nach `_validate_model_inheritance()`. **Kanal-Ownership (RVW-OMR-02):** alle ERROR-Klassen werden ausschließlich hier (Load-Time, `sys.exit(1)`) durchgesetzt; der Consistency-Runner (IC-9) meldet nur WARNING/INFO und dupliziert keinen ERROR. Die Admin-UI-Schreibpfade (IC-10) lehnen dieselben ERROR-Klassen vor dem Schreiben ab.

| Code | Bedingung | Schwere |
|---|---|---|
| `model-routing.invalid` | Wert nicht `static`/`orchestrator-decides` | ERROR |
| `model-routing.main-chat-conflict` | gleicher Scope: `orchestrator-decides` + `mode: main-chat` | ERROR |
| `model-routing.inert` | Cross-Scope: Provider-Override `decides` + global `main-chat` (oder umgekehrt) | WARNING (Consistency) |
| `model-routing.override-all-conflict` | effektives `decides` für `<P>` + `model-override-all.<P>` gesetzt | ERROR |
| `model-routing.inherit-conflict` | effektives `decides` für `<P>` + `model-inherit-main-chat.<P>: true` | ERROR |
| `orchestrator-model.conflict` | effektiver Pin für `<P>` + inherit bzw. override-all | ERROR |
| `orchestrator-model.unresolved` | Pin löst zu `""` auf | ERROR |
| `orchestrator-model.ignored-source` | Pin ist `free`/`preferred`, Quelle aber ignoriert | ERROR |
| `orchestrator-model.global-nonportable` | globaler Pin ist konkrete ID oder `free`/`preferred` | ERROR |
| `orchestrator-model.double-pin` | effektiver Pin + effektives `model-literal-overrides.orchestrator` | ERROR |
| `model-routing.empty-pool` | effektiver Pool leer: `keine routing-effektiven Tiers and (ignore-free or keine Free) and (ignore-preferred or keine Preferred)` (routing-effektiv = `has_routing_effective_tiers()`); geprüft nur wenn `decides` oder ein Routing-Key **im Projekt** gesetzt ist (Registry-Defaults allein lösen nie aus) | ERROR |
| `model-routing.security-free-only` | effektiver Pool ist Free-only (keine routing-effektiven Tiers und keine effektiven Preferred-Einträge) + aktive Security-Rolle + kein `allow-free-for-security` | ERROR |
| `model-routing.ignore-type` | Ignore-Flag nicht bool | ERROR |
| `model-collector.duplicate` | doppelte Modell-ID in einer effektiven Liste **oder** über `free` ∪ `preferred` | ERROR |
| `model-collector.empty-model` | leerer/nicht-string `model` | ERROR |
| `model-collector.best-for-invalid` | `best_for` leer, mehrzeilig oder >120 Zeichen | ERROR |
| `model-collector.invalid-model` | nach `apply_model_format()`: verletzt `model-format`, v2-`model-pattern` oder (falls deklariert) `model-catalog` | ERROR |
| `model-collector.unknown-provider` | `provider-overrides`-Key ist kein registrierter Provider | ERROR |
| `model-literal.unknown-role` | `model-literal-overrides`-Rolle ist nicht in der Rollen-Registry | ERROR |
| `model-tier.unmapped` | expliziter Tier ohne Provider-Mapping bei vorhandenen Tiers | WARNING (SyncLog) |
| `model-routing.security-free-blocked` | Security-Rolle im Free-Fallback ohne Opt-in unterdrückt (bleibt `""`) | WARNING (SyncLog) |
| `model-slot.unmapped` | `model_slot` aktiv, aber kein `token_map`-Eintrag für das gewählte Modell | WARNING (SyncLog) |
| `model-routing.degraded` | `decides` + Capability nicht effektiv (`supported` false oder `verified_state != VERIFIED-RUNTIME`) | WARNING (Consistency) |
| `model-routing.ignore-static` | Ignore-Flag gesetzt bei `model-routing: static` | WARNING (Consistency) |
| `model-routing.ignore-dead` | `ignore-*: true` bei nicht-leerer zugehöriger Liste | WARNING (Consistency) |
| `model-routing.security-free-optin` | Opt-in aktiv und Security-Rolle erhält Free-Pool | WARNING (Consistency) |
| `model-collector.inherit-shadow` | `model-inherit-main-chat.<P>: true` + Sammler konfiguriert (statisch wirkungslos) | WARNING (Consistency) |
| `model-collector.free-priced` | Eintrag in `free-models` hat laut `config/pricing-overlay.yaml` einen Preis > 0 | WARNING (Consistency) |
| `orchestrator-model.literal-shadow` | effektiver Pin gesetzt, aber providerweites `model-literal` überschreibt ihn (kein Rollen-Override) | WARNING (Consistency) |

`model-routing.inert` ist die etablierte Topologie-Semantik (`error` same-scope vs. `inert` cross-scope, `scripts/lib/config.py:688-716`): `main-chat` emittiert kein Orchestrator-Artefakt, die Routing-Keys haben dort keinen Konsumenten. Same-scope ist es ein Widerspruch im selben Objekt (ERROR), cross-scope nur ein wirkungsloser Override (WARNING).

### IC-6: Render-Contract (`scripts/lib/variables.py` + `agents/1-generic/orchestrator.md`)

Neue Conditionals, alle in `_FALSE_DEFAULT_CONDITIONALS` und der Strip-Whitelist registriert (abwesend = inaktiv, Historic-Branch bleibt). **Nur echte Boolean-Gates werden als `{{#if}}` genutzt (RVW-OMR-08):**

- `ORCH_MODEL_ROUTING_DECIDES` (`true`/`false`)
- `ORCH_MODEL_ROUTING_EFFECTIVE` (`decides` UND Capability effektiv)
- `ORCH_MODEL_ROUTING_DEGRADED`
- `ORCH_MODEL_FIXED_SET` (`true`/`false`)
- `ORCH_DYNAMIC_TIERS`, `ORCH_DYNAMIC_FREE`, `ORCH_DYNAMIC_PREFERRED`
- Werte (nie als `{{#if}}`): `ORCH_MODEL_FIXED` (aufgelöste ID), `ORCH_MODEL_POOL_BLOCK`

Pool-Block-Format (nur aktive Quellen: nicht ignoriert und nicht leer; Tiers mit aufgelöster ID, RVW-OMR-13):

```text
- tiers: nano → claude-haiku-5-5; fast → claude-haiku-5-5; balanced → claude-sonnet-5-5; powerful → claude-opus-5-5; max → claude-opus-5-5; ultra → claude-fable-5-1
- free: opencode-go/deepseek-v4.1-flash (Schnelle Routine-Tasks); opencode-go/qwen3.7-plus (Code-Analysen)
- preferred: opencode-go/deepseek-v4-pro (Architektur, Security)
```

Prompt-Budget (beide Profile, RVW-OMR-20): `compact` max. 20 Einträge / 1600 Zeichen; `full` max. 40 Einträge / 4000 Zeichen; je `best_for` max. 120 Zeichen (validiert). Kürzung endet mit `… (N weitere gekürzt)`. Verletzung → Consistency-WARNING `model-routing.prompt-budget`.

Neuer Abschnitt in `agents/1-generic/orchestrator.md` **direkt nach §4 (Developer tier selection), vor §5** (RVW-OMR-18; die „Model tier"-Zeile `:348` bleibt inhaltliche Basis):

```markdown
{{#if ORCH_MODEL_ROUTING_DECIDES}}
## 4a. Model routing (orchestrator-decides)

{{#if ORCH_MODEL_FIXED_SET}}**Eigenes Modell (fixiert):** {{ORCH_MODEL_FIXED}}.{{/if}}
**Aktive Auswahlquellen:**
{{ORCH_MODEL_POOL_BLOCK}}

Regeln:
- Wähle pro Delegation anhand von Komplexität, Rolle und Aufgabe aus dem Pool.
- `best_for` ist Entscheidungshilfe, kein Contract.
- Sicherheitskritische Rollen (siehe `tier-override-policy.security-critical-roles`) NIE auf `free`, außer `allow-free-for-security: true`.
- Ohne Runtime-Modell-Parameter ist dies **advisory**: statische Fallbacks gelten; keine erfundene Modellwahl.
- Dokumentiere jede Wahl im Tracker: `model=<id> (source=<tier|free|preferred>, reason=<kurz>)`.
{{#if ORCH_MODEL_ROUTING_DEGRADED}}
> **Degradiert:** Dieser Provider hat keinen verifizierten Runtime-Modell-Parameter
> (`runtime_model_override`). Die Auswahl ist Prompt-Guidance; das emittierte
> Agent-Modell bleibt statisch.
{{/if}}
{{/if}}
```

### IC-7: Delegation-Syntax (`config/delegation-syntax.yaml` + `scripts/lib/delegation_syntax.py`)

Optionaler, provider-agnostischer Daten-Key je Provider:

```yaml
delegation_syntax:
  Gemini:
    model_slot: ', model="<model>"'   # Beispiel; wird erst mit effektiver Capability gerendert
```

- Neues `PAL_MODEL_SLOT` in `DelegationSyntaxEngine.PLACEHOLDERS`; fehlender Key → `""`.
- Der Slot wird **vom Aufrufer** (`agent_sync`, kennt Rolle und gemergte Variablen) berechnet und an die Engine übergeben: `engine.apply(content, provider, log=log, model_slot=slot)`. `apply()` erhält den optionalen kwarg `model_slot: str | None = None` (rückwärtskompatibel); nur `PAL_MODEL_SLOT` wird damit ersetzt. Der Slot wird ausschließlich für die Orchestrator-Rolle und `ORCH_MODEL_ROUTING_EFFECTIVE` gebaut, nie für andere Agenten desselben Providers.
- Der Slot-Text ist `delegate/fanout + model_slot` (der Slot-Wert enthält sein eigenes Trennzeichen, z. B. führendes `, `); `<model>` wird aus der gewählten Quelle befüllt: bei `value_kind: enum-token` über `token_map` (Modell-ID oder Tier → Runtime-Token); fehlt ein Mapping → Slot leer + WARNUNG `model-slot.unmapped`; bei `value_kind: model-id` die aufgelöste Modell-ID.
- Engine-Reihenfolge (RVW-OMR-11): `substitute()` (ORCH_*) → PAL `apply()` (PAL_*) → `strip_inactive_conditional_blocks()`. Verschachtelung nur in einer Richtung erlaubt: ORCH-Conditionals dürfen PAL-Platzhalter umschließen, nie umgekehrt (der PAL-Regex kennt keine verschachtelten Conditionals, `scripts/lib/delegation_syntax.py:775-778`).
- Initial deklariert **kein** Provider `model_slot`; der Key ist der Extension-Point für die Probe. Kein Provider-Name im Code.

### IC-8: A2A-Handoff (`schemas/a2a-handoff.schema.json` + `rules/1-generic/a2a-delegation-gates.md`)

- Neues optionales Feld `payload.model_override` (string): konkretes Modell aus dem effektiven Pool des Ziel-Providers. In Batch-Payloads ist der Top-Level-Wert der Default; jeder `payload[i]`-Eintrag darf ihn überschreiben (RVW-OMR-22).
- `payload.tier_override` bleibt unverändert (nur abstrakte Tiers).
- Signatur der Referenz-Implementierung (RVW-OMR-06):

```python
def resolve_model_override(
    self,
    envelope: dict,
    provider: str,
    role: str | None = None,
    project_config: dict | None = None,
    provider_config: dict | None = None,
) -> dict:
    """Returns {requested, effective, applied, errors, audit}.

    provider ist PFLICHT und kommt vom Aufrufer (der Orchestrator kennt seinen
    Render-Provider) — er wird NIE aus dem Envelope abgeleitet, weil Rollen je
    Provider mehrfach existieren. role fällt auf target_agent zurück.
    """
```

- Audit-Record je Eintrag: `{event: "model_override", target_agent, role, provider, requested, source: tier|free|preferred|unknown, decision: applied|rejected, reason}`.
- Guardrails:
  1. Modell muss im effektiven Pool des Ziel-Providers liegen (nach Tier-Auflösung/`apply_model_format`), sonst verwerfen und Rollen-Default nutzen.
  2. Kein Free-Modell für sicherheitskritische Rollen, außer `allow-free-for-security: true`; mit Opt-in WARNUNG `model-routing.security-free-optin`.
  3. Audit-Pflicht: `model_override=<id> (applied|rejected: <reason>)` im Delegations-Tracker/Checkpoint.
- Die Rule erhält einen analogen Abschnitt; die Grenze „prompt-basiert, kein Runtime-Gate" wird explizit genannt.

### IC-9: Consistency-Check (`scripts/lib/consistency/model_routing.py`, neu)

**Nur WARNING/INFO** (RVW-OMR-02); ERRORs gehören IC-5. Provider-skopiert:

| Check-ID | Schwere | Bedingung |
|---|---|---|
| `model-routing.degraded` | WARNING | `decides` + Capability nicht effektiv |
| `model-routing.inert` | WARNING | Cross-Scope `decides` × `main-chat` |
| `model-routing.ignore-static` | WARNING | Ignore-Flag bei `static` |
| `model-routing.ignore-dead` | WARNING | `ignore-*: true` bei nicht-leerer Liste |
| `model-routing.security-free-optin` | WARNING | Opt-in aktiv und Security-Rolle im Free-Pool |
| `model-collector.inherit-shadow` | WARNING | `inherit` aktiv + Sammler konfiguriert |
| `model-collector.free-priced` | WARNING | „free"-Eintrag mit Preis > 0 |
| `orchestrator-model.literal-shadow` | WARNING | effektiver Pin gesetzt, aber providerweites `model-literal` überschreibt ihn (kein Rollen-Override) |
| `model-routing.prompt-budget` | WARNING | Pool-Block überschreitet IC-6-Budget |
| `model-routing.summary` | INFO | eine Zeile je Provider: Quellen aktiv, Routing-Modus, effektiv/degradiert |

Der Check läuft im bestehenden Consistency-Runner und ist ohne `jsonschema` funktionsfähig. Load-Time-ERRORs werden hier nie wiederholt.

### IC-10: Admin-UI (`docs/ui/admin-ui.html`, `scripts/admin-server.py`)

- Orchestrator-Seite (`docs/ui/admin-ui.html:7319-7486`): General-Felder für `model`, `model-routing`, die drei Ignore-Schalter und `allow-free-for-security`; Provider-Override-Zeilen mit denselben Feldern plus Sammler-Editor (Modell-ID + `best_for`) und `model-literal-overrides` (Rolle → Literal).
- **Hazard-Fix:** Beim Zurücksetzen eines Provider-Modes auf „(inherit default)" darf nicht mehr der gesamte Eintrag gelöscht werden (`:7444-7446`), sondern nur `mode`; der Eintrag wird erst gelöscht, wenn er leer ist. Ein Test deckt das ab.
- Server-Guard `_guard_orchestrator_model_routing_write(section, data, existing)` (analog `_guard_model_block_write`, `scripts/admin-server.py:6600-6647`) lehnt dieselben harten Konflikte wie IC-5 vor jedem Write ab (HTTP 400). Wirksam für partielle `orchestrator`-Sektion-Writes, `provider-overrides`-Writes und Full-Document-Saves.
- Modell-Vorschläge dürfen die vorhandenen Quellen (`_suggestions_from_registry`/`_suggestions_from_models_dev`) nutzen; keine neuen Endpunkte nötig.

### IC-11: Tests

| Datei | Inhalt |
|---|---|
| `tests/test_orchestrator_model_routing.py` | Ignore-Matrix (alle 8 Kombinationen), Empty-Tiers-Fallback, kein Free-Downgrade bei einzelnem unmapped Tier, Pin-Präzedenz, `apply_model_format`-Idempotenz, v2-Pattern, `model-catalog`-Containment, Prompt-Budget (compact/full), Security-Guardrail, `model-literal-overrides`-Präzedenz |
| `tests/test_orchestrator_model_routing_config.py` | Validierungsmatrix IC-5, exit 1 / WARNUNG, Provider-Override-Ersetzung, Registry-Defaults, Cross-Scope `inert` |
| `tests/test_admin_orchestrator_model_routing.py` | Server-Guard (HTTP 400), Provider-Override-Erhalt beim Mode-Reset, neue Felder speicherbar |
| `tests/test_provider_agnostic_dispatch.py` (bestehend, erweitert) | `runtime_model_override`-Basis-Keys für jeden Provider; `VERIFIED-RUNTIME` nur mit `probe_ref`/`token_map` |
| `tests/scenarios/configs/109-orchestrator-model-routing.project.yaml` + `tests/scenarios/asserts/109-orchestrator-model-routing.sh` | Pool/Pin/Degradation |
| `tests/scenarios/configs/110-orchestrator-model-routing-security.project.yaml` + `tests/scenarios/asserts/110-orchestrator-model-routing-security.sh` | Security-Free-Opt-in |

Jeder IC-5-Code hat mindestens einen Test (RVW-OMR-19):

| Code(s) | Test |
|---|---|
| `invalid`, `main-chat-conflict`, `inert` | `..._config.py::test_routing_mode_matrix` |
| `override-all-conflict`, `inherit-conflict`, `conflict` | `..._config.py::test_model_block_conflicts` |
| `unresolved`, `ignored-source`, `global-nonportable`, `double-pin` | `..._config.py::test_orchestrator_pin` |
| `empty-pool`, `ignore-type` | `..._config.py::test_ignore_flags` |
| `security-free-only` | `..._config.py::test_security_free_only` |
| `duplicate`, `empty-model`, `best-for-invalid`, `invalid-model`, `unknown-provider`, `model-literal.unknown-role` | `..._config.py::test_collector_entries` |
| `unmapped` | `..._routing.py::test_unmapped_tier_no_downgrade` |
| `degraded`, `ignore-static`, `ignore-dead`, `security-free-optin`, `inherit-shadow`, `free-priced` | `..._routing.py::test_consistency_warnings` |
| `literal-shadow` | `..._routing.py::test_literal_shadow` |
| `security-free-blocked`, `model-slot.unmapped` | `..._routing.py::test_security_block_and_model_slot` |

Szenarien (Katalog-Konvention, `tests/scenarios/registry.md:14-25`):

- `109-orchestrator-model-routing` (Claude + Opencode): Pool-Rendering nur aktiver Quellen, `best_for`-Kürzung, Pin, Degradations-Warnung, `--validate` rc 0.
- `110-orchestrator-model-routing-security` (Opencode): Free-Only ohne Opt-in → Validierungsfehler im Assert (exit 1); mit `allow-free-for-security: true` → rc 0, Security-Rolle darf Free nutzen, und der Opt-in wird als WARNUNG sichtbar.
- Jedes Szenario prüft den Effekt (generierter Orchestrator-Prompt/Frontmatter), nicht nur Datei-Existenz.
- Bestehendes `10-model-tiers` bleibt unverändert grün.
- Golden-Test: Sync ohne neue Keys ist byte-identisch.

### IC-12: Dokumentation und Versionierung

- `templates/configs/agent-meta.config.example.yaml`: Orchestrator-Block vollständig kommentiert.
- `docs/INDEX.md`: Spec-Eintrag.
- `CHANGELOG.md`: Feature-Eintrag (Minor).
- `rules/1-generic/a2a-delegation-gates.md`: `model_override`-Abschnitt.
- Versions-Bumps (RVW-OMR-21, `conventions`-Skill): `agents/1-generic/orchestrator.md`-Frontmatter-Version, `VERSION`, `CHANGELOG.md`; Provider-/Projekt-Schema-Änderungen sind additive Minors.
- Keine neue Rolle.

## Datenfluss

```text
config/ai-providers.yaml (Registry-Defaults, model-tiers, model-format, model-catalog)
        │
project.yaml (orchestrator.*, provider-overrides.<P>.*) ──► load_config
        │                                                    │ IC-5 Validierung (exit 1)
        ▼                                                    ▼
roles.resolve_routing_scope ──► roles.resolve_model_collectors
        │                              │
        │                              ├─► statische Fallbacks (free[0]/preferred[0])
        │                              ├─► Orchestrator-Pin (nur Orchestrator-Rolle)
        │                              └─► variables: ORCH_MODEL_* / Pool-Block
        ▼                                                    │
agent_sync (1 Agent-Datei je Rolle) ◄── orchestrator.md ◄────┘
        │
        ├─► A2A-Handoff (payload.tier_override | model_override, optional)
        └─► Admin-UI (liest/schreibt project.yaml, gleiche Guards)
```

## Acceptance Criteria

- **AC-1** Ohne neue Keys **und ohne `free`/`preferred`-Token** ist der Sync-Output byte-identisch (Golden-Vergleich über alle aktiven Provider); `--validate` rc 0.
- **AC-2** `_TIER_SEQUENCE`, `_KNOWN_TIERS`, `model-tiers`, `model-aliases` und die `tier_override`-Semantik sind unverändert (Unit-Assertions).
- **AC-3** `free`/`preferred` sind keine Tiers: ein Tier-Preset-/Ranking-Test bleibt unverändert; `resolve_tier_override("free")` wird weiterhin als unbekannter Tier abgelehnt.
- **AC-4** Alle 8 Ignore-Kombinationen (3 Flags) sind getestet; jede liefert deterministisch die erwarteten aktiven Quellen.
- **AC-5** `ignore-tiers: true` + befüllte Sammler → Rollen mit Tier-Token erhalten `free[0]` bzw. `preferred[0]`; se-focus-Upgrades und Preset-Auflösung entfallen. Rollen mit konkreter Modell-ID (`model-overrides`/`role-defaults`) behalten diese, und `resolve_model()` re-löst unter `ignore-tiers` kein Tier-Token erneut.
- **AC-6** Leere `model-tiers: {}` + nicht ignorierte Sammler → Fallback greift; niemals stilles `""`, solange eine Quelle befüllt ist. Ein einzelner unmapped Tier bei vorhandenen Tiers → `""` + WARNUNG, kein Free-Downgrade.
- **AC-7** `orchestrator.model` fixiert das Orchestrator-Artefakt für jeden aktiven Provider ohne providerweites `model-literal`; mit `model-literal` greift das **effektive** `model-literal-overrides.orchestrator` (Projekt > Registry; sonst WARNUNG `orchestrator-model.literal-shadow`). Ein effektiver Pin + effektives Literal ist `double-pin` (exit 1). Konflikt mit `inherit`/`override-all` ist exit 1; `provider-overrides.<P>.model` gewinnt global.
- **AC-8** `model-routing: orchestrator-decides` + `mode: main-chat` (gleicher Scope) → exit 1; Cross-Scope nur WARNUNG `model-routing.inert`.
- **AC-9** `orchestrator-decides` + `model-inherit-main-chat.<P>: true` → exit 1; + `model-override-all.<P>` → exit 1; leerer effektiver Pool → exit 1.
- **AC-10** `ignore-tiers` + `ignore-preferred` + Free aktiv + Security-Rolle ohne `allow-free-for-security` → exit 1; mit Opt-in rc 0, Security-Rolle darf aus dem Free-Pool gewählt werden, und `model-routing.security-free-optin` (WARNUNG) ist sichtbar.
- **AC-11** Ein nicht effektives `runtime_model_override` erzeugt bei `decides` **genau eine** WARNUNG aus dem Consistency-Kanal (keine doppelte aus `config.py`) mit Provider und Grund und rendert den Degradations-Hinweis; kein Provider-Name im Syncer (Test mit zwei synthetischen Providern).
- **AC-12** `provider-overrides.<P>.free-models` ersetzt die Registry-Liste vollständig (kein Append, keine Dubletten).
- **AC-13** Jeder Sammler-Eintrag läuft genau einmal durch `apply_model_format`; v2-Pattern und `model-catalog` (falls deklariert) werden geprüft; `best_for` max. 120 Zeichen, einzeilig; Dubletten über `free` ∪ `preferred` sind exit 1.
- **AC-14** Der Prompt-Pool enthält nur aktive Quellen; die Budgets (compact 20/1600, full 40/4000) werden gekürzt und getestet; Tier-Zeilen enthalten die aufgelöste Modell-ID.
- **AC-15** Genau ein Agent-Artefakt je Rolle und Provider; kein `--<model>`-Dateiname im Output (Multi-Datei-Explosion ausgeschlossen).
- **AC-16** `payload.model_override` ist optional im A2A-Schema (auch je Batch-Eintrag); `resolve_model_override(envelope, provider, ...)` akzeptiert nur Pool-Modelle, blockt Free für Security ohne Opt-in und erzeugt Audit-Records für applied/rejected.
- **AC-17** Admin-UI: Mode-Reset erhält andere Provider-Keys; der Server-Guard lehnt IC-5-Konflikte mit HTTP 400 ab (Test). Neue Felder (`model`, `model-routing`, `ignore-*`, `allow-free-for-security`, Sammler, `model-literal-overrides`) sind speicherbar.
- **AC-18** `provider-entry.schema.json` akzeptiert beide Sammler-Formen, `model-literal-overrides` und lehnt unbekannte Keys weiter ab; der Provider-Registry-Validate bleibt grün.
- **AC-19** Der Capability-Invariant-Test (`tests/test_provider_agnostic_dispatch.py`) fordert `runtime_model_override`-Basis-Keys für jeden registrierten Provider; `VERIFIED-RUNTIME` ohne `probe_ref` (und ohne `token_map` bei enum-token) ist ein Testfehler; das Antigravity-Overlay ist surface-skopiert und ändert die CLI-Surface nicht.
- **AC-20** Zwei neue Szenarien (`109`, `110`) sind im Katalog registriert, laufen im `dev`- und `release`-Profil und prüfen echte Effekte.
- **AC-21** `sync.py --validate` und `sync.py --check` sind auf `main`-Basis grün; `docs/INDEX.md` listet die Spec; CHANGELOG-Eintrag und Versions-Bumps vorhanden.
- **AC-22** Jeder IC-5-Code hat mindestens einen zugeordneten Test (Matrix in IC-11).

## Backward-Compatibility-Garantie

- Alle neuen Keys optional; Defaults (`static`, Ignore-Flags false, Opt-in false) reproduzieren das heutige Verhalten exakt.
- Neue Conditionals sind abwesend-inaktiv (`_FALSE_DEFAULT_CONDITIONALS` + Strip-Whitelist), sodass Templates ohne die neuen Variablen beide Branches nie doppelt rendern.
- **`free`-Token (RVW-OMR-09):** Heute liefert `_resolve_tier_to_model()` unbekannte Strings unverändert zurück (`scripts/lib/roles.py:324-325`) — `model: free` würde also als Literal `free` emittiert (außer bei aktiver Vererbung). Neu wird der Token auf den Free-Sammler aufgelöst. Die Verhaltensänderung ist beabsichtigt, dokumentiert und im CHANGELOG genannt; ohne `free`-Token ändert sich nichts.
- `model-inherit-main-chat` bleibt für alle Rollen gültig, solange weder `orchestrator.model` noch `model-routing: orchestrator-decides` gesetzt ist.
- Gemini bleibt bei `model-literal: inherit`, solange `model-literal-overrides` fehlt.
- Provider-Registry- und Projekt-Schemas werden ausschließlich erweitert, nie umbenannt oder entfernt.

## Offene Fragen + Risiken

| # | Frage / Risiko | Default (falls keine Antwort) |
|---|---|---|
| Q1 | Exakte Gemini-Runtime-Tokens und Tier-Mapping (`inherit\|flash\|pro`) | Probe im Plan; `token_map: {}` bis dahin |
| Q2 | Fallback-Reihenfolge Free vor Preferred (kostensicher) vs. Preferred vor Free (Qualität) | Free zuerst, wie hier spezifiziert |
| Q3 | Ist `payload.model_override` Teil des MVP? | Ja (IC-8), sonst streichen |
| Q4 | Opt-in `require-runtime-model-routing: true` (ERROR statt WARNUNG)? | Nein; WARNUNG bleibt |
| Q5 | Admin-UI-Editor für Sammler: Tag-Editor vs. JSON-Textarea | Tag-Editor, im Plan final |
| Q6 | `model-catalog` ist nur bei KimiCode befüllt → Containment nur dort | Format-/Pattern-Prüfung überall, Catalog nur wenn deklariert |
| R1 | „free" ist Nutzer-Deklaration, keine Preis-Verifikation | `model-collector.free-priced` WARNUNG gegen Pricing-Overlay |
| R2 | Kein Runtime-Gate: Security-Guardrail ist Prompt-Konvention | Akzeptierte Grenze, wie `tier_override` (Issue #346) |
| R3 | `model-inherit-main-chat` macht statische Sammler wirkungslos | `model-collector.inherit-shadow` WARNUNG |
| R4 | Prompt-Budget bläht den Orchestrator-Kontext | Kürzung + Budget-Test (beide Profile) |
| R5 | Gemini `model-literal` providerweit | `model-literal-overrides` per Rolle; `double-pin`-Fehler |
| R6 | Registry-Liste veraltet | Format-/Catalog-Checks + kuratierter Katalog |
| R7 | Admin-UI kann Keys verlieren | Hazard-Fix + Test (IC-10) |

**Konsequenzen (RVW-OMR-23):** Free-Modelle für sicherheitskritische Rollen senken die Review-Qualität potenziell (übersehene Schwachstellen) und sind im Audit nur über den Opt-in-Warnhinweis und die gewählte Modell-ID nachvollziehbar. Der Opt-in ist daher bewusst sichtbar (WARNUNG), nicht still. Kostenrisiko bleibt auf der anderen Seite: Preferred-/Tier-Modelle können teuer sein; die Pool-Wahl wird im Tracker mit Quelle und Grund dokumentiert.

## Review Runde 1 (concept-reviewer, 2026-12-07)

`VERDICT: CHANGES_REQUESTED` — 0 BLOCKER, 8 MAJOR, 15 MINOR, 1 INFO. Einarbeitung in Rev. 2:

| Finding | Schwere | Auflösung |
|---|---|---|
| RVW-OMR-01 Gemini-Pin vs. `model-literal` | MAJOR | IC-2 `model-literal-overrides` + Präzedenz; AC-7 präzisiert (`literal-shadow`) |
| RVW-OMR-02 doppelte Check-Kanäle | MAJOR | Kanal-Ownership in IC-5/IC-9; IDs vereinheitlicht; AC-11 auf genau eine WARNUNG |
| RVW-OMR-03 Security-Free-Widerspruch | MAJOR | Opt-in erlaubt Free; AC-10/Szenario 110 korrigiert; Opt-in-WARNUNG |
| RVW-OMR-04 Ignore-Flags bei `static` | MAJOR | `ignore-tiers` vor Presets; `empty-pool` mode-unabhängig; effektive Tiers |
| RVW-OMR-05 stilles `free[0]`-Downgrade | MAJOR | Fallback nur ohne effektive Tiers; nie für Security ohne Opt-in/Pin; `model-tier.unmapped` |
| RVW-OMR-06 `resolve_model_override`-Interface | MAJOR | Signatur, Provider-Pflicht, Batch-Semantik, Audit-Felder in IC-8 |
| RVW-OMR-07 Capability-Granularität | MAJOR | Surface-Overlay `by-surface` (Antigravity vs. CLI), Basis konservativ |
| RVW-OMR-08 `ORCH_MODEL_FIXED` als Conditional | MAJOR | `ORCH_MODEL_FIXED_SET` als Boolean-Gate; Wert separat |
| RVW-OMR-09 falsche BC-Aussage zum `free`-Token | MINOR | BC-Absatz korrigiert (heute Literal-Emission) |
| RVW-OMR-10 globaler Pin-Scope | MINOR | `global-nonportable` deckt IDs + `free`/`preferred` |
| RVW-OMR-11 `model_slot`-Token/Engine-Reihenfolge | MINOR | Slot-Anhang, `token_map`, Reihenfolge dokumentiert |
| RVW-OMR-12 AC-19 nicht prüfbar | MINOR | `probe_ref`/`token_map`-Pflicht, Testdatei benannt |
| RVW-OMR-13 Tier-Zeile/Audit-Variable | MINOR | Tier → Modell-ID; `ORCH_MODEL_SOURCE_SUMMARY` gestrichen |
| RVW-OMR-14 Schema-Snippet/Dubletten | MINOR | Expliziter Schema-Patch; Dubletten über `free` ∪ `preferred` |
| RVW-OMR-15 inert-Semantik | MINOR | Begründung same-scope ERROR vs. cross-scope WARNING |
| RVW-OMR-16 doppelter Fehlerpfad | MINOR | Owner = Load-Time-Validierung; Resolver = Defense-in-depth |
| RVW-OMR-17 Opt-in-Scope | MINOR | Global + Provider-Override konsistent |
| RVW-OMR-18 Einfügeort | MINOR | Direkt nach §4, vor §5; `:348` nur Basis |
| RVW-OMR-19 fehlende ACs für IC-5-Codes | MINOR | Test-Matrix in IC-11 + AC-22 |
| RVW-OMR-20 Budget nur compact | MINOR | Budgets für compact und full |
| RVW-OMR-21 Versions-Bumps | MINOR | IC-12 ergänzt |
| RVW-OMR-22 Batch-Override | MINOR | IC-8 Batch-Default + per Entry |
| RVW-OMR-23 Threat-Model-Konsequenzen | INFO | Konsequenzen-Absatz bei den Risiken |

## Review Runde 2 (concept-reviewer, 2026-12-08)

`VERDICT: CHANGES_REQUESTED` — 0 BLOCKER, 2 MAJOR, 4 MINOR, 1 INFO; 21/23 Runde-1-Findings RESOLVED, RVW-OMR-04/-16 PARTIAL. Einarbeitung in Rev. 3:

| Finding | Schwere | Auflösung |
|---|---|---|
| RVW-OMR2-01 `ignore-tiers` vs. AC-5 | MAJOR | `has_routing_effective_tiers` inkl. `ignore-tiers`; konkrete IDs/Overrides bleiben erhalten; Wrapper-Re-Resolution unter `ignore-tiers` unterbunden; AC-5 korrigiert |
| RVW-OMR2-02 `model-literal-overrides`-Scope | MAJOR | Projekt-Override unter `orchestrator.provider-overrides.<P>`; Registry-Default leer; `double-pin` auf effektive Werte; Rollen-Validierung |
| RVW-OMR2-03 neue Codes ohne Registry | MINOR | `orchestrator-model.literal-shadow`, `model-slot.unmapped`, `model-routing.security-free-blocked` in IC-5/IC-9 + Test-Matrix |
| RVW-OMR2-04 `model_slot`-Providerweite | MINOR | Slot wird vom Aufrufer (`agent_sync`, Rolle+Variablen) berechnet und als `apply(..., model_slot=...)` übergeben |
| RVW-OMR2-05 AC-1 vs. BC | MINOR | AC-1 präzisiert (ohne `free`/`preferred`-Token) |
| RVW-OMR2-06 Registry-Defaults triggern `empty-pool` | MINOR | Trigger nur auf projekt-konfigurierte Routing-Keys |
| RVW-OMR2-07 Szenario-Platzhalter | INFO | Konkrete Szenario-Dateipfade in IC-11 |
| RVW-OMR-16 (PARTIAL) doppelter Fehlerpfad | MINOR | Defense-in-depth-Satz im IC-4-Body |

## Review Runde 3 (concept-reviewer, 2026-12-08)

`VERDICT: APPROVED` — 0 BLOCKER/MAJOR, 4 MINOR, 1 INFO. Alle Runde-2-Findings und beide Runde-1-PARTIALs RESOLVED. Einarbeitung in Rev. 4:

| Finding | Schwere | Auflösung |
|---|---|---|
| RVW-OMR3-01 Alias-Pfad unter `ignore-tiers` | MINOR | IC-4 Schritt 3 präzisiert: nur Tier-Tokens sind betroffen, Legacy-Aliase behalten `model-aliases`; Unit-Test für Alias mit `ignore-tiers` false/true |
| RVW-OMR3-02 Security-Free-Bedingung | MINOR | `security-free-only` hängt jetzt an der effektiven Pool-Zusammensetzung (Free-only), nicht an literalen Ignore-Flags |
| RVW-OMR3-03 Pin × `ignore-tiers` | MINOR | IC-4: Pin-Auflösung ist unabhängig von `ignore-tiers` und Sammler-Fallback; beide Fälle getestet |
| RVW-OMR3-04 Admin-UI-Feld `model-literal-overrides` | MINOR | IC-10 Provider-Zeilen + AC-17 ergänzt |
| RVW-OMR3-05 Basis-Zeile / Registry-Beispiel | INFO | Basis-Zeile auf `87f68a5e`/beta.13 aktualisiert (war bereits in Rev. 4), Registry-YAML als Beispielwert mit „initial LEER" gekennzeichnet |

## Trace-Anker

spec-id: SPEC-ORCHESTRATOR-MODEL-ROUTING-2026-12-07
