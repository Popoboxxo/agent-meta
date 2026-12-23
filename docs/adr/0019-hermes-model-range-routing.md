# ADR 0019: Delegation-Routen tragen `model_range`-geklemmte abstrakte Tiers, keine Modell-IDs

- Status: Accepted (Gate 1, 2026-12-20)
- Datum: 2026-12-20 (Entscheidung; niedergeschrieben 2026-12-21)
- Issue: #800, #1699
- Spec: `docs/specs/2026-12-15-hermes-plugin-and-provider-spec.md` (`spec-id: SPEC-hermes-plugin-provider`, APPROVED 2026-12-20; IC-5, AC-8)
- Plan: `docs/plans/2026-12-15-hermes-plugin-and-provider-plan.md` (APPROVED 2026-12-20; Gate 3, Task `W0a-T0`, Umsetzung `W0b-T4`, Vertiefung `W2-T2`)
- Concept: `docs/concepts/2026-12-14-hermes-plugin-and-provider-concept.md` (`concept-id: CONCEPT-hermes-plugin-provider`, Rev. 6; H7, O5)
- Vorgänger: `docs/adr/0010-model-range-tier-clamp.md` (P1–P5, Klemmsemantik), `docs/adr/0017-hermes-thin-plugin.md` (Manifest als Datenquelle)

## Kontext

Hermes-Delegation läuft über einen `DelegationProvider`-ABC mit
`route_task(task, config) -> dict`, `ROUTE_KEYS` und `DelegationRouteError` (`[Q]`, hermes-agent
`6cef38a0`, `agent/delegation_provider.py:45-125`); registriert wird über
`ctx.register_delegation_provider(provider)` (`[Q]`, `hermes_cli/plugins_context.py:974-975`), die
Registry matcht `provider.name` gegen `delegation.backend` (`[Q]`, `plugins_registrars.py:87-92`,
`agent/delegation_registry.py:110-148`). Wie Hermes die Rückgabe in `ROUTE_KEYS` interpretiert, ist
quelltext-nah, aber nicht runtime-bestätigt (`[R-O19]`, O19/P6).

agent-meta hat mit **ADR 0010 P1–P5** bereits eine projektweite `model_range`-Policy, die den
aufgelösten Tier je Taskgröße klemmt (Preset-Normalisierung nach innen; `tier-overrides`/
`model-overrides` und `ignore-tiers: true` gewinnen). Diese Logik liegt in
`scripts/lib/model_resolution.py` (`_model_range_bracket`, `_clamp_tier_by_model_range`).

Zwei Fehler wären teuer: **Modell-IDs** im Manifest (Leak, Umgehung der Tier-Policy, Bindung an
einen Provider-Katalog) und **mehrere Tiers je Rolle** in v1 (explodierender Vertrag, unklarer
Default). Der Concept-Entscheid **H7** und **O5** (Tier→Modell-Mapping bleibt Hermes-Config) legen
die Richtung fest.

## Entscheidung

1. **D1 — Routen tragen genau einen abstrakten Tier je Rolle.** `HermesRoute(role, tier,
   description, keywords)` mit `tier ∈ {nano, fast, balanced, powerful, max}` (bestehendes
   Vokabular, `scripts/lib/tier_mapping.py`). Keine Modell-ID, kein Provider-Modellname, keine URL.
   **Begründung:** die Route ist ein Rollen-/Tier-Vertrag, keine Modellwahl; nur so bleibt das
   Manifest provider-neutral und leak-frei.
   **Konsequenz:** ein Leak-Test prüft Muster `^[a-z]+-[0-9]` und Provider-Modellnamen über alle
   Manifest-/Skill-/Routendateien (AC-8).

2. **D2 — Die Tier-Ableitung nutzt die bestehende `model_range`-Klemme (ADR 0010 P1–P5).**
   `resolve_hermes_route_tier(role, config, agent_meta_root, log=None)` nimmt den Rollen-Tier aus
   `role-defaults`/Export-Tier, wendet die Klemme für die aktive Rolle mit ihrer `size_class` an,
   normalisiert Grenzen gegen das aktive Preset nach innen; explizite `tier-overrides`/
   `model-overrides` und `ignore-tiers: true` gewinnen.
   **Begründung:** eine zweite Klemmlogik würde die Projekt-Policy unterlaufen und zwei Wahrheiten
   erzeugen; ADR 0010 ist Accepted und getestet.
   **Konsequenz:** Routen sind deterministisch und policy-konform; eine Änderung der
   Klemmsemantik wirkt automatisch auf Hermes-Routen.

3. **D3 — Ein Tier je Rolle in v1 (`R20`), `tiers_by_size` erst W2.** Das Manifest-Feld `routes`
   enthält je aktiver Rolle genau einen `tier`. Eine größenabhängige Staffelung
   (`tiers_by_size`) ist ausdrücklich W2 und würde als additives Manifest-Minor `1.2.0` eingeführt.
   **Begründung:** v1 braucht einen eindeutigen Default; mehrere Tiers ohne Größenkontext wären
   nicht entscheidbar und würden die Route-Guard-Fälle verdoppeln.
   **Konsequenz:** `tier` ist die einzige Routen-Antwort; W2 erweitert additiv.

4. **D4 — Tier→Modell-Mapping bleibt Hermes-Config (O5).** agent-meta liefert Routenname, Rolle,
   abstrakten Tier und Beschreibung; welches konkrete Modell daraus wird, entscheidet Hermes über
   `delegation.backend`/Presets. Ein Preset-Generator ist optional W2.
   **Begründung:** Modell-Kataloge und -Verfügbarkeit sind Hermes-/Profil-Wissen, nicht
   agent-meta-Wissen; ein eingebettetes Mapping wäre sofort veraltet.
   **Konsequenz:** keine Modell-ID-Pflege im Framework; Hermes-Nutzer konfigurieren ihr Mapping
   einmal im Profil.

5. **D5 — Route-Guard: unbekannte Rolle/Route oder fehlendes Manifest ⇒ `DelegationRouteError`.**
   Keine stille Fallback-Route auf eine andere Rolle. Fehlt `agent_role` ganz, antwortet der Provider
   mit der Default-Route `dict(config)` (auf `ROUTE_KEYS` gefiltert) wie Hermes' Default-Backend;
   eine explizit genannte unbekannte Rolle bleibt ein Fehler. `route_task` liest ausschließlich das
   geprüfte Manifest innerhalb des Plugin-Roots.
   **Begründung:** ein stiller Fallback auf eine andere Rolle würde Delegationen unbemerkt auf ein
   falsches Modell routen; eine fehlende Rollenwahl ist dagegen der normale Default-Fall und keine
   Fehlkonfiguration. Der belegte Exception-Typ ist die klare Schnittstelle.
   **Konsequenz:** Fehlkonfiguration ist sichtbar; die Default-Route folgt der Hermes-Semantik.

6. **D6 — Rollenwahl über `task_parameters()`/`description()`, Antwort nur in `ROUTE_KEYS` (#1699).**
   Der Provider deklariert den nicht-reservierten Parameter `agent_role` (Enum der aktiven Rollen)
   über `task_parameters()` und ergänzt `description()`. `route_task` liest `agent_role` aus dem
   Hermes-Payload (`goal`, `context`, `index`, deklarierte Parameter) und antwortet ausschließlich
   mit `ROUTE_KEYS`: `label` (Rolle), `instructions` (exportierte Rollen-Persona, sofern Skills
   aktiv) und optional `toolsets`. Der abstrakte Tier wird über `self.settings(config)`
   (`delegation.backends.agent-meta`, ausschließlich `tiers.<tier>`, keine Alias-Keys) auf eine `model`-Route oder
   `profile`-Route abgebildet; ohne Mapping bleibt die Default-Route des `delegation`-Abschnitts.
   **Begründung:** Hermes verwirft unbekannte Antwort-Keys und reicht nur deklarierte Parameter
   durch; `role` ist ein reservierter Parameter. Ohne Deklaration käme die Rolle nie an, ohne
   `ROUTE_KEYS` wäre die Antwort leer.
   **Konsequenz:** Modell-IDs bleiben reine Laufzeit-/Profil-Konfiguration und werden nicht ins
   Manifest oder die Skills exportiert (AC-8); ein Vertragstest pinnt `task_parameters`,
   Payload-Form, `ROUTE_KEYS`-Teilmenge und Default-Route.

## Konsequenzen

- **Policy-Konformität:** Hermes-Delegation respektiert dieselbe `model_range`-Klemme wie die
  Agenten-Renderings; ein `XL`-Task landet nicht auf `balanced`, wenn die Projekt-Policy das verbietet.
- **Leak-Freiheit:** Manifest, Skills und Fleet-Payloads enthalten keine Modell-IDs, Provider-Modellnamen
  oder Keys; ein Leak-Test erzwingt das.
- **Vertragsstabilität:** ein Tier je Rolle ist ein kleiner, testbarer Vertrag; W2-Erweiterung ist
  additiv (Minor) und bricht Alt-Manifeste nicht.
- **Runtime-Risiko bleibt:** der Delegation-Vertrag (`ROUTE_KEYS`, `task_parameters`, Payload-Form)
  ist quelltext-belegt (`e5dda39`); die generierte Provider-Klasse wurde noch nicht in einer
  laufenden Hermes-Installation ausgeführt (`[R-O19]`). O19/P6 bestätigt das Laufzeitverhalten.
- **Kein Modell-Dispatch in O19 ohne Kostenfreigabe:** der Probelauf weist die Mapping-Form nach,
  nicht einen echten Modellaufruf.

## Alternativen

1. **Modell-IDs im Manifest (z. B. `claude-sonnet-…`).** Verworfen: Leak-/Katalogbindung, umgeht die
   `model_range`-Policy, bricht bei jedem Modellwechsel; widerspricht AC-8 und der
   Secrets-/Modell-ID-Regel.
2. **Zweite Klemmlogik im Plugin-Writer.** Verworfen: Duplikat von ADR 0010, zwei Wahrheiten,
   Drift bei Policy-Änderungen.
3. **Mehrere Tiers je Rolle sofort (`tiers_by_size` in v1).** Verworfen: unklarer Default,
   Vertragsaufblähung, zusätzliche Route-Guard-Fälle (R20); bewusst nach W2 verschoben.
4. **Tier→Modell-Mapping in agent-meta (Preset-Generator als Pflicht).** Verworfen: Modell-Katalog
   ist Hermes-/Profil-Wissen (O5); ein Generator bleibt optional.
5. **Stille Default-Route für unbekannte Rollen.** Verworfen: unsichtbare Fehlleitung; AC-8 verlangt
   `DelegationRouteError`. Eine fehlende Rollenwahl ist davon getrennt und nutzt die Default-Route
   (D5).
6. **Rollenparameter `role` deklarieren.** Verworfen: `role` ist in Hermes
   `RESERVED_TASK_PARAMETERS`; der nicht-reservierte Name `agent_role` (D6) wird akzeptiert.

## Offene Runtime-Fragen

- **O19 / P6:** Der Delegationsvertrag (`ROUTE_KEYS`, `task_parameters`, Payload-Form) ist
   quelltext-belegt (`e5dda39`); ob die generierte Provider-Klasse in einer laufenden
   Hermes-Installation dieselben Routen liefert, ist weiterhin `[R-O19]`. Eine Abweichung wird zuerst
   in der Spec (IC-5), dann im Plan (`W0b-T4`), dann ggf. hier korrigiert.
- **O5-Grenze:** das konkrete Tier→Modell-Mapping eines Nutzerprofils ist nicht Teil dieses ADR und
  wird nicht gemessen.
- **Kosten:** echte Dispatch-Kosten sind ohne explizite Freigabe kein Prüfpunkt (Runbook §1.3).

## Verweise

- Spec: `docs/specs/2026-12-15-hermes-plugin-and-provider-spec.md` — IC-5, AC-8
- Plan: `docs/plans/2026-12-15-hermes-plugin-and-provider-plan.md` — `W0a-T0`, `W0b-T4`, `W2-T2`
- Concept: `docs/concepts/2026-12-14-hermes-plugin-and-provider-concept.md` — H7, O5, R20
- Klemmsemantik: `docs/adr/0010-model-range-tier-clamp.md` — P1–P5
- Code: `scripts/lib/model_resolution.py`, `scripts/lib/tier_mapping.py`, `scripts/hermes_export.py`
- Runbook: `docs/analysis/runbooks/hermes-o19-runtime-probe.md` (P6)
