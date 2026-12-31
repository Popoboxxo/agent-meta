# Plan-Ledger und Ausführung

Verbindliches Vorgehen bei der taskweisen Ausführung eines approvten Plans.
Normativ nur bei aktiviertem Spec/Plan-Workflow.

## Frischer Subagent pro Task

- Jeder Task wird von einem **frischen Subagenten** mit frischem Kontext ausgeführt.
- Der Handoff enthält: Task-ID, Spec-/Plan-Referenz, exakte Datei-Ownership
  (`Files:`), Interfaces (`Produces`/`Consumes`) und Akzeptanzkriterium.
- **Routing:** Der Task-Loop (Implementer, Reviewer, Fix-Runden) gehört dem
  `orchestrator`. Der Main Chat reicht nur den Brief/Plan-Pfad an den `orchestrator`
  und dispatcht keine Worker direkt; ein Harness-Skill wie
  `subagent-driven-development` läuft nur innerhalb eines vom `orchestrator`
  gestarteten Loops.
- Nach dem Task folgt ein **zweistufiges Review**, bevor der nächste Task startet;
  die Ergebnisse fließen in den Ledger:
  1. **Stufe 1 — Requirement-Treue** (Pipeline-Stage `review-req`, Reflection-Pair
     `task-req-review-loop`): Prüfung gegen die Akzeptanzkriterien des Tasks — **vor**
     der Qualitätsprüfung.
  2. **Stufe 2 — Qualität** (Pipeline-Stage `review-quality`, Reflection-Pair
     `task-quality-review-loop`): Code-Qualität und Blast-Radius.
- Beide Stufen laufen als Loop mit je `max_iterations: 2`. Der aggregierte Runden-Cap
  `task-review.max-rounds: 4` (Pipeline-Override in `config/role-defaults.yaml`)
  begrenzt die Gesamtzahl der Review-Runden; ist der Cap erreicht, wird **nicht** weiter
  iteriert, sondern der Stand bleibt offen und wird an den Menschen gemeldet.
- Das Routing bleibt ausschließlich deklarativ in `config/role-defaults.yaml`
  (`quality_pipelines`/`reflection_pairs`); diese Rule nennt nur Stage-/Pair-IDs.

## Review-Befunde und Phasen-Gate

- **Jeder Befund bekommt eine stabile ID** `RVW-YYYY-MM-DD-NNN-<k>` (Format aus
  `rules/1-generic/se-cascade-review-lifecycle.md`); die ID wird nicht neu erfunden.
- **Ablage:** Der Befund steht im `**Review-Findings:**`-Feld des **Quell-Tasks**
  (der Task, dessen Review ihn erzeugt hat) und verlinkt den **Ziel-Task**, in dem er
  behoben wird: `<RVW-ID> <disposition> → <ziel-task>`. Dispositionen sind
  `fixed`, `accepted` und `deferred`; `accepted` und `deferred` verlangen eine
  Begründung in derselben Zeile.
- **Writer-Erhalt:** `--update-plan-ledger` ändert ausschließlich Checkbox-Marker
  sowie die `Status:`-Zeile samt `approved-by:`-Provenienz; der
  `Review-Findings:`-Block überlebt den Rewrite byte-gleich. Der Writer prüft das
  als Nachbedingung am **fertigen Dokument** (auch für `--status`) und verweigert
  sonst den Schreibvorgang (`ledger-rewrite-changed-content`). Befunde werden
  nicht manuell in einen zweiten Ort kopiert.
- **Phasen-Gate:** Eine Phase schließt nur, wenn alle ihre Tasks `success` sind,
  jede `**Verification:**`-Zeile beobachtet wurde (IC-5-Live-Verifikation) **und** kein
  `deferred`-Befund offen ist. Phasen werden über ihre Kennung verglichen (`P1` ==
  `P1 — Demo`, `Phase A` == `Phase A — Demo`). Ein Phasenabschluss mit
  `deferred`-Befund ist ein `spec_plan_review_findings`-**ERROR**; eine `RVW`-ID ohne
  zugehörigen Befund ist ein **WARNING** desselben Checks.

## Ledger

- Der **Ledger ist die Plan-Datei selbst**: Checkboxen (`- [ ]` / `- [x]`) sind die
  menschlich lesbare Sicht auf den Fortschritt. Checkboxen in einem fenced
  Code-Block sind Beispiele: sie werden weder gezählt noch gesetzt (Writer und
  Parser lesen denselben Fence-Scan, `scripts/lib/plan_blocks.py`).
- Zusätzlich wird der Task-Fortschritt an die bestehende Recovery-Infrastruktur
  gebunden: `CheckpointStore` (`scripts/lib/checkpoint.py`) über
  `barrier.checkpoint_ref` (z. B. `.meta-viz/checkpoints/...` — illustratives
  Beispiel). Die Checkpoint-Wurzel ist über `progress.checkpoint-dir`
  konfigurierbar, der Progress-Dateipfad über `progress.dir`; `.meta-viz/checkpoints`
  bzw. `.meta-viz/progress` sind nur die Framework-Defaults (Top-Level-`progress`-Block
  in `.meta-config/project.yaml`).
- **Writer-Pflicht statt reiner Handarbeit:** Der Checkbox-Zustand wird nach jedem Task
  vom Ledger-Writer (`scripts/lib/plan_ledger.py`, Modus `--update-plan-ledger`)
  geschrieben; die manuelle Pflege ist nur der Fallback. Der geschriebene Zustand muss
  exakt der `parse_plan_ledger`-Semantik entsprechen.
- `execute_plan` (IC-06) schreibt zusätzlich pro Entry einen Checkpoint und schließt den
  Ledger über `ledger_path` ab (nur `success`-Entries; Ledger-Fehler sind fail-soft).
{{#if SPEC_PLAN_APPROVAL_DELEGATED}}
- `--status APPROVED*` nur mit `--approved-by user-instruction` und datiertem Status; bei Nicht-APPROVED-Status entfernt der Writer die Provenienz-Zeile.
{{/if}}
- **Kein neues Ledger-Format:** Checkbox-Zustand ist die menschliche Sicht, der
  Checkpoint die maschinenlesbare Recovery-Quelle. Nach einem Abbruch wird aus dem
  Checkpoint wieder aufgesetzt.
- **Progress-Store ist Anzeige, keine Recovery:** `--progress-report [PLAN]` (read-only)
  zeigt den Task-Fortschritt als Tabelle, `--progress-update` schreibt ein Event in
  `<progress.dir>/runs/<scope>.json`. Der Store ist Anzeige/Projektion und keine
  Recovery-Quelle (Recovery bleibt der Checkpoint, siehe oben); einen Default-Bucket gibt
  es nicht: `--progress-update` verlangt `--session-id` oder `--plan`/`--plan-id`.
  Der Report rendert zusätzlich read-only die Checkpoint-Sessions
  (`<progress.checkpoint-dir>/<session>.json`, neueste zuerst) bzw. als Fallback
  `<progress.dir>/current.md`; er schreibt nie.

## Resume-Vorrang

- Eine Welle endet mit `waiting` oder `final`; `waiting` ist **nicht** terminal. Der Turn
  nennt offene Reports **und** den offenen Plan-Task (`plan_ref`, `task_id`, Orchestrator-Feld
  `PLAN_RESUME`).
- Der nächste Turn setzt **ausschließlich** über den bestehenden read-only Pfad auf:
  `python3 scripts/sync.py --rehydrate` (`scripts/lib/rehydrate.py::rehydrate`) →
  `find_resumable_session` → `next_task_ref`. Detailverhalten:
  `rules/1-generic/session-recovery.md`.
- Fortgesetzt wird genau an `next_task_ref`: **nie umsortieren, nie überspringen**. Ist
  `next_task_ref` nicht eindeutig, wird nicht fortgesetzt (fail-closed, Meldung an
  `main_chat`); gibt es keinen offenen Stand, wird „no unfinished session" gemeldet und die
  Plan-Arbeit beginnt normal.
- `final` mit offenen Checkboxen ist der Handback-Verstoß `final-with-open-ledger` und wird
  als **ERROR** berichtet, nicht als Erfolg zusammengefasst.
- Der Resume-Pfad schreibt nichts außer über die vorgesehenen Writer (`--checkpoint`,
  `--update-plan-ledger`); der Resume-Kontext ändert nur den Wiedereinstieg, nie den Plan.
  Die Turn-Mechanik (Feld `PLAN_RESUME`, Handback-Zustand) rendert
  `agents/1-generic/orchestrator.md` §7a; normativ bleibt diese Rule — das Template ist die
  Kurzfassung für den einzelnen Turn, keine zweite Semantik.

## Ownership und Barrieren

- Datei-Ownership pro Task kommt aus dem `Files:`-Block des Plans.
- Vor paralleler Ausführung wird die Ownership-Disjunktheit mit
  `check_plan_file_overlap` (`scripts/lib/orchestration.py`, aufbauend auf
  `check_file_overlap`) geprüft. Nur **ownership-disjunkte** Tasks laufen parallel.
- Der Task-Graph stützt sich auf `FanoutPlan`/`validate_plan`; Zyklen und Overlaps
  im `parallel_group` sind Fehler.
- `max-parallel-agents` bleibt die Obergrenze der Parallelität.
- `execute_plan` ist verdrahtet (IC-06): Es schreibt pro Entry einen Checkpoint
  (`checkpoint_from_barrier_entry`, Identität nur aus explizitem `plan_id`) und schließt
  über `ledger_path` den Plan-Ledger ab. **Nur** der G-08-Dispatcher-Backend
  (automatischer In-Harness-Dispatch) bleibt out-of-scope.

## Scope-Lock

- Vor dem Task-Abschluss: `scripts/check_plan_scope.py --plan <plan> --base origin/main` (vor Commit `--working-tree`) + `scripts/check_plan_refs.py --plans <plan> --ref origin/main`.
- Datei ohne Plan-Deklaration = **Scope-Creep**: Task stoppen. Plan ohne Deklaration = Usage-Fehler (Exit 2).

## Worktree-Verbot (Adaption)

- **Niemals** das Argument `isolation: "worktree"` beim Spawnen von Subagenten
  verwenden (siehe `no-worktree-isolation`). Worktree-Isolation wird im Spec/Plan-
  Workflow **nicht** genutzt.
- Der Ersatz ist kein Worktree, sondern die Kombination aus **expliziter Ownership +
  Barrieren + Checkpoint-Ledger**.
- Repo-Containment bleibt unangetastet: Schreiben nur im Projektroot und im konfigurierten Scratch-Sink (`{{TMP_SINK_PATH}}/`).

## Archiv-Trigger

- Trigger `archive.trigger: plan-complete`: **alle Checkboxen gesetzt** UND der Plan ist
  **gemergt** (F5).
- Die Merge-Erkennung ist **rein manuell**: Der Orchestrator/das Team bestätigt den
  Merge-Status, bevor archiviert wird. Es gibt **keine** automatische Merge-Erkennung und
  **keine** Provider-Abstraktion.
- Ziel `archive.target` (Default `docs/plans/archive`, Basis `{{SPEC_PLAN_PLANS_DIR}}/archive`).
  Die bestehende Konvention des Plan-Verzeichnisses bleibt maßgeblich.
- Modus `archive.mode`:
  - `auto` → Stage `archive`; `archive.agent` ist Config-Wert, ausgeführt über die Pipeline. Kein direkter Dispatch.
  - `ask` → Rückfrage; erst nach Zustimmung archivieren. Fragen an den Nutzer folgen
    `ask-user-default` (natives Frage-Tool zuerst, Plain Text/Relay nur als Fallback).
  - `off` → nichts.
- `archive.agent`: `documenter` (Default, KE-unabhängig) bzw. `knowledge-ingestor` bei
  KE-Route (`index.mode: knowledge-engine`).
- Die Archivierung erfolgt **agentenbasiert** — ein **Sync-Schritt** zur Archivierung ist
  explizit **Nicht-Ziel** (F11).

**Routing:** Ich dispatche nicht selbst. `archive.agent` ist ein Config-Wert und wird
über die Pipeline ausgeführt.
