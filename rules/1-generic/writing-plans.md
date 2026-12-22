# Plan-Schreiben (writing-plans)

Verbindliches Vorgehen, um eine approvte Spec in einen ausführbaren,
taskweisen Plan zu übersetzen. Diese Rule greift nach dem Approval-Gate und vor
der Ausführung (`plan-ledger`). Normativ nur bei aktiviertem Spec/Plan-Workflow.

## Plan-Header (Pflicht)

````markdown
# <Topic> Implementation Plan
> Status: geplant | IN PROGRESS | complete
**Goal:** …            **Architecture:** …      **Tech Stack:** …
**Spec:** <Pfad zur Spec>       # verpflichtend
## Global Constraints
- **Routing:** Alle Implementierungs-/Review-/Commit-Loops laufen über den `orchestrator`; der Main Chat reicht nur den Brief ein und dispatcht keine Worker direkt.
## File Structure
- Modify/Create: <Pfad> — Zweck
---
pipeline_stages:                # PFLICHT, sonst fällt der Plan in den fallback_agent
  implement: 3
---
## Parallelisierungs-Matrix
```mermaid
flowchart TD
  W1["Welle 1 — <n> parallel"] --> W2["Welle 2 — <n> parallel"]
```
| Welle | Tasks | parallel_with | conflicts_with | Batch-Größe |
|---|---|---|---|---|
| 1 | task-1, task-2 | task-1, task-2 | — | 2 |

## Phasen- und PR-Grenzen
Eine Phase ist genau ein PR; Phasen laufen nur parallel, wenn ihre Dateilisten disjunkt sind.
| Phase | PR | Tasks | Gate |
|---|---|---|---|
| P1 | PR-1 | task-1, task-2 | alle Tasks `success`, jede `Verification:` beobachtet grün, kein offener Befund |

## Task-Übersicht
| # | Task | Agent | Phase | Depends on | Parallel with | Conflicts with | Commit |
|---|---|---|---|---|---|---|---|
| 1 | <Task> | <role> | P1 | — | task-2 | — | `type: <subject>` |

### Task <id>: <Titel>
**Agent:** <rolle>
**Files:**
- Modify: <pfad> — <zweck>
- Create: <pfad> — <zweck>
**Interfaces:** <IC-Referenzen>. **Produces:** … **Consumes:** …
**Depends on:** <task-ids> | —
**Parallel with:** <task-ids> | —
**Conflicts with:** <task-ids> | —
**Phase:** <P1..Pn>
**PR:** <PR-n>
**Review-Findings:** <RVW-id> <fixed|accepted|deferred> → <ziel-task> | —
**Verification:** <befehl> → <erwartung>
- [ ] Step 1: Test schreiben (fail)
- [ ] Step 2: implementieren
- [ ] Step 3: Test (pass)
- [ ] Step 4: Live-Verifikation ausführen
- [ ] Step 5: commit
````

- Das `pipeline_stages`-Frontmatter ist **Pflicht** — ohne es fällt ein
  templatekonformer Plan zur Laufzeit in den `fallback_agent`.
- Die `Spec:`-Referenz ist Pflicht und verweist auf den Trace-Anker
  `spec-id: SPEC-<slug>` der Spec.
- Der Plan enthält die drei Pflichtabschnitte `## Parallelisierungs-Matrix`,
  `## Phasen- und PR-Grenzen` und `## Live-Verifikation`.

## Pflichtfelder je Task

Jeder Task trägt genau diese zehn Felder in genau dieser Reihenfolge:

`Agent`, `Files`, `Interfaces`, `Depends on`, `Parallel with`, `Conflicts with`,
`Phase`, `PR`, `Review-Findings`, `Verification`.

- **`Files:` steht vor `Interfaces:`** (Vertragsreihenfolge). Der Parser beendet
  den `Files:`-Block am nächsten bekannten Feld-Header: alles zwischen `Files:`
  und dem nächsten Feld zählt als Ownership. Die Reihenfolge hält dieses Fenster
  klein und eindeutig (nur `Modify:`/`Create:`-Zeilen); Prosa mit `Modify:` in
  diesem Fenster wird zur Ownership, und `Files:` nach `Interfaces:` verschiebt
  die Blockgrenze — deshalb ist `Files:` das erste Feld nach `Agent:`.
- `—` markiert „keine" und ist kein Platzhalter. Ein leeres Pflichtfeld ist
  unzulässig.
- Task-IDs sind kanonisch `task-<n>`.

## Parallelitäts-Kanten

- **`Depends on:`** — Ordnungskante: der Task startet erst, wenn alle genannten
  Tasks `success` sind.
- **`Parallel with:`** — Gruppenzugehörigkeit: die genannten Tasks dürfen im
  selben Barrieren-Batch laufen. Der Planner behauptet damit Dateidisjunktheit;
  der Validator prüft sie.
- **`Conflicts with:`** — Ausschlusskante: die genannten Tasks laufen nie im
  selben Batch, auch bei disjunkten Dateilisten (geteilte Doc-Abschnitte,
  Goldens, Config-Sektionen).
- **Präzedenz (strengste Aussage gewinnt):** `conflicts_with` > `depends_on` >
  `parallel_with` > Dateidisjunktheit. Ein Widerspruch ist ein Fehler, keine
  Auflösung. Keine Parallelitätsbehauptung ohne belegte Dateidisjunktheit.
- Die Routing-Angabe `parallel: false` für den Planner betrifft den
  Planner-Aufruf, nicht die geplante Parallelität der Tasks.

## Parallelisierungs-Matrix

Pflichtabschnitt `## Parallelisierungs-Matrix` mit einem `mermaid`-Block
(Wellen/Batches) und einer Gruppentabelle (`Welle`, `Tasks`, `parallel_with`,
`conflicts_with`, `Batch-Größe`). ASCII-Grafik ist nur erläuternder Zusatz.

- `max_parallel` ist der bestehende Key `max-parallel-agents`; keine Gruppe
  überschreitet diese Obergrenze.
- Ein Matrix-Verstoß (Überlappung, `Depends on`/`Conflicts with` innerhalb einer
  Gruppe, Überbelegung, unbekannte Task-ID) ist ein Fehler — gegen einen
  fehlerhaften Plan wird nicht dispatcht.
- Disjunktheit wird auf den **deklarierten** `Files:`-Mengen geprüft, nicht über
  die kopplungsbewusste `check_plan_file_overlap`-Analyse: die meldet auch
  Import-/Doku-Verweise und würde Gruppen verwerfen, deren Dateilisten disjunkt
  sind. `check_plan_file_overlap` bleibt der Pfad der `FanoutPlan`-Ausführung.
- Ein `Parallel with`/`Conflicts with`-Wert ohne Task-ID (`offen`, leer) erzeugt
  keine Kante und wird als `spec_plan_task_contract`-WARNUNG gemeldet.

## Phasen- und PR-Grenzen

Pflichtabschnitt `## Phasen- und PR-Grenzen` mit der Tabelle
`| Phase | PR | Tasks | Gate |`.

- Jeder Task gehört zu genau einer Phase (`Phase:`) und genau einem PR (`PR:`).
- Eine Phase ist genau ein PR. Phasen laufen nur parallel, wenn ihre Dateilisten
  disjunkt sind.
- Gate je Phase: alle Tasks `success`, jede `Verification:` beobachtet grün und
  kein offener Review-Befund. Erfüllt eine Phase ihr Gate nicht, ist der PR
  nicht merge-fähig.
- `pipeline_stages: {<stage-id>: <schritt-nummer>}` verweist auf die
  Zeilennummer der Task-Übersichtstabelle.

## Review-Findings

- Jeder Task trägt `Review-Findings:` mit stabilen IDs im Format
  `RVW-YYYY-MM-DD-NNN-<k>` und der Form
  `<RVW-ID> <disposition> → <ziel-task>`; `disposition` ist
  `fixed`, `accepted` oder `deferred`.
- `accepted`/`deferred` verlangen eine Begründung in derselben Zeile.
- Ein offener `deferred`-Befund blockiert den Phasenabschluss.

## Live-Verifikation

Pflichtfeld `**Verification:**` je Task in der Form
`<befehl> → <erwartung>`: mindestens ein rot-vor-grün-Befehl und ein
grün-nach-Implementierung-Befehl. Zulässig sind die vorhandenen Prüfwerkzeuge
(`pytest`, `sync.py --validate`, `check_plan_scope.py`, `check_plan_refs.py`,
`doc-index-check.py`, `consistency-check.py`); bei reinen Doku-Tasks sind
Datei-/String-Assertions gleichwertig.

- Nach dem Lauf notiert der Task `verified: <befehl> → <ergebnis>`. „Grün
  angenommen" ist kein Beleg.
- Ein Task ohne `Verification:` oder ohne `→`-Erwartung ist unvollständig.

## File-Structure-Map

- Vor den Tasks steht eine vollständige **File-Structure-Map**.
- Jede Datei wird als `Modify` oder `Create` markiert und mit ihrem Zweck benannt.
- Die Map ist die Grundlage für Ownership und Barrieren der Ausführung.

## Bite-sized TDD-Tasks

- Jeder Task ist **bite-sized**: in einem Durchgang umsetzbar, mit klarer Grenze.
- Jeder Task folgt dem TDD-Zyklus: Test schreiben (fail) → implementieren →
  Test (pass) → Live-Verifikation → commit.
- Ein Task ist erst „done“, wenn der Test tatsächlich beobachtet wurde (nicht nur
  grüne Unit-Tests angenommen).

## Files / Interfaces (Pflicht pro Task)

- **`Files:`** — jede betroffene Datei wird explizit benannt (`Modify`/`Create` +
  Test). Diese Ownership ist der Input für die Disjunktheitsprüfung der
  Parallelisierungs-Matrix und die Barrieren-Gruppen.
- **`Interfaces:`** — `Produces` (was der Task bereitstellt) und `Consumes` (was er
  voraussetzt). Leere Interfaces sind unzulässig; Schnittstellen werden mit Datei,
  Symbol und Signatur präzisiert.
- Reihenfolge: `Files:` **vor** `Interfaces:`.
- Abhängigkeiten zwischen Tasks werden explizit gemacht, damit der Graph-Validator
  Zyklen und Overlaps im `parallel_group` erkennen kann.

## No-Placeholder

- Kein `TODO`, kein `TBD`, kein `...`, kein `<Platzhalter>`, keine leeren
  `Interfaces:`.
- Jeder Task benennt exakte Pfade, Symbole, Signaturen und Commit-Messages.

## Routing und Ausführung

- Alle Implementierungs-, Review- und Commit-Loops (inkl. frischer Subagent pro
  Task, Review-Stufen und Fix-Runden) gehören dem `orchestrator`.
- Der Main Chat reicht nur den Brief/Plan-Pfad an den `orchestrator` und dispatcht
  keine Worker direkt; `subagent-driven-development` und ähnliche Loops laufen nur
  innerhalb eines vom `orchestrator` gestarteten Loops.

## Self-Review

- Vor der Freigabe des Plans wird der Plan gegen die Spec geprüft: Deckt jeder
  Acceptance-Criterion mindestens einen Task ab? Hat jeder Task einen Test? Ist die
  Traceability (`Spec` ↔ Task-ID ↔ Test) vollständig?
- Der Plan erfüllt den Vertrag selbst: zehn Pflichtfelder je Task, Mermaid-Matrix,
  Phasen-/PR-Tabelle, je Task mindestens eine `Verification:`-Zeile.
- Das Ergebnis der Self-Review wird im Plan festgehalten, nicht nur gedacht.
