# ADR 0010: `model_range` als Tier-Klemme — Projekt-Policy, Empfehlungstabelle, Klemmsemantik (P1–P5)

- Status: Accepted
- Datum: 2026-12-14
- Bezug: #960, Spec `docs/specs/2026-11-11-model-range-960-spec.md` (`spec-id: SPEC-model-range-960`, APPROVED 2026-11-22), Plan `docs/plans/2026-12-14-model-range-960-plan.md` (APPROVED 2026-12-14, Plan-Entscheidungen P1–P5, Slices S1–S3), OMR-Freeze `docs/plans/2026-12-08-orchestrator-model-routing-plan.md:25`, Vorgänger-Nummer `docs/adr/0009-domain-subfolders.md`

## Kontext

Rollen-Templates erhalten beim Sync ein statisches `model:`-Feld, aufgelöst aus Rollen-Default,
SE-Focus, Tier-Preset und Overrides (`scripts/lib/model_resolution.py::_resolve_model_raw`). Die
Taskgröße einer Rolle (`size_class` `S|M|L|XL`, heute als Projekt-Override unter
`routing.roles.<role>.size_class` im Schema und in `config/role-defaults.yaml` → `roles.<role>.routing.size_class`
für 4 Rollen) beeinflusst den Tier bisher nicht: eine `S`-Aufgabe kann auf `powerful` laufen, eine
`XL`-Aufgabe auf `balanced`.

#960 führt ein **optionales** `model_range` ein, das jeder Taskgröße einen zulässigen Tier-Bereich
`{min, max}` zuordnet und den aufgelösten Tier in diesen Bereich **klemmt** — provider-agnostisch, ohne
neues Modul, ohne neue Persistenz und ohne Verhaltensänderung für Projekte, die den Schlüssel nicht
setzen (AC-1). Das Vokabular existiert bereits in `scripts/lib/tier_mapping.py` (Leiter
`_TIER_SEQUENCE` / `_KNOWN_TIERS`), die Auflösung in `scripts/lib/model_resolution.py`, der harte
Fehlerkanal in `scripts/lib/config.py`.

Die Spec hat die offenen Fragen OQ-1…OQ-4 an den Folgeplan delegiert und die Auswahlregel innerhalb der
Klammer offengelassen; der Plan entscheidet sie als **P1–P5** (`docs/plans/2026-12-14-model-range-960-plan.md:67-130`).
Dieses ADR hält die Entscheidungen, ihre Alternativen und ihre Grenzen fest.

## Entscheidung

1. **P1 — Ablageort: top-level `model_range` in `.meta-config/project.yaml`, kein Rollen-Default.**
   Der Block lebt in der Projekt-Config und als Property in `config/project-config.schema.json`;
   `config/role-defaults.yaml` erhält **keine aktiven Einträge**, nur einen Doku-Kommentar
   („`model_range` ist Projekt-Policy, kein Rollen-Default"). Der Schlüsselname ist Spec-verbatim
   `model_range` (nicht kebab-case `model-range`).
   **Begründung:** AC-1 verlangt Byte-Identität für Projekte *ohne* den Schlüssel — ein Framework-Default
   würde jedes Projekt ohne Opt-in klemmen; die Klammer ist eine Taskgrößen-Policy des **Projekts**,
   keine Eigenschaft einer Rolle; ein Rollen-Default wären 98 Rollen × 4 Größen = 392 Einträge ohne
   Mehrwert gegenüber einer Tabelle (Zählung gemessen laut Plan gegen `1998619e`); `size_class` liegt
   bereits als Projekt-Override unter `routing.roles.<role>` (`config/project-config.schema.json:3155`),
   `model_range` tritt daneben, nicht darunter. `model_range` verbatim hält Spec↔Implementierung
   grep-bar identisch.
   **Konsequenz:** ohne Schlüssel bleibt Rendering, Auflösung und Validierung byte-identisch; eine
   Umbenennung auf `model-range` wäre ein Spec-Amendment mit Rename in vier Dateien (Schema, Validator,
   Resolver, Test), kein stilles Nachziehen.
   **Alternative:** Framework-Default in `role-defaults.yaml` (verworfen, s. Alternativen a) und
   kebab-case `model-range` (verworfen, s. Alternativen f).

2. **P2 — Empfehlungstabelle `S[nano,balanced] · M[fast,powerful] · L[balanced,max] · XL[powerful,max]`;
   Developer-Rollen sind Fixpunkte.**
   Die Tabelle liegt als `MODEL_RANGE_DEFAULT` in `scripts/lib/tier_mapping.py` (einzige Quelle für
   §4-Text, ADR und Tests) und ist die Empfehlung, nicht der erzwungene Wert — Projekte dürfen jede
   Größe überschreiben.

   | Größe | `min` | `max` | Fixpunkt (gemessen laut Plan, `role-defaults.yaml`) |
   |---|---|---|---|
   | `S` | `nano` | `balanced` | `junior-developer` = `fast` ∈ [nano, balanced] |
   | `M` | `fast` | `powerful` | `developer` = `balanced` ∈ [fast, powerful] |
   | `L` | `balanced` | `max` | `senior-developer` = `powerful` ∈ [balanced, max] |
   | `XL` | `powerful` | `max` | `principal-developer` = `max` ∈ [powerful, max] |

   **Begründung:** die Tabelle ist monoton in `min` (`nano < fast < balanced < powerful`) und in `max`
   (`balanced < powerful < max = max`) — AC-3 gilt damit für den Default; jede Developer-Rolle ist
   Fixpunkt ihrer eigenen Größe, also no-op bei korrekt gerouteter Arbeit.
   **Konsequenz:** die Fixpunkt-Eigenschaft ist maschinell geprüft (S1-T1/S2-T1); eine andere
   Kalibrierung ist eine bewusste Tabellenänderung, keine Code-Änderung.
   **Alternative:** eine nicht kalibrierte Tabelle ohne Fixpunkt-Eigenschaft wäre nicht selbst-erklärend
   und würde korrekt geroutete Developer-Arbeit verschieben (verworfen).

3. **P3 — `ultra` ist zulässig, aber nicht empfohlen; Grenzen werden gegen das aktive Preset nach innen
   normalisiert; leere Klammer klemmt nicht und meldet `model-range.preset-gap` (WARNING).**
   `ultra` steht in `_KNOWN_TIERS` (`tier_mapping.py:23`) und bleibt als `min`/`max` schema- und
   validierungsfähig, kommt in `MODEL_RANGE_DEFAULT` aber nicht vor, weil es nur im Preset `Normal`
   existiert (`config/tier-presets.yaml`: `ultra` nur `:51,59,67`; die übrigen Presets führen
   `nano…max`). Vor dem Klemmen wird jede Grenze gegen das aktive Preset normalisiert: fehlt `min`,
   wandert sie nach **oben** auf den nächsten vorhandenen Tier, fehlt `max`, nach **unten**; bleibt die
   Klammer leer, wird **nicht** geklemmt und `model-range.preset-gap` (WARNING) gemeldet.
   **Begründung:** so ist AC-5 („gewählter Tier existiert im aktiven Preset") garantiert, ohne einen
   harten Abbruch (Spec IC-6) und ohne `ultra` aus dem Vokabular zu entfernen. Die Normalisierung ist
   eine reine Funktion `normalize_bracket_to_preset` in `tier_mapping.py`.
   **Konsequenz:** eine Klammer mit `ultra` unter `Cheap` klemmt auf `max` statt auf einen
   unauflösbaren Tier; eine vollständig preset-fremde Klammer ist ein sichtbarer WARNING-Befund, nie
   ein stiller `""`-Fall. Die Empfehlungstabelle enthält kein `ultra` (Test in S1-T1).
   **Alternative:** `ultra` verbieten oder eine Klammer mit preset-fremder Grenze hart abbrechen —
   beides schränkt legitime Projekt-Policies ein bzw. erzeugt einen Abbruch für eine auflösbare
   Konfiguration (verworfen).

4. **P4 — Autoritativer Python-Validator `_validate_model_range`, Schema trägt nur die Shape.**
   `_validate_model_range(config, config_path)` in `scripts/lib/config.py` (stdlib-only, hart: `ERROR:
   <path>: <code>: <message>` auf stderr und `SystemExit(1)`), eingehängt in `_validate_config` neben
   `_validate_model_inheritance`. Fünf Fehlercodes:
   `model-range.invalid` (Block/Eintrag kein Mapping),
   `model-range.size-unknown` (Schlüssel ∉ `S,M,L,XL`),
   `model-range.tier-unknown` (Grenze ∉ `_KNOWN_TIERS`),
   `model-range.min-above-max` (mit Größenangabe; `min == max` ist gültig),
   `model-range.non-monotone` (mit verletztem Größenpaar).
   Das Schema (`config/project-config.schema.json`, Property `model_range`) trägt dieselbe Shape
   (`additionalProperties: false`, `required: [min, max]`, Tier-Enum = `_KNOWN_TIERS`, Größen-Enum
   `S/M/L/XL`).
   **Begründung:** `jsonschema` ist optional (`config.py:139`) und die Schema-Prüfung ist ausdrücklich
   **warning-only** — AC-2 („wird abgelehnt") wäre in Installationen ohne `jsonschema` sonst unerfüllbar;
   `if/then`-Schema-Regeln wären ebenfalls nur eine optional geprüfte zweite Wahrheit.
   **Konsequenz:** die Schema-Property trägt die Shape und verhindert ein `config-unknown-keys`-Finding;
   ein Divergenz-Guard-Test vergleicht das Schema-Tier-Enum mit `sorted(_KNOWN_TIERS)` (Drift-Guard 1
   von 2). Der Validator ist die einzige Stelle mit Hart-Fehlern.
   **Alternative:** Schema-Enum/`if/then` als einzige Validierung (verworfen, s. Alternativen b).

5. **P5 — Klemme (Clamp) statt Neu-Wahl; `size_class` wird intern gelesen, keine Signaturänderung.**
   `rank_eff = min(max(rank(base_tier), rank(min_norm)), rank(max_norm))` über `tier_rank`/
   `clamp_tier_to_range` aus `tier_mapping.py`; `min == max` wirkt als Pin. `size_class` wird aus der
   Projekt-Config (`routing.roles.<role>.size_class`, Schema-Lage `routing-overrides.roles.<role>.size_class`)
   bzw. dem Rollen-Default (`role-defaults.yaml` → `roles.<role>.routing.size_class`) gelesen, nicht
   durchgereicht. `resolve_model` und `_resolve_model_raw` behalten ihre Parameter — **0 Caller-Änderungen**
   (39 `resolve_model(`-Fundstellen laut Plan-Messung bleiben unverändert).
   Nicht geklemmt wird, wenn: `model_range` fehlt · `size_class` fehlt · `ignore-tiers: true` aktiv ist
   · `model-override-all`, `model-inherit-main-chat`, `model-overrides` oder `tier-overrides` greifen
   (Vorrangordnung unverändert) · `base_tier` kein Tier ist (konkrete Modell-ID, Pass-through).
   **Begründung:** Klemmen ist idempotent, deterministisch und kann einen Tier weder erfinden noch
   unter `min`/über `max` schieben; eine „Neu-Wahl" bräuchte eine Heuristik, die die Spec nicht hergibt;
   die Signatur-Invariante hält die 39 Aufrufstellen und `tests/test_provider_agnostic_dispatch.py:322`
   grün. Der statische Sync kennt keine Taskgröße — die Laufzeit-Policy ist der §4-Absatz des
   Orchestrators (S3-T1).
   **Konsequenz:** die Klemme sitzt **nach** dem `tier-overrides`-Block und **vor** Preset/SE-Focus in
   `_resolve_model_raw`; `ignore-tiers` gewinnt und schaltet sie ab (siehe Abgrenzung zu OMR). Ein
   Test in S2-T1 belegt die Vorrangmatrix mit fünf Fällen inklusive Override **außerhalb** der Klammer.
   **Alternative:** Neu-Wahl des Tiers statt Klemme (verworfen, s. Alternativen c).

## Abgrenzung zu OMR (#1501) — `model_range` ist kein OMR-Superset

OMR ist **fertig** (`docs/plans/2026-12-08-orchestrator-model-routing-plan.md:3` — `complete
(2026-12-11)`) und friert die `tier_override`-Semantik **bewusst** ein (`:25`: keine Änderung an
`_TIER_SEQUENCE`, `_KNOWN_TIERS`, `model-tiers`, `model-aliases` oder der `tier_override`-Semantik).
OMR regelt Modell-**Pools**, den Orchestrator-Pin und `ignore-*`-Schalter (`orchestrator.md` §4a,
`resolve_routing_scope`, `resolve_model_collectors`).

`model_range` regelt **einen** anderen Punkt: den **statisch emittierten** Rollen-Tier
(`model:`-Feld in `.claude/agents/<role>.md`) wird in einen Bereich geklemmt, den die *Taskgröße* setzt.
Wirkungsorte sind disjunkt:

| | OMR (#1501) | `model_range` (#960) |
|---|---|---|
| Zeitpunkt | Laufzeit (Dispatch) | Sync-Zeit (statischer Render) + §4-Policy |
| Objekt | Modell-**Pool**/Pin des Orchestrators | Tier eines Rollen-`model:`-Feldes |
| Config | `orchestrator.*`, `model-routing`, `model-collector`, `ignore-*` | `model_range` (top-level) |
| Code | `variables.py`, `model_resolution.py:257-415`, `config.py:_validate_model_routing` | `tier_mapping.py`, `model_resolution.py:468-660`, `config.py:_validate_model_range` |
| Abschaltung | `ignore-tiers`/`ignore-free`/`ignore-preferred` | Schlüssel fehlt |

**Einziger Berührungspunkt:** die neuen `model-range.*`-Findings werden in
`scripts/lib/consistency/model_routing.py` emittiert (kein neues Modul, keine Änderung an
`consistency-check.py`). Sie liegen damit in derselben Finding-Familie, **ohne** einen OMR-Code zu
ändern, zu verschieben oder zu verschärfen; `model-routing.*`/`model-collector.*`/`orchestrator-model.*`
bleiben byte-gleich in ihrer Semantik. **Bewusste Regel:** ist `ignore-tiers: true` gesetzt (OMR-Schalter
für „keine Tier-Auflösung"), hat `model_range` **keine** Wirkung — der Tier-Pfad ist dort abgeschaltet,
und `model_range` darf ihn nicht reaktivieren. Kein Task dieses Changes fasst §4a,
`_validate_model_routing`, `resolve_routing_scope`, `resolve_model_collectors` oder
`ORCH_MODEL_POOL_BLOCK` an.

## Blast Radius

Zählung gemessen laut Plan (`docs/plans/2026-12-14-model-range-960-plan.md:185-229`, Basis `1998619e`):

| Größe | Wert |
|---|---|
| handgeschriebene Dateien | 14 (5 neu: 4 Tests + dieses ADR · 9 geändert · 0 verschoben) |
| generiertes Artefakt | 1 (`.meta-config/generated-file-hashes.json`, Re-Pin in S3-T1 ausschließlich via `scripts/rebaseline.py --reason "…"`) |
| Caller-Änderungen | **0** (39 `resolve_model(`-Fundstellen unverändert, P5) |
| neue Module | **0** (Vokabular in `tier_mapping.py`, Auflösung in `model_resolution.py`, Validator in `config.py`, Findings in `model_routing.py`) |
| OMR-Eingriff | **keiner** (§4a-Pools, `_validate_model_routing`, `ORCH_MODEL_POOL_BLOCK` unberührt) |
| #960-Status | bleibt **offen** (kein Closing-Keyword, Spec `:36`) |

## Konsequenzen

- **Leichter:** eine Projekt-Policy ist eine `model_range`-Tabelle in `.meta-config/project.yaml`;
  `min == max` erlaubt Pinning; der Bestand ohne Schlüssel bleibt byte-identisch (AC-1).
- **Schwerer / neu zu pflegen:**
  - **5 Fehlercodes** im Validator: `model-range.invalid`, `model-range.size-unknown`,
    `model-range.tier-unknown`, `model-range.min-above-max`, `model-range.non-monotone`.
  - **3 Finding-IDs** in `scripts/lib/consistency/model_routing.py`: `model-range.preset-gap`
    (WARNING), `model-range.inert` (WARNING), `model-range.summary` (INFO) — Severity nie ERROR.
  - **2 Divergenz-Guards**: (1) Schema-Tier-Enum ↔ `_KNOWN_TIERS` in `tier_mapping.py`;
    (2) `provider_transform._KNOWN_TIER_TOKENS` ↔ `tier_mapping._KNOWN_TIERS` (das Duplikat
    `provider_transform.py:85` bleibt bestehen; Konsolidierung ist Nicht-Ziel und eigenes Issue).
  - **`tier_override` bleibt dormant** (`delegation_syntax.py:629,644-668`, Policy
    `role-defaults.yaml:2690-2695`, „dormant by design", OMR-Freeze `:25`). Die Klammer ist zur Laufzeit
    **prompt-durchgesetzt** (§4-Absatz, Audit-Pflicht), nicht code-erzwungen — ein Override außerhalb
    der Klammer bliebe möglich. **AC-4 stützt sich damit auf einen nur prompt durchgesetzten Mechanismus**;
    diese Grenze steht ausdrücklich im Risiko-Register (R4) und wird von diesem Change nicht durch
    Wecken der Guardrail-Logik geschlossen.
- **Nicht enthalten:** keine Per-Rollen-Klammen, keine Klammer-Einträge in `role-defaults.yaml`, keine
  neue Tier-Stufe, keine Änderung an `_TIER_SEQUENCE`/`_KNOWN_TIERS`, `tier-presets.yaml`,
  `ai-providers.yaml` oder Provider-Namenslisten, kein LLM-/Estimator-Aufruf zur Laufzeit, keine
  OMR-Änderung.
- **Kein stiller Fehler:** Validator bricht mit `ERROR` + Exit 1 ab; Preset-Lücken und inerte Policies
  sind sichtbare WARNINGs; `sync.py --check` bleibt ohne `model_range` bei 0 Aktionen.

## Alternativen

Verworfen, jeweils mit Grund:

1. **(a) Framework-Default in `role-defaults.yaml`** — würde jedes Projekt ohne Opt-in klemmen und AC-1
   (Byte-Identität) brechen; zusätzlich 98 Rollen × 4 Größen = 392 Einträge ohne Mehrwert gegenüber
   einer Tabelle (P1).
2. **(b) Schema-Enum/`if/then` als einzige Validierung** — `jsonschema` ist optional und die
   Schema-Prüfung ist warning-only; AC-2 („wird abgelehnt") wäre in Installationen ohne `jsonschema`
   unerfüllbar, und `min <= max`/Monotonie wären nur eine zweite, nicht erzwungene Wahrheit (P4).
3. **(c) Neu-Wahl des Tiers statt Klemme** — bräuchte eine Heuristik zur Auswahl innerhalb der Klammer,
   die die Spec nicht hergibt; nicht idempotent belegbar, kein Fixpunkt-Garant, und eine
   Parameter-Erweiterung würde die 39 `resolve_model(`-Aufrufstellen berühren (P5).
4. **(d) OMR-Pool als Träger der Per-Rollen-Klammer** — OMR regelt Laufzeit-Pools/Pin; `tier_override`
   und die Pool-Mechanik sind per OMR-Freeze eingefroren (`docs/plans/2026-12-08-orchestrator-model-routing-plan.md:25`),
   und der statische Sync kennt keine Taskgröße. Ein Pool trägt keine Rollen-Tier-Klemme, und ein
   Eingriff wäre ein Bruch der disjunkten Wirkungsorte (Abgrenzung zu OMR).
5. **(e) Kein ADR** — die fünf Plan-Entscheidungen mit ihren Alternativen und die OMR-Abgrenzung wären
   dann nur im Plan auffindbar; AC-7/Plan S3-T2 verlangt ein dauerhaft referenzierbares ADR, auf das
   §4-Text und Tests verweisen können.
6. **(f) kebab-case-Schlüssel `model-range`** — konsistent zur Nachbarschaft (`tier-preset`,
   `tier-overrides`, `model-override-all`), aber Spec-verbatim ist `model_range`; ein Rename würde die
   grep-bare Spec↔Implementierung-Identität verlieren und vier Dateien plus Tests ändern (P1,
   Spec-Amendment nötig).

## Risiken

| ID | Risiko | Minderung | Restrisiko |
|---|---|---|---|
| R1 | Klemme rutscht über `tier-overrides`/`model-overrides` und bricht den Vorrang (AC-4) | Einfügepunkt **nach** dem `tier-overrides`-Block und **vor** `base_tier`; Guard auf `explicit_override` und Rolle nicht in `tier-overrides`; Vorrangmatrix mit 5 Fällen in S2-T1 | gering (Test belegt Reihenfolge) |
| R2 | Versehentlich aktiver Framework-Default bricht Byte-Identität ohne `model_range` (AC-1) | P1: nur Kommentar in `role-defaults.yaml`, kein aktiver Schlüssel; AC-1-Tests in S1-T2/S2-T1/S3-T1; `sync.py --check` = 0 Aktionen als Scheiben-Gate | gering |
| R3 | Doppeltes Tier-Vokabular: `provider_transform.py:85` (`_KNOWN_TIER_TOKENS`) driftet von `_KNOWN_TIERS` (`tier_mapping.py:23`) | Drift-Guard-Test `provider_transform._KNOWN_TIER_TOKENS == tier_mapping._KNOWN_TIERS` macht jede Divergenz rot; Konsolidierung als eigenes Issue (Nicht-Ziel) | gering (Drift wird laut) |
| R4 | **Dormantes `tier_override`:** Klemme ist zur Laufzeit nur prompt-durchgesetzt, nicht code-erzwungen; AC-4 stützt sich auf einen prompt-durchgesetzten Mechanismus, ein Override außerhalb der Klammer bliebe möglich | §4-Absatz verlangt Audit-Eintrag je Override (`tier_override=<tier> (applied\|rejected: <reason>)`); Guardrail-Logik bleibt unverändert (OMR-Freeze `:25`, „dormant by design"); ADR benennt die Grenze | **mittel** (bewusst akzeptiert) |
| R5 | Preset-Grenzen/`ultra`: `ultra` existiert nur im Preset `Normal`, eine Klammer mit `ultra` unter `Cheap` hätte keinen auflösbaren Tier | Normalisierung nach innen (P3), leere Klammer → kein Klemmen + `model-range.preset-gap` (WARNING), Empfehlungstabelle ohne `ultra` (Test) | gering |
| R6 | Hash-/AC01-Churn durch den §4-Absatz in `orchestrator.md` | eigener Re-Pin-Schritt mit `--reason` (S3-T1), Diff-Gate nur auf `.meta-config/generated-file-hashes.json` und ggf. `tests/fixtures/ac01-baseline/hashes.json`; danach `--check` = 0 Aktionen | gering |
| R7 | Schema und Python-Validator divergieren | Validator ist autoritativ (P4); Schema-Enum ↔ `_KNOWN_TIERS`-Test (Drift-Guard 1) | gering |
| R8 | Unbekannter Top-Level-Key `model_range` erzeugt `config-unknown-keys` | Schema-Property in S1-T2 vor dem ersten `--validate`-Lauf; eigener Schritt im Task | gering |
| R9 | Signaturänderung an `resolve_model`/`_resolve_model_raw` würde 39 Aufrufstellen und sechs Testmodule berühren | P5 verbietet die Parameter-Erweiterung; `size_class` wird intern gelesen; `tests/test_provider_agnostic_dispatch.py:322` bleibt unverändert grün | gering |
