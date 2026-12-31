# Quality Pipelines

## Konzept

Quality Pipelines sind vordefinierte Multi-Agent-Ketten die wiederkehrende Workflows
standardisieren. Statt jeden Workflow im Orchestrator hart zu codieren, werden sie
zentral in `config/role-defaults.yaml` definiert und provider-optimiert injiziert.

## Stage-Modi

| Modus | Beschreibung | Beispiel |
|-------|-------------|----------|
| `sequential` | Ein Agent nach dem anderen | branch → implement → review |
| `parallel_group` | Mehrere Agenten parallel | verifier + test-manager |
| `fanout` | Gleicher Agent, verschiedene Tasks | 3× developer für Bug A, B, C |
| `loop` | Generator/Critic-Schleife | developer ↔ code-reviewer (max 3x) |
| `conditional` | Bedingte Ausführung | termination: leaf or recurse |

## Verfügbare Pipelines (8)

Quelle: `quality_pipelines` in `config/role-defaults.yaml` (Stages dort maßgeblich).

| Pipeline | Stages | Zweck |
|----------|--------|-------|
| `feature-lifecycle` | branch → requirement → tests → implement (plan-driven) → verify → validate+document (parallel) → commit | Voller Feature-Lifecycle mit optionalem Plan-Input, REQ, TDD, Review, PR |
| `quick-fix` | root-cause → fix → commit | Schneller Bugfix ohne Review |
| `bugfix` | triage → root-cause → fix → review (Loop) → document | Bugfix mit Review-Loop; FANOUT-fähig für unabhängige Bugs |
| `concept-development` | research → concept (Loop, ideation) → handoff (requirements) | Vorfeld-/Designarbeit ohne Code |
| `concept-driven-dev` | explore → classify → specify → review (Loop, max 3) → approve → plan → implement → review-req/review-quality (Loops) → validate | Entwicklung gegen freigegebene Spec; classify/approve/plan an das spec-plan-Gate gebunden |
| `refactor` | analyze (senior-developer) → implement → review (Loop) → commit | Cross-cutting Refactoring |
| `docs-update` | update → commit | Reine Doku-Änderungen |
| `se-cascade` | l0-stakeholder → l1..l3 requirements/architecture (Loops) → l2-interface → termination → l3-component-requirements → implementation → validation (12 Stages) | Systems Engineering, siehe [SE-Kaskade](../se-cascade/se-workflow.md) |

Beispiel `feature-lifecycle` (Stages aus `config/role-defaults.yaml`): Die Stages `requirement`, `tests` und `verify` laufen nur bei den DoD-Flags `req-traceability` bzw. `tests-required`. `validate-and-document` ist eine `parallel_group`. Bei Fehlern greift `on_error: escalate_to_orchestrator`.

```mermaid
flowchart TD
    B["branch (git): Feature-Branch anlegen"]
    RQ["requirement (requirements): REQ-ID, nur bei req-traceability"]
    T1["tests (tester): TDD Red, nur bei tests-required"]
    I["implement (developer): plan-driven, Plan über plan_ref"]
    V["verify (tester): Tests grün, nur bei tests-required"]
    VA["validator: DoD-Check"]
    DO["documenter: CODEBASE_OVERVIEW aktualisieren"]
    C["commit (git): Commit und PR"]
    B --> RQ --> T1 --> I --> V
    V --> VA
    V --> DO
    VA --> C
    DO --> C
```

## Zentrale Konfiguration

### Base-Pipelines: `config/role-defaults.yaml`
```yaml
quality_pipelines:
  feature-lifecycle:
    description: "..."
    stages: [...]
```

### Projekt-Overrides: `.meta-config/project.yaml`
```yaml
quality-pipelines:
  overrides:
    feature-lifecycle:
      stages:
        implement:
          plan-driven:
            fallback_agent: senior-developer
  custom-pipelines:
    my-pipeline:
      stages: [...]
```

## Provider-optimierte Injektion

Jeder Provider bekommt angepasste Notation:

| Provider | Notation | Beispiel |
|----------|----------|----------|
| Opencode | `subagent()` Tool-Calls | `subagent(agent="developer", prompt="...")` |
| Claude | `background` Tool-Calls | `background(agent="developer", prompt="...")` |
| Gemini | `define_subagent` + `invoke_subagent` | `invoke_subagent("developer", "...")` |
| Continue | Sequentieller Text | `1. @developer ...` |

**Opencode-Dispatch-Semantik (#1344):** Der Orchestrator ist die primäre Session-Instanz; Stages werden als Subagenten über das einzige native Primitive `subagent(agent="<named role>")` dispatchet (`agent` ist der Pflicht-Parameter; `description`/`prompt` folgen der üblichen Subagent-Konvention). `task()` und `route_intent` sind auf Opencode keine eingebauten Tools und werden nicht emittiert. Rollennamen stammen aus den Routing-Daten in §3 des Orchestrators. Ist eine benannte Rolle im Runtime nicht verfügbar, eskaliert der Orchestrator fail-closed an `main_chat` — ein stiller Downgrade auf `general` ist untersagt. Die Notation ist datengetrieben in `config/delegation-syntax.yaml` und `config/provider-capabilities.yaml` hinterlegt; andere Provider bleiben unverändert.

## Approval Gates (Abnahme)

Jede Stage kann optional eine explizite Nutzer-Abnahme erzwingen, bevor sie startet:

```yaml
quality_pipelines:
  feature-lifecycle:
    approval_default: false   # Pipeline-weiter Default (optional)
    stages:
    - id: implement
      mode: plan-driven
      requires_approval: true # Override pro Stage (optional)
      ...
```

- **Stage-Ebene** (`requires_approval`) überschreibt **Pipeline-Ebene** (`approval_default`).
- Fehlen beide Felder → `false` (Default, abwärtskompatibel — keine bestehende Pipeline setzt sie).
- Gilt für jeden Stage-Modus, nicht nur `plan-driven` — z.B. auch vor `commit`.
- Rendering: eine `⏸`-Zeile vor dem normalen Stage-Block, provider-unabhängig (rein instruktiv, kein Runtime-Enforcement — wie bei `Execution mode`).

Beispiel für den Planner-Anwendungsfall (Plan muss vor Ausführung abgenommen werden), als Projekt-Override in `.meta-config/project.yaml`:
```yaml
quality-pipelines:
  overrides:
    feature-lifecycle:
      stages:
        implement:
          requires_approval: true
```

## Stage-Detail-Sichtbarkeit: Full-Inline vs. Lean-Reference

Der gerenderte Stage-Detail-Block (`_generate_pipeline_block`) erreicht Agenten auf zwei Wegen, je nach Orchestrator-Modus:

| Modus | Mechanismus | Wo | Token-Kosten |
|---|---|---|---|
| `strict`/`advisory` (dedizierter `orchestrator`-Subagent) | `{{PIPELINE_DETAIL_BLOCKS}}` — alle aktiven Pipelines voll inline | `agents/1-generic/orchestrator.md` | einmalig beim Subagent-Spawn, nicht immer-on |
| `main-chat` (kein Orchestrator-Subagent) | `{{PIPELINE_DETAILS_DIR}}` — ein Zeiger pro Sync, volle Details in separaten Dateien | `rules/1-generic/use-orchestrator.md` (immer geladen) | eine Zeile always-on, volle Details nur per `Read` bei Bedarf |

Für `main-chat` schreibt `sync_pipeline_detail_files()` (`scripts/lib/pipelines.py`) bei jedem Sync eine `<pipeline-name>.md`-Datei pro aktiver Pipeline nach `<PIPELINE_DETAILS_DIR>/` (Default: Geschwisterverzeichnis von `agents_dir`, z.B. `.claude/pipeline-details/`) — inklusive Stale-Cleanup über einen `.agent-meta-managed`-Index (gleiches Muster wie `mcp.py`/`external_tools.py`, siehe `scripts/lib/rule_index.py`). `main_chat` liest die passende Datei erst, wenn eine Pipeline tatsächlich gematcht wurde — die immer geladene `use-orchestrator.md` wächst dadurch nur um einen fixen Hinweis-Satz, unabhängig von der Anzahl der Pipelines.

## Voraussetzung für `plan-driven`-Stages: eigenständiges Plan-Dokument

Eine `plan-driven`-Stage (z.B. `feature-lifecycle` → `implement`) liest die Agent-Zuweisung aus
`payload.plan_ref` — das setzt ein **eigenständiges Plan-Dokument** voraus, kein Kapitel in
`docs/REQUIREMENTS.md` oder einem anderen Anforderungsdokument. Die Konvention (Quelle:
`agents/1-generic/planner.md` §4 „Persist"):

- Knowledge Engine aktiv: `knowledge/wiki/plans/<topic>.md` mit Frontmatter `type: Plan`
- Knowledge Engine inaktiv: `plan-<topic>.md` im Projekt-Root
- Pflicht-Frontmatter für `plan-driven`-Pipelines: `pipeline_stages:` (Mapping Stage-ID → Schrittnummer), z.B.:
  ```yaml
  pipeline_stages:
    implement: 3
  ```

Ohne dieses Dokument gibt es kein gültiges `plan_ref` — die Stage fällt auf `fallback_agent` zurück
(siehe `parse_plan_ref()`/`validate_plan_ref()` in `scripts/lib/pipelines.py`). Eingebettete
Umsetzungspläne (z.B. ein Plan-Kapitel in `REQUIREMENTS.md`) werden von der Pipeline nicht erkannt
und sind für `plan-driven`-Stages wirkungslos (Issue #677).

## SE-Kaskade als Pipeline

Die Systems-Engineering-Kaskade ist als `se-cascade` Pipeline definiert:
- L1 Requirements (Loop mit Critic)
- L2 Architecture (Loop mit Critic)
- Interface Synchronization
- Termination Decision
- Validation (Parallel Group)

## Eigene Pipelines definieren

1. Pipeline in `config/role-defaults.yaml` hinzufügen
2. Oder Projekt-spezifisch in `.meta-config/project.yaml` unter `custom-pipelines`
3. `sync.py` ausführen → Platzhalter werden generiert
4. Wird automatisch über `{{PIPELINE_DETAIL_BLOCKS}}` in `agents/1-generic/orchestrator.md` gerendert
   (aggregiert alle aktiven Pipelines) — für eine einzelne Pipeline gezielt: `{{PIPELINE_<NAME>_BLOCK}}`
