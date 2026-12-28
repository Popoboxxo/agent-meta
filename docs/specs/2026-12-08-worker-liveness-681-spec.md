# Liveness Verification für langlebige Subagent-Dispatches (#681) — Spec

> Status: APPROVED (2026-12-09)
> Issue: [#681](https://github.com/Popoboxxo/agent-meta/issues/681) (offen) · APPROVED-Konzept: `docs/specs/2026-11-20-phase-i-681-concept.md` (`CONCEPT-PHASE-I-681-2026-11-20`) · vorheriger Plan: `knowledge/wiki/plans/am-phase-i-681-liveness-verification.md` (BLOCKED auf I-N7)
> Basis: `main` `032bdf9b` (dieser Checkout: Branch `feat/orchestrator-model-routing`; vor dem ersten Commit gegen den PR-Basis-Commit neu verifizieren)
> Klassifikation: **M / Bounded** bei I-N7-Default „gemeinsame Cross-Skill-Referenz" (5–6 Dateien, Schätzung: `rules/1-generic/worker-liveness.md`, `tests/test_liveness_guidance_681.py`, ggf. `rules/1-generic/use-lazy-rules.md`-Pointer, `config/rules-presets.yaml`, Doku); **L / Bounded** bei I-N7 „`agents/1-generic/orchestrator.md`" (Template-Rebaseline). Kein Schema-/Datenmodell-Eingriff.
> Ablage: `.tmp/specs/` nur, weil `docs/`-Writes in der Review-Runtime verweigert sind; bei APPROVED nach `docs/specs/` überführen.
> Autor: Orchestrator (Phase 1) · Review: ausstehend
> Nicht in diesem Dokument: Implementierung, Testcode, Plan, Commits, Branch, Issue-Statusänderung.

## Problem / Ziel / Nicht-Ziele

### Problem

Ein langlebiger Dispatch, der still hängt, sieht von außen identisch aus wie einer, der noch arbeitet: gemeldeter `status: running`, keine neuen Notifications. Die vorhandene Warte-Guidance sagt, *wie* man wartet, aber nicht, *wie man einen Wedge erkennt*. Das kostet Stunden (Issue-Beleg: 3 h Stall in einem 29-Task-SDD-Lauf) und hinterlässt unverifizierte Arbeit.

### Was #1176 bereits abdeckt (Abgrenzung, verifiziert)

| Frage | Abgedeckt von | Beleg |
|---|---|---|
| „Turn nicht beenden, solange Hintergrund-Worker laufen; Reports einsammeln" | **#1176** (erledigt) | `agents/1-generic/orchestrator.md:241` (Sync-Call-Vertrag), `:246` (Background-Dispatch), `:265` (BARRIER), `:288` (Hard interrupt / Wait strategy) |
| „Worker-Control-Tools nutzen, um einen hängenden Worker zu beenden" | **#1176** (teilweise) | `orchestrator.md:241,288` nennt `{{WORKER_CONTROL_TOOLS}}` (`SendMessage`, `TaskStop`, provider-spezifisch) |
| „Ist der Worker überhaupt noch lebendig? Wann ist Warten ein Wedge? Welche Signale beweisen Aktivität?" | **#681** (offen) | dieses Dokument |

**Befund zur parent'schen Notiz `HANDOFF_STATE: waiting` / `PENDING_REPORTS`:** Diese Identifier kommen in diesem Checkout **nicht** vor (Grep über das ganze Repo: 0 Treffer; nur der ältere #1176-Wortlaut oben). Entweder liegen sie in einem neueren Stand von `main` oder im externen Harness. Diese Spec nimmt sie deshalb nur als **offene Integration** an (Q5), erfindet sie nicht und baut kein paralleles State-Machine-Vokabular.

### Weitere Verifikation des Ist-Stands

| Issue-Aussage | Heute | Beleg |
|---|---|---|
| Ziel-Skill `subagent-driven-development` soll geändert werden | **nicht in diesem Repo:** kein Skill-Verzeichnis mit dieser Datei (Glob: 0 Treffer); der Skill ist nur als externe Empfehlung registriert | `config/recommended-skills.yaml:52`; `rules/1-generic/use-orchestrator.md:103` |
| Abhängigkeit von #1176/Phase D vor der Umsetzung | **erfüllt im Sinne der Abhängigkeit:** #1176 hat einen Text und gilt als erledigt; die Abnahme braucht laut Bugfix-Spec noch Live-E2E (kein Code-Fix) | `docs/specs/2026-12-03-bugfix-bundle-spec.md:26,84` |
| I-N7 (Ablageort, Schwellwert) ist zu entscheiden | reproduziert: vormaliger Plan ist genau deswegen BLOCKED und legt keine Datei an | `knowledge/wiki/plans/am-phase-i-681-liveness-verification.md:18,46-61,78-89` |
| Konzept ist APPROVED | reproduziert | `docs/specs/2026-11-20-phase-i-681-concept.md:8-9` |

### Ziel

Die sechs Content-Kriterien des Konzepts werden als prüfbarer Vertrag festgeschrieben und nach der I-N7-Entscheidung an genau einem Ort umgesetzt; #1176-Mechanik wird referenziert, nicht dupliziert; die externe Skill-Änderung bleibt als dokumentierte Folgearbeit offen.

### Nicht-Ziele

- Keine Entscheidung über I-N7 (Ablageort, fest vs. konfigurierbar) in dieser Spec ohne User-Freigabe.
- Keine Änderung an `subagent-driven-development` (externes Harness-Plugin, nicht im Repo).
- Keine Duplikation der #1176-Warte-/Handback-Regeln.
- Keine neue Plattform-/Runtime-Fähigkeit; Liveness-Proben sind read-only.
- Kein `TaskStop` gegen einen Worker ohne zwei negative Signale und fehlgeschlagenen Check-in (Guard, s. Recovery).
- Keine Issue-Statusänderung, keine Closing-Keywords.

## Interface Contracts (Datei:Symbol, Signatur, Fehlerpfade)

### IC-681-1 — I-N7-Entscheidungsfelder (Entscheidung durch den User, nicht durch den Planer)

Die Umsetzung startet erst, wenn beide Felder mit User-Freigabe gesetzt sind. Das Entscheidungsartefakt ist die Sektion `## I-N7-Entscheidung` in genau dieser Spec (kein zweites Dokument):

```yaml
## I-N7-Entscheidung
I-N7-Status: OFFEN | APPROVED
I-N7-Ablageort: OFFEN | <Skill subagent-driven-development | gemeinsame Cross-Skill-Referenz | agents/1-generic/orchestrator.md>
I-N7-Schwellwert: OFFEN | <fest 90 min | konfigurierbar | task-relative (small 10/15, medium 20/30, long 60/90 upper bound; #1772)>
```

- Heute: alle drei Werte `OFFEN`.
- `APPROVED` nur durch den User; der Test akzeptiert `OFFEN` oder einen gültigen Wert, aber nie einen ungültigen oder leeren Wert.
- Bei `APPROVED` mit „fest" ist `T` = 90; bei „konfigurierbar" ist `T` eine Config-Referenz, kein Symbol-Platzhalter (siehe IC-681-2).

Entscheidungsvorlage (Folgen, keine Wahl):

| Option Ablageort | Ownership | Rebaseline | Erreichbarkeit |
|---|---|---|---|
| externer Skill | Harness-Plugin, nicht versioniert | keine | direkt für SDD-Nutzer, nicht für agent-meta |
| Cross-Skill-Referenz (z. B. `rules/1-generic/worker-liveness.md`) | agent-meta | keine Golden-Änderung (Lazy-Rule wird Skill, nicht Kontext eingebettet) | alle Framework-Nutzer; externer Skill muss verlinken |
| `agents/1-generic/orchestrator.md` | agent-meta, geteilte Datei | Template-Rebaseline (Goldens, Hashes, Standalone) | Orchestrator direkt; SDD-Skill nicht |

### IC-681-2 — Content-Vertrag „Liveness Verification" (I-N7-unabhängig)

Die Zieldatei/-sektion enthält exakt:

```markdown
## Liveness Verification

Trigger: dispatched worker status running for >= T minutes AND no new report/tool-round
notification for >= 60 minutes.

1. Commit/file activity (read-only): `git status --porcelain`, `git log --name-only -1 --format=%H`,
   `ls -t <source dirs>`. No working-tree change AND no new commit AND no file mtime change for
   >= 2 h -> step 2. (Uncommitted work is covered by `git status`; mtimes cover only the listed dirs.)
2. Expected long-running processes: e.g. `docker ps`, `docker ps -a --filter=status=exited`,
   test/build process list. Expected containers absent and none exited within the last 30 min
   -> step 3. If the task type has no expected process, this step is NEUTRAL (neither positive
   nor negative) and the decision rests on steps 1 and 3.
3. One check-in: `SendMessage` "@agent Still here?" with 60 s timeout, one retry only.
   No reply AND no subsequent tool activity -> stall confirmed.

Recovery: `TaskStop` the worker, dispatch fresh, hand over uncommitted changes as
UNVERIFIED context (fresh agent must re-verify/re-test before commit), update plan state
with a recovery note.
Keep waiting: recent file timestamps OR active expected processes OR successful check-in
reply -> continue with confidence.
Examples: backend verification (test/build container), frontend E2E (browser/driver
process), bulk refactoring (file mtimes). Related: shell-crash recovery,
long-running-task-coordination.
```

- `T` ist ein Symbol: bei I-N7 „fest" wird es durch `90` ersetzt, bei „konfigurierbar" durch eine konkrete Config-Referenz (z. B. `orchestrator.liveness.threshold-minutes`, Default 90) — nie ein unaufgelöstes Symbol im gerenderten Text.
- `60 s` Timeout und `one retry only` sind fix (Issue-Vorgabe), nicht Teil von I-N7.
- **Schwellen-Begründung:** T = 90 min ist der Issue-Vorschlag, belegt durch den beobachteten 3-h-Stall; 60 min Notification-Stille = T − 30 min (eine Tool-Round-Kadenz); 2 h Datei-Stille bleibt konstanter Default, weil legitime Test-/Build-Läufe 1–2 h ohne Source-Edit dauern können. Bei I-N7 „konfigurierbar" wird nur T konfiguriert; die anderen zwei Werte bleiben dokumentierte Konstanten.

### IC-681-3 — Probe-Fähigkeiten und Fallbacks (Provider-Realität)

Der Orchestrator hat je Provider unterschiedliche Tools (`{{WORKER_CONTROL_TOOLS}}`, `orchestrator.md:241`). Der Vertrag:

| Schritt | Braucht | Wenn nicht vorhanden |
|---|---|---|
| 1 Datei-Aktivität | `Bash` (git/ls) | read-only Probe an eine Rolle mit Bash dispatchen (`explorer`/`git`), nur lesend |
| 2 Prozesse | `Bash`/`docker` | an `docker`-Rolle dispatchen |
| 3 Check-in | `SendMessage` (Worker-Control) | einmaliger Status-Report an `main_chat`; kein stilles Weiterwarten |

Kein Schritt darf einen Schreibzugriff ausführen. Ein nicht durchführbarer Schritt ist `UNKNOWN` (nicht `alive`), und `TaskStop` ist ohne Worker-Control-Tool ohnehin nicht möglich → Eskalation an `main_chat`.

**Probe-Dispatch hat selbst einen Timeout:** Die Liveness-Probe belegt einen parallelen Subagenten-Slot; sie wird deshalb allein (nicht parallel zu anderen Workern) gestartet, hat einen eigenen Timeout (Vorschlag 10 min) und wird bei Überschreitung abgebrochen und an `main_chat` eskaliert (`UNKNOWN`).

### IC-681-4 — Unverified-Prior-Work-Handoff (Recovery-Format)

Der frische Worker bekommt im Prompt genau diesen Block (kein Voll-Diff, keine Vertrauenszusicherung):

```text
UNVERIFIED_PRIOR_WORK:
  source_worker: <session id / name>
  files: <repo-relative paths>
  must: re-run <test command> before committing; do not trust the prior edits
```

- Fehlerpfad: fehlt `must`, ist der Handoff ungültig und wird nicht dispatcht.
- Abgrenzung: der bestehende Worker-Report-Vertrag (`tests/test_orchestrator_worker_report_contract.py`) bleibt unverändert; dieser Block ist Input, kein Report.

## Datenfluss

```
Dispatch (worker läuft) ── Zeit/Notifications ──► Trigger (T min, 60 min still)
   → Schritt 1 read-only Datei-Aktivität (Bash-Rolle oder Orchestrator-Bash)
   → Schritt 2 erwartete Prozesse/Container
   → Schritt 3 EIN Check-in (60 s, one retry)
   → 2 negative Signale + Check-in ohne Antwort/Aktivität
       → TaskStop (nur mit Worker-Control) → frischer Dispatch
       → UNVERIFIED_PRIOR_WORK-Block → Plan-State-Recovery-Notiz
   → sonst: weiter warten, Evidenz notieren
   → nicht durchführbar: UNKNOWN → main_chat
```

## Acceptance Criteria (nummeriert, testbar)

- **AC-681.1** Given die Sektion `## I-N7-Entscheidung`, When der Entscheidungs-Test läuft, Then existieren `I-N7-Status`, `I-N7-Ablageort` und `I-N7-Schwellwert`, jeder Wert ist `OFFEN` oder ein gültiger Wert aus IC-681-1 (nie leer, nie ungültig); eine Wahl wird nicht erzwungen.
- **AC-681.2** Given die nach I-N7 gewählte Zieldatei, When der Content-Test läuft, Then existiert die Überschrift `## Liveness Verification` als exakter Match.
- **AC-681.3** Given derselbe Inhalt, Then nennt die Trigger-Regel beide Bedingungen (`status: running`) und (`no new notification`), mit `T` als Symbol bzw. `90` bei I-N7 „fest" und `60` Minuten als Still-Schwelle.
- **AC-681.4** Given derselbe Inhalt, Then sind die drei Schritte numbered `1`-`3`, enthalten `git status --porcelain`, `git log --name-only -1 --format=%H`, `ls -t`, `docker ps`, `docker ps -a --filter=status=exited`, `60 s` und `one retry only`.
- **AC-681.5** Given derselbe Inhalt, Then enthält der Recovery-Absatz die Tokens `TaskStop`, `dispatch fresh`, `UNVERIFIED`, `re-verify` und `plan state`.
- **AC-681.6** Given derselbe Inhalt, Then existiert ein expliziter „keep waiting"-Zweig, der die drei Aktivitätssignale (frische Timestamps, aktive Prozesse, Check-in-Antwort) nennt.
- **AC-681.7** Given derselbe Inhalt, Then nennt er alle drei Task-Typen (Backend-Verifikation, Frontend-E2E, Bulk-Refactoring) und beide verwandten Skills namentlich (Shell-Crash-Recovery, Long-Running-Task-Coordination).
- **AC-681.8** Given derselbe Inhalt, Then referenziert er die #1176-Warte-/Handback-Guidance, statt Turn-End-Regeln erneut zu formulieren (kein zweites „never end your turn with one pending").
- **AC-681.9** Given I-N7 = „Cross-Skill-Referenz", When `git diff --name-only` geprüft wird, Then ist `agents/1-generic/orchestrator.md` unverändert und keine Golden-Fixture geändert; Given I-N7 = „orchestrator.md", Then sind die Rebaseline-Artefakte im PR enthalten und `python3 scripts/sync.py --check` ist grün.
- **AC-681.10** Given der Branch, When `python3 scripts/sync.py --validate` läuft, Then grün und kein unaufgelöster Platzhalter im gerenderten Kontext. Given I-N7 = „Cross-Skill-Referenz", Then ist die Rule ein Lazy-Skill (nicht in den Kontext eingebettet) und `T` steht als Config-Referenz bzw. `90` im Rule-Text. Given I-N7 = „orchestrator.md", Then ist `T` im eingebetteten Kontext als konkrete Config-Referenz oder Zahl gerendert (kein Symbol), und `python3 scripts/sync.py --check` ist nach Rebaseline grün.
- **AC-681.11** Given der Branch, When `python -m pytest -q tests/test_liveness_guidance_681.py` läuft, Then grün (Decision-Gate + Content-Kriterien).
- **AC-681.12** Given der Abschlussbericht (PR-Body, Abschnitt `External-skill follow-up`), Then nennt er, dass „subagent-driven-development aktualisiert" in diesem Repo **nicht erfüllbar** ist, mit Verweis auf eine Folgearbeit/Issue-Verknüpfung; #681 wird dadurch nicht stillschweigend als vollständig geschlossen.

## Offene Fragen + Risiken

**Offene Fragen (mit Default; I-N7 bleibt User-Entscheidung):**

- **Q1 (I-N7 Ablageort):** **Default-Empfehlung:** gemeinsame Cross-Skill-Referenz als neue Lazy-Rule `rules/1-generic/worker-liveness.md`. Begründung: erreichbar für alle Framework-Nutzer, kein geteiltes `orchestrator.md`, keine Golden-Rebaseline; der externe Skill kann verlinken. Alternativen siehe IC-681-1.
- **Q2 (I-N7 Schwellwert):** **Default-Empfehlung:** fest `90` min für v1, weil kein Runtime-Code den Wert liest; „konfigurierbar" bräuchte einen echten Konsumenten (Config-Key + Schema), sonst entsteht tote Oberfläche. Wenn konfigurierbar gewünscht: eine Quelle (`orchestrator.liveness.threshold-minutes`), Schema-Eintrag, Default 90.
- **Q3 (Ziel-Skill):** Wie wird der externe Skill erreicht? **Default:** in dieser Spec nur dokumentieren; Follow-up beim Harness-Plugin-Ökosystem.
- **Q4 (Check-in-Mechanik):** `SendMessage` ist providerabhängig; ohne Tool gilt Eskalation (IC-681-3). **Default:** Eskalation an `main_chat`, kein stilles Warten.
- **Q5 (`HANDOFF_STATE`/`PENDING_REPORTS`):** nicht in diesem Checkout vorhanden. **Default:** beim Umsetzungs-PR gegen den dann aktuellen `main` erneut prüfen und additiv integrieren; keine eigenen State-Namen erfinden.
- **Q6 (Recovery-Autorisierung):** `TaskStop` ist ein Mutationseingriff. **Default:** Guard „2 negative Signale + fehlgeschlagener Check-in"; ohne Worker-Control-Tool entscheidet `main_chat`.

**Risiken:**

- **R1 Falsch-positiver Stall:** Warten wird abgebrochen, obwohl der Worker arbeitet (z. B. lange Testläufe ohne Dateiänderung). Mitigation: zwei unabhängige Signale + Check-in; Container/Prozess-Signal vor Stop; „keep waiting"-Zweig.
- **R2 Vertrauen in unverifizierte Arbeit:** der frische Worker übernimmt fehlerhafte Änderungen. Mitigation: IC-681-4 erzwingt Re-Verifikation, `must`-Feld ist Pflicht.
- **R3 Doppelarbeit mit #1176:** zwei Regelwerke zum Warten. Mitigation: AC-681.8, #1176 nur referenzieren.
- **R4 Provider ohne Probe-Tools:** Liveness ist nicht durchführbar. Mitigation: `UNKNOWN` + Eskalation (IC-681-3), kein Fail-Open als „alive".
- **R5 Scope-Explosion durch Template-Rebaseline:** wenn I-N7 `orchestrator.md` wählt. Mitigation: Empfehlung Q1; AC-681.9 trennt die Fälle.
- **R6 Externe Skill-Änderung bleibt offen:** #681 kann nicht vollständig geschlossen werden. Mitigation: AC-681.12 dokumentiert es sichtbar.

## I-N7-Entscheidung

```
I-N7-Status: APPROVED
I-N7-Ablageort: gemeinsame Cross-Skill-Referenz
I-N7-Schwellwert: task-relative (small 10/15, medium 20/30, long 60/90 upper bound; #1772)
```

> User-Entscheidung (2026-12-09): eigene Lazy-Rule
> `rules/1-generic/worker-liveness.md`; Schwelle fix `90` min für v1
> (konfigurierbar erst mit einem echten Konsumenten). Der externe Skill
> `subagent-driven-development` ist nicht Teil dieses Repos und bleibt
> Folgearbeit (AC-681.12).

## Trace-Anker: spec-id: SPEC-worker-liveness-681
