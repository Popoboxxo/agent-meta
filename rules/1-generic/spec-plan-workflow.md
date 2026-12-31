# Spec/Plan-Workflow (Master-Rule)

Verbindlicher Ablauf für jede Feature-/Change-Anfrage, die nicht als reine
Kleinständerung (S) durchgeht. Normativ nur, solange der Spec/Plan-Workflow im
Projekt aktiviert ist (`spec-plan-workflow.enabled`); ist er deaktiviert, wird
diese Rule gar nicht ausgeliefert.

## Phasen

```
classify → spec → approve → plan → execute
```

Specs heißen `YYYY-MM-DD-<topic>-design.md` oder `YYYY-MM-DD-<topic>-spec.md`.

1. **classify** — jede Anfrage VOR jeder Implementierung klassifizieren (siehe unten).
2. **spec** — bei Bounded/Architectural eine Spec nach dem Pflicht-Template schreiben,
   Self-Review, danach `concept-reviewer` (bei L/XL verbindlich).
3. **approve** — explizite Freigabe abwarten; ohne `Status: APPROVED` kein Plan und
   kein Code.
4. **plan** — nach der Freigabe MUSS ein Plan entstehen (`writing-plans`); kein
   Direkteinstieg in Code.
5. **execute** — taskweise Ausführung nach `plan-ledger`.

## Klassifikation (S/M/L/XL ↔ Klasse)

Angekoppelt an das bestehende S/M/L/XL-Routing des Orchestrators:

| Task-Size | Klasse | Pipeline-Stage | Artefakt |
|---|---|---|---|
| **S** (≤{{TASK_SIZE_S_MAX}} Dateien) | *(Workflow übersprungen)* | — (bestehende Pipeline, Tier via `plan-driven.allowed_agents`) | keines |
| **M** ({{TASK_SIZE_M_MIN}}–{{TASK_SIZE_M_MAX}} Dateien) | **Bounded** | specify → approve → plan | Spec + Plan |
| **L** ({{TASK_SIZE_L_MIN}}–{{TASK_SIZE_L_MAX}} Dateien) | **Bounded** (mit Review-Loop) | specify → review (Loop) → approve → plan | Spec + Plan |
| **XL** ({{TASK_SIZE_XL_RANGE}} Dateien) | **Architectural** | specify (vorgelagertes Systemdesign) → approve → plan | Design + Spec + Plan |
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
`concept-reviewer`, `planner` und `orchestrator` tragen den Ablauf.
