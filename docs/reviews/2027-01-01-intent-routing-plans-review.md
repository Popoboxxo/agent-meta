# Review — Intent-Routing Plan-Satz Etappen 2–9

> **Gegenstand:** 13 Pläne unter `docs/plans/2027-01-01-intent-routing-*` (Overview, Vorab V1–V3, Etappen 2, 3, 4, 5, 6a, 6b, 6c, 7, 8a, 8b, 9)
> **Reviewer:** concept-reviewer
> **Datum:** 2027-01-01
> **Basis:** Worktree `.tmp/wt-routing-plan`, Branch `docs/intent-routing-stages-2-9-plan`, HEAD `79161b76` (Merge `origin/main` `324842ac`)
> **Verdict:** CHANGES_REQUESTED — 0 critical, 3 major, 16 minor, 0 info

## Scope

Vollständig gelesen (alle 13 Dateien):

- `docs/plans/2027-01-01-intent-routing-stages-2-9-overview-plan.md`
- `docs/plans/2027-01-01-intent-routing-preliminary-fixes-plan.md`
- `docs/plans/2027-01-01-intent-routing-stage-{2,3,4,5,6a,6b,6c,7,8a,8b,9}-plan.md`

Referenziert gelesen:

- `docs/specs/2026-12-31-intent-routing-manifest-spec.md`: Problem/Ziel, IC-10, IC-14, IC-15, IC-17, AC-1..AC-75, Stufen 2–9
- `docs/plans/2027-01-01-intent-routes-correction-plan.md`: Messabschnitt (`:187`), Bytes (`:269`), Katalogänderung (`:281`)
- `docs/analysis/2027-01-01-intent-routing-implementation-review.md`: R-01..R-17
- `writing-plans`- und `report-contract`-Skill (Plan-Template, Berichtspflichten)

Kein Test, kein Sync, kein Code ausgeführt; alle Pläne nur gelesen. Das Template `snippets/concept-review-report.md` ist im Worktree nicht vorhanden; das Format folgt daher dem bestehenden Muster in `docs/reviews/` und den Pflichtabschnitten der Rolle.

**Ohne Befund geprüft (Positivliste):**

- Frontmatter aller 13 Pläne: `pipeline_stages`, `status: DRAFT`, `date: 2027-01-01`, `spec-id: SPEC-intent-routing-manifest`, `klasse`; Spec-Header verweist auf den vorhandenen Trace-Anker.
- Pflichtabschnitte vorhanden: Goal/Architecture/Tech Stack/Spec, Global Constraints, File Structure, Parallelisierungs-Matrix, Phasen- und PR-Grenzen, Task-Übersicht, Task-Blöcke mit den zehn Pflichtfeldern in Reihenfolge (Agent, Files, Interfaces, Depends on, Parallel with, Conflicts with, Phase, PR, Review-Findings, Verification), Self-Review, Live-Verifikation.
- Keine unaufgelösten `TODO`/`TBD`; spitze Klammern sind durchgehend Notation (IDs, Befehlsargumente, Formatstrings), keine Platzhalter.
- AC-Tabelle der Übersicht: AC-1 bis AC-75 lückenlos, jede genau einmal, keine Dublette.
- R-01 bis R-17 jede genau einmal zugeordnet; alle explizit zugeordneten Issues vorhanden (Ausnahme: #1273, siehe M-09).
- Open-Edge-Entscheidungen OE-1..OE-43 (ohne OE-14) sind als A eingetragen, OE-21 als B; VE-1..VE-5 als A bestätigt; OE-14 bleibt unvergeben. Keine Etappe widerspricht einer Entscheidung unmittelbar (außer den Gegenständen M-02, m-04, m-08).
- Kein Plan setzt `Status: APPROVED`; alle bleiben `DRAFT` mit ausstehender Nutzerfreigabe.
- Dateipfade und Querverweise zwischen Übersicht und Etappenplänen existieren; die im Text genannten Plandateien sind vorhanden.

## Findings

### Major

#### M-01 — Etappe 5 behauptet Unabhängigkeit von Etappe 4, nutzt aber deren Funktion und löscht deren Bezugsskript

- **Severity:** major
- **Dimension:** Logic / Feasibility
- **Rule:** CONCEPT-02
- **Evidence:** `stage-5-plan.md:27` „`Hängt ab von | Etappe 2. Etappe 4 nur für „aufgelöst“`“; `stage-5-plan.md:290` „`Consumes: effective_signal_pipelines (Etappe 4; läuft Etappe 5 vorher, legt dieser Task sie in scripts/lib/pipelines.py an)`“; Task-2-`Files:` (`:284-289`) nennt `scripts/lib/pipelines.py` nicht und kein Step setzt die Funktion um; `stage-5-plan.md:484` „`Mit --project: compute_active_set, resolve_routing_model, effective_signal_pipelines …`“; `stage-4-plan.md:258` „`das Skript ruft ab jetzt diese Funktion auf, bis Etappe 5 es löscht`“ gegen `stage-5-plan.md:288` „`Delete: scripts/gen_routing_llm_eval_catalog.py`“; Übersicht `:403` Welle 2 „`Etappe 3, Etappe 5`“ parallel und `:404` Welle 3 „`Etappe 4, V2`“.
- **Description:** Die Übersicht erlaubt und plant Etappe 5 vor bzw. parallel zu Etappe 4. Etappe 5 braucht aber `effective_signal_pipelines` (Task 4) für `--check`; Task 2 verspricht ersatzweise dessen Anlage, nennt dafür aber weder Datei noch Step, und die Funktion gehört in Etappe 4s Ownership (`pipelines.py`). Umgekehrt setzt Etappe 4 voraus, dass `scripts/gen_routing_llm_eval_catalog.py` noch existiert (Vergleichstest, Aufruf), obwohl Etappe 5 es löscht. Beide Reihenfolgen können so nicht sauber laufen.
- **Suggestion:** Entweder Etappe 5 als abhängig von Etappe 4 erklären („Hängt ab von 2, 4; Tasks 1–3 optional vor 4 nur ohne Pipeline-Teil“) und die Welle-2-Parallelität streichen, oder `effective_signal_pipelines`/`pipelines.py` als explizites File und Step in Etappe 5 Task 2 aufnehmen und den Etappe-4-Bezug auf `gen_routing_llm_eval_catalog.py` entsprechend bedingt fassen („nur falls noch vorhanden“). Den Satz in `:290` grammatisch klarstellen.

#### M-02 — Beschlossene Spec-Nachträge (OE-1, OE-3, OE-4, OE-7) sind in keinem Task verankert; AC-46 bleibt im Widerspruch zum Plan (22 vs. 21)

- **Severity:** major
- **Dimension:** Completeness
- **Rule:** CONCEPT-01
- **Evidence:** Übersicht `:338` OE-1 A „`behalten, Spec nachziehen`“; `:340` OE-3 A „`kein Baseline-Eintrag, Spec-Satz streichen`“; `:341` OE-4 A „`Zusatzzeile und Fall in 7, Spec ergänzen`“; `:344` OE-7 A „`21, Grund im PR, Spec nachziehen`“. Kein Task und keine File-Structure-Zeile der 13 Pläne nennt `docs/specs/2026-12-31-intent-routing-manifest-spec.md` als `Modify` (nur Spec-Header-Verweise). Spec `:1989` AC-46 „`alle 22 überführten Fälle sind vorhanden`“ gegen `stage-5-plan.md:61` „`Danach sind es 21 (OE-7)`“ und `:310` Testkommentar; Spec `:2182` quick-fix-Satz und `:2184` Security-Audit-Satz ohne Nachzug; `stage-7-plan.md:83` „`Lehnt der Nutzer OE-4 ab, entfallen …`“.
- **Description:** Jede gewählte Option A verlangt ausdrücklich eine Änderung an der freigegebenen Spec. Im Plan-Satz existiert weder ein Task noch eine Phase, die diese Nachträge ausführt; damit bleiben mehrere Abnahmekriterien (vor allem AC-46 mit 22 statt 21 Fällen) im Widerspruch zu dem, was die Pläne umsetzen, und der abgelehnte Fallback in `stage-7-plan.md:83` steht weiter als Bedingung im Text.
- **Suggestion:** Einen eigenen Doku-/Follow-up-Task (z. B. in Etappe 5/7 oder als Vorab-Task mit eigener Phase) mit `docs/specs/2026-12-31-intent-routing-manifest-spec.md` unter `Files:` ergänzen: IC-2 um `warnings`/`detail_file`, AC-46 auf 21 überführte Fälle mit Begründung, quick-fix/Baseline-Satz streichen, Security-Audit-Zeile und Fall in der Entscheidungs-10-Tabelle ergänzen; AC-27/OE-3-Folgen prüfen. Die Bedingung in `stage-7-plan.md:83` als „mit OE-4 entschieden“ umformulieren.

#### M-03 — Vorab-Plan erklärt dieselbe Task-Beziehung gleichzeitig als „parallel“ und „conflicts with“

- **Severity:** major
- **Dimension:** Consistency
- **Rule:** CONCEPT-02
- **Evidence:** `preliminary-fixes-plan.md:87` Task 1: „`| 1 | Routing-Tabelle in der Spalte | … | Parallel with 12 | Conflicts with 12 |`“; `:98` Task 12: „`| 12 | Fokus im Editor | … | Parallel with 1 | Conflicts with 1, 11 |`“; `:106` Welle 1: „`| 1 | 1; 12, 14, 13 (nacheinander) | getrennte Branches | admin-ui.html, CHANGELOG.md: zweiter Merge rebased | 2 |`“. Template-Regel (`writing-plans`): „`Präzedenz … conflicts_with > depends_on > parallel_with … Ein Widerspruch ist ein Fehler, keine Auflösung.`“ Keine Parallelitätsbehauptung ohne belegte Dateidisjunktheit.
- **Description:** Task 1 und Task 12 werden zugleich als `Parallel with` und `Conflicts with` geführt und zusätzlich zusammen in Welle 1 gelistet, obwohl sich ihre `Files:`-Mengen (`docs/ui/admin-ui.html`, `CHANGELOG.md`) überschneiden. Das ist ein Widerspruch im Task-Vertrag; ein Plan-Validator, der die Präzedenz anwendet, verwirft Welle 1 bzw. die Paarung.
- **Suggestion:** Entweder `Parallel with` bei Task 1/12 streichen und die getrennte Abarbeitung in Welle 1 als reine PR-Reihenfolge dokumentieren (Tasks nicht als parallele Gruppe, Batch-Größe 1), oder die Paarung aus Welle 1 in getrennte Wellen aufteilen. `Conflicts with` klar als Ausschlusskante behalten.

### Minor

#### m-01 — Etappe 3 und Etappe 5 überschneiden sich in einer als parallel erklärten Welle in Doku-Dateien

- **Severity:** minor
- **Dimension:** Consistency
- **Rule:** CONCEPT-07
- **Evidence:** Übersicht `:403` Welle 2 „`| 2 | Etappe 3, Etappe 5 | Etappe 3, Etappe 5 | … | 2 |`“ und `:91` „`Parallel möglich: 5 neben 3 oder 4; …`“; `stage-3-plan.md:690` Modify `docs/guides/framework-reference.md`, `:692` Modify `CHANGELOG.md`; `stage-5-plan.md:496` Modify `docs/guides/framework-reference.md`, `:500` Modify `CHANGELOG.md`.
- **Description:** Anders als für 6c/7 (`:91` „gemeinsam CHANGELOG.md und docs/guides/framework-reference.md, der zweite PR rebased“) und V1/V3 fehlt für 3/5 der Hinweis auf die gemeinsamen Doku-Dateien; die Matrix führt beide als parallele Welle. Die Dateilisten sind nicht disjunkt.
- **Suggestion:** Den Rebase-Hinweis auch für 3/5 aufnehmen („gemeinsam CHANGELOG.md, docs/guides/framework-reference.md; zweiter PR rebased“) oder die beiden Doku-Tasks in eine Reihenfolge zwingen.

#### m-02 — `Files:`-Blöcke lassen Dateien aus, die die jeweiligen Steps ausdrücklich dem Task zuschlagen

- **Severity:** minor
- **Dimension:** Completeness
- **Rule:** CONCEPT-01
- **Evidence:** `stage-3-plan.md:594` „`damit gehört scripts/lib/cli_commands.py zu den Dateien dieses Tasks`“ gegen Task-5-`Files:` `:534-541` (kein `cli_commands.py`); `stage-4-plan.md:472` „`Damit gehört scripts/admin-server.py auch zu diesem Task.`“ gegen Task-3-`Files:` `:406-415` (kein `admin-server.py`) und File Structure `:54` (ordnet `admin-server.py` nur den Tasks 4, 5 zu); Übersicht `:133` führt `scripts/admin-server.py` unter „Etappen-Tasks“ ohne `4/T3`.
- **Description:** Die Ownership-Map ist unvollständig; Tasks, die eine Datei faktisch ändern, erscheinen nicht in der Parallelitäts-/Konfliktprüfung (und in der Übersichtstabelle für V2-Überschneidungen).
- **Suggestion:** `scripts/lib/cli_commands.py` in Task 5 (Etappe 3) und `scripts/admin-server.py` in Task 3 (Etappe 4) in `Files:`, File Structure und die Übersichtstabelle `:133` aufnehmen.

#### m-03 — Veralteter Stand zu PR #1885 („offen“ / „liegt vor“ / V0-Zuordnung) neben „gemergt“

- **Severity:** minor
- **Dimension:** Consistency
- **Rule:** CONCEPT-07
- **Evidence:** Übersicht `:219` „`**Schreibwege (PR #1885, offen, Stand d1959dca):**`“ gegen `:117` „`PR #1888 … und PR #1885 … sind gemergt; origin/main steht auf 324842ac`“ und `:476`; Übersicht `:121` V0 „`PR #1885 mergen (#1860, #1856) | … | liegt vor`“; `:310` „`R-03, #1860, #1856 | V0 (PR #1885)`“; `preliminary-fixes-plan.md:31` „`PR #1885 … beim Schreiben nicht in origin/main`“ und `:24` „`Stand origin/main @ 5d34fc0c`“.
- **Description:** Der Plan-Satz enthält gleichzeitig den erledigten und den offenen Stand von PR #1885. V0 wird noch als Vorab-PR mit „liegt vor“ geführt, obwohl er gemergt ist; Task-Abhängigkeiten in Etappe 2/3/4 verweisen weiter auf „zuerst mergen“. Das kann zu unnötigem Warten oder einem erneuten PR-Versuch führen.
- **Suggestion:** Alle #1885-/V0-Stellen auf „gemergt mit 324842ac“ umschreiben, V0 aus Welle 0 und der Vorab-Tabelle entfernen (oder als erledigt markieren), R-03/#1860/#1856 als erledigt führen und die Schreibwege-Beschreibung auf den gemergten Stand umziehen.

#### m-04 — Veraltete „offene Entscheidung“-Formulierungen und fehlender Entscheidungsvermerk in 6b

- **Severity:** minor
- **Dimension:** Consistency
- **Rule:** CONCEPT-07
- **Evidence:** `stage-7-plan.md:83` „`Lehnt der Nutzer OE-4 ab, entfallen der Eintrag …`“ gegen Übersicht `:341` „`A, entschieden 2027-01-01`“; `stage-3-plan.md:591` „`Der Nutzer bestätigt sie mit OE-6.`“ gegen Übersicht `:343`; `stage-6b-plan.md:111-120` Abschnitt „`Neue offene Entscheidungen`“ ohne den in allen anderen Etappenplänen vorhandenen Satz „`Alle OE-n dieses Abschnitts sind am 2027-01-01 vom Nutzer entschieden …`“ (vgl. `stage-6a-plan.md:109`).
- **Description:** Nach der Entscheidung vom 2027-01-01 lesen sich diese Stellen weiter als offen bzw. als vom Nutzer noch zu bestätigen; 6b lässt den Statusvermerk ganz weg. Die Übersicht ist maßgeblich, die Etappenpläne sollten sie nicht scheinbar überstimmen.
- **Suggestion:** Bedingungssätze auf den entschiedenen Stand umformulieren (OE-4 = A, OE-6 = A) und in 6b denselben Entscheidungssatz wie in den übrigen Etappenplänen ergänzen (oder in allen Plänen die Abschnittsüberschrift auf „Entscheidungen (entschieden)“ ändern).

#### m-05 — Übersicht behauptet eine AC-33-Lücke, die Etappe 6c ausdrücklich schließt

- **Severity:** minor
- **Dimension:** Consistency
- **Rule:** CONCEPT-07
- **Evidence:** Übersicht `:261` „`**offen:** 7 nennt AC-33 nur im Kopf, 6b bis 7 prüfen die 600-Zeilen-Grenze in keinem Task; …`“ gegen `stage-6c-plan.md:721` „`Tests grün, Zeilen zählen (unter 600), commit`“ (und `stage-8b-plan.md:1020`, `stage-9-plan.md:888` mit expliziten `<600`-Prüfungen).
- **Description:** Die AC-33-Zeile ist als Selbstbefund formuliert, widerspricht aber 6c Task 1 Step 3 (und den späteren Prüfungen). Entweder ist die Lücke falsch beschrieben oder die 6c-Prüfung ist nicht als solche erkannt.
- **Suggestion:** AC-33-Zeile an den tatsächlichen Stand anpassen (6c/T1 prüft `<600`; offen bleibt ggf. nur 6b/T2 und 7).

#### m-06 — Übersicht: Task 1 liegt in Phase P1, die Phasen-/PR-Tabelle kennt P1 nicht

- **Severity:** minor
- **Dimension:** Completeness
- **Rule:** CONCEPT-01
- **Evidence:** Übersicht `:431-433` Task-Übersicht „`| 1 | Pläne einchecken | git | P1 | … |`“, Task-Block `:456-457` „`**Phase:** P1` / `**PR:** PR-Docs`“; Phasen- und PR-Grenzen `:414-427` enthält nur P2–P9 und V1–V3.
- **Description:** Jeder Task soll genau einer Phase/PR-Zeile zugeordnet sein; für Task 1 fehlt die Zeile in der Phasentabelle.
- **Suggestion:** Zeile `| P1 | PR-Docs | Task 1 | Pläne eingecheckt, Review ohne offene Major-Befunde |` ergänzen (oder Task 1 einer vorhandenen Phase zuordnen).

#### m-07 — Übersicht: Abhängigkeitstabelle und Mermaid-Diagramm weichen von den Etappenköpfen ab; Welle 3 gruppiert konfliktäre Etappen

- **Severity:** minor
- **Dimension:** Consistency
- **Rule:** CONCEPT-07
- **Evidence:** Übersicht `:100` (Etappe 3) und `:101` (Etappe 4) nennen `#1885` nicht in „Hängt ab von“, obwohl `stage-3-plan.md:28` „`PR #1885 | muss gemergt sein`“ und `stage-4-plan.md:28` „`PR #1885 | muss gemergt sein`“ sagen; Mermaid `:58-89` hat `L --> S2` und `L --> S8a`, aber keine Kante `L` zu 6a/7/8b, obwohl die Tabellenzeilen `:103`, `:106`, `:108` `#1885` nennen; `:404` Welle 3 „`| 3 | Etappe 4, V2 | — | V2 mit jeder Etappe, die scripts/admin-server.py ändert | 1 |`“ gruppiert Etappe 4 und V2 in einer Welle, obwohl Etappe 4 `scripts/admin-server.py` ändert (`stage-4-plan.md:481`) und V2 laut Konfliktspalte mit jeder solchen Etappe kollidiert (Batch-Größe 1).
- **Description:** Die Übersicht ist als Ordnungsinstanz gedacht, ihre Kanten und Wellen sind aber gegenüber den Etappenköpfen unvollständig bzw. in Welle 3 in sich widersprüchlich. Die #1885-Lücke ist über `L → S2` transitiv abgedeckt, die Welle-3-Gruppierung bleibt aber mehrdeutig (parallel oder nacheinander?).
- **Suggestion:** `#1885` in die Zeilen 3 und 4 aufnehmen, die Mermaid-Kanten `L --> S6a`, `L --> S7`, `L --> S8b` ergänzen und Welle 3 in zwei Wellen oder eine klare Reihenfolge („4, dann V2“) auflösen.

#### m-08 — Entscheidung OE-21 = B (höherer Pin) ist nicht als Task/Schritt operationalisiert

- **Severity:** minor
- **Dimension:** Completeness
- **Rule:** CONCEPT-01
- **Evidence:** Übersicht `:357` „`**B** (höherer Pin), entschieden 2027-01-01`“; `stage-6b-plan.md:119` OE-21 B; `:1384` Task 6 Step 6 „`Für harness-roster und always-loaded gilt OE-21 (entschieden: B, höherer Pin).`“; Task-6-`Files:` `:1230-1237` und File Structure `:47-58` nennen `tests/test_context_budgets.py` nicht; Global Constraint `:43` „`Kein neuer Pin in tests/test_context_budgets.py ohne Zustimmung des Nutzers.`“.
- **Description:** Die gewählte Option B ist eine Pin-Erhöhung in `tests/test_context_budgets.py`, aber kein Task besitzt diese Datei, und kein Step nennt den neuen Pin-Wert oder den Nachweis der Zustimmung. Der Implementierer müsste außerhalb der deklarierten Ownership eingreifen oder die Verifikation rot lassen.
- **Suggestion:** In 6b Task 6 (oder Task 1) `tests/test_context_budgets.py` unter `Files:` aufnehmen und einen Step ergänzen: betroffene Pins (`harness-roster`, `always-loaded`) mit gemessenem Ist-Wert und Verweis auf OE-21 B anheben; Global Constraint entsprechend „ohne Zustimmung (Ausnahme OE-21 B)“ präzisieren.

#### m-09 — Issue #1273 ist genannt, aber nicht zugeordnet; Self-Review-Behauptung trifft nicht zu

- **Severity:** minor
- **Dimension:** Completeness
- **Rule:** CONCEPT-01
- **Evidence:** `stage-8a-plan.md:28` „`| Issues | Teilstück von #1273 |`“, `stage-8b-plan.md:29` „`| Issues | Teilstück von #1273 |`“; Befunde-und-Issues-Tabelle der Übersicht `:307-330` enthält keine Zeile #1273; Self-Review `:481` „`Jedes genannte Issue und jeder Befund R-01 bis R-17 hat genau eine Zuordnung.`“
- **Description:** #1273 ist ein offenes Issue mit zwei Rollen-Zuordnungen, aber ohne Zeile in der Zuordnungstabelle; die Selbstprüfung stimmt damit nicht.
- **Suggestion:** #1273 als eine Zeile („8a und 8b: Teilstück Modulmuster“, Verweis auf OE-30) in die Tabelle aufnehmen oder die Self-Review-Aussage auf „erledigte Issues ausgenommen“ eingrenzen.

#### m-10 — Etappe 9 zitiert R-07 für „Kosten“, obwohl R-07 die Tippfehler-Findung ist

- **Severity:** minor
- **Dimension:** Consistency
- **Rule:** CONCEPT-07
- **Evidence:** `stage-9-plan.md:32` „`| Risiko | mittel: Kosten (R-07) und hängende Prozesse. …`“; übersicht `:313` „`| R-07 | V2 | Tippfehler ab 6a teurer, neue Felder kommen hinzu |`“; Umsetzungsreview `:80` „`#### R-07 (niedrig, nicht blockierend, verifizierbar): Tippfehler in Schlüsseln bleiben still`“.
- **Description:** R-07 ist im gesamten Satz die Tippfehler-Findung aus dem Umsetzungsreview, nicht eine Kosten-Risiko-ID der Spec. Die Zuordnung ist irreführend.
- **Suggestion:** `(R-07)` entfernen oder auf die tatsächliche Risiko-ID der Spec (Risikotabelle) verweisen.

#### m-11 — Etappe 8b nimmt an, `not_for` könne im Override verboten sein, obwohl Etappe 2 es ausdrücklich freischaltet

- **Severity:** minor
- **Dimension:** Consistency
- **Rule:** CONCEPT-02
- **Evidence:** `stage-8b-plan.md:915` „`not_for steht auf origin/main nicht in _OVERRIDE_FIELDS …; ist es nach Etappe 2 im Override verboten, ist es im Projekt nur lesbar.`“ gegen `stage-2-plan.md:540` „`not_for kommt in _OVERRIDE_FIELDS.`“ (Task 4 Step 2) und `stage-8b-plan.md:907-913` Tabelle „Role entry … Boundaries“.
- **Description:** Nach Etappe 2 ist `not_for` in `routing-overrides` erlaubt; die konditionale Aussage in 8b ist falsch und stellt die Bearbeitbarkeit der Boundaries im Projekt wieder infrage.
- **Suggestion:** Satz streichen bzw. auf „`not_for` ist im Override seit Etappe 2 erlaubt und im Projekt bearbeitbar“ ändern.

#### m-12 — Kollisionszahlen sind als „Gemessener Umfang“ geführt, obwohl der gemergte Korrekturplan genau diese Zahlen für überholt erklärt

- **Severity:** minor
- **Dimension:** Risk / Assumptions
- **Rule:** CONCEPT-07
- **Evidence:** `stage-4-plan.md:59` „`**Gemessener Umfang:** Der Korrekturplan misst nach den Korrekturen 4 exakte, 66 Token- und 426 Teilwort-Paare (vor seiner letzten Überarbeitung, nicht neu gezählt).`“ und Übersicht `:342` OE-5 „`der Korrekturplan maß 426 (dazu 66 Token, 4 exakte)`“; `docs/plans/2027-01-01-intent-routes-correction-plan.md:187` „`Die frühere Fassung nannte token 66 und substring 426; diese Zahlen sind überholt.`“ und nennt 4 / 70 / 495.
- **Description:** Die Zahlen 66/426 sind dokumentiert veraltet; die Überschrift „Gemessener Umfang“ und die OE-5-Tabellenzeile suggerieren den aktuellen Messstand. Zwar misst Task 2 verbindlich, die Entscheidungsgrundlage wird aber falsch wiedergegeben.
- **Suggestion:** Auf die aktuellen Korrekturplan-Zahlen 4/70/495 umstellen oder „überholt; Task 2 misst verbindlich“ direkt an die Zahl schreiben und die Überschrift in „Letzter dokumentierter Umfang (überholt)“ ändern.

#### m-13 — Etappe 2: „erzeugte Dateien byteidentisch“ gegen erwartete Änderung der Regeldatei-Kopien

- **Severity:** minor
- **Dimension:** Consistency
- **Rule:** CONCEPT-02
- **Evidence:** `stage-2-plan.md:14` Goal „`Die erzeugten Dateien bleiben byteidentisch.`“ und `:31` „`Budget (IC-10) | 0 Bytes, byteidentisch`“; `stage-2-plan.md:450` Task 3 Step 7 „`python3 scripts/sync.py … git status --short darf nur die Regeldatei-Kopien aus der geänderten Konventionsregel zeigen.`“ (Task 3 ändert `rules/2-platform/agent-meta-conventions.md`, `:355`); Übersicht `:241` AC-13 „`byteidentische Ausgabe: 2/T3`“.
- **Description:** Wenn der Sync geänderte Regeldatei-Kopien erzeugt, ist die pauschale Aussage „erzeugte Dateien bleiben byteidentisch“ nicht haltbar; unklar bleibt, welche erzeugten Dateien AC-13 umfasst (nur Agenten-/Baseline-Dateien oder auch Regelkopien).
- **Suggestion:** In Goal/AC-13 ausdrücklich auf die gerenderten Agenten-/Baseline-Dateien eingrenzen und die erwartete Änderung der Regelkopien (außerhalb `tests/fixtures/ac01-baseline`) als zulässige Ausnahme dokumentieren.

#### m-14 — Frontmatter `pipeline_stages.implement` wird uneinheitlich ausgelegt

- **Severity:** minor
- **Dimension:** Consistency
- **Rule:** CONCEPT-07
- **Evidence:** `stage-3-plan.md:3` „`implement: 2`“ (Task 1 ist `feedback`-Issue ohne Code, `:148-162`); `stage-6a-plan.md:3`, `stage-6b-plan.md:3`, `stage-7-plan.md:3`, `stage-8a-plan.md:3`, `stage-8b-plan.md:3` jeweils „`implement: 1`“, obwohl Task 1 dort eine reine Messung durch `tester` mit `Files: Modify: —` und `Commit: —` ist (`stage-6a-plan.md:157-169` usw.); `stage-3-plan.md` setzt die Zahl dagegen erst auf den ersten Codetask.
- **Description:** Nach der Konvention („erster Implementierungs-Task“) müssten die Mess-Task-Pläne `implement: 2` tragen; nach der anderen Lesart („erste Task der Stufe“) wäre Stage 3 `implement: 1`. Beide Lesarten werden im selben Satz verwendet; der Runtime-Einstieg in die Task-Tabelle ist damit unklar.
- **Suggestion:** Eine Auslegung festlegen und alle 13 Frontmatter angleichen; bei den Mess-Task-Plänen entweder `implement: 2` mit Kommentar „Task 1 = Budget-Messung“ setzen oder Stage 3 auf `1` korrigieren und die Konvention dokumentieren.

#### m-15 — AC-32-Abdeckung der Übersicht lässt die neuen UI-Felder/Ansichten aus Etappe 6a aus

- **Severity:** minor
- **Dimension:** Completeness
- **Rule:** CONCEPT-01
- **Evidence:** Übersicht `:260` AC-32 „`**Lücke** aus 1a: #1878, V1; Herkunft: 3/T7; Kollisionen: 4/T5; neue Ansichten: 8a/T5; neue Felder: 8b/T6, T7`“; `stage-6a-plan.md:29` AC-Liste des Kopfes nennt AC-32 nicht; `stage-6a-plan.md:878-880` Task 9 Step 4/5 ergänzt neue Editor-Felder `select`/`rework_from` und die lesende Auswahl-Ansicht/„Check selection“.
- **Description:** AC-32 gilt für jede Funktion der IC-11/IC-14-Tabellen (einschließlich Pipeline-Editor-Felder und Bedienbarkeit). Die neuen Felder und die Auswahlprüfung aus 6a/T9 sind weder in der AC-32-Zeile noch im Etappenkopf als AC-Abdeckung geführt.
- **Suggestion:** AC-32 in die AC-Liste von 6a aufnehmen und in der Übersicht `:260` `6a/T9` (neue Felder/Ansicht) ergänzen.

#### m-16 — Etappe 8a: Importpfad im Code-Snippet widerspricht dem in Etappe 4 festgelegten Modulort

- **Severity:** minor
- **Dimension:** Feasibility
- **Rule:** CONCEPT-07
- **Evidence:** `stage-8a-plan.md:817` „`from lib.routing_collisions import load_collision_baseline`“; `stage-4-plan.md:48` Create `scripts/lib/consistency/routing_collisions.py` und `:68` „`# scripts/lib/consistency/routing_collisions.py`“; Hinweis `stage-8a-plan.md:835` „`routing_collisions liegt laut Plan 4 unter lib.consistency; der Import folgt dem Ort, der dort entstanden ist.`“.
- **Description:** Das Snippet lässt sich so nicht ausführen; der erst danach stehende Hinweis mildert den Fehler, correct ist aber `from lib.consistency.routing_collisions import …`.
- **Suggestion:** Import im Snippet auf `lib.consistency.routing_collisions` korrigieren (den Hinweis danach entfernen oder auf den bereits korrigierten Ort verweisen).

## Nicht geprüft

- Kein Test, kein `sync.py`, kein Browser, keine Messung und kein Code ausgeführt; Lauffähigkeit und Verhalten der Code-Snippets nicht belegt.
- Zeilennummern und Bezüge auf `5d34fc0c`/`324842ac` wurden nicht gegen den Git-Baum nachgeprüft (Pläne sagen das selbst zu; „Nicht geprüft“ dokumentiert es).
- Die Spec wurde nicht vollständig neu reviewt; nur referenzierte Abschnitte (u. a. IC-10, IC-12, IC-14, IC-15, IC-17, AC-1..AC-75, Stufen 2–9) stichprobenartig geprüft.
- Die knappen Etappenpläne 8b und 9 wurden auf Widersprüche zu Entscheidungen, Interfaces und Besitz, nicht auf Vollständigkeit jedes genannten Testfalls geprüft (dokumentierte knappe Fassung).
- Vollständige Prüfung aller 75 AC-Zuordnungen gegen die Spec-Tests nur stichprobenartig (Matrixzeilen gezählt, Einzelzuordnungen exemplarisch geprüft).
- Vorlage `snippets/concept-review-report.md` im Worktree nicht vorhanden; Berichtsform an `docs/reviews/`-Bestand orientiert.

## Verdict

**CHANGES_REQUESTED.** Der Plan-Satz ist strukturell weitgehend template-konform, die AC-Tabelle ist vollständig und die Nutzerentscheidungen sind im Wesentlichen korrekt eingetragen. Vor der Freigabe sind aber drei Majors zu beheben: die Etappe-5/4-Abhängigkeits- und Löschreihenfolge (M-01), die fehlenden Spec-Nachträge zu den beschlossenen Optionen OE-1/3/4/7 einschließlich AC-46 22-vs-21 (M-02) und der Parallel/Conflicts-Widerspruch im Vorab-Plan (M-03). Die Minor-Befunde sollten im selben Durchgang bereinigt werden; ein erneuter Plan-Review nach der Korrektur ist sinnvoll.

**Commit-Vorschlag (nicht ausgeführt):** `docs(reviews): add review of intent routing stage 2-9 plans`
