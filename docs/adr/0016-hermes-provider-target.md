# ADR 0016: Hermes als opt-in Provider-Target — vier Registries, PAL-Profil §6a, strikt bool

- Status: Accepted (Gate 1, 2026-12-20)
- Datum: 2026-12-20 (Entscheidung; niedergeschrieben 2026-12-21)
- Issue: #800, #527
- Spec: `docs/specs/2026-12-15-hermes-plugin-and-provider-spec.md` (`spec-id: SPEC-hermes-plugin-provider`, APPROVED 2026-12-20; IC-1, AC-2, AC-3)
- Plan: `docs/plans/2026-12-15-hermes-plugin-and-provider-plan.md` (APPROVED 2026-12-20; Gate 3, Task `W0a-T0`, Umsetzung `W0b-T1`/`W0b-T2`)
- Concept: `docs/concepts/2026-12-14-hermes-plugin-and-provider-concept.md` (`concept-id: CONCEPT-hermes-plugin-provider`, Rev. 6; H1, O1, O14, O18, §6a)
- Vorgänger: `docs/adr/0010-model-range-tier-clamp.md`, `docs/adr/0014-project-roles.md`
- Nummern-Historie: geplant als **0013** (Plan Rev. 1), im Plan Rev. 2 (2026-12-19) auf **0016** umnummeriert, weil 0013–0015 vergeben bzw. reserviert sind

## Kontext

Hermes ist heute ausschließlich über den Offline-Export `scripts/hermes_export.py` erreichbar
(Legacy-Skillpack, additiv-only). In `config/ai-providers.yaml` und den drei PAL-Dateien
(`provider-capabilities.yaml`, `provider-bootstrap.yaml`, `delegation-syntax.yaml`) fehlt Hermes
vollständig; die Provider-Validierung ist fail-closed (`scripts/lib/config.py:1479-1509`) und der
Drei-Datei-Invariant verlangt für jeden registrierten Provider alle drei PAL-Dateien
(`tests/test_provider_three_file_invariant.py:37-41`). Ohne Registry-Eintrag kann Hermes keine
Rollen, Skills, Rules oder Routen aus `ActiveSet` erhalten und ist kein Provider-Target im Sinne
des Frameworks.

Gleichzeitig ist jeder Registry-Eintrag ein globaler Eingriff: `tests/conftest.py::ALL_PROVIDERS`,
IC-09-Key-Pins, Topologie-Snapshots und die Provider-Matrix laufen über **alle** registrierten
Namen. Ein zehnter Provider verändert Zählwerte (u. a. AC-16: 40 → 44 Zellen, 25/15 → 25/19) und
muss deshalb strikt opt-in und ohne Opt-in byte-invariant bleiben (AC-1).

Der Concept-Entscheid **O14** (2026-12-14) hat das PAL-Profil §6a verbindlich übernommen; die
Spec konkretisiert es in IC-1. Die Werte sind **konservative Deklarationen**, keine verifizierten
Hermes-Capabilities: `false`/`UNVERIFIED`/`[]` überall dort, wo die Laufzeit nicht belegt ist.

## Entscheidung

1. **D1 — Ein Provider-Eintrag in vier Dateien plus Schema-Enum.** Hermes wird als regulärer
   Provider registriert: `providers.Hermes` in `config/ai-providers.yaml`, `capabilities.Hermes`,
   `bootstrap.Hermes`, `delegation_syntax.Hermes` in den drei PAL-Dateien, plus `Hermes` in den drei
   Enum-Knoten von `config/project-config.schema.json` (regeneriert über
   `scripts/lib/schema.py::update_providers_enum`, nicht handgeschrieben).
   **Begründung:** nur so greifen fail-closed-Validierung, Drei-Datei-Invariant, `ActiveSet` und
   der bestehende Provider-Loop; ein Sonderziel neben der Registry wäre ein zweiter Pfad.
   **Konsequenz:** Hermes ist ein normaler Provider mit allen Invarianten — kein Sonderfall im Code.

2. **D2 — Strikt opt-in, Default `false`, Byte-Invarianz ohne Opt-in.** Alle Hermes-Flags sind
   strikt bool und default `false` (`hermes-plugin-export` als Master, `hermes-plugin-skills`,
   `hermes-plugin-routes`, in W0b zusätzlich `hermes-plugin-rules`, `hermes-plugin-hooks`,
   `hermes-plugin-mcp`, `hermes-plugin-project-config`, in W1 `hermes-plugin-commands`). Ohne
   Opt-in entsteht keine Datei und kein `.hermes/plugins`-Verzeichnis; `sync.py`/`sync.py --check`
   bleiben byte-identisch (AC-1).
   **Begründung:** `provider_capability_flag_enabled` liest strikt bool und fällt bei Nicht-Bool
   fail-safe auf `false` zurück (`scripts/lib/providers.py:908-916`); die Provider-Matrix ist
   global, also darf ein neuer Eintrag kein Bestandsprojekt verändern.
   **Konsequenz:** Rollback ist der Default-Zustand; Aktivierung ist eine explizite Projektentscheidung.

3. **D3 — PAL-Profil §6a wird konservativ übernommen, ohne Modell-IDs.** Providerweite Werte
   (`skills: false`, `artifact-validation: true`/`reason: null`, `mcp-remote-transport: "url"`,
   `subagent_dispatch: false`, `parallel_execution: false`, `runtime_gate: advisory`,
   `fanout_mechanism: sequential-fallback`, …), die vier Topologie-Strukturen
   (`topology_support`/`topology_degrade`/`orchestrator_instances`/`topology_verified_state`), die
   IC-09-Pflichtkeys (`skills_discovery_dirs: [".hermes/plugins/agent-meta/roles"]`,
   `surface_verified_state` alle `UNVERIFIED`) und `plugin_dir: .hermes/plugins` werden exakt nach
   §6a gesetzt. Keine Modell-ID, kein Provider-Modellname im Hermes-Block.
   **Begründung:** `true` + `UNVERIFIED` ist durch die Topologie-Invarianten verboten
   (`tests/test_topology_capability_invariant.py:89-114`); optimistische Werte würden Pin-Tests
   grün machen, ohne etwas zu belegen (Risiko R15 „false verified").
   **Konsequenz:** Hermes ist ein Provider mit deklariert niedriger Capability; jede spätere
   Hochstufung ist eine bewusste PAL-Änderung mit Reblessung.

4. **D4 — Test-Inventar und Pin-Rebaseline sind ein eigener Slice, keine Nebenarbeit.** `W0b-T1`
   schreibt den PAL-Eintrag samt `tests/test_hermes_provider_pal.py`; `W0b-T2` rebaselined die
   elf realen Pin-Dateien (`test_capability_keys_ic09.py` inkl. `"Hermes": False`,
   `tests/conftest.py::ALL_PROVIDERS` 10 Provider, `test_provider_three_file_invariant.py`,
   `test_provider_agnostic_dispatch.py`, `test_provider_config_contracts.py`,
   `test_subagent_controls.py`, `test_subagent_lifecycle_hooks.py`, `test_claude_hook_mechanics.py`,
   `test_topology_capability_invariant.py` 40 → 44 Zellen, `test_topology_probe_evidence.py`
   `PRE_P0_BASELINE` 36 → 40, `test_ask_user_capability.py`) — ohne Testabschwächung.
   **Begründung:** ein gemischter Slice würde rote Pin-Tests als „Kollateralschaden" behandeln;
   die Zählwerte sind belegte Verträge (AC-2/AC-16).
   **Konsequenz:** W0b-T1 darf vorübergehend rote Bestands-Pins hinterlassen, W0b-T2 schließt sie;
   der Plan verbietet ausdrücklich, Pins „nebenbei" zu ändern.

5. **D5 — Provider-agnostisch: Steuerung nur über Capability-Flags.** Kein
   `if provider == "Hermes"` und kein Provider-Literal im `scripts/lib/`-Code; die Verzweigung
   läuft ausschließlich über `provider_capability_flag_enabled` und Config-Keys.
   **Begründung:** Skill `provider-agnostic`; ein Namens-Branch wäre ein zweiter Pfad und würde
   jede künftige Provider-Erweiterung erneut anfassen.
   **Konsequenz:** Hermes verhält sich im Sync wie jeder andere Provider; Unterschiede sind Daten.

6. **D6 — Kein neuer Top-Level-Key in `.meta-config/project.yaml`.** Opt-in erfolgt über die
   bestehende `ai-providers`-Auswahl und die Framework-Flags; `plugin_dir` liegt als Koordinate in
   `config/ai-providers.yaml`.
   **Begründung:** Spec-Nicht-Ziel; ein neuer Projekt-Key würde Schema, Validierung, Fleet-Config
   und jede Doku berühren.
   **Konsequenz:** Projekte aktivieren Hermes wie jeden anderen Provider; kein Migrationsschritt.

## Konsequenzen

- **Byte-Invarianz:** ohne `Hermes` in `ai-providers` und ohne Flags bleibt jede Ausgabe
  byte-identisch; Goldens (`topology-golden`, `slimming-golden`, `compact-golden`, `ac01-baseline`)
  werden nicht re-baselined (AC-1).
- **Zehnter Provider:** `ALL_PROVIDERS`, IC-09- und Topologie-Pins zählen Hermes mit; die
  Rebaseline ist Teil des Schnitts (D4), nicht Nacharbeit.
- **Fail-closed bleibt fail-closed:** fehlt Hermes in einer der drei PAL-Dateien oder ist
  `agent-discovery: true` ohne Discovery-Block gesetzt, schlägt die Validierung fehl (AC-3).
- **Deklarierte Schwäche statt Scheinwahrheit:** Hermes startet als `false`/`UNVERIFIED`-Provider;
  welche PAL-Felder das Hermes-Verhalten tatsächlich treffen, ist Runtime-ungeprüft (`[R-O19]`).
- **Kein Opt-in-Default:** ein versehentliches Aktivieren ist ausgeschlossen (D2).

## Alternativen

1. **Status quo — nur `hermes_export.py`, kein Registry-Eintrag.** Verworfen: kein `ActiveSet`,
   keine Rules/Hooks/Commands, kein Rollen-Rendering über den Provider-Loop; #800 bliebe offen.
2. **Sonderziel neben der Provider-Registry (kein Provider-Eintrag).** Verworfen: umgeht
   fail-closed-`_validate_providers`, den Drei-Datei-Invariant und den bestehenden Provider-Loop —
   ein zweiter Render-/Discovery-Pfad mit eigenem Blast Radius.
3. **Opt-in default `true` oder automatische Aktivierung bei installiertem Hermes.** Verworfen:
   bricht AC-1 (Byte-Invarianz) für alle Bestandsprojekte und macht Sync-Ergebnisse
   host-abhängig; widerspricht der strikt-bool-Flag-Semantik.
4. **Optimistisches PAL-Profil (`skills: true`, `topology_support.primary: true`, `VERIFIED`).**
   Verworfen: `true` + `UNVERIFIED` ist durch Invarianten-Tests verboten; ein `VERIFIED` ohne
   Messung wäre eine falsche Zusicherung (R15) und würde erst in der Laufzeit auffallen.
5. **Pins „nebenbei" mitziehen.** Verworfen: Zählwerte sind Verträge (AC-2/AC-16); ein eigener
   Rebaseline-Slice hält rote Tests sichtbar und begründet.

## Offene Runtime-Fragen

- **O19 / P5:** Der Projekt-Scan `Path.cwd()/.hermes/plugins` ist env-gated
  (`HERMES_ENABLE_PROJECT_PLUGINS`) quelltext-belegt; ob und wie ein real installiertes Hermes den
  Projekt-Plugin-Pfad lädt, entscheidet O19. Bis dahin ist `plugin_dir: .hermes/plugins`
  (O18) vorbelegt, nicht endgültig fixiert.
- **O19 / P3:** Die PAL-Felder beschreiben Hermes-Verhalten; die Runtime-Bestätigung einzelner
  Felder (Skills-Discovery, Rules-Kanäle, `roster_in_harness`) steht aus. Abweichungen werden
  zuerst in der Spec korrigiert, dann im Plan, dann ggf. in diesem ADR.
- **Keine Aussage** dieses ADR belegt Hermes-Laufzeitverhalten; alle Hermes-Anker sind
  `[Q]`-quelltext-belegt (hermes-agent `6cef38a0`) oder `[R-O19]`-offen.

## Verweise

- Spec: `docs/specs/2026-12-15-hermes-plugin-and-provider-spec.md` — IC-1, AC-2, AC-3, Anhang A/B
- Plan: `docs/plans/2026-12-15-hermes-plugin-and-provider-plan.md` — `W0a-T0`, `W0b-T1`, `W0b-T2`
- Concept: `docs/concepts/2026-12-14-hermes-plugin-and-provider-concept.md` — H1, O1, O14, O18, §6a
- Evidenz: `docs/analysis/evidence/2026-12-14-hermes-source-probe.md`, `…-logs/INDEX.md`
- Verwandt: `docs/adr/0010-model-range-tier-clamp.md` (Tier-Klemme), `docs/adr/0019-hermes-model-range-routing.md` (Routen)
