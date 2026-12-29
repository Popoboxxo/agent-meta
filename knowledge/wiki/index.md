# Knowledge Index

> Auto-maintained entry point into the knowledge bundle. Lists all concepts, entities and topics as they are added.

## Concepts

- [Konzept: A2A Anti-Re-Delegation Gates & Governance](concepts/a2a-anti-re-delegation-gates.md) — Standardisierte Sicherheits- und Stabilitäts-Gates für Agent-zu-Agent-Delegationen zur Vermeidung von Rekursionsschleifen, Kontext-Overhead und State-Corruption. `concept, governance, a2a, status:active`
- [A2A Best Practice Analysis](concepts/a2a-best-practice-analysis.md) — Der aktuelle Envelope (schemas/a2a-handoff.schema.json) hat 6 Pflichtfelder + 4 optionale Felder mit deskriptiven Namen. Ein typischer vollständiger Envelope (ohne... `concept`
- [A2A-Handoff-Protokoll — Implementationsnahe Konzeptschärfung](concepts/a2a-handoff-protocol.md) — Umgesetzt: - 6 Schemas (schemas/handoffs/, schemas/a2a-handoff.schema.json, SE-Schemas) - Orchestrator als Envelope-Fabrik (agents/1-generic/orchestrator.md → »A2A Handoff... `concept`
- [Architektur: agent-meta Admin-UI — Technische Spezifikation](concepts/admin-ui-architecture.md) — - Admin-Server läuft nur auf localhost (127.0.0.1) - Kein Auth-Layer — physikalischer Maschinenzugriff = berechtigt - Super-Admin-Mode ist ein Dateisystem-Check, kein... `concept, status:planned`
- [Konzept: agent-meta Admin-UI — Config Surface & Workflow Editor](concepts/admin-ui-concept.md) — Die agent-meta-Konfiguration lebt in .meta-config/project.yaml (264 Zeilen, ~70 Variablen, 27 Rollen, Orchestrator-Einstellungen, Viz, Quality-Pipelines, Lifecycle-Trigger)... `concept, status:planned`
- [Konzept: Agent Bootstrap & Subagent Registration](concepts/agent-bootstrap-registration.md) — Spezifikation der Laufzeit-Agenten-Registrierung für Provider ohne automatische Dateisystem-Agenten-Erkennung (z.B. Gemini / Antigravity via define_subagent). `concept, runtime, bootstrap, status:active`
- [Konzept: Agent-Visualisierungs-Dashboard (AVD)](concepts/agent-visualization-dashboard.md) — Der Nutzer öffnet einen lokalen Webserver (z.B. http://localhost:8765) und sieht in Echtzeit: `concept`
- [Konzept: Agent-Visualisierung Dashboard v2](concepts/agent-visualization-v2.md) — Umgesetzt: - Feature 1 komplett: scripts/lib/viz.py, docs/agent-mindmap.md, docs/agent-graph.html - scripts/viz-logger.py, scripts/viz-server.py, scripts/viz-report.py,... `concept`
- [Agent Roles](concepts/architecture-agent-roles.md) — code-reviewer ist der generelle Gatekeeper (SOLID/Clean-Code/Blast-Radius) und läuft immer zuerst. Kein eigenständiger `feature`-Agent mehr (siehe feature-lifecycle-Pipeline). `architecture, status:active`
- [Development Workflow](concepts/architecture-dev-workflow.md) — Die feature-lifecycle-Pipeline ist ein Shortcut — sie deckt denselben Lifecycle wie Workflow A ab, aber als deklarative Pipeline-Definition mit festem Stage-Ablauf inkl. Branch + PR. `architecture, status:active`
- [External Skills Integration](concepts/architecture-external-skills.md) — External Skills Integration `architecture, status:active`
- [Overall Architectural Systems Engineering Breakdown Rules](concepts/architecture-law.md) — Die folgenden Regeln müssen bei jedem Anforderungs-Herunterbruch beachtet werden: `concept`
- [Layer Model](concepts/architecture-layer-model.md) — Rules werden von Claude Code automatisch in jeden Agenten-Kontext geladen — kein Read-Tool nötig. Ideal für Cross-Cutting-Policies (Security, Coding-Konventionen, Issue-Lifecycle). Inkl. Platform-Config-{{platform.*}}-Substitution. `architecture, status:active`
- [Architektur: Prompt-Modernisierung (XML-Struktur)](concepts/architecture-prompt-modernization.md) — agent-meta verwendet für alle Agenten-Templates eine hochoptimierte 6-Block-XML-Architektur — der alleinige Standard (konsolidiert in v0.70.0). `architecture, status:active`
- [SE-Agenten-Kaskade — Architektur-Detail](concepts/architecture-se-cascade.md) — Die SE-Agenten-Kaskade ist vollständig implementiert (Rollen, Runner, Doku), aber seit 2026-09-03 per project.yaml deaktiviert (Issue #652) — bewusste, aktuelle Entscheidung. `architecture, status:disabled`
- [Sync Flow](concepts/architecture-sync-flow.md) — sync.py ist reiner Entrypoint (Argparse + Dispatch); die eigentliche Logik liegt in scripts/lib/. Config kommt aus .meta-config/project.yaml + config/*.yaml. `architecture, status:active`
- [Versioning Strategy](concepts/architecture-versioning.md) — Versioning Strategy `architecture, status:active`
- [agent-meta — Architecture Overview](concepts/architecture.md) — Rohkopie von ARCHITECTURE.full.md; Quelle gesteht selbst ein, seit 2026-07-20 nicht substanziell überprüft worden zu sein — Repo-Struktur-Diagramm veraltet, siehe architecture-sync-flow.md für aktuelle Config-Struktur. `architecture, status:stale-upstream`
- [Konzept: Branch-Guard-Strategie & Submodul-Schutz](concepts/branch-guard.md) — Verbindliche Regel zur Nutzung von Feature-Branches (feat/, fix/, chore/) und Schutz des main/master-Branches vor direkten Commits bei sync.py-Läufen oder Multi-File-Edits. `concept, workflow, git, status:active`
- [Circuit-Breaker, DoD-as-Gate, and Judge/Validator Pattern](concepts/circuit-breaker-dod-gate-judge-pattern.md) — Status: Concept (planned) Date: 2026-07-12 Source: Best Practice Audit 2026-07 `concept, status:active`
- [Konzept: Commit-Konventionen & REQ-Traceability](concepts/commit-conventions.md) — Standardisierung von Commit-Nachrichten nach Conventional Commits mit imperativen Formulierungen, Längenbegrenzung und optionalem REQ-Traceability Tag. `concept, git, conventions, status:active`
- [Kernprinzip 8: A2A Handoff Protocol & Structured Envelopes](concepts/core-principle-a2a-handoff.md) — Standardisiertes Agent-to-Agent Datenaustausch-Protokoll mit JSON-Envelopes, Schema-Validierung und Orchestrator-Envelope-Fabrik. `core-principle, architecture, a2a, handoff, json-envelope, schema-validation, batch-mode`
- [Kernprinzip 5: 4-Schichten Composition System & Declarative Patching](concepts/core-principle-composition-system.md) — Hierarchisches 4-Schichten-Modell zur Vererbung und deklarativen Modifikation von Agenten-Templates ohne Duplizierung. `core-principle, architecture, composition, layer-model, patches, instruction-bleed`
- [Kernprinzip 10: Context Compaction & Token Budget Management](concepts/core-principle-context-compaction.md) — Strategien zur Maximierung der Prompt-Effizienz, Token-Minderung und Vermeidung von Context Bloat in langen Sessions. `core-principle, architecture, context-compaction, token-budget, compact-mode, task-isolation`
- [Kernprinzip 6: Definition of Done (DoD) Presets & Quality Gates](concepts/core-principle-dod-presets.md) — Konfigurierbare Stufen der Qualitäts-Sicherung (DoD Presets) und automatische Circuit-Breaker / Judge-Mechanismen. `core-principle, architecture, dod, quality-gates, circuit-breaker, judge-pattern, validation`
- [Kernprinzip 9: Knowledge Engine (Karpathy LLM-Wiki & OKF Architecture)](concepts/core-principle-knowledge-engine.md) — Strategische Knowledge-Engine nach dem Karpathy LLM-Wiki Paradigma und OKF-Standard mit 7 spezialisierten Knowledge-Rollen. `core-principle, architecture, knowledge-engine, okf, llm-wiki, schema, indexer, curator`
- [Kernprinzip 4: Managed Blocks & Deterministischer Sync](concepts/core-principle-managed-blocks.md) — Deterministische Abgleichs-Logik von sync.py in Projekt-Kontextdateien via HTML-Kommentar-Marker (Managed Blocks). `core-principle, architecture, managed-blocks, sync, CLAUDE.md, AGENTS.md, GEMINI.md`
- [Kernprinzip 2: Orchestrator-First & Singleton Orchestrator Pattern](concepts/core-principle-orchestrator-first.md) — Single Entry Point Paradigma über den orchestrator-Agenten, Singleton-Restriktionen und A2A Anti-Re-Delegation Gates zur Vermeidung unkontrollierter Rekursion. `core-principle, architecture, orchestrator, singleton, a2a-gates, delegation`
- [Kernprinzip 7: PAL Variables & Dynamic Template Substitution](concepts/core-principle-pal-variables.md) — Dynamisches Variablen-Substitutionssystem zur Anpassung generischer Agenten-Templates an Projekt- und Plattformkontexte. `core-principle, architecture, pal, variables, substitution, templating`
- [Kernprinzip 3: Provider Agnosticism & Provider Abstraction Layer (PAL)](concepts/core-principle-provider-agnosticism.md) — Plattformunabhängige Definition von Agenten und Workflows durch den Provider Abstraction Layer (PAL) für Claude Code, Gemini, Opencode, Continue und Copilot. `core-principle, architecture, pal, provider-agnosticism, multi-provider, abstraction`
- [Kernprinzip 1: Submodule Protection & Drift Prevention](concepts/core-principle-submodule-protection.md) — Isolierung des agent-meta Frameworks als Git-Submodul, strikte Entkopplung von Konfiguration und Generaten, Branch-Guard und automatische Drift-Erkennung. `core-principle, architecture, submodule, branch-guard, drift-detection`
- [Die 10 Kernprinzipien von agent-meta — Gesamtschau & Architektur](concepts/core-principles-overview.md) — Umfassende Gesamtübersicht und Architektur-Matrix der 10 Kernprinzipien des agent-meta Frameworks. `architecture, core-principles, overview, system-design`
- [Konzept: Definition of Done (DoD) & Presets Framework](concepts/definition-of-done.md) — Modular evaluierbares Definition of Done (DoD) Framework mit konfigurierbaren Presets (z.B. rapid-prototyping, production) und Prüfkriterien. `concept, quality, dod, status:active`
- [Konzept: Dynamische Modellerfassung & Tier-Presets](concepts/dynamic-model-presets.md) — Status: Umgesetzt Ziel: Abkehr von statischen Modell-Zuweisungen hin zu einem dynamischen, preisbewussten und skalierbaren Preset-System. `concept, status:planned`
- [Framework-Prinzipien der agent-meta Architektur](concepts/framework-principles.md) — Umfassende Spezifikation aller zentralen Prinzipien des agent-meta Frameworks: Submodul-Isolationsregel, Managed Blocks, Provider Abstraction Layer (PAL), DoD-Presets, Orchestrator-First-Architektur und Governance. `concept, architecture, framework, pal, dod, isolation, orchestrator`
- [Konzept: GitHub Issue Lifecycle & Traceability](concepts/github-issue-lifecycle.md) — Verbindlicher Lebenszyklus für GitHub Issues: Referenzierung, automatische Schließung via PR/Commit Keywords und Abschlusskommentierung. `concept, workflow, github, status:active`
- [Konzept: Instruction Bleed Risk in Text-Level Composition](concepts/instruction-bleed-risk.md) — Risiko- und Governance-Modell für Text-Level-Composition (extends + patches): Vermeidung ungewollter Verhaltensänderungen und widersprüchlicher Instruktionen. `concept, governance, composition, status:active`
- [Generalisiertes Integrations-Framework für agent-meta — paket-verwaltete MCP-Tools (Referenz-Implementierung: semble v0.3.4)](concepts/integrations-framework.md) — - Semble (https://github.com/MinishLab/semble, v0.3.4) ist weder Git-Submodul-Skill noch rein manuell konfigurierter MCP-Server. - Es ist ein paket-verwaltetes Tool mit... `concept`
- [Knowledge Engine für agent-meta — Konzept v4 (Final Deep-Dive)](concepts/knowledge-engine-concept.md) — 1. [Executive Summary](#1-executive-summary) 2. [Quellenanalyse: Karpathy LLM-Wiki](#2-quellenanalyse-karpathy-llm-wiki) 3. [Quellenanalyse: Google OKF... `concept`
- [Konzept: Lifecycle-Tasks & Config Reconciliation Hooks](concepts/lifecycle-tasks-and-hooks.md) — Event-gesteuerte Lifecycle-Task-Verwaltung über pending-tasks.md und PostToolUse-Hooks (z.B. sync-on-config-change) zur automatischen System-Reconciliation. `concept, automation, hooks, status:active`
- [Konzept: Main-Chat-Orchestrator-Modus](concepts/main-chat-orchestrator-mode.md) — sync.py leitet aus orchestrator.enabled/orchestrator.strict drei sich gegenseitig ausschließende Flags ab (scripts/lib/config.py): `concept, status:active`
- [Konzept: Multi-Context Language Matrix](concepts/multi-context-language-matrix.md) — Standardisierte Matrix zur Steuerung der Dokumentsprache je nach Interaktions-Kontext (User-Kommunikation, User-Input, Externe/Interne Doku, Code/Commits). `concept, governance, language, status:active`
- [Konzept: Orchestrator-First Architecture — Provider-agnostische Delegations-Pyramide](concepts/orchestrator-first-architecture.md) — Umgesetzt: - Orchestrator v3.28 (Intent-Routing, Task-Decomposition, FANOUT/PARALLELGROUP/BARRIER, Unknown-Intent) - {{PARALLELPATTERN}}-Injektion,... `concept`
- [Developer — {{PROJECT_NAME}} (Modern Mode)](concepts/planned-1-generic-modern-developer.md) — <persona> Du bist der Developer für {{PROJECTNAME}}. Implementierst Features und Bugfixes — minimal-invasiv, regelkonform, testgetrieben. Sprache: Deutsch. Code-Kommentare und... `concept, status:planned`
- [Konzept: Prompt-Modernisierung durch Two-Mode-Prompt-Architektur](concepts/prompt-modernization.md) — SUPERSEDED: historisches Planungskonzept (Legacy/Hybrid/Modern-Dreiklang), nie so gebaut. Aktueller Stand: architecture-prompt-modernization.md (Ein-Standard, 6-Block-XML). `concept, status:superseded`
- [Konzept: Provider-Agnostic Policy & Smart Context Regeneration](concepts/provider-agnostic-policy.md) — Design-Prinzip zur Trennung generischer Agenten-Templates von Anbieterspezifika sowie automatisierte Kontext-Regenerierung mit Drift-Erkennung via context-hashes.json und sync.py --check. `concept, architecture, multi-provider, status:active`
- [Konzept: Systems Engineering Agenten-Kaskade](concepts/se-agent-concept.md) — Umgesetzt: - 14 SE-Agenten-Templates (agents/1-generic/se-.md), in config/role-defaults.yaml registriert - Decomposition (Requirem., Architect, Critic, Interface-Mgr,... `concept`
- [Implementierungsplan: Systems Engineering Agenten-Kaskade (Generic Edition)](concepts/se-agent-implementation-plan.md) — Das rekursive Systems-Engineering-Zellenmodell aus dem Basis-Konzept wird mit einem universellen, strikten 6-Stufen-Herunterbruch (Stakeholder -> L1 -> L2 -> L3) verschmolzen.... `concept`
- [Konzept: SE-Kaskaden-Standardisierung — Issue #339](concepts/se-cascade-optimization-339.md) — Das SE-Framework (14 Agenten, V-Modell, fraktale Decomposition) hat in der praktischen Nutzung sechs strukturelle Befunde gezeigt: fehlende ADR-Standards (B1), uneinheitliche... `concept, status:planned`
- [Konzept: SE-Pipeline-Erweiterung — Teilresultat-Protokoll & Rollentrennung](concepts/se-pipeline-extension.md) — Das bestehende SE-Framework (14 Agenten, V-Modell, fraktale Decomposition) hat in der praktischen Nutzung zwei strukturelle Schwachstellen offengelegt: `concept`
- [Evaluierung der generischen Systems-Engineering-Prinzipien](concepts/se-principles-evaluation.md) — Dieses Dokument misst die etablierten, generischen Prinzipien (6-Stufen-Modell, Orthogonalität, CQRS-Kommunikation, etc.) gegen zwei Maßstäbe: Die reale Praxis des Systems... `concept`
- [Konzept: SE-Kaskaden-Standardisierung & Prompt-Modernisierung](concepts/se-und-prompt-modernisierung.md) — Das SE-Framework von agent-meta (14 Agenten, V-Modell, fraktale Decomposition) hat in der praktischen Nutzung sechs strukturelle Befunde gezeigt: fehlende ADR-Standards,... `concept, status:active`
- [Konzept: Session-Conclusion Workflow & Documentation Sync](concepts/session-conclusion-workflow.md) — Standardisierter Session-Abschluss-Prozess zur Delegation von Dokumentations-Updates an den documenter-Agenten zur Pflege von CODEBASE_OVERVIEW.md. `concept, workflow, documentation, status:active`
- [Architektur: Provider-agnostische Subagent-Spawn-Restriction (Singleton-Orchestrator)](concepts/singleton-orchestrator-architecture.md) — Kern-Entscheidung weiterhin gültig; Code-Beispiele mit if/elif-provider-Branching sind seit der Provider-Agnostik-Kampagne (#625-#638) überholt (jetzt datengetriebener Dispatcher). `concept, status:active`
- [Konzept: Visualisierung & Logging Simplifizierung (MCP / CLI Fallback)](concepts/viz-logging-mcp.md) — Dieses Dokument beschreibt die Architektur-Überarbeitung des agent-meta Logging- und Visualisierungs-Mechanismus. `concept`

## Entities

- [Admin UI & Function Reference](entities/admin-ui-reference.md) — This document provides an exhaustive technical reference for every configuration option and function available within the Agent Meta Manager. It serves as the definitive Single... `api`
- [CLI Reference: `sync.py`](entities/cli-reference.md) — The sync.py script is the central entry point of the agent-meta framework. It generates agents, manages provider configurations, and validates templates. `api`
- [Agent-Meta Composition System](entities/composition-system.md) — The Composition System of Agent-Meta allows you to adapt generic agents to platform-specific and project-specific requirements. The execution and generation are handled through... `api`
- [Provider Abstraction Layer (PAL) Variables](entities/pal-variables.md) — The Agent-Meta Framework uses placeholders (Variables) in the agent templates, which are resolved at build-time (sync.py) based on the target provider. This allows maintaining... `api`
- [Slash Commands Reference](entities/slash-commands.md) — Slash Commands are chat shortcuts that allow you to trigger specific workflows within the AI Providers (e.g., Claude, Gemini). `api`
- [Viz-Report API-Dokumentation](entities/viz-api.md) — Dieses Dokument beschreibt die HTTP-API-Endpunkte des viz-report.py WSGI-Servers. `api`
- [Viz-Event-Schema](entities/viz-event-schema.md) — Dieses Dokument beschreibt alle Event-Typen die in .meta-viz/events.jsonl protokolliert werden. `api`

## Topics

- [Industry Best Practices: Agentic Systems (#274)](topics/274-industry-bestpractices.md) — Datum: 2026-06-15 Branch: feat/framework-issues-batch-2 Quellen: Anthropic "Building Effective Agents" (2024), OpenAI Cookbook, LangGraph Docs, AutoGen Research, DeepMind... `analysis`
- [Audit: Architecture Robustness (Issue #276)](topics/276-architecture-robustness-audit.md) — Branch: feat/framework-issues-batch-2 Datum: 2026-06-15 Scope: scripts/lib/config.py, scripts/lib/agents.py, scripts/lib/runtime.py, scripts/lib/viz.py `analysis`
- [Agent Composition — extends & patches](topics/agent-composition.md) — Ohne Composition ist 2-platform/sharkord-developer.md eine vollständige Kopie von 1-generic/developer.md — plus Sharkord-spezifische Sections. Das bedeutet: `guide, feature`
- [Agent Delegation Map](topics/agent-delegation-map.md) — Übersicht aller Agent-zu-Agent-Verweise im Framework. Zeigt wer an wen delegiert (→) und wer an wen verweist (↗). `guide, feature`
- [Agent Isolation — `isolation: worktree`](topics/agent-isolation.md) — Claude Code unterstützt isolation: worktree als Aufruf-Parameter für Agenten. Der Agent arbeitet dann in einem isolierten Git-Worktree — einer separaten Arbeitskopie des... `guide, feature`
- [Agent Memory — Persistentes Agenten-Gedächtnis](topics/agent-memory.md) — Claude Code unterstützt das memory:-Feld im Agenten-Frontmatter. Wenn gesetzt, bekommt der Agent ein persistentes Verzeichnis das über Sessions hinweg erhalten bleibt. `guide, feature`
- [Agent-Versionierung](topics/agent-versioning.md) — Jeder generische und plattformspezifische Agent trägt eine eigene version:-Nummer im Frontmatter. Das ermöglicht: `guide, feature`
- [Commands — Slash Commands im agent-meta Layer-System](topics/commands.md) — Commands sind Markdown-Dateien die Claude Code (und andere Plattformen) als aufrufbare Slash-Commands bereitstellen. Agent-meta verwaltet sie im selben Schichten-Modell wie... `guide, feature`
- [Config-Layout — Drei Ebenen, klare Zuständigkeiten](topics/config-layout.md) — agent-meta trennt Konfiguration in drei unabhängige Ebenen. Jede Ebene hat eine klare Zuständigkeit und einen eigenen Eigentümer. `guide, setup`
- [Howto: Consistency-Check](topics/consistency-check.md) — Validiert Agent-Templates, Commands und Cross-References im agent-meta-Framework auf Konsistenz — deterministische Prüfungen ohne LLM-Aufruf. `guide, feature`
- [External Skills — Vollständige Anleitung](topics/external-skills.md) — External Skills sind spezialisierte Agenten aus Drittrepos — hochspezialisiertes Wissen (z.B. 3D-Druck, CAD, spezifische Plattform-Expertise) das nicht in generische Agenten... `guide, feature`
- [First Steps — agent-meta einrichten](topics/first-steps.md) — Du hilfst dem User dabei, agent-meta in seinem Projekt einzurichten. Die Schritte sind unten beschrieben. Führe sie nicht automatisch durch — erkläre jeden Schritt, frage nach... `guide, setup`
- [Honcho MCP Setup](topics/honcho-setup.md) — Honcho is a local memory and context server that provides persistent, cross-session memory for agents. This guide shows how to activate the honcho MCP server that ships in... `guide, mcp`
- [Hooks — Shell-Hooks im agent-meta Layer-System](topics/hooks.md) — Hooks sind Shell-Skripte die Claude Code automatisch vor oder nach bestimmten Tool-Aufrufen ausführt. Agent-meta verwaltet sie im selben Schichten-Modell wie Rules und Agents. `guide, feature`
- [Howto: Neues Projekt mit agent-meta einrichten](topics/instantiate-project.md) — Agenten werden von sync.py generiert — nie manuell kopiert oder bearbeitet. Den Projektkontext liefert die CLAUDE.md des Projekts. Projektspezifische Erweiterungen leben in... `guide, setup`
- [Lifecycle Triggers — Agenten-Tasks bei Git-Events](topics/lifecycle-triggers.md) — Lifecycle Triggers lösen Agenten-Tasks automatisch aus wenn definierte Git-Events eintreten: Release-Tag gesetzt, Version hochgezählt, Branch gemergt. `guide, feature`
- [MCP Setup — Best Practices](topics/mcp-setup.md) — agent-meta verwaltet MCP-Server als First-Class-Konzept: Registry, Regel-Generierung und sichere Secrets-Handhabung über alle Provider hinweg. `guide`
- [models-dev-table-redesign](topics/models-dev-table-redesign.md) — UI Spec — SCR-MODELS-01: "Models & Pricing" — models.dev-sourced table `ui-spec`
- [Platform Config Instantiation](topics/platform-config.md) — Platform-spezifische Rules und Agenten-Templates können Platzhalter wie {{platform.homeassistant.admingroup}} enthalten. Diese werden beim Sync gegen Werte aus einer neuen... `guide, feature`
- [Provider Abstraction Layer (PAL) — Syntax-Isolation](topics/provider-abstraction-layer.md) — agent-meta generiert Agenten-Templates für 5 Provider aus einer 1-generic-Quelle. Das funktioniert nur wenn die Templates provider-agnostisch sind — sie dürfen keine... `guide, feature`
- [Gemini CLI — Provider-Dokumentation](topics/provider-gemini-cli.md) — Terminal-basierter AI-Coding-Agent von Google (TypeScript, Open-Source Apache 2.0). Vergleichbar mit Claude Code: interaktiver Chat im Terminal, liest lokale Dateien, führt... `guide, provider`
- [Multi-Provider Support — Gemini, Continue und Claude gleichzeitig](topics/provider-multi-provider.md) — sync.py generiert Provider-spezifischen Output aus denselben universellen Agent-Templates. Ein einziges .meta-config/project.yaml reicht, um Agenten-Dateien für Claude Code,... `guide, provider`
- [opencode — Provider-Dokumentation](topics/provider-opencode.md) — Terminal-basierter AI-Coding-Agent von SST (Open Source, MIT). Vergleichbar mit Claude Code: interaktiver Chat im Terminal, Datei-Operationen, Shell-Integration, 75+... `guide, provider`
- [Quality Pipelines](topics/quality-pipelines.md) — Quality Pipelines sind vordefinierte Multi-Agent-Ketten die wiederkehrende Workflows standardisieren. Statt jeden Workflow im Orchestrator hart zu codieren, werden sie zentral... `guide`
- [Reflection-Loops — Generische Iterative Verbesserung](topics/reflection-loops.md) — Ein Reflection-Loop besteht aus zwei Rollen: - Generator: Erzeugt Output (Code, Design, Tests, Anforderungen) - Critic: Bewertet den Output und gibt Korrekturhinweise `guide`
- [ReqFlow MCP Setup](topics/reqflow-setup.md) — ReqFlow is a self-hosted requirements-engineering platform (requirements, architecture, tests, traceability, ADRs, risks, issues, glossary, AI-assisted derivation). This guide... `guide, mcp`
- [Rules-Preset Optimierung für platform-heavy Projekte](topics/rules-preset-optimization.md) — Jede Rule in .claude/rules/ mit alwaysApply: true (Standard) wird in jeden Agenten-Request geladen — egal ob relevant. Bei Platform-heavy Projekten (Home Assistant, Sharkord)... `guide, feature`
- [Rules — Projekt-globale Regeln für alle Agenten](topics/rules.md) — Claude Code lädt Dateien aus .claude/rules/ automatisch in den Kontext jedes Agenten — ohne explizites Read-Tool. Ideal für Regeln die projekt-global gelten: `guide, feature`
- [Black-Box → White-Box Transition](topics/se-blackbox-to-whitebox.md) — Dieses Dokument erklärt die zentrale Methode der Systems-Engineering-Kaskade: den Übergang von einer Black-Box-Anforderung zu einer White-Box-Architektur. `guide, se-cascade`
- [SE-Cascade auf Gemini / Antigravity](topics/se-cascade-gemini.md) — Auf Gemini/Antigravity unterstützt die Umgebung kein natives Subagent-Dispatch-Tool (Agent ist unsupported). Die SE-Cascade (Systems Engineering Kaskade) kann deshalb nicht... `guide, se-cascade`
- [Interface-Management in der SE-Kaskade](topics/se-interface-management.md) — Das Interface-Management ist die kritischste Rolle für funktionierende Rekursion. Wenn Komponente A und B in tieferen Ebenen unabhängig bearbeitet werden, müssen beide wissen,... `guide, se-cascade`
- [MCP-Adapter für die SE-Kaskade](topics/se-mcp-adapters.md) — Dieses Dokument beschreibt das MCP-Adapter-Konzept für Phase 3 der SE-Kaskade. Es ermöglicht den Export von Requirements, Architektur und Traceability in externe Ticket-Systeme. `guide, se-cascade`
- [SE Session Resume — Wiederaufnahme nach Token-Loss](topics/se-resume-session.md) — Lange SE-Kaskaden akkumulieren viele Token im Kontextfenster. Bei Ueberschreitung des Limits terminiert die Session — alle Zwischenergebnisse sind verloren. Eine neue Session... `guide, se-cascade`
- [SE Role Boundaries — Trennung Requirements vs. Architect](topics/se-role-boundaries.md) — Per ISO/IEC 15288 sind Stakeholder Requirements (L1-SH) strikt von System Architecture zu trennen: `guide, se-cascade`
- [SE-Workflow: Die rekursive Systems-Engineering-Kaskade](topics/se-workflow.md) — Dieses Dokument beschreibt den vollständigen Ablauf des fraktalen SE-Workflows in agent-meta. `guide, se-cascade`
- [CI: Provider Context Sync Check](topics/sync-check.md) — Verhindert dass veraltete provider context files (CLAUDE.md, AGENTS.md, etc.) in main committed werden. `guide`
- [agent-meta Sync-Konzept](topics/sync-concept.md) — Dieses Dokument beschreibt das Konzept zur Einbindung von agent-meta in konkrete Projekte über ein versioniertes Python-Script und eine Konfigurationsdatei. `guide, feature`
- [Template Gap-Analyse — Stand 2026-04-01](topics/template-gap-analysis.md) — Vergleich zwischen den generischen Templates in agent-meta/agents/ und den instanziierten Agenten in skplugin (Präfix vwf) und skherointroduce (Präfix hi). `guide, feature`
- [Test-Repository Validation](topics/test-repo-validation.md) — Validiert die generierten Agenten-Dateien nach einer Implementierung in einem separaten Test-Repository. `guide`
- [Upgrade Guide — agent-meta auf neue Version aktualisieren](topics/upgrade-guide.md) — Kernregel: Alles in .claude/agents/ wird bei jedem Sync neu generiert. Rollen die aus config['roles'] entfernt wurden, werden automatisch gelöscht. Alles in .claude/3-project/... `guide, setup`

## Plans

> Sortierung: Status-Gruppen **Offen/In Arbeit → Pausiert/Blockiert/Entwurf → Done**, innerhalb der Gruppen neueste zuerst (undatierte am Gruppenende). Quelle: `docs/plans/` + `knowledge/wiki/plans/` (Source of Truth). Dieser Abschnitt katalogisiert **externe Source-of-Truth-Dokumente — kein OKF-Page-Katalog**: die verlinkten Dateien sind keine Wiki-Seiten mit OKF-Frontmatter. Nicht indiziert: `archive/**` (Ausnahme: bereits vor ihrer Archivierung katalogisierte Pläne bleiben gelistet und verweisen auf den Archivpfad), `-status.md`-Begleitdateien, Audits/Reports, Preflight-, Diff-Manifest-, Stacking-, Baseline- sowie reine Verifikations-/Belegdokumente.

### Offen / In Arbeit (45)

- [Testzyklen verkürzen (Perf-PR) Implementation Plan](../../docs/plans/plan-2026-11-28-perf-test-cycles.md) — Status: **geplant** (2026-11-28). `plan`
- [Commands-System Restlücken Implementation Plan](../../docs/plans/plan-2026-11-27-commands-system-gaps.md) — Status: **geplant** (2026-11-27). `plan`
- [Systemaudit & Umsetzungsplan — agent-meta](../../docs/plans/systemaudit-umsetzungsplan-2026-11-25.md) — Status: **unbekannt** (2026-11-25). `plan`
- [Provider-agnostic Sync/Hooks/MCP — Wave 5 Implementation Plan](../../docs/plans/plan-2026-11-23-improvement-wave-5.md) — Status: **APPROVED** (2026-11-23). `plan`
- [T21-Scope-Gap (#1167) Implementation Plan](../../docs/plans/2026-11-23-decision-t21-scope-gap-plan.md) — Status: **geplant** (2026-11-23). `plan`
- [Payload-Attribution (#1210) als Allow-Matching-Quelle für die git-Rolle (#1335) — Implementation Plan](../../docs/plans/2026-11-23-decision-1335-payload-attribution-plan.md) — Status: **geplant** (2026-11-23). `plan`
- [Decision #1329 — Opencode-Worker Shell-Grant Implementation Plan](../../docs/plans/2026-11-23-decision-1329-shell-grant-plan.md) — Status: **geplant** (2026-11-23). `plan`
- [Admin-UI: inerte conventions.issues.* kennzeichnen, issues.language editierbar (#1204) — Implementierungsplan](../../docs/plans/2026-11-23-decision-1204-adminui-plan.md) — Status: **geplant** (2026-11-23). `plan`
- [Worker-Control-Capability (PR B / P12 / E-17) Implementation Plan](../../docs/plans/2026-11-19-worker-control-capability-plan.md) — Status: **APPROVED** (2026-11-19). `plan`
- [Sentinel-Präfix verhindert Allow-Matching für reine gh-Aufrufe — Spec + Plan](../../docs/plans/2026-11-19-sentinel-gh-allow-matching.md) — Status: **APPROVED** (2026-11-19). `plan`
- [#1247 Commit-Trailer gegen konfigurierten Wert prüfen — Spec und Plan](../../docs/plans/2026-11-19-1247-trailer-value-check.md) — Status: **APPROVED** (2026-11-19). `plan`
- [Speech-Mode Embed-Kanal für has_rules:false-Provider — Spec + Plan](../../docs/plans/2026-11-18-1300-speech-mode-embed-channel.md) — Status: **geplant** (2026-11-18). `plan`
- [Batch 3 PR 2 (Guard/Sync) — Addendum Implementation Plan](../../docs/plans/2026-11-16-batch3-pr2-addendum-plan.md) — Status: **APPROVED (User, 2026-11-16, "P2 Nachtrag passt")** (2026-11-16). `plan`
- [Rebaseline-Helper Implementation Plan](../../docs/plans/2026-11-15-rebaseline-helper-plan.md) — Status: **geplant** (2026-11-15). `plan`
- [Master-Roadmap — agent-meta (Stand origin/main 6bdc31ec, 2026-11-15)](../../docs/plans/2026-11-15-master-roadmap.md) — Status: **APPROVED (User, 2026-11-19, „E17 approved + Roadmap approved — volle Umsetzung 2.3") — Roadmap** (2026-11-15). `plan`
- [Git-Trailer-Vertrag Implementation Plan](../../docs/plans/2026-11-15-git-trailer-contract-plan.md) — Status: **teilweise umgesetzt (PR #1282)** (2026-11-15). `plan`
- [Bugfix-Batch 3 — Implementation Plan](../../docs/plans/2026-11-14-bugfix-batch-3-plan.md) — Status: **APPROVED (User, 2026-11-16, via "Ja alle 3 in der Reihenfolge" + "P2 Nachtrag passt"; Nachtrag korrigiert PR 2)** (2026-11-14). `plan`
- [Project-Context-Injection Scope — Implementation Plan](../../docs/plans/2026-11-09-project-context-injection-scope-plan.md) — Status: **APPROVED — Approved: 2026-11-09 (User-Freigabe via main_chat)** (2026-11-09). `plan`
- [Orchestrator `mode` × `topology` — Umsetzungsplan (#1190)](../../docs/plans/2026-11-09-orchestrator-mode-topology-plan.md) — Status: **APPROVED** (2026-11-09). `plan`
- [Deklarative Issue-Label-Taxonomie mit steckbaren Tracker-Adaptern (#1188) — Umsetzungsplan](../../docs/plans/2026-11-09-issue-label-taxonomy-plan.md) — Status: **APPROVED** (2026-11-09). `plan`
- [Config-Welle #1187 / #1186 / #1188 / #1181 — Wave-Overview](../../docs/plans/2026-11-09-config-wave-overview.md) — Status: **APPROVED** (2026-11-09). `plan`
- [Projektseitiger Commit-Authority-Grant für Edit-only-Rollen (Issue #1181) — Implementation Plan](../../docs/plans/2026-11-09-commit-authority-grant-plan.md) — Status: **APPROVED** (2026-11-09). `plan`
- [Artifact-Locations-Matrix für alle Artefakt-Klassen (Issue #1186) — Implementation Plan](../../docs/plans/2026-11-09-artifact-locations-matrix-plan.md) — Status: **APPROVED** (2026-11-09). `plan`
- [Tmp-Sink-Pin vs. System-Temp-Root (Issue #1189) — Implementation Plan](../../docs/plans/2026-11-09-1189-tmp-sink-pin-plan.md) — Status: **APPROVED** (2026-11-09). `plan`
- [Fleet-Server F2 (Schreibpfad, Phase 3+4)](../../docs/plans/2026-10-23-fleet-server-f2-plan.md) — Schreibpfad: `fleet.allow-remote-write`-Gate, Bestätigungs-Nonce, optionales Write-Token, `trigger-sync` und `put-config` mit `base_sha256`-Prüfung, Fleet-eigenes Busy-Gate, Abbruch bei Kommentarverlust (`error/comments_lost`). Status: **geplant** (Spec APPROVED 2026-10-29, Rev. 1.5). `plan`
- [Fleet-Server F1 (Read-Only-Dashboard + Config-Ansicht)](../../docs/plans/2026-10-23-fleet-server-f1-plan.md) — Read-only Fleet-Dashboard und Config-Ansicht (Phase 1+2). Status: **geplant** (Spec APPROVED 2026-10-29, Rev. 1.5). `plan`
- [Context Profiles — Phase 2 (Profil `compact`, Config-Optimizer)](../../docs/plans/2026-10-17-context-profiles-phase2-plan.md) — Profil `compact`, Config-Optimizer, Applier und Rolle `meta-optimizer`. Status: **APPROVED**; 2a–2e umgesetzt, 2f gated. #977 `plan`
- [Context Profiles — Phase 0/1](../../docs/plans/2026-10-11-context-profiles-plan.md) — Mess-/Prüfmodule, Active-Set-Konsumenten und Provider-Kanal-Fixes. Status: **geplant**. #977 `plan`
- [Bugfix-Batch 2 (System-Review 2026-10-07)](../../docs/plans/2026-10-07-bugfix-batch-2.md) — Bugfix-Batch aus dem System-Review 2026-10-07. Status: **APPROVED** (2026-10-08). `plan`
- [Bugfix-Wave — 52 Issues, 8 Cluster](../../docs/plans/2026-10-06-bugfix-wave-plan.md) — Wellen-Implementierungsplan mit Task-Zerlegung, Rollen-Tier und Akzeptanzkriterien je Issue-Gruppe. Status: **APPROVED** (2026-10-06). `plan`
- [Literature-Anchored Role Enrichment — O'Reilly Cybersecurity Month 2026](../../docs/plans/2026-10-04-oreilly-cybersecurity-2026-role-enrichment.md) — Security-Belege aus 19 O'Reilly-Bänden für 4 primäre und 6 sekundäre Rollen. Status: **geplant** (Plan ohne Done-Marke). `plan`
- [Priorisierter Issue-Backlog — Ausführungsplan](../../docs/plans/2026-10-04-prioritized-issue-backlog-plan.md) — Priorisierte Ausführungsreihenfolge des Issue-Backlogs inkl. Aufwandsschätzung. Status: **proposed** (2026-10-04). `plan`
- [Admin-UI + Project-Level `surface-version` Gap Closure](../../docs/plans/2026-10-03-admin-ui-opencode-surface-plan.md) — Schließt G1–G5 für Opencode `surface-version: v2` (Resolver, Server-Validierung, Admin-UI). Status: **geplant** (Amendment APPROVED 2026-10-03). `plan`
- [Bugfix Block #744 / #749 / #750](../../docs/plans/2026-09-15-bugfix-block-744-749-750.md) — Bugfix-Block für drei Issues. Status: **planned** (Spec APPROVED 2026-09-15; commit/push vom Nutzer zurückgehalten). `plan`
- [Framework-Support für `reference_standards`](../../docs/plans/2026-09-15-reference-standards.md) — Optionales Frontmatter-Feld `reference_standards`: Erkennung, Validierung, provider-agnostisches Stripping. Status: **geplant** (Spec APPROVED 2026-09-15). `plan`
- [Context-File Modes (Phase 1 / Phase 2)](../../docs/plans/2026-09-13-context-file-modes.md) — Kontext-Topologie, Adapter-Registry und Per-Provider-Render. Status: **Phase 1 done, Phase 2 geplant/zurückgestellt** (2026-09-14). `plan`
- [Literature-Anchored Agent Improvements (#769–#780)](../../docs/plans/2026-09-12-literature-anchored-agent-improvements-plan.md) — Triage und Implementierungsplan für 243 Literatur-Vorschläge über 9 Rollengruppen. Status: **geplant** (Design-Gates D1–D9 bestätigt 2026-09-13). `plan`
- [Agent-Eval-Plan v2 (#523)](../../docs/plans/2026-09-06-issue-523-agent-eval-plan-v2.md) — promptfoo-basiertes Agent-Eval-Framework, Restscope R1–R8. Status: **geplant** (wartet auf erneuten Concept-Review). #523 `plan`
- [Consolidated Backlog Roadmap P0–P4 (#674)](../../docs/plans/2026-09-05-issue-674-roadmap.md) — Ausführungsreihenfolge für 55 Backlog-Items in 8 priorisierten Batches. Status: **proposed**. #674 `plan`
- [Phase-I #896 — Admin-UI Startmodus local/network](plans/am-phase-i-896-admin-ui-startmodus.md) — Explizite Modi `local`/`network`, nicht persistiertes Zufalls-Token, Port-Matrix 7420/8765/9090, Firewall/Sicherheit. Status: **geplant** (W7-Bundle, APPROVED-Concept 20.11.). #896 `plan`
- [CI- und Test-Verbesserungsplan](../../docs/plans/ci-test-improvement-plan.md) — CI-/Test-Verbesserungsplan (Revision 2): Workflows, Testsuite, Hooks und Repo-Settings. Status: **APPROVED** (2026-10-29). `plan`
- [Plan: Issue #540 — Context-File-Overhead-Kompression](../../docs/plans/issue-540-context-compression.md) — Kompression des Kontextdatei-Overheads. Status: **geplant**. #540, #192, #457 `plan`
- [admin-server.py Split — Backlog](../../docs/plans/admin-server-split-backlog.md) — Backlog-Eintrag für den Split von `scripts/admin-server.py` (~5330 Zeilen) nach dem `scripts/lib`-Muster. Status: **open**. `plan`
- [Plan: Issue #456 – Admin UI Remote Access](plans/am-issue-456-remote-admin-auth.md) — Konfigurierbarer Bind-Host, Token-Auth und Host-Allowlist für den Admin-UI-Server (8 Schritte). Status: **planned** (2026-08-10). #456 `plan`
- [Plan: Planner-Pipeline-Integration — 3 Bugs](plans/am-fix-planner-pipeline-ghost-entries.md) — Fix für Ghost-Entries, `plan_ref`-Validierung und deklarative Planner↔Pipeline-Kopplung via `produces` (5 Schritte). Status: **planned** (2026-08-10). `plan`

### Pausiert / Blockiert / Entwurf (8)

- [Arbeitsplan Bug-Backlog (Draft)](../../docs/plans/2026-11-16-bug-backlog-working-plan.md) — Status: **DRAFT** (2026-11-16). `plan`
- [Intent-Routing-Tabelle — Modernisierung (Konzept + Plan)](../../docs/plans/2026-11-14-intent-routing-table-plan.md) — Status: **DRAFT** (2026-11-14). `plan`
- [Audit Top-5 Abarbeitung — Ausführungsplan](../../docs/plans/2026-11-14-audit-top5-execution-plan.md) — Status: **DRAFT** (2026-11-14). `plan`
- [Agent-Verbesserungsschleife (alle Rollen) — Analyse und Implementation Plan](../../docs/plans/2026-11-14-agent-improvement-loop-plan.md) — Status: **DRAFT** (2026-11-14). `plan`
- [Welle 4 — Fortsetzungsplan (Tracking)](../../docs/plans/2026-10-30-wave-4-continuation-plan.md) — Tracking der offenen Welle-4-Punkte (Test-Hygiene) mit Ist-Stand, nächster Aktion und Gate. Status: **Entwurf**. #945, #1050, #1051, #971, #192 `plan`
- [Admin-UI Network-Mode + Status #899/#855](../../docs/plans/2026-10-07-admin-ui-network-and-manager-plan.md) — Kombinierte Spec + Implementierungsplan für Network-Mode und Manager. Status: **DRAFT** (wartet auf Nutzerfreigabe). #897, #896 `plan`
- [Design: Vereinheitlichter Plugin-Katalog](../../docs/plans/2026-09-05-plugin-catalog-unification.md) — Zusammenführung von External-Tools- und MCP-Registry zu einem Plugin-Katalog. Status: **DRAFT** (wartet auf User-Review). `plan`
- [Phase-I #681 — Liveness Verification (ENTSCHEIDUNGSGATE I-N7)](plans/am-phase-i-681-liveness-verification.md) — I-N7-unabhängige Content-Spezifikation (6 AKs) + Decision Gate; keine Ablageort-/Schwellwert-Wahl. Status: **BLOCKED — User-Entscheidung I-N7** (W7-Bundle, APPROVED-Concept 20.11.). #681 `plan`

### Done (23)

- [Admin-UI Setup-Modus Implementation Plan](../../docs/plans/archive/plan-2026-11-28-admin-setup-mode.md) — Status: **erledigt** (2026-11-28). `plan`
- [System-Audit-Remediation 2026-11-06](../../docs/plans/2026-11-06-system-audit-remediation-plan.md) — Remediation der Audit-Gruppen G1–G7. Status: **done (Ledger stale; #1155 nur teilweise, Folge-Issue offen)** — Fixes in CHANGELOG 2.0.0-beta.8. #1151, #1154/#1155, #1157–#1161 `plan`
- [Orchestrator-Topologie P3 (Multi-Instanz)](../../docs/plans/archive/2026-11-04-orchestrator-topology-p3-plan.md) — `max-instances`, `singleton` und Multi-Instanz-Identität. Status: **done** (2026-11-05, PR #1133), archiviert. #1077 `plan`
- [Orchestrator-Topologie v1 (P0–P2 + P4)](../../docs/plans/archive/2026-11-04-orchestrator-topology-v1-plan.md) — Topologie-Achse, Resolver und Konsistenz-Checks. Status: **done** (2026-11-04, Merge `44f39ebc`), archiviert. #1077 `plan`
- [Bug Batch Implementation Plan](../../docs/plans/archive/2026-10-31-bug-batch-plan.md) — 22 Batch-Issues in 9 gemergten PRs (#1071–#1095). Status: **done** (2026-11-04), archiviert. `plan`
- [Test Environments Implementation Plan](../../docs/plans/archive/2026-10-31-test-environments-plan.md) — Deklarierbare Test-Umgebungen (lokal/remote/both) mit Remote-Freigabeprotokoll. Status: **done** (2026-11-01), archiviert. `plan`
- [Release Checklist Implementation Plan](../../docs/plans/archive/2026-10-31-release-checklist-plan.md) — Strukturierte Release-Checkliste (`mode: off|advisory|strict`). Status: **done** (2026-10-31), archiviert. #1082 `plan`
- [Welle 4 / P1 — Timeout-Contract + Hook-Slice-Isolation](../../docs/plans/archive/2026-10-31-wave-4-p1-timeout-contract-plan.md) — Timeout-Contract und Hook-Slice-Isolation. Status: **done** (2026-10-31, PR #1103), archiviert. `plan`
- [Bugfix-Welle 3 (Rest-Welle)](../../docs/plans/archive/2026-10-29-bugfix-wave-3-plan.md) — Rest-Welle der Bugfixes. Status: **done** (2026-10-30, PRs #1047/#1048), archiviert. `plan`
- [Tmp-Sink-Injektion Implementation Plan](../../docs/plans/archive/2026-10-24-tmp-sink-injection-plan.md) — Tmp-Sink-Injektion für Agenten-Kontexte. Status: **done** (2026-10-24, PR #1023, Nachweis #1024), archiviert. `plan`
- [Opencode v2-Support (Phasen C0–D)](../../docs/plans/archive/2026-10-22-opencode-v2-support-plan.md) — Provider-Support für Opencode v2. Status: **done** (PRs #1011–#1018, Release #1019), archiviert. #1007 `plan`
- [Opencode-Einstiegspunkt (#1006)](../../docs/plans/archive/2026-10-22-opencode-entrypoint-1006-plan.md) — Einstiegspunkt-Plan für Opencode. Status: **done** (PR #1010), archiviert. #1006 `plan`
- [Provider-Audit Gap Closure + Opencode v2 Support](../../docs/plans/2026-09-30-provider-audit-opencode-v2-plan.md) — Provider-Audit-Gap-Closure und Opencode-v2-Support (Phasen C0–D). Status: **done** (2026-10-03, 2.0.0-beta.1, #845) — 77/77 Checkboxen gesetzt. `plan`
- [Dynamic Routing + Template Slimming](../../docs/plans/archive/2026-09-19-dynamic-routing-template-slimming-plan.md) — Dynamisches Routing und Template-Slimming. Status: **done** (PR #833, alle 68 Checkboxen gesetzt), archiviert. `plan`
- [Progress / Ledger System Implementation Plan](../../docs/plans/2026-09-13-progress-ledger-system.md) — Resume-Pfad, maschineller Ledger-Writer mit Drift-Check und zweistufiges Task-Review. Status: **done (Ledger stale)** — umgesetzt laut CHANGELOG 1.2.0-beta.2. `plan`
- [Konfigurierbare Progress-/Checkpoint-Pfade](../../docs/plans/2026-09-13-progress-paths-config.md) — `progress.dir` und `progress.checkpoint-dir` als Projekt-Keys. Status: **done (Ledger stale)** — umgesetzt laut CHANGELOG 1.2.0-beta.2. `plan`
- [Stale Role Cleanup (B1 → B3 → B2)](../../docs/plans/archive/2026-09-13-stale-role-cleanup.md) — Fail-closed-Löschpfad, Managed-Block-Beweis und Admin-UI-Cleanup-Pfad. Status: **done**. `plan`
- [OpenCode Runtime Gate (Problem A)](../../docs/plans/archive/2026-09-13-opencode-runtime-gate.md) — Runtime-Gate für Opencode. Status: **done** (Phase 0 complete; Phase 1 `won't-do`). `plan`
- [Plan — Issue #763: HACS Entity-Namen + Registry-Migration](../../docs/plans/2026-09-12-issue-763-hacs-entity-rules-plan.md) — Englische Entity-Namen via `translation_key` und Entity-Registry-Migration bei Rename. Status: **done** (Commit `019d2985`). #763 `plan`
- [Audit Batch Triage & Implementation Plan #712, #730–#743](../../docs/plans/archive/2026-09-11-audit-batch-730-743-plan.md) — Triage und Umsetzung in Work-Packages WP0–WP7. Status: **done** (PRs #748–#762), archiviert. #712, #730–#743 `plan`
- [Phase 4d SE-Cascade Follow-ups & Design-Artefakte](../../docs/plans/2026-09-06-issue-674-phase4d-followups.md) — Teilumsetzung dokumentiert, Restarbeit als issue-fertige Follow-ups. Status: **done** (Doku). #207, #548, #452, #534, #317, #318 `plan`
- [Phase 4b Harness Dependencies & Follow-ups](../../docs/plans/2026-09-06-issue-674-phase4b-harness-dependencies.md) — Agent-meta-seitige Phase-4b-Arbeit geliefert, Runtime-Teile als Harness-Abhängigkeiten dokumentiert. Status: **done** (Doku). #264–#267, #506, #517 `plan`
- [Neue Provider Codex, ZCode & Kimi Code](../../docs/plans/2026-09-04-provider-codex-zcode.md) — Framework-Support für drei neue Provider. Status: **done** (implementiert 2026-09-04/05). `plan`

## Specs

> Externer Source-of-Truth-Katalog für `docs/specs/` — kein OKF-Page-Katalog: die verlinkten Dateien sind keine Wiki-Seiten mit OKF-Frontmatter. Spiegelt den Aufbau von **Plans**: Gruppierung nach Monat aus dem Dateinamen, innerhalb der Gruppe neueste zuerst, undatierte am Ende.

### 2026-11

- [Testzyklen verkuerzen (Perf-PR) — Spec](../../docs/specs/2026-11-28-perf-test-cycles-spec.md) — Status: **APPROVED (User-Freigabe 2026-11-28)** (2026-11-28). `spec`
- [Admin-UI Setup-Modus — Spec](../../docs/specs/2026-11-28-admin-setup-mode-spec.md) — Status: **APPROVED (User-Freigabe 2026-11-28)** (2026-11-28). `spec`
- [Commands-System Restlücken (REQ-CMD-01..10) — Spec](../../docs/specs/2026-11-27-commands-system-gaps-spec.md) — Status: **APPROVED (2026-11-27)** (2026-11-27). `spec`
- [SE_BASE_DIR single-brace placeholder (#1198) — Spec](../../docs/specs/2026-11-23-se-base-dir-placeholder-1198-spec.md) — Status: **APPROVED** (2026-11-23). `spec`
- [Unknown top-level config keys → WARNING (#1141) — Spec](../../docs/specs/2026-11-23-schema-unknown-keys-warn-1141-spec.md) — Status: **APPROVED** (2026-11-23). `spec`
- [Provider-agnostic Sync/Hooks/MCP — Bundle Wave 5 — Spec](../../docs/specs/2026-11-23-provider-agnostic-sync-hooks-wave-5-spec.md) — Status: **APPROVED (2026-11-23) — Freigabe: User (Hauptsitzung); gibt den Plan frei** (2026-11-23). `spec`
- [Opencode-Worker Shell-Capability Contract (#1329) — Spec](../../docs/specs/2026-11-23-opencode-worker-shell-tool-1329-spec.md) — Status: **APPROVED** (2026-11-23). `spec`
- [Destructive-Gate: user-approval path (#1217) — Spec](../../docs/specs/2026-11-23-destructive-gate-approval-1217-spec.md) — Status: **APPROVED** (2026-11-23). `spec`
- [T21-Scope-Gap (Punkt 4) — Spec](../../docs/specs/2026-11-23-decision-t21-scope-gap-spec.md) — Status: **APPROVED** (2026-11-23). `spec`
- [OpenCode-Orchestrator Dispatch-Form (#1344) — Spec](../../docs/specs/2026-11-23-decision-1344-opencode-dispatch-spec.md) — Status: **APPROVED** (2026-11-23). `spec`
- [Payload-Attribution (#1210) als Allow-Matching-Quelle für die git-Rolle (#1335)](../../docs/specs/2026-11-23-decision-1335-payload-attribution-spec.md) — Status: **APPROVED** (2026-11-23). `spec`
- [Opencode-Worker Shell-Grant Entscheidung (#1329) — Spec](../../docs/specs/2026-11-23-decision-1329-shell-grant-spec.md) — Status: **APPROVED** (2026-11-23). `spec`
- [Doctor-Consistency-Check für unbekannte Tool-Namen (#1323) — Spec](../../docs/specs/2026-11-23-decision-1323-doctor-check-spec.md) — Status: **APPROVED** (2026-11-23). `spec`
- [Admin-UI: inerte conventions.issues.* kennzeichnen, issues.language editierbar machen (#1204)](../../docs/specs/2026-11-23-decision-1204-adminui-conventions-spec.md) — Status: **APPROVED** (2026-11-23). `spec`
- [Entscheidung #1203 — `--label` / `--backup-label` vs. `--labels` — Spec](../../docs/specs/2026-11-23-decision-1203-labels-flags-spec.md) — Status: **APPROVED** (2026-11-23). `spec`
- [Issue-Label-Namespace: plattformkonforme Projektion (#1201) — Spec](../../docs/specs/2026-11-23-decision-1201-label-namespace-spec.md) — Status: **APPROVED** (2026-11-23). `spec`
- [Harness-Live-Test: Destructive-Gate `ask`-Pfad (#1217) — Anleitung](../../docs/specs/2026-11-23-1217-ask-live-test-anleitung.md) — Status: **INSTRUCTIONS-ONLY** (2026-11-23). `spec`
- [Routing-Sprache und Keyword-Hygiene (#779 Rest + #780) — Spec](../../docs/specs/2026-11-11-routing-language-779-780-spec.md) — Status: **APPROVED** (2026-11-22). `spec`
- [REQ-ID-Format (Issue #1167, Phase H Task 19) — Spec](../../docs/specs/2026-11-11-req-id-format-1167-spec.md) — Status: **APPROVED** (2026-11-22). `spec`
- [model_range — Tier-Range-Routing nach Taskgröße (S/M/L/XL) — Spec (Issue #960, Phase H Task 16)](../../docs/specs/2026-11-11-model-range-960-spec.md) — Status: **APPROVED** (2026-11-22). `spec`
- [Evidence Discipline (#1014) — Spec (Issue #1014, Phase H Task 0)](../../docs/specs/2026-11-11-evidence-discipline-1014-spec.md) — Status: **APPROVED** (2026-11-22). `spec`
- [Phase-I-Konzept #896 — Admin-UI Startmodus local/network](../../docs/specs/2026-11-20-phase-i-896-concept.md) — Status: **APPROVED** (2026-11-20). `spec`
- [Phase-I-Konzept #681 — Liveness Verification für langlebige Subagent-Dispatches](../../docs/specs/2026-11-20-phase-i-681-concept.md) — Status: **APPROVED** (2026-11-20). `spec`
- [Phase-I-Konzept — SE-Kaskaden-Standardisierung / Rest-Arbeit (#339)](../../docs/specs/2026-11-20-phase-i-339-concept.md) — Status: **APPROVED** (2026-11-20). `spec`
- [Kinder-Addendum Phase F (#1201/#1202) — Spec (Roadmap PR 3.5 / P20, Task 0)](../../docs/specs/2026-11-20-phase-f-children-addendum-spec.md) — Status: **APPROVED (User, 2026-11-21, direkt freigegeben ohne Review)** (2026-11-20). `spec`
- [P10 — Orchestration-Checks (PR 0.3 / E-05) — Spec](../../docs/specs/2026-11-20-p10-orchestration-checks-spec.md) — Status: **APPROVED (User, 2026-11-19, Roadmap approved — E-05; Spec nachgereicht durch Orchestrator, keine neue Entscheidung)** (2026-11-20). `spec`
- [Intent-Routing-Tabelle — Spec (Roadmap PR 0.6 / P25)](../../docs/specs/2026-11-20-intent-routing-spec.md) — Status: **APPROVED** (2026-11-20). `spec`
- [Artifact-Mode-Gating — Spec (Roadmap PR 3.4 / P18 / #1209, E-T7)](../../docs/specs/2026-11-20-artifact-mode-gating-spec.md) — Status: **APPROVED (User, 2026-11-21, direkt freigegeben ohne Review)** (2026-11-20). `spec`
- [Agent-Verbesserungsschleife Batch 0 — Mess-CLI, Rubrik-Lint, Ratsche, Sektionsschema](../../docs/specs/2026-11-20-agent-improvement-loop-batch0-spec.md) — Status: **APPROVED** (2026-11-20). `spec`
- [Worker-Control-Capability (PR B / P12 / E-17) — Spec](../../docs/specs/2026-11-19-worker-control-capability-spec.md) — Status: **APPROVED** (2026-11-19). `spec`
- [Temp-Root-Determinismus und ReqogniLoom-Doppel-Einbindung — Spec](../../docs/specs/2026-11-16-temp-root-and-reqogniloom-duplicate-spec.md) — Status: **APPROVED (Nutzer, 2026-11-16)** (2026-11-16). `spec`
- [Rebaseline-Helper — Spec](../../docs/specs/2026-11-15-rebaseline-helper-spec.md) — Status: **APPROVED (Nutzer, 2026-11-16) — Entscheidungen OF-1/5/6 entschieden (Nutzer, 2026-11-16)** (2026-11-15). `spec`
- [Git-Trailer-Vertrag — Spec](../../docs/specs/2026-11-15-git-trailer-contract-spec.md) — Status: **APPROVED (User, 2026-11-15, mit Änderungen: auto_commit-Rollen und Admin-UI im selben PR)** (2026-11-15). `spec`
- [Phase C Sync/Config-Robustheit — Spec](../../docs/specs/2026-11-11-phase-c-sync-config-spec.md) — Status: **APPROVED (User, 2026-11-12)** (2026-11-11). `spec`
- [Einmal-Parse der Hook-Payload (hook_json_get_many) im Orchestrator-Guard](../../docs/specs/2026-11-11-hook-single-parse-spec.md) — Status: **APPROVED** (2026-11-11). `spec`
- [Rollenbindung im Orchestrator-Guard über ein Payload-Feld (Sentinel-Fälschbarkeit)](../../docs/specs/2026-11-11-guard-role-attribution-spec.md) — Status: **APPROVED** (2026-11-11). `spec`
- [ask-Approval-Pfad für destruktive Git-Operationen im Orchestrator-Guard](../../docs/specs/2026-11-11-guard-destructive-ask-spec.md) — Status: **DRAFT** (2026-11-11). `spec`
- [Machbarkeit einer Permission-Regel nur für den git-Agenten (Merge)](../../docs/specs/2026-11-11-git-agent-merge-permission-spec.md) — Status: **DRAFT** (2026-11-11). `spec`
- [Kontext-Token-Reduktion (#1161 Punkt 2) — Full-Profil-Agentverzeichnis nur ohne eigene Agent-Liste](../../docs/specs/2026-11-11-context-token-1161-spec.md) — Status: **APPROVED** (2026-11-11). `spec`
- [Checkpoint-Tracking (#1000) — Spec](../../docs/specs/2026-11-11-1000-checkpoint-tracking-spec.md) — Status: **APPROVED (User, 2026-11-12)** (2026-11-11). `spec`
- [Project-Context-Injection Scope — Spec](../../docs/specs/2026-11-09-project-context-injection-scope-spec.md) — Status: **done — Approved: 2026-11-09 (User-Freigabe via main_chat) — Umsetzung verifiziert 2026-11-20 (PR #1299 MERGED 136f79b1, issue #1187 CLOSED)** (2026-11-09). `spec`
- [Orchestrator `mode` × `topology` — Entscheidungs- und Design-Spec](../../docs/specs/2026-11-09-orchestrator-mode-topology-design.md) — Status: **APPROVED** (2026-11-09). `spec`
- [Issue #1188 — Deklarative Issue-Label-Taxonomie mit steckbaren Tracker-Adaptern — Spec](../../docs/specs/2026-11-09-issue-label-taxonomy-spec.md) — Status: **APPROVED — Approved: 2026-11-09 (User-Freigabe via main_chat)** (2026-11-09). `spec`
- [Projektseitiger Commit-Authority-Grant für Edit-only-Rollen](../../docs/specs/2026-11-09-commit-authority-grant-spec.md) — Status: **APPROVED** (2026-11-09). `spec`
- [Artifact-Locations-Matrix für alle Artefakt-Klassen (Issue #1186) — Spec](../../docs/specs/2026-11-09-artifact-locations-matrix-spec.md) — Status: **done — Approved: 2026-11-09 (User-Freigabe via main_chat)** (2026-11-09). `spec`
- [Tmp-Sink-Pin vs. System-Temp-Root (Issue #1189) — Spec](../../docs/specs/2026-11-08-1189-tmp-sink-pin-vs-system-temp-spec.md) — Status: **done (2026-11-20) — durch den User freigegeben** (2026-11-08). `spec`
- [Review — Spec `SPEC-1189-tmp-sink-pin-vs-system-temp` (Issue #1189)](../../docs/specs/2026-11-08-1189-tmp-sink-pin-vs-system-temp-review.md) — Status: **DRAFT (2026-11-08)** (2026-11-08). `spec`
- [Re-Review-Nachtrag (Rev 3) — Spec `SPEC-1189-tmp-sink-pin-vs-system-temp`](../../docs/specs/2026-11-08-1189-tmp-sink-pin-vs-system-temp-rereview2.md) — Status: **DRAFT (2026-11-08)** (2026-11-08). `spec`
- [Re-Review — Spec `SPEC-1189-tmp-sink-pin-vs-system-temp` (Issue #1189), Revision 2](../../docs/specs/2026-11-08-1189-tmp-sink-pin-vs-system-temp-rereview.md) — Status: **DRAFT (2026-11-08)** (2026-11-08). `spec`
- [Freigabe-Vermerk (Rev 4) — `SPEC-1189-tmp-sink-pin-vs-system-temp`](../../docs/specs/2026-11-08-1189-tmp-sink-pin-vs-system-temp-approval-note.md) — Status: **DRAFT** (2026-11-08). `spec`
- [System-Audit-Remediation 2026-11-06 — Spec](../../docs/specs/2026-11-06-system-audit-remediation-spec.md) — Status: **APPROVED (2026-11-06)** (2026-11-06). `spec`
- [Orchestrator-Topologie konfigurierbar — Spec](../../docs/specs/2026-11-04-orchestrator-topology-spec.md) — Status: **done (2026-11-20) — Umsetzung verifiziert 2026-11-20 (PRs #1130 44f39ebc, #1133 b820acf2, issue #1077 CLOSED)** (2026-11-04). `spec`
- [Orchestrator-Topologie konfigurierbar (primary \| subagent \| hybrid) — Systemdesign](../../docs/specs/2026-11-03-orchestrator-topology-design.md) — Status: **Entwurf** (2026-11-03). `spec`

### 2026-10

- [Test-Umgebungen (lokal/remote) pro Projekt mit Remote-Freigabemodell](../../docs/specs/2026-10-31-test-environments-spec.md) — Status: **done** (2026-10-31). `spec`
- [Strukturierte Release-Checkliste (off\|advisory\|strict) mit Dry-Check](../../docs/specs/2026-10-31-release-checklist-spec.md) — Status: **done** (2026-10-31). `spec`
- [Test-Hygiene #945 (Wave 4) — Spec](../../docs/specs/2026-10-30-test-hygiene-945-design.md) — Status: **APPROVED (2026-10-31)** (2026-10-30). `spec`
- [Bugfix-Welle 3 — Spec (Rest-Welle)](../../docs/specs/2026-10-29-bugfix-wave-3-spec.md) — Status: **done (2026-10-29) — Umsetzung verifiziert 2026-11-20 (PRs #1047 6f52326a, #1048 3294c7e5 MERGED)** (2026-10-29). `spec`
- [Tmp-Sink-Injektion — Spec](../../docs/specs/2026-10-24-tmp-sink-injection-spec.md) — Status: **done (2026-10-24) — Umsetzung verifiziert 2026-11-20 (PR #1023 MERGED f9e3f3e5)** (2026-10-24). `spec`
- [Fleet-Server (Phasen 1-4) — Read-Only-Dashboard, Config-Ansicht, Remote-Sync-Trigger, Remote-Config-Edit](../../docs/specs/2026-10-23-fleet-server-spec.md) — Status: **APPROVED (2026-10-29)** (2026-10-23). `spec`
- [Opencode v2-Support Phasen B-D (Config-Keys, Permissions/MCP/Gate-Plugin, Agent-Frontmatter nativ)](../../docs/specs/2026-10-22-opencode-v2-support-spec.md) — Status: **done** (2026-10-22). `spec`
- [Opencode-Einstiegspunkt (#1006) — mode primary + default_agent auch auf v1, Gate-Kopplung, Managed-Merge](../../docs/specs/2026-10-22-opencode-entrypoint-1006-spec.md) — Status: **done** (2026-10-22). `spec`
- [PR-Templates (generic / platform / project, mit Variablen) — Feature-Spezifikation](../../docs/specs/2026-10-11-pr-templates-spec.md) — Status: **DRAFT** (2026-10-11). `spec`
- [Context Profiles (full/compact) — token-effiziente Kontextartefakte für alle 9 Provider](../../docs/specs/2026-10-11-context-profiles-spec.md) — Status: **APPROVED** (2026-10-11). `spec`
- [SE-Kaskaden-Standardisierung — se-housekeeper & Rest-Arbeit (#339)](../../docs/specs/2026-10-07-339-se-housekeeper-standardization.md) — Status: **APPROVED** (2026-10-07). `spec`
- [Concept-Review — SPEC-339-SE-HOUSEKEEPER-2026-10-07](../../docs/specs/2026-10-07-339-se-housekeeper-standardization-review.md) — Status: **—** (2026-10-07). `spec`
- [Copilot subagent-dispatch capability correction — Mini-Spec](../../docs/specs/2026-10-06-855-copilot-subagent-capability.md) — Status: **APPROVED** (2026-10-06). `spec`
- [Spec Review — Copilot Subagent-Dispatch Capability Correction](../../docs/specs/2026-10-06-855-copilot-subagent-capability-review.md) — Status: **—** (2026-10-06). `spec`
- [Mammouth Provider Fixes — model-format, settings_file, mcp-config — Mini-Spec](../../docs/specs/2026-10-06-852-mammouth-provider-fixes.md) — Status: **APPROVED** (2026-10-06). `spec`
- [Concept-Review — Mammouth Provider Fixes (#852/#853/#857)](../../docs/specs/2026-10-06-852-mammouth-provider-fixes-review.md) — Status: **—** (2026-10-06). `spec`
- [Compress Generated Root Context (AGENTS.md/CLAUDE.md) — Technical Specification](../../docs/specs/2026-10-06-844-compress-root-context.md) — Status: **APPROVED** (2026-10-06). `spec`
- [Spec-Review — Compress Generated Root Context (#844)](../../docs/specs/2026-10-06-844-compress-root-context-review.md) — Status: **—** (2026-10-06). `spec`
- [Post-Render Verification Stage — Mini-Spec / Design Note](../../docs/specs/2026-10-05-838-post-render-verification.md) — Status: **proposed** (2026-10-05). `spec`
- [Review — SPEC-838-POST-RENDER-VERIFICATION-2026-10-05](../../docs/specs/2026-10-05-838-post-render-verification-review.md) — Status: **—** (2026-10-05). `spec`
- [Admin-UI + Project-Level `surface-version` Gap Closure — Spec Amendment](../../docs/specs/2026-10-03-admin-ui-opencode-surface-amendment.md) — Status: **APPROVED (2026-10-03)** (2026-10-03). `spec`

### 2026-09

- [Provider-Audit Gap Closure + Opencode v2 Support — Spec](../../docs/specs/2026-09-30-provider-audit-opencode-v2.md) — Status: **APPROVED (2026-10-01)** (2026-09-30). `spec`
- [Review — Provider-Audit Gap Closure + Opencode v2 Support (Spec + Design)](../../docs/specs/2026-09-30-provider-audit-opencode-v2-review.md) — Status: **—** (2026-09-30). `spec`
- [Provider-Audit Gap Closure + Opencode v2 Support — System Design](../../docs/specs/2026-09-30-provider-audit-opencode-v2-design.md) — Status: **Entwurf** (2026-09-30). `spec`
- [Amendment Step-1 Review — Provider-Audit Gap Closure + Opencode v2](../../docs/specs/2026-09-30-provider-audit-opencode-v2-amendment-step1-review.md) — Status: **—** (2026-09-30). `spec`
- [Dynamic Routing + Template Slimming — Spec](../../docs/specs/2026-09-19-dynamic-routing-template-slimming.md) — Status: **done (2026-09-19) — Umsetzung verifiziert 2026-11-20 (PR #833 MERGED 3c46920a)** (2026-09-19). `spec`
- [Review — Spec `2026-09-19-dynamic-routing-template-slimming.md`](../../docs/specs/2026-09-19-dynamic-routing-template-slimming-review.md) — Status: **—** (2026-09-19). `spec`
- [Re-Review — Spec `2026-09-19-dynamic-routing-template-slimming.md` (Revision 2)](../../docs/specs/2026-09-19-dynamic-routing-template-slimming-rereview.md) — Status: **—** (2026-09-19). `spec`
- [Finales Re-Review — Spec `2026-09-19-dynamic-routing-template-slimming.md` (Revision 3)](../../docs/specs/2026-09-19-dynamic-routing-template-slimming-final-rereview.md) — Status: **GESCHLOSSEN** (2026-09-19). `spec`
- [Reference Standards — Spec Review (independent critic)](../../docs/specs/2026-09-15-reference-standards-review.md) — Status: **APPROVED** (2026-09-15). `spec`
- [Framework-Support für das Agent-Frontmatter-Feld `reference_standards`](../../docs/specs/2026-09-15-reference-standards-design.md) — Status: **APPROVED** (2026-09-15). `spec`
- [Bugfix Block — Release-Gate Artifact-Config Path (#744), Plugin-Catalog ProjectAtlas Entry (#749), Generated MCP Block Source Reference (#750)](../../docs/specs/2026-09-15-bugfix-block-744-749-750-design.md) — Status: **APPROVED** (2026-09-15). `spec`
- [Stale Role Cleanup — System Design](../../docs/specs/2026-09-13-stale-role-cleanup-system-design.md) — Status: **Entwurf** (2026-09-13). `spec`
- [Stale Role Cleanup — Spec Review (independent critic)](../../docs/specs/2026-09-13-stale-role-cleanup-review.md) — Status: **APPROVED** (2026-09-13). `spec`
- [Stale Role Cleanup — Spec Re-Review (independent critic)](../../docs/specs/2026-09-13-stale-role-cleanup-rereview.md) — Status: **APPROVED** (2026-09-13). `spec`
- [Stale Role Cleanup — Technical Specification](../../docs/specs/2026-09-13-stale-role-cleanup-design.md) — Status: **APPROVED** (2026-09-13). `spec`
- [Configurable Progress / Checkpoint Paths](../../docs/specs/2026-09-13-progress-paths-config-design.md) — Status: **APPROVED** (2026-09-13). `spec`
- [Progress / Ledger System Design](../../docs/specs/2026-09-13-progress-ledger-system-design.md) — Status: **APPROVED** (2026-09-13). `spec`
- [OpenCode Runtime Gate — System Design (Problem A)](../../docs/specs/2026-09-13-opencode-runtime-gate-system-design.md) — Status: **Entwurf** (2026-09-13). `spec`
- [OpenCode Runtime Gate (Problem A) — Spec Review (independent critic)](../../docs/specs/2026-09-13-opencode-runtime-gate-review.md) — Status: **APPROVED** (2026-09-13). `spec`
- [OpenCode Runtime Gate (Problem A) — Spec Re-Review (iteration 2)](../../docs/specs/2026-09-13-opencode-runtime-gate-review-2.md) — Status: **APPROVED** (2026-09-13). `spec`
- [OpenCode Runtime Gate (Problem A) — Technical Specification](../../docs/specs/2026-09-13-opencode-runtime-gate-design.md) — Status: **APPROVED** (2026-09-13). `spec`
- [Context-File Modes — System Design](../../docs/specs/2026-09-13-context-file-modes-system-design.md) — Status: **Entwurf** (2026-09-13). `spec`
- [Context-File Modes (unified / per-provider) — Spec Review (independent critic)](../../docs/specs/2026-09-13-context-file-modes-review.md) — Status: **APPROVED** (2026-09-13). `spec`
- [Context-File Modes — Spec Re-Review (independent critic, iteration 2)](../../docs/specs/2026-09-13-context-file-modes-rereview.md) — Status: **APPROVED** (2026-09-13). `spec`
- [Context-File Modes (unified / per-provider) — Technical Specification](../../docs/specs/2026-09-13-context-file-modes-design.md) — Status: **APPROVED** (2026-09-13). `spec`

### ohne Datum

- [auto_commit Commit-Authority vs. tatsächliche Permissions — Spec](../../docs/specs/767-auto-commit-permission-authority.md) — Status: **Entwurf**. `spec`

## Sources (Session Conclusions)

- [Erkenntnisse — 10. Mai 2026](sources/2026-05-10-session.md) — Framework Health-Check + Visualisierungs-System Fix. Das Viz-Event-Logging war konfiguriert (viz: enabled: true, mode: full), aber .agent-meta/viz/events.jsonl blieb leer.... `session, conclusion`
- [Erkenntnisse — 23. Mai 2026](sources/2026-05-23-session.md) — Vollständige Entwicklung und Dokumentation der Systems Engineering (SE) Agenten-Kaskade in agent-meta. Alle 6 SE-Agenten-Templates wurden inhaltlich massiv erweitert, JSON... `session, conclusion`
- [Erkenntnisse — 27. Mai 2026](sources/2026-05-27-session.md) — In dieser Session wurden kritische Formatierungs- und Kompatibilitätsprobleme in den agent-meta Konfigurationen behoben. Durch die Korrektur eines Nesting-Bugs in... `session, conclusion`
- [Erkenntnisse — 12. Juni 2026](sources/2026-06-12-session.md) — Massive Fehlerquellen-Eliminations-Session auf fix/open-issues-orchestrator-improvements. Zehn große Änderungen durchgeführt: Root-Cause-Bug in PAL-Engine behoben... `session, conclusion`
- [Erkenntnisse — 27. Juni 2026](sources/2026-06-27-session.md) — Feature-Implementierung "A2A Anti-Re-Delegation Gates" auf Branch feat/a2a-anti-re-delegation. Zwei Defekte aus einem Ziel-Repo gefixt: (1) Spec-Dump im Handoff — payload.t... `session, conclusion`
- [Session-Erkenntnisse — 2026-07-01](sources/2026-07-01-session.md) — Branch: feat/prompt-modernization-poc Commits: 42963fe, 139eab7, 3e19c9b, 837587b (4 Commits) Fokus: Prompt-Modernisierung Debug & HITL-Deadlock-Fix `session, conclusion`
