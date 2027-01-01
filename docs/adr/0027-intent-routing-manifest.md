# ADR 0027: Intent-Routing-Manifest — eigene Datei `config/routing/manifest.yaml`

- Status: Accepted
- Datum: 2027-01-01
- Spec: `docs/specs/2026-12-31-intent-routing-manifest-spec.md` (`spec-id: SPEC-intent-routing-manifest`, APPROVED 2027-01-01, DECISION 1, IC-2…IC-8, IC-10, AC-13, AC-14)
- Plan: `docs/plans/2027-01-01-intent-routing-stage-2-plan.md` (APPROVED 2027-01-01, Etappe 2)
- Übersicht: `docs/plans/2027-01-01-intent-routing-stages-2-9-overview-plan.md`
- Nummern-Vorgänger: `docs/adr/0026-user-approved-release-command-main-chat.md` (0015 ist für die Complexity-Spec reserviert)

## Kontext

Die Routing-Angaben des Frameworks lagen verstreut in `config/role-defaults.yaml`
(`roles.<r>.routing_patterns.keywords`/`.examples`, `roles.<r>.routing.priority`, `roles.<r>.routing.intents`)
und in einer eigenen kleinen Datei `config/routing/intents.yaml` für das Intent-Vokabular.
`config/role-defaults.yaml` hat über 3.000 Zeilen; wer wissen wollte, wofür eine Rolle zuständig ist,
musste zwischen Rechten, Handoff-Metadaten und Modellfeldern danach suchen. Regeln für Dateien und
Größen hätten in diesem Register keinen natürlichen Platz. `not_for` gab es als Feld noch nicht.

Damit standen drei Fragen im Raum: wo die Zuständigkeits-Felder liegen, welche Felder dort liegen und
wie ein Feld am falschen Ort auffällt.

## Optionen

- **A — Eigene Datei `config/routing/manifest.yaml`.** Sie enthält das Intent-Vokabular (`intents`)
  und je Rolle die Zuständigkeits-Felder (`roles.<r>`). Pro: eine Datei zum Öffnen, Prüfen und
  Bearbeiten, Überblick über alle Rollen an einer Stelle, Platz für die späteren Gruppen der Spec
  (`selections`, `path-groups`, `complexity`). Contra: eine neue Keyword-Rolle braucht einen zweiten
  Eintrag; ein Lint muss einen fehlenden Eintrag melden.
- **B — Im Rollenregister bei der Rolle (`config/role-defaults.yaml`).** Verworfen: kein Überblick in
  einer Datei mit über 3.000 Zeilen, und Regeln für Dateien und Größen hätten dort keinen natürlichen
  Platz.
- **C — Eine Datei je Rolle.** Verworfen: rund 100 Dateien und kein Überblick.

## Entscheidung

Option **A** wird umgesetzt (Nutzerentscheidung der Spec, DECISION 1).

- **Ort der Felder, je Feld genau einer.** In `config/routing/manifest.yaml` → `roles.<r>` stehen
  `triggers`, `examples`, `not_for`, `priority`, `intents`; dazu `intents` als Vokabular und `schema`
  (Wert `1`). In `config/role-defaults.yaml` → `roles.<r>.routing` bleiben `addressability`,
  `name_only_reason`, `orchestrator_only`, `size_class`, `direct_dispatch*` und `parallel`.
  Begründung für die Rechte- und Modellfelder: `runtime_gate.py`, `active_set.py` und
  `model_resolution.py` lesen sie aus dem Rollenregister; ein Umzug würde Dispatch-Rechte gefährden,
  ohne dem Routing zu nützen.
- **Lader als Blattmodul.** `scripts/lib/routing_source.py` exportiert `MANIFEST_FILE`,
  `SCHEMA_VERSION`, `MANIFEST_FIELDS`, `load_routing_manifest`, `load_routed_roles` und
  `manifest_location_findings`; es importiert nur `.io` und `.role_config` (kein Importzyklus auf
  Modulebene). `load_routed_roles` mischt die Manifest-Felder in `roles.<r>.routing`.
- **Ortprüfung als Lint.** `manifest_location_findings` meldet je Feld am falschen Ort und je
  Keyword-Rolle ohne Manifest-Eintrag einen Befund; der Resolver gibt ihn als `routing.field-not-allowed`,
  `routing.unknown-role` oder `routing.missing-entry` aus. Ein unbekanntes Feld im Manifest-Eintrag
  ist ebenso ein Befund.
- **Ein Intent-Vokabular.** `config/routing/intents.yaml` geht im Manifest auf und wird gelöscht
  (16 Intents).
- **Projekt-Overrides bleiben eine Liste.** In `routing-overrides.roles.<r>` stehen weiterhin alle
  Felder einer Rolle beisammen; der Override-Schlüssel `not_for` kommt hinzu.
- **Reihenfolge bei `size_class`.** `routing-overrides.roles.<r>.size_class` gewinnt vor dem alten
  `routing.roles.<r>.size_class`; das alte Feld ist mit `config.deprecated-key` als veraltet markiert
  und blockiert kein Speichern.

In Etappe 2 trägt das Manifest `schema`, `intents` und `roles`. Die weiteren in der Spec genannten
Gruppen (`selections`, `path-groups`, `complexity`) folgen in späteren Etappen der Spec.

## Konsequenzen

- **Ein Ort für Zuständigkeiten.** Wer eine Rolle sucht, öffnet eine Datei; ein neuer Eintrag in
  `config/role-defaults.yaml` mit `addressability: keyword` braucht einen zweiten Eintrag im Manifest,
  sonst meldet der Lint `routing.missing-entry`.
- **Kein stiller Verlust.** Der Umzug ändert keine erzeugte Datei: `tests/fixtures/ac01-baseline`
  bleibt bitgleich, Ausnahme sind die Kopien der geänderten Konventionsregel
  (`rules/2-platform/agent-meta-conventions.md`) beim Sync. Der Unterschied vor/nach dem Umzug ist
  über alle 104 Rollen verglichen (16 Intents, reine Umbenennung der Sprachschlüssel
  `Deutsch`/`English` → `de`/`en`, 0 Unterschiede nach Normalisierung).
- **Leser.** `delegation_table`, `hermes_plugin`, `hermes_export`, `consistency/active_set_refs`,
  `gen_role_routing_eval_catalog`, `admin-server` und `routing_manifest` lesen die Felder aus
  `load_routed_roles` oder dem `RoutingModel`; `routing_patterns` wird nur noch als Altform für
  Projektrollen gelesen.
- **Warnung bei zu langen Zeilen.** `routing.budget` meldet eine mittlere Routing-Zeile über 140
  Bytes und nennt die fünf längsten Rollen; gekürzt wird nichts.
- **Risiko:** `config/role-defaults.yaml` und `config/routing/manifest.yaml` müssen zusammenpassen;
  ein Umzug einer Rolle nur in einer der beiden Dateien fällt über die Ortprüfung und die
  Vollständigkeits-Tests auf.
- **Rückweg:** Git-Revert des PR. Wer danach schon `routing-overrides.roles.<r>.not_for` nutzt, muss
  den Schlüssel entfernen.
