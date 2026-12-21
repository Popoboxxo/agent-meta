# Orchestrator — Referenz (Lazy-Load)

> Auslagerung aus `orchestrator.md` zur Token-Reduktion. Der Orchestrator liest
> diese Datei **nur bei Bedarf** — nicht Teil des Standard-Kontexts.
>
> Pfad im Zielprojekt: `.agent-meta/agents/1-generic/_wf-orchestrator-reference.md`
>
> `_`-Präfix → wird von `sync.py` nicht als Agent generiert (Konvention wie
> `_wf-sync-interface.md`).

## Few-Shot Patterns

| Pattern | Vorgehen |
|---------|----------|
| Single Feature | Pipeline `feature-lifecycle` (Quelle: `config/role-defaults.yaml`); Stages req/tests/verify/approve sind konditional, kein Review-Stage |
| Plan vorhanden | planner→feature-lifecycle(plan_ref=<path>) |
| Multi-Bug Fix | FANOUT(N, developer) → BARRIER → git |
| Mixed Tasks | PARALLEL_GROUP(dev, tester) → BARRIER → review → git |
| Refactoring | explorer→dev→tester→review→git |
| Analysis + Design | PARALLEL_GROUP(explorer, ideation) → BARRIER |
| Unknown Intent | Klärende Frage → Fallback |

## Delegation Failure Recovery

| Fehler | Reaktion |
|--------|----------|
| Permission/Unavailable | User informieren, Alternativen nennen |
| Timeout | Max. 1 Retry, dann User |
| Out-of-scope | Intent neu klassifizieren |
| Multi-Failure | Sequentiell, User informieren |
| Ambiguous | 1x Retry, dann User |
| Partial | User entscheiden lassen |

Nach 2 Fehlern für selben Intent → User um Klärung bitten.

## Handback und Resume (Teil E, #1004)

| Lage am Wellen-Ende | Handback-Zustand | Resume-Einstieg im nächsten Turn |
|---------------------|------------------|----------------------------------|
| noch Reports offen | `waiting` (nicht terminal); `PLAN_RESUME` nennt den offenen Plan-Task | keiner — der Turn endet, die Reports laufen weiter |
| alle Reports terminal, Ledger hat offene Checkboxen | `waiting`; `final` wäre hier der Verstoß `final-with-open-ledger` (ERROR) | `python3 scripts/sync.py --rehydrate` → `next_task_ref` |
| alle Reports terminal, Ledger geschlossen | `final` mit Abschlussbericht | keiner — die Welle ist beendet |
| `next_task_ref` nicht eindeutig | `waiting`; Meldung an `main_chat` | keiner (fail-closed) |

Der Orchestrator entscheidet **nie** über Umsortierung, Überspringen oder einen neuen
Plan-Einstieg; die Semantik steht in `rules/1-generic/plan-ledger.md`
(„Resume-Vorrang"), die Turn-Mechanik in `agents/1-generic/orchestrator.md` §7a.

## Summarization-as-a-Contract

**Rationale (issue #267):** Each worker returns ONLY its compact summary — the
STATUS/RESULT/ARTIFACTS block. The orchestrator context is the scarce resource, so raw
output (logs, diffs, verbose tool output) is archived under
`.meta-viz/checkpoints/<session-id>/` via `CheckpointStore.save_raw_output` and comes
back as a `checkpoint_ref` pointer. Never re-request raw output into the context to
"double-check" — read the referenced file only when details are actually needed.

**Checkpoint format:** the `Full output: <checkpoint_ref>` lines are pointers into the
archived raw output — follow the reference instead of re-requesting. The
orchestrator-facing barrier entry carries the bounded 2–3 sentence `summary` plus its
`checkpoint_ref`; the full raw body stays in the archive.

**Harness enforcement (issue #265):** `scripts/lib/orchestration.py` persists
`raw_output` via `CheckpointStore.save_raw_output` and clears it from the entry
(`BarrierEntry` carries `summary` + `checkpoint_ref` only), so raw output is never
re-rendered into the orchestrator context.

## Delegation-first (Direct-Read Policy)

Standard (Default `orchestrator.delegation-first: true`): Der Orchestrator liest
selbst nur Koordinationsmetadaten und delegiert Recherche — **When in doubt,
delegate.**

| Situation | Vorgehen |
|-----------|----------|
| Koordinationsmetadaten, framework-eigene Infos, Pläne/Specs/Audits, einzelne Dateien/Verweise | direkt lesen — kurzer Einzelausschnitt pro Entscheidungsphase erlaubt; blockierender Fallback nur mit Tracker-Vermerk `direct-read-fallback` |
| Recherche im Gesamtquellcode (Multi-Datei, Glob, Grep, Symbol-, Dependency-, Impact-Analyse) | an `explorer` delegieren |
| Lange Analysejobs | an `explorer` delegieren |
| Zweifel, ob direkt lesen oder delegieren | delegieren („When in doubt, delegate.") |

**Rollen-Mapping:** `explorer` (Recherche), `log-analyzer`/`test-executor`/`tester`
(Logs/Tests), `git` (Git), `documenter`/`technical-writer` (Dokumentation und
Reports), `concept-*`/`planner` (Specs/Pläne), `code-reviewer`/`validator` (Urteile).

**Explorer-Lücken-Routing:** Lücken, die Shell/Tests/Git, eine Code-Änderung oder
ein Urteil brauchen, gehen an `git`, `test-executor`, `log-analyzer` oder
`code-reviewer` — nicht zurück an den Orchestrator.

**Briefing und Follow-up:** Der `Research Brief` mit den Feldern TASK / CONTEXT /
SCOPE / QUESTIONS / EXPECTED_OUTPUT / STOP_CONDITIONS / FOLLOW_UP bildet auf
`task-spec-v1` ab (`t` / `ctx` / `con` / `refs`); es entsteht kein neues Schema.
Das Ergebnis bleibt `explorer-output-v1`. Ein Follow-up an einen beendeten Worker
ist verboten — ein frischer Dispatch trägt den vorherigen Report bzw.
`checkpoint_ref` mit sich.

### Option `orchestrator.delegation-first`

| Wert | Verhalten |
|------|-----------|
| unset oder `true` (Default) | Delegation-first-Prompt-Guidance in `orchestrator` und `explorer` (Direct-Read Policy, Research Brief, Briefing intake) |
| `false` | Legacy-Promptverhalten ohne Delegation-first-Marker |

Boolescher Schalter in `.meta-config/project.yaml` unter `orchestrator`; globaler
Default `true`, pro Projekt überschreibbar. Gilt nur auf Projekt-Scope, keine
Provider-Overrides in v1.
