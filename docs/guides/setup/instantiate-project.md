# Howto: Neues Projekt mit agent-meta einrichten

---

## Konzept

Agenten werden von `sync.py` **generiert** — nie manuell kopiert oder bearbeitet.
Den Projektkontext liefert die `CLAUDE.md` des Projekts.
Projektspezifische Erweiterungen leben in `.claude/3-project/`.

### CLAUDE.md Hierarchie

Claude Code lädt Kontext-Dateien in dieser Reihenfolge (alle werden zusammengeführt):

```
~/.claude/CLAUDE.md          ← global, alle Projekte (~50 Zeilen max)
<projekt>/CLAUDE.md          ← projektspezifisch — von agent-meta verwaltet
<ordner>/CLAUDE.md           ← optional in Unterordnern (z.B. src/backend/CLAUDE.md)
```

| Ebene | Inhalt | Wer pflegt es |
|-------|--------|---------------|
| Global (`~/.claude/CLAUDE.md`) | Persönliche Präferenzen, eigene Verbote, persönliche Kommunikationsstil | Du — manuell, einmalig |
| Projekt (`CLAUDE.md`) | Tech-Stack, Commands, Architektur, DoD, Agenten-Hints | agent-meta (managed block) + Du (manuell) |
| Ordner (`<ordner>/CLAUDE.md`) | Subsystem-spezifische Regeln (z.B. nur für `src/backend/`) | Du — manuell, bei Bedarf |

**Empfehlung für die globale CLAUDE.md:** Persönliche Präferenzen die für *alle* Projekte gelten —
kein projektspezifisches Wissen. Maximal ~50 Zeilen.

**Ordner-level CLAUDE.md:** Sinnvoll wenn ein Unterordner eigene Konventionen hat die im
Hauptkontext zu viel Platz wäre. Wird von agent-meta nicht berührt.

### .claude/rules/ — modulare Regeln

```
.claude/rules/
  branch-guard.md       ← von agent-meta generiert (sync.py)
  commit-conventions.md ← von agent-meta generiert
  language.md           ← von agent-meta generiert (mit substituierten Variablen)
  dod-criteria.md       ← von agent-meta generiert
  meine-regel.md        ← projekt-eigen (nie von sync.py berührt)
```

Regeln in `.claude/rules/` werden von Claude Code **automatisch** in jeden Agenten-Kontext
und den Hauptchat geladen — kein `Read`-Tool nötig. agent-meta-verwaltete Rules werden bei
jedem Sync aktualisiert; projekt-eigene Rules werden nie überschrieben.

Projekt-eigene Rule anlegen:
```bash
py .agent-meta/scripts/sync.py --create-rule meine-regel
```

### .claude/commands/ — Slash Commands

```
.claude/commands/
  analyze-logs.md  → /project:analyze-logs    ← von agent-meta generiert
  feedback.md      → /project:feedback        ← von agent-meta generiert
  commit.md        → /project:commit          ← von agent-meta generiert
  deploy.md        → /project:deploy          ← projekt-eigen (manuell)
```

Slash Commands laufen im **Haupt-Kontext** (kein isoliertes Context Window wie Agenten).
Geeignet für schnelle, wiederkehrende Einzel-Aktionen.

agent-meta verwaltet einen Teil der Commands automatisch (generisch und plattformspezifisch,
analog zu Agenten). Projekt-eigene Commands liegen in `.claude/commands/` und werden nie überschrieben (außer bei Namenskollision mit einem agent-meta-Command: dann als `.user-backup-<ts>` gesichert und überschrieben; dasselbe gilt für eigene Agenten in `.claude/agents/`).

> Vollständige Dokumentation: [howto/features/commands.md](../features/commands.md) — Layer-System, Frontmatter-Felder, `$ARGUMENTS`, `--create-command`, Stale-Tracking.

| `.claude/agents/` | `.claude/commands/` |
|-------------------|---------------------|
| Vollständige Persona, isolierter Kontext | Schneller Einzel-Workflow im Hauptchat |
| Für komplexe, mehrstufige Aufgaben | Für wiederkehrende Einzel-Aktionen |
| Von agent-meta generiert (1-generic / 2-platform) | Von agent-meta generiert + projekt-eigen |

Framework-Commands (immer verfügbar nach Sync): `/analyze-logs`, `/feedback`, `/commit`, `/merge`, `/doc-now`, `/diagnose`, `/upgrade-meta` u.a.

---

## Ersteinrichtung

> **Tipp — Setup-Wizard:** Statt manueller Config-Erstellung:
> ```bash
> py .agent-meta/scripts/sync.py --setup
> ```
> Der Wizard führt Schritt für Schritt durch alle Pflichtfelder,
> generiert `.meta-config/project.yaml` und startet danach automatisch `--init`.
>
> Alternativ: [howto/setup/first-steps.md](first-steps.md) für AI-assistierte Einrichtung.

### Schritt 1: agent-meta als Submodul einbinden

```bash
git submodule add https://github.com/Popoboxxo/agent-meta .agent-meta
```

```bash
cd .agent-meta && git checkout v2.0.0-beta.21
```

```bash
cd ..
```

```bash
git submodule update --init --recursive
```

### Schritt 2: Config anlegen und befüllen

```bash
mkdir -p .meta-config
cp .agent-meta/templates/configs/project.yaml.example .meta-config/project.yaml
```

Pflichtfelder (YAML; vollständige Vorlage:
`.agent-meta/templates/configs/project.yaml.example`):

```yaml
agent-meta-version: "2.0.0-beta.21"
ai-providers: [Claude]
platforms: [sharkord]
# roles: optionale Whitelist; ohne den Key werden alle Rollen generiert
project:
  name: "sharkord-mein-plugin"
  prefix: "mpl"
  short: "mein-plugin"
variables: {}
```

Fehlende Variablen → Warning in `sync.log`, Platzhalter bleibt sichtbar.

### Schritt 3: CLAUDE.md + Agenten generieren

```bash
py .agent-meta/scripts/sync.py --config .meta-config/project.yaml
```

Das Script erzeugt beim ersten Aufruf (bei aktivem `"Claude"` in `ai-providers`):
- `CLAUDE.md` — aus Template, wenn noch nicht vorhanden
- `CLAUDE.local.md` — persönliche Präferenzen-Template (gitignored, einmalig; von Claude Code geladen)
- `.claude/settings.json` — Team-Permissions Skeleton (einmalig, Hooks werden bei jedem sync gemergt)
- `.claude/settings.local.json` — persönliches Skeleton (gitignored, einmalig)
- `.gitignore` — fehlende Einträge werden ergänzt (bei jedem Sync)
- `.claude/agents/*.md` — alle Agenten, generisch benannt
- `.claude/rules/*.md` — Projekt-globale Regeln aus agent-meta (bei jedem Sync aktualisiert)
- `.claude/hooks/*.sh` — Hook-Scripts aus agent-meta (bei jedem Sync aktualisiert)
- `CLAUDE.md` managed block — wird bei jedem sync automatisch aktualisiert
- `sync.log` mit Zusammenfassung und Warnungen

Zusätzlich bei weiteren Providern (ohne `--init` nötig — beim ersten normalen sync):
- `.gemini/GEMINI.md` + `.gemini/agents/*.md` — bei aktivem `"Gemini"` Provider
- `.continue/rules/project-context.md` + `.continue/agents/*.md` + `.continue/config.yaml` — bei aktivem `"Continue"` Provider

> **managed block in CLAUDE.md:** Der Abschnitt zwischen `<!-- agent-meta:managed-begin -->` und
> `<!-- agent-meta:managed-end -->` enthält die Agenten-Tabelle und wird bei **jedem normalen sync**
> automatisch aktualisiert (nur wenn `"Claude"` in `ai-providers`). Alles außerhalb ist handgeschrieben und wird nie überschrieben.

### Schritt 4: sync.log prüfen

```bash
cat sync.log
```

Jede `[WARN]` nennt ihre Aktion (fehlende Variablen, übersprungene Pipelines, Hinweise).
Die erwartete Basis einer minimalen Config steht in
[sync-concept.md — Warnungen bei minimaler Config](../features/sync-concept.md#warnungen-bei-minimaler-config).
Fehlende Variablen in `.meta-config/project.yaml` ergänzen, dann erneut syncen:

```bash
py .agent-meta/scripts/sync.py --config .meta-config/project.yaml
```

### Schritt 5: Committen

```bash
git add CLAUDE.md .claude/settings.json .claude/agents/ .gitignore .meta-config/project.yaml .gitmodules .agent-meta
git commit -m "chore: initialize agent-meta agents"
```

> `CLAUDE.local.md` und `.claude/settings.local.json` sind gitignored — nie committen.
> Jeder Entwickler im Team erhält `CLAUDE.local.md` beim ersten `sync` automatisch (eine ältere
> `CLAUDE.personal.md` wurde nie geladen — in `CLAUDE.local.md` umbenennen).

---

## Generierte Agent-Dateien

Alle Agenten heißen **generisch** — kein Projekt-Prefix. Die Tabelle wird aus den Templates generiert
(`python3 scripts/gen_role_catalog.py`):

<!-- BEGIN GENERATED AGENT TABLE -->
| Agent-Datei | Quelle | Beschreibung |
|-------------|--------|--------------|
| `.claude/agents/accessibility-specialist.md` | `agents/1-generic/accessibility-specialist.md` | WCAG 2.1/2.2 Compliance-Audit, ARIA-Checks, Keyboard-Navigation, Screenreader... |
| `.claude/agents/agent-meta-manager.md` | `agents/1-generic/agent-meta-manager.md` | agent-meta verwalten: Upgrade, Sync, Feedback, projektspezifische Agenten anl... |
| `.claude/agents/agent-meta-scout.md` | `agents/1-generic/agent-meta-scout.md` | Claude-Ökosystem scouten: neue Skills, Rollen, Rules und Patterns entdecken |
| `.claude/agents/ai-governance-engineer.md` | `agents/1-generic/ai-governance-engineer.md` | Modellrisiko-Governance (Risikoklassifikation, Model Card, Bias, EU AI Act/NIST RMF, De... |
| `.claude/agents/ai-observability-engineer.md` | `agents/1-generic/ai-observability-engineer.md` | Agenten-spezifische SLIs (Task Success, Reasoning Quality, Approval Rate, Kosten/Drift) |
| `.claude/agents/ai-security-guardian.md` | `agents/1-generic/ai-security-guardian.md` | KI-spezifische Sicherheitsrisiken: halluzinierte Deps, fabrizierte IAM, unsichere Defaults |
| `.claude/agents/api-specialist.md` | `agents/1-generic/api-specialist.md` | OpenAPI/Contract-First API Design, Schnittstellen-Spezifikationen. |
| `.claude/agents/app-lifecycle-governor.md` | `agents/1-generic/app-lifecycle-governor.md` | App-Lifecycle-Governance: Ownership, SLA, Data-Classification, Deprecation |
| `.claude/agents/backend-reviewer.md` | `agents/1-generic/backend-reviewer.md` | Backend-Domain-Review: API-Contracts, Silent Failures, Concurrency, Middleware-Ketten. |
| `.claude/agents/bug-feature-analyzer.md` | `agents/1-generic/bug-feature-analyzer.md` | Issue-Triage: Eingehende Bug-Meldungen und Feature-Requests analysieren und k... |
| `.claude/agents/chaos-engineer.md` | `agents/1-generic/chaos-engineer.md` | Failure injection with hypothesis, steady-state and kill switch — never production by d... |
| `.claude/agents/claude-expert.md` | `agents/2-platform/agent-meta-claude-expert.md` | Absoluter Analyse-Experte für die Plattform Claude Code: Funktionsweise, Konf... |
| `.claude/agents/code-reviewer.md` | `agents/1-generic/code-reviewer.md` | Clean Code Gatekeeper: Blast-Radius-Analyse, SOLID/DRY Prüfung, Code-Qualität... |
| `.claude/agents/concept-architect.md` | `agents/1-generic/concept-architect.md` | Systemdesign für komplexe Änderungen: Komponenten, Schnittstellen, Trade-offs |
| `.claude/agents/concept-reviewer.md` | `agents/1-generic/concept-reviewer.md` | Konzept-Critic: reviewt Design-Docs und Konzepte auf Vollständigkeit, Logik, ... |
| `.claude/agents/concept-specifier.md` | `agents/1-generic/concept-specifier.md` | Technische Spezifikationen aus Anforderungen und Codebase-Kontext — implementiert nicht |
| `.claude/agents/context-engineer.md` | `agents/1-generic/context-engineer.md` | Context budget: instruction hierarchy, compaction, what enters the window and what does... |
| `.claude/agents/continue-expert.md` | `agents/2-platform/agent-meta-continue-expert.md` | Absoluter Analyse-Experte für die Plattform Continue: Funktionsweise, Konfigu... |
| `.claude/agents/control-framework-assessor.md` | `agents/1-generic/control-framework-assessor.md` | Assesses governance, risk and control processes against a named framework (COSO... |
| `.claude/agents/copilot-expert.md` | `agents/2-platform/agent-meta-copilot-expert.md` | Absoluter Analyse-Experte für die Plattform GitHub Copilot: Funktionsweise, K... |
| `.claude/agents/copyeditor.md` | `agents/1-generic/copyeditor.md` | Lektorat: Stil, Satzbau, Wortwiederholungen, roter Faden, inhaltliche Konsistenz. |
| `.claude/agents/data-engineer.md` | `agents/1-generic/data-engineer.md` | ETL/ELT-Pipelines, Schema-Migration (Datenebene), Data-Quality-Checks, Lineag... |
| `.claude/agents/database-engineer.md` | `agents/1-generic/database-engineer.md` | Relationales Schema-Design, Datenbank-Migrationen, Query-Optimierung und Inde... |
| `.claude/agents/database-reviewer.md` | `agents/1-generic/database-reviewer.md` | Datenbank-Domain-Review: Migration-Safety, N+1, Injection-Vektoren, Indexing, Transakti... |
| `.claude/agents/dependency-auditor.md` | `agents/1-generic/dependency-auditor.md` | Supply-Chain-Hygiene: SBOM-Analyse, Lizenz-Kompatibilität, Version-Drift und ... |
| `.claude/agents/design-system-architect.md` | `agents/1-generic/design-system-architect.md` | Design-System-Schema → echte Token-Artefakte, Farbharmonie, Variant-Contracts. |
| `.claude/agents/developer.md` | `agents/1-generic/developer.md` | Feature-Implementierung und Bugfixes |
| `.claude/agents/devops-engineer.md` | `agents/1-generic/devops-engineer.md` | CI/CD, Infrastructure as Code, Kubernetes, Observability. |
| `.claude/agents/docker.md` | `agents/1-generic/docker.md` | Dev-Stack verwalten, Test-Stack starten, Binary-Management, Dockerfiles erste... |
| `.claude/agents/documenter.md` | `agents/1-generic/documenter.md` | CODEBASE_OVERVIEW, ARCHITECTURE, README, Erkenntnisse pflegen |
| `.claude/agents/e2e-tester.md` | `agents/1-generic/e2e-tester.md` | E2E-Tests, visuelle Regression und Accessibility-Audits via Playwright |
| `.claude/agents/effort-estimator.md` | `agents/1-generic/effort-estimator.md` | Schätzt Aufwände für Entwicklungsaufgaben basierend auf Task-Typ und LLM-Kali... |
| `.claude/agents/explorer.md` | `agents/1-generic/explorer.md` | Codebase-Recherche, Dependency- und Impact-Mapping, Datei- und Symbol-Suche (read-o... |
| `.claude/agents/export-manager.md` | `agents/1-generic/export-manager.md` | Target-agnostischer Output-Router: Markdown, Confluence, Jira-Xray, Notion. |
| `.claude/agents/feedback.md` | `agents/1-generic/feedback.md` | Projekt-Feedback standardisieren: Bugs, Features, Verbesserungen als GitHub I... |
| `.claude/agents/fraud-risk-assessor.md` | `agents/1-generic/fraud-risk-assessor.md` | Assesses occupational fraud risk and appraises the anti-fraud program across det... |
| `.claude/agents/frontend-component-engineer.md` | `agents/1-generic/frontend-component-engineer.md` | Screen-Spec + Token-Contract → produktionsreife UI-Komponenten. |
| `.claude/agents/frontend-reviewer.md` | `agents/1-generic/frontend-reviewer.md` | Frontend-Domain-Review: Komponenten, State, SSR/Hydration, Browser-APIs, Render-Perform... |
| `.claude/agents/gemini-expert.md` | `agents/2-platform/agent-meta-gemini-expert.md` | Absoluter Analyse-Experte für die Plattform Gemini (Antigravity): Funktionswe... |
| `.claude/agents/git.md` | `agents/1-generic/git.md` | Commits, Branches, Tags, Push/Pull und alle Git-Operationen |
| `.claude/agents/ideation.md` | `agents/1-generic/ideation.md` | Neue Ideen explorieren, Vision schärfen, Übergabe an requirements |
| `.claude/agents/incident-responder.md` | `agents/1-generic/incident-responder.md` | Live-Incident-Koordination: korreliert Logs und Metriken, führt Runbook-Schri... |
| `.claude/agents/intern-developer.md` | `agents/1-generic/intern-developer.md` | [EASTER EGG / GAG] Der übereifrige Praktikant |
| `.claude/agents/junior-developer.md` | `agents/1-generic/junior-developer.md` | Triviale Code-Änderungen (≤2 Dateien, kein Architektur-Impact) |
| `.claude/agents/knowledge-curator.md` | `agents/1-generic/knowledge-curator.md` | Strategische Knowledge-Engine-Steuerung: Schema-Evolution, Wiki-Strukturierun... |
| `.claude/agents/knowledge-gardener.md` | `agents/1-generic/knowledge-gardener.md` | Kleinteilige Wiki-Pflege: Links reparieren, Tags harmonisieren, Frontmatter e... |
| `.claude/agents/knowledge-indexer.md` | `agents/1-generic/knowledge-indexer.md` | Pflegt index.md (Content-Katalog, OKF §6) und log.md (Chronologisches Event-L... |
| `.claude/agents/knowledge-ingestor.md` | `agents/1-generic/knowledge-ingestor.md` | Sources einlesen, Key Information extrahieren, Wiki-Seiten erstellen/ aktuali... |
| `.claude/agents/knowledge-linter.md` | `agents/1-generic/knowledge-linter.md` | Wiki-Gesundheitscheck: Widersprüche, Orphans, veraltete Claims, kaputte Links... |
| `.claude/agents/knowledge-migrator.md` | `agents/1-generic/knowledge-migrator.md` | Vorhandene Projektinhalte aufräumen und OKF-konform ins Knowledge Wiki migrieren |
| `.claude/agents/knowledge-querier.md` | `agents/1-generic/knowledge-querier.md` | Fragen gegen das Knowledge Wiki beantworten |
| `.claude/agents/llm-evaluator.md` | `agents/1-generic/llm-evaluator.md` | Misst Modell-/Agenten-Output gegen Golden Dataset (Rubriken, LLM-as-judge, Regressions-... |
| `.claude/agents/log-analyzer.md` | `agents/1-generic/log-analyzer.md` | System- und Applikations-Logs analysieren: Frequency-Clustering, Severity-Kla... |
| `.claude/agents/mammouth-expert.md` | `agents/1-generic/mammouth-expert.md` | Absoluter Analyse-Experte für die Plattform Mammouth Code: Funktionsweise, Ko... |
| `.claude/agents/memory-architect.md` | `agents/1-generic/memory-architect.md` | Agent memory architecture: consolidation, retrieval quality, forgetting, write/read sep... |
| `.claude/agents/meta-doctor.md` | `agents/1-generic/meta-doctor.md` | Diagnoses the agent-meta installation (reports only to the tmp-sink) |
| `.claude/agents/meta-feedback.md` | `agents/1-generic/meta-feedback.md` | Verbesserungsvorschläge für agent-meta als GitHub Issues einreichen |
| `.claude/agents/meta-optimizer.md` | `agents/1-generic/meta-optimizer.md` | Proposes compact project-config variants (proposal only) |
| `.claude/agents/opencode-expert.md` | `agents/2-platform/agent-meta-opencode-expert.md` | Absoluter Analyse-Experte für die Plattform Opencode: Funktionsweise, Konfigu... |
| `.claude/agents/openscad-developer.md` | `agents/1-generic/openscad-developer.md` | Parametrische 3D-Modelle in OpenSCAD generieren, Render-Inspect-Refine via MC... |
| `.claude/agents/orchestrator.md` | `agents/1-generic/orchestrator.md` | Einstiegspunkt für alle Entwicklungsaufgaben |
| `.claude/agents/performance-optimizer.md` | `agents/1-generic/performance-optimizer.md` | Big-O Bottleneck-Identifikation und datengetriebene Performance-Optimierung. |
| `.claude/agents/planner.md` | `agents/1-generic/planner.md` | Umsetzungsplanung |
| `.claude/agents/plugin-lifecycle-manager.md` | `agents/1-generic/plugin-lifecycle-manager.md` | Plugin lifecycle: status, plan, provision, update, doctor |
| `.claude/agents/principal-developer.md` | `agents/1-generic/principal-developer.md` | Last-Resort-Eskalationsstufe |
| `.claude/agents/privacy-compliance-officer.md` | `agents/1-generic/privacy-compliance-officer.md` | GDPR and AI-Act obligations: legal basis, minimisation, retention, transparency, oversight |
| `.claude/agents/product-manager.md` | `agents/1-generic/product-manager.md` | Strategisches Produkt-Management: Backlog, User-Stories, Sprint-Planung, Prio... |
| `.claude/agents/prompt-engineer.md` | `agents/1-generic/prompt-engineer.md` | Der ultimative Experte für Prompt-Engineering |
| `.claude/agents/prompt-governor.md` | `agents/1-generic/prompt-governor.md` | Prompt-Governance: PromptBOM, Audit-Trail, Provenance, Banned-Patterns |
| `.claude/agents/proofreader.md` | `agents/1-generic/proofreader.md` | Korrektorat: reine Fehlerkorrektur — Rechtschreibung, Grammatik, Zeichensetzung. |
| `.claude/agents/rag-engineer.md` | `agents/1-generic/rag-engineer.md` | RAG/Retrieval-Pipelines (Chunking, Embeddings, hybride Suche, Reranking, Retrieval-Eval) |
| `.claude/agents/red-team-agent.md` | `agents/1-generic/red-team-agent.md` | Adversarial prompt red-teaming against own systems: injection, jailbreak, tool misuse |
| `.claude/agents/refactoring-specialist.md` | `agents/1-generic/refactoring-specialist.md` | Systematische großflächige Code-Transformation mit Sicherheitsnetz: Strangler... |
| `.claude/agents/release.md` | `agents/1-generic/release.md` | Versioning, Changelog, Build-Artifact, GitHub Release erstellen |
| `.claude/agents/reproducible-builds-engineer.md` | `agents/1-generic/reproducible-builds-engineer.md` | Build determinism and provenance: double-build byte compare, SBOM, non-determinism sources |
| `.claude/agents/requirements.md` | `agents/1-generic/requirements.md` | Anforderungen aufnehmen, REQ-IDs vergeben, REQUIREMENTS.md pflegen |
| `.claude/agents/risk-based-audit-planner.md` | `agents/1-generic/risk-based-audit-planner.md` | Risk-based audit scoping: auditable area to objectives, risks, key controls and... |
| `.claude/agents/se-architect.md` | `agents/1-generic/se-architect.md` | Zerlegt Blackboxes in Whiteboxes nach strengen Architekturgesetzen (CQRS, Ort... |
| `.claude/agents/se-component-requirements.md` | `agents/1-generic/se-component-requirements.md` | L3-Component-Requirements pro Leaf-Component (Issue |
| `.claude/agents/se-critic.md` | `agents/1-generic/se-critic.md` | Prüft Architekturentscheidungen iterativ auf Vollständigkeit, Konsistenz und ... |
| `.claude/agents/se-developer.md` | `agents/1-generic/se-developer.md` | Standard SE-Leaf-Implementierung (2-4 Interfaces) mit strikter Interface-Disz... |
| `.claude/agents/se-integration-and-test-manager.md` | `agents/1-generic/se-integration-and-test-manager.md` | V&V-Orchestrator: Bestimmt Integrationsstrategie und koordiniert Test-Ebenen. |
| `.claude/agents/se-interface-mgr.md` | `agents/1-generic/se-interface-mgr.md` | Verwaltet und validiert alle Schnittstellenverträge domänenübergreifend. |
| `.claude/agents/se-junior-developer.md` | `agents/1-generic/se-junior-developer.md` | Triviale SE-Leaf-Implementierung (0-1 Interfaces, kein cross-cutting) |
| `.claude/agents/se-requirements.md` | `agents/1-generic/se-requirements.md` | Nimmt Stakeholder-Bedürfnisse auf und erstellt das formale L1-Blackbox-Requir... |
| `.claude/agents/se-senior-developer.md` | `agents/1-generic/se-senior-developer.md` | Komplexe SE-Leaf-Implementierung (5+ Interfaces, cross-cutting, boundary-leve... |
| `.claude/agents/se-termination.md` | `agents/1-generic/se-termination.md` | Entscheidet deterministisch, ob der L3-Component-Leaf-Node erreicht wurde. |
| `.claude/agents/se-test-engineer.md` | `agents/1-generic/se-test-engineer.md` | Entwickelt MBSE-Testmodelle und entwirft Integrationstests für den rechten V-... |
| `.claude/agents/se-testreviewer.md` | `agents/1-generic/se-testreviewer.md` | Auditiert Teststrategien auf Edge-Cases, Boundary Values, Äquivalenzklassen u... |
| `.claude/agents/se-validator.md` | `agents/1-generic/se-validator.md` | L1 System-Validierung: End-to-End User Journeys gegen Stakeholder-Bedürfnisse. |
| `.claude/agents/se-verifier.md` | `agents/1-generic/se-verifier.md` | Multi-Level Verification (L1-Ln): Prüft integrierte Systeme gegen Architektur... |
| `.claude/agents/secrets-manager.md` | `agents/1-generic/secrets-manager.md` | Secret lifecycle: creation, storage, rotation, revocation, leak handling — references only |
| `.claude/agents/security-auditor.md` | `agents/1-generic/security-auditor.md` | Sicherheits-Audit: OWASP, Secrets, Dependencies, Supply-Chain |
| `.claude/agents/senior-developer.md` | `agents/1-generic/senior-developer.md` | Komplexe Features, Architektur-Entscheidungen, schwierige Bugs, Cross-Cutting... |
| `.claude/agents/sre-engineer.md` | `agents/1-generic/sre-engineer.md` | Proaktive Reliability-Disziplin: SLI/SLO-Definition, Error-Budgets, Capacity-... |
| `.claude/agents/technical-writer.md` | `agents/1-generic/technical-writer.md` | Externe entwickler- und nutzergerichtete Doku: API-Referenzen, Getting-Starte... |
| `.claude/agents/template-auditor.md` | `agents/1-generic/template-auditor.md` | Read-only Audit der Agenten-Definitionen — Findings statt Fixes |
| `.claude/agents/test-executor.md` | `agents/1-generic/test-executor.md` | Bestehende Test-Suiten ausführen — kein Test-Design, kein Code-Schreiben |
| `.claude/agents/tester.md` | `agents/1-generic/tester.md` | TDD, Test-Suite ausführen, Testabdeckung sichern |
| `.claude/agents/ui-reviewer.md` | `agents/1-generic/ui-reviewer.md` | UI-Review: Design-Token-Conformance, Layout-Konsistenz, Interaction-States, i18n-Readin... |
| `.claude/agents/ui-ux-designer.md` | `agents/1-generic/ui-ux-designer.md` | UI-Spezifikationen, Mockups und Design-Systeme erstellen. |
| `.claude/agents/ux-researcher.md` | `agents/1-generic/ux-researcher.md` | User research discipline: past behaviour over opinion, sample and bias stated, findings... |
| `.claude/agents/validator.md` | `agents/1-generic/validator.md` | Code gegen REQs prüfen, DoD-Checkliste, Traceability-Audit |
<!-- END GENERATED AGENT TABLE -->

---

## Multi-Provider

Seit v0.21.0 kann `sync.py` gleichzeitig Agenten-Dateien für mehrere AI-Provider erzeugen.
Konfiguration in `.meta-config/project.yaml`:

```yaml
ai-providers: [Claude, Continue]
```

Quelle der Wahrheit: `config/ai-providers.yaml` (10 Provider).

| Provider | Agents-Verzeichnis | Kontext-Datei |
|----------|--------------------|---------------|
| `Claude` | `.claude/agents/` | `CLAUDE.md` |
| `Gemini` | `.gemini/agents/` | `AGENTS.md` (Surface-Profile `gemini-cli`/`antigravity`) |
| `Opencode` | `.opencode/agents/` | `AGENTS.md` |
| `Continue` | `.continue/agents/` | `.continue/rules/project-context.md` |
| `Copilot` | `.github/agents/` | `.github/copilot-instructions.md` |
| `Mammouth` | `.mammouth/agents/` | `AGENTS.md` |
| `Codex` | `.codex/agents/` | `AGENTS.md` |
| `ZCode` | `.zcode/agents/` | `AGENTS.md` |
| `KimiCode` | `.kimi-code/agents/` | `AGENTS.md` |
| `Hermes` | `.hermes/agents/` (Plugin-Surface: `.hermes/plugins/`) | `AGENTS.md` (opt-in, unverified) |

Das Legacy-Feld `"ai-provider": "Claude"` (String) wird weiterhin unterstützt — kein Breaking Change.

> **Vollständige Dokumentation:** [docs/providers/multi-provider.md](multi-provider.md) — Provider-Details,
> Frontmatter-Unterschiede, Sync-Verhalten, Continue Best Practices, Troubleshooting.

---

## Plattform aktivieren — Beispiel HACS

Projekte, die Home-Assistant-Custom-Components für **HACS** entwickeln, aktivieren
den HACS-Preset mit einem Eintrag in `.meta-config/project.yaml`:

```json
"platforms": ["hacs"]
```

### Was der Sync dann generiert

| Ausgangsdatei (agent-meta) | Output im Projekt |
|----------------------------|-------------------|
| `agents/2-platform/hacs-{developer,code-reviewer,devops-engineer,release,tester}.md` | Wird via `role_from_platform_file` auf die gleichnamige generische Rolle komponiert — `.claude/agents/developer.md`, `code-reviewer.md`, `devops-engineer.md`, `release.md`, `tester.md` bekommen die HACS-Persona-Abschnitte injiziert (Composition `extends` + `patches`; die Meta-Keys stehen danach nicht mehr im Output-Frontmatter). Die Dateinamen bleiben generisch. |
| `rules/2-platform/hacs-integration-development.md` | `.claude/rules/integration-development.md` bzw. als Skill (siehe unten) — **nur** wenn `hacs` in `platforms` steht. Ohne die Plattform wird die Rule nicht eingesammelt. |
| `platform-configs/hacs.defaults.yaml` | Wird eingelesen und als `{{platform.hacs.*}}`-Werte in die HACS-Agents und -Rules substituiert. |

### Skill `integration-development`

Die Rule wird zusätzlich als **Skill** ausgeliefert (Preset-Key `integration-development`
in `rules-presets.yaml` — der Plattform-Präfix `hacs-` wird beim Einsammeln gestrippt):

- **Claude:** lazy geladen als `.claude/skills/integration-development/SKILL.md`
  (generiertes Frontmatter `name`/`description`).
- **Andere Provider** (z.B. Opencode): kein Skill-Channel — die Rule fällt auf den
  normalen Rules-Pfad zurück (Opencode: eingebettet in `AGENTS.md`).

### Release-Naming-Best-Practice

Der HACS-Preset enthält einen verbindlichen Release-Naming-Block: vollständige
Referenz im Skill `integration-development` (Abschnitt „Release-Naming-Best-Practice",
eiserne-Regeln-Stil mit Begründung/Fehlerklasse) plus Always-on-Anker im generierten
`release`-Agenten. Zusammengefasst:

| Thema | Regel |
|---|---|
| Tag-Format | Stable `vMAJOR.MINOR.PATCH`, Beta `vX.Y.Zb<N>` (z.B. `v1.3.0b0`) — der `v`-Prefix gehört **nur** in den Tag |
| `manifest.version` | Bare SemVer ohne `v`, exakt dem Tag-Suffix entsprechend (`v1.2.3` ↔ `"version": "1.2.3"`, `v1.3.0b0` ↔ `"version": "1.3.0b0"`) |
| Pre-Releases | Beta-Releases im GitHub-Release als **pre-release** flaggen — sonst bekommen alle User die Beta via Update-Check (HACS 2.0: `switch.<repo>_pre_release`, default OFF) |
| Immutabilität | Tags/Releases nie verschieben, löschen oder wiederverwenden (HACS cacht Versionen); Promotion beta→stable = neuer Release, nie Tag mutieren |
| Release-Notes | Summary + ✨ New features + 💥 Breaking changes (je mit Migration-Hinweis, Pflicht bei MAJOR) + Full-Changelog-Link; optional `CHANGELOG.md` |
| SemVer-Disziplin | MAJOR = Breaking (`unique_id`-/Entity-Änderungen sind IMMER breaking), MINOR = Feature, PATCH = Fix; `v0.x` nicht ohne Hinweis als „stabil" deklarieren |

Quellen:

- <https://hacs.xyz/docs/publish/start> — „If the repository uses GitHub releases, the tag name from the latest release is used to set the remote version. Just publishing tags is not enough, you need to publish releases."
- <https://hacs.xyz/docs/use/entities/switch> — HACS 2.0 Pre-Release-Mechanik; Beispiel-Tags `v1.0.0`, `v2.0.0b0`
- <https://developers.home-assistant.io/docs/versioning> — HA nutzt PEP-440-Suffixe (`b<N>` für Betas); Versionsvergleich via AwesomeVersion
- <https://semver.org/#is-v123-a-semantic-version> — `v1.2.3` ist keine Semantic Version (`v`-Prefix ist reine Tag-Konvention)
- <https://github.com/hacs/integration/releases> — Vorbild für die Release-Notes-Struktur

### Platform-Defaults und Pflichtwerte

`platform-configs/hacs.defaults.yaml` definiert fünf Keys:

| Key | Default | Bedeutung |
|-----|---------|-----------|
| `custom_components_path` | `custom_components` | Working-Default (funktioniert out of the box) |
| `integration_repo_url` | `""` (Pflicht) | Live-Referenz: das Integrations-Repo des Projekts |
| `reference_repo_url` | `""` (Pflicht) | Live-Referenz: zweites Repo (z.B. home-assistant/core) |
| `project_skills` | `""` (Pflicht) | Komma-separiert: die beiden Projekt-Skills |
| `dev_instance_url` | `""` (Pflicht) | Dev-Home-Assistant-Instanz für Dev-Test und HACS-Update-Test |

**Override anlegen** — `.claude/platform-config.yaml` im Projekt-Root:

```yaml
platform:
  hacs:
    dev_instance_url: "http://homeassistant.local:8123"
    integration_repo_url: "https://github.com/your-org/your-integration"
    reference_repo_url: "https://github.com/home-assistant/core"
    project_skills: "hacs-integration-development,hacs-integration-review"
```

**Warn-Semantik in `sync.log`:**

- Definierter, aber leerer (Pflicht-)Key → der Key wird zum **Leerstring** substituiert
  und `[WARN]` erscheint, bis das Projekt den Wert override't.
- Undefinierter Key (nicht in Defaults, nicht im Override) → der literale
  `{{platform.hacs.*}}`-Platzhalter bleibt im Output stehen (mit Warnung).

Danach `sync.log` prüfen (Schritt 4 oben) und erneut syncen, bis die HACS-Warnungen
verschwunden sind.

---

## Projektspezifische Anpassungen

### Einfache Werte → config.json

Kurze Texte, Kommandos, Listen: in `.meta-config/project.yaml` unter `variables` eintragen.
Sie werden per `{{PLATZHALTER}}` in den generierten Agenten injiziert.

Verfügbare Platzhalter:

| Platzhalter | Agent | Zweck |
|-------------|-------|-------|
| `{{PROJECT_CONTEXT}}` | alle | Projektbeschreibung |
| `{{CODE_CONVENTIONS}}` | developer | Sprachregeln |
| `{{ARCHITECTURE}}` | developer | Verzeichnisstruktur |
| `{{DEV_COMMANDS}}` | developer, orchestrator | Build/Run |
| `{{EXTRA_DONTS}}` | developer | Zusätzliche Verbote |
| `{{REQ_CATEGORIES}}` | requirements | Anforderungs-Kategorien |
| `{{TEST_COMMANDS}}` | tester | Test-Runner |
| `{{BUILD_COMMANDS}}` | release | Build-Schritte |

> **Nicht mehr verwenden:** `CODE_QUALITY_RULES` ist seit Issue #1766 als
> deprecated/unreferenziert markiert (kein Template rendert es; `--validate`
> warnt als `placeholders.unreferenced`). Linting-Regeln gehören in
> `CODE_CONVENTIONS` oder `EXTRA_DONTS`.

### Strukturiertes Projektwissen → Extension

Für SDK-spezifische Patterns, manuelle Workflows, domänenspezifische Regeln:

```bash
# Einzelne Extension anlegen:
py .agent-meta/scripts/sync.py --config .meta-config/project.yaml --create-ext developer

# Alle Extensions auf einmal anlegen:
py .agent-meta/scripts/sync.py --config .meta-config/project.yaml --create-ext all
```

Die Extension-Datei wird in `.claude/3-project/<prefix>-<rolle>-ext.md` erstellt mit:
- **managed block** — auto-generierter Kontext aus config-Variablen (aktualisierbar)
- **Projektbereich** — handgeschrieben, von sync.py nie angefasst

Managed block aktualisieren (z.B. nach config-Änderung):
```bash
py .agent-meta/scripts/sync.py --config .meta-config/project.yaml --update-ext
```

Format — einfaches Markdown, kein Frontmatter nötig:

```markdown
# Developer Extension — Sharkord Plugin SDK

## Plugin-SDK Patterns

- Alle Commands über `ctx.registerCommand()` registrieren
- Mediasoup-Zugriff nur über ctx.mediasoup, nie direkt
- ...

## Projektspezifische Don'ts

- KEIN direkter Zugriff auf window/document (kein Browser-API)
- ...
```

Der generierte Agent liest diese Datei **beim Start automatisch** (Extension-Hook).

### Kompletter Override → `.claude/3-project/<rolle>.md`

Wenn Extension nicht reicht (anderer Workflow, andere Struktur):
Datei direkt im Projekt anlegen — wird von sync.py nie berührt.

Auch Overrides unterstützen das **Composition-System** (`extends: + patches:`) —
statt einer Vollkopie können gezielt einzelne Sections ersetzt oder ergänzt werden:

```yaml
# .claude/3-project/myproject-developer.md
---
name: myproject-developer
extends: "1-generic/developer.md"
patches:
  - op: append-after
    anchor: "## Don'ts"
    content: |
      ### Projektspezifische Don'ts
      - Kein direkter DB-Zugriff außerhalb von `src/db/`
---
```

> **Vollständige Anleitung:** [howto/features/agent-composition.md](agent-composition.md) —
> alle Patch-Operationen (`append-after`, `replace`, `delete`, `append`), Anchor-Syntax, Beispiele.

### Externe Skills aktivieren

External Skills sind spezialisierte Agenten aus Drittrepos (z.B. 3D-Druck, CAD).

Skills werden **pro Projekt** aktiviert — in `.meta-config/project.yaml`:

```json
"external-skills": {
  "home-organization": { "enabled": true },
  "opengrid-openscad": { "enabled": true }
}
```

Welche Skills verfügbar (`approved: true`) sind: `cat .agent-meta/external-skills.config.yaml`

> **Vollständige Anleitung:** [howto/features/external-skills.md](external-skills.md) —
> Lifecycle, Troubleshooting, Meta-Maintainer-Workflow, Versionierung.

---

## CLAUDE.md iterativ verbessern

agent-meta ist **kein "einmal einrichten und vergessen"** — CLAUDE.md wird mit jedem
Claude-Fehler besser. Der `agent-meta-manager` begleitet diesen Prozess aktiv.

### Sofort nach einem Claude-Fehler

```
1. Starte den agent-meta-manager
2. Beschreibe den Fehler: "Claude hat X gemacht obwohl er Y hätte tun sollen"
3. Der Manager liest CLAUDE.md, formuliert eine präzise Regel und ergänzt sie
4. Verifizierung: "Was steht in deiner CLAUDE.md über [Thema]?"
```

### Alle 2–3 Wochen: Review-Runde

```bash
# agent-meta-manager starten und sagen:
"Führe eine CLAUDE.md Review-Runde durch"
```

Der Manager führt durch strukturierte Fragen:
- Welche Fehler hat Claude wiederholt?
- Welche Regeln sind veraltet oder redundant?
- Welche häufigen Aufgaben fehlen noch in der Doku?
- Ist die CLAUDE.md noch kompakt genug? (Empfehlung: ≤ 200 Zeilen Soft-Cap, konfigurierbar über `context_file.max_lines` / `context_file.soft_cap_override`)

### Qualitätsprinzip

| Gut | Schlecht |
|-----|---------|
| `KEIN any` | `Vermeide any wenn möglich` |
| `Tests in src/__tests__/` | `Tests sinnvoll ablegen` |
| Kurze Imperativsätze | Ausführliche Erklärungen |

Vollständige Anleitung: `agent-meta-manager` → Abschnitt "CLAUDE.md Review & Verbesserung".

---

## Checkliste: Projekt vollständig eingerichtet?

- [ ] `.agent-meta/` Submodul auf gewünschter Version (`v2.0.0-beta.21` oder neuer)
- [ ] `.meta-config/project.yaml` vollständig befüllt (inkl. `ai-providers`)
- [ ] `sync.log` ohne Warnungen
- [ ] `CLAUDE.md` vorhanden mit managed block
- [ ] `CLAUDE.md` ohne offene `{{...}}` Platzhalter
- [ ] `CLAUDE.local.md` vorhanden (gitignored, persönlich befüllen)
- [ ] `.claude/settings.json` vorhanden und committed
- [ ] `.claude/settings.local.json` vorhanden (gitignored)
- [ ] `.claude/rules/` vorhanden mit `issue-lifecycle.md`
- [ ] `.gitignore` enthält `CLAUDE.local.md`, `.claude/settings.local.json`, `sync.log`
- [ ] Alle für die aktive Rollenliste generierten `.claude/agents/<role>.md` vorhanden (Liste siehe [Generierte Agent-Dateien](#generierte-agent-dateien); generiert)
- [ ] `.claude/agents/meta-doctor.md` vorhanden (optional, nur wenn Rolle `meta-doctor` aktiviert)
- [ ] `.claude/agents/meta-optimizer.md` vorhanden (optional, nur wenn Rolle `meta-optimizer` aktiviert; read-only Proposal-Rolle, name-only; Ablauf über `agent-meta-manager`: `--optimize-config` → Vorschau mit `--apply-config-patch … --dry-run` → `--preview <preview.json>`)
- [ ] `.claude/agents/plugin-lifecycle-manager.md` vorhanden (optional, nur wenn Rolle `plugin-lifecycle-manager` aktiviert; name-only; liest `.meta-config/plugins.resolved.yaml`, führt ausschließlich `scripts/plugin_manager.py` aus)
- [ ] `.claude/commands/analyze-logs.md` vorhanden (nach Sync)
- [ ] `.claude/commands/feedback.md` vorhanden (nach Sync)
- [ ] Bei weiteren Providern in `ai-providers`: jeweiliges Agents-Verzeichnis und Kontext-Datei gemäß Tabelle unter [Multi-Provider](#multi-provider) befüllt
- [ ] `docs/REQUIREMENTS.md` initialisiert
