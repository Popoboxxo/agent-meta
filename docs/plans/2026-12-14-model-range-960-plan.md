# model_range — Tier-Range-Routing nach Taskgröße (#960) Implementation Plan

> Status: APPROVED (2026-12-14) — Freigabe durch den User erteilt.
> Rev. 3 (2026-12-14): User-Entscheidung Option A zu AC-1 eingearbeitet (Spec-AC-1 präzisiert); S3-T1-Anmerkung ergänzt.
> Anker-Hinweis (Rev. 3): Der Rev.-3-Vermerk der Spec ist eine **neue Kopfzeile** (`docs/specs/2026-11-11-model-range-960-spec.md:18`).
> Die **vor Rev. 3** gemessenen „Spec :NN“-Referenzen in diesem Plan sind seither um **+1** verschoben
> (AC-1 z. B. `:98` → `:99`, AC-2…AC-6 `:99-103` → `:100-104`); neu geschriebene Referenzen nutzen bereits die aktuelle Zahl.
> Rev. 2 (2026-12-14): Plan-Freigabe erteilt; Gate 1 erfüllt.
> Rev. 1 (2026-12-14): Ersterstellung gegen `SPEC-model-range-960` (APPROVED 2026-11-22). Die vier
> offenen Fragen der Spec (OQ-1…OQ-4, `:107-110`) sind als Plan-Entscheidungen **P1–P4** entschieden;
> die von der Spec an den Folgeplan delegierte Auswahlregel (`:89`) als **P5**.
> Issue: **#960** · Klasse: **M** (die Spec nennt L, `:12` — Begründung unten) · Scheiben: 3 (S1 M · S2 M · S3 M)
> Basis: `agent-meta` `main` @ `1998619e`; alle Zeilenanker in diesem Plan wurden am 2026-12-14 neu gemessen
> (die Spec maß gegen `87564958`, `:11`; `roles.py` ist inzwischen in `tier_mapping.py`/`model_resolution.py`
> gesplittet — Issue #1556 — und re-exportiert die Namen weiter, `scripts/lib/roles.py:24,66-68`).
> **Trace-Anker:** `spec-id: SPEC-model-range-960`

**Goal:** Ein **optionales** `model_range` einführen, das einer Taskgröße `S|M|L|XL` einen zulässigen
Tier-Bereich `{min, max}` zuordnet und den aufgelösten Rollen-Tier in diesen Bereich **klemmt** —
provider-agnostisch, ohne neuen Modul-Zuschnitt, ohne neue Persistenz und **ohne Verhaltensänderung für
Projekte, die den Schlüssel nicht setzen** (AC-1).

**Architecture:** Drei Schichten, alle bestehend. (1) **Vokabular**: `scripts/lib/tier_mapping.py` erhält
Rang-Helfer (`tier_rank`, `clamp_tier_to_range`, `normalize_bracket_to_preset`) neben der vorhandenen
Leiter `_TIER_SEQUENCE` (`:16-17`). (2) **Vertrag**: ein top-level `model_range`-Block in der
Projekt-Config, validiert durch einen **stdlib-only** Validator in `scripts/lib/config.py`
(autoritativ, weil `jsonschema` optional ist, `config.py:139`) und gespiegelt als reine Shape im
`config/project-config.schema.json`. (3) **Auflösung**: `_resolve_model_raw` liest die Klammer für die
*deklarierte* `size_class` der Rolle und klemmt `base_tier`, **bevor** Preset/SE-Focus greifen — ohne
Signaturänderung, daher **0 Caller-Änderungen**. Der Orchestrator (§4) bekommt einen Absatz, der die
Klammer für den Laufzeit-Dispatch verbindlich macht (statischer Sync kennt keine Taskgröße).

**Tech Stack:** Python 3 (Stdlib; `pathlib`, `typing`), PyYAML (einzige dokumentierte Runtime-Ausnahme),
pytest, `sync.py` (`--validate` / `--check` / `--validate-config-only`), `scripts/consistency-check.py`,
`scripts/rebaseline.py`, Markdown/YAML (ADR, Docs).

**Spec:** `docs/specs/2026-11-11-model-range-960-spec.md` — `spec-id: SPEC-model-range-960`, `status: APPROVED` (`:4`)

## Klassifikation (M statt L)

Die Spec begründet L mit „quer durch Config, Schema, Orchestrator" (`:12`). Die **Umsetzung** bleibt M,
weil alle Bausteine bereits existieren und der Rest ein schmaler Aufsatz ist:

- **Kein neues Modul** — das Vokabular wohnt in `tier_mapping.py` (`:16-17`), die Auflösung in
  `model_resolution.py` (`:468-660`), der Fehlerkanal in `config.py` (`:1326`).
- **Keine neue Signatur, kein Caller-Umbau** — 39 `resolve_model(`-Fundstellen (u. a.
  `provider_transform.py:639,827,859`, `viz.py:95`, `delegation_syntax.py:903`) bleiben unverändert; die
  `size_class` wird aus Config gelesen, nicht durchgereicht (P5).
- **Keine neue Persistenz** — nur der bestehende Hash-Re-Pin (`.meta-config/generated-file-hashes.json`).
- **Umfang:** 14 handgeschriebene Dateien (5 neu: 4 Tests + 1 ADR), 0 verschoben, 0 gelöscht; je Scheibe
  ein Commit. Nur S2-T1 ist ein Kern-Task (Klemmen + Vorrangmatrix), S1/S3 sind Additivarbeit.
- **Nicht L, weil:** die L-Einstufung der Spec zählt *Berührungspunkte*, nicht *Risiko* — die
  Berührungspunkte sind hier per Konstruktion no-ops (AC-1) und durch einen einzigen Validator plus eine
  reine Funktion abgedeckt.

## Ausführungs-Gate (bindend, vor jedem Task)

- **Gate 1 — Plan-Approval: ERFÜLLT (2026-12-14).** Die Spec ist `APPROVED` (`:4`, `:6`), dieser Plan
  ist `APPROVED (2026-12-14)` (Freigabe durch den User erteilt). Inhaltliche Änderungen an P1–P5 bleiben
  eine Revision, kein stilles Nachziehen.
- **Gate 2 — OQ-1…OQ-4 der Spec: hier entschieden (P1–P4).** Die Spec hat sie ausdrücklich an den
  Folgeplan delegiert (`:107-110`, ADR-Hinweis `:113`). Sie sind mit diesem Plan **geschlossen** und
  werden nicht erneut geöffnet; Widerspruch nur über Gate 1.
- **Gate 3 — Quellenlücke (Spec OQ-5, `:111`).** Der Issue-Text #960 lag im Checkout nicht vor. Die ACs
  dieses Plans sind die der Spec (`:98-103`) und damit Plan-Task-16-Ableitungen. Weicht der
  #960-Wortlaut ab, wird **neu geplant**, nicht nachgebessert — der Plan behauptet keine
  Issue-Traceability, die er nicht belegen kann.
- **Gate 4 — Re-Pin-Erlaubnis.** `.meta-config/generated-file-hashes.json` wird nur in S3-T1 neu gepinnt,
  nachdem der `--check`-Diff vorher dokumentiert wurde (Zweck: `orchestrator.md` §4-Absatz).

## Plan-Entscheidungen P1–P5 (ADR-Material für ADR 0010)

**P1 — Ablageort und Schlüsselname: Projekt-Override, ein top-level Block `model_range`.**
Der Block lebt in `.meta-config/project.yaml` und als Property in `config/project-config.schema.json`;
`config/role-defaults.yaml` erhält **keine aktiven Einträge**, nur einen Doku-Kommentar („`model_range`
ist Projekt-Policy, kein Rollen-Default"). Begründung: (a) AC-1 (Rev. 3) verlangt, dass ohne den
Schlüssel **keine `model_range`-bedingte** Änderung entsteht — ein Framework-Default würde jedes Projekt
ohne Opt-in klemmen (die zwei zulässigen Deltas §4-Absatz und Template-Versionszeile tragen keine
Klammerwerte); (b) die Klammer ist eine Taskgrößen-Policy des **Projekts**, keine Eigenschaft einer
Rolle; (c) 98 Rollen × 4 Größen wären 392 Einträge ohne Mehrwert gegenüber einer Tabelle; (d) `size_class` existiert bereits als
Projekt-Override (`schema.json:3155`, innerhalb `routing.roles.<role>`) — `model_range` tritt daneben,
nicht darunter. **Schlüsselname:** `model_range` **verbatim** aus der Spec (`:51`), bewusst abweichend von
der kebab-case-Nachbarschaft (`tier-preset`, `tier-overrides`, `model-override-all`), damit
Spec↔Implementierung grep-bar identisch bleibt; ein Rename auf `model-range` nur per Spec-Amendment.

**P2 — S/M/L/XL → Tier-Klammer (OQ-1/OQ-2).** Empfehlungstabelle, kalibriert so, dass die vier
Developer-Rollen-Tiers **Fixpunkte ihrer eigenen Größe** sind (`role-defaults.yaml`: `junior-developer`
`fast` `:64`, `developer` `balanced` `:23`, `senior-developer` `powerful` `:113`, `principal-developer`
`max` `:151`):

| Größe | `min` | `max` | Fixpunkt |
|---|---|---|---|
| `S` | `nano` | `balanced` | `junior-developer` = `fast` ∈ [nano, balanced] |
| `M` | `fast` | `powerful` | `developer` = `balanced` ∈ [fast, powerful] |
| `L` | `balanced` | `max` | `senior-developer` = `powerful` ∈ [balanced, max] |
| `XL` | `powerful` | `max` | `principal-developer` = `max` ∈ [powerful, max] |

Die Tabelle ist monoton in `min` (`nano < fast < balanced < powerful`) und in `max`
(`balanced < powerful < max = max`) — AC-3 gilt damit für den Default. Sie ist die **Empfehlung**, nicht
der erzwungene Wert: das Projekt darf jede Größe überschreiben (Validierung: AC-2/AC-3). Sie liegt als
`MODEL_RANGE_DEFAULT` in `tier_mapping.py`, damit §4-Text, ADR und Tests nicht auseinanderlaufen.

**P3 — `ultra` (OQ-4): zulässiger Wert, nicht Teil der Empfehlung, preset-normalisiert.**
`ultra` ist in `_KNOWN_TIERS` (`tier_mapping.py:16`) und bleibt als `min`/`max` schema- und
validierungsfähig; die Empfehlungstabelle nutzt es **nicht**, weil es nur im Preset `Normal` existiert
(`config/tier-presets.yaml`: `ultra` nur `:51,59,67`; `Cheap/Advanced/Expensive/Expensive as Hell` führen
`nano…max`). Vor dem Klemmen wird jede Grenze gegen das aktive Preset normalisiert: fehlt `min`, wandert
sie nach **oben** auf den nächsten vorhandenen Tier, fehlt `max`, nach **unten**; bleibt die Klammer
leer, wird **nicht** geklemmt und `model-range.preset-gap` (WARNING) gemeldet. Damit ist AC-5
(„existiert im aktiven Preset") garantiert, ohne einen harten Abbruch (Spec IC-6 `:81`).

**P4 — `min <= max`, Monotonie (OQ-3): autoritativer Python-Validator, Schema nur Shape.**
`_validate_model_range(config, config_path)` in `scripts/lib/config.py`, eingehängt in `_validate_config`
(`:1326`) neben `_validate_model_inheritance`; hart (stderr eine `ERROR: <path>: <code>: <message>`-Zeile,
`SystemExit(1)`), stdlib-only. Begründung: `jsonschema` ist optional (`config.py:139`) und die
Schema-Prüfung ist ausdrücklich **warning-only** (`:1369-1372`) — AC-2 („wird abgelehnt") wäre sonst in
Installationen ohne `jsonschema` unerfüllbar. Codes: `model-range.invalid` (kein Mapping),
`model-range.size-unknown` (Schlüssel ∉ `S,M,L,XL`), `model-range.tier-unknown` (Wert ∉ `_KNOWN_TIERS`),
`model-range.min-above-max` (nennt die Größe; `min == max` ist gültig, AC-2), `model-range.non-monotone`
(nennt das verletzte Paar). Das Schema trägt dieselbe Shape (`additionalProperties: false`, `required:
[min, max]`, Tier-Enum = `_KNOWN_TIERS`) — Divergenz wird durch einen Test verhindert, der beide
Tier-Listen vergleicht.

**P5 — Auswahlregel innerhalb der Klammer: Klemmen (Clamp), keine Neu-Wahl, keine Signaturänderung.**
`rank_eff = min(max(rank(base_tier), rank(min_norm)), rank(max_norm))`. `base_tier` ist das Ergebnis der
bestehenden Kette (Rollen-Default → SE-Focus → Preset); `size_class` wird **gelesen**, nicht
durchgereicht: `project_config["routing"]["roles"][role]["size_class"]`, sonst
`config/role-defaults.yaml` → `roles.<role>.routing.size_class` (existiert heute genau 4×, Werte `S`/`M`).
`min == max` wirkt damit als Pin. Keine Klemme (und damit unveränderte Modellauflösung) wenn: `model_range` fehlt ·
`size_class` fehlt · `ignore-tiers` aktiv ist (OMR-Schalter, siehe Abgrenzung) · `model-override-all`,
`model-inherit-main-chat`, `model-overrides` oder `tier-overrides` greifen · `base_tier` kein Tier ist
(konkrete Modell-ID, vgl. die Rang-Skip-Logik in `delegation_syntax.py:666-668`). Begründung: Klemmen ist
idempotent, deterministisch und kann einen Tier weder erfinden noch unter `min`/über `max` schieben —
eine „Neu-Wahl" bräuchte eine Heuristik, die die Spec (zurecht) nicht hergibt. Der **statische** Sync
kennt keine Taskgröße; die **Laufzeit**-Größe bleibt Orchestrator-Sache (§4, S3-T1).

## Abgrenzung zu OMR (#1501) — `model_range` ist kein OMR-Superset

OMR ist **fertig** (`docs/plans/2026-12-08-orchestrator-model-routing-plan.md:3` — `complete (2026-12-11)`)
und friert die `tier_override`-Semantik **bewusst** ein (`:25`: keine Änderung an `_TIER_SEQUENCE`,
`_KNOWN_TIERS`, `model-tiers`, `model-aliases` oder der `tier_override`-Semantik). OMR regelt
Modell-**Pools**, den Orchestrator-Pin und `ignore-*`-Schalter (`orchestrator.md` §4a `:197-214`,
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
und `model_range` darf ihn nicht reaktivieren. Kein Task dieses Plans fasst §4a, `_validate_model_routing`,
`resolve_routing_scope` oder `ORCH_MODEL_POOL_BLOCK` an.

## Global Constraints

- **Provider-agnostisch:** kein `if provider ==` und keine provider-spezifische Verzweigung; die Klammer
  wirkt für alle Provider gleich (Spec `:35`, `provider-agnostic`-Skill). Preset-Wissen kommt aus
  `config/tier-presets.yaml`, nie aus einer Provider-Namensliste.
- **Opt-in ist Vertrag:** ohne `model_range` entsteht keine `model_range`-bedingte Änderung (AC-1, Rev. 3);
  die einzigen zulässigen Deltas sind der dokumentierende §4-Absatz in `orchestrator.md` und die daraus
  folgende Template-Versionszeile (`conventions`-Pflicht). Jede weitere Render-Abweichung ist ein Fehler.
  Kein Default-Block in `role-defaults.yaml` (P1).
- **Vorrangordnung unverändert:** `model-override-all`/`model-inherit-main-chat` > `model-overrides` >
  `tier-overrides` > **`model_range`-Klemme** > Rollen-Default/SE-Focus/Preset (Spec IC-3 `:62`,
  nachgewiesen an `model_resolution.py:510-536` → `:538-556` → `:558-572` → `:596-611`).
- **Keine Signaturänderung:** `resolve_model` / `_resolve_model_raw` behalten ihre Parameter; die
  `size_class` wird aus Config gelesen (P5). Das hält die 39 Call-Fundstellen und
  `tests/test_provider_agnostic_dispatch.py:322` grün.
- **Ein Tier-Vokabular:** `_TIER_SEQUENCE`/`_KNOWN_TIERS` bleiben die einzige Leiter
  (`tier_mapping.py:16-17`); keine neue Stufe, keine Umsortierung.
- **Fehler sind laut:** Validator `ERROR` + `exit 1`; der Sync bricht ab, nicht still (Muster
  `_validate_model_routing`, `config.py:2550-2552`).
- **Hashen nur mit Grund:** `.meta-config/generated-file-hashes.json` wird ausschließlich über
  `python3 scripts/rebaseline.py --reason "<Grund>"` fortgeschrieben (S3-T1), nie per Hand.
- **Ein Commit pro Task**, Conventional Commits, Englisch, ≤ 72 Zeichen erste Zeile, kein BOM; Tests grün
  vor dem Commit; pytest mit `--basetemp=/var/tmp/agent-meta-pytest`.
- **Ownership:** `tests/test_model_range_config.py` gehört S1-T1; S1-T2 ergänzt dort additiv (sequenziell,
  kein Parallellauf). `agents/1-generic/orchestrator.md` gehört ausschließlich S3-T1.

## File Structure

Zählung: **14 handgeschriebene Dateien** (5 neu: 4 Tests + 1 ADR · 9 geändert · 0 verschoben) **+ 1
generiertes Artefakt** (`.meta-config/generated-file-hashes.json`, Re-Pin in S3-T1).

**AC-1 in dieser Datei (Rev. 3):** jede `→ AC-1`-Zuordnung unten meint die präzisierte Fassung (Spec
`:99`): keine `model_range`-bedingte Änderung ohne den Schlüssel; **einzige zulässige Deltas** sind der
§4-Absatz in `agents/1-generic/orchestrator.md` und die daraus folgende Template-Versionszeile
(`8.18.0` → `8.19.0`, `conventions`-Pflicht) — beide fallen in S3-T1.

**S1 — Vertrag und Vokabular (5)**

- Modify `scripts/lib/tier_mapping.py` — IC-3: `tier_rank`, `clamp_tier_to_range`,
  `normalize_bracket_to_preset`, `resolve_bracket`, `MODEL_RANGE_SIZES`, `MODEL_RANGE_DEFAULT` (P2) neben
  `_TIER_SEQUENCE`/`_KNOWN_TIERS` (`:16-17`). → AC-2, AC-3, AC-5
- Modify `scripts/lib/config.py` — IC-2/IC-3: `_validate_model_range` (P4) + Einbindung in
  `_validate_config` (`:1374-1396`) + Docstring-Liste (`:1329-1372`). → AC-2, AC-3, AC-6
- Modify `config/project-config.schema.json` — IC-2: top-level Property `model_range` (Shape, P1/P4);
  `routing.roles.<role>.size_class` (`:3155`) bleibt unverändert. → AC-1, AC-2, AC-6
- Modify `config/role-defaults.yaml` — IC-1: Doku-Kommentar „`model_range` ist Projekt-Policy, kein
  Rollen-Default"; **kein** aktiver Schlüssel (P1). → AC-1
- Create `tests/test_model_range_config.py` — IC-1/IC-2/IC-3: Rang-/Clamp-/Normalisierungs-Matrix,
  Validator-Fälle, Monotonie der Empfehlungstabelle, Schema-Shape, Drift-Guard gegen
  `provider_transform.py:85`. → AC-1, AC-2, AC-3, AC-5

**S2 — Auflösung und Sichtbarkeit (4)**

- Modify `scripts/lib/model_resolution.py` — IC-3: `_model_range_bracket(role, project_config,
  agent_meta_root)`, Klemme in `_resolve_model_raw` zwischen `tier-overrides` (`:566-572`) und
  `base_tier = tier_or_id` (`:596`). → AC-3, AC-4, AC-5
- Create `tests/test_model_range_resolution.py` — IC-3: Klemmen, Fixpunkt-Eigenschaft, Vorrangmatrix
  (AC-4), Nicht-Klemmen bei fehlender `size_class`/`ignore-tiers`/Modell-ID, Preset-Normalisierung. → AC-4, AC-5
- Modify `scripts/lib/consistency/model_routing.py` — IC-5-nah: `model-range.preset-gap` (WARNING),
  `model-range.inert` (WARNING), `model-range.summary` (INFO) innerhalb von `check_model_routing`
  (`:298`), keine OMR-Code-Änderung. → AC-5, AC-6
- Create `tests/test_model_range_consistency.py` — IC-5-nah: Findings, Severity, rc-Neutralität,
  OMR-Codes unverändert. → AC-6

**S3 — Verankerung und Doku (5 + 1 generiert)**

- Modify `agents/1-generic/orchestrator.md` — IC-4: §4-Absatz (Klammer, Vorrang, Audit), Version
  `8.18.0` → `8.19.0` (`:3`). → AC-4, AC-5
- Create `tests/test_model_range_render.py` — IC-4/IC-5: §4-Absatz vorhanden und deckungsgleich mit
  `MODEL_RANGE_DEFAULT`, Render mit/ohne `model_range`, `tier_override`-Vorrang im Text. → AC-1, AC-4, AC-5
- Modify `.meta-config/generated-file-hashes.json` *(generiert)* — Re-Pin über `scripts/rebaseline.py`
  mit Grund „orchestrator §4 model_range paragraph". → AC-6
- Create `docs/adr/0010-model-range-tier-clamp.md` — P1–P5 als MADR-minimal (Kontext/Entscheidung/
  Konsequenzen/Alternativen), Blast Radius, OMR-Abgrenzung. → AC-7
- Modify `CHANGELOG.md` — Fähigkeit, Opt-in-Charakter, #960 bleibt offen. → AC-8
- Modify `docs/INDEX.md` — eine Plan-Zeile, `## plans (133)` → `## plans (134)`. → AC-8

---

pipeline_stages:
  implement: 1
---

Stage-Zuordnung: `implement` startet bei `S1-T1`; alle Tasks laufen im selben Implement-Slot, sequenziell
je Scheibe (Reihenfolge über `Depends on:`). Der Agent-Tier je Task steht in der folgenden Tabelle.

## Agent-Tier je Task

| Task | Umfang | Tier | Agent |
|---|---|---|---|
| S1-T1 | Tier-Vokabular, Clamp, Preset-Normalisierung, Empfehlungstabelle | M | `developer` |
| S1-T2 | Validator + Schema-Property + `role-defaults`-Doku | M | `developer` |
| S2-T1 | Klemme in der Auflösung + Vorrangmatrix | L | `senior-developer` |
| S2-T2 | `model-range.*`-Findings in der Consistency-Prüfung | S | `junior-developer` |
| S3-T1 | §4-Absatz + Render-Test + Hash-Re-Pin | M | `developer` |
| S3-T2 | ADR 0010 (P1–P5, OMR-Abgrenzung) | M | `developer` |
| S3-T3 | CHANGELOG, Doku-Index, Abschlussverifikation | S | `junior-developer` |

---

### Task S1-T1: Tier-Vokabular, Clamp und Preset-Normalisierung (IC-3)

**Files:** Modify `scripts/lib/tier_mapping.py`; Create `tests/test_model_range_config.py`
**Interfaces:** IC-3. **Produces:** `MODEL_RANGE_SIZES: tuple[str, ...] = ("S", "M", "L", "XL")`;
`TIER_RANK = {tier: i for i, tier in enumerate(_TIER_SEQUENCE)}`;
`tier_rank(tier: str) -> int | None`; `clamp_tier_to_range(tier: str, lo: str, hi: str) -> str`;
`normalize_bracket_to_preset(lo: str, hi: str, preset_tiers: Container[str]) -> tuple[str, str] | None`;
`resolve_bracket(project_config: dict, size_class: str | None) -> tuple[str, str] | None`;
`MODEL_RANGE_DEFAULT: dict[str, dict[str, str]]` (P2-Tabelle, einzige Quelle für §4-Text und ADR).
**Consumes:** `_TIER_SEQUENCE`, `_KNOWN_TIERS` (`tier_mapping.py:16-17`); `role-defaults.yaml`-Tierwerte
als Kalibrierungsbeleg (`:23,64,113,151`). Kein Import aus `config.py` (Zyklusfreiheit).
**Depends on:** Gate 1 · **Parallel:** —

- [ ] Step 1: `tests/test_model_range_config.py` anlegen und **rot** schreiben — Rang-Matrix:
  `tier_rank("nano") == 0`, `tier_rank("ultra") == 5`, `tier_rank("bogus") is None`;
  `tier_rank` folgt `_TIER_SEQUENCE` (kein zweiter Rang-Table).
- [ ] Step 2: Clamp-Matrix **rot**: `clamp_tier_to_range("balanced", "fast", "powerful") == "balanced"`;
  `("nano", "fast", "powerful") == "fast"`; `("max", "nano", "balanced") == "balanced"`;
  `("balanced", "powerful", "powerful") == "powerful"` (Pin); unbekannter Tier wird **unverändert**
  zurückgegeben (Pass-through, kein Crash — Muster `_resolve_tier_to_model`, `model_resolution.py:72-73`).
- [ ] Step 3: Normalisierung **rot**: Klammer `("nano", "max")` unter `Cheap` bleibt `("nano", "max")`;
  `("balanced", "ultra")` unter `Cheap` → `("balanced", "max")`; `("ultra", "ultra")` unter `Cheap` →
  `None`; `("fast", "balanced")` unter `Normal` unverändert (P3).
- [ ] Step 4: `resolve_bracket` **rot**: fehlender Schlüssel → `None`; vollständiger Block → Tupel je
  Größe; **sparse** Block (nur `M`) → nur `M`, `S`/`L`/`XL` → `None`; unbekannter Größen-Schlüssel wird
  hier nicht bewertet (das ist S1-T2).
- [ ] Step 5: Vertrags-Tests **rot**: `MODEL_RANGE_DEFAULT` ist monoton in `min` und `max` über
  `MODEL_RANGE_SIZES` und enthält ausschließlich preset-portable Tiers (`nano…max`, kein `ultra`, P2/P3);
  Drift-Guard: `provider_transform._KNOWN_TIER_TOKENS == tier_mapping._KNOWN_TIERS` (das offene Finding
  `provider_transform.py:85` wird damit **rot bei Divergenz**, ohne die Datei anzufassen).
- [ ] Step 6: Implementieren (reine Funktionen, Stdlib, keine I/O, keine Provider-Namen);
  `tier_mapping.py`-Moduldocstring um die neue Zuständigkeit ergänzen.
- [ ] Step 7: `python3 -m pytest tests/test_model_range_config.py -q --basetemp=/var/tmp/agent-meta-pytest`
  → grün; `python3 -c "import scripts.lib.tier_mapping"` fehlerfrei.
- [ ] Step 8: Commit `feat: add tier range vocabulary and clamp helper`.

**Acceptance:** AC-2 (Rang-Vergleich ausschließlich über `_TIER_SEQUENCE`, `min == max` gültig), AC-3
(Monotonie der Empfehlungstabelle maschinell belegt), AC-5 (Preset-Portabilität der Grenzen, inkl.
`ultra`-Fall).

### Task S1-T2: Validator `_validate_model_range`, Schema-Property und `role-defaults`-Doku (IC-1, IC-2)

**Files:** Modify `scripts/lib/config.py`; Modify `config/project-config.schema.json`; Modify
`config/role-defaults.yaml`; Modify `tests/test_model_range_config.py` (Ownership S1-T1, hier additiv)
**Interfaces:** IC-1, IC-2, IC-3. **Produces:** `_validate_model_range(config: dict, config_path: Path)
-> None` mit den Codes `model-range.invalid`, `model-range.size-unknown`, `model-range.tier-unknown`,
`model-range.min-above-max`, `model-range.non-monotone` (P4); Einbindung in `_validate_config` nach
`_validate_model_inheritance` (`config.py:1374`); Schema-Property `model_range` (top-level, Shape wie P1);
`role-defaults.yaml`-Kommentar ohne aktiven Schlüssel.
**Consumes:** `tier_rank`/`MODEL_RANGE_SIZES` (S1-T1), `_KNOWN_TIERS` (`config.py:2571` importiert es
bereits). Das Ergebnis wird von `_resolve_model_raw` (S2-T1) gelesen; die Schema-Property verhindert
zusätzlich ein `config-unknown-keys`-Finding (`consistency/config_unknown_keys.py:23`).
**Depends on:** S1-T1, Gate 1 · **Parallel:** —

- [ ] Step 1: Validator-Fälle **rot** schreiben: `model_range` kein Mapping → `model-range.invalid`;
  Schlüssel `"M "`/`"XXL"` → `model-range.size-unknown` mit Schlüssel im Text; `{min: turbo, max: max}` →
  `model-range.tier-unknown`; `{min: powerful, max: balanced}` → `model-range.min-above-max` **mit
  Größenangabe** (AC-2); `{min: balanced, max: powerful}` für `S` plus `{min: nano, max: fast}` für `M`
  → `model-range.non-monotone` mit beiden Größen; `min == max` → **akzeptiert**; sparse Block (nur `M`)
  → akzeptiert, Monotonie über die vorhandene Teilmenge; `model_range: {}` → akzeptiert und wirkungslos.
- [ ] Step 2: Schema-Shape-Test **rot**: `properties.model_range` vorhanden, `additionalProperties:
  false`, `required: [min, max]`, Tier-Enum deckungsgleich mit `sorted(_KNOWN_TIERS)`, Größen-Enum
  `["S","M","L","XL"]`; Schema-Enum und `_KNOWN_TIERS` dürfen nicht divergieren (Test vergleicht beide).
- [ ] Step 3: AC-1-Test **rot**: Projekt-Config **ohne** `model_range` → Validator erzeugt **keine**
  Ausgabe und keinen Exit; `role-defaults.yaml` enthält keinen aktiven `model_range`-Schlüssel
  (Assertion auf dem geladenen Mapping, nicht auf dem Dateitext).
- [ ] Step 4: `_validate_model_range` implementieren (stdlib, Meldung `ERROR: <path>: <code>: <message>`,
  `SystemExit(1)` — Muster `_validate_model_routing`, `config.py:2550-2552`); Docstring-Liste in
  `_validate_config` um Punkt „1c" ergänzen.
- [ ] Step 5: Schema-Property und `role-defaults.yaml`-Kommentar schreiben (kein aktiver Eintrag).
- [ ] Step 6: `python3 -m pytest tests/test_model_range_config.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/sync.py --validate` → rc 0
  (Bestand unverändert); `python3 scripts/sync.py --validate-config-only` → rc 0;
  `python3 scripts/consistency-check.py` → kein `config-unknown-keys`-Finding für `model_range`.
- [ ] Step 7: Commit `feat: validate model_range config block`.

**Acceptance:** AC-2 (Ablehnung mit Größenangabe, `min == max` gültig), AC-3 (Monotonie über die
Teilmenge), AC-1 (kein aktiver Default, keine Meldung ohne Schlüssel), AC-6 (`--validate` rc 0).

### Task S2-T1: Klemme in der Modellauflösung und Vorrangmatrix (IC-3)

**Files:** Modify `scripts/lib/model_resolution.py`; Create `tests/test_model_range_resolution.py`
**Interfaces:** IC-3. **Produces:** `_model_range_bracket(role: str, project_config: dict,
agent_meta_root: Path) -> tuple[str, str] | None` (liest `model_range` aus der Projekt-Config und die
Größe aus `routing.roles.<role>.size_class` bzw. `role-defaults.yaml` → `roles.<role>.routing.size_class`);
aktive Klemme in `_resolve_model_raw` **nach** dem `tier-overrides`-Block (`:566-572`) und **vor**
`base_tier = tier_or_id` (`:596`), nur wenn kein expliziter Override gesetzt ist (`explicit_override is
False` und Rolle nicht in `tier-overrides`); `ignore_tiers` (`:600-601`) gewinnt und schaltet die Klemme
ab. **Signatur von `resolve_model` und `_resolve_model_raw` unverändert** (P5).
**Consumes:** `resolve_bracket`, `clamp_tier_to_range`, `normalize_bracket_to_preset` (S1-T1); aktives
Preset über `project_config["tier-preset"]`/`tier-presets.yaml` (Muster `:604-626`); `_KNOWN_TIERS`
(`:20`).
**Depends on:** S1-T1, S1-T2 · **Parallel:** —

- [ ] Step 1: `tests/test_model_range_resolution.py` **rot** schreiben — Grundfall: Rolle mit
  `size_class: S` und `model: powerful` (Fixture-Config) wird auf `balanced` geklemmt; Fixpunkt-Fall:
  `junior-developer`/`S`, `developer`/`M`, `senior-developer`/`L`, `principal-developer`/`XL` bleiben je
  **unverändert**, wenn `model_range` = `MODEL_RANGE_DEFAULT` (No-op-Beleg für P2).
- [ ] Step 2: AC-1-Test **rot**: identische Config **ohne** `model_range` liefert für alle 98 Rollen ×
  drei Provider (Claude, Gemini, Opencode) exakt dieselben Modell-IDs wie heute (Fixture-Liste
  eingefroren); keine `model-tier.unmapped`-Warnung zusätzlich.
- [ ] Step 3: AC-4-Vorrangmatrix **rot**: `model-override-all` gesetzt → Klemme wirkungslos;
  `model-inherit-main-chat` → `""`; `model-overrides[provider][role]` → Override gewinnt;
  `tier-overrides[role]` → Override gewinnt auch dann, wenn er **außerhalb** der Klammer liegt;
  `provider-tier-overrides` gewinnt nach der Klemme (Reihenfolge `:650-657` bleibt).
- [ ] Step 4: Nicht-Klemmen-Fälle **rot**: `size_class` fehlt → unverändert; `size_class: XL` bei
  `model-range` ohne `XL` (sparse) → unverändert; `ignore-tiers: true` → Collector-Fallback
  (`:600-601`), keine Klemme; `model: claude-sonnet-5-5` (Modell-ID) → unverändert; `base_tier: ultra`
  bei `Cheap` → keine Klemme, `model-tier.unmapped` wie heute (kein stilles `""`).
- [ ] Step 5: Preset-Normalisierung **rot**: Klammer `{min: balanced, max: ultra}` unter `Cheap` klemmt
  auf `max` (nicht auf `ultra`) und erzeugt **ein** `model-range.preset-gap`-Finding (Finding-Text aus
  S2-T2; bis dahin Assertion auf der Rückgabe von `normalize_bracket_to_preset`).
- [ ] Step 6: `_model_range_bracket` und die Klemme implementieren; `resolve_model`/`_resolve_model_raw`
  behalten ihre Parameter, die `size_class` wird intern gelesen; `_resolve_model_raw`-Docstring
  (`:478-491`) um den Klemmschritt ergänzen.
- [ ] Step 7: `python3 -m pytest tests/test_model_range_resolution.py tests/test_model_contracts.py
  tests/test_tier_presets.py tests/test_tier_override.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün;
  `python3 scripts/sync.py --check` → 0 Aktionen (kein Projekt hat `model_range` gesetzt).
- [ ] Step 8: Commit `feat: clamp role tier into configured model range`.

**Acceptance:** AC-3 (Klemme erhält Monotonie), AC-4 (Vorrangmatrix vollständig, Override gewinnt auch
außerhalb der Klammer), AC-5 (gewählter Tier ∈ `[min, max]` und im aktiven Preset), AC-1 (ohne Schlüssel
keine `model_range`-bedingte Änderung an den aufgelösten Modell-IDs, `--check` 0 Aktionen — Rev. 3).

### Task S2-T2: `model-range.*`-Findings in der Consistency-Prüfung (IC-5-nah)

**Files:** Modify `scripts/lib/consistency/model_routing.py`; Create
`tests/test_model_range_consistency.py`
**Interfaces:** IC-5-nah, IC-6. **Produces:** innerhalb von `check_model_routing` (`:298`) drei
zusätzliche Findings mit eigenem Namensraum: `model-range.preset-gap` (WARNING — eine Klammer-Grenze
existiert nicht im aktiven Preset, Text nennt Größe, Grenze und Preset), `model-range.inert` (WARNING —
`model_range` gesetzt, aber keine aktive Rolle deklariert `size_class`), `model-range.summary` (INFO —
eine Zeile mit geklemmten Rollen und genutzter Klammer). Severity bleibt WARNING/INFO, nie ERROR
(Modulvertrag `:1-6`). Keine Änderung an `model-routing.*`, `model-collector.*`,
`orchestrator-model.*` und keine Änderung an `scripts/consistency-check.py` (`:300` ruft bereits auf).
**Consumes:** `resolve_bracket`, `MODEL_RANGE_SIZES` (S1-T1); Preset-Daten über `_active_preset_data`
(`model_resolution.py:257`); `load_roles_config` für `size_class`; Klemmergebnis-Matrix aus S2-T1.
**Depends on:** S2-T1 · **Parallel:** PG-S2-A (mit S3-T2)

- [ ] Step 1: `tests/test_model_range_consistency.py` **rot**: Klammer mit `ultra` unter `Cheap` → genau
  ein `model-range.preset-gap` (WARNING), rc 0; `model_range` gesetzt und keine Rolle mit `size_class` →
  `model-range.inert`; gesunder Zustand → nur `model-range.summary` (INFO); **kein** ERROR-Finding in
  irgendeinem Fall; `--strict` macht den WARNING zu rc 1 (bestehende Regel `consistency-check.py:425-428`).
- [ ] Step 2: Regressions-Assertion: auf dem heutigen Bestand (kein `model_range` im Projekt) entstehen
  **null** `model-range.*`-Findings und alle bestehenden `model-routing.*`/`model-collector.*`-Findings
  sind unverändert (Vergleich gegen die eingefrorene Liste aus `test_orchestrator_model_routing_consistency.py`).
- [ ] Step 3: Implementieren — reine Config-Reads, keine `jsonschema`-Abhängigkeit, kein Provider-Name im
  Code; Finding-Texte auf Deutsch, IDs englisch.
- [ ] Step 4: `python3 -m pytest tests/test_model_range_consistency.py
  tests/test_orchestrator_model_routing_consistency.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün;
  `python3 scripts/consistency-check.py` → rc 0 auf dem Bestand.
- [ ] Step 5: Commit `feat: report model range gaps in consistency check`.

**Acceptance:** AC-5 (Preset-Lücke wird sichtbar statt still), AC-6 (keine neuen Fehler, OMR-Codes
unverändert).

### Task S3-T1: §4-Absatz im Orchestrator, Render-Test, Hash-Re-Pin (IC-4)

**Files:** Modify `agents/1-generic/orchestrator.md`; Create `tests/test_model_range_render.py`; Modify
`.meta-config/generated-file-hashes.json` *(generiert, nur über `rebaseline.py`)*
**Interfaces:** IC-4, IC-5. **Produces:** §4-Absatz **„Model range (Taskgröße → Tier-Klammer)"** direkt
nach der Task-size-Tabelle (`:171-184`) und **vor** dem `tier_override`-Block (`:186`), mit exakt vier
Aussagen: (a) die Klammer stammt aus `model_range` (Projekt-Config), (b) der Sync klemmt Rollen mit
deklariertem `size_class` bereits beim Rendern, (c) ein `payload.tier_override` gewinnt gegenüber der
Klammer (AC-4), muss aber innerhalb der Klammer gewählt und als
`tier_override=<tier> (applied|rejected: <reason>)` protokolliert werden, (d) die Empfehlungstabelle
(P2) wird nicht dupliziert — der Absatz verweist auf `MODEL_RANGE_DEFAULT`/ADR 0010, keine zweite
Wahrheit. Versionssprung `8.18.0` → `8.19.0` (`orchestrator.md:3`).
**Consumes:** `MODEL_RANGE_DEFAULT` (S1-T1), Klemmsemantik (S2-T1), Findings (S2-T2). Kein
`based-on`-Pin zeigt auf `orchestrator.md` (geprüft: 0 Treffer in `agents/2-platform/`), der
Versionssprung erzeugt also keine stalen Pins.
**Depends on:** S2-T1, S2-T2 · **Parallel:** —

- [ ] Step 1: `tests/test_model_range_render.py` **rot** schreiben: (a) gerenderter Orchestrator enthält
  den Absatz-Titel und die vier Aussagen (Marker-Strings, keine Volltext-Kopie); (b) die im Absatz
  genannte Größen-Menge ist `MODEL_RANGE_SIZES`, und die Tabelle im ADR/Test entspricht
  `MODEL_RANGE_DEFAULT` (Drift-Guard gegen eine zweite Wahrheit); (c) `model_range` **abwesend** →
  gerenderter Orchestrator weicht vom Stand `1998619e` **ausschließlich** im neuen §4-Absatz und in der
  Template-Versionszeile (`8.18.0` → `8.19.0`) ab; die Ausnahmen sind im Test als **explizite Liste**
  benannt und jeder weitere Diff ist ein Fehler (Fixture-Vergleich, AC-1 Rev. 3 — nicht literal
  byte-identisch prüfbar, siehe Anmerkung unter dieser Task); (d) `model_range`
  **präsent** → Absatz unverändert (die Klammer-Werte stehen nicht im Template), aber die Routing-Detail-
  Datei enthält weiterhin **keine** `model_range`-Zeile (IC-5 bleibt ungenutzt, kein Re-Pin dort).
- [ ] Step 2: Absatz schreiben; Formulierungen in der Sprache der Datei (Deutsch, Fachbegriffe englisch);
  keine neuen Always-on-Platzhalter, keine Provider-Namen.
- [ ] Step 3: Version auf `8.19.0` heben und `CHANGELOG.md`-Vermerk erst in S3-T3 (kein Doppel-Commit).
- [ ] Step 4: `python3 -m pytest tests/test_model_range_render.py -q --basetemp=/var/tmp/agent-meta-pytest`
  → grün; `python3 scripts/sync.py --dry-run` zeigt genau die Orchestrator-Aktionen.
- [ ] Step 5: Re-Pin **mit Grund**:
  `python3 scripts/rebaseline.py --reason "orchestrator section 4 model_range paragraph"` (nur
  `.meta-config/generated-file-hashes.json` und, wenn der AC01-Schritt sie fortschreibt,
  `tests/fixtures/ac01-baseline/hashes.json` dürfen
  sich ändern; jede andere Zeile ist ein Fehler und wird zurückgenommen).
- [ ] Step 6: `python3 scripts/sync.py --check` → rc 0 / 0 Aktionen; `python3 scripts/sync.py --validate`
  → rc 0.
- [ ] Step 7: Commit `feat: document model range in orchestrator tier selection`.

**Acceptance:** AC-4 (§4-Text nennt den Vorrang des Overrides), AC-5 (Klammer als verbindliche
Laufzeit-Policy, deckungsgleich mit der Empfehlungstabelle), AC-1 in der Fassung Rev. 3 (ohne
`model_range` nur §4-Absatz + Template-Versionszeile als Delta, kein weiterer Render- oder
Auflösungs-Diff), AC-6 (Re-Pin ausschließlich mit dokumentiertem Grund).

**Anmerkung zu AC-1 (Rev. 3, User-Entscheidung Option A):** „byte-identisch" ist für diese Task **nicht
literal** prüfbar, weil der §4-Absatz unbedingt gerendert wird und die Template-Version `conventions`
pflichtig mitsteigt. Der Test (`tests/test_model_range_render.py`, Step 1c) pinnt deshalb: ohne
`model_range` **keine `model_range`-bedingte** Änderung — **ausgenommen** (1) der dokumentierende
§4-Absatz „Model range (Taskgröße → Tier-Klammer)" und (2) die Template-Versionszeile
`8.18.0` → `8.19.0`; beide Ausnahmen werden im Test **explizit benannt**, jeder Diff außerhalb dieser
Liste lässt den Test rot werden. `--check` = 0 Aktionen bleibt zusätzlich Scheiben-Gate.

### Task S3-T2: ADR 0010 — `model_range` als Tier-Klemme (P1–P5)

**Files:** Create `docs/adr/0010-model-range-tier-clamp.md`
**Interfaces:** P1–P5, AC-7. **Produces:** MADR-minimales ADR (Kontext, Entscheidung P1–P5 je mit
Alternativen, Konsequenzen, OMR-Abgrenzung, Blast Radius). Nummer `0010` folgt auf
`0009-domain-subfolders.md`; Form und Frontmatter von `0009`/`0008` übernehmen.
**Consumes:** P2-Tabelle (`MODEL_RANGE_DEFAULT`), Klemmsemantik (S2-T1), Findings (S2-T2),
`docs/plans/2026-12-08-orchestrator-model-routing-plan.md:25` (OMR-Freeze).
**Depends on:** S2-T1, S2-T2 · **Parallel:** PG-S2-A (mit S2-T2)

- [ ] Step 1: Nummer/Form gegen `docs/adr/0001…0009` prüfen (kein Duplikat, gleiche
  Frontmatter-Konvention).
- [ ] Step 2: P1–P5 je als Entscheidung mit **Alternative + Ablehnungsgrund** schreiben — insbesondere
  `model-range` (kebab) gegen `model_range` (Spec-verbatim), Framework-Default gegen Opt-in, Klemme
  gegen Neu-Wahl, Validator gegen `if/then`-Schema.
- [ ] Step 3: OMR-Abschnitt wörtlich aus der Abgrenzungstabelle dieses Plans übernehmen (keine neue
  Behauptung) und `ignore-tiers`-Vorrang benennen.
- [ ] Step 4: Blast Radius: 14 Dateien, 1 generierter Hash, 0 Caller-Änderungen, 0 neue Module; „kein
  OMR-Eingriff", „#960 bleibt offen".
- [ ] Step 5: `grep -c "^## " docs/adr/0010-model-range-tier-clamp.md` ≥ 4; Commit
  `docs: add adr for model range tier clamp`.

**Acceptance:** AC-7 (jede der fünf Entscheidungen ist mit Alternative und Konsequenz dokumentiert; keine
Entscheidung ohne Beleg-Task).

### Task S3-T3: CHANGELOG, Doku-Index und Abschlussverifikation (AC-8)

**S3 Status (2026-12-14):** #960 abgeschlossen — 7 Tasks (S1–S3) umgesetzt; §4-Absatz „Model range (Taskgröße → Tier-Klammer)" + Version 8.19.0 im Orchestrator; 5 Validator-Codes (`_validate_model_range`), 3 Finding-IDs (`model-range.preset-gap/.inert/.summary`); Klemme in `_resolve_model_raw`; ADR 0010; Rebaseline mit Grund; AC-1 Rev. 3 (nur §4-Absatz + Versionszeile zulässig). Commit nicht ausgeführt.

**Files:** Modify `CHANGELOG.md`; Modify `docs/INDEX.md`; Modify
`docs/plans/2026-12-14-model-range-960-plan.md` (Statuszeile; **nicht** Teil der 14 Dateien)
**Interfaces:** AC-8. **Produces:** CHANGELOG-Eintrag „Fähigkeit: `model_range` (opt-in, Tier-Klemme nach
Taskgröße)" mit Verweis auf ADR 0010 und dem ausdrücklichen Vermerk „#960 wird nicht geschlossen" (Spec
`:36`); `docs/INDEX.md`-Plan-Zeile plus `## plans (133)` → `## plans (134)`; Plan-Status `complete`.
**Consumes:** alle Tasks S1–S3.
**Depends on:** S3-T1, S3-T2 · **Parallel:** —

- [ ] Step 1: CHANGELOG-Eintrag schreiben — Fähigkeit, Opt-in-Charakter (AC-1), ADR-Verweis, kein
  Closing-Keyword.
- [ ] Step 2: `docs/INDEX.md` um genau eine Plan-Zeile ergänzen und den `## plans (n)`-Zähler auf 134
  setzen; die Spec-Zeile (`:374`) bleibt unverändert.
- [ ] Step 3: `python3 scripts/doc-index-check.py --index docs/INDEX.md` → keine
  `doc-index.missing-entry`-Findings für Plan und ADR.
- [ ] Step 4: Abschlusslauf — `python3 -m pytest -q --basetemp=/var/tmp/agent-meta-pytest` ·
  `python3 scripts/sync.py --validate` · `python3 scripts/sync.py --check` · `python3
  scripts/consistency-check.py` — alle rc 0.
- [ ] Step 5: Plan-Status auf `complete` setzen; Commit `docs: index model range plan`.

**Acceptance:** AC-8 (CHANGELOG nennt Opt-in und #960-Status; Index-Zeile und Zähler konsistent).

## Verifikations-Kommandos

Grundlauf je Scheibe:

`python3 -m pytest -q --basetemp=/var/tmp/agent-meta-pytest` ·
`python3 scripts/sync.py --validate` · `python3 scripts/sync.py --check` ·
`python3 scripts/sync.py --dry-run` · `python3 scripts/consistency-check.py`

- **S1:** `python3 -m pytest tests/test_model_range_config.py tests/test_model_contracts.py
  tests/test_tier_presets.py -q --basetemp=/var/tmp/agent-meta-pytest` ·
  `python3 scripts/sync.py --validate-config-only` · `python3 scripts/consistency-check.py`
  (kein `config-unknown-keys` für `model_range`).
- **S2:** `python3 -m pytest tests/test_model_range_resolution.py tests/test_model_range_consistency.py
  tests/test_tier_override.py tests/test_model_inherit.py tests/test_orchestrator_model_routing_consistency.py
  -q --basetemp=/var/tmp/agent-meta-pytest` · `python3 scripts/sync.py --check` (0 Aktionen) ·
  `python3 scripts/consistency-check.py --strict` (Bestand rc 0).
- **S3:** `python3 -m pytest tests/test_model_range_render.py tests/test_developer_tiers_gate.py
  tests/test_orchestrator_model_routing_render.py -q --basetemp=/var/tmp/agent-meta-pytest` ·
  `python3 scripts/rebaseline.py --reason "<Grund>"` · `python3 scripts/sync.py --check` ·
  `python3 scripts/doc-index-check.py --index docs/INDEX.md`.

**Rebaseline bei Modell-Pins:** nur `python3 scripts/rebaseline.py --reason "<konkreter Grund>"`. Ein
Re-Pin ohne `--reason` ist ein Planverstoß; ein Diff außerhalb
`.meta-config/generated-file-hashes.json`/`tests/fixtures/ac01-baseline/hashes.json` bricht den Task ab
und wird zurückgenommen (R-6).

## Risiko und Blast Radius

- **R-1 — Klemme vs. `tier-overrides`/`model-overrides` (Vorrangbruch, AC-4).** Die Klemme sitzt
  zwischen Rollen-Default und Preset; rutscht sie über den `tier-overrides`-Block (`:566-572`), gewinnt
  plötzlich die Klammer. Minderung: Einfügepunkt explizit **nach** dem Override-Block und **vor**
  `base_tier` (`:596`), Guard auf `explicit_override` **und** `role not in tier_overrides`, eigene
  Vorrangmatrix in S2-T1 Schritt 3 (fünf Fälle, inkl. Override **außerhalb** der Klammer).
- **R-2 — Opt-in ohne `model_range` (AC-1, Rev. 3).** Ein versehentlich aktiver Default (Framework-
  Tabelle in `role-defaults.yaml`) würde jedes Projekt klemmen. Minderung: P1 (nur Kommentar, kein
  Schlüssel), AC-1-Tests in S1-T2/S2-T1/S3-T1, `sync.py --check` = 0 Aktionen als Scheiben-Gate. **Rev. 3:**
  AC-1 verlangt keine literal byte-identischen Render-Artefakte mehr, sondern „keine
  `model_range`-bedingte Änderung" mit den zwei benannten Ausnahmen (§4-Absatz, Template-Versionszeile —
  beide S3-T1, Sonderfall unten R-6).
- **R-3 — Doppeltes Tier-Vokabular (`provider_transform.py:85`).** `_KNOWN_TIER_TOKENS` dupliziert
  `_KNOWN_TIERS` (`tier_mapping.py:16`); eine neue Stufe oder ein Rename driftet still auseinander.
  Minderung: Drift-Guard-Test in S1-T1 (`_KNOWN_TIER_TOKENS == _KNOWN_TIERS`) macht jede Divergenz rot;
  die Konsolidierung selbst ist **Nicht-Ziel** und wird als eigenes Issue geführt (Offene Punkte 3).
- **R-4 — Dormantes `tier_override` (`delegation_syntax.py:629,644-668`, Policy
  `role-defaults.yaml:2690-2695`).** Die Klammer ist zur Laufzeit **prompt-durchgesetzt**, nicht
  code-erzwungen; ein Override außerhalb der Klammer bliebe möglich. Minderung: §4-Absatz verlangt
  Audit-Eintrag je Override (S3-T1), ADR benennt die Grenze; die Guardrail-Logik wird **nicht** geändert
  (OMR-Freeze `:25`, „dormant by design" `:644`). Kein Task dieses Plans weckt sie.
- **R-5 — Preset-Bounds/`ultra` (AC-5).** `ultra` existiert nur im Preset `Normal`
  (`tier-presets.yaml:32-67`); eine Klammer mit `ultra` unter `Cheap` hätte keinen auflösbaren Tier.
  Minderung: Normalisierung nach innen vor dem Klemmen (P3), leere Klammer → kein Klemmen +
  `model-range.preset-gap` (S2-T2), Empfehlungstabelle ohne `ultra` (maschinell geprüft, S1-T1).
- **R-6 — Hash-/AC01-Churn (Spec `:112`).** Der §4-Absatz ändert das gerenderte
  `orchestrator.md`, **unabhängig** vom Opt-in — und die `conventions`-Pflicht hebt die Template-`version`
  `8.18.0` → `8.19.0`. Minderung: eigener Re-Pin-Schritt **mit** `--reason` (S3-T1 Schritt 5), Diff-Gate
  nur auf die zwei Hash-Dateien, `--check` = 0 Aktionen danach.
  **Rev. 3 — entschieden (User, Option A, 2026-12-14):** Der in R-6 erkannte Widerspruch zu AC-1
  („byte-identisch ohne Schlüssel") ist damit aufgelöst, dass AC-1 präzisiert wurde: §4-Absatz und
  Template-Versionszeile sind die **einzigen zulässigen Deltas**, jeder weitere Diff bleibt ein Fehler.
  Die Entscheidung wird hier historisch festgehalten, nicht gelöscht.
- **R-7 — Schema vs. Validator divergieren.** `jsonschema` ist optional (`config.py:139`), Schema-Prüfung
  warning-only (`:1369-1372`); zwei Wahrheiten würden auseinanderlaufen. Minderung: Validator ist
  autoritativ (P4), Schema-Tier-Enum wird im Test gegen `_KNOWN_TIERS` verglichen (S1-T2 Schritt 2).
- **R-8 — Unbekannter Top-Level-Key.** Ohne Schema-Property meldet
  `consistency/config_unknown_keys.py` den neuen Schlüssel. Minderung: Schema-Property in S1-T2 **vor**
  dem ersten `--validate`-Lauf; eigener Schritt im Task.
- **R-9 — 39 `resolve_model(`-Aufrufstellen.** Eine Signaturänderung würde `provider_transform.py`,
  `viz.py`, `delegation_syntax.py` und sechs Testmodule berühren. Minderung: P5 verbietet die
  Parameter-Erweiterung; `tests/test_provider_agnostic_dispatch.py:322` bleibt unverändert grün.

## Nicht-Ziele

- **Keine OMR-Änderung:** §4a, `ORCH_MODEL_POOL_BLOCK`, `_validate_model_routing`,
  `resolve_routing_scope`, `resolve_model_collectors`, `ignore-*`-Semantik bleiben unberührt (#1501 ist
  `complete`, `:25` friert die `tier_override`-Semantik ein).
- **Keine neue Tier-Stufe, keine Änderung der Tier-Leiter:** `_TIER_SEQUENCE`/`_KNOWN_TIERS` (`:16-17`),
  `config/tier-presets.yaml`, `ai-providers.yaml`-`model-tiers` und `model-aliases` bleiben byte-gleich.
- **Kein LLM-Call und kein Estimator zur Laufzeit:** die Klammer ist eine Konfigurationsregel, keine
  Klassifikation; `effort-estimator` bleibt Tie-Breaker der Rollenwahl (§4 `:157`), nicht der
  Modellwahl.
- **Keine Per-Rollen-Klammen** (P1) und keine Klammer-Einträge in `role-defaults.yaml`.
- **Keine Änderung an `scripts/lib/context.py`, `config/ai-providers.yaml`,
  `config/provider-capabilities.yaml`** (Spec `:34`).
- **Keine `tier_override`-Guardrail-Erweiterung** und kein Wecken der dormanten Referenzimplementierung
  (OMR-Abgrenzung, R-4).
- **Keine Konsolidierung `provider_transform.py:85`** (eigenes Issue, Offene Punkte 3).
- **Kein neuer Persistenz-Store, keine neue Datei durch die Fähigkeit selbst** (Spec `:92`); nur der
  bestehende Hash-Re-Pin.
- **#960 wird nicht geschlossen** (Spec `:36`); keine Closing-Keywords in Commits/PRs.
- **Keine Implementierung durch diesen Plan:** er ändert außer sich selbst keine Datei — kein Commit,
  kein Push, kein PR, kein `gh`.

## Offene Punkte

1. **#960-Wortlaut (Spec OQ-5, `:111`).** Der Issue-Text lag im Checkout nicht vor; die sechs Spec-ACs
   sind Plan-Task-16-Ableitungen. Weicht der Issue-Wortlaut ab, ist das ein Re-Plan (Gate 3), kein
   Nachbessern.
2. **Schlüsselname `model_range` vs. `model-range`.** P1 entscheidet Spec-verbatim. Will der Reviewer die
   kebab-case-Konvention, ist das ein **Spec-Amendment** mit anschließendem Rename in vier Dateien
   (Schema, Validator, Resolver, Test) — nicht stilles Umbenennen.
3. **`provider_transform.py:85`-Konsolidierung.** Der Drift-Guard (S1-T1) verhindert stilles Auseinander-
   laufen; das Zusammenlegen von `_KNOWN_TIER_TOKENS` auf `_KNOWN_TIERS` bleibt ein eigenes Issue, weil
   es `provider_transform.py` (3 `resolve_model`-Aufrufe, 400+ Zeilen Umfeld) berührt und nicht zu #960
   gehört.
4. **Doku-Index und Knowledge-Wiki.** Dieser Plan schreibt **nur sich selbst**; die Plan-Zeile in
   `docs/INDEX.md`, der ADR-Eintrag und die Knowledge-Engine-Einträge (`knowledge/wiki/index.md`,
   `knowledge/wiki/log.md`, Domäne `internal-docs`) werden in S3-T3 bzw. vom Orchestrator/Documenter
   nachgezogen.
5. **Spec-Traceability.** Mit diesem Plan verschwindet die Warnung „Spec ohne Plan" (`spec_plan.py`,
   WARNING, rc-neutral) — sie ist kein Task, sondern ein Nebeneffekt der Persistenz.

## Self-Review (Spec ↔ Task ↔ Acceptance)

Die Spec trägt **sechs** nummerierte ACs (`:98-103`); die Auftragsnotiz nennt „AC 1–8". Deshalb sind
AC-7/AC-8 hier **plan-abgeleitet** (Spec verlangt ADR, `:113`, und einen nachvollziehbaren Abschluss) und
als solche markiert, nicht als Spec-ACs ausgegeben.

**AC-1 in der Fassung Rev. 3 (User-Entscheidung Option A, 2026-12-14).** Die Spec-AC-1 fordert keine
literal byte-identischen Render-Artefakte ohne `model_range`; sie fordert **keine `model_range`-bedingte**
Änderung und benennt zwei zulässige Deltas: den dokumentierenden §4-Absatz im Orchestrator und die daraus
folgende Template-Versionszeile (`conventions`-Pflicht). Beide liegen in S3-T1 und werden dort als
Ausnahmen explizit getestet (S3-T1 Step 1c + Anmerkung). Kein anderer AC wurde umnummeriert; P1–P5 sind
unverändert.

| AC | Quelle | IC | Task(s) | Nachweis |
|---|---|---|---|---|
| AC-1 Opt-in (Rev. 3) | Spec `:99` (präzisiert) | IC-1..IC-6 | S1-T2, S2-T1, S3-T1 | kein aktiver Default (P1), `--check` 0 Aktionen; S3-T1-Render-Diff **nur** im §4-Absatz und in der Template-Versionszeile (beide im Test explizit als Ausnahme benannt), jeder weitere Diff = Fehler |
| AC-2 `min <= max` | Spec `:99` | IC-2, IC-3 | S1-T1, S1-T2 | `model-range.min-above-max` mit Größenangabe; `min == max` akzeptiert |
| AC-3 Monotonie | Spec `:100` | IC-1, IC-2, IC-3 | S1-T1, S1-T2 | `MODEL_RANGE_DEFAULT` monoton (Test), `model-range.non-monotone`, über Teilmenge |
| AC-4 `tier_override`-Vorrang | Spec `:101` | IC-3, IC-4 | S2-T1, S3-T1 | Vorrangmatrix (5 Fälle), §4-Absatz mit Audit-Pflicht |
| AC-5 Klammerung | Spec `:102` | IC-1, IC-4, IC-6 | S1-T1, S2-T1, S2-T2, S3-T1 | Clamp-Matrix, Preset-Normalisierung, `model-range.preset-gap` |
| AC-6 Integration/Artefakte | Spec `:103` | IC-5, IC-2 | S1-T2, S2-T2, S3-T1 | `--validate`/`--check` rc 0, Re-Pin mit `--reason`, OMR-Codes unverändert |
| AC-7 ADR (P1–P5) | plan-abgeleitet (Spec `:113`) | — | S3-T2 | ADR 0010 mit Alternative + Konsequenz je Entscheidung |
| AC-8 Doku/CHANGELOG/Index | plan-abgeleitet (Spec `:36`) | — | S3-T3 | CHANGELOG nennt Opt-in und „#960 bleibt offen"; Index-Zähler konsistent |

**Datei-Abdeckung (14/14 + 1 generiert).** S1: `scripts/lib/tier_mapping.py` (S1-T1),
`scripts/lib/config.py` (S1-T2), `config/project-config.schema.json` (S1-T2),
`config/role-defaults.yaml` (S1-T2), `tests/test_model_range_config.py` (S1-T1, S1-T2 additiv).
S2: `scripts/lib/model_resolution.py` (S2-T1), `tests/test_model_range_resolution.py` (S2-T1),
`scripts/lib/consistency/model_routing.py` (S2-T2), `tests/test_model_range_consistency.py` (S2-T2).
S3: `agents/1-generic/orchestrator.md` (S3-T1), `tests/test_model_range_render.py` (S3-T1),
`.meta-config/generated-file-hashes.json` (S3-T1, generiert), `docs/adr/0010-model-range-tier-clamp.md`
(S3-T2), `CHANGELOG.md` (S3-T3), `docs/INDEX.md` (S3-T3).

**Ownership-Disziplin.** `tests/test_model_range_config.py` gehört S1-T1; S1-T2 ergänzt dort additiv und
ist **sequenziell** (`Depends on: S1-T1`), keine Parallelgruppe über dieselbe Datei. Die einzige
Parallelgruppe ist **PG-S2-A** {S2-T2, S3-T2} (disjunkte Dateiliste: `consistency/model_routing.py` +
Consistency-Test vs. ADR). `config.py` ist nach S1-T2 für keinen weiteren Task geöffnet,
`agents/1-generic/orchestrator.md` ausschließlich für S3-T1.

**Verbleibende Vorbehalte.** Gate 1 (Plan-Approval) ist **erfüllt** (`APPROVED (2026-12-14)`); die
Tasks sind ab Freigabe startfähig. Gate 2 ist
mit P1–P5 geschlossen, Gate 3 bleibt als Quellenlücke benannt, Gate 4 regelt den einzigen Hash-Re-Pin.
Alle Zeilenanker wurden am 2026-12-14 gegen `main @ 1998619e` gemessen; die Spec-Anker `87564958` sind
durch die `roles.py`-Aufteilung (Issue #1556) überholt und hier korrigiert genannt.
