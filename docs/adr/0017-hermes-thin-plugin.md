# ADR 0017: Dünnes Hermes-Plugin — JSON-Manifest als einzige Datenquelle, Fail-loud-Guard

- Status: Accepted (Gate 1, 2026-12-20)
- Datum: 2026-12-20 (Entscheidung; niedergeschrieben 2026-12-21)
- Issue: #800, #527
- Spec: `docs/specs/2026-12-15-hermes-plugin-and-provider-spec.md` (`spec-id: SPEC-hermes-plugin-provider`, APPROVED 2026-12-20; IC-3, IC-11, IC-14, AC-7)
- Plan: `docs/plans/2026-12-15-hermes-plugin-and-provider-plan.md` (APPROVED 2026-12-20; Gate 3, Task `W0a-T0`, Umsetzung `W0b-T3`/`W0b-T4`)
- Concept: `docs/concepts/2026-12-14-hermes-plugin-and-provider-concept.md` (`concept-id: CONCEPT-hermes-plugin-provider`, Rev. 6; H2, O4, O9, O11, O16, O17, §6b/§6c)
- Vorgänger: `docs/adr/0016-hermes-provider-target.md` (Provider-Eintrag), `docs/adr/0010-model-range-tier-clamp.md`
- Nummern-Historie: geplant als **0014** (Plan Rev. 1), im Plan Rev. 2 (2026-12-19) auf **0017** umnummeriert

## Kontext

Der Sync erzeugt heute Provider-Artefakte (Agents, Rules, Commands, Plugin-Export für Antigravity)
und kann Personas neutralisiert als Standalone rendern (`scripts/lib/standalone.py::render_standalone_agent`).
Hermes lädt Plugins als Python-Paket über `spec_from_file_location(manifest.path)` und ruft
`register = getattr(module, "register", None)` → `register(ctx)` auf (`[Q]`, hermes-agent `6cef38a0`,
`hermes_cli/plugins_loader.py:743-748,943-975`).

Zwei Versuchungen sind teuer:

1. **Dickes Plugin (B1):** Das Plugin rendert zur Laufzeit selbst aus Templates/Configs bzw. ruft
   `sync.py` auf. Damit läge ein zweiter Render-Pfad im Hermes-Prozess — mit PyYAML-Zwang
   (Runtime-Ausnahme ADR 0001 gilt nur für Sync/Test), doppelter Neutralisierungslogik, eigenem
   Trust-/Blast-Radius und der Gefahr, dass Plugin- und Standalone-Persona auseinanderlaufen (R16).
2. **Vertrauen in `requires_hermes`:** Das Hermes-Gate ist **fail-open** — eine unbekannte oder
   unparsebare laufende Version passiert die Schranke (`[Q]`, `hermes_cli/plugins_manifest.py:489-513`,
   `plugins_cmd_catalog.py:335-355`; Katalog-Kommentar „an unknown version never blocks"). Wer sich
   nur auf `requires_hermes: ">=0.23.6"` verlässt, registriert auf einem unbekannten Stand blind
   Seams (R22).

Der Concept-Entscheid **H2** (dünnes Plugin) und **O16** (JSON-Manifest) sowie **O9/O17**
(`>=0.23.6` plus Fail-loud) sind in der Spec als IC-3/IC-11/IC-14 konkretisiert.

## Entscheidung

1. **D1 — Der Sync erzeugt das Plugin vollständig als Daten.** `scripts/lib/hermes_plugin.py`
   berechnet die Soll-Dateien in-memory (`desired_hermes_plugin_files`) und reconciled sie managed
   (`plugin.yaml`, `__init__.py`, `hermes-plugin-manifest.json`, `.agent-meta-managed`,
   `roles/agent-meta-<role>/SKILL.md` + `references/persona.md`, optionale Feature-Referenzen).
   **Begründung:** Rendern, Neutralisieren und Pfad-Containment bleiben an genau einer Stelle
   (Sync, `[REPO]`-getestet); Antigravity-Export liefert das bewährte Muster.
   **Konsequenz:** Das Plugin enthält keinen Generator; die erzeugte Dateimenge ist stabil und
   byte-deterministisch.

2. **D2 — Das JSON-Manifest ist die einzige Datenquelle des Plugins.** Das Plugin liest
   ausschließlich `hermes-plugin-manifest.json` (stdlib `json`): `format`,
   `format-version` (Major 1), `name`, `version`, `content-hash`, `files[]`, `skills`, `routes`,
   `flags` und (W1) `commands`. **Kein YAML, keine Config, keine Template-Lektüre, kein
   `sync.py`-Aufruf, kein Netzwerk, kein Schreibzugriff.**
   **Begründung:** JSON ist stdlib-lesbar und vermeidet den PyYAML-Zwang in der Hermes-Runtime;
   die Legacy-`manifest.yaml` (`hermes-skillpack` `0.1.0`) bleibt ausschließlich Sache von
   `hermes_export.py` (O4/O16).
   **Konsequenz:** Das Manifest wird zum Kompatibilitätsvertrag; additive Felder nur mit gleicher
   Major-Version (Minor `1.1.0` in W1, `1.2.0` in W2).

3. **D3 — `register(ctx)` registriert nur quelltext-belegte Seams.** Rollen-Skills über
   `ctx.register_skill(name, path, description)` (`[Q]`, `plugins_content.py:32-67`),
   Delegation-Routen über `ctx.register_delegation_provider(provider)` (`[Q]`,
   `plugins_context.py:974-975`, `plugins_registrars.py:87-92`); Commands
   (`register_command`/`register_cli_command`) erst in W1 hinter `hermes-plugin-commands`. Keine
   erfundenen Seams, keine Registrierung von Rules/Hooks/MCP in W0b (dort nur Datenexport).
   **Begründung:** Spec-Global-Constraint „keine erfundenen Hermes-APIs"; nicht belegte Seams wären
   ein Blindflug gegen eine fremde Runtime.
   **Konsequenz:** W0b-Registrierung ist auf Skills + Routen begrenzt; jede Erweiterung braucht
   Beleg + O19.

4. **D4 — Fail-loud-Guard in `register(ctx)` statt Vertrauen in `requires_hermes`.** Reihenfolge
   **vor** jeder Registrierung: (a) Versions-Guard über `running_hermes_version()`/`version_info`,
   parst `M.m.p` (optional `v`), `"unknown"`/unparsebar/`< 0.23.6` ⇒ `HermesPluginGuardError`;
   (b) Seam-Guard: benötigte `ctx`-Attribute müssen callable sein; (c) Manifest-Guard: Format,
   Major-Version, Name, Pflichtfelder, `files[]`-Hashes, `content-hash`, Pfad-Containment.
   `requires_hermes: ">=0.23.6"` bleibt zusätzlich im `plugin.yaml`.
   **Begründung:** das Hermes-Gate ist fail-open (siehe Kontext); der Guard ist die einzige Schranke
   gegen Registrierung auf unbekanntem/zu altem Stand (O9/O17, AC-7).
   **Konsequenz:** ein Guard-Fehler ist nicht per Flag abschaltbar — nur durch Installations-,
   Versions- oder Manifest-Korrektur; Fehlermeldungen nennen Ursache ohne Secrets.

5. **D5 — Failure-Isolation pro Registrierung, kein Teilzustand.** Jede Einzelregistrierung liegt in
   eigenem `try/except`; ein Fehler wird sichtbar geloggt und hinterlässt keine halbe Registrierung.
   Ein defektes Manifest oder eine Plugin-Exception darf den Hermes-Start nicht in einen
   unkontrollierten Zustand bringen.
   **Begründung:** §6c/R14; Hermes-Verhalten bei Plugin-Exception ist Runtime-ungeprüft.
   **Konsequenz:** Fehler sind laut und lokal; wie Hermes auf eine Exception reagiert, misst O19/P2.

6. **D6 — Persona aus `render_standalone_agent` in getrenntem Render-Kontext.** `references/persona.md`
   entsteht über `render_standalone_agent(role, agent_meta_root)`; die bestehenden Neutralisierungen
   (`_ORCHESTRATION_FALLBACKS`, `_CONDITIONAL_FALSE_FLAGS`) bleiben unverändert. Plugin-spezifische
   Zusatzblöcke nur hinter eigenen W1-Flags; sonst ist die Plugin-Persona byte-gleich zur
   Standalone-Persona.
   **Begründung:** ein zweiter Render-Pfad würde Golden-Drift und Dual-Render-Abweichungen erzeugen
   (R1/R16, AC-16); `standalone/agents/**` bleibt unberührt.
   **Konsequenz:** Dual-Render-Gleichheit ist testbar; W1-Zusätze sind explizit opt-in.

## Konsequenzen

- **Dünn und lesbar:** das Plugin ist eine kleine Registrierungsschale plus Daten; kein
  PyYAML-Import, keine Template-Abhängigkeit, kein Netzwerk im Hermes-Prozess.
- **Vertragsbindung:** `format-version` (Major) ist die Kompatibilitätsgrenze; unbekannter Major,
  fehlendes Manifest, Hash-Mismatch und Pfad-Escape führen zu **null** Registrierungen (fail-closed).
- **Sichtbare Fehler:** zu alte/unbekannte Hermes-Version und fehlende Seams brechen laut ab
  (`HermesPluginGuardError`), statt still zu degradieren; der Preis ist, dass ein fehlerhaft
  installiertes Plugin sichtbar stört statt unbemerkt zu schweigen.
- **Kein Ersatz für O19:** Exception-/Deadline-Verhalten der laufenden Hermes-Installation bleibt
  `[R-O19]`; der Guard wird gegen Fake-`ctx`/Fixture-Manifeste getestet (AC-7).
- **Legacy unberührt:** `hermes_export.py`-CLI, Layout und `manifest.yaml` bleiben unverändert (O4).

## Alternativen

1. **Dickes Plugin (B1), das selbst generiert oder `sync.py` aufruft.** Verworfen: zweiter
   Render-Pfad, PyYAML-Zwang in der Runtime, Trust-/Blast-Radius im Hermes-Prozess, Drift zur
   Standalone-Persona (R1/R16).
2. **YAML-Manifest im Plugin.** Verworfen: erzwänge einen YAML-Parser in der Hermes-Runtime
   (O16 entschieden JSON); Legacy-YAML bleibt auf `hermes_export.py` beschränkt.
3. **Nur `requires_hermes` als Schranke.** Verworfen: das Gate ist fail-open belegt; eine
   unbekannte Version würde registrieren (R22).
4. **Plugin liest Projekt-Config/Templates direkt.** Verworfen: Cross-Root-Lesen, zweite
   Wahrheit, keine Hash-Provenienz; bricht die „Manifest ist einzige Datenquelle"-Regel.
5. **Fail-open mit Warnung (Plugin lädt trotz Guard-Verstoß).** Verworfen: widerspricht O9/O17 und
   AC-7; ein stiller Fallback wäre im Betrieb unsichtbar.

## Offene Runtime-Fragen

- **O19 / P2:** Aufrufreihenfolge, Exception- und Load-Deadline-Verhalten von `register(ctx)` in
  einer laufenden Installation (`[R-O19]`); P4 misst das Guard-Verhalten an einem Fixture.
- **O19 / P3:** `plugin.yaml`-Pflichtfelder und das fail-open-Verhalten des Gates sind
  quelltext-belegt, aber nicht runtime-bestätigt; ein `kind`-Feld ist `[R-O19]`-offen (Spec IC-14).
- **O19 / P8:** W1-Seams (`register_command`/`register_cli_command`) und Dashboard-Mount sind hier
  nur als spätere Erweiterung genannt, nicht Teil dieses ADR-Entscheids.
- **Nicht belegt:** ob Hermes Plugin-Exceptions beim Start isoliert; das ADR fordert Isolation im
  Plugin, nicht im Host.

## Verweise

- Spec: `docs/specs/2026-12-15-hermes-plugin-and-provider-spec.md` — IC-3, IC-11, IC-14, AC-7, §3
- Plan: `docs/plans/2026-12-15-hermes-plugin-and-provider-plan.md` — `W0a-T0`, `W0b-T3`, `W0b-T4`
- Concept: `docs/concepts/2026-12-14-hermes-plugin-and-provider-concept.md` — H2, O4, O9, O11, O16, O17, §6b/§6c
- Evidenz: `docs/analysis/evidence/2026-12-14-hermes-source-probe.md`, `…-logs/INDEX.md`
- Runbook: `docs/analysis/runbooks/hermes-o19-runtime-probe.md` (P2–P4)
- Verwandt: `docs/adr/0016-hermes-provider-target.md`, `docs/adr/0020-hermes-plugin-install-contract.md`
