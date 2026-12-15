# Complexity-basiertes Tier-Routing mit Rollen-Tier-Floors, Free-Tier-Nutzung und direkter Modellwahl — Spec

> Status: PROPOSED — Freigabe durch den User steht aus; alle Festlegungen aus dem Concept sind übernommen, die offenen Fragen O1–O16 bleiben offen (Abschnitt 8).
> `spec-id: SPEC-complexity-tier-routing`
> Datum: 2026-12-15 · Rev. 4 (Minor-Glättung RVW-CTR-28…30 aus dem APPROVE-Re-Review; alle `datei:zeile`-Anker gegen den Arbeitsstand 2026-12-15 nachgelesen, Anhang A; Änderungslog/Disposition Abschnitt 11–13).
> **Concept (Pflichtquelle):** `docs/concepts/2026-12-15-complexity-tier-routing-concept.md` — Rev. 2 (668 Z.), `Status: PROPOSED`, `concept-id: CONCEPT-complexity-tier-routing`, Entscheidungen D1–D9, offene Fragen O1–O16, Risiken R1–R17.
> **Review-Basis:** `docs/reviews/concept-review-complexity-tier-routing-2026-12-15.md` — Rev. 1 (RVW-CTR-1…20) und `## Re-Review Rev. 2 (2026-12-15)` (RVW-CTR-21…27).
> **Format-Vorbild:** `docs/specs/2026-12-14-project-roles-958-spec.md`, `docs/specs/2026-12-15-hermes-plugin-and-provider-spec.md`.
> **Klassifikation:** **XL** (F7: neuer Config-Schema-Vertrag + Resolver-Prioritätsordnung; Spannweite Resolver, Admin-UI/Server, Fleet, Schema, Templates, Tests >20 Dateien über die Wellen). Plan/Implementierung erst nach ADR (nächste freie Nummer **0012** nach `docs/adr/0011-merge-policy.md`) zu D1–D9.
> **Bezug:** #960 (`model_range`, ADR 0010), #1501 (OMR), #783 (Merge-Policy-Validierungsmuster), `agents/1-generic/orchestrator.md` §0/§4/§4a, `rules/1-generic/a2a-delegation-gates.md`, `docs/process-capability-gaps.md` G-15.
> **Diese Spec enthält keinen Produktivcode** — nur Verträge, Signaturen, Config-Keys, Datenformen, Dateilisten, ACs.

## 1. Problem / Ziel / Nicht-Ziele

### 1.1 Problem

Die Klassifikation `S/M/L/XL` ist an die **Dateizahl** gekoppelt (`agents/1-generic/orchestrator.md:41-47`, `rules/1-generic/spec-plan-workflow.md:25-52`) und steuert gleichzeitig Prozess (Spec-/Plan-Gates, Rolle) **und** Modell-Tier (`orchestrator.md:186`). Ein mechanischer 20-Dateien-Rename wird damit wie ein Architekturumbau, ein 2-Dateien-Auth-Fix wie ein Trivialfix behandelt.

- **Kein Rollen-Tier-Floor/-Cap:** Rollen tragen einen statischen Tier (`config/role-defaults.yaml` → `roles.<role>.model`, z. B. `code-reviewer: powerful` `:1223`); `model_range` (#960) klemmt nur die 4 Rollen mit `size_class` (`config/role-defaults.yaml:469,646,691,807`), ist Projekt-Policy, kein Rollen-Schutz. `tier-override-policy.security-critical-roles` (`role-defaults.yaml:2701-2703`) schützt nur zwei Rollen und nur gegen `tier_override`-Downgrade.
- **Free-Tier nicht mit Komplexität gekoppelt:** OMR-Pools `free-models`/`preferred-models`, Quellentoken `free`/`preferred`, `ignore-free`/`allow-free-for-security` und 0-Preis-Einträge existieren (`scripts/lib/model_resolution.py:32-34,88-93,142-149`; `config/ai-providers.yaml:758-767`; `config/pricing-overlay.yaml:86-161`), sind aber nur advisory über `orchestrator.model-routing: orchestrator-decides` wählbar. Eine Regel „leichte Aufgabe → Free-Pool, schwere Aufgabe → Preferred-Pool, Rollen-Floor gewinnt immer" fehlt.
- **Admin-UI nicht vollständig:** `orchestrator.model-routing`, Pools und `model-overrides` sind sichtbar; `model_range` hat keine View (Grep 0 in `docs/ui/admin-ui.html`), `complexity` existiert nicht, verschachtelte `roles.<role>.routing.*` werden in der Role-defaults-Tabelle nicht editiert.
- **Fleet kann neue Keys nicht verteilen:** `put-config` schreibt nur `.meta-config/project.yaml` über `REMOTE_WRITE_ALLOWLIST` (`scripts/lib/fleet_client.py:76-82`), die weder `complexity` noch `routing-overrides` enthält; `role-defaults.yaml` ist Framework-Config. Zudem prüft `_validate_project_document` (`scripts/admin-server.py:6554-6588`) `routing-overrides` **nicht** — der Guard läuft nur im Partial-Section-Pfad (`:6625`).

**Widerspruch im Wort „complexity":** `orchestrator.md:77` nennt bereits einen „Complexity gate (simplest adequate level)". Das neue `complexity` (C-Stufen) ist davon begrifflich zu trennen (O10).

### 1.2 Ziel

1. **Z1 — Achse trennen:** `C1–C4` (mechanical/standard/complex/critical) beschreibt inhaltliche Schwierigkeit und steuert nur Modell-/Tier-Kandidaten; `S/M/L/XL` bleibt Prozessachse (Gate, Rolle).
2. **Z2 — Rollen-Floor/-Cap hart:** Jede Rolle deklariert `min_tier` (Pflicht) und optional `max_tier`; Floor/Cap gewinnen immer gegen Komplexität, direkte Modelle, Free und Overrides unter Floor.
3. **Z3 — Auflösungsformel:** `effective_tier = clamp(target_tier(complexity), role.min_tier, role.max_tier)` über die vorhandene Leiter, provider-agnostisch.
4. **Z4 — Direkte Modellnamen je Stufe:** `levels.<C>.models` (String oder `{model, tier?}`) hat Vorrang vor `tiers`; Rang über `tier`-Hinweis oder Reverse-Lookup, unranked fail-closed übersprungen.
5. **Z5 — Free-Tier als OMR-Pool:** C1/C2 bevorzugen `free-models`, C3/C4 `preferred-models`; Security-/Free-Regeln und Floor schlagen Free; Free-Modelle auch als direkte Modellnamen zulässig.
6. **Z6 — Vollständige Admin-UI:** Route `/project/complexity`, Erweiterung Routing-/Role-defaults-Views, Server-Guard, Help-IDs, sichtbare Fehler.
7. **Z7 — Fleet-fähig:** `complexity` und `routing-overrides` über bestehenden `put-config`-Pfad mit unveränderter Gate-Kette; `role-defaults.yaml` bleibt Framework-Config.
8. **Z8 — Opt-in und byte-identisch by default:** `complexity.mode` Default `off`; ohne Opt-in kein geändertes Artefakt; kein Default-Floor verschiebt ein bestehendes Rollenmodell.
9. **Z9 — Ehrliche Durchsetzungsstufe:** Stufe 1/2 advisory/prompt + statisch prüfbare Validierung; harte Runtime-Durchsetzung erst nach `runtime_model_override: VERIFIED-RUNTIME`.

### 1.3 Nicht-Ziele

- **N1 — Keine Implementierung:** nur Verträge/Signaturen/ACs.
- **N2 — Keine neue Tier-Stufe/Änderung der Leiter** (`nano…ultra`) — OMR-Freeze (ADR 0010).
- **N3 — Keine echte Laufzeit-Modellwahl** ohne Provider-Capability (`runtime_model_override` bleibt Gate).
- **N4 — Kein Ersetzen von `S/M/L/XL` oder der Spec/Plan-Gates.**
- **N5 — Keine automatische Modell-Entdeckung/Netz zur Sync-Zeit.**
- **N6 — Kein neues UI-Framework/zweite Config-Quelle** neben `.meta-config/project.yaml` + Framework-Configs.
- **N7 — Keine Fleet-Protokollerweiterung**, kein neuer Befehlstyp, kein Aufweichen von Nonce/Write-Gate/`REMOTE_NEVER_WRITABLE`.
- **N8 — Kein Schreiben von Framework-Config (`role-defaults.yaml`) über Fleet `put-config`.**
- **N9 — Keine Provider-Sonderlogik** (`if provider == …`); Provider-Unterschiede nur über Config-Daten/Capabilities.

## 2. Interface Contracts

### IC-1 — Config-Block `complexity` und Schema

- **Dateien:** `config/project-config.schema.json` (neue Root-Property `complexity`), `scripts/lib/config.py` (Loader/Validator-Hook, Muster `_validate_model_range` `:2558-2637`).
- **Konfigurationsform (verbindlich):**
  ```yaml
  complexity:
    mode: off            # off | classify — Default off ⇒ byte-identisch
    default_level: C2    # Fail-safe (Default C2)
    levels:
      C1:
        tiers: [nano, fast]
        models:
          - {model: opencode-go/subq-savant-1.4-free, tier: fast}
          - {model: opencode-go/deepseek-v4.1-flash, tier: balanced}
        prefer_free: true
      C2: {tiers: [fast, balanced], models: [], prefer_free: true}
      C3: {tiers: [balanced, powerful], models: [opencode-go/deepseek-v4-pro], prefer_free: false}
      C4: {tiers: [powerful, max], models: [], prefer_free: false}
  ```
- **Schema-Shape:** `complexity` = Objekt, `additionalProperties: false`; `mode` Enum `["off","classify"]`; `default_level` Enum `["C1","C2","C3","C4"]`; `levels` Objekt mit PropertyNames `^C[1-4]$`, je Level `{tiers: [Enum nano..ultra], models: [string | {model: string(minLength 1), tier: Enum nano..ultra}], prefer_free: boolean}`, `additionalProperties: false`.
- **Defaults/Teil-`levels` (verbindlich, RVW-CTR-15):**
  - `levels` darf fehlen; fehlende Stufe `C*` fällt auf `COMPLEXITY_TIER_DEFAULT[C*]` (IC-2) und `prefer_free`-Default (`true` für C1/C2, `false` für C3/C4) zurück. Eine **explizit leere** Stufe (`tiers: []` und `models: []` oder `{}` ohne `tiers`/`models`-Wert) ist `complexity.level-empty` (ERROR).
  - `default_level` fehlt ⇒ `C2`; `prefer_free` fehlt je Stufe ⇒ `true` (C1/C2) bzw. `false` (C3/C4). Unbekannte Keys bleiben `additionalProperties: false` (ERROR).
  - `mode: off` (oder fehlender Block) ⇒ kein gerenderter Output und kein Verhalten verändert (Z8, AC-1).
- **Kontrakt:** `levels.<C>.models`-Einträge sind additiv zu `tiers`, nicht exklusiv. Ein nackter String (`opencode-go/subq-savant-1.4-free`) ist **unranked**, solange kein Provider-Tier-Mapping ihn trifft; für jede Rolle mit Floor (alle, IC-3) wird er übersprungen — der `tier`-Hinweis ist der dokumentierte Weg (IC-4/IC-7).
- **Fehlerpfade:** unbekannter Key/Modus/Level/Tier ⇒ Validator-ERROR (IC-6).

### IC-2 — Tier-/Modell-Mathematik: `scripts/lib/tier_mapping.py`

- **Datei:** `scripts/lib/tier_mapping.py` (neben `_TIER_SEQUENCE:24`, `TIER_RANK:30`, `clamp_tier_to_range:48-63`; **OMR-Freeze:** `_TIER_SEQUENCE`/`_KNOWN_TIERS` unverändert).
- **Konstanten/Signaturen:**
  ```python
  COMPLEXITY_LEVELS: tuple[str, ...] = ("C1", "C2", "C3", "C4")
  COMPLEXITY_TIER_DEFAULT: dict[str, tuple[str, str]] = {
      "C1": ("nano", "fast"),
      "C2": ("fast", "balanced"),
      "C3": ("balanced", "powerful"),
      "C4": ("powerful", "max"),
  }

  def clamp_tier_to_floor_cap(tier: str, floor: str | None, cap: str | None) -> str:
      """Clamp über die bestehende Leiter; unbekannte/invertierte Grenzen
      pass-through wie clamp_tier_to_range()."""

  def model_tier_rank(
      provider_config: dict,
      provider: str,
      model: str,
      *,
      project_config: dict | None = None,
      agent_meta_root: Path | None = None,
      preset_data: object | None = None,
      hint: str | None = None,
  ) -> str | None:
      """Rang eines konkreten Modells (RVW-CTR-2/24, eindeutige Regel):
      - Ist `hint` gesetzt (Deklaration, gegen _KNOWN_TIERS validiert), gewinnt
        der Hinweis und der Reverse-Lookup entfällt.
      - Ohne `hint` tragen ALLE anwendbaren Quellen bei, das Maximum gewinnt:
        (a) Projekt provider-tier-overrides.<P>.*,
        (b) Provider-Tiers der aktiven Preset-Daten (Projekt-lokales Preset
            schattet die globale Datei, wie _active_preset_data_for:535-545),
        (c) Provider-Registry model-tiers (ai-providers.yaml),
        (d) globales Preset-Tiers-Fallback (nur wirksam, wenn (b) keine
            Provider-Tiers liefert; Spiegel von _effective_model_pool:836-867).
        Eine Projekt-Override-Senkung unter den Registry-Rang ändert den Rang
        nicht; eine Anhebung (z. B. ultra) gewinnt.
      Liefert den höchsten Tier-Rang aller Treffer; None = unranked."""
  ```
- **Kontrakt:**
  - `project_config` liefert `tier-preset`/`tier-presets`, `provider-tier-overrides`, `orchestrator.provider-overrides`; `agent_meta_root` lädt das globale Preset (`load_tier_presets`); `preset_data` erlaubt Vorab-Laden. Fehlt `project_config`/`agent_meta_root` (`None`), werden nur Registry-Treffer + `hint` ausgewertet (rückwärtskompatibler Aufruf).
  - **Eindeutige Rangregel (RVW-CTR-24):** Hint kurzschließt; ohne Hint gilt „alle anwendbaren Quellen tragen bei, **höchster** Rang gewinnt" (Beispiel/Fixture AC-38), nicht „erste nicht-leere Quelle gewinnt".
  - `ignore-tiers: true` unterdrückt die **Auflösung** von Tier-Kandidaten (Getting `complexity.inert`), jedoch **nicht** die Rang-Ermittlung für Floor-/Cap-Guards und Validierung (D6: Floor/Cap-Validierung bleibt).
  - `ultra` bleibt zulässig, nie in den Default-Empfehlungen (ADR 0010 P3). Reverse-Lookup ist wohlwollend: **höchster** Treffer (Beispiel `opencode-go/deepseek-v4.1-flash` auf nano..powerful ⇒ `powerful`).
- **Fehlerpfade:** unbekannter `hint` ⇒ ValueError/Validator-ERROR `complexity.tier-unknown`; kein Treffer ohne Hint ⇒ `None`.

### IC-3 — Rollen-Floors und Projekt-Override `routing-overrides`

- **Dateien:** `config/role-defaults.yaml` (`roles.<role>.routing.min_tier` Pflicht / `max_tier` optional), `config/project-config.schema.json:3245-3293` (`routing-overrides.roles.<role>`).
- **Kontrakt:**
  - **Default-Invariante (RVW-CTR-1/21/28):** `min_tier` ist für jede Rolle Pflichtfeld. **Framework-Default-Tabelle für Welle 1 (verbindlich):** fünf explizite Schutz-Floors — `security-auditor`, `ai-security-guardian`, `se-architect`, `se-critic`: `powerful`; `code-reviewer`: `powerful` (aktuell `powerful` `:1223`) — und `nano` für **alle übrigen** Rollen. Diese Tabelle ist die Implementierungsgrundlage (AC-3/AC-27/AC-36 testen sie), nicht bloß eine Option. Bedingung für jeden Default-Floor: `TIER_RANK[min_tier] <= TIER_RANK[roles.<role>.model]` — dann klemmt `clamp(model, floor, cap)` unter `mode: off` **nichts** (Byte-Identität, AC-1/AC-27), während Complexity für Rollen oberhalb von `nano` weiter **downgraden** kann (z. B. `developer: balanced` → C1 `tiers: [nano, fast]` ⇒ `fast`/`nano`, AC-36). Die sechs `nano`-Rollen (`intern-developer` `:108`, `test-executor` `:401`, `git` `:682`, `feedback` `:797`, `knowledge-indexer` `:2075`, `knowledge-gardener` `:2099` — verifiziert sechs) bleiben `nano`.
  - **Kennzeichnung der Abweichung zu Concept-O3 (RVW-CTR-28):** Concept-O3 schlug „alle übrigen mindestens `fast`" vor; Rev. 3/4 wählt stattdessen **`nano` als Default** für nicht geschützte Rollen, weil `fast` ein C1/C2-Downgrade für `balanced`/`powerful`-Rollen blockieren würde (RVW-CTR-21). Das ist eine dokumentierte, bewusste Abweichung vom Concept-Vorschlag, keine stille Vorwegnahme. **O3 bleibt offen** nur für spätere Änderungen an dieser Tabelle (z. B. weitere Schutz-Floors, `code-reviewer`-Floor `balanced` als bewusstes Downgrade, Anhebung `fast`).
  - **Opt-in-Floor über dem aktuellen Modell:** Eine explizite O3-Entscheidung darf einen Floor über `roles.<role>.model` setzen (bewusste Rendering-Änderung, kein Default; Sync-Default-Prüfung bleibt unberührt).
  - **Regeln:** `min_tier <= max_tier`, beide ∈ `_KNOWN_TIERS`; fehlendes/unbekanntes `min_tier` ⇒ Load-ERROR `complexity.min-tier-missing` / `complexity.tier-unknown` (RVW-CTR-7).
  - **Projekt-Override** in `routing-overrides.roles.<role>.min_tier/max_tier`:
    - `min_tier < Framework-min_tier` ⇒ Load-ERROR `complexity.override-below-floor`;
    - `min_tier > Framework-max_tier` (Framework-Cap) ⇒ Load-ERROR `complexity.override-above-cap`;
    - effektive Grenzen: `floor = max(Framework.min_tier, Override.min_tier)`, `cap = min(Framework.max_tier, Override.max_tier if gesetzt else Framework.max_tier)`; `floor > cap` ⇒ `complexity.min-above-max`.
    - Diese Regeln gelten identisch in Sync-Validator, Admin-UI (Partial+Full) und Fleet (ein Validator, IC-6/IC-10).
  - **Legacy-`routing`-Pfad (RVW-CTR-6, Welle-1-Entscheidung):** Für `min_tier`/`max_tier` ist ausschließlich `routing-overrides.roles.<role>` autoritativ; ein altes `routing.roles.<role>.min_tier/max_tier` wird **nicht** gelesen (kein Shadowing) und erzeugt die Consistency-WARNUNG `complexity.legacy-routing-ignored` (mit Rolle/Pfad). Admin-UI-/Fleet-Schreibzugriffe auf `routing-overrides` wirken damit immer; `routing` wird nicht in `PROJECT_WRITABLE_SECTIONS` aufgenommen. Bestehendes `routing.roles.<role>.size_class` bleibt bis zur O10-Bereinigung unverändert lesbar (`model_resolution.py:507`), gilt aber nicht für die neuen Felder.
- **Fehlerpfade:** `complexity.min-tier-missing`, `complexity.tier-unknown`, `complexity.min-above-max`, `complexity.override-below-floor`, `complexity.override-above-cap` (alle Load-ERROR, rc 1).

### IC-4 — Resolver: `scripts/lib/model_resolution.py`

- **Dateien:** `scripts/lib/model_resolution.py` (`resolve_model:425-472`, `_resolve_model_raw:626-…`, `_clamp_tier_by_model_range:597-623`, `_collector_fallback:330-361`, `_effective_model_pool` via `delegation_syntax.py:816-885`, Pools `:203-262`).
- **Signaturen (RVW-CTR-10: rückwärtskompatibel erweitert, kein Signaturbruch):**
  ```python
  def _role_min_tier(role: str, role_defs: dict, project_config: dict | None = None) -> str | None: ...
  def _role_max_tier(role: str, role_defs: dict, project_config: dict | None = None) -> str | None: ...

  def resolve_model(
      role: str,
      project_config: dict,
      agent_meta_root: Path,
      provider: str = "Claude",
      provider_config: dict | None = None,
      log: Optional["SyncLog"] = None,
      *,
      task_context: dict | None = None,
      role_defs: dict | None = None,
  ) -> str: ...
  ```
  Bestehende Aufrufer (Positional `(role, project_config, agent_meta_root, provider=…, provider_config=…, log=…)`) bleiben unverändert gültig; `role_defs=None` lädt `load_roles_config(agent_meta_root)["roles"]`.
  ```python
  def _collector_fallback(
      provider: str, provider_config: dict, project_config: dict, role: str,
      *, min_tier: str | None = None, max_tier: str | None = None,
      agent_meta_root: Path | None = None, role_defs: dict | None = None,
  ) -> str: ...
  ```
  **Floor-/Rang-Guard im Collector-Fallback (RVW-CTR-22):** `_collector_fallback` (heute `model_resolution.py:330-361`, greift u. a. unter `ignore-tiers: true`) prüft jeden Pool-Kandidaten gegen dieselbe Grenze `[min_tier, max_tier]`: Rang via `model_tier_rank(provider_config, provider, candidate, project_config=project_config, agent_meta_root=agent_meta_root)`; Rang außerhalb ⇒ Kandidat überspringen + Audit `complexity.model-below-floor`/`-above-cap`; unranked ⇒ Kandidat überspringen + `complexity.model-unranked`, **außer** `min_tier` ist der Default `nano` **und** `max_tier` ist ungesetzt (dann bleibt das heutige Byte-Verhalten erhalten, weil `nano` die unterste Leiterstufe ist; die Security-Free-Regel bleibt unverändert). Ist kein Kandidat eligible, liefert der Fallback `""` + `complexity.free-unavailable` (kein stiller Verstoß gegen Floor, Z2/D4 „Floor schlägt Free"); Preferred/Free-Reihenfolge und Security-Guard bleiben wie heute.
- **Ordering (verbindlich, deckungsgleich mit der Precedence-Tabelle, RVW-CTR-4):**
  1. `role.min_tier`/`role.max_tier` ermitteln (Framework-Default `nano` bzw. expliziter Schutz-Floor, IC-3; Projekt-Override `routing-overrides` mit Floor-Guard; Legacy-`routing` wird ignoriert).
  2. **Explizite Quellen anwenden (Precedence 1–4):**
     - Rang 1: `model-override-all[p]`, `model-inherit-main-chat[p]`, Orchestrator-Pin — blasen alles; Floor/Cap inert (heute unverändert).
     - Rang 2: `payload.model_override` — Pool-Containment + Security-Free-Guard wie heute; zusätzlich Rang-Check via `model_tier_rank(..., project_config=…, agent_meta_root=…)`: Rang in `[min_tier, max_tier]` erforderlich; unranked oder außerhalb ⇒ **Reject** (`complexity.model-unranked` bzw. `complexity.override-below-floor`/`-above-cap`), Fallback Rollen-Tier, Audit. Konkrete Modell-IDs werden nie geklemmt.
     - Rang 3: `payload.tier_override` — nur innerhalb `[min_tier, max_tier]`, sonst **Reject** (`complexity.override-below-floor`/`-above-cap`) + Audit, Fallback Rollen-Tier.
     - Rang 4: `tier-overrides.<role>` — wird beim Load gegen `[min_tier, max_tier]` geprüft (außerhalb ⇒ Load-ERROR `complexity.override-below-floor`/`-above-cap`); zur Laufzeit nicht klemmen: ungültiger Wert ⇒ Reject/Fallback Rollen-Tier + Audit.
  3. **Complexity (Precedence 5a/5b)** nur wenn `complexity.mode: classify` und Task-Kontext/Envelope-Level vorhanden:
     - 5a `levels[C*].models` in Listenreihenfolge: bekannt (global), für Ziel-Provider P auflösbar, nicht Security-Free-blockiert, Rang (`model_tier_rank` mit Hint) in `[min_tier, max_tier]`; unranked/außerhalb ⇒ überspringen + Audit (`complexity.model-unranked`/`complexity.model-below-floor`/`-above-cap`).
     - 5b `levels[C*].tiers` in Listenreihenfolge, mit Free-Präferenz (`prefer_free` bei C1/C2): Tier-Kandidat wird mit `clamp_tier_to_floor_cap(kandidat, floor, cap)` geklemmt; Free-Pool-Kandidaten (IC-7) brauchen Rang in `[min_tier, max_tier]` und werden sonst übersprungen (nie geklemmt). Tier-Lücke ⇒ nächster vorhandener Tier (nie tiefer als Floor), sonst `model-tier.unmapped`/`complexity.no-candidate`.
  4. **Rang 6:** statischer Rollen-Tier/Preset/SE-Focus, in `[min_tier, max_tier]` geklemmt; danach `model_range`-Clamp (`_clamp_tier_by_model_range`, Konflikt ⇒ `complexity.floor-range-conflict`).
  5. **Rang-6-Fallback/Kein Kandidat:** `model-tier.unmapped` + `complexity.no-candidate`/`complexity.free-unavailable`; statisch bleibt das geklemmte Rollen-Tier; danach `_resolve_tier_to_model` + `apply_model_format` (bestehender Emissionsvertrag).
  6. **Audit-Zeile im Tracker:** `complexity=C# candidate=<model|tier> effective=<model|tier> source=model|tier|free|preferred (skipped: <reason>)`.
- **Precedence-Tabelle (verbindlich; identisch zu Schritt 2–4):**
  | Rang | Quelle | Regel |
  |---|---|---|
  | 1 | `model-override-all[p]`, `model-inherit-main-chat[p]`, Orchestrator-Pin | blasen alles; Floor/Cap inert (unverändert zu heute) |
  | 2 | `payload.model_override` | Pool-Containment + Security-Free-Guard; Rang-Check: unranked/außerhalb `[floor, cap]` ⇒ Reject `complexity.model-unranked`/`complexity.override-below-floor`/`-above-cap`, Fallback Rollen-Tier |
  | 3 | `payload.tier_override` | nur innerhalb `[min_tier, max_tier]`, sonst Reject `complexity.override-below-floor`/`-above-cap` |
  | 4 | `tier-overrides.<role>` | Load-Validierung gegen `[min_tier, max_tier]` (`override-below-floor`/`-above-cap`); Laufzeit-Reject mit Fallback, kein Klemmen |
  | 5a | `levels.<C>.models` | Rang-Check in `[min_tier, max_tier]`; unranked/außerhalb/security-free ⇒ überspringen |
  | 5b | `target_tier(complexity)` / `tiers` (mit Free-Pool) | Tier-Kandidat `clamp` in `[min_tier, max_tier]`; Free-Pool-Modell Rank-Check, unranked/außerhalb ⇒ überspringen |
  | 6 | statischer Rollen-Tier/Preset/SE-Focus | `clamp` in `[min_tier, max_tier]` (bei Default-Floor `nano`/≤ Rollenmodell idempotent) |
  | — | `min_tier`/`max_tier` | immer wirksam (außer Rang 1) |
  | — | `model_range`-Clamp (#960) | bleibt nach Floor/Cap; Konflikt = Finding |
  | — | `ignore-tiers: true` | Tier-Pfad/Kandidaten aus ⇒ `complexity.inert`; Floor/Cap-Validierung und Rang-Ermittlung bleiben; **Collector-Fallback (`_collector_fallback`) prüft denselben Floor-/Rang-Guard (RVW-CTR-22)** |
- **Fehlerpfade:** alle oben genannten Findings; kein stilles Durchwinken; kein Provider-Name im Code.

### IC-5 — Envelope-Felder und Complexity-Klassifikation

- **Dateien:** `schemas/a2a-handoff.schema.json:84-112` (neben `tier_override`/`model_override`), `scripts/lib/delegation_syntax.py` (neben `resolve_tier_override:629-796`, `resolve_model_override:913-1105`), `rules/1-generic/a2a-delegation-gates.md:68-87`.
- **Signatur:**
  ```python
  def resolve_complexity(
      envelope: dict, role: str | None = None, project_config: dict | None = None,
      role_defs: dict | None = None, deterministic_proposal: str | None = None,
  ) -> dict:
      """Liest payload.complexity + complexity_reason, wendet default_level/Fail-safe
      an, liefert {level, reason, models, tiers, role_floor, role_cap,
      effective_candidates, errors, audit}."""
  ```
- **Envelope-Schema:** `payload.complexity` Enum `["C1","C2","C3","C4"]` optional; `payload.complexity_reason` String (kurz) optional. Das **Schema** prüft nur Typ/Enum; die **Pflicht** von `complexity_reason` bei Abweichung vom deterministischen Vorschlag prüft der Validator/`resolve_complexity` (Schema kennt den Vorschlag nicht, RVW-CTR-8).
- **Klassifikation (zweistufig, verbindlich):**
  1. Deterministischer Vorschlag (`deterministic_proposal`) aus Signaltabelle (ohne Signale: `default_level`):
     | Signal | Quelle | Wirkung |
     |---|---|---|
     | Pfade enthalten `security`, `auth`, `crypto`, `secret`, `migration` | `refs`/Dateiliste | mindestens C4 |
     | Schema-/Contract-Datei (`*.schema.json`, `contract*`, `api*`) | Dateiliste | mindestens C4 |
     | Dateizahl/Subsystem-Anzahl | Dateiliste | C3 bei >1 Subsystemgrenze; C1 bleibt bei „rein mechanisch + reversibel" auch bei 20 Dateien |
     | Tests betroffen (Semantik) | Dateiliste | mindestens C2 |
     | Nur Doku/Kommentar/Formatierung, ein Subsystem, reversibel | Dateiliste + Diff-Typ | C1 |
     | Keine Signale | — | `default_level` (Vorschlag C2) |
  2. Bestätigung durch Orchestrator im Envelope (`payload.complexity`, `complexity_reason` bei Abweichung).
  3. **Fail-safe (RVW-CTR-12, explizit):** `proposal = deterministic_proposal or default_level`. Fehlt/unbekannt `payload.complexity` ⇒ `effective_level = max(proposal, default_level)` (C4-Vorschlag + fehlendes Feld ergibt C4, nicht C2). Ist `payload.complexity` niedriger als `proposal`: ohne nicht-leeren `complexity_reason` ⇒ `effective_level = proposal`; mit `complexity_reason` ⇒ `effective_level = payload.complexity` (dokumentierte Abweichung, Audit). Höher als/ gleich `proposal` ⇒ akzeptiert.
  4. **Eskalation:** nach Modell-Fehlversuch (Review rot, ESCALATE `repeated_failure`) nur nach oben: nächste C-Stufe (bis C4) oder `tier_override` ≥ Floor; max. 1 Eskalation/Task.
- **Fehlerpfade:** ungültiges Level ⇒ Fail-safe + Audit; `complexity_reason` fehlt bei Abweichung ⇒ Fail-safe `effective_level = proposal`; Override unter Floor ⇒ Reject + Audit `tier_override=<tier> (rejected: <reason>)`.

### IC-6 — Load-Validierung und Consistency-Findings

- **Dateien:** `scripts/lib/config.py` (neue pure Funktion + `_validate_complexity`, Muster `_validate_model_range:2558-2637`/`_validate_model_routing:2685`), `scripts/lib/consistency/model_routing.py:13-28,67-79`.
- **Gemeinsamer Validator-Vertrag (RVW-CTR-14, ein Autoritätspunkt):**
  ```python
  def collect_complexity_errors(
      config: dict, provider_config: dict, role_defs: dict,
      *, project_config: dict | None = None,
      agent_meta_root: Path | None = None,
  ) -> list[tuple[str, str, str]]:
      """Reine Sammelfunktion: liefert [(code, field, message), …].
      config = Gesamtdokument (project.yaml, ggf. gemergt mit existing);
      provider_config = geladenes ai-providers.yaml; role_defs = role-defaults
      ['roles'] + framework metadata; project_config default = config (für Presets/
      Overrides); agent_meta_root = Framework-Wurzel (Presets/role-defaults).
      Keine Ausgabe, kein sys.exit."""
  ```
  - Sync: `_validate_complexity(config, config_path)` ruft `collect_complexity_errors(...)`, loggt jede Zeile als ERROR und beendet bei Fehlern mit `sys.exit(1)` (Muster `_validate_model_range`).
  - Admin-Server-Guards (Partial **und** Full-Document/Fleet): rufen dieselbe Funktion mit dem gemergten Gesamtdokument und werfen bei Fehlern `ValueError("; ".join(f"{field}: {msg}" for …))` ⇒ HTTP 400 / Fleet `invalid_config` (RVW-CTR-7/8/14). Für `model_range` wird analog `collect_model_range_errors(...)` (Wrapper um die bestehende `_validate_model_range`-Regeln, pure) bereitgestellt (RVW-CTR-9).
- **Load-Validator-IDs (hart; Besitzer: `config.py`/Admin/Fleet-Guard):**
  | ID | Bedingung |
  |---|---|
  | `complexity.invalid` | `levels.<C>.models` kein Liste/Eintrag kein nicht-leerer String oder `{model, tier?}`; `prefer_free` nicht bool |
  | `complexity.level-unknown` | Level-Key nicht in `COMPLEXITY_LEVELS` oder Key unter `levels` |
  | `complexity.tier-unknown` | Tier-Token/`tier`-Hinweis nicht in `_KNOWN_TIERS` |
  | `complexity.min-tier-missing` | Rolle ohne `routing.min_tier` (Pflicht) oder leerer/ungültiger Wert |
  | `complexity.min-above-max` | `min_tier > max_tier` (Rolle oder effektive Override-Grenzen) |
  | `complexity.level-empty` | eine **explizit vorhandene** Stufe hat leere `models` und `tiers` |
  | `complexity.model-unknown` | Modell-ID in **keinem** Provider bekannt (Universum: alle Provider der Registry `ai-providers.yaml` + Projekt-Overrides `provider-tier-overrides`/`model-overrides`/`orchestrator.provider-overrides`, unabhängig von der aktiven Provider-Auswahl; RVW-CTR-13) |
  | `complexity.override-below-floor` | **nur Load-Zeit (Config):** `routing-overrides`-Override `min_tier` unter Framework-Floor; `tier-overrides.<role>` unter Floor (RVW-CTR-26; Payload-Overrides siehe Resolution/Audit) |
  | `complexity.override-above-cap` | **nur Load-Zeit (Config):** `routing-overrides`-Override `min_tier` über Framework-Cap; `tier-overrides.<role>` über Cap |
- **Consistency-IDs (nur WARNING/INFO, Besitzer `scripts/lib/consistency/model_routing.py`):**
  | ID | Severity | Bedingung |
  |---|---|---|
  | `complexity.free-unavailable` | WARNING | Free-Präferenz aktiv, Pool aber leer/ignoriert/blockiert/alle Einträge unranked oder außerhalb Floor |
  | `complexity.inert` | WARNING | Complexity konfiguriert, aber `ignore-tiers: true` oder kein Runtime-Parameter |
  | `complexity.summary` | INFO | Stufen/Rollen-Floors/Free-Pool-Abdeckung |
  | `complexity.floor-range-conflict` | WARNING | Floor/Cap außerhalb aktiver `model_range`-Klammer |
  | `complexity.legacy-routing-ignored` | WARNING | `routing.roles.<role>.min_tier/max_tier` vorhanden (wird nicht gelesen, IC-3) |
  | `complexity.model-foreign-provider` | INFO | direktes Modell global bekannt, für Ziel-Provider P aber nicht auflösbar (für P übersprungen) |
  | `complexity.model-unranked` | WARNING | kein Rang ableitbar; Kandidat wird für jede Rolle (Floor ist Pflicht) übersprungen bzw. beim Override abgelehnt |
- **Resolution-/Audit-IDs (kein Consistency-Channel, Besitzer `model_resolution.py`/`delegation_syntax.py`):**
  | ID | Ebene | Bedingung |
  |---|---|---|
  | `complexity.no-candidate` | Resolution/WARNING | kein Kandidat aus models/tiers/free auflösbar; Fallback statisches Rollen-Tier |
  | `complexity.model-below-floor` / `complexity.model-above-cap` | Resolution/Audit | Rang eines direkten Modells/Free-Pool-Kandidaten/Collector-Fallback-Kandidaten außerhalb `[min_tier, max_tier]` ⇒ übersprungen (Kandidat) bzw. Reject (`model_override`) |
  | `complexity.override-below-floor` / `complexity.override-above-cap` | Dispatch/Reject (`resolve_tier_override`, `resolve_model_override`, `resolve_complexity`; Besitzer `delegation_syntax.py`/`model_resolution.py`) | **Payload-Overrides:** `payload.tier_override` außerhalb `[min_tier, max_tier]`; `payload.model_override`-Rang unter Floor/über Cap ⇒ Reject + Audit, Fallback Rollen-Tier (gleiche IDs wie Load-Zeit, getrennter Emissionseingang, RVW-CTR-26) |
- **Wiederverwendet (eindeutige IDs):** `model-tier.unmapped`, `model-routing.security-free-blocked` (einzige Security-Free-Block-ID, auch für Complexity-Kandidaten), `model-routing.security-free-optin`, `model-collector.free-priced`.
- **Exit-Vertrag:** ERROR-IDs ⇒ `sync.py --validate` rc 1; Admin/Fleet HTTP 400/`invalid_config`, Datei unverändert. Consistency ändert keinen Render.

### IC-7 — Free-Tier-Konstruktion

- **Bausteine (vorhanden, unverändert nutzen):**
  1. `free-models`/`preferred-models` je Provider in `config/ai-providers.yaml:758-767` (Eintrag String oder `{model, best_for}`; `best_for` ≤120 Z., Schema `project-config.schema.json:3521-3580`); Projekt-Override `orchestrator.provider-overrides.<P>.free-models` ersetzt die Registry-Liste **ganz** (`model_resolution.py:200-227`).
  2. Quellentoken `free`/`preferred` (`model_resolution.py:32-34,88-93`); nie als Tier in die Leiter.
  3. 0-Preis-Nachweis `config/pricing-overlay.yaml` (`input: 0.0`, `output: 0.0`); `model-collector.free-priced` meldet Pool-Einträge mit Preis > 0.
  4. Security-Schalter `ignore-free: false`, `allow-free-for-security: false` (Default), `_security_critical_roles()` aus `tier-override-policy.security-critical-roles` (`role-defaults.yaml:2701-2703`); Opt-in ⇒ WARNING `model-routing.security-free-optin`.
  5. Konsistenz-Findings in `scripts/lib/consistency/model_routing.py` (WARNING/INFO).
  6. **Free-Erkennung für direkte Modelle:** autoritativ Pool-Mitgliedschaft im effektiven `free-models`-Pool **+** Bestätigung 0-Preis-Overlay; **kein** Namenspräfix (`-free`) und kein 0-Preis allein; steht ein Modell in Pool und `model-tiers`, gilt die konservative Quelle `free`; `ignore-free: true` blendet Pool-Mitglieder nur als `free` aus (Tier-Rang bleibt erreichbar).
- **Rang-/Floor-Vertrag für Free-Pool-Kandidaten (RVW-CTR-3):**
  - `min_tier` ist Pflicht jeder Rolle (IC-3) ⇒ **jede** Rolle ist gefloored; „unfloored" existiert nicht mehr. Ein Modell ohne Rang ist damit in der Auflösung **nie** direkt wählbar, sondern nur über einen expliziten `tier`-Hinweis (IC-1/`models`) oder nach Eintrag in ein Provider-Tier-Mapping.
  - Pool-Einträge sind in v1 String oder `{model, best_for}` (kein `tier`-Feld, Schema `:3521-3580`; O12). Free-/Preferred-Pool-Kandidaten werden daher ausschließlich per Reverse-Lookup (`model_tier_rank(provider_config, provider, model, project_config=…, agent_meta_root=…)`, `hint=None`) gerangt.
  - Ein Pool-Kandidat ist eligible ⇔ Rang vorhanden **und** Rang in `[min_tier, max_tier]` **und** nicht `ignore-free` **und** Security-Guard passiert. `unranked` ⇒ übersprungen + `complexity.model-unranked`; Rang außerhalb ⇒ übersprungen + Audit `complexity.model-below-floor`/`-above-cap`; Pool leer/alle übersprungen ⇒ `complexity.free-unavailable`. Niemals klemmen, nie unter Floor.
  - `prefer_free: true` (Default C1/C2): innerhalb von 5b (Tier-Kandidaten) zuerst aktive Free-Pool-Modelle in Pool-Reihenfolge (die obigen Checks je Eintrag), dann Tier-Kandidaten; `ignore-free`/Security-Block/leerer Pool ⇒ sofort Tier-Kandidaten. C3/C4: `preferred-models` (gleiche Rang-Checks), dann Tier-Kandidaten, `free` nur letzter Fallback.
  - Ein Pool-Modell kann zusätzlich als direktes `models`-Objekt mit `{model, tier: <hint>}` verwendet werden (IC-1); der Hinweis ist dann die Rangquelle Quelle 1 (`model_tier_rank`).
- **Konkretes Beispiel SubQ (`opencode-go/subq-savant-1.4-free`, heute nicht im Repo):**
  ```yaml
  # config/ai-providers.yaml → providers.<P>.free-models (endet Zeile 767)
  free-models:
    - model: opencode-go/subq-savant-1.4-free
      best_for: "Einfache Routine- und Doku-Aufgaben (C1/C2)"
    - model: opencode-go/deepseek-v4.1-flash
      best_for: "Schnelle Routine-Tasks, einfache Bugfixes, Suche"

  # config/pricing-overlay.yaml → opencode-go
  opencode-go/subq-savant-1.4-free:
    input: 0.0
    output: 0.0
  ```
  Nutzung: `opencode-go/subq-savant-1.4-free` ist ohne Tier-Mapping unranked; als direktes Modell in C1 daher mit Hinweis `{model: opencode-go/subq-savant-1.4-free, tier: fast}` eintragen (im C1-Beispiel IC-1 so gezeigt) oder in `model-tiers`/`provider-tier-overrides` aufnehmen. Ein nackter String in `models` oder im `free-models`-Pool wird für jede Rolle übersprungen (`complexity.model-unranked`), bis ein Rang existiert. Neuer Pool-Eintrag erscheint im `ORCH_MODEL_POOL_BLOCK` nur unter `orchestrator.model-routing: orchestrator-decides`; Provider-Registry/Goldens und `model-collector.free-priced` bleiben grün; kein `if provider ==` (provider-agnostic).
- **Free-Eligibility-Kriterien:**
  | Kriterium | Pflicht? | Prüfung |
  |---|---|---|
  | 0-Preis in `pricing-overlay.yaml` (input+output=0) | ja (für free-Pool) | `model-collector.free-priced` |
  | Mitgliedschaft im effektiven `free-models`-Pool | ja (für Free-Erkennung) | `_effective_model_pool` / `resolve_model_collectors` |
  | Modell im Provider-Namensraum auflösbar | ja | Config-Validierung / `apply_model_format` |
  | Kuratiert + `best_for` dokumentiert | ja | Review/Registry |
  | Nicht sicherheitskritisch ohne `allow-free-for-security` | Regel | Security-Guard |
  | Rang für Floor/Cap (Reverse-Lookup oder `tier`-Hinweis bei direkter Nennung) | ja (jede Rolle ist gefloored) | `complexity.model-unranked` |
  | `runtime_model_override` verifiziert | nein (Advisory); **ja** für harte Runtime-Durchsetzung | `surface_view.py:317-353` |
- **Fallback:** kein Free/`ignore-free`/Security-Block/alle unranked ⇒ nächster Kandidat (direktes Modell/Tier), danach Rollen-Tier; nie unter `min_tier`. Der bestehende `_collector_fallback` (`model_resolution.py:330-361`, aktiv u. a. unter `ignore-tiers: true`) prüft künftig denselben Floor-/Rang-Guard (IC-4, RVW-CTR-22) und wählt bei Verstoß den nächsten eligiblen Pool-Eintrag bzw. liefert `""` + `complexity.free-unavailable`.

### IC-8 — Orchestrator-Template und Rules

- **Dateien:** `agents/1-generic/orchestrator.md` (§0/§4/§4a, `:41-52,77,138-216`), `rules/1-generic/a2a-delegation-gates.md:68-87`, ggf. `spec-plan-workflow.md` (nur Verweis, keine Gate-Änderung).
- **Kontrakt:**
  - §0/§4: zweiachsige Tabelle (S/M/L/XL vs. C1–C4), Signal-Tabelle, Fail-safe/Eskalation, Floor-Tabelle/Verweis, Precedence (global > Overrides > models > tiers > Rollen-Tier), direkte Modellnamen.
  - §4a: Free-Präferenz/Fallback, Audit-Zeile `complexity=C# tier=…`.
  - „Complexity gate" (`:77`) wird gemäß O10 zu „Delegation-depth gate" umbenannt, sofern O10 bestätigt; Template-Inhalt für Complexity nur bei `complexity.mode: classify` gerendert (Default `off` byte-identisch).
  - Bestehende Pins (`tests/test_orchestrator_worker_report_contract.py:27`, `tests/test_orchestrator_handback_contract.py:69`, `tests/test_provider_agnostic_dispatch.py:983` u. a.) bleiben unter `mode: off` unverändert; Rebaseline nur im classify-Testpfad (AC-25).
- **Fehlerpfade:** keine Runtime-Fehler; Template bleibt Prompt-Guidance.

### IC-9 — Admin-UI

- **Dateien:** `docs/ui/admin-ui.html` (`saveProjectSection:6322-6335`, Nav `:1802`, Orchestrator-View, Routing-View, Role-defaults-Tabelle, Model-Overrides-View, Help-RouteMap/Help-IDs), `docs/api/admin-ui-reference.md`, Tests: **neu** `tests/test_admin_ui_complexity_section.py` (statische HTML-/RouteMap-/Help-ID-Asserts im Muster `tests/test_admin_ui_git_section.py`), Endpoint-Tests in `tests/test_admin_server.py`.
- **Kontrakt:**
  1. **Route `/project/complexity`** (Nav-Eintrag neben Routing/Model Overrides/Tier Overrides), View `viewProjectComplexity` mit Panels:
     - „General": `mode` (`off`/`classify`), `default_level` (`C1…C4`), Hilfetexte, `prefer_free` pro Stufe.
     - „Levels" (4 × C1–C4): Tier-Mehrfachauswahl `nano…ultra` für `tiers`; Modell-Editor `models` (Zeile: Datalist aus Provider-Modellen + optionales Tier-Dropdown `tier`-Hinweis; Inline-Warnung bei unranked/unbekannt vom Server); Anzeige der effektiven Kandidatenreihenfolge (models > tiers > Rollen-Tier).
     - „Free": Link/Absprung zum vorhandenen Collector-Editor (`orchestrator → Provider Overrides → Free models`), Anzeige effektiver Free-Pool/`ignore-free`/`allow-free-for-security`; **kein** zweiter Pool-Speicherort.
     - „Role floors": Tabelle aller aktiven Rollen mit Framework-Default (`role-defaults.yaml → roles.<role>.routing.min_tier/max_tier`, read-only Badge) und Projekt-Override (`routing-overrides.roles.<role>.min_tier/max_tier`, editierbar, „Reset to default"); `min_tier <= max_tier`/Override ≥ Framework-Floor clientseitig als Hinweis, **autoritativ serverseitig**.
     - **`model_range`-Matrix (O11, RVW-CTR-9):** Die View enthält die S/M/L/XL-`min`/`max`-Matrix und speichert über `saveProjectSection("model_range", …)`; der Schreibpfad ist in IC-10 unbedingt verdrahtet (Whitelist + `_guard_model_range_write` in beiden Pfaden). Ob die Matrix ausgeliefert wird, bleibt O11; die Vertrags-/Guard-Pflicht hängt nicht von O11 ab.
     - Save via `saveProjectSection("complexity", …)` + `saveProjectSection("routing-overrides", …)`; Dry-run-Button; Serverfehler erscheinen via Toast/Inline-Status (`err.message`), keine stillen Fehler, keine Client-Validierung als Gate.
  2. **Routing-View erweitern:** pro Rolle `min_tier`/`max_tier`-Override-Felder (Badge-Logik aus Server-`source`-Map), Speichern in `routing-overrides.roles.<role>`.
  3. **Role-defaults-Superadmin-View erweitern:** Spalten `min_tier`/`max_tier` (nested unter `routing`); `updateRole` muss verschachtelte Pfade (`routing.min_tier`) schreiben, ohne bestehende `routing`-Keys zu verlieren.
  4. **Help-IDs/Doku:** neue Help-IDs `project_instance-complexity`, `field-complexity_mode`, `field-complexity_default_level`, `field-complexity_level_tiers`, `field-complexity_level_models`, `field-complexity_prefer_free`, `field-complexity_role_floors`, `field-complexity_min_tier`, `field-complexity_max_tier`, `field-complexity_free_pool` in `docs/api/admin-ui-reference.md`; `routeMap`-Eintrag `"project/complexity": "project_instance-complexity"`; Erweiterung von `project_instance-routing`/`framework_defaults-role_defaults`; `project_instance-model_range` nur bei O11-Umsetzung.
- **Fehlerpfade:** HTTP 400 `{error: message}` ⇒ Toast + Inline-Status, keine Disk-Änderung; 200 ⇒ Backup. Statischer Test `tests/test_admin_ui_complexity_section.py` prüft Route, View-Funktion, RouteMap/Help-ID-Parität, Save-Aufrufe, Fehleranzeige-Elemente.

### IC-10 — Admin-Server: Schreibgrenzen und Guards

- **Dateien:** `scripts/admin-server.py` (`PROJECT_WRITABLE_SECTIONS:257-295`, `_validate_project_document:6554-6588`, `_write_project_section:6589-6637`, `_guard_routing_overrides_write:6698-6760`, `_guard_merge_policy_write:6647`, `_guard_model_block_write:6964`, `_guard_orchestrator_model_routing_write:7013-7081`), `scripts/lib/config.py` (IC-6). Tests: `tests/test_admin_server.py` (Endpoint), `tests/test_complexity_validator.py` (neu).
- **Kontrakt:**
  - `PROJECT_WRITABLE_SECTIONS` um `"complexity"` **und `"model_range"`** erweitern (`routing-overrides` ist bereits vorhanden, `:273`).
  - Neuer `_guard_complexity_write(section, data, existing)`: bei `section in ("complexity",)` (und als Bestandteil der Voll-Dokument-Validierung) ruft er `collect_complexity_errors(merged, provider_config, role_defs)` (IC-6), wirft bei Fehlern `ValueError` (HTTP 400 mit Feldnamen); keine Regel-Duplikation.
  - Neuer `_guard_model_range_write(section, data, existing)` (RVW-CTR-9): ruft `collect_model_range_errors(merged)` (pure Wrapper der bestehenden `_validate_model_range`-Regeln `config.py:2558-2637`), HTTP 400 mit Feldname bei ungültigen Brackets/`min > max`/Monotonie.
  - `_guard_routing_overrides_write` um Floor/Cap-Semantik erweitern (unknown roles, Schema, `min_tier <= max_tier`, Override ≥ Framework-Floor, `min_tier` ≤ Framework-Cap, IC-3) und auf `collect_complexity_errors`/`role_defs` stützen.
  - **Beide** Schreibpfade verdrahten: `_write_project_section` (`:6615-6637`) **und** `_validate_project_document` (`:6554-6588`, für Voll-Dokument-Saves und Fleet) rufen künftig `_guard_complexity_write`, `_guard_routing_overrides_write`, `_guard_model_range_write` (heutige Lücke `:6570-6587` vs. `:6625`).
  - Validierung erfolgt immer auf dem **gemergten** Gesamtdokument (Partial: `{**existing, section: data}`; Voll/Fleet: `new`).
  - **Superadmin-Role-defaults-Schreibpfad (RVW-CTR-25/30):** Der Framework-Config-Save für `role-defaults.yaml` im Super-Admin-Modus (Admin-UI `saveConfig("role-defaults")`/zugehöriger Endpoint) validiert die Rollen-Floors vor dem Schreiben mit den Strukturregeln (`min_tier` Pflicht, `tier-unknown`, `min_tier <= max_tier`) und lehnt ungültige Werte mit HTTP 400 + unveränderter Datei ab. Die Ungleichung `TIER_RANK[min_tier] <= TIER_RANK[roles.<role>.model]` prüft **nur die Framework-Default-Tabelle** (Sync-Default-Validator/Test, IC-3/AC-3/AC-27); ein explizit per Superadmin gespeicherter O3-Opt-in-Floor über dem aktuellen Modell wird **nicht** abgelehnt (IC-3). Projekt-Modus und Fleet `put-config` bleiben für `role-defaults.yaml` nicht schreibbar (IC-11).
- **Fehlerpfade:** `ValueError` ⇒ HTTP 400 `{error: message}` mit Feldname, Datei byte-identisch; Dry-run bleibt Hilfsmittel, kein Ersatz. Endpoint-Test: gültiger Save ⇒ 200 + Persistenz; ungültig ⇒ 400 + Datei unverändert (AC-17/19/31/34).

### IC-11 — Fleet-Server-Unterstützung

- **Dateien:** `scripts/lib/fleet_client.py:76-82,730-768`, `scripts/admin-server.py:7656-7707`, `docs/ui/fleet-ui.html:1211-1334`, `docs/api/fleet-api-reference.md`, `docs/howto/fleet-server.md:918-1027`, Tests `tests/test_fleet_put_config.py` (u. a. `test_ac41_never_writable_is_exact_set:64`), `tests/test_fleet_put_config_handler.py`.
- **Kontrakt:**
  - `REMOTE_WRITE_ALLOWLIST` += `"complexity"`, `"routing-overrides"`; `"model_range"` nur falls O11 den Fleet-Schreibpfad fordert (RVW-CTR-27). **Unabhängig davon** läuft `_guard_model_range_write` in `_validate_project_document` für jedes per Full-Document/Fleet gemergte Dokument, sobald `model_range` darin enthalten ist. **Nicht** in `REMOTE_NEVER_WRITABLE`; Sperrliste gewinnt weiterhin; Top-Level-Präfix-Semantik bleibt.
  - `role-defaults.yaml` bleibt **nicht** remote-schreibbar (Framework-Config, Projekt-Modus read-only); projektspezifische Abweichungen nur `routing-overrides.roles.<role>.min_tier/max_tier`.
  - Gate-Kette (Write-Token, `allow-remote-write`, Liveness, Nonce, `base_sha256`, Ops `set`/`delete` ≤20, Pfad-Regex) **unverändert**; kein neuer Befehlstyp/Protokolländerung.
  - `put-config`-Pfad `_fleet_put_config_handler` ruft `apply_config_ops` + `_assert_project_sections_writable` + `_validate_project_document` (mit den neuen Guards, IC-10); Fehler ⇒ `invalid_config`, Datei unverändert, Backup `0600`.
  - Effektive Schnittmenge mit `PROJECT_WRITABLE_SECTIONS` berücksichtigen (Key in beiden Sets).
  - **Fleet-UI:** Der generische Ops-Editor (`docs/ui/fleet-ui.html:1211-1334`) ist Vertrag (Pflicht): er kann `set/delete` auf `complexity.*`/`routing-overrides.*` erzeugen und zeigt `error.message` in der bestehenden Ausgabe; ein zusätzliches Op-Helfer-Panel bleibt O15 (nicht AC-pflichtig). Status über `get-config`/Ack, **kein** neues Heartbeat-/`fleet-status-v1`-Feld.
  - Doku: `fleet-api-reference.md`, `fleet-server.md` (Allowlist/Sperrliste/Validierungsliste/Beispiel-Ops).
- **Fehlerpfade:** unbekannter Key/Pfad ⇒ `invalid_args`; Guard-Verstoß ⇒ `invalid_config` mit Feldname; `base_hash_mismatch`/`comments_lost` unwritten; Tests für Allowlist-Exaktheit, Never-Writable-Exaktheit (`test_ac41_never_writable_is_exact_set`), Pfadpfad, Admin-UI-Parität.

### IC-12 — Durchsetzungsstufen und Runtime-Gate

- **Dateien:** `scripts/lib/surface_view.py:317-353`, `scripts/lib/variables.py:682-708`, `agents/1-generic/orchestrator.md:198-216`.
- **Kontrakt:**
  - **Stufe 1 (statisch):** Floors/Caps in `role-defaults.yaml`, Validator, Resolver-Klemme, Findings, Admin-UI-Rollen-Floors + Server-Guard, Fleet-Allowlist/Guards.
  - **Stufe 2 (advisory/prompt):** `complexity.mode: classify`, Envelope-Felder, `resolve_complexity`, Template/Rules, Audit, Free-Präferenz, Admin-UI-Complexity-View, Fleet-Ops.
  - **Stufe 3 (hart):** nur mit `runtime_model_override` und `verified_state: VERIFIED-RUNTIME` (Provider-Capability); ohne verifizierten Parameter degradiert `ORCH_MODEL_POOL_BLOCK` (`ORCH_MODEL_ROUTING_DEGRADED`-Hinweis), statische Fallback-Wahl bleibt gültig; eigenes Runtime-Gate/OQ O6.
- **Fehlerpfade:** fehlende Capability ⇒ advisory, kein Fehler; unverifizierte harte Durchsetzung ⇒ verboten.

### IC-13 — Doku, ADR, Tests, Doku-Index

- **Dateien:** `docs/INDEX.md` (eine Zeile + Zähler, beim Commit nachzuziehen — nicht Teil dieser Spec-Erstellung), `docs/api/admin-ui-reference.md`, `docs/api/fleet-api-reference.md`, `docs/howto/fleet-server.md`, **neu** `docs/adr/0012-complexity-tier-routing.md` (D1–D9; RVW-CTR-16), Adressierung O10-Namensbereinigung.
- **Testdateien (verbindlich, RVW-CTR-8):** neu `tests/test_complexity_validator.py` (pure Validator-Fälle, alle ERROR/Finding-IDs), `tests/test_tier_mapping_complexity.py` (`clamp_tier_to_floor_cap`, `model_tier_rank` inkl. Projekt-Override/Preset), `tests/test_model_resolution_complexity.py` (Precedence/Floor/Cap/Free/Fallback); erweitert `tests/test_admin_server.py` (HTTP-400/Byte-Identität für Partial+Full inkl. Fleet-Pfad), `tests/test_fleet_put_config.py`, `tests/test_fleet_put_config_handler.py`, neu `tests/test_admin_ui_complexity_section.py` (statische HTML-/RouteMap-/Help-ID-Asserts), bestehende Pin-Tests (IC-8).
- **Kontrakt:** Alle neuen Findings/IDs, Config-Keys, Help-IDs und Allowlist-Einträge sind dokumentiert; ADR 0012 hält Kontext/Entscheidung/Konsequenzen zu D1–D9 und den verworfenen Alternativen fest; Tests decken Byte-Identität (`mode: off`), Validierungs-/Precedence-Matrix, Admin-UI (static + Endpoint), Fleet-Parität, Help-ID/RouteMap, Allowlist-Exaktheit.

### 2.14 Threat Model (Remote-Schreibpfade, RVW-CTR-17)

| Frage | Antwort/Auflage |
|---|---|
| Was wird remote geschrieben, und wer darf es? | Nur `.meta-config/project.yaml` über `put-config` (`complexity`, `routing-overrides`; optional `model_range` gem. O11). Vertrauensgrenze ist der Fleet-Operator mit Write-Token + `allow-remote-write`; Nonce/`base_sha256`/Liveness bleiben Pflicht (IC-11). Ein kompromittiertes Token kann damit Rollen-Floors/Caps, Complexity-Modelle und Free-Präferenz einer Instanz ändern — aber **nicht** unter den Framework-Floor (Guard IC-3/IC-10) und nicht `fleet`/`admin-ui`/`hooks`/`repo_containment` (`REMOTE_NEVER_WRITABLE` gewinnt). |
| Welche Umgehungspfade sind abgedeckt? | (a) Legacy-`routing` kann UI-/Fleet-Edits nicht schatten (`complexity.legacy-routing-ignored`, IC-3/AC-33); (b) Partial- und Voll-Dokument-Pfad rufen dieselben Guards (`_guard_complexity_write`/`_guard_routing_overrides_write`/`_guard_model_range_write`, IC-10); (c) Pfad-Präfix-Allowlist greift nur Top-Level, Sperrliste gewinnt immer; (d) `role-defaults.yaml` ist nicht Teil von `put-config` (Framework-Config, Projekt-Modus read-only); (e) unbekannte/typo Modell-IDs sind Load-ERROR, unranked/security-free blockiert. |
| Warum reicht das? | Es ist eine **Konvention + Validierungsgrenze** gegen Fehlkonfiguration und versehentliche Rechteausweitung durch einen legitimen Operator; gegen ein voll kompromittiertes Write-Token schützt nur die Gate-Kette (Token/Nonce/TLS). Restrisiko bleibt in R13/R16 dokumentiert. Negativtest: derselbe ungültige Floor/Modell wird in Partial-, Voll- und Fleet-Pfad mit Datei byte-identisch abgelehnt (AC-17/19/31). |

## 3. Datenfluss

1. **Sync-Zeit (statisch):** `role-defaults.yaml` (`roles.<role>.model`, `routing.min_tier/max_tier` mit Default `nano` bzw. explizitem Schutz-Floor ≤ Rollenmodell, `size_class`) + Projekt-Config (`complexity`, `routing-overrides`, `model_range`, OMR-Pools) → Resolver klemmt das Rollen-Tier in `[min_tier, max_tier]` (bei Default-Floors `TIER_RANK[min_tier] <= TIER_RANK[model]` idempotent), danach `model_range`-Clamp; ohne `complexity`-Key und mit Default-Floors: byte-identisches Rendering.
2. **Admin-UI:** `GET /api/config/project` → `viewProjectComplexity`/`viewProjectRouting`/`viewRoleDefaults`; Save `PUT /api/config/project/section` bzw. `PUT /api/config/project` → `_assert_project_sections_writable` → `_guard_complexity_write`/`_guard_routing_overrides_write`/`_guard_model_range_write` (gemeinsamer Validator `collect_complexity_errors`/`collect_model_range_errors`) → HTTP 400 mit Feldname (Toast + Inline, keine Disk-Änderung) oder 200 + Backup.
3. **Fleet:** `get-config` (Hash) → `put-config` mit `base_sha256` + `ops` (`set complexity.mode "classify"`, `set complexity.levels.C1.models [...]`, `set routing-overrides.roles.code-reviewer.min_tier "powerful"`) → Gate-Kette (Token, `allow-remote-write`, Liveness, Nonce) → Allowlist/Sperrliste → `base_sha256` → Ops anwenden → Gesamtdokument-Validierung inkl. `_guard_complexity_write`/`_guard_routing_overrides_write`/`_guard_model_range_write` (IC-10) → Schreiben mit Roundtrip-Guard/Backup `0600`; Fehler ⇒ `invalid_config`, Datei unverändert; `role-defaults.yaml` bleibt außerhalb von `put-config` (IC-11).
4. **Dispatch-Zeit:** Orchestrator klassifiziert `S/M/L/XL` unverändert und zusätzlich `C*` (deterministischer Vorschlag + Bestätigung); `payload.complexity`/`complexity_reason` + Tracker-Zeile `complexity=C# target=<model|tier|free> effective=<model|tier|free> (source=…; floor|cap applied|skipped: <reason>)`.
5. **Auflösung (Reihenfolge = Precedence-Tabelle, RVW-CTR-4):** Rang 1 global/pin → Rang 2 `payload.model_override` (Pool-Containment + Security-Free + Rang-Check, Reject bei außerhalb/unranked) → Rang 3 `payload.tier_override` (in `[min_tier, max_tier]`, sonst Reject) → Rang 4 `tier-overrides.<role>` (load-validiert, Reject bei ungültig) → Rang 5a `levels[C*].models` (Rang-Check, Security-Free, bekannt; unranked/außerhalb ⇒ überspringen) → Rang 5b `levels[C*].tiers` mit Free-Präferenz C1/C2 (Tier geklemmt; Free-Pool-Modell Rang-Check, nie klemmen) → Rang 6 statisches Rollen-Tier (geklemmt) → `model_range`-Clamp → `_resolve_tier_to_model` + `apply_model_format`.
6. **Fehlerpfade:** Stufe fehlt/ungültig ⇒ `effective_level = max(proposal, default_level)` (im Zweifel höher); Konfigfehler ⇒ Load-ERROR + Admin/Fleet HTTP 400/`invalid_config`; kein Kandidat ⇒ Findings (`complexity.no-candidate`/`complexity.free-unavailable`) + statisches Rollen-Tier; Override unter Floor ⇒ Reject + Audit; `ignore-tiers` ⇒ `complexity.inert`, Collector-Fallback bleibt Floor-/Rang-geprüft (IC-4); `model_range`-Konflikt ⇒ `complexity.floor-range-conflict`; unranked ⇒ WARN + übersprungen (Ausnahme Default-Floor `nano` im Collector-Fallback, IC-4); Legacy-`routing`-Floors ⇒ `complexity.legacy-routing-ignored`.
7. **Persistenz:** kein neuer Zustand außer Config (`.meta-config/project.yaml` schreibbar; Framework-Configs nur Super-Admin/lokal) und gerenderten Artefakten; die Stufe lebt in Envelope/Tracker/Checkpoint; `tier-overrides` bleibt Projekt-Config.

## 4. Acceptance Criteria

Jedes AC nennt seine ICs; alle Prüfungen ohne Netz. Testdateien gemaß IC-13.

1. **AC-1 (IC-1, IC-3, IC-4 — Byte-Identität Default):** *Given* Projekt ohne `complexity`-Key (Default `off`) und Framework-Default-Floors (`nano` bzw. expliziter Schutz-Floor mit `TIER_RANK[min_tier] <= TIER_RANK[roles.<role>.model]`), *when* `sync.py` läuft, *then* sind alle generierten Artefakte/Goldens/Korpus-Hash byte-identisch zu heute; Prüfung umfasst explizit die sechs `nano`-Rollen `intern-developer`, `test-executor`, `git`, `feedback`, `knowledge-indexer`, `knowledge-gardener` sowie mindestens eine `balanced`-Rolle (`developer`).
2. **AC-2 (IC-1, IC-6 — Schema-Validierung):** *Given* unbekannter Key, ungültiger `mode`, `default_level` oder Tier-Token, *then* Schema-/Load-Fehler (`complexity.invalid`/`complexity.tier-unknown`/`complexity.level-unknown`); *given* Stufe mit leeren `models` und `tiers`, *then* `complexity.level-empty`; *given* `{model: "", tier: bad}`, *then* Fehler; *given* gültige gemischte Form, *then* ok.
3. **AC-3 (IC-3 — Rollen-Floors):** *Given* jede Rolle in `role-defaults.yaml`, *then* stimmt `routing.min_tier` mit der dokumentierten Welle-1-Default-Tabelle überein (`security-auditor`, `ai-security-guardian`, `se-architect`, `se-critic`, `code-reviewer`: `powerful`; alle übrigen: `nano`; `code-reviewer` `model: powerful`, `:1223`), gilt `min_tier <= max_tier` und für jeden Default-Floor `TIER_RANK[min_tier] <= TIER_RANK[roles.<role>.model]`; *given* `min_tier > max_tier`, *then* `complexity.min-above-max` (rc 1 in `--validate`); *given* ein per Superadmin gesetzter O3-Opt-in-Floor über dem aktuellen Modell (`TIER_RANK[min_tier] > TIER_RANK[model]`), *then* ist er zulässig (bewusste Opt-in-Rendering-Änderung, IC-3/IC-10), wird aber nicht Teil der Default-Tabelle.
4. **AC-4 (IC-3, IC-10, IC-11 — Floor-Guard):** *Given* `routing-overrides.roles.<role>.min_tier` unter dem Framework-Floor, *then* lehnen Sync-Validator, Admin-UI (Partial + Full, HTTP 400) und Fleet `put-config` (`invalid_config`) ab (`complexity.override-below-floor`), Datei byte-identisch; *given* `min_tier > max_tier` im Override, *then* ebenso abgelehnt; *given* `min_tier` über Framework-Cap, *then* `complexity.override-above-cap`.
5. **AC-5 (IC-4 — Precedence models > tiers > Rollen-Tier):** *Given* Stufe mit `models` und `tiers` und einem gültigen direkten Modell, *then* wählt der Resolver das erste eligible Modell aus `models`; *given* alle Modelle übersprungen (unranked/security-free/Rang außerhalb), *then* erster eligible Tier-Kandidat; *given* alle Tiers nicht auflösbar, *then* geklemmtes Rollen-Tier.
6. **AC-6 (IC-4 — Floor/Cap-Klemme):** *Given* Rollen-Floor `powerful`, Kandidat `nano`, *then* geklemmt auf `powerful`; *given* Cap `balanced`, Kandidat `max`, *then* geklemmt auf `balanced`; *given* invertierte/unbekannte Grenzen, *then* Pass-through wie `clamp_tier_to_range`.
7. **AC-7 (IC-2, IC-4 — Modell→Tier-Rang):** *Given* `tier`-Hinweis, *then* gewinnt der Hinweis (Deklaration, kurzschließt Lookup); *given* Modell in mehreren Tier-Mappings (`opencode-go/deepseek-v4.1-flash`), *then* alle anwendbaren Quellen (Projekt-`provider-tier-overrides`, aktives Preset inkl. Projekt-Schatten, Registry, globales Preset-Fallback) tragen bei und der **höchste** Treffer gewinnt (`powerful`); *given* Projekt-Override `fast` und Registry `powerful` für dasselbe Modell, *then* `powerful`, bei Override `ultra` ⇒ `ultra`; *given* Modell ohne Hint/Treffer, *then* `None`/unranked ⇒ `complexity.model-unranked`, für **jede** Rolle (Floor Pflicht) übersprungen — nutzbar nur mit `tier`-Hinweis (keine „unfloored"-Ausnahme).
8. **AC-8 (IC-4, IC-6 — Direkte Modellnamen fail-closed):** *Given* global unbekannte Modell-ID, *then* `complexity.model-unknown` (Load-ERROR, rc 1; Universum alle Registry-Provider + Projekt-Overrides, auch wenn Provider im Projekt nicht aktiv ist); *given* Modell nur bei anderem Provider bekannt, *then* für Ziel-Provider P `complexity.model-foreign-provider` (INFO) und übersprungen; *given* Rang unter Floor/über Cap, *then* Kandidat übersprungen + Audit `complexity.model-below-floor`/`-above-cap` (Override-Modus Reject, IC-4).
9. **AC-9 (IC-4, IC-7 — Free-Präferenz):** *Given* C1/C2 mit `prefer_free: true` und nicht-leerem, gerangtem Free-Pool innerhalb `[min_tier, max_tier]`, *then* bevorzugt der Resolver Free-Einträge vor Tier-Kandidaten, nie unter Floor; *given* C3/C4, *then* `preferred-models` vor Free (Free nur letzter Fallback); *given* `ignore-free: true` oder leerer Pool oder Security-Block, *then* Fallback auf nächsten Kandidaten + `complexity.free-unavailable` (bei verfügbarer Free-Präferenz).
10. **AC-10 (IC-7 — Free-Erkennung/SubQ):** *Given* `opencode-go/subq-savant-1.4-free` in `free-models` **und** `pricing-overlay.yaml` mit `input: 0.0`/`output: 0.0` **und** `tier`-Hinweis im Complexity-Eintrag (oder Tier-Mapping), *then* ist es Free und als direktes Modell nutzbar; *given* nur Pool-Mitglied ohne Hint/Tier-Mapping, *then* `complexity.model-unranked` und übersprungen (AC-35); *given* 0-Preis aber ohne Pool-Mitgliedschaft, *then* **nicht** Free; *given* Pool-Mitglied ohne 0-Preis, *then* `model-collector.free-priced`; *given* Security-Rolle + Free + `allow-free-for-security: false`, *then* blockiert `model-routing.security-free-blocked` (einzige ID); *given* Opt-in true, *then* WARNING `model-routing.security-free-optin`; kein `if provider ==` im Diff.
11. **AC-11 (IC-5 — Envelope-/Fail-safe):** *Given* `payload.complexity` fehlt oder unbekannt, *then* `effective_level = max(deterministic_proposal, default_level)` (C4-Vorschlag + fehlendes Feld ⇒ C4); *given* gültiges Payload unter Vorschlag ohne `complexity_reason`, *then* `effective_level = proposal` (Validator-Regel, nicht JSON-Schema); *given* dasselbe mit nicht-leerem `complexity_reason`, *then* Payload-Level akzeptiert + Audit; *given* Envelope-Schema, *then* `payload.complexity` Enum/`complexity_reason` String validiert.
12. **AC-12 (IC-5, IC-4 — Eskalation/Overrides):** *Given* Modell-Fehlversuch, *then* Eskalation nur nach oben (nächste C-Stufe bis C4 oder `tier_override` ≥ Floor, max. 1/Task); *given* `tier_override` unter Floor/über Cap, *then* Reject + Audit `tier_override=<tier> (rejected: <reason>)`; *given* `model_override` außerhalb Pool oder Free für Security, *then* Reject wie heute (zusätzliche Rang-/Floor-Fälle in AC-29).
13. **AC-13 (IC-4, IC-6 — Schichten/Konflikt):** *Given* Floor/Cap und `model_range`-Klammer, *then* Reihenfolge Ziel → Floor/Cap → `model_range`-Clamp; *given* Floor außerhalb Klammer, *then* `complexity.floor-range-conflict` (WARNING); *given* `ignore-tiers: true`, *then* `complexity.inert` (WARNING), Floor/Cap-Validierung/Rang-Ermittlung bleibt und der Collector-Fallback prüft denselben Guard (AC-37).
14. **AC-14 (IC-1 — Modus off/classify):** *Given* `mode: off`, *then* keine Template-/Complexity-Änderung, keine Wirkung; *given* `mode: classify`, *then* Orchestrator-Prompt enthält die C-Stufen-Regeln und Audit-Zeile; Golden-/Pin-Rebaseline nur für den classify-Pfad nachgewiesen.
15. **AC-15 (IC-9 — Admin-UI Route):** *Given* `tests/test_admin_ui_complexity_section.py` (statische Asserts auf `docs/ui/admin-ui.html`), *then* existieren Route `/project/complexity`, Nav-Eintrag, `viewProjectComplexity`, `mode`/`default_level`/`prefer_free`, 4 Level-Panels mit Tier-Auswahl, Modell-Editor (Datalist + Tier-Hinweis) und Kandidaten-Reihenfolge-Anzeige, Save-Aufrufe `saveProjectSection("complexity", …)`/`saveProjectSection("routing-overrides", …)`, `routeMap`-Eintrag `"project/complexity"` und alle Help-IDs in `docs/api/admin-ui-reference.md` (RouteMap/Help-Paritätstest grün).
16. **AC-16 (IC-9 — Admin-UI Role Floors/Free):** *Given* statische/Unit-Tests (`tests/test_admin_ui_complexity_section.py`), *then* Role-Floors-Panel zeigt Framework-Default read-only und Projekt-Override editierbar mit Reset; Free-Panel zeigt effektiven Pool/`ignore-free`/`allow-free-for-security` und verlinkt Collector-Editor (kein zweiter Speicherort); Routing-View schreibt `routing-overrides.roles.<role>.min_tier/max_tier`; `updateRole` schreibt nested `routing.min_tier` und erhält bestehende `routing`-Keys (Test).
17. **AC-17 (IC-10 — Server-Guard beide Pfade):** *Given* ungültige Complexity-Daten, *when* `PUT /api/config/project/section` **oder** `PUT /api/config/project` in `tests/test_admin_server.py`, *then* HTTP 400 `{error: …}` mit Feldname, `project.yaml` byte-identisch; *given* dasselbe über Fleet `put-config` (`tests/test_fleet_put_config_handler.py`), *then* `invalid_config`, Datei unverändert; ein Validator (`collect_complexity_errors`, kein Regel-Duplikat, Inspektions-/Verhaltenstest).
18. **AC-18 (IC-9, IC-10 — UI-Fehleranzeige):** *Given* statischer Test der View + Server-Endpoint-Test, *then* die View zeigt `err.message` in Toast und Inline-Status (Elemente/Route geprüft), Save kodiert keine Client-Validierung als Gate, Dry-run verändert keine Datei.
19. **AC-19 (IC-10 — `routing-overrides`-Lücke geschlossen):** *Given* ungültiger `routing-overrides`-Payload (z. B. `min_tier > max_tier`) über Voll-Dokument-Save oder Fleet, *then* HTTP 400/`invalid_config` und Datei byte-identisch (vorher ungeprüft); Partial-Pfad-Verhalten bleibt erhalten (Test in `tests/test_admin_server.py` + `tests/test_fleet_put_config_handler.py`).
20. **AC-20 (IC-11 — Fleet-Allowlist):** *Given* Diff/Tests (`tests/test_fleet_put_config.py`), *then* `REMOTE_WRITE_ALLOWLIST` enthält exakt zusätzlich `complexity` und `routing-overrides` (plus `model_range` nur bei O11-Fleet-Entscheidung, sonst nicht); `REMOTE_NEVER_WRITABLE` exakt unverändert (`test_ac41_never_writable_is_exact_set:64` grün); `fleet`, `admin-ui`, `hooks`, `repo_containment` weiter gesperrt; Sperrliste gewinnt über Allowlist.
21. **AC-21 (IC-11 — Fleet-Validierung/Gate):** *Given* `put-config` für `complexity`/`routing-overrides` in `tests/test_fleet_put_config_handler.py`, *then* gelten `base_sha256`, Gate-Kette (Token, `allow-remote-write`, Liveness, Nonce), `_validate_project_document`-Guards und Roundtrip-Guard unverändert; *given* `role-defaults`-Pfad, *then* abgelehnt/nicht im Scope; *given* ungültiger Floor, *then* `invalid_config` mit Datei byte-identisch.
22. **AC-22 (IC-11 — Fleet-UI/Status):** *Given* statischer Test auf `docs/ui/fleet-ui.html` und `docs/api/fleet-api-reference.md`, *then* existiert der generische Ops-Editor (Pfad+JSON-Wert, `set`/`delete`, ≤20 Ops) mit Fehleranzeige aus `error.message` und kann `set complexity.*`/`set routing-overrides.*` abbilden; `fleet-status-v1` bleibt ohne neues Pflichtfeld (O15; Op-Helfer-Panel ist nicht AC-pflichtig).
23. **AC-23 (IC-12 — Runtime-Gate):** *Given* Provider ohne `runtime_model_override` oder `verified_state != VERIFIED-RUNTIME`, *then* bleibt Wirkung advisory; `ORCH_MODEL_POOL_BLOCK` degradiert mit Hinweis; harte Durchsetzung erst nach Runtime-Spike (O6), kein direkter Pfad.
24. **AC-24 (IC-6 — Findings/Exit):** *Given* ERROR-Fall im Projekt, *when* `sync.py --validate`, *then* rc 1 und Finding-ID vorhanden; *given* Consistency-Fälle, *then* nur WARNING/INFO und kein Render-Bruch; `complexity.summary` listet Stufen/Floors/Free-Abdeckung.
25. **AC-25 (IC-7, IC-8 — Provider-Agnostik/Pins):** *Given* Diff der geänderten Module, *then* kein `provider ==`-Branch; Provider-Registry-/Golden-Tests und `model-collector.free-priced` grün; die benannten Pin-Tests (`test_orchestrator_worker_report_contract.py:27`, `test_orchestrator_handback_contract.py:69`, `test_provider_agnostic_dispatch.py:983`) sind unter `mode: off` unverändert grün; Rebaseline ausschließlich im `classify`-Fixture-Test.
26. **AC-26 (IC-13 — Doku/ADR/Trace):** *Given* Doku/ADR, *then* Help-IDs in `admin-ui-reference.md` + RouteMap, Allowlist/Sperrliste/Validierung in `fleet-api-reference.md`/`fleet-server.md`, Finding-IDs dokumentiert, `docs/adr/0012-complexity-tier-routing.md` (D1–D9) existiert, `docs/INDEX.md`-Zeile beim Commit nachgezogen; `spec-id: SPEC-complexity-tier-routing` referenziert.
27. **AC-27 (IC-3 — Default-Floor-Stabilität):** *Given* jedes `roles.<role>.routing.min_tier` im Framework-Default (`nano` bzw. expliziter Schutz-Floor), *then* gilt `TIER_RANK[min_tier] <= TIER_RANK[roles.<role>.model]` für jede Rolle (namentlich die sechs `nano`-Rollen), und ein Sync unter `mode: off` klemmt kein Rollenmodell (`test_model_resolution_complexity.py`).
28. **AC-28 (IC-4 — Precedence Overrides vor Complexity):** *Given* `complexity.mode: classify`, C1-Modell `X` in `models` und gleichzeitig `payload.tier_override: powerful` (in Grenzen), *then* gewinnt `tier_override` (Rang 3 vor 5a/5b); *given* `payload.model_override: Y` und `complexity`, *then* gewinnt `Y` (Rang 2); *given* `tier-overrides.<role>: fast` und `complexity`, *then* gewinnt `tier-overrides` (Rang 4); jeder Fall mit Audit-Zeile.
29. **AC-29 (IC-4, IC-6 — Override-Cap/Floor/Modell-Rang):** *Given* `payload.tier_override` über Rollen-Cap, *then* Reject `complexity.override-above-cap` (Dispatch-Emission, IC-6) + Fallback; *given* `tier-overrides.<role>` unter Floor (Load), *then* ERROR `complexity.override-below-floor` (rc 1; Admin/Fleet 400), zur Laufzeit Reject; *given* `payload.model_override` mit Rang unter Floor/über Cap oder unranked, *then* Reject (`complexity.override-below-floor`/`-above-cap` bzw. `complexity.model-unranked`, Dispatch-Emission) + Audit + Fallback Rollen-Tier; *given* `routing-overrides`-`min_tier` über Framework-Cap, *then* `complexity.override-above-cap` (Load).
30. **AC-30 (IC-3, IC-6, IC-10 — fehlendes `min_tier`):** *Given* eine Rolle in `role-defaults.yaml` ohne `routing.min_tier` oder mit leerem/unbekanntem Wert, *when* `--validate` läuft, *then* Load-ERROR `complexity.min-tier-missing` (bzw. `complexity.tier-unknown`), rc 1, kein stiller Default in der Auflösung; *given* der Super-Admin-Role-defaults-Schreibpfad (Framework-Config-Save, nicht Fleet/Projekt-Admin, IC-10), *then* lehnt der Server denselben Fehler mit HTTP 400 und unveränderter Datei ab (Guard-Test); Fleet `put-config`/Projekt-Admin erreichen `role-defaults.yaml` nicht (IC-11).
31. **AC-31 (IC-6, IC-10, IC-11 — unbekanntes Modell via Admin/Fleet):** *Given* `complexity.levels.C3.models: [opencode-go/does-not-exist]`, *when* Partial-Section-Save, Voll-Dokument-Save und Fleet `put-config`, *then* jeweils Ablehnung (`complexity.model-unknown` als Feld-/Fehlermeldung, HTTP 400 bzw. `invalid_config`), Datei byte-identisch, und `--validate` rc 1.
32. **AC-32 (IC-1, IC-6 — partielle `levels` unter classify):** *Given* `mode: classify` ohne `levels` oder nur `levels.C2`, *then* keine Load-Fehler; fehlende Stufen fallen auf `COMPLEXITY_TIER_DEFAULT`/`prefer_free`-Defaults zurück, `default_level` fehlt ⇒ C2; *given* explizit `C1: {tiers: [], models: []}`, *then* `complexity.level-empty` (ERROR).
33. **AC-33 (IC-3, IC-6 — Legacy-`routing` schattet nicht):** *Given* `routing.roles.code-reviewer.min_tier: nano` **und** ein gültiger UI-/Fleet-Write `routing-overrides.roles.code-reviewer.min_tier: powerful`, *then* liest der Resolver ausschließlich `routing-overrides` (`powerful` wirkt), es entsteht `complexity.legacy-routing-ignored` (WARNING) für den Legacy-Eintrag, und kein UI-/Fleet-Write wird von `routing` überlagert.
34. **AC-34 (IC-9, IC-10 — `model_range`-Schreibpfad):** *Given* `PUT /api/config/project/section` mit `section: model_range` (gültige S/M/L/XL-Brackets), *then* 200 + Persistenz (Whitelist enthält `model_range`); *given* ungültige Brackets/`min > max`/Nicht-Monotonie, *then* HTTP 400 mit Feldname aus `_guard_model_range_write`, Datei byte-identisch; derselbe Guard läuft in `_validate_project_document` (Voll-Dokument-Pfad, den Fleet für jedes gemergte Dokument aufruft) — der Fleet-Test ist bedingt: nur wenn O11 `"model_range"` in `REMOTE_WRITE_ALLOWLIST` aufnimmt, ist der Pfad über `put-config` erreichbar, sonst wird der Guard direkt/über den Voll-Dokument-Pfad getestet (RVW-CTR-27); UI-Matrix bleibt O11-abhängig, der API-/Guard-Vertrag nicht.
35. **AC-35 (IC-4, IC-7 — Free-Pool unter Floor/unranked):** *Given* `free-models` enthält ein Modell, dessen `model_tier_rank` unter dem Rollen-`min_tier` liegt (Fixture z. B. Rank `nano` bei Rolle Floor `powerful`), *then* wird es übersprungen (Audit `complexity.model-below-floor`, kein Klemmen), der Resolver wählt den nächsten Kandidaten bzw. Tier; *given* ein unranked Free-Pool-Modell (z. B. `subq-savant-1.4-free` ohne Mapping), *then* `complexity.model-unranked` + übersprungen; sind alle Free-Kandidaten unbrauchbar, `complexity.free-unavailable` + Tier-Fallback.
36. **AC-36 (IC-3, IC-4 — C1-Downgrade trotz Byte-Identität):** *Given* Rolle `developer` (`model: balanced`) mit Default-Floor `nano` (Tabelle IC-3), `complexity.mode: classify` und C1 (`tiers: [nano, fast]`), *when* ein Task mit C1 dispatched wird, *then* löst der Resolver `fast` oder `nano` auf (Downgrade unter `balanced` möglich); *given* dieselbe Rolle unter `mode: off`, *then* bleibt das gerenderte Modell `balanced` (byte-identisch); *given* die Default-Schutzrolle `code-reviewer` (Default-Floor `powerful`), *then* klemmt derselbe C1-Task auf `powerful` (Floor schützt).
37. **AC-37 (IC-4, IC-7 — `ignore-tiers`-Collector-Fallback mit Floor-Guard):** *Given* `ignore-tiers: true`, Rolle mit explizitem Floor `powerful` und `free-models`-Eintrag mit Rang `fast` (niedriger als Floor), *then* liefert `_collector_fallback` dieses Modell **nicht** (übersprungen, Audit `complexity.model-below-floor`), wählt den nächsten eligiblen Pool-Eintrag oder `""` + `complexity.free-unavailable`; *given* derselbe Fall mit unranked Pool-Modell und explizitem Floor `powerful`, *then* `complexity.model-unranked` + übersprungen; *given* Default-Floor `nano` und ungesetztem Cap, *then* bleibt das heutige Byte-Verhalten für unranked Pool-Kandidaten erhalten; *given* Security-Rolle ohne `allow-free-for-security`, *then* weiterhin `model-routing.security-free-blocked`.
38. **AC-38 (IC-2 — Rang-Quellen-Konflikt):** *Given* dasselbe Modell ist in `provider-tier-overrides` (Projekt) auf `fast` und in der Registry auf `powerful` gemappt, *when* `model_tier_rank(...)` läuft, *then* liefert es `powerful` (höchster Treffer aller anwendbaren Quellen); *given* Projekt-Override auf `ultra`, *then* `ultra`; *given* gesetzter `hint: fast`, *then* gewinnt der Hinweis `fast` unabhängig von den Mappings (`tests/test_tier_mapping_complexity.py`).

## 5. Optionen mit Trade-offs (getreu Concept)

- **6a Stufen:** 4 Stufen C1–C4 gewählt (A); 3 Stufen (B) verlieren eigene Security-/Schema-Stufe; C=S/M/L/XL (C) reproduziert Konfundierung.
- **6b Mapping:** Kandidatenliste + Free-Präferenz gewählt (A); Single-Tier (B) kein Fallback; `model_range`-Brackets (C) falsche Semantik/Kalibrierung — Mechanik (`TIER_RANK`, `normalize_bracket_to_preset`, `clamp_tier_to_range`) übernommen.
- **6c Free-Begriff:** OMR-Pool gewählt (a); Pseudo-Tier `free` (b) bricht OMR-Freeze; Provider-Profil (c) bricht Provider-Agnostik.
- **6d Preisbegriff:** kuratierte Liste + 0-Preis-Overlay gewählt (A); Netz-Abfrage (B) nicht deterministisch.
- **6e Admin-UI:** dedizierte View + View-Erweiterungen gewählt (A); Roh-JSON (B) nur Fallback; neue Komponente (C) abgelehnt.
- **6f Fleet:** `complexity`/`routing-overrides` über bestehenden `put-config`-Pfad mit Guard gewählt (A); nur `complexity` (B) Rückfall (O14); beide gesperrt (C) abgelehnt.
- **Direkte Modelle (§5):** `models` vor `tiers` mit Rang-Ableitung gewählt (A); nur direkte Modelle (B) abgelehnt; Pflicht-`{model, tier, source}` (C) abgelehnt, optionaler `tier`-Hinweis übernommen.

## 6. Entscheidungen (aus Concept D1–D9)

| ID | Entscheidung | Konsequenz |
|---|---|---|
| D1 | Neue Achse C1–C4 orthogonal zu S/M/L/XL; steuert nur Modell-/Tier-Kandidaten | Orchestrator klassifiziert zwei Achsen; Gates unverändert |
| D2 | Kandidatenliste je Stufe, Default C1 `[nano,fast]` … C4 `[powerful,max]`; `ultra` zulässig, nie empfohlen | Tabelle in `tier_mapping.py` als einzige Quelle |
| D3 | `roles.<role>.routing.min_tier` Pflicht + optional `max_tier`; Override `min_tier <= max_tier`; Floor immer wirksam | Default-Floor `nano` bzw. expliziter Schutz-Floor ≤ Rollenmodell (byte-identisch, Downgrade möglich); Overrides unter Floor Reject |
| D4 | Free bleibt OMR-Pool; C1/C2 free, C3/C4 preferred; Security/Floor schlagen free | Keine Tier-Leiter-Änderung; Free über Pool + 0-Preis |
| D5 | Optionale Config `complexity`; Default off; Stufe 1/2 advisory; Stufe 3 nur `VERIFIED-RUNTIME` | Ohne Runtime-Capability Prompt-Guidance + statische Findings |
| D6 | Schichten: Rollen-Floor/Cap → `model_range`-Clamp (#960); Konflikt `complexity.floor-range-conflict` | `ignore-tiers` ⇒ `complexity.inert` |
| D7 | `models` > `tiers` > Rollen-Tier (über allen: Precedence 1–4); Rang per Hint/Reverse-Lookup; unranked fail-closed; Free über Pool+0-Preis | Free-Modelle ohne Mapping brauchen `tier`-Hinweis |
| D8 | Admin-UI: `/project/complexity` + Routing-View-Floors + Role-defaults-Spalten; `_guard_complexity_write` in beiden Schreibpfaden; Help-IDs/RouteMap | Validierung serverseitig, Fehler sichtbar |
| D9 | Fleet: `complexity` + `routing-overrides` in Allowlist + `PROJECT_WRITABLE_SECTIONS`, gemeinsame `_validate_project_document`-Guards; `role-defaults` bleibt Framework-Config | Kein Protokoll-Churn; Allowlist-/Guard-Tests |

## 7. Wellen / Arbeitspakete und Quellen

| Welle / AP | Inhalt | Größe |
|---|---|---|
| Welle 0 — AP A0 (ADR) | `docs/adr/0012-complexity-tier-routing.md` zu D1–D9 (Pflicht vor Plan, RVW-CTR-16) | S (1 Datei) |
| Welle 1 — AP A (Core) | `min_tier`/`max_tier` in `role-defaults.yaml` (Welle-1-Default-Tabelle: fünf Schutz-Floors `powerful`, sonst `nano`, IC-3) + Override/Schema, Validator-Codes/`collect_complexity_errors`, Resolver-Klemme, `clamp_tier_to_floor_cap`, Legacy-`routing`-Warnung, Findings/Summary, Tests | M (ca. 8–12 Dateien) |
| Welle 1 — AP B (Admin-UI Stufe 1) | Routing-View-Floors, Role-defaults-Tabelle nested `routing`, Server-Guards (`complexity`/`routing-overrides`/`model_range`) in beiden Pfaden, `model_range`-Whitelist, Help-IDs/RouteMap, statische UI-Tests | M (ca. 5–8 Dateien) |
| Welle 1 — AP C (Fleet Stufe 1) | Allowlist += `complexity`, `routing-overrides` (bzw. O14), `_validate_project_document`-Guards, Paritätstests, Doku | S–M (ca. 5–7 Dateien) |
| Welle 2 — AP D (Complexity-Core) | `complexity`-Config/Schema, `COMPLEXITY_LEVELS`/Default-Map, `model_tier_rank`, Envelope + `resolve_complexity`, Template/Rules §4/§4a, Free-Präferenz/Fallback, Audit, Golden-Rebaseline | M (ca. 10–15 Dateien) |
| Welle 2 — AP E (Admin-UI + Fleet Complexity) | `/project/complexity`-View, Modell-Datalist/Tier-Hinweis, Fleet-UI-Op-Helfer/Fehleranzeige, Help-IDs | M (ca. 4–7 Dateien) |
| Welle 3 — AP F (Runtime, nach O6) | harte Runtime-Modellwahl über `runtime_model_override: VERIFIED-RUNTIME`, Provider-Probe | L (eigenes Vorhaben) |

**Quellen (Concept §17, am Arbeitsstand 2026-12-15 nachgelesen):** `scripts/lib/tier_mapping.py:22-63`; `scripts/lib/model_resolution.py:32-34,88-93,203-262,425-472,495-514,535-545,597-623,626`; `config/role-defaults.yaml:108,401,469,646,682,691,797,807,1223,2075,2099,2698-2703`; `config/ai-providers.yaml:758-767`; `config/pricing-overlay.yaml:86-161`; `config/project-config.schema.json:583,3245-3293,3521-3580`; `schemas/a2a-handoff.schema.json:84-112`; `scripts/lib/delegation_syntax.py:629-796,816-885,913-1105`; `scripts/lib/consistency/model_routing.py:13-28,67-79`; `scripts/lib/config.py:2558-2637,2685`; `scripts/lib/surface_view.py:317-353`; `scripts/lib/variables.py:682-708`; `scripts/admin-server.py:257-295,6554-6588,6589-6637,6647-6760,6964,7013-7081,7656-7707`; `scripts/lib/fleet_client.py:76-82,730-768`; `docs/ui/admin-ui.html:1802,2078-2176,6322-6335,7535-7856,8909-9130,9946-10032,13221-13273`; `docs/ui/fleet-ui.html:1211-1334`; `docs/api/admin-ui-reference.md:44-232`; `docs/api/fleet-api-reference.md:277-312,338-397`; `docs/howto/fleet-server.md:918-1027`; `agents/1-generic/orchestrator.md:41-52,77,138-216`; `rules/1-generic/spec-plan-workflow.md:25-52`; `rules/1-generic/a2a-delegation-gates.md:68-87`; `docs/adr/0010-model-range-tier-clamp.md:47-154`; `docs/adr/0011-merge-policy.md`; `docs/process-capability-gaps.md:112,130`; `tests/test_fleet_put_config.py:64`; Issues #783/#960/#1501.

## 8. Offene Fragen und Risiken

Alle O1–O16 bleiben **offen (PROPOSED)**; die Spec folgt dem Concept-Vorschlag als Default, **außer der markierten Abweichung zu O3** (Rev. 3/4: Default-Floor `nano` + fünf Schutz-Floors statt „mindestens `fast`", IC-3). Korrekturen aus Rev. 2–4 sind markiert.

| ID | Frage | Vorschlag/Default |
|---|---|---|
| O1 | Stufennamen/-anzahl (`C1–C4` vs. 3 Stufen/andere Labels) | 4 Stufen C1–C4 (D1) |
| O2 | Default-Tier-Map je Stufe und `prefer_free` C1/C2 | Listen `[nano,fast]` … `[powerful,max]`, Free C1/C2 (D2/D4) |
| O3 | Konkrete `min_tier`-Werte je Rolle | **Rev. 3/4 (Default-Tabelle Welle 1, umgesetzt):** `security-auditor`/`ai-security-guardian`/`se-architect`/`se-critic`/`code-reviewer`: `powerful`, **alle übrigen: `nano`**. **Markierte Abweichung zu Concept-O3** („mindestens `fast`"): `nano` hält Byte-Identität und erlaubt C1/C2-Downgrades (AC-27/AC-36). Jeder Default-Floor erfüllt `TIER_RANK[min_tier] <= TIER_RANK[roles.<role>.model]`. O3 bleibt offen für spätere Tabellenänderungen (weitere Schutz-Floors, `code-reviewer`→`balanced` nur als bewusstes Downgrade, Anhebung `fast`) |
| O4 | `min_tier`/`max_tier` Framework-Default oder Projekt-Config | Framework-Default in `role-defaults.yaml`, Projekt-Override ≥ Floor in `routing-overrides` (D3) |
| O5 | Modus-Default und `default_level` | `mode: off`, `default_level: C2` (D5) |
| O6 | Runtime-Gate/Spike (`VERIFIED-RUNTIME` welcher Provider/Probe) | eigener Runtime-Spike als Gate für Stufe 3; bis dahin advisory |
| O7 | Free-Tier-Begriff (a)/(b)/(c) | (a) OMR-Pool (D4) |
| O8 | Eskalation nach Fehlversuch: nächste C-Stufe oder `tier_override`/`principal-developer` | C-Stufe +1 (bis C4) oder `tier_override` ≥ Floor, max. 1/Task; `principal-developer` Last-Resort-Gate |
| O9 | Ersetzt C-Level Task-Size oder parallel? | parallel; Size → Prozess/Rolle, C-Level → Modell |
| O10 | Naming-Kollision „Complexity gate" (`orchestrator.md:77`) und `routing`/`routing-overrides`-Drift; `complexity` vs. `tier_complexity` | `complexity` belassen, „Complexity gate" → „Delegation-depth gate"; **Rev. 2:** neue Floor-Felder lesen nur `routing-overrides` (Legacy-`routing` ignoriert + WARN), verbleibende `size_class`-Drift in Welle 1 bereinigen |
| O11 | Admin-UI-Umfang (nur `/project/complexity` + Routing-Floors vs. auch `model_range`-Matrix + Role-defaults-Spalten) | alles drei; **Rev. 2:** `model_range`-API-/Guard-Pfad ist unbedingter Vertrag (IC-10/AC-34), nur die UI-Matrix-Ansicht bleibt O11-abhängig |
| O12 | Ort des Tier-Hinweises (`{model, tier}` im Complexity-Eintrag vs. Pool-`tier`-Feld vs. `model-tier-hints`) | `{model, tier}` im Complexity-Eintrag v1; Pool-`tier`-Feld nur später (Free-Pool v1 ohne Feld ⇒ Reverse-Lookup, unranked übersprungen) |
| O13 | Provider-Scoping der direkten Modelllisten | global v1, Provider-Filter bei Auflösung |
| O14 | Fleet: `routing-overrides` remote-schreibbar mit Floor-Schutz oder gesperrt | ja remote-schreibbar mit Guard; Rückfall Option B (nur `complexity` remote) |
| O15 | Fleet-UI/Status: generischer Editor + Fehleranzeige vs. Panel + neues Statusfeld | generischer Editor + Fehleranzeige (AC-22); Op-Helfer-Panel optional; kein Protokoll-/Statusfeld |
| O16 | Validierungsstrenge bei Modellen (unbekannt/unranked) | unbekannt = Load-ERROR (globales Provider-Universum); unranked = WARN + überspringen (mit `tier`-Hinweis nutzbar) |

### Risiken (aus Concept R1–R17, Rev. 2 ergänzt um Threat-Model-Verweis)

| ID | Risiko | Minderung | Restrisiko |
|---|---|---|---|
| R1 | Tier-Lücken pro Provider | Kandidatenliste, nächsthöherer Tier (nie tiefer als Floor), `model-tier.unmapped`/`complexity.no-candidate` | gering |
| R2 | Doppelte Zuständigkeit `model_range` vs. Complexity | Schichten (D6), `complexity.floor-range-conflict`, `ignore-tiers` inert | mittel |
| R3 | Gaming/Under-Klassifikation | deterministische Signale, Abwärts-Sperre (G-15), Escalate-only, Audit | mittel |
| R4 | Statisch vs. Runtime | ehrliche Doku/Templates, Stufe 3 nur nach Spike (O6) | hoch bis O6, danach gering |
| R5 | `size` vs. `complexity`-Trennschärfe | zweiachsige Tabelle, kein C-Level in Gates, O10 | mittel |
| R6 | Naming-Kollision `complexity`/`size_class`/`model_range.size` | O10, ein Begriff pro Achse | gering |
| R7 | Prod-Kosten-/Qualitätsrisiko | Floor/Cap, fail-safe C2/im Zweifel höher, Fallback, `allow-free-for-security` default false, Findings | mittel |
| R8 | Template-Pin-Churn/Golden-Rebaseline | Änderungen nur bei `mode: classify`; Default `off` byte-identisch; gezielte Rebaseline | gering (mit `off`) |
| R9 | Schema-Key-Drift `routing`/`routing-overrides` | neue Felder nur `routing-overrides`, Legacy-WARN + Test (AC-33); Drift Welle 1 (O10) | gering–mittel |
| R10 | Free-Modell ungültig/nicht verfügbar | 0-Preis-Prüfung, Rang-Check/`complexity.free-unavailable`, Fallback, nie unter Floor | gering |
| R11 | OMR-Freeze-Verletzung | Pools/Tokens unverändert, Drift-Guard-Test, ADR 0010 | gering |
| R12 | Admin-UI-/Server-Validierungsdrift | ein Validator (`collect_complexity_errors`), beide Pfade, `err.message`, Paritätstests | mittel (geschlossen mit Lücke) |
| R13 | Fleet-Sperr-/Allowlist-Fehler | additive Top-Level-Einträge, Sperrliste gewinnt, Guard prüft Floor gegen Framework, exakte-Set-Tests (`test_ac41_never_writable_is_exact_set:64`), Threat Model §2.14 | gering–mittel |
| R14 | Modell-Tier-Rang mehrdeutig | höchster Reverse-Treffer, unranked fail-closed + WARN, `tier`-Hinweis, Audit nennt Rangquelle | mittel |
| R15 | Direkte Modellnamen: Tippfehler/unbekannt/Free-Fehlklassifikation | Load-ERROR `complexity.model-unknown` (globales Universum), Free nur Pool+0-Preis, Security-Guard, Datalist, sichtbare Serverfehler | gering |
| R16 | Fleet-Remote ändert Sicherheits-Floors | Override nie unter Framework-Floor (Guard), Token/Nonce/`allow-remote-write`, Audit/Backup, Threat Model §2.14 | gering–mittel |
| R17 | UI-/Konfig-Komplexität, vergessene Help-IDs, verlorene nested `routing`-Keys | `a11yField`-Muster, Dry-run, Badges, Help-ID/RouteMap-Test, `updateRole` nested patch + Test, Roh-JSON-Fallback | gering |

## 9. Trace-Anker

`spec-id: SPEC-complexity-tier-routing`

- **Concept:** `CONCEPT-complexity-tier-routing` (`docs/concepts/2026-12-15-complexity-tier-routing-concept.md`, Rev. 2). Übernommen: Problem/Ist-Zustand, Ziel/Nicht-Ziele, C1–C4 + Signale + zweistufige Klassifikation, direkte Modelle/Rang/Precedence, Rollen-Floors/Overrides, Free-Konstruktion inkl. SubQ, Admin-UI, Fleet, Durchsetzungsstufen, D1–D9, O1–O16, R1–R17, Wellen A–F, Quellen.
- **Rev. 2:** alle 20 Review-Findings RVW-CTR-1…20 adressiert (Disposition Abschnitt 12); Verträge ohne Vorwegnahme von O1–O16 präzisiert (O3/O10/O11/O12/O15 nur als Default-Klärung, weiter offen).
- **Ergänzt:** IC-/AC-Nummerierung und Datei-Zuordnung (IC-1…IC-13, AC-1…AC-35), Anker-Abgleich am Arbeitsstand, Threat Model §2.14, ADR-Pflicht (ADR 0012), Disposition.
- **Nicht Teil:** Plan, Implementierung, Commit, `docs/INDEX.md`-Edit (beim Commit nachzuziehen); Runtime-Spike (O6, eigenes Vorhaben).
- **Gate:** Plan zu dieser Spec erst nach `Status: APPROVED`, ADR 0012 und Klärung der User-Entscheidungen O1–O16 (mindestens O1/O2/O5/O11/O12/O14/O16 vor den betroffenen Wellen).

## 10. Anhang A — Belegtabelle (in dieser Session gegen den Arbeitsstand 2026-12-15 gelesen)

| Anker | Geprüfter Inhalt |
|---|---|
| `scripts/lib/tier_mapping.py:24,30,35,48-63` | `_TIER_SEQUENCE`, `TIER_RANK`, `MODEL_RANGE_DEFAULT`, `clamp_tier_to_range` |
| `config/role-defaults.yaml:108,401,682,797,2075,2099` | sechs `model: nano`-Rollen (`intern-developer`, `test-executor`, `git`, `feedback`, `knowledge-indexer`, `knowledge-gardener`) |
| `config/role-defaults.yaml:1223` | `code-reviewer` `model: powerful` (nicht `balanced`) |
| `config/role-defaults.yaml:469,646,691,807,2698-2703` | `size_class`-Rollen, `tier-override-policy.security-critical-roles` |
| `scripts/lib/model_resolution.py:425-472` | `resolve_model` bestehende Signatur (Positional `role, project_config, agent_meta_root, provider, provider_config, log`) |
| `scripts/lib/model_resolution.py:495-514` | `_role_size_class` liest `routing` **vor** `routing-overrides` |
| `scripts/lib/model_resolution.py:535-545` | `_active_preset_data_for` (Projekt-Preset schattet global) |
| `scripts/lib/model_resolution.py:330-361` | `_collector_fallback` (kosten-sicherer Free/Preferred-Fallback ohne Rang-/Floor-Guard; Aufrufer `:778`, `:872`) |
| `scripts/lib/model_resolution.py:32-34,88-93,142-149,200-262,597-623,626` | Quellentokens, Scope-Defaults/Pools, `_collector_entries`/`resolve_model_collectors`/`_active_collector_models`, `_clamp_tier_by_model_range`, `_resolve_model_raw` |
| `scripts/lib/delegation_syntax.py:629,816-885,913` | `resolve_tier_override`, `_effective_model_pool` (Quellen-Präzedenz/Preset-Schatten/`ignore-tiers`), `resolve_model_override` |
| `scripts/lib/config.py:2558-2637,2685` | `_validate_model_range`, `_validate_model_routing` |
| `config/ai-providers.yaml:758-767` | `free-models`/`preferred-models` (ohne `Continue:`-Zeilen) |
| `config/pricing-overlay.yaml:86-161` | 0-Preis-Einträge `opencode-go/*` |
| `config/project-config.schema.json:583,3245-3293,3521-3580` | `model_range`, `routing-overrides`, Pool-Eintrags-Shape (kein `tier`-Feld) |
| `schemas/a2a-handoff.schema.json:90-110` | `tier_override`, `model_override` (dormant); kein `complexity` |
| `scripts/admin-server.py:257-295` | `PROJECT_WRITABLE_SECTIONS` (enthält `routing-overrides`, kein `complexity`/`model_range`) |
| `scripts/admin-server.py:6554-6588` | `_validate_project_document` (Guards; `_guard_routing_overrides_write` fehlt) |
| `scripts/admin-server.py:6589-6637` | `_write_project_section` (ruft `_guard_routing_overrides_write` `:6625`) |
| `scripts/admin-server.py:6647-6760,6964,7013-7081` | `_guard_merge_policy_write`, `_guard_routing_overrides_write`, `_guard_model_block_write`, `_guard_orchestrator_model_routing_write` |
| `scripts/admin-server.py:7656-7707` | `_fleet_put_config_handler` (`base_sha256`, `apply_config_ops`, `_validate_project_document`, Roundtrip-Guard) |
| `scripts/lib/fleet_client.py:76-82,733,737` | `REMOTE_WRITE_ALLOWLIST` (10 Keys), `REMOTE_NEVER_WRITABLE` (13 Keys), Pfadprüfung |
| `tests/test_fleet_put_config.py:64` | `test_ac41_never_writable_is_exact_set` |
| `agents/1-generic/orchestrator.md:186` | `model_range`-Hinweis §4a (Z. verschoben) |
| `docs/ui/admin-ui.html:1802,6322-6335` | Nav-Eintrag Routing, `saveProjectSection` |
| `docs/api/admin-ui-reference.md:44-232` | Help-ID-System (`<!-- help-id: project_instance-… -->`) |
| `docs/adr/0011-merge-policy.md` | letzte bestehende ADR-Nummer ⇒ nächste freie 0012 |

## 11. Rev. 2 — Änderungslog

- Header: `Rev. 2 (2026-12-15)`, Klassifikation XL, Review-Basis, ADR-Pflicht 0012.
- IC-1: Defaults/Teil-`levels` definiert (`COMPLEXITY_TIER_DEFAULT`-Fallback, explizit leere Stufe = `level-empty`); C1-Beispiel auf `{model: …, tier: fast}` umgestellt (SubQ nackt wäre unranked).
- IC-2: `model_tier_rank`-Signatur um `project_config`/`agent_meta_root`/`preset_data` erweitert; Quellen-Priorität; `ignore-tiers`-Abgrenzung.
- IC-3: Default-Floor = aktuelles Rollenmodell-Tier (sechs `nano`-Rollen bleiben `nano`); `code-reviewer`-Faktenkorrektur (`powerful`); Pflichtfehler `complexity.min-tier-missing`; Override-Grenzen präzisiert; Legacy-`routing` wird für neue Felder nicht gelesen + WARN.
- IC-4: `resolve_model`-Signatur rückwärtskompatibel; Ordering an Precedence-Tabelle angeglichen; Override-Clamp/Reject je Quelle aufgelöst; Free-Pool-Rang-Check; „unfloored" entfernt.
- IC-5: Fail-safe-Formel `max(proposal, default_level)` bzw. Reason-Regel; Schema nur Enum/Typ, Reason-Pflicht im Validator.
- IC-6: pure Signatur `collect_complexity_errors`; ID-Tabellen nach Besitzer/Severity getrennt; neue IDs `complexity.min-tier-missing`, `complexity.no-candidate`, `complexity.legacy-routing-ignored`; `complexity.security-free-blocked` entfernt (nur `model-routing.security-free-blocked`); Modell-Universum global definiert.
- IC-7: Rang-/Floor-Vertrag für Free-Pool-Kandidaten; SubQ-Beispiel korrigiert; Eligibility-Zeile „jede Rolle ist gefloored".
- IC-9/IC-10: `model_range`-Whitelist + `_guard_model_range_write` + eigener AC; Testdateien konkret benannt; gemergtes Gesamtdokument als Validierungsinput.
- IC-11: Fleet-AC ohne optionales Panel; Testname korrigiert; Allowlist-/Guard-Vertrag unverändert.
- IC-13: ADR 0012 + konkrete Testdateiliste.
- Neu §2.14 Threat Model; §3 Datenfluss Schritt 5 an Precedence angeglichen; AC-10/11/15/16/18/22/25/26 präzisiert; AC-27…AC-35 neu.
- Anhang A/O3/R9/R13: `ai-providers.yaml:758-767`, `test_ac41_never_writable_is_exact_set`, `code-reviewer: powerful`, `surface_view.py:317-353`.

## 12. Finding-Disposition (RVW-CTR-1…20 und Re-Review RVW-CTR-21…27)

| Finding | Schwere | Änderung |
|---|---|---|
| RVW-CTR-1 | major | IC-3 (Rev. 4 präzisiert): Welle-1-Default-Tabelle = fünf Schutz-Floors `powerful` (`security-auditor`/`ai-security-guardian`/`se-architect`/`se-critic`/`code-reviewer`), sonst `nano` (sechs `nano`-Rollen bleiben `nano`); AC-1 nennt die Rollen, AC-3 präzisiert, AC-27 neu. |
| RVW-CTR-2 | major | IC-2 `model_tier_rank(..., *, project_config, agent_meta_root, preset_data, hint)` mit Quellen-Priorität/Preset-Schatten/`ignore-tiers`-Abgrenzung; AC-7 verweist darauf. |
| RVW-CTR-3 | major | IC-4/IC-7: Floor gilt für jede Rolle (kein „unfloored"); Free-Pool-Kandidaten nur per Reverse-Lookup gerangt, unranked/außerhalb übersprungen; C1-Beispiel mit `tier`-Hinweis; AC-7/AC-10/AC-35. |
| RVW-CTR-4 | major | IC-4 Ordering + §3 Schritt 5 an Precedence-Tabelle angeglichen (1→2→3→4→5a→5b→6); AC-28 neu. |
| RVW-CTR-5 | major | IC-4 Precedence-Tabelle/Ordering: `tier-overrides` load-validiert + Laufzeit-Reject, `payload.tier_override` Reject, `payload.model_override` Rang-Check mit Reject; `complexity.override-above-cap`/`-below-floor` Besitzer definiert; AC-29 neu, AC-12/AC-4 ergänzt. |
| RVW-CTR-6 | major | IC-3 Welle-1-Entscheidung: neue Floor-Felder nur aus `routing-overrides`; Legacy-`routing` ignoriert + `complexity.legacy-routing-ignored`; AC-33 neu; O10 angepasst. |
| RVW-CTR-7 | major | IC-6 ID-Tabellen mit Besitzer/Severity; neue IDs `complexity.min-tier-missing`, `complexity.no-candidate`, `complexity.legacy-routing-ignored`; `complexity.security-free-blocked` entfernt; Resolution-/Audit-IDs getrennt; AC-29/AC-30/AC-31 neu, AC-10 vereinheitlicht. |
| RVW-CTR-8 | major | IC-9/IC-10/IC-11/IC-13 konkrete Testdateien; AC-15/16/18/22/25 an statische/Endpoint-Tests gebunden; AC-11 Schema-vs-Validator getrennt; AC-22 ohne optionales Panel. |
| RVW-CTR-9 | major | IC-10 `model_range` in `PROJECT_WRITABLE_SECTIONS` + `_guard_model_range_write` in beiden Pfaden + `collect_model_range_errors`; IC-9-Matrix O11-abhängig mit festem API-/Guard-Vertrag; AC-34 neu. |
| RVW-CTR-10 | major | IC-4 `resolve_model`-Signatur erhält `(role, project_config, agent_meta_root, provider=, provider_config=, log=)`, neue Parameter keyword-only `task_context`, `role_defs`; Rückwärtskompatibilität zugesagt. |
| RVW-CTR-11 | minor | Faktenkorrektur `code-reviewer: powerful` (`role-defaults.yaml:1223`) in §1.1/IC-3/O3/Anhang A; `balanced`-Floor als bewusstes Downgrade markiert. |
| RVW-CTR-12 | minor | IC-5 Fail-safe: `effective_level = max(proposal, default_level)` bei fehlendem/ungültigem Payload; Reason-Regel; AC-11 mit C4-Vorschlag/fehlendem Feld. |
| RVW-CTR-13 | minor | IC-6 Modell-Universum = alle Registry-Provider + Projekt-Overrides (unabhängig aktive Auswahl); `foreign-provider` = global bekannt, für P nicht auflösbar; AC-8 beidseitig. |
| RVW-CTR-14 | minor | IC-6 pure `collect_complexity_errors(config, provider_config, role_defs, *, project_config, agent_meta_root) -> list[tuple[code, field, message]]`; Sync `sys.exit(1)`, Admin/Fleet `ValueError`; gemergtes Gesamtdokument als Input (IC-10). (Signatur in Rev. 3 gem. RVW-CTR-23 korrigiert.) |
| RVW-CTR-15 | minor | IC-1 Defaults/Teil-`levels`: fehlende Stufe → `COMPLEXITY_TIER_DEFAULT` + `prefer_free`-Default; explizit leer → `level-empty`; `default_level`-Default C2; AC-32 neu. |
| RVW-CTR-16 | minor | Header Klassifikation **XL**; ADR-Pflicht D1–D9 mit nächster freier Nummer 0012; Welle 0/AP A0, IC-13, AC-26. |
| RVW-CTR-17 | minor | Neues §2.14 Threat Model (Trust Boundary Write-Token/Operator, Allowlist-Präfix, Legacy-`routing`-Bypass, beide Schreibpfade, Negativtests); R13/R16 verweisen darauf. |
| RVW-CTR-18 | minor | `config/ai-providers.yaml:758-767` korrigiert; Testname `test_ac41_never_writable_is_exact_set` korrigiert; Anhang A als Referenz. |
| RVW-CTR-19 | info | Anker nachgelesen/bestätigt; Anhang A ergänzt (`resolve_model`, `_role_size_class`, `_active_preset_data_for`, `_effective_model_pool`, `test_admin_ui_*`-Muster). |
| RVW-CTR-20 | info | Template/Spec-ID/Status/O1–O16 unverändert beibehalten; `docs/INDEX.md` weiterhin nicht in diesem Lauf editiert. |
| RVW-CTR-21 | major | IC-3 Default-Floor = `nano` für nicht explizit geschützte Rollen, explizite Schutz-Floors nur mit `TIER_RANK[min_tier] <= TIER_RANK[model]`; Ungleichungs-Wording in IC-3/AC-3/AC-27 korrigiert; Downgrade möglich, AC-1 um `developer` ergänzt; AC-36 neu; O3 aktualisiert. |
| RVW-CTR-22 | major | IC-4 `_collector_fallback` erhält Floor-/Rang-Guard (`min_tier`/`max_tier`/`agent_meta_root`/`role_defs`), überspringt uneligible Einträge, `""` + `complexity.free-unavailable`; Byte-Ausnahme nur bei Default-Floor `nano` + ungesetztem Cap; IC-7/§3 Präzedenzzeile/AC-13/AC-37 neu. |
| RVW-CTR-23 | minor | IC-6 Signatur korrigiert: `agent_meta_root: Path | None`, Docstring `role_defs`, `project_config` default = `config`; Disposition RVW-CTR-14 nachgezogen. |
| RVW-CTR-24 | minor | IC-2 Rangregel eindeutig: Hint kurzschließt, sonst tragen alle anwendbaren Quellen bei, Maximum gewinnt; Projekt-Override-Senkung wirkungslos, Anhebung gewinnt; AC-7/AC-38-Fixture. |
| RVW-CTR-25 | minor | IC-10 Superadmin-Role-defaults-Schreibpfad validiert mit denselben Regeln (HTTP 400, Datei unverändert); AC-30 auf Sync-Validator + Superadmin-Guard verengt, Fleet/Projekt-Admin explizit ausgeschlossen. |
| RVW-CTR-26 | minor | Load-Validator-Tabelle nur Config-Overrides (`routing-overrides`, `tier-overrides`); Resolution/Audit-Tabelle um Dispatch-Rejects für `payload.tier_override`/`payload.model_override` mit Besitzer/Emissionseingang ergänzt; AC-29 angepasst. |
| RVW-CTR-27 | minor | IC-11 `model_range`-Allowlist O11-abhängig, Guard aber unbedingt in `_validate_project_document`; AC-34 präzisiert (Fleet-Test bedingt bzw. Guard direkt/Voll-Dokument); §3 Schritt 3 konkretisiert. |

## 13. Rev. 3 — Änderungslog (RVW-CTR-21…27)

- Header auf `Rev. 3 (2026-12-15)` und Review-Basis um Re-Review ergänzt.
- IC-2: Rang-Quellenregel eindeutig (Hint > alle Quellen, Maximum gewinnt), `model_tier_rank`-Docstring angepasst.
- IC-3/AC-1/AC-3/AC-27/O3: Default-Floor `nano` + explizite Schutz-Floors ≤ Rollenmodell; Byte-Identität und C1-Downgrade konsistent (AC-36 neu).
- IC-4/IC-7: `_collector_fallback`-Signatur + Floor-/Rang-Guard (RVW-CTR-22), AC-37 neu; `_collector_fallback:330-361` in Anhang A.
- IC-6: `collect_complexity_errors`-Signatur korrigiert (`agent_meta_root`, `role_defs`); Load-/Dispatch-ID-Besitz getrennt (Payload-Rejects in Resolution/Audit-Tabelle).
- IC-10/IC-11/AC-30/AC-34: Superadmin-Role-defaults-Guard; `model_range`-Fleet-Pfad konsistent (Allowlist O11-abhängig, Guard unbedingt).
- AC-36/AC-37/AC-38 neu; Disposition RVW-CTR-21…27 ergänzt.

## 14. Rev. 4 — Änderungslog (RVW-CTR-28…30, APPROVE-Re-Review)

- Header `Rev. 4 (2026-12-15)`; Status `PROPOSED` unverändert.
- RVW-CTR-28: IC-3 + O3 legen die Welle-1-Default-Tabelle eindeutig fest (fünf Schutz-Floors `powerful`, sonst `nano`) als Implementierungsgrundlage, nicht als Option; Abweichung zu Concept-O3 („mindestens `fast`") explizit markiert; §8-Einleitung nennt die markierte Ausnahme; AC-3/AC-36 testen die dokumentierte Tabelle.
- RVW-CTR-29: Welle 1 AP A und Disposition RVW-CTR-1 auf `nano` + Schutz-Floors aktualisiert.
- RVW-CTR-30: IC-10 Superadmin-Guard prüft nur Strukturregeln (`min_tier` Pflicht, `tier-unknown`, `min_tier <= max_tier`); Ungleichung Default-Floor ≤ Modell gilt nur für Framework-Default-Tabelle/Sync-Validator; expliziter O3-Opt-in-Floor über aktuellem Modell bleibt zulässig (IC-3/AC-3).
