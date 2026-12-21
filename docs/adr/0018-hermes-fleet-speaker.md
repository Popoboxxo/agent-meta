# ADR 0018: Fleet-Sprecher bleibt der Admin-Server-Client — Hermes nur als `providers`-String

- Status: Accepted (Gate 1, 2026-12-20)
- Datum: 2026-12-20 (Entscheidung; niedergeschrieben 2026-12-21)
- Issue: #800
- Spec: `docs/specs/2026-12-15-hermes-plugin-and-provider-spec.md` (`spec-id: SPEC-hermes-plugin-provider`, APPROVED 2026-12-20; IC-8, AC-17)
- Plan: `docs/plans/2026-12-15-hermes-plugin-and-provider-plan.md` (APPROVED 2026-12-20; Gate 3, Task `W0a-T0`, Umsetzung `W0b-T7`, optional `W2-T3`)
- Concept: `docs/concepts/2026-12-14-hermes-plugin-and-provider-concept.md` (`concept-id: CONCEPT-hermes-plugin-provider`, Rev. 6; H4, O7, O8, O15)
- Vorgänger: `docs/adr/0016-hermes-provider-target.md` (Provider-Auswahl), `docs/adr/0017-hermes-thin-plugin.md` (kein Plugin-Netzwerk)

## Kontext

Fleet-Status entsteht heute im enrolled Projekt-Checkout: der Admin-Server baut `fleet-status-v1`
mit einer `providers`-String-Liste (`maxItems 32`, `scripts/lib/fleet_protocol.py:194-200`) und
spricht über den bestehenden Client (`scripts/lib/fleet_client.py:43-49,67,74-82,848-850`). Es gibt
genau einen Sprecher, eine Token-Kette (env/token-file, chmod 600), TLS-Pinning und fail-closed
Settings. `put-config` ist doppelt begrenzt: `FLEET_WRITE_GATE`, `REMOTE_WRITE_ALLOWLIST` und
`REMOTE_NEVER_WRITABLE` (enthält `plugins`).

Ein Hermes-Plugin läuft dagegen im Hermes-Prozess eines Nutzerprofils. Würde es selbst mit dem
Fleet sprechen (C2) oder eine Statusdatei schreiben, die der Admin-Server liest (C3), entstünde ein
zweiter Netzwerk-Client bzw. ein zweiter Schreibpfad mit eigenem Trust-, Secret- und
Auth-Modell — außerhalb des in W0a entschiedenen Umfangs.

Der Concept-Entscheid **H4/C1** (Admin-Server-Client bleibt einziger Sprecher), **O7** (C2 nur mit
eigenem Concept/Threat-Model), **O8** (Hermes-Sektion never-writable) und **O15** (Hermes-only-Fleet
out of MVP) sind in der Spec als IC-8/AC-17 gefasst.

## Entscheidung

1. **D1 — Der Admin-Server-Fleet-Client bleibt der einzige Fleet-Sprecher.** Kein Plugin-Netzwerk,
   kein zweiter Heartbeat, keine neue Fleet-Route. Hermes wird nicht zu einem Fleet-Backend.
   **Begründung:** ein zweiter Sprecher verdoppelte Token-/TLS-/Settings-Verantwortung und wäre ein
   neues Angriffsflächen- und Datenschutz-Thema (R6); das bestehende Protokoll genügt.
   **Konsequenz:** die Fleet-Fläche bleibt unverändert; W0b fügt nur Doku/Tests hinzu.

2. **D2 — Hermes erscheint ausschließlich als String in `providers`.** Sobald `Hermes` im enrolled
   Projekt-Checkout aktiv ist, enthält `fleet-status-v1.providers` den Wert `"Hermes"`. Das belegt
   **nur** die Provider-Auswahl, **nicht** Installation, Version, Trust oder Laufzeitstatus (R17).
   **Begründung:** `providers` ist eine String-Liste; jede Versions-/Installationsaussage wäre eine
   unbelegte Zusicherung aus einem Checkout, der das Hermes-Profil nicht kennt.
   **Konsequenz:** Fleet-Nutzer dürfen aus `"Hermes"` keine Betriebsaussage ableiten; die Doku sagt
   das explizit.

3. **D3 — `put-config` berührt `plugins` und Hermes nie.** `plugins`, `hermes` und `hermes-plugin`
   bleiben in `REMOTE_NEVER_WRITABLE`; im MVP entsteht **kein** neuer `project.yaml`-Key und keine
   schreibbare Hermes-Sektion. `get-config` bleibt redigiert.
   **Begründung:** O8; ein Fleet-Schreibpfad auf Plugin-/Hermes-Zustand würde Trust und O2-Grenze
   unterlaufen.
   **Konsequenz:** Fleet kann Hermes weder installieren noch konfigurieren; ein Reject ist getestet
   (AC-17).

4. **D4 — `trigger-sync` reconciled nur den Projekt-`plugin_dir`.** Der ausgelöste Sync schreibt
   weiterhin nur in den Projektbaum; die Profil-Kopie entsteht ausschließlich über den separaten
   Install-Befehl (ADR 0020, O2-Grenze).
   **Begründung:** sonst wäre `trigger-sync` ein versteckter Profil-Schreibpfad.
   **Konsequenz:** nach `trigger-sync` kann die Profil-Kopie veraltet sein; Staleness bleibt sichtbar
   (Manifest `version`/`content-hash`).

5. **D5 — C2/C3 sind out of MVP; C3 höchstens optional in W2 mit eigenem Concept/Threat-Model.**
   Eine read-only Statusbrücke (C3) ist kein Bestandteil dieses Schnitts; sie wäre ein eigener
   Baustein mit eigener Pfad-Allowlist und eigenem Opt-in.
   **Begründung:** O7/O15; die Brücke würde eine zweite Datenquelle im Fleet-Status erzeugen.
   **Konsequenz:** W2-T3 bleibt optional und setzt einen eigenen Freigabeschritt voraus.

## Konsequenzen

- **Ein Sprecher, ein Secret-Modell:** keine neuen Tokens, URLs oder Header im Plugin oder in
  Manifesten; Fleet-Payloads bleiben redigiert (AC-17).
- **Ehrliche Sichtbarkeit:** `"Hermes"` in `providers` ist eine Auswahl-, keine Betriebsaussage;
  Installation/Version sind über Fleet nicht beobachtbar.
- **Keine Fleet-Steuerung:** Hermes lässt sich nicht über `put-config` konfigurieren oder
  installieren; das ist gewollt und per Never-Writable-Liste erzwungen.
- **Doku-Pflicht:** `docs/api/fleet-api-reference.md` und `docs/howto/hermes-plugin.md` müssen die
  Grenze nennen (W0b-T7), sonst entsteht eine falsche Erwartung.
- **Kein O19-Blocker:** dieses ADR hängt nicht an Runtime-Evidenz; es beschreibt eine
  Repo-interne Grenze.

## Alternativen

1. **C2 — Plugin spricht selbst mit dem Fleet.** Verworfen: zweiter Netzwerk-Client im
   Hermes-Prozess, eigenes Token-/TLS-/Consent-Modell, Secrets außerhalb der bestehenden Kette;
   bräuchte ein eigenes Concept/Threat-Model (O7).
2. **C3 — Statusdatei-Brücke sofort im MVP.** Verworfen: zweite Datenquelle, Pfad-/Allowlist-Thema,
   Scope-Aufblähung; bleibt optionale W2-Entscheidung (O15).
3. **Fleet-managed Hermes-Installation (`put-config`/Remote-Install).** Verworfen: unterläuft
   Never-Writable, O2-Grenze und den expliziten Trust-Schritt des Nutzers.
4. **Hermes-Version/Trust im Heartbeat melden.** Verworfen: der Checkout kennt das Hermes-Profil
   nicht; die Angabe wäre geraten (R17) und würde eine Betriebsüberwachung vortäuschen.

## Offene Runtime-Fragen

- **Keine** für diesen Entscheid: die Fleet-Grenze ist repo-intern belegt (`[REPO]`). Offen bleibt
  nur, ob eine spätere C3-Brücke gewünscht wird — das ist eine W2-Produktentscheidung, kein O19-Punkt.
- **Nicht Teil dieses ADR:** ob Hermes selbst Telemetrie oder Netzwerkzugriffe ausführt; das ist
  Hermes-Verhalten und nicht Gegenstand des agent-meta-Plugins.

## Verweise

- Spec: `docs/specs/2026-12-15-hermes-plugin-and-provider-spec.md` — IC-8, AC-17, §1.3
- Plan: `docs/plans/2026-12-15-hermes-plugin-and-provider-plan.md` — `W0a-T0`, `W0b-T7`, `W2-T3`
- Concept: `docs/concepts/2026-12-14-hermes-plugin-and-provider-concept.md` — H4, O7, O8, O15, §4C
- Code: `scripts/lib/fleet_protocol.py`, `scripts/lib/fleet_client.py`, `docs/api/fleet-api-reference.md`
- Verwandt: `docs/adr/0020-hermes-plugin-install-contract.md` (O2-Grenze)
