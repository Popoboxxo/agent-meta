# Review Runde 2 — Intent-Routing Plan-Satz Etappen 2–9

> **Gegenstand:** 13 Pläne unter `docs/plans/2027-01-01-intent-routing-*` (Overview, Vorab V1–V3, Etappen 2, 3, 4, 5, 6a, 6b, 6c, 7, 8a, 8b, 9)
> **Reviewer:** concept-reviewer
> **Datum:** 2027-01-01
> **Basis:** Worktree `.tmp/wt-routing-plan`, Branch `docs/intent-routing-stages-2-9-plan`, HEAD `79161b76` mit unstaged Änderungen in 12 Plandateien; Vorbericht `docs/reviews/2027-01-01-intent-routing-plans-review.md`
> **Verdict:** APPROVED — 0 critical, 0 major, 4 minor, 2 info (alle 3 Majors und 16 Minors der Runde 1 behoben)

## Scope

Gelesen und gegen die Runde-1-Befunde geprüft:

- `docs/plans/2027-01-01-intent-routing-stages-2-9-overview-plan.md` (vollständig)
- `docs/plans/2027-01-01-intent-routing-stage-5-plan.md` (vollständig, neuer Task 7)
- `docs/plans/2027-01-01-intent-routing-stage-{2,3,4,6a,6b,6c,7,8a,8b,9}-plan.md` (Kopf, Frontmatter, Task-Tabellen, betroffene Task-Blöcke und Self-Review)
- `docs/plans/2027-01-01-intent-routing-preliminary-fixes-plan.md` (Kopf, Task-1/12-Blöcke, Wellenmatrix)
- `docs/reviews/2027-01-01-intent-routing-plans-review.md` (Befunde M-01..M-03, m-01..m-16)
- `docs/specs/2026-12-31-intent-routing-manifest-spec.md`: IC-2, IC-9, AC-33, AC-46, Stufe 7 (:2159-2188), Entscheidungstabelle (:2165-2178)
- `config/review-rules/concept.yaml` (Regel-Index CONCEPT-01..07)

Kein Test, kein Sync, kein Code ausgeführt. Keine Pläne und nicht den Vorbericht geändert.

## Prüfung der Runde-1-Befunde

| ID | Status | Evidenz (Datei:Zeile) |
|---|---|---|
| **M-01** | **behoben** | `stage-5-plan.md:27` „`Hängt ab von \| Etappe 2 und Etappe 4 (Etappe 4 liefert effective_signal_pipelines und is_resolved)`“; `:66` konsumiert beide aus Etappe 4; `:292` „`dieser Task nutzt sie nur`“; `:569` Self-Review; `overview-plan.md:71` `S4 --> S5`; `:107` Abhängigkeit „`2, 4`“; `:409-411` Etappe 5 in Welle 4 nach Welle 3 (Etappe 4); `:419` Begründung; `stage-4-plan.md:258` Löschung durch Etappe 5 bleibt konsistent (4 vor 5) |
| **M-02** | **behoben** | `stage-5-plan.md:58` File-Structure-Zeile `Modify docs/specs/2026-12-31-intent-routing-manifest-spec.md … 7`; `:532-550` neuer Task 7 mit 5 Schritten zu OE-1/3/4/7; `:543` Verweis auf Runde-1-Befund M-02; `overview-plan.md:279` AC-46 mit „`Spec-Nachtrag 21 Fälle: 5/T7`“; `stage-7-plan.md:83` nennt „`Etappe 5, Task 7`“ für die Zusatzzeile. Gegen die Spec geprüft: `spec:329-338` IC-2 ohne `warnings`/`detail_file` (OE-1 offen); `:1989` „`alle 22 überführten Fälle`“ (OE-7); `:2182` bereits durch Revision 14 ersetzt (Step 3 erkennt das); `:2184` alter quick-fix-/Security-Audit-Satz vorhanden; `:2165-2178` Tabelle ohne Security-Audit-Zeile; `:653-655` `resolved_by: accepted` für `code-reviewer:Audit ~ security-auditor:Audit` (OE-4/IC-9) |
| **M-03** | **behoben** | `preliminary-fixes-plan.md:87` Task 1 `Parallel with: —`, `Conflicts with: 12`; `:98` Task 12 `Parallel with: —`, `Conflicts with: 1, 11`; `:106` Welle 1 nur Task 1 (Batch 1); `:107` Welle 2 „`12, 14, 13 (nacheinander)`“ (Batch 1); `overview-plan.md:407-408` ebenso |
| **m-01** | **behoben** | `overview-plan.md:409-410` Etappe 3 (Welle 2) und Etappe 4 (Welle 3) getrennt, Etappe 5 erst Welle 4; `:96` Parallel-Liste nennt 3/5 nicht mehr; `stage-5-plan.md:27` Abhängigkeit von 4 |
| **m-02** | **behoben** | `stage-3-plan.md:541` `Modify scripts/lib/cli_commands.py` in Task-5-Files, `:595` Step 4; `stage-4-plan.md:413` `Modify scripts/admin-server.py` in Task-3-Files, `:473` Step 4, `:54` File Structure „`3, 4, 5`“; `overview-plan.md:138` `4/T3` |
| **m-03** | **behoben** | `overview-plan.md:122` Voraussetzung erfüllt, `:126` V0 „`erledigt: PR #1885 gemergt (324842ac)`“, `:224` „`gemergt mit 324842ac`“, `:315` „`erledigt mit PR #1885`“; `preliminary-fixes-plan.md:31` „`ist gemergt (PR #1885, origin/main 324842ac)`“; alle Etappenköpfe „PR #1885 \| gemergt (324842ac)“ (`stage-2:28`, `stage-3:28`, `stage-4:28`, `stage-6a:27`, `stage-7:27`, `stage-8a:27`, `stage-8b:28`) |
| **m-04** | **behoben** | `stage-7-plan.md:83` „`OE-4 ist am 2027-01-01 entschieden (A)`“; `stage-3-plan.md:592` „`mit OE-6 (entschieden: A) bestätigt`“; `stage-6b-plan.md:114` Entscheidungssatz ergänzt; ebenso `stage-6a:109`, `stage-6c:83`, `stage-8a:106`, `stage-8b:112`, `stage-9:101` |
| **m-05** | **behoben** | `overview-plan.md:266` nennt 6c/T1 (`<600`), 9/T7 (`wc -l`, `<600`), 8a/8b Global Constraint und „**offen:** 6b und 7“; Belege `stage-6c-plan.md:721`, `stage-9-plan.md:888`; in 6b/7 keine 600-Prüfung (grep ohne Treffer) |
| **m-06** | **behoben** | `overview-plan.md:425` Zeile `\| P1 \| PR-Docs \| Task 1 \| …`; `:443` Task-Übersicht Task 1 `Phase P1` (neue Phasen-ID-Kollision siehe R2-01) |
| **m-07** | **behoben** | `overview-plan.md:105-106` #1885 in „Hängt ab von“ für 3 und 4; Mermaid `:61-66`, `:85` Kanten `L` zu S6a/S7/S8b/S8a; `:409-411` Welle 3 nur Etappe 4, V2 in Welle 4; V2-Konfliktspalte `:411` unverändert konsistent |
| **m-08** | **behoben** | `stage-6b-plan.md:43` Global-Constraint-Ausnahme „`OE-21 B (entschieden 2027-01-01, Pin auf gemessenen Wert anheben)`“; `:58` File Structure Task 6 `Modify tests/test_context_budgets.py`; `:1241` Task-6-`Files:`; `:1388-1389` Step 6/7 mit Pin-Anhebung; `:161` Task-Übersicht |
| **m-09** | **behoben** | `overview-plan.md:333` `\| #1273 \| 8a, 8b \| Teilstück Modulmuster (OE-30) \|`; `:491` Self-Review-Aussage trifft jetzt zu; `stage-8a:28`, `stage-8b:29` |
| **m-10** | **behoben** | `stage-9-plan.md:32` „`mittel: Kosten und hängende Prozesse. …`“ ohne `(R-07)` |
| **m-11** | **behoben** | `stage-8b-plan.md:915` „`not_for ist im Override seit Etappe 2 erlaubt und im Projekt bearbeitbar.`“ |
| **m-12** | **behoben** | `stage-4-plan.md:59` „`Letzter dokumentierter Umfang (überholt): … 4 exakte, 70 Token- und 495 Teilwort-Paare …`“; `overview-plan.md:348` OE-5 ebenso („`66 und 426 sind überholt`“) |
| **m-13** | **behoben** | `stage-2-plan.md:14` Goal „`Die gerenderten Agenten- und Baseline-Dateien bleiben byteidentisch (AC-13); geänderte Kopien der geänderten Konventionsregel sind die dokumentierte Ausnahme (Task 3, Step 7)`“; `:31` Kopf-Tabelle; `:450` Step 7 (Übersichts-Zelle :246 bleibt Kurzform, siehe I2-02) |
| **m-14** | **behoben** | Einheitliche Auslegung „erster Task, der Produktdateien schreibt“: `overview:3` 1, `preliminary:3` 1, `stage-2:3` 1, `stage-3:3` 2 (Task 1 `:148-162` `Modify: —`, Task 2 Code `:164`), `stage-4:3` 1, `stage-5:3` 1, `stage-6a:3` 2 (Task 1 `:157-161` `Modify: —`, Task 2 `:182`), `stage-6b:3` 2 (`:166` Messung, `:189` Code), `stage-6c:3` 1, `stage-7:3` 2 (`:120-124` Messung, `:139` Code), `stage-8a:3` 2 (`:152-156` Messung, `:170` Code), `stage-8b:3` 2 (`:159-163` Messung, `:176` Code), `stage-9:3` 1 (`:151` Code) |
| **m-15** | **behoben** | `stage-6a-plan.md:29` AC-Liste „`32 (neue Felder und Auswahlprüfung, Task 9)`“; `overview-plan.md:265` AC-32 ergänzt „`neue Felder und Auswahlprüfung: 6a/T9`“ |
| **m-16** | **behoben** | `stage-8a-plan.md:817` `from lib.consistency.routing_collisions import load_collision_baseline`; `:835` Hinweis auf `lib.consistency.routing_collisions` |

## Regressionsprüfung der Korrekturen

- **Wellen vs. Abhängigkeiten/Dateiüberschneidungen:** Welle 0 (V1, V3) → 1 (2) → 2 (3) → 3 (4) → 4 (5, V2) → 5 (6a) → 6 (6b) → 7 (6c, 7) → 8 (8a) → 9 (8b, 9/T1–T4) → 10 (9/T5–T6 und Rest) deckt alle Kopf-Abhängigkeiten (`overview:104-114`) ab. Etappe 5 und V2 in Welle 4 teilen nur `CHANGELOG.md` (`stage-5:496-503` vs. `preliminary:55-67`; kein `admin-server.py`, kein `admin-ui.html` in Etappe 5); 6c/7 und 8b/9-Files sind im Rahmen der genannten Rebase-/Merge-Hinweise (`overview:96`, `:146`, `:411`) konsistent.
- **Neuer Task 7 (Etappe 5):** Ownership sauber (`stage-5:58`, `:536`, `:543`, Wave 1 `:113`); parallele Tasks 1/2/7 disjunkt (`stage-5:141-143`, `:287-291`, `:536`; Self-Review `:567`); Task 6 wartet jetzt auf task-5 und task-7 (`stage-5:134`, `:522`). AC-46 bleibt durchgängig 21 (Stage-5-Kopf `:62`, Task 2 `:312`/`:346`, Task 7 `:547`, Übersicht `:279`). Spec-Behauptungen des Tasks stimmen mit der Spec überein (siehe M-02-Tabelle); Verification-Schwäche bei `Security-Audit` siehe R2-03.
- **Frontmatter:** Alle 13 Pläne tragen `pipeline_stages`, `status: DRAFT`, `spec-id: SPEC-intent-routing-manifest`, `klasse`; `implement`-Werte sind konsistent (m-14).
- **Etappe 7 OE-4:** `stage-7-plan.md:83` verweist für die Spec-Zusatzzeile korrekt auf Etappe 5, Task 7; die dortige Tabellenzeile/`not`-Ergänzung (`stage-7:491`, `:505-506`) passt zur entschiedenen Option A.
- **Etappe 6b Task 6:** Schritte 1–10 lückenlos neu nummeriert (`stage-6b:1251-1392`), keine verwaisten „Step 7/8“-Verweise; File Structure `:58` und Task-Übersicht `:161` stimmen mit dem Task-Block `:1230-1241` überein.
- **Zählungen:** Task-Zahlen der Übersicht (`overview:104-114`) stimmen mit den Task-Blöcken überein (2=9, 3=9, 4=7, 5=7, 6a=11, 6b=9, 6c=4, 7=5, 8a=7, 8b=9, 9=8); Etappe 5 = 7 Tasks. Datei-Angaben „ca. N“ sind konsistent zu den Etappenköpfen (exakte Dateizählung nicht geprüft).
- **Positivliste erneut:** AC-Tabelle 1–75 lückenlos/einmalig (`overview:234-308`); Entscheidungstabelle Ergebnis-Spalte OE-1..OE-43 (ohne OE-14) alle A außer OE-21 = B, VE-1..VE-5 A (`overview:344-399`); keine `TODO`/`TBD`/Platzhalter (`...` nur Code-/Signatur-Notation); alle Pläne bleiben DRAFT, kein Plan setzt `APPROVED`.

## Findings

### Major

Keine.

### Minor

#### R2-01 — Phasen-IDs P1–P3 kollidieren zwischen Übersicht und Vorab-Plan

- **Severity:** minor
- **Dimension:** Consistency
- **Rule:** CONCEPT-07
- **Evidence:** `overview-plan.md:425` „`| P1 | PR-Docs | Task 1 | …`“, `:426-427` „`P2 | PR-S2 …`“, „`P3 | PR-S3 …`“ gegen `preliminary-fixes-plan.md:114-116` „`| P1 | V1 | 1 |`“, „`| P2 | V2 | 2–11 |`“, „`| P3 | V3 | 12, 14, 13 …`“.
- **Description:** Mit der neuen P1-Zeile (Fix zu m-06) tragen beide Dokumente für P1 bis P3 unterschiedliche Bedeutungen. Eine Phase-Angabe „P1“ oder „P2“ ist ohne Dateikontext mehrdeutig; das war für P2/P3 schon vorher latent und gilt jetzt für alle drei.
- **Suggestion:** Vorab-Phasen eindeutig benennen (z. B. `PV1`, `PV2`, `PV3` oder `V1-PR`, `V2-PR`, `V3-PR`) oder in der Übersicht die Zeile PR-Docs z. B. als `P-Docs` führen.

#### R2-02 — Übersicht behauptet weiter „nicht reviewt“, obwohl der Review vorliegt und zitiert wird

- **Severity:** minor
- **Dimension:** Consistency
- **Rule:** CONCEPT-07
- **Evidence:** `overview-plan.md:13` „`**Keiner der Pläne dieses Satzes wurde reviewt, und kein Code daraus wurde ausgeführt.**`“; `:481` „`Die Pläne wurden nicht reviewt.`“ gegen `stage-5-plan.md:543` „`**Review-Findings:** M-02 des Reviews docs/reviews/2027-01-01-intent-routing-plans-review.md`“ und den vorhandenen Vorbericht.
- **Description:** Die Selbstaussage der Übersicht ist nach Runde 1 sachlich falsch. Sie ist zudem die Begründung dafür, dass die Pläne noch nicht freigegeben sind; tatsächlich fehlt nur die Nutzerfreigabe, nicht der Review.
- **Suggestion:** Beide Stellen auf den Stand bringen, z. B. „Review am 2027-01-01 durchgeführt (Runde 1: CHANGES_REQUESTED, Befunde in Runde 2 behoben); Code nicht ausgeführt; Freigabe durch den Nutzer steht aus.“ `Status: DRAFT` bleibt unverändert.

#### R2-03 — Task-7-Verification zu `Security-Audit` unterscheidet nicht vor/nach der Änderung

- **Severity:** minor
- **Dimension:** Consistency / Feasibility
- **Rule:** CONCEPT-07
- **Evidence:** `stage-5-plan.md:544` „`git grep -n "Security-Audit" -- docs/specs/… → Tabellenzeile zu Entscheidung 10`“; die Spec enthält „Security-Audit“ bereits heute in `spec:884` („`Trigger wie „Security-Audit“`“) und `spec:2184` („`(„Security-Audit“)`“), auch ohne die neue Tabellenzeile.
- **Description:** Der Befehl ist schon vor Step 4 grün und belegt daher nicht, dass die Zusatzzeile in der Tabelle zu Entscheidung 10 angelegt wurde.
- **Suggestion:** Tabellenspezifisch prüfen, z. B. `git grep -n "| Security-Audit |" -- docs/specs/…` oder `git grep -n "Security-Audit.*security-auditor\|security-auditor.*not_for an code-reviewer"`.

#### R2-04 — Etappe 4 liest sich weiter als „empfohlen nach Etappe 3“, obwohl OE-9 = A und die Wellenmatrix 3 vor 4 festlegen

- **Severity:** minor
- **Dimension:** Consistency
- **Rule:** CONCEPT-07
- **Evidence:** `overview-plan.md:96` „`Reihenfolge: 3 vor 4 (OE-9)`“, `:419` „`Die Wellen 2 bis 4 sind streng nacheinander: 3 vor 4 (OE-9), 4 vor 5.`“, `:352` OE-9 Ergebnis A; dagegen `overview-plan.md:70` Mermaid-Kante „`S3 -. "empfohlen, OE-9" .-> S4`“, `:106` „`empfohlen nach 3`“ und `stage-4-plan.md:27` „`Empfohlen nach Etappe 3, … (OE-9)`“.
- **Description:** Die entschiedene Option A und die Wellenmatrix behandeln 3 vor 4 verbindlich; Kopf und Diagramm stufen dieselbe Reihenfolge weiter als Empfehlung herab. Für den Umsetzenden ist nicht klar, ob 3 und 4 parallel starten dürfen.
- **Suggestion:** Formulierung auf den entschiedenen Stand „3 vor 4 (OE-9)“ umstellen und die Mermaid-Kante als feste Kante zeichnen (oder den Empfehlungsvorbehalt ausdrücklich als „nicht parallel“ auflösen).

### Info

#### I2-01 — 600-Zeilen-Grenze wird AC-33 zugeschrieben, Spec-AC-33 enthält sie nicht

- **Severity:** info
- **Dimension:** Consistency
- **Rule:** CONCEPT-07
- **Evidence:** `overview-plan.md:33` „`Neue Module unter 600 Zeilen (AC-33)`“ und `:266` „`6b und 7 prüfen die 600-Zeilen-Grenze in keinem Task`“; `spec:1967` AC-33: „`Neue Dateien nutzen nur stdlib und PyYAML, laufen unter Python 3.9, enthalten keinen Vergleich mit einem Providernamen und erzeugen keinen Importzyklus`“ — ohne Zeilengrenze.
- **Description:** Die 600-Zeilen-Regel stammt aus der Projekt-Arbeitsregel (`AGENTS.md`), nicht aus AC-33. Die Prüfaussage in m-05 ist dadurch auf eine falsche Anforderung gestützt; inhaltlich bleibt die Regel sinnvoll.
- **Suggestion:** Verweis auf die Projektregel statt AC-33 setzen (z. B. „Arbeitsregel neue Module <600 Zeilen“) oder die Zeilengrenze in der Spec-Abnahme ausdrücklich benennen.

#### I2-02 — AC-13-Zeile der Übersicht nennt die Regelkopie-Ausnahme nicht

- **Severity:** info
- **Dimension:** Consistency
- **Rule:** CONCEPT-07
- **Evidence:** `overview-plan.md:246` „`| 13 | 2/T2 (Leser); byteidentische Ausgabe: 2/T3 |`“; Ausnahme dokumentiert in `stage-2-plan.md:14`, `:31`, `:450`.
- **Description:** Die pauschale Kurzform der AC-Tabelle liest sich weiterhin absolut; die Ausnahme steht nur im Etappenplan. Kein Widerspruch im Ablauf, aber die Übersichtszeile könnte beim Abgleich stolpern.
- **Suggestion:** Optional in der AC-13-Zelle „byteidentische Ausgabe: 2/T3 (Ausnahme: Kopien der geänderten Konventionsregel)“ ergänzen.

## Nicht geprüft

- Kein Test, kein `sync.py`, kein Browser, keine Messung und kein Code ausgeführt; Lauffähigkeit der Code-Snippets nicht belegt.
- Zeilennummern und Git-Bezüge auf `5d34fc0c`/`324842ac` nicht gegen den Git-Baum nachgeprüft.
- Die Spec wurde nicht vollständig neu reviewt; geprüft wurden nur die von M-02/R2-Befunden berührten Abschnitte (IC-2, IC-9, AC-33, AC-46, Stufe 7, Entscheidungstabelle).
- Datei-Zählungen „ca. N Dateien“ der Etappenköpfe/Übersicht nicht exakt nachgezählt; nur Task-Zahlen und Überschneidungsrelevanz stichprobenartig abgeglichen.
- Etappenpläne 2, 3, 4, 6a, 6c, 7, 8a, 8b, 9 nicht vollständig neu gelesen; geprüft wurden die geänderten Stellen, Kopf/Frontmatter, Task-Tabellen und Self-Review-Ansprüche.

## Verdict

**APPROVED.** Alle drei Majors der Runde 1 sind strukturell behoben: Etappe 5 ist von Etappe 4 abhängig und sauber in die Wellen 0–10 einsortiert (M-01), die Spec-Nachträge OE-1/3/4/7 sind als Etappe-5-Task 7 mit Files, Schritten, AC-46-Bezug und Spec-konsistenten Fundstellen verankert (M-02), und der Parallel/Conflicts-Widerspruch im Vorab-Plan ist aufgelöst (M-03). Auch alle 16 Minors sind behoben. Die verbleibenden vier Minor- und zwei Info-Befunde sind Formulierungs- bzw. Evidenzschärfungen und blockieren die Freigabe nicht. Die Pläne bleiben `Status: DRAFT`; die Nutzerfreigabe steht weiterhin aus.

**Commit-Vorschlag (nicht ausgeführt):** `docs(reviews): add round-2 review of intent routing plans`
