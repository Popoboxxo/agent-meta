# Orchestrator-Handback bei offenen Background-Reports — Spec

> Status: APPROVED (2026-12-08)
> Datum: 2026-12-08 | Basis: `main` @ `87f68a5e`
> Issue: #1176
> Klasse: **L / Bounded mit Review-Loop** (F7-Abwägung in §3)
> Trace-Anker: `spec-id: SPEC-orchestrator-handback-waiting-2026-12-08`
> Sprache: Deutsch (interne Doku), Code/Symbole Englisch

## 1. Problem

**Gemeldetes Symptom (Issue #1176, live beobachtet):** Orchestrator-Sessions beenden
ihren Turn, während sie auf asynchrone Sub-Agenten warten; die Harness erzwingt dabei
einen vorzeitigen `SubagentHandback`. Der Parent wertet den Track danach als
abgeschlossen. Zwei Beispiele aus diesem Repo (Eltern-Brief, 2026-12-08):

- eine PR-C-Kette meldete `completed` mit 0 Commits und ohne PR;
- ein Spec-Track gab mitten im Dispatch zurück.

Das ist kein Anzeigeproblem: der Parent trifft die Abschluss-Entscheidung anhand des
Reports.

**Mechanismus im Repo:**

1. **Auftrag ohne umsetzbaren Zustand.** Das Orchestrator-Template verlangt bei
   `subagent-background: always` ausdrücklich einen Turn-Abschluss *ohne* finalen
   Hand-back (`agents/1-generic/orchestrator.md:246`) und erlaubt einen
   „status-only turn without handback" (`:288`).
2. **Kein handback-freier Turn existiert.** Der Subagent-Report-Kanal ist das
   harness-eigene `SubagentHandback`-Tool (`hooks/1-generic/lib/hook_common.sh:271`,
   bekannt seit `hook_common` v1.8.1 `:5`). Der Parent erhält bei jeder Idle-Runde
   des Kindes eine `<background-result kind="subagent">`-Nachricht
   (`agents/1-generic/orchestrator.md:246`; `CHANGELOG.md:122-127`). Idle tritt ein,
   wenn der Turn endet — die Harness liefert also immer einen Report, ob der
   Orchestrator will oder nicht.
3. **Der Output-Contract hat keinen nicht-terminalen Zustand.**
   `PLAN_STATUS: done|partial|blocked` und `STATUS: done · RESULT: …`
   (`agents/1-generic/orchestrator.md:373-387`). Die Barrier-Enums kennen ebenfalls
   kein Warten: `BarrierEntry.status = success|failed|timeout`
   (`scripts/lib/orchestration.py:142`), `BarrierResult.status` ergänzt `partial`
   (`:155`), Aggregation `:521-529`.
4. **Der Parent zählt jeden Report als Abschluss.** BARRIER-Schritt 3:
   „[N] agents completed" nach N distinkten Reports
   (`agents/1-generic/orchestrator.md:269`); ein Worker ohne Report zählt als
   `failed` (`:272`). Ein vorzeitiger Handback ist ein Report → Abschluss. Es gibt
   kein Feld, das der Parent prüfen könnte.
5. **Widersprüchliche Worker-Regel ohne Gegenstück.** Worker-Templates verbieten
   „waiting"-Platzhalter kategorisch (`agents/1-generic/test-executor.md:47-49`,
   `agents/1-generic/code-reviewer.md:225`), aber für den Orchestrator, dessen
   Aufgabe das Warten über Turn-Grenzen ist, existiert kein Gegen-Contract.
6. **Bekannter Vorlauf.** `docs/superpowers/plans/2026-11-10-backlog-roadmap.md:103`
   führt #1176 als „TEILWEISE … Subagent, ungeprüft";
   `docs/analysis/2026-11-15-fable-orchestration-rollout-audit.md:135-136` hält fest,
   dass Worker-Control nur für Claude existiert und der Handback-Contract heute nur
   „final message mit STATUS/RESULT" ist; `docs/superpowers/plans/2026-11-11-phase-d-guards-hooks.md:480`
   nennt Harness-Verhalten „extern, nicht reproduzierbar im Repo". Die Response-Envelope-
   Felder sind ausdrücklich offen (`docs/concepts/a2a-handoff-protocol.md:787`).

**Fazit:** Die Ursache ist eine Lücke im Report-Contract (kein nicht-terminaler
Zustand) plus eine Parent-Regel, die jeden Report als Completion zählt. Beides ist
provider-neutral im Repo adressierbar; die Harness selbst bleibt unverändert.

## 2. Ziel

1. Ein maschinenlesbarer, nicht-terminaler Report-Zustand unterscheidet „warte auf
   Background-Reports" von einem finalen Handback.
2. Der Parent erkennt beides: Waiting-Reports schließen den Track nicht ab;
   finale Reports mit offenen Punkten sind ein Contract-Verstoß statt Erfolg.
3. Kein Deadlock und keine erfundene Completion: fehlt ein Report, bleibt das
   bestehende `failed`-Verhalten (`orchestrator.md:272`).
4. Rückwärtskompatibel: Worker ohne Marker behalten die heutige Semantik.
5. Testbar ohne Live-LLM: Template-Render-Assertions, reine Python-Helper-Tests,
   eine Canary-Regel.

## 3. Klassifikation (F7)

| Kriterium | Befund |
|---|---|
| Dateizahl | Kern 4-5 Dateien (`orchestrator.md`, `orchestration.py`, Test, A2A-Doc, CHANGELOG) + mechanische Rebaselines (~15: topology-/compact-/slimming-Goldens, standalone, ac01-Hashes) → >20 als Signal |
| Contract | ja, aber **additiv und rückwärtskompatibel** im freitextlichen Report; kein Schema-File, kein Datenmodell |
| Subsysteme | eines: Orchestration/Report |

**Entscheidung: L (Bounded mit Review-Loop).** Gegenargument: ein betroffener Contract
kann nach F7 Architectural auslösen. Dagegen spricht hier, dass die Änderung kein
öffentliches Interface bricht, kein Schema/Datenmodell anfasst und auf ein Subsystem
begrenzt ist; die Dateizahl kommt überwiegend aus mechanischen Golden-Rebaselines,
die F7 ausdrücklich nur als Zusatzsignal zählt. `concept-driven-dev` mit
`specify → review → approve → plan` ist damit angemessen.

## 4. Nicht-Ziele

- Kein Harness-Eingriff: `SubagentHandback` bleibt harness-eigen, kein Fork, kein
  neues Tool.
- Keine Änderung an `schemas/a2a-handoff.schema.json` in dieser Spec (OQ-3).
- Kein Polling, kein Sleep, keine Barriere-Behauptung im Warten.
- Kein neues Worker-Control-Tool und keine Provider-spezifische Nudge-Mechanik
  (OQ-6).
- Keine Änderung am Foreground-Verhalten (`#506`-Sync-Call-Vertrag bleibt wörtlich,
  `orchestrator.md:241`).
- Keine Änderung an `render_barrier_result`-Ausgabe für bestehende Statuswerte.

## 5. Evidenz

| Fakt | Quelle | Status |
|---|---|---|
| Waiting-Turn „ohne Hand-back" gefordert | `agents/1-generic/orchestrator.md:246`, `:288` | verifiziert (gelesen) |
| Subagent-Report-Kanal = `SubagentHandback` | `hooks/1-generic/lib/hook_common.sh:271`, `:5` | verifiziert |
| Background-Report-Modell (Opencode) | `config/provider-capabilities.yaml:245-261`, `agents/1-generic/orchestrator.md:246`; `CHANGELOG.md:122-127` | verifiziert (source-dokumentiert; Live-Teil [LIVE-OFFEN]) |
| Kein nicht-terminaler Status im Barrier-Modell | `scripts/lib/orchestration.py:142`, `:155`, `:521-529` | verifiziert |
| Output-Contract ohne Waiting | `agents/1-generic/orchestrator.md:373-387` | verifiziert |
| Status-Tabelle kennt `in_progress` | `snippets/orchestrator/status-table.md:9` | verifiziert |
| Worker verbieten „waiting"-Platzhalter | `agents/1-generic/test-executor.md:47-49`; `agents/1-generic/code-reviewer.md:225` | verifiziert |
| Handback-Kontrakt heute nur „final message" | `docs/analysis/2026-11-15-fable-orchestration-rollout-audit.md:135-136` | verifiziert |
| Harness-Verhalten extern | `docs/superpowers/plans/2026-11-11-phase-d-guards-hooks.md:480` | verifiziert |
| Live-Handback der Harness selbst | nicht im Repo reproduzierbar | **UNVERIFIED** |

## 6. Begriffe

| Begriff | Bedeutung |
|---|---|
| Terminaler Report | Report eines Workers mit Endergebnis (`success`/`failed`/`timeout`); einzige Basis für „completed" |
| Waiting-Report | Zwischen-Report des Orchestrators: Arbeit läuft, Reports fehlen, kein Endergebnis |
| Handback | Turn-Ende des Subagenten mit Report an den Parent (harness-eigen) |
| Premature Final Handback | Terminaler Report, obwohl offene Reports oder offene Ledger-Tasks existieren |
| Ledger | Plan-Datei mit Checkboxen (`plan-ledger`), Pfad im Report |

## 7. Interface Contracts

### IC-1 — Report-Contract des Orchestrators (Template)

Gilt ausschließlich bei `SUBAGENT_BACKGROUND_ALWAYS` (heute Opencode,
`config/provider-capabilities.yaml:249`). Jeder Orchestrator-Report beginnt mit genau
einer Zustandszeile:

```
HANDOFF_STATE: waiting | final
```

Waiting-Form (Turn endet, Arbeit läuft):

```
HANDOFF_STATE: waiting
PENDING_REPORTS: <n>                 # n >= 1, Anzahl dispatchter Worker ohne terminalen Report
PENDING: <worker-1>, <worker-2>      # stabile Referenzen (Agent oder Task-ID)
SUMMARY: <1 Satz: was läuft>
<Status-Tabelle mit in_progress-Zeilen>
```

Finale Form (nur bei vollständiger Barriere):

```
HANDOFF_STATE: final
PENDING_REPORTS: 0
PLAN_STATUS: done | partial | blocked
COMPLETED: <steps>
PENDING: <offen>                    # fachlich offene Punkte, NICHT laufende Worker
SUMMARY: <1-2 Sätze>
LEDGER: <pfad> (n open)              # wenn ein Plan-Ledger existiert
```

Regeln:

- `PLAN_STATUS` und der Direktantwort-Contract (`STATUS: done · …`,
  `orchestrator.md:386`) sind nur in der finalen Form erlaubt.
- `final` ist unzulässig, solange `PENDING_REPORTS > 0`, eine Status-Tabellen-Zeile
  `pending`/`in_progress` ist oder das referenzierte Ledger offene Checkboxen hat.
- `blocked` bleibt terminal (Eskalation an `main_chat`), darf aber `PENDING` als
  fachlich offen nennen.
- Ein Waiting-Report ist der reguläre Turn-Abschluss; die Formulierung „ohne
  Hand-back" wird unter dem Flag ersetzt (IC-5).

### IC-2 — Parent-Klassifikation (`scripts/lib/orchestration.py`)

Neue reine Funktionen, keine I/O:

```python
HANDOFF_STATE_WAITING = "waiting"
HANDOFF_STATE_FINAL = "final"

@dataclass(frozen=True)
class HandbackVerdict:
    state: Literal["waiting", "final", "legacy"]
    pending_reports: int
    violation: str | None   # "final-with-pending" | "final-with-open-ledger" | "orphan-pending" | None

def parse_handback_state(report: str) -> tuple[str | None, int]:
    """Liest die erste HANDOFF_STATE-/PENDING_REPORTS-Zeile; (None, 0) wenn absent."""

def classify_handback(report: str, ledger_open_tasks: int | None = None) -> HandbackVerdict:
    ...
```

Wahrheitstabelle:

| Eingabe | state | violation |
|---|---|---|
| `waiting`, pending 3 | waiting | — |
| `final`, pending 0, ledger 0/None | final | — |
| `final`, pending 2 | final | `final-with-pending` |
| `final`, pending 0, ledger 1 | final | `final-with-open-ledger` |
| `final`, `PLAN_STATUS: blocked` | final | — (Eskalation) |
| kein Marker | legacy | — (heutiges Verhalten) |
| `PENDING_REPORTS` ohne `HANDOFF_STATE` | legacy | `orphan-pending` |

Fehlerpfade: toleranter Parser (Whitespace, Case) — nie Raise; mehrdeutige Eingabe
(zwei Zustandszeilen) → erste gewinnt, `violation: "ambiguous-state"` optional (OQ-9).

### IC-3 — BARRIER-Protokoll (Template §7)

- Schritt 3 zählt nur **terminale** Reports (`orchestrator.md:269`).
- Ein Waiting-Report aktualisiert die Zeile des Workers auf `in_progress`
  (`snippets/orchestrator/status-table.md:9`), erhöht den Completed-Zähler nicht
  und erzeugt keinen Barrier-Eintrag.
- Schritt 4 erweitert: ein finaler Report mit `violation` wird **nie** in eine
  Erfolgs-Narrative gemerged; er wird als ERROR an `main_chat` eskaliert und
  höchstens einmal neu dispatcht.
- Schritt 6 (Worker ohne Report = `failed`, `:272`) bleibt unverändert.

### IC-4 — Canary

Zwei Ebenen, beide ohne Live-LLM prüfbar:

1. **Runtime-Canary:** Die literale erste Zeile `HANDOFF_STATE: waiting` ist der
   greppbare Marker. Ein Waiting-Report ohne `PENDING_REPORTS` ist ungültig.
2. **Test-Canary (`tests/test_orchestrator_handback_contract.py`):**
   - Background-Render enthält IC-1 und IC-3, Foreground-Render nicht;
   - Negativ-Fixture `final` + `PENDING_REPORTS: 2` → `violation == "final-with-pending"`;
   - die alte, unmögliche Anweisung „ohne finalen Hand-back" ist im
     Background-Render nicht mehr enthalten;
   - Foreground-Render ist byte-identisch zum bisherigen Text (Golden).

### IC-5 — Foreground-Vertrag bleibt

`agents/1-generic/orchestrator.md:241` (`#506`-Sync-Call-Vertrag) und der
Plattform-Hinweis `:242-244` bleiben für Provider ohne das Flag wörtlich erhalten.
Für das Flag wird nur der unmögliche Auftrag ersetzt: „beende den Turn mit einem
Waiting-Handback (Status, offene Reports), nicht ohne Report".

### IC-6 — Rückwärtskompatibilität

Worker, die keinen Marker senden, werden `legacy` = final behandelt. Das ist
bewusst die beizubehaltende Semantik für alle Nicht-Orchestrator-Worker. Die
Verhaltensänderung betrifft nur Reports, die den neuen Marker tragen.

## 8. Datenfluss

```
Orchestrator-Turn 1: dispatcht 3 Worker
  → Status-Tabelle: 3× in_progress
  → Waiting-Handback {state: waiting, pending: 3}
Parent: classify → waiting → Track bleibt offen, kein Completed-Zähler

Worker A reportet → Orchestrator wacht auf (neuer Turn)
  → Status-Tabelle: A done, B/C in_progress
  → Waiting-Handback {state: waiting, pending: 2}
Parent: classify → waiting (weiterhin kein Abschluss)

B und C reporten → Orchestrator arbeitet Review/Nachfolge ab
  → Final-Handback {state: final, pending: 0, ledger: 0 offen}
Parent: classify → final ohne Verstoß → Track abgeschlossen
```

Der Waiting-Pfad ist der einzige Turn-Abschluss, den die Harness nicht von
Completion unterscheiden kann; die Unterscheidung kommt ausschließlich aus dem
Payload.

## 9. Acceptance Criteria

- **AC-1176-1 (Template-Contract):** Gegeben ein Provider mit
  `subagent-background: always`, wenn der Orchestrator rendert, dann enthält der
  Output IC-1 und IC-3 mit den literalen Feldern `HANDOFF_STATE`,
  `PENDING_REPORTS`, `PENDING`, der Final-Bedingung und der Nicht-Zähl-Regel für
  Waiting-Reports. Reiner Render-Test.
- **AC-1176-2 (Foreground byte-stabil):** Für Provider ohne das Flag ist der
  bisherige Text (`orchestrator.md:241-244`, `:288`-Foreground-Zweig) wörtlich
  erhalten und `HANDOFF_STATE` kommt nicht vor. Golden-Test.
- **AC-1176-3 (Klassifikator):** Die Wahrheitstabelle aus IC-2 ist vollständig als
  parametrisierter Unit-Test abgedeckt, inklusive Grenzfällen (pending 0, leerer
  Report, mehrdeutige Marker). Kein Test benötigt ein LLM oder Netz.
- **AC-1176-4 (BARRIER):** Im Background-Render zählt Schritt 3 nur terminale
  Reports; Waiting-Reports setzen die Zeile auf `in_progress`. Template-Assertion.
- **AC-1176-5 (Keine Erfolgs-Merge):** `classify_handback` liefert für finale
  Reports mit offenen Punkten einen `violation`-Wert ungleich `None`, und der
  Template-Text verlangt für diesen Fall Eskalation an `main_chat` statt
  Erfolgs-Zusammenfassung. Helper-Test + Text-Assertion.
- **AC-1176-6 (Canary):** IC-4: die Negativ-Fixtures werden abgelehnt, der
  Background-Render enthält keinen handback-freien Turn mehr.
- **AC-1176-7 (Legacy unverändert):** Ein Report ohne Marker wird `legacy` (final);
  BARRIER-Schritt 6 ist im Diff unverändert. Unit-Test + Diff-Assertion.
- **AC-1176-8 (Kein erfundenes Ergebnis):** Der Template-Text verlangt im Waiting
  explizit „kein Ergebnis erfinden, keine Barriere behaupten" (bestehendes Motiv
  `orchestrator.md:265` bleibt). Text-Assertion.
- **AC-1176-9 (Ledger-Prüfung):** Existiert ein `LEDGER:`-Verweis mit `n open > 0`,
  klassifiziert der Parent den finalen Report als `final-with-open-ledger`.
  Unit-Test mit synthetischem Ledger-Zähler (kein Datei-I/O im Helper; der
  Aufrufer liest und zählt).
- **AC-1176-10 (A2A-Doku):** `docs/concepts/a2a-handoff-protocol.md:787` erhält
  eine Interim-Antwort: Report-Zustand ist heute textuell (`HANDOFF_STATE`), ein
  Schema-Feld braucht eine eigene Spec. Keine Schema-Änderung.
- **AC-1176-11 (Rebaseline):** Goldens, `standalone/agents/orchestrator.md`,
  AC-01-Hashes und CHANGELOG sind im Rebaseline-PR aktualisiert; alle
  Render-Tests grün.

## 10. Offene Fragen + Defaults

| # | Frage | Default bis Entscheidung |
|---|---|---|
| OQ-1 | Marker-Syntax/Platzierung? | Erste Zeile, `HANDOFF_STATE: waiting\|final`, Upper-Case, Colon-Space; Parser tolerant |
| OQ-2 | `PLAN_STATUS` um `waiting` erweitern statt eigenem Feld? | **Nein** — ein Feld (`HANDOFF_STATE`), `PLAN_STATUS` bleibt final-only |
| OQ-3 | Feld in `a2a-handoff.schema.json`? | **Nein** in dieser Spec; nur nach verifiziertem strukturiertem Report-Kanal |
| OQ-4 | Parent-Verhalten bei Verstoß? | ERROR an `main_chat`, genau **ein** Re-Dispatch, dann Eskalation |
| OQ-5 | `--validate`-Parity-Check („background provider rendert Waiting-Contract")? | **Test-only** zuerst; ein Validate-Check nur bei belegtem Nutzen |
| OQ-6 | Hängender Waiting-Zustand (Report verloren)? | Nach 2 Waiting-Reports ohne Fortschritt: Parent fragt `main_chat`; kein neues Tool |
| OQ-7 | Waiting-Report enthält Status-Tabelle? | **Ja** |
| OQ-8 | `render_barrier_result` kennt `waiting`? | **Nein** — Waiting ist kein Barrier-Eintrag |
| OQ-9 | Mehrdeutige Zustandszeilen? | Erste gewinnt + `ambiguous-state`; kein Raise |

## 11. Risiken

| ID | Risiko | Auswirkung | Mitigation |
|---|---|---|---|
| R1 | Deadlock, wenn der letzte Report verloren geht | Track hängt | OQ-6-Retry-Budget, Worker-Control/`main_chat`-Eskalation |
| R2 | Parent hält einen Waiting-Report für final | genau der Bug | Canary + Klassifikator-Tests + BARRIER-Regel |
| R3 | Marker-Drift zwischen Template und Parser | stille Fehlklassifikation | Literale als Konstanten, Render- und Parser-Tests |
| R4 | Golden-Churn | große Rebaseline | separater Rebaseline-PR |
| R5 | Harness-UI zählt Waiting-Turn trotzdem als abgeschlossen | Restrisiko außerhalb des Repos | ehrlich in Doku benennen; Contract-Ebene ist das Maximum im Repo |
| R6 | Legacy-Reports ohne Marker bleiben unerkannt | Altbestand | bewusst: Rückwärtskompatibilität; nur der Orchestrator erhält den Marker |

## 12. Review

**Runde 1 (Self-Review, concept-reviewer-Rubrik): CHANGES_REQUESTED.**
Befunde und Einarbeitung:

- RVW1-01 (MAJOR): Zwei konkurrierende Zustandsfelder (`PLAN_STATUS` vs.
  `HANDOFF_STATE`) → vereinheitlicht auf ein Feld; `PLAN_STATUS` final-only (IC-1, OQ-2).
- RVW1-02 (MAJOR): Waiting-Report hätte im Parent weiter als Report gezählt werden
  können → explizite Nicht-Zähl-Regel + Test (IC-3, AC-1176-4).
- RVW1-03 (MAJOR): Kein Weg, einen „finalen" Report mit offenen Punkten zu erkennen →
  `violation`-Werte + Ledger-Prüfung (IC-2, AC-1176-5/-9).
- RVW1-04 (MINOR): Rückwärtskompatibilität für Nicht-Orchestrator-Worker unbenannt →
  IC-6, AC-1176-7.
- RVW1-05 (MINOR): Foreground-Byte-Stabilität nicht als AC → AC-1176-2.
- RVW1-06 (INFO): A2A-Schema-Grenze → OQ-3, AC-1176-10.

**Runde 2 (Self-Review): PASS.** Keine offenen BLOCKER/MAJOR; MINOR/INFO sind als
OQs mit Defaults dokumentiert.

**Grenze:** Ein formaler `concept-reviewer`-Lauf ist in dieser Runtime nicht
synchron möglich (Subagenten laufen immer im Hintergrund). Das formale
Review-Gate bleibt Teil des Approval-Gates; diese Runden sind
Orchestrator-Self-Review, kein Ersatz dafür.

## 13. PR-Aufteilung

| PR | Inhalt | Abhängigkeit |
|---|---|---|
| **PR 1** `feat: orchestrator waiting-handback contract` | IC-1, IC-3, IC-4, IC-5, IC-6; `orchestration.py`-Helper; `tests/test_orchestrator_handback_contract.py`; A2A-Doku-Notiz | — |
| **PR 2** `chore: rebaseline orchestrator waiting-handback contract` | Goldens, `standalone/agents/orchestrator.md`, AC-01-Hashes, CHANGELOG; Version-Bump | PR 1 gemerged |
| optional PR 3 | A2A-Schema-Feld für Report-Zustand | nur mit Evidenz für den strukturierten Kanal (OQ-3) |

## 14. Trace-Anker

`spec-id: SPEC-orchestrator-handback-waiting-2026-12-08` (dieses Dokument → Plan).
Verwandt, nicht ersetzend: `SPEC-gemini-cli-hook-target-2026-12-05` (anderes Issue).
