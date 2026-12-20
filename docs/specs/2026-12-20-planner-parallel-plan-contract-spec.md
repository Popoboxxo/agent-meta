# Planner-Parallelitäts- und Plan-Vertrag (#1004) — Spec

> Status: APPROVED (2026-12-20, user decision) — Gate 1 geschlossen
> `spec-id: SPEC-planner-parallel-plan-contract`
> Datum: 2026-12-20 · Rev. 2 (2026-12-20: User-Freigabe, O1–O6 als Beschlussvorschläge angenommen, Review-Findings F2/F3/F5/F6 eingearbeitet — Parser-Aussage in IC-1 korrigiert, IC-2(a) auf deklarierte Dateimengen präzisiert, IC-2-Obergrenze mit Default/Deckel) · Rev. 1 (Ersterstellung; alle Repo-Anker in dieser Session gegen den Arbeitsbaum gelesen, Anhang A)
> Issue: **#1004**, Teile A–F, ungeteilt (Roadmap-Entscheidung 9: kein Split, keine neuen Issues)
> Klasse: **L / Bounded mit Review-Loop** (eine Spec mit sechs Teilen, ein Doku-PR; Umsetzung in eigener J-Phase, Entscheidung 53)
> **Fahrplan-Quelle:** `docs/superpowers/plans/2026-11-11-phase-i-features-concept.md` (Gruppe 5, Block `I-1004`, Prüf-Tasks P1–P8) und `docs/superpowers/plans/2026-11-10-backlog-roadmap.md` (§5 Risiko „#1004 bleibt ungeteilt", Entscheidungen 9, 17, 53)
> **Bindende Vor-Entscheidungen:** 9 (ungeteilt), 33 (read-only Bash-Allowlist für `planner`, Security-Boundary-Prüfung in der Spec), 53 (Doku-PR je Issue, Umsetzung in eigener J-Phase), 38e (keine Closing-Keywords in Commit-/PR-Texten)
> **User-Vorentscheidungen dieser Runde (2026-12-20):** (1) Teil E = **Handback + Resume** über den bestehenden Plan-Ledger/Checkpoint-Pfad; (2) Teil F = **read-only Bash** für den `planner`; (3) Dependency-Graph-Format = **Mermaid**; (4) voller Plan-Vertrag (Parallelisierungs-Matrix, Phasen-/PR-Grenzen, Rollen je Task)
> **Belegstatus:** `[REPO]` = in dieser Session am Arbeitsbaum gelesen (Basis `c10d8ffa`, Worktree `planner-1004`); `[OFFEN]` = nicht verifiziert, ausdrücklich offen. Keine Aussage ohne Belegstatus.
> **Diese Spec enthält keinen Produktivcode** — nur Verträge, Datenformen, Signaturen, Dateilisten und Akzeptanzkriterien.

## Problem

Der `planner` erzeugt heute Pläne, deren Ausführungsinformationen an mehreren Stellen nur implizit sind. Das führt zu Plänen, die formal gültig sind, aber weder parallelisierbar noch mechanisch prüfbar noch nach einem Abbruch eindeutig fortsetzbar.

**Befunde am Ist-Zustand `[REPO]`:**

1. **Kein Parallelitätsmodell im Plan-Dokument.** Das verbindliche Plan-Template (`agents/1-generic/planner.md:41-66`, gespiegelt in `rules/1-generic/writing-plans.md:7-28`) kennt nur `### Task`, `**Files:**` und `**Interfaces:**`; eine Abhängigkeit erscheint nur als Tabellenspalte `Depends on` im Output-Contract (`agents/1-generic/planner.md:122-127`). Es gibt kein Feld für „läuft parallel mit" oder „darf nicht parallel laufen".
2. **Die Mechanik existiert, der Vertrag fehlt.** `scripts/lib/orchestration.py` hat bereits `FanoutTask` mit `dependencies` (`:96-115`), `FanoutPlan` mit `max_parallel` (`:117-132`), `find_dependency_errors` (Zyklen/Deadlocks, `:193-257`), `validate_plan` (Überbelegung, `:258-333`) und `check_plan_file_overlap` (`:336-352`). Der Plan-Parser `scripts/lib/consistency/spec_plan.py::_parse_plan_tasks` (`:882-919`) liest davon ausschließlich `Agent:`, `Depends on:` und den `**Files:**`-Block. `parallel_with`/`conflicts_with` existieren im Repo nicht (Fahrplan-Befund, erneut bestätigt).
3. **Keine Phasen-/PR-Grenzen.** Ein Plan kann beliebig viele Tasks ohne Schnitt information enthalten. Der PR-Schnitt wird heute manuell im Kopf entschieden (Roadmap-Risiko „alle vier Pläne vom 14.11. machen PR-Schnitt manuell").
4. **Review-Befunde leben nicht im Task.** Die zweistufige Task-Review (`rules/1-generic/plan-ledger.md:11-23`, Paare `task-req-review-loop`/`task-quality-review-loop`) produziert Befunde, aber das Plan-Dokument hat kein Feld, in das ein Befund mit stabiler ID zurückfließt; `RVW-YYYY-MM-DD-NNN-<k>` ist bisher nur in der SE-Kaskade definiert (`rules/1-generic/se-cascade-review-lifecycle.md:23-25`).
5. **Keine Live-Verifikation im Task.** `rules/1-generic/writing-plans.md:41-48` verlangt „Test tatsächlich beobachtet", aber kein Feld im Task benennt den Befehl und die Erwartung; die Prüfwerkzeuge `scripts/check_plan_scope.py` und `scripts/check_plan_refs.py` sind vorhanden (`rules/1-generic/plan-ledger.md:73`), aber im Task nicht verankert.
6. **Handback ohne Gegenstück.** Seit #1176 sendet der Orchestrator `HANDOFF_STATE: waiting|final` (`agents/1-generic/orchestrator.md:468-505`) und wertet `final-with-open-ledger` als Handback-Verstoß (`:323`). Ein **Resume**-Vertrag fehlt: nach einem `waiting`-Handback ist nicht definiert, woran der nächste Turn wiederaufsetzt. Die Bausteine sind da — `--rehydrate` ist read-only (`scripts/lib/rehydrate.py:42-43`), `find_resumable_session`/`build_resume_context` liefern `next_task_ref` (`rules/1-generic/session-recovery.md:7-40`), der Aspekt `recovery-rehydrate` ist deklariert (`config/spec-plan-groups.yaml:40-44`) —, aber der Orchestrator verweist nicht darauf.
7. **Der Planner kann nichts nachmessen.** `agents/1-generic/planner.md:7-12` deklariert `Read`, `Write`, `Glob`, `Grep`, `TodoWrite` — kein `Bash`. Der Planner kann damit weder `file:line`-Anker gegen einen Ref prüfen noch `check_plan_scope.py`/`check_plan_refs.py` ausführen; belegte Anker sind Handarbeit (Fahrplan-Risiko „Zeilenanker veralten"). Entscheidung 33 verlangt dafür eine eng gefasste read-only-Allowlist.

**Folge:** Pläne sind für einen Ausführenden nicht eindeutig, für den Validator nicht prüfbar und für einen Neustart nicht rehydrierbar. #1004 schließt genau diese Lücke — ohne neue Engine, ohne neues Ledger-Format, ohne Provider-Sonderpfad.

## Ziel

1. **Teil A — Parallelitätsmodell:** Das Plan-Dokument trägt je Task `Depends on`, `Parallel with`, `Conflicts with`, `Agent`, und eine gruppenweise Validierung erzwingt Disjunktheit, Konfliktfreiheit und die Obergrenze der Parallelität.
2. **Teil B — Phasen- und PR-Grenzen:** Jeder Task gehört zu genau einer Phase; eine Phase ist genau ein PR; die Phasen-Map ist Pflichtteil des Plans.
3. **Teil C — Review-Befunde im Task:** Jeder Task trägt `Review-Findings:` mit stabilen `RVW-…`-IDs, Disposition und Ziel-Task; offene Befunde blockieren den Phasenabschluss.
4. **Teil D — Live-Verifikation:** Jeder Task trägt `Verification:` mit ausführbaren Befehlen und einer messbaren Erwartung; „rot vor grün" ist belegbar, nicht behauptet.
5. **Teil E — Handback + Resume:** Der Orchestrator schließt eine Welle mit `waiting` oder `final` ab und setzt beim nächsten Turn über den bestehenden read-only `--rehydrate`-Pfad am offenen Task fort — ohne Umsortierung, ohne neues Format.
6. **Teil F — Planner read-only Bash:** Der `planner` erhält `Bash` mit einer eng gefassten, exakten argv-Allowlist (nur lesende Befehle) und einer ehrlichen Einstufung als **Convention boundary** dort, wo die Laufzeit keine argv-Granularität bietet.
7. **Voller Plan-Vertrag:** Ein Plan enthält verpflichtend eine Mermaid-Parallelisierungs-Matrix, die Phasen-/PR-Tabelle und je Task die ausführende Rolle — alles mechanisch prüfbar.

## Nicht-Ziele

- **Keine neue Ausführungs-Engine, kein Auto-Dispatch aus einem Plan.** `execute_plan`, `BarrierResult` und der G-08-Dispatcher bleiben unverändert (Grenze aus `rules/1-generic/plan-ledger.md:66-69`).
- **Kein neuer Config-Key für Parallelität.** O1 schlägt die Wiederverwendung von `max-parallel-agents` vor (`config/project-config.schema.json:1130-1137`: integer 1..5, Default 2; im Repo `4`, `.meta-config/project.yaml:305`).
- **Kein neues Ledger-, Checkpoint- oder Recovery-Format.** Checkboxen bleiben die menschliche Sicht, `CheckpointStore` die maschinenlesbare Quelle (`rules/1-generic/plan-ledger.md:27-47`).
- **Kein neues Finding-ID-Schema.** `RVW-YYYY-MM-DD-NNN-<k>` wird aus `rules/1-generic/se-cascade-review-lifecycle.md:23-25` wiederverwendet.
- **Keine Änderung am Handback-Contract selbst.** `HANDOFF_STATE: waiting|final` aus #1176 bleibt wörtlich; #1004 ergänzt nur den Resume-Zweig.
- **Keine neue Rule-Datei und kein neuer Rule-Gate-Eintrag.** `writing-plans` und `plan-ledger` werden erweitert (`config/rules-presets.yaml` bleibt unverändert).
- **Keine Änderung an `FanoutTask`/`FanoutPlan`/A2A-Handoff-Schema.** Die neuen Felder sind Dokumentvertrag; die Auswertung erzeugt Gruppen und Fehler, keine neuen Dataclass-Felder (kleiner Blast-Radius, keine Schema-Migration).
- **Kein Provider-Sonderpfad, kein `if provider == "Name"`.** Steuerung ausschließlich über `read_only_enforcement` und bestehende Capability-Keys.
- **Keine Berechtigungsänderung außerhalb des `planner`.** Insbesondere bleibt der #1181-Commit-Authority-Pfad unangetastet.
- **Keine Umsetzung in diesem Dokument.** Umsetzung erst nach `Status: APPROVED` (J-Phase, eigener Plan/PR je Issue).

## Interface Contracts

Arbeitsnamen sind innerhalb dieser Spec konsistent. Jeder IC nennt Datei/Symbol, Form/Signatur, Fehlerpfade und Belegstatus.

### IC-1 — Plan-Dokument-Vertrag (Pflichtfelder je Task)

- **Dateien:** `agents/1-generic/planner.md` (§3 Plan-Template, §2 Decompose), `rules/1-generic/writing-plans.md` (Plan-Header, Files/Interfaces) `[REPO]`.
- **Form (Reihenfolge ist bindend, weil der Parser den `Files:`-Block am nächsten Feld-Header beendet — `scripts/lib/consistency/spec_plan.py:104-108`):**

  ```text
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
  **Review-Findings:** <RVW-ids mit Disposition> | —
  **Verification:** <befehl> → <erwartung>
  - [ ] Step 1: Test schreiben (fail)
  - [ ] Step 2: implementieren
  - [ ] Step 3: Test (pass)
  - [ ] Step 4: Live-Verifikation ausführen
  - [ ] Step 5: commit
  ```

- **Regeln:** `**Files:**` steht **vor** `**Interfaces:**` (Block-Terminator). Task-IDs sind kanonisch `task-<n>` (normalisiert über `scripts/lib/plan_identity.py::normalize_task_id`). `—` markiert „keine" und ist kein Platzhalter. `**Verification:**` nennt mindestens einen Befehl und eine überprüfbare Erwartung; ein Task ohne Verification ist unvollständig (IC-5).
- **Fehlerpfade:** Fehlt `**Files:**`, ist die Ownership leer. Steht es nach `**Interfaces:**`, ist die Ownership **nicht** leer: der Parser beginnt den Block erst am `Files:`-Header, sodass der Block bis zum nächsten Feld-Header läuft und Prosa mit `Modify:`/`Create:` darin zur Ownership wird — der Task gilt dann als parallelisierbar, obwohl seine Dateiliste uneindeutig ist. Fehlendes `Files:` und die falsche Position sind `spec_plan_task_contract`-Befunde (WARNING, IC-8); die Positionsprüfung setzt Task 6 um.
- **Belegt:** Template-/Rule-Ist `[REPO]`.

### IC-2 — Parallelitätsmodell und Matrix

- **Dateien:** `scripts/lib/consistency/spec_plan.py` (Felder + Check), `scripts/lib/orchestration.py` (Gruppen-/Matrix-Validierung), `agents/1-generic/planner.md`, `rules/1-generic/writing-plans.md` `[REPO]`.
- **Semantik der drei Kanten:**
  - `Depends on:` — Ordnungskante. Ein Task startet erst, wenn alle genannten Tasks `success` sind (bestehende Semantik `scripts/lib/orchestration.py:104-114`).
  - `Parallel with:` — Zugehörigkeitsaussage zu einer Gruppe: die genannten Tasks dürfen im **selben** Barrieren-Batch laufen. Der Planner behauptet damit Disjunktheit; der Validator prüft sie.
  - `Conflicts with:` — Ausschlusskante: die genannten Tasks dürfen **nie** im selben Batch laufen, auch wenn ihre Dateilisten disjunkt wären (geteilte Doc-Abschnitte, geteilte Goldens, gleiche Rolle/Config-Sektion).
- **Präzedenz (konservativ, strengste Aussage gewinnt):** `conflicts_with` > `depends_on` > `parallel_with` > Dateidisjunktheit. Ein Widerspruch ist ein Fehler, keine Auflösung.
- **Gruppenbildung (neu, Signatur in `scripts/lib/orchestration.py`):**

  ```python
  def parallel_groups_from_tasks(tasks) -> tuple[tuple[str, ...], ...]: ...

  def validate_parallel_matrix(
      tasks, *,
      max_parallel: int,
  ) -> list[str]: ...
  ```

  `parallel_groups_from_tasks` leitet Gruppen aus den `parallel_with`-Aussagen ab (transitive Hülle; ein Task ohne Aussage ist eine eigene Einzelgruppe). `validate_parallel_matrix` prüft je Gruppe: (a) paarweise Disjunktheit der **deklarierten** `Files:`-Mengen (`PlanTaskContract.files_touched`; bewusst **nicht** über die kopplungsbewusste `check_plan_file_overlap`-Analyse, die auch Import-/Doku-Verweise meldet und disjunkte Gruppen verwerfen würde), (b) keine `depends_on`-Kante innerhalb der Gruppe, (c) keine `conflicts_with`-Kante innerhalb der Gruppe, (d) `len(gruppe) <= max_parallel`, (e) jede Task-ID existiert genau einmal.
- **Obergrenze:** `max_parallel` kommt aus `max-parallel-agents` (Vorschlag O1); Default (`2`) und Deckel (`5`) sind die Schema-Werte aus `scripts/lib/config.py` (`DEFAULT_MAX_PARALLEL_AGENTS`, `MAX_PARALLEL_AGENTS_CEILING`) — kein zweites Literal im Validator, und ein Config-Wert über dem Schema-Maximum wird auf `5` geklemmt. Der Wert ist bereits die Obergrenze in `rules/1-generic/plan-ledger.md:65` und in der statischen Pre-Dispatch-Validierung des Orchestrators (`agents/1-generic/orchestrator.md:269`).
- **Fehlerpfade:** Ein Verstoß ist ein `spec_plan_parallel_matrix`-ERROR mit Task-IDs und Dateiliste; der Orchestrator darf gegen einen fehlerhaften Plan nicht dispatchen (bestehende Regel, `:269`).
- **Belegt:** Mechanik `[REPO]`; die Felder `parallel_with`/`conflicts_with` sind neu.

### IC-3 — Phasen- und PR-Grenzen

- **Dateien:** `agents/1-generic/planner.md` (§3 Template, §6 Hand-off), `rules/1-generic/writing-plans.md` (Plan-Header), Plan-Dokumente unter `docs/plans/` `[REPO]`.
- **Form:** Der Plan enthält eine Abschnittsfolge `## Phasen- und PR-Grenzen` mit einer Tabelle `| Phase | PR | Tasks | Gate |` und je Task die Felder `**Phase:**`/`**PR:**`. Eine Phase ist genau ein PR; mehrere Phasen dürfen nur parallel laufen, wenn ihre Dateilisten disjunkt sind (Roadmap-Regel „ein offener Phasen-PR gleichzeitig außer bei disjunkten Dateien", `docs/superpowers/plans/2026-11-10-backlog-roadmap.md:276`).
- **Gate je Phase:** alle Tasks der Phase `success` **und** jede `Verification:` beobachtet grün **und** kein offener Review-Befund (IC-4). Erfüllt eine Phase ihr Gate nicht, ist der PR nicht merge-fähig.
- **`pipeline_stages`-Kopplung:** `pipeline_stages: {<stage-id>: <schritt-nummer>}` verweist auf die Zeilennummer der Task-Übersichtstabelle, deren Agent die Stage ausführt (`scripts/lib/pipelines.py:659-721`); die Tabelle hat die Spalten `| # | Task | Agent | Phase | Depends on | Parallel with | Conflicts with | Commit |`.
- **Fehlerpfade:** Ein Task ohne `Phase:`/`PR:` oder eine Phase ohne Gate-Zeile ist ein `spec_plan_task_contract`-Befund (WARNING). Eine `pipeline_stages`-Nummer ohne Tabellenzeile ist ein Fehler der bestehenden `validate_plan_ref` (`scripts/lib/pipelines.py:724-769`).
- **Belegt:** `pipeline_stages`-Mechanik `[REPO]`.

### IC-4 — Review-Befunde im Task

- **Dateien:** `rules/1-generic/plan-ledger.md` (§Frischer Subagent pro Task), `agents/1-generic/planner.md` (§3 Template), `scripts/lib/plan_ledger.py` (`--update-plan-ledger`), `scripts/lib/consistency/spec_plan.py` `[REPO]`.
- **Form je Befund:** `<RVW-ID> <disposition> → <ziel-task>` mit `disposition ∈ {fixed, accepted, deferred}`; `accepted`/`deferred` verlangen eine Begründung in derselben Zeile. IDs folgen `RVW-YYYY-MM-DD-NNN-<k>` (`rules/1-generic/se-cascade-review-lifecycle.md:23-25`).
- **Rückfluss:** Nach jeder Review-Runde schreibt der Ledger-Writer den Befund in den Task-Block des **Quell-Tasks** und verlinkt den Ziel-Task. Der Befund überlebt `--update-plan-ledger` (Checkbox-Rewrite darf den Block nicht verlieren).
- **Runden-Cap:** unverändert `task-review.max-rounds: 4` (`rules/1-generic/plan-ledger.md:18-21`). Ist der Cap erreicht, bleibt der Befund `deferred` und die Phase schließt **nicht**.
- **Fehlerpfade:** Referenziert ein Task eine `RVW`-ID, die im Plan nirgends als Befund auftaucht, ist das ein `spec_plan_review_findings`-WARNING (Tippfehler/Kopie). Ein Phasenabschluss mit `deferred`-Befund ist ein ERROR.
- **Belegt:** Review-Paare `[REPO]` (`config/role-defaults.yaml:2755-2764`).

### IC-5 — Live-Verifikation

- **Dateien:** `rules/1-generic/writing-plans.md` (§Bite-sized TDD-Tasks), `agents/1-generic/planner.md` (§3 Template), `scripts/lib/consistency/spec_plan.py` `[REPO]`.
- **Form:** `**Verification:**` enthält (a) mindestens einen **rot-vor-grün**-Befehl (der vor der Implementierung fehlschlägt) und (b) mindestens einen **grün-nach-implementierung**-Befehl, je mit Erwartung in der Form `<befehl> → <erwartung>`. Zulässige Werkzeuge sind die vorhandenen: `python3 -m pytest <file>::<test>`, `python3 scripts/sync.py --validate`, `python3 scripts/check_plan_scope.py …`, `python3 scripts/check_plan_refs.py …`, `python3 scripts/doc-index-check.py --index docs/INDEX.md`, `python3 scripts/consistency-check.py`.
- **Beleg:** Nach dem Lauf notiert der Task eine Zeile `verified: <befehl> → <ergebnis>`; „grün angenommen" ist kein Beleg.
- **Fehlerpfade:** Fehlt `**Verification:**`, ist das ein `spec_plan_task_contract`-WARNING. Eine Verifikation, die nur aus einem Befehl ohne Erwartung besteht, ist unvollständig (gleicher Befund).
- **Belegt:** Prüfwerkzeuge `[REPO]` (`scripts/check_plan_scope.py`, `scripts/check_plan_refs.py`, `scripts/doc-index-check.py`, `scripts/consistency-check.py`).

### IC-6 — Handback + Resume (Teil E)

- **Dateien:** `agents/1-generic/orchestrator.md` (§7 BARRIER `:317-347`, §9 Context guard & checkpointing `:352-366`, Output-Contract `:468-505`), `agents/1-generic/_wf-orchestrator-reference.md`, `rules/1-generic/plan-ledger.md` `[REPO]`.
- **Handback (unverändert aus #1176):** jede Report-Nachricht beginnt mit genau einer Zustandszeile `HANDOFF_STATE: waiting | final` (`agents/1-generic/orchestrator.md:468-470`). `waiting` ist **nicht** terminal; `final` verlangt geschlossenen Ledger.
- **Resume (neu, Vertrag):**
  1. Ein Turn, der mit `HANDOFF_STATE: waiting` endet, nennt die offenen Reports und den offenen Plan-Task (`plan_ref`, `task_id`).
  2. Der nächste Turn setzt **ausschließlich** über den bestehenden read-only Pfad auf: `python3 scripts/sync.py --rehydrate` → `find_resumable_session` → `next_task_ref` (`rules/1-generic/session-recovery.md:9-40`, `scripts/lib/rehydrate.py:42-43`).
  3. Fortgesetzt wird genau an `next_task_ref`. Der Task wird **nie** stillschweigend übersprungen und **nie** umsortiert; ist `next_task_ref` nicht eindeutig, bleibt der Stand offen und geht an `main_chat` (fail-closed, `rules/1-generic/session-recovery.md:36-40`).
  4. `final` mit offenen Checkboxen ist der bestehende Handback-Verstoß `final-with-open-ledger` (`agents/1-generic/orchestrator.md:323`) und darf nicht als Erfolg zusammengefasst werden.
  5. Der Resume-Pfad schreibt nichts außer über die dafür vorgesehenen Writer (`--checkpoint`, `--update-plan-ledger`); `--rehydrate` bleibt read-only.
- **Fehlerpfade:** Kein offener Stand → explizit „no unfinished session", Plan-Arbeit beginnt normal. Nicht auflösbarer `next_task_ref` → Meldung an `main_chat`, keine Fortsetzung.
- **Belegt:** Handback `[REPO]`; Resume-Bausteine `[REPO]`. Das Verhalten der Harness über Turn-Grenzen bleibt `[OFFEN]` (nicht im Repo reproduzierbar, vgl. `docs/specs/2026-12-08-orchestrator-handback-waiting-spec.md`).

### IC-7 — Planner read-only Bash-Allowlist (Teil F)

- **Dateien:** `agents/1-generic/planner.md` (Frontmatter `tools`, neuer Abschnitt `## Bash allowlist (exact argv forms)`), Muster: `agents/1-generic/meta-doctor.md:49-73` `[REPO]`.
- **Form `tools`:** `Read`, `Write`, `Glob`, `Grep`, `TodoWrite`, `Bash`. `Write` bleibt ausschließlich für den Plan-Artefakt-Pfad (`agents/1-generic/planner.md:74-76`, `:99`).
- **Allowlist (exakte argv-Formen, alles andere verboten; Vorlage meta-doctor `:53-63`):**

  ```text
  git status --short [-- <rel-path>]
  git log --oneline -n <N> [-- <rel-path>]
  git diff --stat [-- <rel-path>]
  git diff --name-only [-- <rel-path>]
  git show <ref>:<rel-path>
  git ls-files [-- <rel-path>]
  git grep -n <pattern> [-- <rel-path>]
  python3 scripts/check_plan_refs.py --plans <plan> [--ref <ref>]
  python3 scripts/check_plan_scope.py --plan <plan> --base <ref> [--working-tree]
  ls <rel-path>
  find <rel-path> -name <pattern>
  rg -n <pattern> <rel-path>
  grep -n <pattern> <rel-path>
  wc -l <rel-path>
  ```

- **Verboten (unbedingt):** Shell-Komposition (`;`, `&&`, `|`), Redirection (`>`, `>>`), Command-Substitution (`$(...)`, Backticks), `bash -c`, `eval`, `xargs`, `sed -i`, `rm`, `mv`, `cp`, `tee`, alle `git`-Mutierungen (`add`, `commit`, `push`, `checkout`, `switch`, `branch -D`, `stash`, `config`, `init`), `pip`, `npm`, `curl`, `wget`, `python3 -c`, absolute Pfade, `..`.
- **Einstufung (Entscheidung 33 verlangt die Prüfung):** Für Provider mit `read_only_enforcement: tools` — u. a. Claude (`config/provider-capabilities.yaml:521`) — gibt es **keine** argv-Granularität in der Laufzeit; die Allowlist ist dort eine **Convention boundary** (fail-closed nur gegen akzidentellen Missbrauch). Für Provider mit `read_only_enforcement: permission-map` bzw. `sandbox` (`:662`, `scripts/lib/provider_transform.py:301-310`) ist eine Laufzeit-Durchsetzung möglich, aber für den `planner` **nicht verifiziert** (`[OFFEN]`). Die Spec behauptet deshalb **keine** Security boundary und führt keinen neuen Hook ein.
- **Fremder Vertrag, der bricht:** `tests/scenarios/asserts/106-auto-commit-authority-grant.sh:62-68` benutzt `planner` als **negatives Beispiel** für „nicht gegrantete Rolle erhält kein `Bash`". Mit dieser Spec bekommt der Planner `Bash` **ohne** Commit-Grant; die Assertion muss ihr negatives Beispiel auf eine bash-freie Rolle umstellen, sonst wird das Szenario rot. Die #1181-Aussage selbst (Grant-Line nur bei Grant) bleibt unverändert; `scripts/lib/auto_commit.py:312-339` (K-3: bestehendes `Bash` im Template wird nie doppelt gegrantet) bleibt die Regel.
- **Fehlerpfade:** Ein Befehl außerhalb der Allowlist ist ein Rollenverstoß (Convention boundary). Kann ein Provider `Bash` nicht anbieten, meldet der Planner die fehlende Verifikationsfähigkeit explizit im Plan (`Annahmen`/`Nicht verifiziert`) statt Anker zu erfinden.
- **Belegt:** Allowlist-Muster `[REPO]`; Provider-Durchsetzung `[OFFEN]`.

### IC-8 — Validator-Contract

- **Dateien:** `scripts/lib/consistency/spec_plan.py` (Parser + Checks), `scripts/lib/orchestration.py` (Matrix-Validierung) `[REPO]`.
- **Parser-Erweiterung:** `_FIELD_HEADER_RE` (`scripts/lib/consistency/spec_plan.py:104-108`) wird um `Parallel with|Conflicts with|Phase|PR|Review-Findings|Verification` erweitert, damit diese Felder den `**Files:**`-Block **beenden** und ihre Pfadtexte keine Ownership werden. `_parse_plan_tasks` (`:882-919`) liest die neuen Felder in ein `PlanTaskContract`-Nebenobjekt (kein neues `FanoutTask`-Feld).
- **Neue Checks (IDs, Severity):**

  | Check-ID | Severity | Inhalt |
  |---|---|---|
  | `spec_plan_parallel_matrix` | ERROR | IC-2 (a)–(e) |
  | `spec_plan_task_contract` | WARNING | fehlendes/leeres `Phase:`, `PR:`, `Verification:`; `Files:` nach `Interfaces:`; `Parallel with`/`Conflicts with`-Wert ohne Task-ID (keine Kante, sonst still) |
  | `spec_plan_review_findings` | WARNING | RVW-ID ohne Befund; Phase geschlossen mit `deferred` → ERROR |

- **Verdrahtung:** `check_spec_plan_workflow` (`:187-255`) ruft die neuen Checks hinter `_check_plan_graph` (`:252`) auf; ein nicht lesbares Dokument bleibt beim bestehenden `spec_plan_unreadable` (B19) und wird von den neuen Checks ausgelassen.
- **Fail-soft:** Die Checks werfen nie; ein unerwarteter Fehler wird zu einem Befund, kein Abbruch des Validierungslaufs.
- **Belegt:** Check-Gerüst `[REPO]`.

## Datenfluss

```mermaid
flowchart TD
  SRC["Quelle: Concept / REQ / Bug / Spec"] --> PL["planner (Teile A-F)"]
  PL --> DOC["Plan-Dokument: Frontmatter pipeline_stages<br/>Task-Blocks mit Depends/Parallel/Conflicts<br/>Phase/PR, Review-Findings, Verification"]
  DOC --> VAL["Validator: spec_plan_* Checks<br/>parallel_groups_from_tasks + validate_parallel_matrix"]
  VAL -->|ERROR| STOP["kein Dispatch; Befund an planner/main_chat"]
  VAL -->|ok| ORC["orchestrator: Wellen aus Gruppen<br/>max_parallel = max-parallel-agents"]
  ORC --> WORK["Worker je Task (frischer Subagent)<br/>Files-Ownership + Interfaces"]
  WORK --> REV["Review-Stufe 1 (req) / Stufe 2 (quality)<br/>Befunde als RVW-IDs"]
  REV --> LED["Ledger-Writer --update-plan-ledger<br/>Checkbox + Review-Findings"]
  LED --> CP["CheckpointStore (Recovery-Quelle)"]
  CP --> HB{"alle Reports terminal?"}
  HB -->|nein| WAIT["HANDOFF_STATE: waiting<br/>offene Reports + offener Task"]
  HB -->|ja| FIN["HANDOFF_STATE: final<br/>Ledger geschlossen"]
  WAIT --> RES["naechster Turn: sync.py --rehydrate (read-only)<br/>next_task_ref"]
  RES --> WORK
  FIN --> PR["Phasen-PR (IC-3)"]
```

**Lesart:** Der Plan ist die einzige Quelle für Ordnung, Parallelität und Verifikation. Der Validator ist die Schranke vor dem Dispatch, der Ledger/Checkpoint die Fortsetzungsquelle, der Phasen-PR die Liefergrenze. Es entsteht kein zweiter Zustandsspeicher.

## Acceptance Criteria

| ID | Kriterium (messbar) |
|---|---|
| AC-1 | `agents/1-generic/planner.md` enthält zusätzlich zu den bestehenden vier Feldern (`Agent`, `Files`, `Interfaces`, `Depends on`) die sechs neuen Felder `**Parallel with:**`, `**Conflicts with:**`, `**Phase:**`, `**PR:**`, `**Review-Findings:**`, `**Verification:**` im §3-Template; `rules/1-generic/writing-plans.md` ebenso. Test: String-Assertions auf beide Dateien. |
| AC-2 | Ein Plan mit zwei Tasks derselben Gruppe und überlappender `Files:`-Liste erzeugt genau einen `spec_plan_parallel_matrix`-ERROR mit beiden Task-IDs. |
| AC-3 | Ein Plan mit `Conflicts with` zwischen zwei Tasks derselben Gruppe erzeugt einen `spec_plan_parallel_matrix`-ERROR. |
| AC-4 | Eine Gruppe mit mehr Tasks als `max_parallel` erzeugt einen `spec_plan_parallel_matrix`-ERROR; `max_parallel = 4` bei fünf Tasks in einer Gruppe. |
| AC-5 | `Depends on` innerhalb derselben Gruppe erzeugt einen `spec_plan_parallel_matrix`-ERROR. |
| AC-6 | Das Plan-Template verlangt eine Mermaid-Matrix; ein Plan ohne `mermaid`-Block im Abschnitt `## Parallelisierungs-Matrix` erzeugt `spec_plan_task_contract`-WARNING. |
| AC-7 | Jeder Task mit `Phase:`/`PR:` erscheint in der Phasen-Tabelle; ein Task ohne `Phase:` erzeugt `spec_plan_task_contract`-WARNING. |
| AC-8 | `--update-plan-ledger` erhält einen vorhandenen `**Review-Findings:**`-Block byte-gleich (Test: Rewrite mit gesetzten Checkboxen). |
| AC-9 | Ein Phasenabschluss mit `deferred`-Befund erzeugt einen `spec_plan_review_findings`-ERROR. |
| AC-10 | Ein Task ohne `**Verification:**` erzeugt `spec_plan_task_contract`-WARNING; eine Verification ohne `→`-Erwartung ebenfalls. |
| AC-11 | `agents/1-generic/orchestrator.md` nennt `sync.py --rehydrate`, `next_task_ref`, „nie umsortieren" und `final-with-open-ledger` im Resume-Kontext; Test: String-Assertions + `_wf-orchestrator-reference.md`. |
| AC-12 | `agents/1-generic/planner.md` deklariert `Bash` im Frontmatter und enthält einen `## Bash allowlist (exact argv forms)`-Block mit Fenced-Text; Test: Regex wie `tests/test_meta_doctor_role.py:74`. |
| AC-13 | Die Allowlist enthält **keine** mutierenden `git`-Verben und **keine** Kompositions-/Redirections-Metazeichen; Test: Negativliste über den extrahierten Block. |
| AC-14 | Szenario `106-auto-commit-authority-grant.sh` ist grün: das negative Beispiel ist eine bash-freie Rolle, die #1181-Assertions unverändert. |
| AC-15 | `python3 scripts/sync.py --validate` ist grün nach Rebaseline; `.meta-config/generated-file-hashes.json`, `.meta-config/context-hashes.json`, `standalone/agents/planner.md`, `tests/fixtures/slimming-golden/planner.md`, `tests/fixtures/ac01-baseline/hashes.json` sind aktualisiert. |
| AC-16 | Kein `if provider ==` in den geänderten Python-Dateien; Test: bestehender Provider-Agnostik-Test bleibt grün. |
| AC-17 | `python3 scripts/consistency-check.py` meldet 0 neue ERROR gegenüber der Basis; `python3 scripts/doc-index-check.py --index docs/INDEX.md` meldet 0 ERROR. |
| AC-18 | Der Plan selbst erfüllt den Vertrag: alle Tasks haben die zehn Pflichtfelder, genau eine Phase/PR, eine Mermaid-Matrix und je Task mindestens eine `Verification:`-Zeile. |

## Offene Fragen und Risiken

### Offene Fragen (mit Gate 1 entschieden, User-Freigabe 2026-12-20)

| ID | Frage | Vorschlag (mit Beleg) | Wirkung, wenn abweichend |
|---|---|---|---|
| O1 | Quelle der Maximal-Parallelität: neuer Key oder bestehender? | **Kein neuer Key:** `max-parallel-agents` wiederverwenden (`config/project-config.schema.json:1130-1137`, integer 1..5, Default 2; Repo `4`). | Neuer Key ⇒ Schema-, Config- und Doku-Änderung; IC-2/IC-8 anpassen. |
| O2 | Severity-Politik der neuen Checks | Matrix-Verstoß ERROR, Task-Vertrag und Review-Findings WARNING (Phase-Close mit offenem Befund ERROR). | Alles WARNING ⇒ Ratgeber statt Schranke; AC-17 muss dann über `--strict` gemessen werden. |
| O3 | Behält der Planner `Write`? | Ja, ausschließlich für den Plan-Artefakt-Pfad; die Bash-Allowlist enthält keinen Schreibbefehl. | Streichen von `Write` würde den Planner handlungsunfähig machen (Persist-Pflicht §5). |
| O4 | Ist `Parallel with` durchsetzend oder beschreibend? | Beschreibend plus **geprüfte** Disjunktheit: der Planner behauptet, der Validator entscheidet. | Durchsetzend (Plan bricht bei Verstoß) erhöht die Planner-Last und die Re-Planungsrate. |
| O5 | Wo liegt die Resume-Semantik: Orchestrator-Template oder `plan-ledger`-Rule? | Semantik in `rules/1-generic/plan-ledger.md`, Verweis + Turn-Mechanik im Orchestrator-Template (keine Doppelpflege des Textes). | Zwei Volltexte ⇒ Drift; dann Rebaseline-Aufwand je Änderung. |
| O6 | Mermaid zwingend oder Mermaid-oder-ASCII? | **Mermaid zwingend** (User-Vorentscheidung 2026-12-20); ASCII bleibt als erläuternder Zusatz erlaubt. | ASCII-Alternative ⇒ AC-6 muss beide Formen akzeptieren. |

### Risiken

| ID | Risiko | Wirkung | Gegenmaßnahme |
|---|---|---|---|
| R1 | `planner` ist das negative Beispiel in `tests/scenarios/asserts/106-auto-commit-authority-grant.sh:62-68`; `Bash` im Planner macht das Szenario rot. | Roter Szenario-Lauf, scheinbarer #1181-Regress. | Negatives Beispiel auf eine bash-freie Rolle umstellen; #1181-Assertions unverändert lassen; Szenario im selben PR grün zeigen. |
| R2 | Provider rendern `Bash` unterschiedlich (Opencode-Pfad mit `bash: deny`, `hookless`-WARN). | Planner kann auf manchen Providern nicht verifizieren. | Degradationssatz im Template (IC-7 Fehlerpfade) + Render-Beleg je Provider im PR (`sync.py --dry-run`). |
| R3 | Parser-Grenze (`_FIELD_HEADER_RE`) wird breiter; bestehende Pläne könnten andere Ownership sehen. | Falsche Datei-Ownership in Altplänen, überraschende Overlap-Befunde. | Regressionstest über die vorhandenen `docs/plans/*.md`: keine neuen ERROR gegenüber der Basis; Altpläne werden nicht umgeschrieben. |
| R4 | Rebaseline-Streuung (Goldens, Hashes, `ac01-baseline`). | Viele Folgeänderungen, schwer reviewbar. | Ein eigener Chore-Task mit enumerierter Dateiliste; `sync.py --validate` als Gate. |
| R5 | Template-Wachstum (`planner.md` 162 Zeilen, Soft-Cap 300 Zeilen / 20 KB, `scripts/lib/consistency/template_size.py:23-25`). | Progressive-Disclosure-Warnung. | Felder kompakt halten; Details in die Rule, Template nur Vertrag + Verweis. |
| R6 | Doppelte Semantik mit `routing.parallel: false` für `planner` (`config/role-defaults.yaml:259-262`). | Missverständnis „Planner läuft nie parallel" vs. „Pläne beschreiben Parallelität". | Ein Satz in IC-2: die Routing-Angabe betrifft den Planner-Aufruf, nicht die geplante Parallelität. |
| R7 | RVW-IDs aus der SE-Kaskade sind dort definiert; Änderung dort zieht #1004. | ID-Drift. | IC-4 zitiert die Fundstelle und nennt das Format; keine eigene Kopie der Regel. |
| R8 | Verifikationspflicht auch für reine Doku-Tasks. | Unmessbare Tasks, Planner erfindet Befehle. | IC-5 erlaubt Datei-/String-Assertions als gleichwertigen Beleg; Beispiele im Template. |

## Trace-Anker

`spec-id: SPEC-planner-parallel-plan-contract`

- Issue: #1004 (Teile A–F) · Roadmap-Entscheidungen 9, 33, 53, 38e
- Umsetzungsplan: `docs/plans/2026-12-20-planner-parallel-plan-contract-plan.md`
- Vorläufer: `docs/specs/2026-12-08-orchestrator-handback-waiting-spec.md` (#1176, Handback-Zustand), `docs/specs/2026-12-09-progress-reporting-1357-spec.md` (Ledger/Checkpoint/Rehydrate)
- Verwandt, nicht Teil dieser Spec: #1176 (Orchestrator-Abschluss, geliefert), #681 (Worker-Liveness), #1113 (Ask-User, gleiche Datei `orchestrator.md`, strikt sequentiell nach dieser Spec)

## Anhang A — Evidenz (am Arbeitsbaum gelesen, Basis `c10d8ffa`)

| Anker | Datei | Beleg |
|---|---|---|
| Planner-Tools ohne `Bash` | `agents/1-generic/planner.md:7-12` | `[REPO]` |
| Plan-Template ohne Parallelfelder | `agents/1-generic/planner.md:41-66` | `[REPO]` |
| Output-Tabelle mit `Depends on` | `agents/1-generic/planner.md:122-127` | `[REPO]` |
| Persist-Pflicht (einziger `Write`-Zweck) | `agents/1-generic/planner.md:74-76`, `:99` | `[REPO]` |
| Plan-Header/Files/Interfaces-Regeln | `rules/1-generic/writing-plans.md:7-28`, `:49-58`, `:60-64` | `[REPO]` |
| Zwei-Stufen-Review, Runden-Cap | `rules/1-generic/plan-ledger.md:11-23` | `[REPO]` |
| Ledger/Checkpoint, Writer-Pflicht | `rules/1-generic/plan-ledger.md:27-47` | `[REPO]` |
| Ownership, Barrieren, `max-parallel-agents` | `rules/1-generic/plan-ledger.md:57-69` | `[REPO]` |
| Scope-Lock-Werkzeuge | `rules/1-generic/plan-ledger.md:71-74` | `[REPO]` |
| `FanoutTask`/`FanoutPlan` | `scripts/lib/orchestration.py:96-132` | `[REPO]` |
| Zyklen/Deadlocks | `scripts/lib/orchestration.py:193-257` | `[REPO]` |
| Überbelegung | `scripts/lib/orchestration.py:258-333` | `[REPO]` |
| Overlap-Prüfung | `scripts/lib/orchestration.py:336-364` | `[REPO]` |
| Plan-Pflichtsektionen und Parser | `scripts/lib/consistency/spec_plan.py:44-47`, `:104-108`, `:882-919` | `[REPO]` |
| Check-Verdrahtung | `scripts/lib/consistency/spec_plan.py:187-255` | `[REPO]` |
| `pipeline_stages`-Mechanik | `scripts/lib/pipelines.py:659-721`, `:724-769` | `[REPO]` |
| Handback-Zustand, `final-with-open-ledger` | `agents/1-generic/orchestrator.md:323`, `:468-505` | `[REPO]` |
| Statische Pre-Dispatch-Validierung | `agents/1-generic/orchestrator.md:269` | `[REPO]` |
| Rehydrate read-only | `scripts/lib/rehydrate.py:42-43`; `rules/1-generic/session-recovery.md:9-40` | `[REPO]` |
| Rehydrate-Aspekt | `config/spec-plan-groups.yaml:40-44` | `[REPO]` |
| Review-Paare | `config/role-defaults.yaml:2755-2764` | `[REPO]` |
| RVW-ID-Format | `rules/1-generic/se-cascade-review-lifecycle.md:23-25` | `[REPO]` |
| `max-parallel-agents` Schema | `config/project-config.schema.json:1130-1137`; `.meta-config/project.yaml:305` | `[REPO]` |
| `read_only_enforcement` Werte | `config/provider-capabilities.yaml:521`, `:662`; `scripts/lib/provider_transform.py:301-310` | `[REPO]` |
| Bash-Allowlist-Muster | `agents/1-generic/meta-doctor.md:49-73` | `[REPO]` |
| Grant-Regel K-3 | `scripts/lib/auto_commit.py:312-339` | `[REPO]` |
| Szenario-106-Konflikt | `tests/scenarios/asserts/106-auto-commit-authority-grant.sh:62-68` | `[REPO]` |
| Template-Soft-Caps | `scripts/lib/consistency/template_size.py:23-25` | `[REPO]` |
| Planner-Routing `parallel: false` | `config/role-defaults.yaml:259-262` | `[REPO]` |
| Phase-I-Fahrplan und Entscheidungen 9/33/53 | `docs/superpowers/plans/2026-11-11-phase-i-features-concept.md:205-210`; `docs/superpowers/plans/2026-11-10-backlog-roadmap.md:269`, `:281`, `:343-345`, `:459-462` | `[REPO]` |
| Harness-Verhalten über Turn-Grenzen | nicht im Repo reproduzierbar | `[OFFEN]` |
| argv-Durchsetzung für den `planner` je Provider | keine Laufzeitprobe in dieser Session | `[OFFEN]` |
