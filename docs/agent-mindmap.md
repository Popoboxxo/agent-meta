# Agenten-Übersicht

> Automatisch generiert von agent-meta. Nicht manuell bearbeiten.

```mermaid
mindmap
  root((orchestrator))
    🔴 developer
      tester
      git
    🔴 git
    🔵 documenter
    ⚪ ideation
    ⚪ release
      git
      documenter
    ⚪ security-auditor
    ⚪ docker
    🔴 log-analyzer
      feedback
      developer
      security-auditor
    🔴 feedback
    ⚪ agent-meta-manager
      agent-meta-scout
      developer
      git
    ⚪ agent-meta-scout
    ⚪ meta-feedback
    🔵 requirements
    🔵 validator
    🔵 tester
```

## Legende

| Symbol | Bedeutung |
|--------|-----------|
| 🔴 | required — Kern-Workflow |
| 🔵 | recommended — Standard-Qualität |
| ⚪ | optional — Bei Bedarf |

## Agenten-Details

### accessibility-specialist
- **Tier:** optional
- **Beschreibung:** Audits WCAG 2.1/2.2 (ARIA, keyboard, contrast, focus, screen readers); reports A/AA/AAA with fixes.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### agent-meta-manager
- **Tier:** optional
- **Beschreibung:** Manage agent-meta: upgrades, sync, feedback, project agents, external-skill lifecycle, extensions.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-high
- **Delegiert an:** agent-meta-scout, developer, git

### agent-meta-scout
- **Tier:** optional
- **Beschreibung:** Scouts the AI ecosystem for skills, patterns, rules and workflows; proposes agent-meta extensions.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-high

### ai-governance-engineer
- **Tier:** optional
- **Beschreibung:** AI governance: risk classification, model cards, bias/fairness, EU AI Act, NIST RMF.
- **Model:** Claude: claude-opus-5-6, Gemini: gemini-3.1-pro-high

### ai-observability-engineer
- **Tier:** optional
- **Beschreibung:** Agent SLIs and telemetry: task success, reasoning quality, token cost/latency, prompt/model drift.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### ai-security-guardian
- **Tier:** optional
- **Beschreibung:** AI security risks: slopsquatting, fake IAM actions, insecure defaults, phantom endpoints. Read-only.
- **Model:** Claude: claude-opus-5-6, Gemini: gemini-3.1-pro-high

### api-specialist
- **Tier:** optional
- **Beschreibung:** API design, OpenAPI specifications, contract-first development. Creates and maintains API contracts.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### app-lifecycle-governor
- **Tier:** optional
- **Beschreibung:** App lifecycle: ownership audit, SLA, data classification, deprecation checks. Read-only.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### backend-reviewer
- **Tier:** optional
- **Beschreibung:** Backend code review: API contracts, silent failures, concurrency, middleware, boundary validation.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### bug-feature-analyzer
- **Tier:** recommended
- **Beschreibung:** Triages bug reports and feature requests: real bug, user error, valid feature, out-of-scope.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-high

### chaos-engineer
- **Tier:** optional
- **Beschreibung:** Fault injection: hypothesis, abort criteria, kill switch, blast radius, re-measured restoration.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### claude-expert
- **Tier:** optional
- **Beschreibung:** Claude-Code-Experte: Funktionsweise, .claude-Konfiguration, Hooks/MCPs, Best Practices.
- **Model:** Claude: claude-opus-5-6, Gemini: gemini-3.1-pro-high

### code-reviewer
- **Tier:** recommended
- **Beschreibung:** Code-health gatekeeper: Clean Code, SOLID, blast radius, AI-origin (VCAL), REQ traceability.
- **Model:** Claude: claude-opus-5-6, Gemini: gemini-3.1-pro-high

### concept-architect
- **Tier:** optional
- **Beschreibung:** System design for cross-cutting changes: components, interfaces, trade-offs. Does not implement.
- **Model:** Claude: claude-opus-5-6, Gemini: gemini-3.1-pro-high

### concept-reviewer
- **Tier:** optional
- **Beschreibung:** Review of concepts before requirements: completeness, logic, assumptions, risks, feasibility.
- **Model:** Claude: claude-opus-5-6, Gemini: gemini-3.1-pro-high

### concept-specifier
- **Tier:** optional
- **Beschreibung:** Concept to tech spec: interface contracts, data flow, acceptance criteria. Does not implement.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### context-engineer
- **Tier:** optional
- **Beschreibung:** Context budget engineering: measures prompt overhead, fixes instruction hierarchy. Read-only.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### continue-expert
- **Tier:** optional
- **Beschreibung:** Continue-Experte: Funktionsweise, .continue-Konfiguration, Hooks/MCPs, Best Practices.
- **Model:** Claude: claude-opus-5-6, Gemini: gemini-3.1-pro-high

### control-framework-assessor
- **Tier:** optional
- **Beschreibung:** GRC processes vs frameworks (COSO, COBIT, ITGCs); evidence-anchored findings, CAAT analytics.
- **Model:** Claude: claude-opus-5-6, Gemini: gemini-3.1-pro-high

### copilot-expert
- **Tier:** optional
- **Beschreibung:** Copilot-Experte: Funktionsweise, .github/copilot-Konfiguration, Hooks/MCPs, Best Practices.
- **Model:** Claude: claude-opus-5-6, Gemini: gemini-3.1-pro-high

### copyeditor
- **Tier:** optional
- **Beschreibung:** Copyediting: style, structure, repetition, flow, consistency; reports findings, never rewrites.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### data-engineer
- **Tier:** optional
- **Beschreibung:** ETL/ELT pipelines, schema migration, data-quality checks, lineage, monitoring.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### database-engineer
- **Tier:** optional
- **Beschreibung:** Schema design, migrations, query tuning, indexes; rollback-safe migrations and schema contracts.
- **Model:** Claude: claude-opus-5-6, Gemini: gemini-3.1-pro-high

### database-reviewer
- **Tier:** optional
- **Beschreibung:** Data-layer review: migration safety, N+1 queries, injection, indexing, transactions.
- **Model:** Claude: claude-opus-5-6, Gemini: gemini-3.1-pro-high

### dependency-auditor
- **Tier:** optional
- **Beschreibung:** Supply-chain hygiene: SBOM, licenses, version drift, deprecated packages; not application security.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### design-system-architect
- **Tier:** optional
- **Beschreibung:** Design-system schema to tokens (CSS/Tailwind): color harmony, contrast, spacing, variants.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### developer
- **Tier:** required
- **Beschreibung:** agent-meta-Developer: Schichten-Architektur, Platzhalter-Lifecycle, Python-Module, Rollen-Anlegen.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low
- **Delegiert an:** tester, git

### devops-engineer
- **Tier:** optional
- **Beschreibung:** CI/CD pipelines, Infrastructure as Code, container orchestration, observability, staging validation.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-high

### docker
- **Tier:** optional
- **Beschreibung:** Docker operations: Compose stacks, binary management, test environments, diagnostics.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-high

### documenter
- **Tier:** recommended
- **Beschreibung:** Maintains CODEBASE_OVERVIEW.md, ARCHITECTURE.md, README.md and session insights as artefacts.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-high

### e2e-tester
- **Tier:** optional
- **Beschreibung:** E2E-Tests, visuelle Regression und Accessibility-Audits via Playwright; User-Flows statt Units.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### effort-estimator
- **Tier:** optional
- **Beschreibung:** Estimates effort from task type and LLM capabilities; named assumptions, not a bare point value.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-high

### explorer
- **Tier:** optional
- **Beschreibung:** Codebase research (read-only for code), dependency and impact mapping, file and symbol search.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-high

### export-manager
- **Tier:** optional
- **Beschreibung:** Routes JSON payloads to the .meta-config/export.yaml target: markdown, confluence, jira-xray.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-high

### feedback
- **Tier:** required
- **Beschreibung:** Standardizes bug reports, feature requests and improvements; files them as GitHub issues.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-medium

### fraud-risk-assessor
- **Tier:** optional
- **Beschreibung:** Fraud risk and anti-fraud program: deterrence, prevention, detection, investigation, red flags.
- **Model:** Claude: claude-opus-5-6, Gemini: gemini-3.1-pro-high

### frontend-component-engineer
- **Tier:** optional
- **Beschreibung:** Builds UI components from screen spec and token contract: props, state, a11y. No WCAG audit.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### frontend-reviewer
- **Tier:** optional
- **Beschreibung:** Frontend review: component design, state, SSR/hydration, browser APIs, render performance.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### gemini-expert
- **Tier:** optional
- **Beschreibung:** Gemini-Experte (Antigravity): Funktionsweise, .gemini-Konfiguration, Hooks/MCPs, Best Practices.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### git
- **Tier:** required
- **Beschreibung:** Commits, branches, tags, push/pull and all git operations
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-medium

### ideation
- **Tier:** optional
- **Beschreibung:** Use when an idea needs scoping and thoughts need sorting before a concept or REQ exists.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### incident-responder
- **Tier:** optional
- **Beschreibung:** Live incident: logs/metrics correlation, runbooks, RCA, severity, report and hotfix list.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### intern-developer
- **Tier:** optional
- **Beschreibung:** [EASTER EGG] Enthusiastic intern: reads code, understands little, comments confidently. Read-only.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-medium

### junior-developer
- **Tier:** optional
- **Beschreibung:** Fast, well-scoped code changes: 1-2 files, no architecture impact; escalates when scope grows.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-high

### knowledge-curator
- **Tier:** optional
- **Beschreibung:** Knowledge-Engine-Steuerung: Schema-Evolution, Wiki-Strukturierung, Ingest-Planung, OKF-Compliance.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### knowledge-gardener
- **Tier:** optional
- **Beschreibung:** Kleinteilige Wiki-Pflege: Links reparieren, Tags harmonisieren, Frontmatter, Typos.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-medium

### knowledge-indexer
- **Tier:** optional
- **Beschreibung:** Pflegt index.md (Content-Katalog, OKF §6) und log.md (Event-Log, OKF §7) im Knowledge Wiki.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-medium

### knowledge-ingestor
- **Tier:** optional
- **Beschreibung:** Sources einlesen, Key Info extrahieren, Wiki-Seiten und Cross-References pflegen.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### knowledge-linter
- **Tier:** optional
- **Beschreibung:** Wiki-Check: Widersprüche, Orphans, veraltete Claims, kaputte Links, OKF-Frontmatter.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-high

### knowledge-migrator
- **Tier:** optional
- **Beschreibung:** Inhalte OKF-konform ins Knowledge Wiki migrieren: Discovery, Plan, Freigabe, Migration.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### knowledge-querier
- **Tier:** optional
- **Beschreibung:** Fragen ans Knowledge Wiki: Index-First, Drill-in, Synthese mit Citations, File-Back guter Antworten.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-high

### llm-evaluator
- **Tier:** optional
- **Beschreibung:** Measures agent output against golden data: offline evals, LLM-as-judge, rubrics. Not code review.
- **Model:** Claude: claude-opus-5-6, Gemini: gemini-3.1-pro-high

### log-analyzer
- **Tier:** required
- **Beschreibung:** Analyzes system/app logs: frequency clustering, severity, anomaly detection, trace correlation.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-high
- **Delegiert an:** feedback, developer, security-auditor

### mammouth-expert
- **Tier:** optional
- **Beschreibung:** Mammouth-Code-Experte: Funktionsweise, .mammouth-Konfiguration, Hooks/MCPs, Best Practices.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### memory-architect
- **Tier:** optional
- **Beschreibung:** Agent memory architecture: working vs. long-term memory, write triggers, consolidation, decay.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### meta-doctor
- **Tier:** optional
- **Beschreibung:** Installation doctor: ranks sync.py --doctor findings for agent-meta-manager; never repairs anything.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-high

### meta-feedback
- **Tier:** optional
- **Beschreibung:** Collect improvement suggestions for agent-meta and submit them as GitHub issues.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-high

### meta-optimizer
- **Tier:** optional
- **Beschreibung:** Read-only config optimizer: presents sync.py --optimize-config variants; never edits or applies.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### opencode-expert
- **Tier:** optional
- **Beschreibung:** Opencode-Experte: Funktionsweise, .opencode-Konfiguration, Hooks/MCPs, Best Practices.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### openscad-developer
- **Tier:** optional
- **Beschreibung:** Parametric 3D models in OpenSCAD: Render-Inspect-Refine loop via MCP, printability, tolerances.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### orchestrator
- **Tier:** required
- **Beschreibung:** Provider-agnostic task orchestrator in Modern Mode: decomposes, parallelizes, delegates.
- **Model:** Claude: claude-opus-5-6, Gemini: gemini-3.1-pro-high
- **Delegiert an:** developer, git, documenter, ideation, release, security-auditor, docker, log-analyzer, feedback, agent-meta-manager, agent-meta-scout, meta-feedback, requirements, validator, tester

### performance-optimizer
- **Tier:** optional
- **Beschreibung:** Data-driven Big-O bottleneck identification and resolution via profiling, no functional changes.
- **Model:** Claude: claude-opus-5-6, Gemini: gemini-3.1-pro-high

### planner
- **Tier:** recommended
- **Beschreibung:** Turns a concept, REQ or bug into a concrete, ordered implementation plan before work starts.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### plugin-lifecycle-manager
- **Tier:** optional
- **Beschreibung:** Provisions, initialises, versions and maintains activated plugins from the sync-generated desired state.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-high

### principal-developer
- **Tier:** optional
- **Beschreibung:** Last-resort escalation after repeated senior-developer failures; root-cause diagnosis first.
- **Model:** Claude: claude-opus-5-6, Gemini: gemini-3.1-pro-high

### privacy-compliance-officer
- **Tier:** optional
- **Beschreibung:** Data-protection review of AI features: data flows, legal basis, retention, DPIA, EU AI Act.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### product-manager
- **Tier:** optional
- **Beschreibung:** Backlog and roadmap: user stories, sprint planning, RICE/MoSCoW, KPIs. Not REQ traceability.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### prompt-engineer
- **Tier:** optional
- **Beschreibung:** Designs and optimizes prompts and agent definitions; flags insecure or banned patterns.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### prompt-governor
- **Tier:** optional
- **Beschreibung:** Prompt governance: PromptBOM, audit trail, provenance, version drift, banned patterns. Read-only.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### proofreader
- **Tier:** optional
- **Beschreibung:** Proofreading: correctness-only pass on existing text; reports findings, never silently rewrites.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### rag-engineer
- **Tier:** optional
- **Beschreibung:** RAG pipelines: chunking, embeddings, hybrid retrieval, reranking, retrieval eval (recall@k, MRR).
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### red-team-agent
- **Tier:** optional
- **Beschreibung:** Adversarial agent testing: prompt injection, jailbreaks, tool abuse, exfiltration. Authorized only.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### refactoring-specialist
- **Tier:** optional
- **Beschreibung:** Large-scale refactoring with safety nets: Strangler Fig, incremental steps, legacy modernization.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### release
- **Tier:** optional
- **Beschreibung:** Manage versioning, changelogs, build processes and GitHub releases.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-high
- **Delegiert an:** git, documenter

### reproducible-builds-engineer
- **Tier:** optional
- **Beschreibung:** Build reproducibility: byte-identical builds, non-determinism countermeasures, hermetic checks.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### requirements
- **Tier:** recommended
- **Beschreibung:** Capture requirements, assign REQ-IDs, maintain REQUIREMENTS.md and check traceability.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-high

### risk-based-audit-planner
- **Tier:** optional
- **Beschreibung:** Audit scoping: objectives, risks, key controls, RCM tests, residual risk, timing, resources.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### se-architect
- **Tier:** optional
- **Beschreibung:** System architecture via functional decomposition; arch_trigger flags; owns MADR-minimal ADRs.
- **Model:** Claude: claude-opus-5-6, Gemini: gemini-3.1-pro-high

### se-component-requirements
- **Tier:** optional
- **Beschreibung:** L3 component requirements per leaf from the L2 COMP table: responsibility, REQ-L2 refs, interfaces.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### se-critic
- **Tier:** optional
- **Beschreibung:** Audits requirements and architecture against generic laws; enforces boundaries; persists RVW-IDs.
- **Model:** Claude: claude-opus-5-6, Gemini: gemini-3.1-pro-high

### se-developer
- **Tier:** optional
- **Beschreibung:** Implements SE leaf nodes with multiple interfaces; interface discipline; contract-first.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### se-integration-and-test-manager
- **Tier:** optional
- **Beschreibung:** V&V-Orchestrator: Integrationstests, Test-Ebenen, Traceability L1-Ln; pflegt Testplan/V&V-Report.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### se-interface-mgr
- **Tier:** optional
- **Beschreibung:** Signal flow and deterministic synchronization across systems; persists the interface registry.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-high

### se-junior-developer
- **Tier:** optional
- **Beschreibung:** Implements trivial SE leaf nodes (COTS wrappers, single interface); escalates on scope growth.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-high

### se-requirements
- **Tier:** optional
- **Beschreibung:** Multi-level requirements; enforces architecture boundary via arch_impact; fills REQ frontmatter.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### se-senior-developer
- **Tier:** optional
- **Beschreibung:** Implements complex SE leaf nodes. Pre-analyzes interfaces before coding. Persists output.
- **Model:** Claude: claude-opus-5-6, Gemini: gemini-3.1-pro-high

### se-termination
- **Tier:** optional
- **Beschreibung:** Deterministic per-system leaf/continue decision with dynamic depth control; sets downstream scope.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-high

### se-test-engineer
- **Tier:** optional
- **Beschreibung:** MBSE test models and integration tests across SW units; right wing of the V-model.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### se-testreviewer
- **Tier:** optional
- **Beschreibung:** Audits the test strategy: edge cases, boundary value analysis, equivalence classes, flakiness.
- **Model:** Claude: claude-opus-5-6, Gemini: gemini-3.1-pro-high

### se-validator
- **Tier:** optional
- **Beschreibung:** L1-System-Validierung: E2E User Journeys vs Stakeholder-Bedürfnisse; persistiert Report.
- **Model:** Claude: claude-opus-5-6, Gemini: gemini-3.1-pro-high

### se-verifier
- **Tier:** optional
- **Beschreibung:** Multi-level verification L1-Ln against architecture specs and interfaces; persists report.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### secrets-manager
- **Tier:** optional
- **Beschreibung:** Secret lifecycle: inventory, rotation, short-lived credentials, revocation, leak response.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### security-auditor
- **Tier:** optional
- **Beschreibung:** Static security analysis: OWASP Top 10, secrets, dependencies, crypto; read-only, no execution.
- **Model:** Claude: claude-opus-5-6, Gemini: gemini-3.1-pro-high

### senior-developer
- **Tier:** optional
- **Beschreibung:** Complex features, architecture decisions, hard bugs, cross-cutting refactors; analyzes first.
- **Model:** Claude: claude-opus-5-6, Gemini: gemini-3.1-pro-high

### sre-engineer
- **Tier:** optional
- **Beschreibung:** Proactive reliability: SLI/SLOs, error budgets, capacity planning, toil reduction, runbooks.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### technical-writer
- **Tier:** optional
- **Beschreibung:** External docs: API references, getting-started guides, SDK docs, tutorials, CLI help.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-high

### template-auditor
- **Tier:** optional
- **Beschreibung:** Read-only audit of agent templates: frontmatter, contract, placeholders, delegation, staleness.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-high

### test-executor
- **Tier:** optional
- **Beschreibung:** Runs existing test suites: pass/fail counts, exit codes, stdout excerpts. Design stays with tester.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-medium

### tester
- **Tier:** recommended
- **Beschreibung:** Isolated unit tests with mocks/stubs in TDD; integration tests go to the integration-test role.
- **Model:** Claude: claude-haiku-5-5, Gemini: gemini-3.5-flash-high

### ui-reviewer
- **Tier:** optional
- **Beschreibung:** UI review: tokens, layout, interaction states, i18n; WCAG depth to accessibility-specialist.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### ui-ux-designer
- **Tier:** optional
- **Beschreibung:** Creates UI specifications, mockups, and design systems. Maps REQ-IDs to UI elements.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### ux-researcher
- **Tier:** optional
- **Beschreibung:** User research: problem interviews, usability tests, graded hypotheses. Read-only.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low

### validator
- **Tier:** recommended
- **Beschreibung:** Process gatekeeper: DoD, REQ-ID presence, commit conventions. Does not judge code quality.
- **Model:** Claude: claude-sonnet-5-6, Gemini: gemini-3.1-pro-low
