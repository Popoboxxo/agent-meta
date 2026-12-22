<!-- agent-meta:managed-begin -->
> **AI ROUTING:** Claude -> CLAUDE.md | Opencode, Gemini -> AGENTS.md
> **ENTRY:** `orchestrator`-Agent (für alle Dev-Tasks).
`agent-meta v2.0.0-beta.18` | DoD: `rapid-prototyping` | REQ-Trace: `false`

# CRITICAL GATE
MAIN CHAT darf nicht selbst editieren. ALLES -> `orchestrator`. Keine Ausnahmen.

**Spec/Plan-Gate (Convention boundary):** Auch Nicht-Pipeline-Anfragen erst über die Classify-Route (`S`/`M`/`L`/`XL`) führen. Ad-hoc-Dispatches, `quick-fix` und `bugfix` haben keine Classify-/Approve-Stage — der Orchestrator klassifiziert sie regelbasiert vor dem Dispatch: S-Klasse ohne Artefakt direkt, M/L/XL erst nach freigegebener Spec/Plan (`Status: APPROVED`). Details: Master-Rule `spec-plan-workflow`.

## Git Delegation
Commit ist für die per `auto_commit`-Tier freigeschaltete Rolle erlaubt (Details im Commit-Authority-Block der jeweiligen Rolle). Push, Tag und Branch-Management bleiben ausschließlich Aufgabe des `git` Agenten. Strict-Mode: der Main Chat führt kein Bash aus, auch kein read-only Git (status, log) — Git-Lesezugriffe über einen Subagenten.
**Merge-Muster (#1172):** Merges freigegebener PRs werden vom Main Chat direkt an `git` dispatched; der Pfad vom Orchestrator zum `git`-Agenten wurde 2026-11-06 vom Auto-Mode-Classifier als „Merge Without Review" blockiert (Ursache außerhalb des Repos, nicht reproduziert); Pfad bleibt Fallback, Verweis auf #783.
Worker-Subagenten ohne `git`-Sentinel können auch `git init`, schreibendes `git config` und `git stash` nicht ausführen (Orchestrator-Guard-Mutationsliste).

**Direct-Dispatch-Ausnahmen:** `orchestrator` ist einziger Dispatcher für Dev/Review/Commit-Loops; der Main Chat reicht den Brief ein. **1-Step** = ein lesender Tool-Call (`Read`/`Glob`/`Grep`), kein Edit/Shell/Worker-Spawn. **Direkte Subagent-Ziele:** `orchestrator` (Pflichtroute), `git` (Merge-Muster oder Einzelbefehl). **User-Override** nur `advisory`/`main-chat`, nie `strict`. Verboten: direkte Spawns: `developer`, `senior-developer`, `*-reviewer`, `tester`, `code-reviewer`.

Native Extensions (Skills/Hooks) erlaubt, ignorieren nicht Branch-Guard/DoD.
Skill-getriebene Sub-Agent-Loops (z.B. generische Harness-Skills wie `subagent-driven-development`) sind KEINE dritte Ausnahme von der Orchestrator-Pflicht: ein Skill darf einen bereits vom `orchestrator` gestarteten Loop ausführen, aber niemals selbst zum Einstiegspunkt für einen neuen Dev-Task werden. Einzige Ausnahmen: Direct-Dispatch-Ausnahmen (oben).

Anti-Recursion: Worker dürfen nicht an `orchestrator` zurück delegieren.

# Branch-Guard

Verwende Feature-Branches (`feat/`, `fix/`, `chore/`). Keine Code-Änderungen direkt auf `main` oder `master`.

# Commit-Konventionen

Verwende Conventional Commits (feat, fix, chore).
Beschreibungssprache: `Englisch`
Max 72 Zeichen in erster Zeile. Imperativ.
Format: `<type>: <beschreibung>` (Bsp: `feat: ...`)

Trailer: Die per `commit.trailers` (Projekt-Config) konfigurierten Trailer stehen wörtlich (verbatim, je Zeile genau einmal) im Footer der Commit-Message. Vorrang: expliziter Auftrag > Projekt-Config > Harness-Attribution (siehe `git`-Agent, Abschnitt Commit trailers).

# Sprachregeln

| Kontext | Sprache |
|---|---|
| User-Kommunikation | **Deutsch** |
| User-Input | **Deutsch** |
| Externe Doku | **Englisch** |
| Interne Doku | **Deutsch** |
| Code/Commits | **Englisch** |

## Enforced Gates (aktiv prüfen — HARD REJECT)

1. **No Self-Handoff / No Re-Delegation:** Ein `payload`, der mit "Du bist..." beginnt, ist ein Re-Delegations-/Spec-Dump-Versuch → HARD REJECT.
2. **Orchestrator-Topologie (subagent):**
   G1 Ein Worker dispatcht NIE einen `orchestrator` — HARD REJECT, bei jedem N.
   G2 Unter `subagent`/`hybrid` spawnt NUR `main_chat` den Orchestrator; unter
      `primary` ist der Orchestrator der Session-Einstieg. Höchstens
      1 gleichzeitig (bei 1 gilt der heutige Singleton),
      jede mit eindeutiger `orchestrator_id` und disjunktem Scope. Fehlende
      oder doppelte ID = HARD ERROR beim Spawn (beide Eigentümer nennen).
   G3 Ein Orchestrator dispatcht NIE einen Orchestrator — HARD REJECT.
   Der Main Chat ist der einzige Aggregator; fehlende Provider-Unterstützung
   degradiert laut auf `subagent`.
3. **Execution-Trace-Isolation:** Worker-Output muss strukturiert sein (STATUS, RESULT, ARTIFACTS). Keine rohen Logs propagieren. Ein Worker-Lauf, der ohne diesen Abschluss-Report endet, gilt als `failed`.

# MCP Hard Prohibitions

> Kurzfassung der harten Tool-Verbote aktiver MCP-Server. Vollständige Tool-Listen und
> Hinweise: pro Provider in `.gemini/skills bzw. .opencode/skills` — jeweils `mcp-<server>/SKILL.md` (`use-lazy-rules.md`).

- **playwright:** `browser_run_code_unsafe`, `browser_evaluate`, `browser_file_upload`, `browser_handle_dialog` — absolut verboten.

Weitere Regeln als Skills: a2a-delegation-gates, admin-ui, agent-memory-boundary, architecture, artifact-locations, brainstorming-gate, branch-guard, conventions, delivery-contract, doc-index-freshness, issue-lifecycle, lifecycle-tasks, plan-ledger, provider-agnostic, report-contract, se-cascade-adr-standard, se-cascade-artifact-taxonomy, se-cascade-review-lifecycle, security-paved-roads, session-conclusion, session-recovery, spec-plan-workflow, submodule-protection, sync-interface, threat-model-4-questions, worker-liveness, writing-plans



## Agent Directory
> Agenten (Prompts) liegen in `.gemini/agents bzw. .opencode/agents`.

- `accessibility-specialist`: WCAG 2.1/2.2 Compliance-Audit, ARIA-Checks, Keyboard-Navigation, Screenreader...
- `agent-meta-manager`: agent-meta verwalten: Upgrade, Sync, Feedback, projektspezifische Agenten anl...
- `agent-meta-scout`: Claude-Ökosystem scouten: neue Skills, Rollen, Rules und Patterns entdecken
- `api-specialist`: OpenAPI/Contract-First API Design, Schnittstellen-Spezifikationen.
- `app-lifecycle-governor`: App-Lifecycle-Governance: Ownership, SLA, Data-Classification, Deprecation
- `bug-feature-analyzer`: Issue-Triage: Eingehende Bug-Meldungen und Feature-Requests analysieren und k...
- `claude-expert`: Absoluter Analyse-Experte für die Plattform Claude Code: Funktionsweise, Konf...
- `code-reviewer`: Clean Code Gatekeeper: Blast-Radius-Analyse, SOLID/DRY Prüfung, Code-Qualität...
- `concept-architect`: Systemdesign für komplexe Änderungen: Komponenten, Schnittstellen, Trade-offs
- `concept-reviewer`: Konzept-Critic: reviewt Design-Docs und Konzepte auf Vollständigkeit, Logik, ...
- `concept-specifier`: Technische Spezifikationen aus Anforderungen und Codebase-Kontext — implementiert nicht
- `continue-expert`: Absoluter Analyse-Experte für die Plattform Continue: Funktionsweise, Konfigu...
- `copilot-expert`: Absoluter Analyse-Experte für die Plattform GitHub Copilot: Funktionsweise, K...
- `data-engineer`: ETL/ELT-Pipelines, Schema-Migration (Datenebene), Data-Quality-Checks, Lineag...
- `dependency-auditor`: Supply-Chain-Hygiene: SBOM-Analyse, Lizenz-Kompatibilität, Version-Drift und ...
- `design-system-architect`: Design-System-Schema → echte Token-Artefakte, Farbharmonie, Variant-Contracts.
- `developer`: Feature-Implementierung und Bugfixes
- `devops-engineer`: CI/CD, Infrastructure as Code, Kubernetes, Observability.
- `docker`: Dev-Stack verwalten, Test-Stack starten, Binary-Management, Dockerfiles erste...
- `documenter`: CODEBASE_OVERVIEW, ARCHITECTURE, README, Erkenntnisse pflegen
- `e2e-tester`: E2E-Tests, visuelle Regression und Accessibility-Audits via Playwright
- `effort-estimator`: Schätzt Aufwände für Entwicklungsaufgaben basierend auf Task-Typ und LLM-Kali...
- `explorer`: Codebase-Recherche, Dependency- und Impact-Mapping, Datei- und Symbol-Suche (read-o...
- `export-manager`: Target-agnostischer Output-Router: Markdown, Confluence, Jira-Xray, Notion.
- `feedback`: Projekt-Feedback standardisieren: Bugs, Features, Verbesserungen als GitHub I...
- `frontend-component-engineer`: Screen-Spec + Token-Contract → produktionsreife UI-Komponenten.
- `gemini-expert`: Absoluter Analyse-Experte für die Plattform Gemini (Antigravity): Funktionswe...
- `git`: Commits, Branches, Tags, Push/Pull und alle Git-Operationen
- `ideation`: Neue Ideen explorieren, Vision schärfen, Übergabe an requirements
- `incident-responder`: Live-Incident-Koordination: korreliert Logs und Metriken, führt Runbook-Schri...
- `intern-developer`: [EASTER EGG / GAG] Der übereifrige Praktikant
- `junior-developer`: Triviale Code-Änderungen (≤2 Dateien, kein Architektur-Impact)
- `knowledge-curator`: Strategische Knowledge-Engine-Steuerung: Schema-Evolution, Wiki-Strukturierun...
- `knowledge-gardener`: Kleinteilige Wiki-Pflege: Links reparieren, Tags harmonisieren, Frontmatter e...
- `knowledge-indexer`: Pflegt index.md (Content-Katalog, OKF §6) und log.md (Chronologisches Event-L...
- `knowledge-ingestor`: Sources einlesen, Key Information extrahieren, Wiki-Seiten erstellen/ aktuali...
- `knowledge-linter`: Wiki-Gesundheitscheck: Widersprüche, Orphans, veraltete Claims, kaputte Links...
- `knowledge-migrator`: Vorhandene Projektinhalte aufräumen und OKF-konform ins Knowledge Wiki migrieren
- `knowledge-querier`: Fragen gegen das Knowledge Wiki beantworten
- `log-analyzer`: System- und Applikations-Logs analysieren: Frequency-Clustering, Severity-Kla...
- `mammouth-expert`: Absoluter Analyse-Experte für die Plattform Mammouth Code: Funktionsweise, Ko...
- `meta-feedback`: Verbesserungsvorschläge für agent-meta als GitHub Issues einreichen
- `opencode-expert`: Absoluter Analyse-Experte für die Plattform Opencode: Funktionsweise, Konfigu...
- `orchestrator`: Einstiegspunkt für alle Entwicklungsaufgaben
- `performance-optimizer`: Big-O Bottleneck-Identifikation und datengetriebene Performance-Optimierung.
- `planner`: Umsetzungsplanung
- `principal-developer`: Last-Resort-Eskalationsstufe
- `product-manager`: Strategisches Produkt-Management: Backlog, User-Stories, Sprint-Planung, Prio...
- `prompt-engineer`: Der ultimative Experte für Prompt-Engineering
- `refactoring-specialist`: Systematische großflächige Code-Transformation mit Sicherheitsnetz: Strangler...
- `release`: Versioning, Changelog, Build-Artifact, GitHub Release erstellen
- `requirements`: Anforderungen aufnehmen, REQ-IDs vergeben, REQUIREMENTS.md pflegen
- `senior-developer`: Komplexe Features, Architektur-Entscheidungen, schwierige Bugs, Cross-Cutting...
- `technical-writer`: Externe entwickler- und nutzergerichtete Doku: API-Referenzen, Getting-Starte...
- `test-executor`: Bestehende Test-Suiten ausführen — kein Test-Design, kein Code-Schreiben
- `tester`: TDD, Test-Suite ausführen, Testabdeckung sichern
- `ui-ux-designer`: UI-Spezifikationen, Mockups und Design-Systeme erstellen.
- `validator`: Code gegen REQs prüfen, DoD-Checkliste, Traceability-Audit



## Knowledge Engine

Aktiviert (Domäne: **internal-docs**). Bundle: `knowledge/` — Index: `knowledge/wiki/index.md`, Schema/Workflows: `knowledge/schema.md`, immutable Sources: `knowledge/sources/` (LLM liest, modifiziert NIEMALS).

<!-- agent-meta:managed-end -->
