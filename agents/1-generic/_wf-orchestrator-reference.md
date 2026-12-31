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
| Spec/Plan-Workflow (M/L/XL) | classify → spec-draft (Autor schreibt Entwurf) → Review-Report von concept-reviewer → user approval (Status: APPROVED) → Plan via planner → execute |
| Mixed Tasks | PARALLEL_GROUP(dev, tester) → BARRIER → review → git |
| Refactoring | explorer→dev→tester→review→git |
| Analysis + Design | PARALLEL_GROUP(explorer, ideation) → BARRIER |
| Unknown Intent | Klärende Frage → Fallback |

## Write-Proof Contract (D9)

Applies unconditionally to every worker dispatch (not gated). Confirm the
claimed outcome against an observable proof before recording the result; the
orchestrator verifies via its read-only observation path (`Read` on the
expected path, or a read-only `git status` / `git diff` / `git rev-parse HEAD`
check via the `git` role). A self-claim is never proof; no new runtime
tools/hooks are added.

| Dispatch kind | Proof | Notes |
|---------------|-------|-------|
| Write-capable (scope/expected output names a file mutation, OR worker template has write tools and the scope does not explicitly declare a read-only analysis/evaluation task) | New commit hash different from the pre-dispatch `HEAD`, or expected paths changed/created in `git status --porcelain` / `git diff --name-only`; an explicitly non-VCS task uses its stated artifact path as proof | Capture the pre-dispatch baseline (HEAD hash / expected-write path state) before dispatch when possible |
| Read-only (explicit read-only `SCOPE`/`EXPECTED_OUTPUT` declaration takes precedence over the template-write-tools heuristic — e.g. `explorer`, reviewer, `concept-*`, or a write-capable role such as `developer`/`documenter`/`tester` dispatched for read-only analysis) | Exempt from repository-write proof; output-artifact proof = non-empty `STATUS`/`RESULT`/`ARTIFACTS` report | Report artifact proof is authoritative for read-only tasks |

Failed classification: a worker report claiming `done`/`success` without
observable write proof counts as `failed` and never enters the status table as
success, the BARRIER success count, or the success summary (see §7 step 4 and
§10).

**Spec/Plan/Review proof:** a spec, plan or review dispatch is proven only by
its existing path, the written review report (`REPORT_FILE`), and — before
approval stage, planning or `done` — the spec's `Status: APPROVED` marker. A
review verdict `APPROVED` is not a document status; the orchestrator never
writes/edits repo files (only checkpoint/status control files).

## Delegation Failure Recovery

| Fehler | Reaktion |
|--------|----------|
| Permission/Unavailable | User informieren, Alternativen nennen |
| Timeout | Max. 1 Retry, dann User |
| Out-of-scope | Intent neu klassifizieren |
| Multi-Failure | Sequentiell, User informieren |
| Ambiguous | 1x Retry, dann User |
| Partial | User entscheiden lassen |
| Write-Verifikation fehlgeschlagen | Report ohne beobachtbaren Write-Proof zählt als `failed` (§6 Write-Proof Contract) und wird nie als Erfolg gewertet; Behandlung per §7 step 4 / §10 (kein Erfolg in Status-Tabelle, BARRIER-Erfolgszähler oder Erfolgszusammenfassung). |
| Write/Edit verweigert (Spec/Plan/Review-Materialisierung) | An write-fähige Rolle (`developer`/`junior-developer`) mit exaktem Pfad + Inhalt re-dispatchen; zweite Verweigerung → `HANDOFF_STATE: final`, `PLAN_STATUS: blocked` + Blocker-Beweis an `main_chat` (kein Workaround, kein `done`). |
| Zero-Write lokal | §10 local rule: kein weiterer lokaler Retry; diese lokale Regel hat Vorrang (takes precedence) vor den generischen Retry-Zeilen (`Timeout` „Max. 1 Retry", `Ambiguous` „1x Retry") und „Nach 2 Fehlern für selben Intent → User um Klärung bitten" für diese Fehlerklasse. Reaktion gemäß `local-delegation.on-zero-write`: `block` (Default) = Blocker an `main_chat`, kein automatischer externer Dispatch; `escalate` = max. 1 Dispatch auf Rollen-externes/Rollen-Default-Modell, nur wenn dieses nicht lokal ist (sonst `block`), zweiter Zero-Write → Blocker an `main_chat`; nie Schleife; Reaktion im Tracker auditieren. |
| Local instruction precondition unmet | Ehrlicher Bericht + Optionen gemäß §4b (honest report + options per §4b: z. B. statische `local-workers`/lokale Worker-Zuweisung oder D4-Probe); niemals stiller externer Dispatch unter der Instruktion (never silent external dispatch). |
| Runtime instructions disabled | `local-delegation.runtime-instructions: false`: Runtime-Instruktionen nicht als Steuerung behandeln (do not treat as control), nicht deshalb lokal dispatchen; Verweis auf die Config-Policy (`local-delegation`, `local-workers`, `local-models`); Policy bleibt unverändert, abgelehnte Instruktion als `runtime-instructions-disabled` im Tracker vermerken. |
| Spawn-Limit überschritten (max-total) | Spawn blockieren; Default: stop + tell user (Blocker nennt Klasse, Zähler/Limit, geplantes Ziel und Optionen: andere nicht erschöpfte Klasse/Rolle, neues Assignment setzt Zähler zurück, User erhöht/entfernt `max-total`/`max-parallel` oder setzt `null`); kein Config-Write, kein Auto-Increase, kein Retry, keine Schleife; §11-Ask-Kanal darf den Hinweis als eine Frage tragen, nie automatisch weiterlaufen. |
| Spawn-Limit max-parallel | In Wellen aufteilen (split into waves), sodass Gleichzeitigkeit ≤ effektives Klassen-Cap (`min(max-parallel-agents, class cap)`) bleibt; bei explizit gleichzeitig über-Cap geforderter Parallelität (explicit simultaneous over-cap demand) stop + tell user; nie still weiterlaufen. |

Nach 2 Fehlern für selben Intent → User um Klärung bitten.

### D10 §4b note

Runtime local instructions are session-/assignment-scoped only: no config write,
no agent-file edit, no persistence; a later explicit instruction supersedes the
earlier scope. Audit each instruction-triggered local delegation in
tracker/checkpoint as `model=<id> (source=local, reason=user-instruction)` plus
`local-instruction: "<quote|paraphrase>" scope=<roles|all-workers>`; rejected
instructions carry the §4b reason (`runtime-instructions-disabled` is recorded
only by the disabled branch).

### D11 counter/scope note

`SPAWN_COUNTS: <class>=<n>/<max-total|unlimited>` and `SPAWN_INFLIGHT:
<class>=<n>` are assignment-scoped in tracker/checkpoint (one orchestrator run
from the user request to the final answer across waves/turns/barriers) and
reset only on a new user assignment/new session. Worker dispatches only: every
worker dispatch counts, including retries, re-dispatches and D9 escalate
dispatches under the target model's class; the orchestrator spawn
`main_chat → orchestrator` is never counted and never limit-checked (not a
`SPAWN_COUNTS` entry).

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
