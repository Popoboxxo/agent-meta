# Spec/Plan-Workflow (Master-Rule)

Verbindlicher Ablauf für jede Feature-/Change-Anfrage, die nicht als reine
Kleinständerung (S) durchgeht. Normativ nur, solange der Spec/Plan-Workflow im
Projekt aktiviert ist (`spec-plan-workflow.enabled`); ist er deaktiviert, wird
diese Rule gar nicht ausgeliefert.

## Phasen

```
classify → spec → review → approve → plan → execute
```

Specs heißen `YYYY-MM-DD-<topic>-design.md` oder `YYYY-MM-DD-<topic>-spec.md`.

1. **classify** — jede Anfrage VOR jeder Implementierung klassifizieren (siehe unten).
2. **spec** — bei Bounded/Architectural eine Spec nach dem Pflicht-Template schreiben
   (`concept-specifier`; XL vorgelagert `concept-architect`), Self-Review, Ablage als
   **Entwurf** (`Status: Entwurf` / DRAFT) unter `{{SPEC_PLAN_SPECS_DIR}}/`.
3. **review** — `concept-reviewer` reviewt die geschriebene Spec bei **M/L/XL** und
   schreibt einen Review-Report (`{{ARTIFACT_REVIEWS_DIR}}/...`, `REPORT_FILE`);
   Verdict `APPROVED` ist kein Dokument-Status. L/XL mit Review-Loop.
4. **approve** — explizite Nutzerfreigabe abwarten; erst sie setzt `Status: APPROVED`
   (delegiert nur mit Provenienz-Zeile). Ohne `Status: APPROVED` kein Plan und kein Code;
   ohne Review-Report keine Approve-Stage.
5. **plan** — nur gegen eine Spec mit `Status: APPROVED` (`planner`, `writing-plans`);
   kein Direkteinstieg in Code.
6. **execute** — taskweise Ausführung nach `plan-ledger`.

## Materialisierung

Spec/Design/Plan/Review-Report schreiben ihre Autor-Rollen (`concept-architect`/
`concept-specifier`, `planner`, `concept-reviewer`) — nie der `orchestrator` (`Write` nur
für Checkpoint-/Status-Dateien). Verweigert der Autor Write/Edit, re-dispatcht der
Orchestrator eine write-fähige Rolle (`developer`/`junior-developer`) mit exaktem Pfad +
Inhalt; zweite Verweigerung → `HANDOFF_STATE: final`, `PLAN_STATUS: blocked` mit
Blocker-Beweis an `main_chat` (kein Workaround). Kein Abschluss (`done`) ohne existierende
Artefakte, Review-Report und `Status: APPROVED`.

## Klassifikation (S/M/L/XL ↔ Klasse)

Angekoppelt an das bestehende S/M/L/XL-Routing des Orchestrators:

| Task-Size | Klasse | Pipeline-Stage | Artefakt |
|---|---|---|---|
| **S** (≤{{TASK_SIZE_S_MAX}} Dateien) | *(Workflow übersprungen)* | — (bestehende Pipeline, Tier via `plan-driven.allowed_agents`) | keines |
| **M** ({{TASK_SIZE_M_MIN}}–{{TASK_SIZE_M_MAX}} Dateien) | **Bounded** | specify → review → approve → plan | Spec + Review-Report + Plan |
| **L** ({{TASK_SIZE_L_MIN}}–{{TASK_SIZE_L_MAX}} Dateien) | **Bounded** (mit Review-Loop) | specify → review (Loop) → approve → plan | Spec + Review-Report + Plan |
| **XL** ({{TASK_SIZE_XL_RANGE}} Dateien) | **Architectural** | specify (vorgelagertes Systemdesign) → review → approve → plan | Design + Spec + Review-Report + Plan |
| Recherche ohne Produktionsänderung | **Spike** | explore | Spike-Doc |

**Routing:** Ich dispatche nicht selbst.

Route: `quality_pipelines.concept-driven-dev` (Spike: `quality_pipelines.concept-development`).
Die Pipeline-/Pair-Deklaration in `config/role-defaults.yaml` ist die einzige Routing-Quelle;
diese Klassifikation nennt nur die Stage-Ergebnisse.

**Architectural — qualitatives Zusatzkriterium (F7):** `XL → Architectural` ist NICHT
exklusiv an `>20 Dateien` gebunden. Unabhängig von der Dateizahl ist eine Anfrage
zusätzlich als **Architectural** einzustufen, sobald eines der folgenden Kriterien
zutrifft:

- **öffentliche Schnittstellen/Contracts** sind betroffen,
- **Datenmodell/Schema** ist betroffen,
- **mehr als eine Subsystem-/Komponentengrenze** wird überschritten.

Die Dateizahl bleibt als zusätzliches Signal erhalten.

## Approval-Gate (Convention boundary)

Das Approval-Gate ist eine **Convention boundary** gegen akzidentellen Missbrauch,
keine Security boundary (Convention boundary = fail-closed nur gegen akzidentellen Missbrauch, Security boundary = auch gegen deliberate Umgehung).

- Vollständig greift der Gate nur über die Pipeline-Route (`requires_approval`-Stage).
- Ad-hoc-Dispatches, `quick-fix` und `bugfix` haben keine Classify-/Approve-Stage — der Orchestrator klassifiziert sie regelbasiert vor dem Dispatch: S-Klasse ohne Artefakt direkt, M/L/XL erst nach freigegebener Spec/Plan (`Status: APPROVED`).
- Ohne explizite Freigabe (`Status: APPROVED`) darf für M/L/XL weder ein Plan noch
  eine Implementierung entstehen.
{{#if SPEC_PLAN_APPROVAL_DELEGATED}}
- Ist `approval.mode: delegated`, darf ein Agent `Status: APPROVED` nur auf explizite Nutzeranweisung in der aktuellen Session setzen und schreibt unmittelbar darunter `> approved-by: user-instruction <YYYY-MM-DD>` (Datum aus dem Status). Die Harness-Freigabe der Stage (`requires_approval`) ist keine solche Nutzeranweisung.
- Grenze: Die Auto-Mode-Freigabe des Harness (Classifier) liegt außerhalb dieses Repos; `delegated` ändert nur die Konvention, nicht die Harness-Gates.
{{/if}}

## Spec-Template (Pflichtsektionen)

```markdown
# <Topic> — Spec
> Status: Entwurf | APPROVED (Datum)        # Approval-Marker (maschinenlesbar)
## Problem / Ziel / Nicht-Ziele
## Interface Contracts (Datei:Symbol, Signatur, Fehlerpfade)
## Datenfluss
## Acceptance Criteria (nummeriert, testbar)
## Offene Fragen + Risiken
## Trace-Anker: spec-id: SPEC-<slug>        # Plan referenziert diesen Wert
```

- Ablage: Specs liegen unter `{{SPEC_PLAN_SPECS_DIR}}`.
- Entwurf zuerst: `Status: Entwurf` (DRAFT) bis zur expliziten Nutzerfreigabe; der
  Review-Report entsteht vor der Approve-Stage, `Status: APPROVED` erst nach der Freigabe.
- Approval-Marker: `Status: APPROVED` (maschinenlesbar, Datum ergänzen).
{{#if SPEC_PLAN_APPROVAL_DELEGATED}}
  Bei Agenten-Setzung gilt: die Provenienz-Zeile ist Pflicht; ein Review-Verdict `APPROVED` ist kein Dokument-Status.
{{/if}}
- Trace-Anker: `spec-id: SPEC-<slug>` — der Plan referenziert diesen Wert.
- Plan-Umsetzungsstand: im selben PR wie die dokumentierte Phase committen und nur getrackte Pfade zitieren (nie `.meta-viz/`-Checkpoints).
- Fragen werden einzeln gestellt (nicht als Fragenkatalog), Lösungen als 2–3 Ansätze
  mit Trade-offs; das Design wird abschnittsweise abgenommen.
- Fragen an den Nutzer folgen `ask-user-default`: natives Frage-Tool zuerst, Plain
  Text/Relay nur als einmaliger Fallback.

## SE-Abgrenzung

Der Spec/Plan-Workflow startet **keine** SE-Kaskade automatisch. Die SE-Kaskade
(`se-cascade-*.md`, Master-Switch `systems-engineering.enabled`) bleibt ein eigener,
explizit aktivierter Prozess. Wird ein Feature als `Architectural` eingestuft, ist ein
optionaler SE-Aufstieg möglich — aber **kein Auto-Start**. Beide Switches bleiben
unabhängig.

## Rollen

Keine neue Rolle: `ideation`, `concept-architect`, `concept-specifier`,
`concept-reviewer`, `planner` und `orchestrator` tragen den Ablauf; `developer`/
`junior-developer` sind der Write-Fallback bei verweigerter Materialisierung.
