# ADR 0014: Projektlokale Rollen — zweite Rollen-Quelle, Kollision als ERROR (#958)

- Status: Accepted
- Datum: 2026-12-17
- Issue: #958
- Spec: `docs/specs/2026-12-14-project-roles-958-spec.md` (`spec-id: SPEC-project-roles-958`, APPROVED 2026-12-17, IC-1…IC-11, AC-1…AC-17)
- Plan: `docs/plans/2026-12-14-project-roles-958-plan.md` (APPROVED 2026-12-17, Slices S1–S5, 21 Tasks, 27 Dateien)
- Concept: `docs/concepts/2026-12-14-project-roles-958-concept.md` (`concept-id: CONCEPT-project-roles-958`)
- Nummern-Vorgänger: `docs/adr/0011-merge-policy.md` (0010 `model-range-tier-clamp`, 0011 `merge-policy`)
- Nummern-Historie: geplant als **0012**; nach Kollision mit `0012-family-content-channel` (beide
  am 2026-12-17 angenommen) auf **0014** umnummeriert (0013 `google-generativeai-dev-tool-ausnahme`
  ist vergeben)

## Kontext

Eine Rolle, die genau ein Konsumentenprojekt braucht (Beispiel: `auditor` für einen
projektspezifischen Vertrag), konnte bisher nicht deklariert werden: Rollen-Discovery las
ausschließlich `agent_meta_root`, der Platzhalter `PROJECT_SPECIFIC_AGENTS` war leer, und
`commands/1-generic/add-project-role.md` versprach fälschlich einen Sync-Pfad für
`.claude/3-project/<role>.md`. Die drei Auswege (unadressierte Rolle, Extension zu einer
*bestehenden* Rolle, Eintrag in `agents/1-generic/` für alle Konsumenten) lösten das Problem
nicht.

Dieser Change führt Projektrollen als **zweite Rollen-Quelle** im Konsumentenprojekt ein:
Template unter `.meta-config/agents/<role>.md` (oder `template:`) plus Dispatch-Metadaten im
Key `project-roles:` in `.meta-config/project.yaml`. Sie laufen durch **dieselbe** Kette wie
Framework-Rollen — Discovery → Gate → Metadaten-Merge → Rendering → Provider-Ausgabe →
Cleanup → Prüfung — über 11 Interface Contracts (IC-1…IC-11) und 27 handgeschriebene Dateien
(9 neu, 18 geändert; 0 Framework-Templates, 0 generierte Artefakte, 0 physische Migration).

## Entscheidung

1. **D1 — Zweite Rollen-Quelle, keine Prioritätsstufe.** Projektrollen sind eine zweite
   Rollen-Quelle im Projektbaum, **kein** Layer und **keine** vierte Prioritätsstufe.
   **Begründung:** ADR 0009 D12 verbietet eine vierte Ebene; Extensions können keine neue
   Rolle darstellen; die `3-project`-Semantik bleibt wörtlich gültig. **Konsequenz:** die
   Prioritäts-Tabelle bleibt unverändert (nach der B1-Korrektur); die Kollisionsfrage wird in
   D3 explizit entschieden statt implizit geerbt.

2. **D2 — Zweiteilige Deklaration, fail-closed.** Template-Datei **und** `project-roles:`-Eintrag
   sind Pflicht. Template ohne Metadaten = ERROR, Metadaten ohne Template = ERROR.
   **Begründung:** eine Rolle ohne Metadaten ist in Routing/ActiveSet unsichtbar; die
   Deklaration aus IC-20 `:1019` deckt sich damit. **Konsequenz:** zwei Orte pro Rolle, dafür
   prüfbar; Fehler sind laut (Doktrin aus #820).

3. **D3 — Kollision = ERROR, kein Override.** Ein Projektrollen-Stem, der bereits eine
   Framework-Rolle belegt, wird **nicht** gerendert. Hard gate ist `ctx.project_role_errors`
   im normalen Sync und `project-role.stem-collision` in `--validate`.
   **Begründung:** Projektrollen sind Ergänzung, nicht Ersetzung; ein Override von
   `orchestrator`/`git` unterliefe Auto-Commit-Allowlist und Goldens; B2 (ADR 0009 D2/D7)
   macht daraus eine prüfbare Regel. **Konsequenz:** ohne neue Prioritätsstufe formulierbar;
   Override-Bedarf bleibt bei Extensions; ein späterer Projekt-Override ist eine eigene
   Entscheidung.

4. **D4 — Cleanup über den bestehenden Pfad.** `plan_agent_cleanup` +
   `_cleanup_stale_agents`, Grund `"role removed from config"`. **Begründung:** Backup-first
   und index-first existieren und sind getestet; zwei Löschpfade wären ein zweites Risiko.
   **Konsequenz:** `--dry-run` zeigt, `--check` meldet, der Sync führt aus.

5. **D5 — `roles:`-Enum wird nicht mutiert.** Projektrollen werden sync-seitig validiert;
   `project-roles` wird explizite Schema-Property statt sich auf `additionalProperties: true`
   zu verlassen. **Begründung:** das Enum wird aus `role-defaults.yaml` regeneriert und
   beschreibt Framework-Daten; eine projektabhängige Mutation veränderte das getrackte
   Schema. **Konsequenz:** zwei Validierungsorte (Schema für den Block, Sync für die
   Rollenliste), dokumentiert und getestet; ohne `jsonschema` bleibt der Schema-Pfad Warnung
   (F-33), der Sync-Pfad hart. Die Enum-Warnung bei korrekter Deklaration ist erwartet und
   dokumentiert (O9), kein Suppress.

6. **D6 — Ein Rendering.** `ROLE_MAP`, `ActiveSet` und `routing` werden über **eine**
   Merge-Funktion gespeist (IC-4/IC-5/IC-6), nicht über einen zweiten Render-Pfad.
   **Begründung:** ein Sonderpfad verdoppelte Provider-Schleife, Provenance und Goldens; die
   Kette ist bereits generisch. **Konsequenz:** Projektrollen erben alle Gate-Drops und
   Provider-Capabilities automatisch — und deren Fehler.

7. **D7 — Deklarationsform (a3).** Key `project-roles:` + Default-Verzeichnis
   `.meta-config/agents/` + optionales `template:` (projekt-relativ, Pattern
   `projectRule.source`); `agents/3-project/` wird nur als **Legacy** gemeldet, nicht gelesen.
   **Begründung:** IC-20 nennt genau dieses Verzeichnis; der Key ist wegen D2 Pflicht; das
   Pattern ist Präzedenzfall-Übernahme. **Konsequenz:** Regelfall ohne Pfad-Buchhaltung,
   Sonderfälle erlaubt; `add-project-role.md` wird korrigiert (D9).

8. **D8 — Komposition.** `extends:` auf Framework-Rollen ist erlaubt, projektlokale Basen
   sind verboten, `based-on:` in Projektrollen ist verboten. **Begründung:**
   `resolve_extends_path` ist bewusst auf `agents/` beschränkt; `based-on` setzt einen
   `1-generic`-Anker und berührt die globale Stem-Eindeutigkeit. **Konsequenz:**
   Tools-Komposition funktioniert ohne neue Semantik; Erweiterung = eigener Schnitt.

9. **D9 — Doku und Registry im selben Schnitt.** `add-project-role` wird repariert (die
   Override-Zusage entfällt, die zweiteilige Deklaration ersetzt sie), der Doctor-Seed
   `project-role-not-generated` erhält `fixed-in`. **Begründung:** der Command ist der
   dokumentierte Einstieg; F-25 ist ohne ihn nur halb geschlossen. **Konsequenz:**
   Doku/Registry sind Teil der DoD, nicht Nacharbeit.

10. **D10 — Kein Export, keine UI-Editierbarkeit.** Standalone/Hermes-Export ist
    ausgeschlossen, die Admin-UI höchstens read-only. **Begründung:** Standalone ist
    Framework-Distribution; ein Editor wäre ein Schreibpfad in ein zweites Root und damit ein
    eigenes Containment-Thema. **Konsequenz:** `standalone/agents/**` bleibt byte-identisch
    (AC-1); eine Admin-UI-Anzeige ist eine spätere Entscheidung.

11. **D11 — Aktivierung.** Projektrollen sind aktiv, sofern `enabled is not False`; die
    `roles:`-Whitelist filtert sie nicht (O8 = nein). **Begründung:** die Deklaration ist
    bereits die Aktivierung (D2); der `roles:`-Enum kann Projektrollen nicht enthalten (D5),
    eine Whitelist-Pflicht wäre eine Schema-Warnung pro Rolle. **Konsequenz:** ein
    Opt-out-Weg `enabled: false`, dokumentiert in `add-project-role.md`.

12. **D12 — Fehler-Severity.** Rahmenverstöße = ERROR und rc 1 (via `--validate` **und**
    `ctx.project_role_errors` im normalen Sync); Legacy-Pfad = WARNING; Inventar = INFO.
    **Begründung:** Präzedenzfälle ADR 0009 D7 und #1349 AC-20. **Konsequenz:** ein Projekt
    mit Kollision kann nicht „grün" syncen, ohne dass der Zustand benannt ist; reine
    Bericht-Modi bleiben unberührt.

## B1-Auflösung — entschieden: B1-a

Es gilt die code-gestützte Ordnung `0-external < 1-generic < 2-platform < 3-project`.
`0-external` ist eine eigenständige Rollen-Quelle („added to") und **keine** Override-Stufe;
`frontmatter.py:636` und `rules.py:396-446` sowie `docs/architecture/01-layer-model.md:11,32`
belegen sie. Die abweichende Formulierung in `rules/2-platform/agent-meta-architecture.md`
wird im Rahmen von S5-T3 auf diese Ordnung gezogen. Die Entscheidung fällt am 2026-12-17
durch den User.

## B2-Entscheidung — entschieden: B2-a

Die globale Stem-Eindeutigkeit (ADR 0009 D2/D7) gilt unverändert auch für Projektrollen. Ein
gleicher Stem ist ERROR, kein Override (D3). Der Stem bleibt die Identität in Routing,
A2A-Adresse, `ROLE_MAP`, `roles:`-Enum und `sources`; ein Override-Bedarf bleibt bei
Extensions. Die Entscheidung fällt am 2026-12-17 durch den User.

## Abweichung von IC-20 (Trace-Konflikt)

Die nicht bindende Vorgänger-Spec `docs/specs/2026-10-11-context-profiles-spec.md:1016-1017`
sagt für einen gleichen Rollennamen **Override** voraus („bestehende Semantik von
`agents/3-project`"):

> - `collect_sources` (`frontmatter.py:605ff`, K-f) erhält zusätzlich `project_root`; Projektrolle mit gleichem Namen
>   wie eine Framework-Rolle = Override (bestehende Semantik von `agents/3-project`), neue Namen = Ergänzung.

Diese Spec folgt D3 = **ERROR** und weicht damit bewusst ab. IC-20 ist als Design-Input
markiert und nicht bindend (`docs/specs/2026-10-11-context-profiles-spec.md:1005-1008`).
Ein Override auf `orchestrator`/`git` würde die Auto-Commit-Allowlist, die Goldens und die
B1-Ordnung unterlaufen. Wer die alte Spec liest, darf keine Override-Semantik erwarten.

## Konsequenzen

- **Kein Export:** `standalone/agents/**` und der Korpus-Hash bleiben byte-identisch; ein
  Standalone-/Hermes-Export von Projektrollen ist nicht Teil dieses Schnitts (D10).
- **Keine UI-Editierbarkeit:** die Admin-UI zeigt Projektrollen in v1 höchstens read-only;
  kein Editor, kein Endpunkt (D10).
- **Kein Override-Bedarf in v1:** Projektrollen sind Ergänzung; eine Kollision mit einem
  Framework-Stem ist laut und blockiert das Rendern der Rolle (D3/B2-a).
- **Ein Pfad:** Projektrollen laufen durch das zentrale Gate `collect_sources` und dieselbe
  Provider-Ausgabe; kein zweiter Render-Pfad (D6).
- **Byte-Invarianz:** ohne `project-roles:`-Key und ohne `.meta-config/agents/` ist jede
  Ausgabe byte-identisch zu heute (Z6/AC-1); Goldens werden nicht re-baselined.

## Alternativen

Verworfen, jeweils mit Grund:

1. **B1-b — Regel-Doku gewinnt:** `0-external` erhielte eine echte Override-Stufe über
   `3-project`; `collect_sources` müsste `0-external` lesen. Widerspricht dem Mermaid-Diagramm
   und dem `rules.py`-Verhalten, erzeugt einen neuen Render-Pfad (Blast Radius 12
   Aufrufstellen) und widerspricht N3/D12-Geist.
2. **B2-b — projekt-scoped Eindeutigkeit:** Die Eindeutigkeit gälte nur je Quelle; ein Projekt
   dürfte einen Framework-Stem belegen. Erzwingt Override-Semantik (D3 kippt), braucht B1 als
   Vorbedingung, macht `--validate`-Ergebnisse projektabhängig und den Override von
   `orchestrator`/`git` möglich — inklusive Auto-Commit-Allowlist.
3. **Layer `3.5-family` (neue Top-Level-Stufe):** durch ADR 0009 D12 ausgeschlossen und vom
   Issue abgelehnt (N3); würde eine Semantikänderung behaupten und jeden Consumer und jedes
   Provider-Rendering mitziehen. Projektrollen sind eine **Quelle**, keine Stufe.
4. **Projekt-Override (IC-20-Stand):** siehe Abweichung — ein Override von `orchestrator`/`git`
   unterläuft Auto-Commit-Allowlist und Goldens.

## Verweise

- Spec: `docs/specs/2026-12-14-project-roles-958-spec.md` — `spec-id: SPEC-project-roles-958`
- Plan: `docs/plans/2026-12-14-project-roles-958-plan.md`
- Concept: `docs/concepts/2026-12-14-project-roles-958-concept.md`
- Vorgänger: `docs/adr/0009-domain-subfolders.md` (D2/D7/D12), `docs/adr/0011-merge-policy.md`
- Architektur: `docs/architecture/01-layer-model.md`
