# Framework-Referenz

> Aus dem README ausgelagerte Referenzabschnitte (Stand 2.0.0-beta.21). Quelle der Wahrheit bleibt der Code
> (`agents/1-generic/*.md`-Frontmatter, `config/role-defaults.yaml`, `scripts/lib/`). Die Roster-Tabellen
> werden mit `python3 scripts/gen_role_catalog.py` generiert — bei Abweichung gilt der Code.
>
> Verwandte Dokumente: [Quality Pipelines](quality-pipelines.md), [Reflection-Loops](reflection-loops.md),
> [Agenten-Mindmap](../agent-mindmap.md), [SE-Kaskade](../se-cascade/se-workflow.md),
> [.gitignore-Konfiguration](features/sync-concept.md#gitignore-konfiguration).

## Inhalt

1. Agenten-Roster
2. Verzeichnisstruktur
3. Orchestrator-Status und Progress-Snapshot
4. Commit-Authority nach Capability-Klasse
5. Synchronisations- und SE-Variablen
6. README-Struktur-Standard (`readme:`)
7. Routing-Sprache und Keywords

---

## 1. Agenten-Roster

Tier = `model` aus `config/role-defaults.yaml`. Die Provider-Experten `claude-`, `gemini-`, `opencode-`,
`continue-` und `copilot-expert` teilen sich das Template `agents/1-generic/provider-expert.md`
(eine Version); `mammouth-expert` hat eine eigene Datei. Beschreibung = `short_desc`/`description` der Rolle.

<!-- BEGIN GENERATED ROLE CATALOG -->
### Generische Agenten (89)

| Agent | Tier | Version | Beschreibung |
|-------|------|---------|--------------|
| **accessibility-specialist** | balanced | 1.0.0 | WCAG 2.1/2.2 Compliance-Audit, ARIA-Checks, Keyboard-Navigation, Screenreader... |
| **agent-meta-manager** | fast | 2.5.0 | agent-meta verwalten: Upgrade, Sync, Feedback, projektspezifische Agenten anl... |
| **agent-meta-scout** | fast | 1.5.2 | Claude-Ökosystem scouten: neue Skills, Rollen, Rules und Patterns entdecken |
| **ai-governance-engineer** | powerful | 1.0.3 | Modellrisiko-Governance (Risikoklassifikation, Model Card, Bias, EU AI Act/NIST RMF, De... |
| **ai-observability-engineer** | balanced | 1.0.3 | Agenten-spezifische SLIs (Task Success, Reasoning Quality, Approval Rate, Kosten/Drift) |
| **ai-security-guardian** | powerful | 1.5.3 | KI-spezifische Sicherheitsrisiken: halluzinierte Deps, fabrizierte IAM, unsichere Defaults |
| **api-specialist** | balanced | 1.8.2 | OpenAPI/Contract-First API Design, Schnittstellen-Spezifikationen. |
| **app-lifecycle-governor** | balanced | 1.5.2 | App-Lifecycle-Governance: Ownership, SLA, Data-Classification, Deprecation |
| **backend-reviewer** | balanced | 1.4.2 | Backend-Domain-Review: API-Contracts, Silent Failures, Concurrency, Middleware-Ketten. |
| **bug-feature-analyzer** | fast | 1.8.0 | Issue-Triage: Eingehende Bug-Meldungen und Feature-Requests analysieren und k... |
| **chaos-engineer** | balanced | 1.0.2 | Failure injection with hypothesis, steady-state and kill switch — never production by d... |
| **claude-expert** | powerful | 1.5.1 | Absoluter Analyse-Experte für die Plattform Claude Code: Funktionsweise, Konf... |
| **code-reviewer** | powerful | 1.9.9 | Clean Code Gatekeeper: Blast-Radius-Analyse, SOLID/DRY Prüfung, Code-Qualität... |
| **concept-architect** | powerful | 1.5.0 | Systemdesign für komplexe Änderungen: Komponenten, Schnittstellen, Trade-offs |
| **concept-reviewer** | powerful | 1.11.0 | Konzept-Critic: reviewt Design-Docs und Konzepte auf Vollständigkeit, Logik, ... |
| **concept-specifier** | balanced | 1.7.0 | Technische Spezifikationen aus Anforderungen und Codebase-Kontext — implementiert nicht |
| **context-engineer** | balanced | 1.0.0 | Context budget: instruction hierarchy, compaction, what enters the window and what does... |
| **continue-expert** | powerful | 1.5.1 | Absoluter Analyse-Experte für die Plattform Continue: Funktionsweise, Konfigu... |
| **control-framework-assessor** | powerful | 1.2.0 | Assesses governance, risk and control processes against a named framework (COSO... |
| **copilot-expert** | powerful | 1.5.1 | Absoluter Analyse-Experte für die Plattform GitHub Copilot: Funktionsweise, K... |
| **copyeditor** | balanced | 1.0.0 | Lektorat: Stil, Satzbau, Wortwiederholungen, roter Faden, inhaltliche Konsistenz. |
| **data-engineer** | balanced | 1.0.0 | ETL/ELT-Pipelines, Schema-Migration (Datenebene), Data-Quality-Checks, Lineag... |
| **database-engineer** | powerful | 1.4.3 | Relationales Schema-Design, Datenbank-Migrationen, Query-Optimierung und Inde... |
| **database-reviewer** | powerful | 1.5.2 | Datenbank-Domain-Review: Migration-Safety, N+1, Injection-Vektoren, Indexing, Transakti... |
| **dependency-auditor** | balanced | 1.8.2 | Supply-Chain-Hygiene: SBOM-Analyse, Lizenz-Kompatibilität, Version-Drift und ... |
| **design-system-architect** | balanced | 1.0.0 | Design-System-Schema → echte Token-Artefakte, Farbharmonie, Variant-Contracts. |
| **developer** | balanced | 4.12.0 | Feature-Implementierung und Bugfixes |
| **devops-engineer** | fast | 1.8.3 | CI/CD, Infrastructure as Code, Kubernetes, Observability. |
| **docker** | fast | 1.10.1 | Dev-Stack verwalten, Test-Stack starten, Binary-Management, Dockerfiles erste... |
| **documenter** | fast | 1.11.4 | CODEBASE_OVERVIEW, ARCHITECTURE, README, Erkenntnisse pflegen |
| **e2e-tester** | balanced | 1.7.3 | E2E-Tests, visuelle Regression und Accessibility-Audits via Playwright |
| **effort-estimator** | fast | 1.4.1 | Schätzt Aufwände für Entwicklungsaufgaben basierend auf Task-Typ und LLM-Kali... |
| **explorer** | fast | 1.6.0 | Codebase-Recherche, Dependency- und Impact-Mapping, Datei- und Symbol-Suche (read-o... |
| **export-manager** | fast | 1.6.1 | Target-agnostischer Output-Router: Markdown, Confluence, Jira-Xray, Notion. |
| **feedback** | nano | 1.8.2 | Projekt-Feedback standardisieren: Bugs, Features, Verbesserungen als GitHub I... |
| **fraud-risk-assessor** | powerful | 1.1.0 | Assesses occupational fraud risk and appraises the anti-fraud program across det... |
| **frontend-component-engineer** | balanced | 1.0.0 | Screen-Spec + Token-Contract → produktionsreife UI-Komponenten. |
| **frontend-reviewer** | balanced | 1.4.2 | Frontend-Domain-Review: Komponenten, State, SSR/Hydration, Browser-APIs, Render-Perform... |
| **gemini-expert** | balanced | 1.5.1 | Absoluter Analyse-Experte für die Plattform Gemini (Antigravity): Funktionswe... |
| **git** | nano | 2.3.2 | Commits, Branches, Tags, Push/Pull und alle Git-Operationen |
| **ideation** | balanced | 1.17.0 | Neue Ideen explorieren, Vision schärfen, Übergabe an requirements |
| **incident-responder** | balanced | 1.6.4 | Live-Incident-Koordination: korreliert Logs und Metriken, führt Runbook-Schri... |
| **intern-developer** | nano | 1.2.1 | [EASTER EGG / GAG] Der übereifrige Praktikant |
| **junior-developer** | fast | 1.9.0 | Triviale Code-Änderungen (kein Architektur-Impact) |
| **knowledge-curator** | balanced | 1.4.3 | Strategische Knowledge-Engine-Steuerung: Schema-Evolution, Wiki-Strukturierun... |
| **knowledge-gardener** | nano | 1.4.2 | Kleinteilige Wiki-Pflege: Links reparieren, Tags harmonisieren, Frontmatter e... |
| **knowledge-indexer** | nano | 1.4.2 | Pflegt index.md (Content-Katalog, OKF §6) und log.md (Chronologisches Event-L... |
| **knowledge-ingestor** | balanced | 1.6.3 | Sources einlesen, Key Information extrahieren, Wiki-Seiten erstellen/ aktuali... |
| **knowledge-linter** | fast | 1.3.2 | Wiki-Gesundheitscheck: Widersprüche, Orphans, veraltete Claims, kaputte Links... |
| **knowledge-migrator** | balanced | 1.5.4 | Vorhandene Projektinhalte aufräumen und OKF-konform ins Knowledge Wiki migrieren |
| **knowledge-querier** | fast | 1.5.3 | Fragen gegen das Knowledge Wiki beantworten |
| **llm-evaluator** | powerful | 1.0.3 | Misst Modell-/Agenten-Output gegen Golden Dataset (Rubriken, LLM-as-judge, Regressions-... |
| **log-analyzer** | fast | 1.7.0 | System- und Applikations-Logs analysieren: Frequency-Clustering, Severity-Kla... |
| **mammouth-expert** | balanced | 2.0.1 | Absoluter Analyse-Experte für die Plattform Mammouth Code: Funktionsweise, Ko... |
| **memory-architect** | balanced | 1.0.0 | Agent memory architecture: consolidation, retrieval quality, forgetting, write/read sep... |
| **meta-doctor** | fast | 1.0.0 | Diagnoses the agent-meta installation (reports only to the tmp-sink) |
| **meta-feedback** | fast | 2.8.0 | Verbesserungsvorschläge für agent-meta als GitHub Issues einreichen |
| **meta-optimizer** | balanced | 1.0.0 | Proposes compact project-config variants (proposal only) |
| **opencode-expert** | balanced | 1.5.1 | Absoluter Analyse-Experte für die Plattform Opencode: Funktionsweise, Konfigu... |
| **openscad-developer** | balanced | 1.6.0 | Parametrische 3D-Modelle in OpenSCAD generieren, Render-Inspect-Refine via MC... |
| **orchestrator** | balanced | 8.28.0 | Einstiegspunkt für alle Entwicklungsaufgaben |
| **performance-optimizer** | powerful | 1.8.1 | Big-O Bottleneck-Identifikation und datengetriebene Performance-Optimierung. |
| **planner** | balanced | 1.11.0 | Umsetzungsplanung |
| **plugin-lifecycle-manager** | fast | 1.0.0 | Plugin lifecycle: status, plan, provision, update, doctor |
| **principal-developer** | max | 1.6.2 | Last-Resort-Eskalationsstufe |
| **privacy-compliance-officer** | balanced | 1.0.1 | GDPR and AI-Act obligations: legal basis, minimisation, retention, transparency, oversight |
| **product-manager** | balanced | 1.0.0 | Strategisches Produkt-Management: Backlog, User-Stories, Sprint-Planung, Prio... |
| **prompt-engineer** | balanced | 1.11.1 | Der ultimative Experte für Prompt-Engineering |
| **prompt-governor** | balanced | 1.5.5 | Prompt-Governance: PromptBOM, Audit-Trail, Provenance, Banned-Patterns |
| **proofreader** | balanced | 1.0.0 | Korrektorat: reine Fehlerkorrektur — Rechtschreibung, Grammatik, Zeichensetzung. |
| **rag-engineer** | balanced | 1.0.3 | RAG/Retrieval-Pipelines (Chunking, Embeddings, hybride Suche, Reranking, Retrieval-Eval) |
| **red-team-agent** | balanced | 1.0.0 | Adversarial prompt red-teaming against own systems: injection, jailbreak, tool misuse |
| **refactoring-specialist** | balanced | 1.0.0 | Systematische großflächige Code-Transformation mit Sicherheitsnetz: Strangler... |
| **release** | fast | 1.16.0 | Versioning, Changelog, Build-Artifact, GitHub Release erstellen |
| **reproducible-builds-engineer** | balanced | 1.0.2 | Build determinism and provenance: double-build byte compare, SBOM, non-determinism sources |
| **requirements** | fast | 1.10.3 | Anforderungen aufnehmen, REQ-IDs vergeben, REQUIREMENTS.md pflegen |
| **risk-based-audit-planner** | balanced | 1.2.0 | Risk-based audit scoping: auditable area to objectives, risks, key controls and... |
| **secrets-manager** | balanced | 1.0.0 | Secret lifecycle: creation, storage, rotation, revocation, leak handling — references only |
| **security-auditor** | powerful | 2.8.3 | Sicherheits-Audit: OWASP, Secrets, Dependencies, Supply-Chain |
| **senior-developer** | powerful | 1.12.0 | Komplexe Features, Architektur-Entscheidungen, schwierige Bugs, Cross-Cutting... |
| **sre-engineer** | balanced | 1.0.0 | Proaktive Reliability-Disziplin: SLI/SLO-Definition, Error-Budgets, Capacity-... |
| **technical-writer** | fast | 1.0.0 | Externe entwickler- und nutzergerichtete Doku: API-Referenzen, Getting-Starte... |
| **template-auditor** | fast | 1.2.0 | Read-only Audit der Agenten-Definitionen — Findings statt Fixes |
| **test-executor** | nano | 1.3.2 | Bestehende Test-Suiten ausführen — kein Test-Design, kein Code-Schreiben |
| **tester** | fast | 2.10.6 | TDD, Test-Suite ausführen, Testabdeckung sichern |
| **ui-reviewer** | balanced | 1.4.2 | UI-Review: Design-Token-Conformance, Layout-Konsistenz, Interaction-States, i18n-Readin... |
| **ui-ux-designer** | balanced | 1.6.4 | UI-Spezifikationen, Mockups und Design-Systeme erstellen. |
| **ux-researcher** | balanced | 1.0.3 | User research discipline: past behaviour over opinion, sample and bias stated, findings... |
| **validator** | balanced | 4.9.1 | Code gegen REQs prüfen, DoD-Checkliste, Traceability-Audit |

### Systems-Engineering-Kaskade (Legacy SE-Modus) (14)

| Agent | Tier | Version | Beschreibung |
|-------|------|---------|--------------|
| **se-architect** | powerful | 2.2.4 | Zerlegt Blackboxes in Whiteboxes nach strengen Architekturgesetzen (CQRS, Ort... |
| **se-component-requirements** | balanced | 1.2.5 | L3-Component-Requirements pro Leaf-Component (Issue |
| **se-critic** | powerful | 2.2.4 | Prüft Architekturentscheidungen iterativ auf Vollständigkeit, Konsistenz und ... |
| **se-developer** | balanced | 1.9.1 | Standard SE-Leaf-Implementierung (2-4 Interfaces) mit strikter Interface-Disz... |
| **se-integration-and-test-manager** | balanced | 2.2.8 | V&V-Orchestrator: Bestimmt Integrationsstrategie und koordiniert Test-Ebenen. |
| **se-interface-mgr** | fast | 1.11.5 | Verwaltet und validiert alle Schnittstellenverträge domänenübergreifend. |
| **se-junior-developer** | fast | 1.8.6 | Triviale SE-Leaf-Implementierung (0-1 Interfaces, kein cross-cutting) |
| **se-requirements** | balanced | 2.3.2 | Nimmt Stakeholder-Bedürfnisse auf und erstellt das formale L1-Blackbox-Requir... |
| **se-senior-developer** | powerful | 1.8.6 | Komplexe SE-Leaf-Implementierung (5+ Interfaces, cross-cutting, boundary-leve... |
| **se-termination** | fast | 1.12.5 | Entscheidet deterministisch, ob der L3-Component-Leaf-Node erreicht wurde. |
| **se-test-engineer** | balanced | 1.7.2 | Entwickelt MBSE-Testmodelle und entwirft Integrationstests für den rechten V-... |
| **se-testreviewer** | powerful | 1.6.2 | Auditiert Teststrategien auf Edge-Cases, Boundary Values, Äquivalenzklassen u... |
| **se-validator** | powerful | 1.7.7 | L1 System-Validierung: End-to-End User Journeys gegen Stakeholder-Bedürfnisse. |
| **se-verifier** | balanced | 1.8.4 | Multi-Level Verification (L1-Ln): Prüft integrierte Systeme gegen Architektur... |
<!-- END GENERATED ROLE CATALOG -->

Hinweise:

- SE-Rollen liegen im Legacy-Format; die Hauptrollen nutzen Context Compaction V2 (Single-Tree-XML).
- Das Knowledge-Engine-Feature (Scaffolding `knowledge/`, Domain-Presets, `knowledge.py`-Bundle-Manager)
  ist in `docs/concepts/` und im Abschnitt „Knowledge Engine" der `CODEBASE_OVERVIEW.md` beschrieben.
- Die [Agenten-Mindmap](../agent-mindmap.md) wird automatisch generiert und zeigt Delegationsbeziehungen, kein Roster.

## 2. Verzeichnisstruktur

```
agents/
  0-external/                # Wrapper für externe Skills
  1-generic/                 # Provider-agnostische Templates (inkl. SE-Rollen; _*.md sind Referenzdateien)
  2-platform/                # Platform-Overrides (Full-Replacement oder Composition)
config/                      # Framework-Config (role-defaults, dod-presets, tier-presets, ai-providers,
                             #   plugin-catalog, skills-registry, model-curation, known-issues, ...)
  generated/                 # Generierte Caches (z.B. model-registry.json)
commands/1-generic/          # Slash-Command-Definitionen
hooks/1-generic/             # Hook-Skripte (+ lib/, release-gates/)
rules/                       # Rule-Snippets (1-generic/, 2-platform/), in Provider-Kontextdateien injiziert
scripts/
  sync.py                    # Haupt-CLI (nur argparse + main)
  admin-server.py            # Admin-UI-Backend
  viz-logger.py, viz-server.py, viz-report.py   # Event-Logging / Live-Dashboard / Session-Report
  consistency-check.py       # Template-Validierung
  run-cascade.py             # SE-Cascade-Runner
  lib/                       # Logik-Module (je <= 600 Zeilen)
snippets/                    # developer/, tester/, orchestrator/
external/                    # Geklonte Skill-Repos (gitignored)
schemas/                     # A2A-Handoff-JSON-Schemas
speech/                      # Speech-Mode-Rules
templates/                   # Geteilte Template-Fragmente und Config-Vorlagen (templates/configs/)
platform-configs/            # Platform-Variablen-Defaults
standalone/                  # Standalone-Personas (ohne Python nutzbar)
knowledge/                   # Knowledge-Engine-Bundle (wenn aktiviert)
docs/                        # architecture/, concepts/, providers/, guides/, api/, se-cascade/, ...
tests/                       # pytest-Suite; tests/scenarios/ = persistierter project.yaml-Szenario-Katalog
VERSION, CHANGELOG.md, README.md
```

> **Live-Dashboard braucht Internet (#1687 U8):** `docs/ui/live-dashboard.html` lädt Cytoscape von `unpkg.com` (SRI + CSP-Whitelist). Offline zeigt der Graph „Graph-Bibliothek nicht verfügbar“; Event-Liste und Admin-UI funktionieren weiter.

### Rollen-Discovery (#820)

Rollen-Templates werden an **genau einer** Stelle gefunden: `scripts/lib/discovery.py`
(`iter_role_templates`, `role_path`, `resolve_extends_path`, `MAX_DEPTH = 1`). Verankert ist der
Helper in `collect_sources()` (`scripts/lib/frontmatter.py`), dem zentralen Gate, das alle
Konsumenten teilen — Render, Kontext-Tabelle, Viz, Admin-UI und Consistency-Scanner. Kein Modul
baut mehr einen eigenen Rollen-`glob` auf.

- **Flach (Default):** `agents/1-generic/<role>.md` — `domain is None`; Rollenidentität ist der
  Dateistem und gilt global über alle Domänen.
- **Domäne:** `agents/1-generic/<domain>/<role>.md` — **genau eine** Unterordnerebene
  (`MAX_DEPTH = 1`). Eine Ebene tiefer wird nicht als Rolle gelesen, sondern als
  `discovery.unknown-domain-folder` (**ERROR**) gemeldet — nicht still übersprungen.
- **Allowlist:** zulässige Domänennamen stehen in `config/domains.yaml`. Ein Ordner ohne
  Deklaration ist ein ERROR, eine deklarierte aber unbenutzte Domäne nur INFO.
- **Keine Rollen:** `_`-präfixierte Dateien (`_README.md`, `_reference-agent.md`,
  `_wf-orchestrator-reference.md`) und `WRAPPER_TEMPLATES` (`provider-expert`) — letzteres ist
  Basis-Template der Provider-Experten und wird nicht instanziiert.

Hintergrund, Entscheidungen und die benannte Grenze zwischen Contract und Helper-Verhalten:
[ADR 0009](../adr/0009-domain-subfolders.md) und die Spec
[`2026-12-13-domain-subfolders-820-spec.md`](../specs/2026-12-13-domain-subfolders-820-spec.md).

## 3. Orchestrator-Status und Progress-Snapshot

**Status-Tabelle (Issue #678):** Nach jedem Abschluss eines FANOUT/PARALLEL_GROUP-Batch-Mitglieds und
spätestens an jedem BARRIER-Punkt gibt der Orchestrator eine kompakte Tabelle aus (nicht erst am Pipeline-Ende):

| Agent | Task | Status |
|-------|------|--------|
| `<agent>` | `<Ein-Satz-Task>` | `pending` \| `in_progress` \| `done` \| `failed` |

Einzige Quelle ist `snippets/orchestrator/status-table.md`, eingebunden über den Platzhalter
`STATUS_TABLE_BLOCK` (Doppel-Klammer-Syntax) in `rules/1-generic/use-orchestrator.md` (Main-Chat-Modus) und
`agents/1-generic/orchestrator.md` (dedizierter Subagent) — eine Definition, kein Drift. Sie ergänzt die
BARRIER-Zusammenfassung, ersetzt sie nicht.

**Non-git Progress-Snapshot (Issue #682 §6):** `CheckpointStore.save_checkpoint()` (`scripts/lib/checkpoint.py`)
überschreibt zusätzlich `current.md` im Progress-Verzeichnis mit einem lesbaren, nicht historisierten
`Agent | Task | Status`-Snapshot. Default-Pfad `.meta-viz/progress/current.md`, konfigurierbar über den
`progress:`-Block (`dir`, `checkpoint-dir`) in `.meta-config/project.yaml`
(`scripts/lib/progress_paths.py`). Design: `docs/superpowers/specs/2026-09-10-live-progress-channel-design.md`.

## 4. Commit-Authority nach Capability-Klasse

Die Commit-Berechtigung (`auto_commit`, Issue #694) wird aus dem `tools:`-Frontmatter jeder Rolle abgeleitet
(`role_commit_authority()` in `scripts/lib/auto_commit.py`), nicht aus einer Liste:

| Klasse | Kriterium | Verhalten |
|--------|-----------|-----------|
| `direct` | Bash und (Edit und/oder Write) | committet selbst |
| `delegate` | Edit/Write, kein Bash, aber Agent/Task-Tool | übergibt den Commit an die `git`-Rolle |
| `notify` | Edit/Write, kein Bash, kein Spawn-Tool | meldet geänderte Dateien + fertige Conventional-Commit-Message an den Aufrufer |
| `none` | sonst | rendert nichts |

**Ungültige `auto_commit`-Konfiguration (Issue #1142):** Verlässliches CI-Gate ist ausschließlich `python3 scripts/sync.py --validate` — der Befund zählt dort als ERROR (`config-audit.auto_commit`, Exit 1). Ein Plain-Sync bleibt bewusst fail-soft (Exit 0), warnt, schreibt `.meta-config/auto-commit-allowlist.json` nicht neu und lässt eine vorhandene Datei unverändert.

Die Entscheidung folgt der Logik in `role_commit_authority()` (`scripts/lib/auto_commit.py`). `*` im `tools:`-Frontmatter zählt als Spawn-Tool:

```mermaid
flowchart TD
    S["tools-Frontmatter der Rolle"]
    Q1{"Edit oder Write vorhanden?"}
    N0["none: rendert nichts"]
    Q2{"Bash vorhanden?"}
    D["direct: committet selbst"]
    Q3{"Agent- oder Task-Tool vorhanden?"}
    DL["delegate: übergibt den Commit an die git-Rolle"]
    NT["notify: meldet Dateien und Commit-Message an den Aufrufer"]
    S --> Q1
    Q1 -->|"nein"| N0
    Q1 -->|"ja"| Q2
    Q2 -->|"ja"| D
    Q2 -->|"nein"| Q3
    Q3 -->|"ja"| DL
    Q3 -->|"nein"| NT
```

Der Secret-Scan ist über `auto_commit.secret_scan_mode` konfiguriert (Issue #1482):
`commit` installiert beim Sync einen verwalteten Git-`pre-commit`-Hook, der
`python3 scripts/sync.py --scan-staged` auf dem gestagten Diff ausführt und den Commit bei
einem Fund abbricht (ein fremder Hook wird nie überschrieben); `manual` (Default) startet
nichts automatisch und nennt den Befehl in der Prosa; `off` rendert ausdrücklich, dass kein
Scan läuft. Der veraltete Boolean `secret_scan` bleibt als Alias lesbar (`true` → `commit`,
`false` → `off`), ein explizites `secret_scan_mode` gewinnt. Fehlt der verwaltete Hook im
`commit`-Modus, nennt `--validate` den konkreten Fix (`python3 scripts/sync.py` bzw.
`python3 .agent-meta/scripts/sync.py`; #1692). Die Hook-Allowlist
`eligible_roles` bleibt **direct-only**. Push, Tag und Branch-Management
bleiben ausschließlich Aufgabe der `git`-Rolle; das Destructive-Gate (Issue #516) bleibt unberührt.

### `security.secret-scan-allow` — deklarierte Ausnahmen (`SPEC-secret-scan-allowlist`)

Der Scanner ist konservativ und ohne Ausnahmen; Projekte mit legitimen synthetischen Werten
(Fixtures, Demo-Configs, Doku-Beispiele) konnten bisher nur den Scan abschalten. Der Block
liefert einen **engen, deklarierten, gezählten** Ausnahmekanal:

```yaml
security:
  secret-scan-allow:
    paths:                          # projektrelative POSIX-Globs
      - "tests/fixtures/**/*.yaml"
      - "docs/guides/examples/*.md"
    patterns:                       # Wert-Ausnahmen, immer pfadgebunden
      - regex: "^sk-test-[0-9a-f]{8}$"   # fullmatch auf den Trefferwert
        paths: ["tests/fixtures/**"]     # Pflicht, nicht leer
        reason: "synthetischer Fixture-Token, kein echtes Credential"   # Pflicht
```

Regeln:

- **Pfad-Glob:** projektrelativ, POSIX, case-sensitiv; `**` nur als **ganzes Segment** (null
  oder mehr Segmente), innerhalb eines Segments `fnmatch` (`*`, `?`, `[abc]`). Das Matching
  ist dynamische Programmierung (linear in Segmente × Pfadtiefe) — auch ein Muster mit vielen
  `**` kann den `pre-commit`-Hook nicht zum Hängen bringen.
- **Wert-Regex:** `re.fullmatch` gegen den **Trefferwert** (nie Zeile/Datei), nur innerhalb
  der `paths` desselben Eintrags; kein `IGNORECASE`-Default; `reason` ist Audit-Pflicht.
- **Inline-Pragma:** `# secret-scan: allow` **trailing** auf der Fundzeile unterdrückt diese
  Zeile; `# secret-scan: allow-file` in Zeile 1 (oder Zeile 2 unter einem Shebang)
  unterdrückt die ganze Datei. Ein alleinstehendes Pragma wirkt **nicht**; JSON kennt keine
  Kommentare — dort bleibt nur die Pfad-Allowlist.
- **Pragmas nur im deklarierten Bereich:** ein Pragma wirkt ausschließlich in Dateien, die
  bereits von mindestens einem `paths`-Glob gedeckt sind. Damit ist es eine dokumentierende,
  trefferweise Bestätigung innerhalb eines freigegebenen Bereichs und niemals ein eigener
  Freibrief für nicht deklarierte Pfade (z. B. `src/`). Weil `paths` den Pfad ohnehin deckt,
  ändert ein Pragma dort den Exit-Code nicht — es macht die Ausnahme an der Zeile sichtbar
  und wird getrennt als `pragma=` gezählt.
- **Pragma-Quelle = Index:** das Datei-Pragma wird aus dem **gestagten** Blob gelesen
  (`git show :<pfad>`), nicht aus dem Arbeitsbaum. Ein Pragma, das nicht Teil des Commits ist
  (ungestagte Änderung), unterdrückt nichts; jeder Lesefehler zählt als „kein Pragma"
  (fail-closed).
- **Fail-closed:** fehlende, unlesbare oder ungültige Konfiguration unterdrückt **nichts**.
  `--validate` macht jede ungültige, zu breite (`**`, `*`, `**/**`, `**`-Teilsegment, Regex
  ohne Literalzeichen) oder selbstschutzverletzende Konfiguration zum **ERROR** (Präfix
  `security.secret-scan-allow.`); ein leeres, wirkungsloses Block nur zur WARNING.
- **Selbstschutz:** kein Glob darf `.meta-config/project.yaml` (auch `.local`) oder
  `scripts/lib/secrets.py`, `scripts/lib/secret_scan.py`, `scripts/lib/secret_scan_allow.py`
  matchen.
- **Sichtbarkeit:** unterdrückte Treffer werden **trefferweise** gezählt und als eine
  INFO-Zeile gemeldet (`secret-scan: N finding(s) suppressed by security.secret-scan-allow
  (path=…, pattern=…, pragma=…)`); Trefferwerte erscheinen nie. Unterdrückung blockiert nie
  und hebt den Exit-Code nie an.
- **Keine Defaults, kein Overlay:** es gibt keinen eingebauten Tests-/Docs-Bypass, und nur
  die Basis-`.meta-config/project.yaml` wird gelesen — `project.yaml.local` kann die
  Allowlist weder erweitern noch einschränken.
- **Geltungsbereich:** ausschließlich der Commit-Pfad (`--scan-staged`), **nicht** die
  Schreibprüfung des Syncs (`io.py`, Meta-Optimizer, MCP-Provider-Config bleiben unverändert).
- **Grenze:** Convention, keine Security Boundary — so umgehbar wie der Hook selbst
  (`git commit --no-verify`, `AGENT_META_SECRET_SCAN_SKIP=1`).

## 5. Synchronisations- und SE-Variablen

Projektvariablen stehen in `.meta-config/project.yaml` unter `variables:`.

- `WEB_PROJECT_ENABLED` wird **nicht mehr manuell gesetzt**: `scripts/lib/config.py` leitet es aus der Rollenaktivierung
  ab (`true`, wenn `e2e-tester` aktiv ist). Es schaltet Browser-Verifikation und Web-Vitals-Blöcke in
  `developer`, `senior-developer` und `performance-optimizer`.
- SE-Variablen (Defaults aus `se_variables` in `config/role-defaults.yaml`, im Projekt überschreibbar):

| Variable | Default | Bedeutung |
|----------|---------|-----------|
| `SE_BASE_DIR` | `SE` | Ausgabeverzeichnis (auch über `se_output.base_dir`) |
| `SE_MIN_DEPTH` / `SE_MAX_DEPTH` | 2 / 6 | Tiefenbereich der Dekomposition |
| `SE_MAX_CRITIC_ITERATIONS` | 3 | Max. Architektur-Critique-Runden |
| `SE_MAX_PARALLEL_CELLS` | 4 | Max. parallele Komponenten je Ebene |
| `SE_MAX_CELLS` | 20 | Max. Komponenten gesamt |
| `cost_limit_eur` | 5 | Kosten-Obergrenze |

Weitere SE-Details: [SE-Workflow](../se-cascade/se-workflow.md), PAL-Variablen: [pal-variables](../api/pal-variables.md).

### Entwickler-Stufen- und Bewertungsvariablen (Etappe 6b)

Aus dem aufgelösten Routing-Modell (`scripts/lib/routing_selection.py` → `developer_variables`, `render_matrix`, `scripts/lib/routing_complexity.py` → `render_rating`):

| Variable | Inhalt | Verwendung |
|---|---|---|
| `DEVELOPER_MATRIX` | wirksame Matrix als eine Zeile, benachbarte gleiche Zellen zusammengefasst (z. B. `S: C1–C2 junior-developer, C3–C4 senior-developer; …`) | Orchestrator §4 |
| `COMPLEXITY_DEFAULT` | Standardklasse der wirksamen Skala (Framework `C2`) | Orchestrator §4 |
| `COMPLEXITY_FLOOR` | Klasse mit `floor-for` (Framework `C4`) | Orchestrator §4 |
| `COMPLEXITY_SHORT` | Kurztexte der Klassen, deren S-Zelle eine stärkere Rolle nennt als die unterste Klasse (Framework `C3: …; C4: …`) | Orchestrator ohne Detaildatei (Ersatz für die Lesepflicht) |
| `STRONGER_CRITERIA` | Markdown-Liste der Kriterien dieser Klassen mit ID und Frage (z. B. `- C3 unclear-cause: …`) | Junior- und Senior-Template |
| `RATING_PATH` | Provider-relativer Pfad zu `_rating.md` (leer ohne Pipeline-Notation) | Orchestrator, Developer |
| `SELECTIONS_ENABLED` | `true`, wenn der Provider die Detaildateien erhält (dann auch `_selections.md` und `_rating.md`); steuert die Lesepflicht und die `rating:`-Zeile | Orchestrator, Developer |

Ohne gültige Skala oder Matrix liefert `developer_variables` leere Texte. `scripts/lib/standalone.py` setzt Ersatzwerte für die Variablen; `scripts/lib/consistency/placeholders.py` führt sie. Ein eigenes `RATING_FILE_ENABLED` gibt es nicht: die Bedingung heißt `SELECTIONS_ENABLED`.

## 6. README-Struktur-Standard (`readme:`)

Der `documenter` pflegt die `README.md` eines Zielprojekts nach demselben additiven Managed-Block-Prinzip wie
`.gitignore` (Issue #682 §3): fehlende Pflichtabschnitte werden ergänzt, handgeschriebene Prosa wird nie
pauschal überschrieben. Konfiguration in `.meta-config/project.yaml`:

```yaml
readme:
  badges: [version, stack, license]   # license nur bei vorhandener LICENSE-Datei; ci opt-in (nur bei erkennbarer CI-Config); agent-meta opt-in (AGENT_META_VERSION, sonst "unknown")
  warnings: false                     # true rendert einen [!WARNING]-Callout, nie erzwungen
  sections: [description, badges, setup, structure]
```

Die Werte landen als Variablen `README_BADGES`, `README_WARNINGS_ENABLED`, `README_SECTIONS` im Documenter.
Referenzgerüst: `templates/configs/README-template.md` (Strukturleitfaden, kein Byte-genaues Template).
Siehe auch `docs/concepts/agent-meta-version-badge.md`.

## 7. Routing-Sprache und Keywords

**Feldorte (ADR 0027, DECISION 1 der Spec).** Jedes Routing-Feld hat genau einen Ort. In `config/routing/manifest.yaml` → `roles.<r>` stehen `triggers`, `examples`, `not_for`, `priority` und `intents`; das Intent-Vokabular steht in `intents` derselben Datei (16 Intents, `schema: 1`). Top-Level `selections`, `path-groups` und `complexity` stehen ebenfalls im Manifest (ab Etappe 6a bzw. 6b). `addressability`, `name_only_reason`, `orchestrator_only`, `size_class`, `direct_dispatch*` und `parallel` bleiben in `config/role-defaults.yaml` → `roles.<r>.routing`. `scripts/lib/routing_source.py` lädt das Manifest und mischt seine Felder in `roles.<r>.routing` (`load_routed_roles`, `scripts/lib/routing_source.py:43`); alle Leser nehmen dieses Ergebnis oder das `RoutingModel`. Ein Feld am falschen Ort meldet `manifest_location_findings` (`scripts/lib/routing_source.py:54`) als `routing.field-not-allowed`, eine Keyword-Rolle ohne Manifest-Eintrag als `routing.missing-entry`, ein unbekannter Manifest-Eintrag als `routing.unknown-role`.

### Routing-Fragment schreiben

**Wo ein Fragment stehen darf.** Routing steht nur an drei Orten: `config/skills-registry.yaml` → `skills.<id>.routing`,
`config/plugin-catalog.yaml` → `<plugin-id>.routing` und `.meta-config/project.yaml` → `project-roles.<r>.routing` sowie
`routing-extensions`. **Extension-Dateien (`.claude/3-project/<rolle>-ext.md` und die Entsprechungen der anderen Provider)
tragen kein Routing:** sie sind Freitext und werden erst zur Laufzeit gelesen. Wer eine Rolle per Extension erweitert,
schreibt die Trigger in `routing-extensions`. Externe Skill-Repos werden nie gelesen (OE-6 A); Name, Rolle und
Beschreibung im Register sind die einzige Skill-Quelle. Gesammelt und geprüft wird in `scripts/lib/routing_fragments.py`
(`collect_sources`), gemischt in `scripts/lib/routing_manifest.py`.

**Hülle (Skill, Plugin, Projekt-Erweiterung).** Pflicht ist `schema: 1`; mindestens einer der Schlüssel `roles`,
`selections`, `path-groups` oder – nur in `routing-extensions` – `complexity` muss vorhanden sein, jeder weitere Schlüssel
ist `routing.field-not-allowed`. `complexity` erlaubt nur der Umschlag von `routing-extensions`; in Skill- und
Plugin-Fragmenten meldet es `routing.field-not-allowed`. Ein Umschlag, der nur `complexity` trägt, ist gültig. Im
Framework-Manifest steht die Skala seit Etappe 6b (Abschnitt „Skala, Matrix und Bewertungszeile“), Anpassungen durch ein
Projekt beschreibt „Projektangaben zur Skala (Etappe 6c)“. Eine fehlende, höhere oder ungültige Version meldet
`routing.unsupported-schema`.

#### Skill-Fragment (`config/skills-registry.yaml`)

```yaml
# config/skills-registry.yaml
skills:
  billing-expert:
    approved: true
    role: billing-expert
    # ... repo, source, entry, name, description wie bisher
    routing:
      schema: 1
      roles:
        billing-expert:
          triggers: [Rechnungslauf, SEPA]
          examples:
            de: ["Warum fehlt im Rechnungslauf die SEPA-Datei?"]
            en: ["Why is the SEPA file missing from the invoice run?"]
          not_for:
            - when: Code ändern
              delegate_to: developer
          priority: 40
```

- `roles` darf **nur die eigene Rolle** nennen (`skills.<id>.role`) und genau einen Schlüssel: jeder andere Name ist
  `routing.field-not-allowed` (`a skill may only describe its own role '<role>'`).
- Der Skill muss **freigegeben und aktiv** sein (`approved: true` und `_skill_is_active(...)`). Ohne `approved: true`
  entsteht kein Eintrag und die WARNING `routing.skill-not-approved`; ein inaktiver Skill liefert still keinen Eintrag.
- Pflichtfelder des Eintrags sind `triggers` (mindestens einer) und `examples` (mindestens ein Beispiel); `priority`
  höchstens 50. Ein Skill beschreibt nur seine Rolle, er ergänzt nie eine fremde.
- Ein geschützter Trigger in `triggers` oder `examples` ist ein **Fehler** (`routing.protected-trigger`), der den Sync
  abbricht.
- Je Rolle gibt es genau einen Eigentümer: zwei Skills (oder ein Skill und eine Framework-Rolle) mit derselben Rolle sind
  `routing.owner-conflict`.

#### Plugin-Fragment (`config/plugin-catalog.yaml`)

```yaml
# config/plugin-catalog.yaml
plugins:
  playwright:
    kind: mcp-server
    enabled-by-default: false
    # ... übrige Felder unverändert
    routing:
      schema: 1
      roles:
        e2e-tester:
          triggers: [Playwright, Browser-Automation]
```

- Ein Plugin-Fragment nennt **nur Framework-Rollen** (Projekt- oder Skill-Rolle: `routing.field-not-allowed`; unbekannter
  Name: `routing.unknown-role`) und trägt nur `triggers` bei, höchstens 4 je Rolle.
- Beiträge hängen nur an; vorhandene Trigger werden ohne Beachtung der Groß- und Kleinschreibung nicht doppelt aufgenommen.
  Andere Felder (`examples`, `priority`, …) sind `routing.field-not-allowed`. Der Beitrag wirkt nur, wenn das Plugin aktiv
  ist (MCP-Server oder CLI-Tool eingeschaltet).
- Ein geschützter Trigger ist ein **Fehler** (`routing.protected-trigger`), **außer** das Framework führt den Trigger für
  dieselbe Rolle schon (`exclude_own_role`): Bestand ist erlaubt und wird nicht gemeldet.
- **Projekt-Overlay:** `.meta-config/plugin-catalog.yaml` oder inline `plugin-catalog:` in `project.yaml` (dort auch mit
  `plugins:`-Hülle) darf `routing` nur für **eigene** Plugins setzen. Für eine Framework-Plugin-ID wird es abgewiesen mit
  `PLUGIN_OVERRIDE_FORBIDDEN` und dem Hinweis auf `routing-overrides` (`plugin '<id>' sets 'routing'; use routing-overrides
  to change the routing of a framework plugin`). Für Framework-Plugins ist `routing-overrides` der Weg. Ein eigenes
  Plugin mit `routing` gilt als Plugin — die Schutzregel greift mit Abbruch. Die Prüfung liegt in
  `validate_catalog_overrides(overrides, *, source, framework_ids)` (`scripts/lib/plugin_lifecycle.py`); `framework_ids`
  stammt aus dem Framework-Katalog **vor** jedem Merge.

#### Projektrolle (`project-roles.<r>.routing`)

```yaml
# .meta-config/project.yaml
project-roles:
  billing-expert:
    short_desc: Fachwissen zur Abrechnung
    routing:
      schema: 1
      addressability: keyword
      triggers: [Rechnungslauf, SEPA]
      examples:
        de: ["Warum fehlt im Rechnungslauf die SEPA-Datei?"]
        en: ["Why is the SEPA file missing from the invoice run?"]
      not_for:
        - when: Code ändern
          delegate_to: developer
      priority: 40
      size_class: M
```

- `schema` ist hier **optional** (die Bestandsform gilt als Version 1 und darf `schema: 1` tragen). Erlaubt sind die
  Override-Felder plus `direct_dispatch_order`, `direct_dispatch_operation`, `direct_dispatch_condition` und `parallel`:
  `triggers`, `examples`, `not_for`, `priority`, `addressability`, `name_only_reason`, `orchestrator_only`, `intents`,
  `size_class`, `direct_dispatch` (Art `project-role`). Der Rollenname muss `PROJECT_ROLE_KEY_RE` erfüllen.
- **Altform:** `routing_patterns` (`keywords`, `examples`) wird noch gelesen, meldet aber WARNING `config.deprecated-key`
  (`project-roles.<r>.routing_patterns: deprecated, use project-roles.<r>.routing`). Beide Formen gleichzeitig sind ein
  Fehler (`routing.invalid-entry`, `both routing forms at once; use only project-roles.<r>.routing`).
- Ungültige Inhalte in `project-roles.<r>.routing` sind ein **Fehler** (`routing.invalid-entry`,
  `routing.field-not-allowed`, `routing.unsupported-schema`): der Sync bricht vor dem ersten Schreiben ab,
  `--validate` meldet ERROR, das Speichern in der Admin-UI antwortet HTTP 400.
- Ein geschützter Trigger ist erlaubt und meldet nur WARNING `routing.protected-trigger`.

#### Projekt-Erweiterung (`routing-extensions`)

```yaml
# .meta-config/project.yaml
routing-extensions:
  schema: 1
  roles:
    tester:
      triggers: [Regressionslauf, Abnahmelauf]
    billing-expert:
      triggers: [Mahnlauf]
```

- Beitrag (Art `contribution`): nur `triggers`, 1–12 je Rolle. Als Rolle sind Framework-, Projekt- und Skill-Rollen des
  Registers erlaubt; ein unbekannter Name ist `routing.unknown-role`.
- Außerdem trägt nur `routing-extensions` den Schlüssel `complexity` für die Skala (Abschnitt „Projektangaben zur Skala
  (Etappe 6c)“); ein Skill- oder Plugin-Fragment meldet ihn als `routing.field-not-allowed`.
- Die Quelle wird immer gelesen, hängt nach Eigentümern und Plugins an und nimmt vorhandene Trigger (Groß-/Kleinschreibung
  egal) nicht doppelt auf; `name_only`-Rollen ignorieren Beiträge. Ist die genannte Rolle im Projekt nicht aktiv, meldet
  der Sync WARNING `routing.inactive-role`.
- Ein geschützter Trigger ist erlaubt und meldet nur WARNING `routing.protected-trigger`.
- Der Abschnitt ist projekt-schreibbar (`PUT /api/config/project/section`, `section: "routing-extensions"`) und steht in der
  Vorschau (`POST /api/routing/preview`, `sections.routing-extensions`).

#### Grenzwerte

| Quelle | Art | Rollen | Felder des Eintrags | `triggers` |
|---|---|---|---|---|
| `skills.<id>.routing` | `skill` | nur `skills.<id>.role`, genau ein Schlüssel | `triggers`, `examples`, `not_for`, `priority`, `intents` | 1–12, `priority` ≤ 50 |
| `<plugin-id>.routing` | `contribution` | nur Framework-Rolle | `triggers` | 1–4 |
| `routing-extensions` | `contribution` | Framework-, Projekt- oder Skill-Rolle | `triggers` | 1–12 |
| `project-roles.<r>.routing` | `project-role` | eigener Schlüssel | Override-Felder + `direct_dispatch_order/-operation/-condition`, `parallel` | 1–12 |

- `triggers` je 2–60 Zeichen; `examples` höchstens 3 je Sprache und je 1–160 Zeichen, als Liste oder Mapping `de`/`en`
  (mindestens eine Sprache, im Skill Pflicht); `not_for` höchstens 3 Fälle, `when` 2–60 Zeichen, `delegate_to` optional;
  `priority` 1–100 (im Skill höchstens 50); `name_only_reason` höchstens 250 Zeichen; `size_class` `S`, `M`, `L`, `XL`.
- Textregeln (IC-7) für alle Textfelder: kein führender oder folgender Leerraum, kein leerer Text, keine Überlänge; verboten
  sind `|`, `` ` ``, `<`, `>`, `{`, `}` und `;` (ausgenommen `name_only_reason`) sowie Steuer- und Formatzeichen (Unicode
  `Cc`, `Cf`, `Zl`, `Zp`). Verstoß: `routing.invalid-entry`.
- `complexity` ist nur in `routing-extensions` erlaubt (`routing.field-not-allowed` in Skill- und Plugin-Fragmenten;
  Abschnitt „Projektangaben zur Skala (Etappe 6c)“); `selections` und `path-groups` folgen den Regeln im Abschnitt
  „Auswahlen, Pfadgruppen und Abschalten“ (Skill/Plugin ohne `path-groups`, Plugin nur `pick: all`, neue Pfadgruppen nur
  im Framework).
- `selections`: höchstens 20 Regeln je Auswahl und Quelle; je Regel `id`, `paths` 1–10 Muster, `path-groups` (nur vorhandene
  Gruppen), `sizes` aus `S`/`M`/`L`/`XL`, `complexity` (Klassen der wirksamen Skala, nur `pick: one`), `when` 2–60 Zeichen,
  `roles` 1–5 bekannte Rollen ohne `orchestrator`; mindestens eine Bedingung. Regeln aus Fragmenten tragen nach dem Mischen
  `<quelle>:<id>`.
- `path-groups`: Framework-Gruppen höchstens 25 Muster je Gruppe; `routing-extensions` hängt höchstens 10 Muster je
  Fragment und Gruppe an (gesamt höchstens 25); neue Gruppen oder Entfernen sind in dieser Etappe nicht erlaubt.

#### Auswahlen, Pfadgruppen und Abschalten

Quelle: `config/routing/manifest.yaml` (`selections`, `path-groups`, `complexity`), `scripts/lib/routing_selection.py`
(`selection_findings`, `select_specialists`, `render_selections`, `render_matrix`, `effective_level`, `cell_role`),
`scripts/lib/routing_complexity.py` (`complexity_findings`, `build_scale`, `render_rating`), `scripts/lib/routing_manifest.py`
(Mischen, `disable-rules`) und `scripts/lib/routing_fragments.py` (`collect_sources`). Regeln der Spec:
`SPEC-intent-routing-manifest` IC-12, IC-13 und IC-17.

Eine **Auswahl** ist eine benannte Regelliste, die Spezialisten nach geänderten Dateien wählt. Framework-Auswahlen stehen im
Manifest: `review` (`pick: all`) für Review-Spezialisten mit den Regeln `ui`, `database`, `backend` und `security`;
`implement` (`pick: one`) für die Umsetzung mit den Regeln `frontend` und `refactoring`, einer Matrix und `fallback`.
Die erzeugten Dateien `_selections.md` und `_rating.md` stehen neben den Pipeline-Detaildateien und enthalten die
Nutzungsregeln, die Pfadgruppen und je Auswahl eine Tabelle (`SELECTIONS_PATH`) bzw. das Einstufungsraster (`RATING_PATH`).

**Feldregeln einer Auswahl und ihrer Regeln:**

| Feld | Regel |
|---|---|
| `pick` | `all`: jede passende Regel zählt, alle aktiven Rollen laufen; `one`: die erste passende Regel zählt, `roles` ist dort eine Vorzugsliste (erste aktive Rolle gewinnt). |
| `id` | Pflicht, `[a-z0-9][a-z0-9-]*`, eindeutig je Auswahl und Quelle. |
| `paths` | 1–10 Muster. `pick: all`: eine Datei muss passen. `pick: one`: **alle** Dateien müssen passen, sonst gilt die nächste Regel oder die Matrix. |
| `path-groups` | Namen aus `path-groups`; zählt wie `paths`, beide zusammen als „oder“. |
| `sizes` | `S`, `M`, `L`, `XL`; Grenzen aus `orchestrator.delegation.task-sizes`. |
| `complexity` | Klassen der wirksamen Skala, nur bei `pick: one`; eine Klasse mit `base` passt auch, wenn die Regel ihre Basisklasse nennt. |
| `matrix`, `fallback` | nur im Framework und nur bei `pick: one`; jede Zelle aus Größe und Klasse genau einmal mit bekannter Rolle; `fallback` bildet Rollen auf Rollen ab (Kette endet vor der ersten Wiederholung; Kreise sind erlaubt). Projekte ändern einzelne Zellen über `routing-overrides.selections.implement.cells` (Abschnitt „Projektangaben zur Skala (Etappe 6c)“). |
| `when` | Fachgebiet als kurzer Text (2–60 Zeichen, Textregeln aus IC-7); darüber entscheidet das LLM. |
| `roles` | 1–5 bekannte Rollen, nicht `orchestrator`. |

Mehrere Bedingungen einer Regel gelten gemeinsam. Mindestens eine Bedingung ist Pflicht: in `pick: all` aus `paths`,
`path-groups`, `sizes`, `when`; in `pick: one` aus `paths`, `path-groups`, `when` (wer nur nach Größe und Komplexität
ändern will, ändert die Zelle). Muster sind relative Pfade mit `/`, erlaubt sind Buchstaben, Ziffern, `_`, `-`, `.`, `/`,
`,`, `*`, `?`, bis zu drei nicht verschachtelte Gruppen `{a,b}` und die Klassen `[A-Z]` und `[A-Z.]`; `..`, führendes `/`
und `{{` sind verboten. Nach dem Mischen tragen Regeln aus Skill-, Plugin- und Projektfragmenten die ID `<quelle>:<id>`
(`extension:billing`, `skill:<skill-id>:<regel>`, `plugin:<plugin-id>:<regel>`); Framework-Regeln behalten ihre ID.

**Reihenfolge in `pick: one`:** Regeln des Projekts, des Frameworks, der Skills, zuletzt die Matrix. Eine Projektregel ohne
`complexity` gilt für alle Klassen (auch C3 und C4); ein Skill zählt in `pick: one` nur mit `paths` und nie oberhalb des
Framework-Standards (im Framework C3 und C4; der Skill trägt dann nicht zur Auswahl bei).

**Wer was darf:**

| Quelle | Darf |
|---|---|
| Skill-Fragment | Regeln an eine bestehende Auswahl anhängen, nur mit der eigenen Rolle; kein `path-groups` im Fragment (`routing.field-not-allowed`). In `pick: one` nur mit `paths` und je Muster mindestens einem Buchstaben oder einer Ziffer außerhalb der Platzhalter (`**`, `**/*`, `**/*.*` sind verboten). Neue Auswahl: Fehler (`routing.invalid-entry`). |
| Plugin-Fragment | Regeln an eine bestehende Auswahl mit `pick: all` anhängen, nur mit Framework-Rollen; kein `path-groups`. In `pick: one` verboten. Neue Auswahl: Fehler. |
| `routing-extensions` | Regeln an bestehende Auswahlen anhängen, neue Auswahlen anlegen (mit `pick`, auch mit Projektrollen; kein `matrix`/`fallback`), Muster an bestehende Pfadgruppen anhängen, eigene Komplexitätsklassen anlegen und Framework-Klassen um Kriterien verfeinern (`complexity`). Keine neuen Pfadgruppen (`routing.invalid-entry`). |
| `routing-overrides.selections.<name>.disable-rules` | Regeln abschalten: Framework-ID oder `<quelle>:<id>` für Fragmentregeln. Nur `disable-rules` ist erlaubt; unbekannte ID ist `routing.invalid-entry`. Regeln ändern oder ersetzen kann niemand. |

```yaml
# .meta-config/project.yaml — Auswahl und Regeln ergänzen
routing-extensions:
  schema: 1
  selections:
    review:                      # bestehende Auswahl: nur rules erlaubt
      rules:
        - id: billing
          paths: ["src/billing/**"]
          roles: [billing-expert]
    papers:                      # neue Auswahl braucht pick
      pick: all
      rules:
        - id: x-docs
          paths: ["docs/**"]
          roles: [documenter]
```

```yaml
# .meta-config/project.yaml — Muster an eine bestehende Pfadgruppe anhängen
routing-extensions:
  schema: 1
  path-groups:
    sensitive:
      - "**/billing/keys/**"
```

- **Pfadgruppen:** Framework-Gruppen sind `sensitive`, `delivery` und `contract` (höchstens 25 Muster je Gruppe).
  `routing-extensions` hängt je Fragment und Gruppe höchstens 10 Muster an; die Gruppe bleibt zusammen höchstens 25 Muster
  groß. Entfernen oder Ersetzen kann kein Fragment; neue Gruppen lehnt die Prüfung in dieser Etappe ab.
- **Skill-Fragment mit Auswahl:**

```yaml
# config/skills-registry.yaml
skills:
  home-organization:
    approved: true
    role: home-organization-specialist
    routing:
      schema: 1
      selections:
        review:
          rules:
            - id: home-org
              paths: ["**/*.scad"]
              roles: [home-organization-specialist]
```

- **Plugin-Fragment mit Auswahl (nur Framework-Rollen):**

```yaml
# config/plugin-catalog.yaml
plugins:
  playwright:
    routing:
      schema: 1
      selections:
        review:
          rules:
            - id: e2e
              paths: ["tests/e2e/**"]
              roles: [e2e-tester]
```

- **Abschalten:** `routing-overrides.selections.<name>.disable-rules` nimmt eine Liste von IDs; Framework-Regeln mit ihrer
  ID, Fragmentregeln mit `<quelle>:<id>`. Unbekannte Auswahl oder ID ist `routing.invalid-entry`. Das Abschalten einer Regel,
  die eine Sicherheitsrolle aus `security-critical-roles` nennt, ist erlaubt und meldet bei jedem Sync WARNING
  `routing.security-rule-disabled`; dieselbe Warnung erscheint, wenn eine Framework-Stage eine solche Auswahl in der
  wirksamen aktiven Pipeline verliert (`select: null`, andere Rolle, Listenform oder eigene Pipeline als Ersatz). Ist die
  Sicherheitsrolle inaktiv, gilt stattdessen `routing.security-role-inactive`.

```yaml
# .meta-config/project.yaml — Regeln abschalten
routing-overrides:
  selections:
    review:
      disable-rules:
        - ui                                # Framework-Regel
        - extension:billing                 # Regel aus routing-extensions
        - skill:home-organization:home-org  # Regel aus einem Skill-Fragment
        - plugin:playwright:e2e             # Regel aus einem Plugin-Fragment
```

- **Weitere Warnungen:** `routing.selection-size` (WARNING), wenn eine Auswahl mit `pick: all` nach dem Mischen mehr als
  acht verschiedene aktive Rollen nennt; `routing.security-role-inactive` (WARNING), wenn eine aktive Pipeline eine Auswahl
  nutzt, die eine inaktive Sicherheitsrolle nennt (die Stage-Rolle übernimmt; inaktive Spezialisten erscheinen sonst als
  INFO `routing.inactive-role`); `routing.budget` (WARNING), wenn die erzeugte `_selections.md` größer als 6.000 Bytes oder
  `_rating.md` größer als 8.500 Bytes ist.

#### Skala, Matrix und Bewertungszeile (Etappe 6b)

Quelle: `config/routing/manifest.yaml` (`complexity`, `selections.implement`), `scripts/lib/routing_complexity.py`
(`complexity_findings`, `build_scale`, `render_rating`), `scripts/lib/routing_selection.py` (`select_specialists`,
`check_rating`, `render_matrix`, `developer_variables`), `scripts/lib/routing_manifest.py` (`resolve_routing_model`,
`matrix_clamp_warnings`), `scripts/lib/pipelines.py` (`plan_agents`). Spec: `SPEC-intent-routing-manifest` DECISION 9,
IC-12, IC-13, IC-17.

**Skala `complexity`.** Klassen sind Daten; Code kennt nur Reihenfolge, Standard und Untergrenze. Im Manifest:
`default` (Framework `C2`; im Projekt ab Etappe 6c `routing-overrides.complexity.default`), `order: [C1, C2, C3, C4]`
(von niedrig nach hoch) und `levels.<Klasse>` mit `short`, optional `base`, optional `floor-for` (genau eine Klasse trägt es;
Framework: `C4` mit `[sensitive, contract]`) und 1–8 `criteria` je Klasse (`id`, `ask` mit `?`, `yes`, optional
`no: {task, level, why}`; oberhalb des Standards ist `no` im Framework Pflicht). IDs sind eindeutig; `path-floor`, `none`
und `unknown` sind reserviert. Das Framework hat 14 Kriterien:

| Klasse | Kurz | Kriterien |
|---|---|---|
| C4 | Rechte, Geheimnisse, Daten, Schnittstelle nach außen | `access`, `secrets`, `data-model`, `public-contract` (+ `path-floor` aus `sensitive`/`contract`) |
| C3 | Ursache unklar, Absprache zwischen Teilsystemen, neue Struktur, Leistung | `unclear-cause`, `coupled-behaviour`, `new-structure`, `new-dependency`, `runtime` |
| C2 | Verhalten oder Aufbau ändert sich an bekannter Stelle | `behaviour`, `restructure`, `routine-update` |
| C1 | gleichförmig oder nur Text | `same-pattern`, `text-only` |

- **Auswertung:** von der höchsten zur niedrigsten Klasse; die erste Klasse mit mindestens einem Ja gilt, kein Ja ergibt
  `default`. Gefragt ist, was im Auftrag, im Plan oder in der Analyse steht.
- **Gegenbeispiele** beantworten nur ihr eigenes Kriterium mit Nein, nie die ganze Aufgabe. „Hinzufügen ist kein Ändern“
  gilt nur für `data-model`, `public-contract` und `coupled-behaviour`; `access`, `secrets`, `new-structure` und
  `new-dependency` werden immer gefragt.
- **Pfaduntergrenze:** Eine Datei aus `sensitive` oder `contract` ergibt mindestens `C4` (`path-floor`), auch wenn eine
  niedrigere Klasse übergeben wurde. Pfadsignale kommen aus `path-groups`, inhaltliche Kriterien aus
  `complexity.levels.<C>.criteria`; `contract` ersetzt die frühere `api*`-Regel.
- **Größe:** gezählt werden von Hand geänderte Dateien mit Tests und Config, ohne erzeugte Dateien und Lockfiles; erste
  Quelle ist der `Files:`-Block des Plans, sonst die Dateiliste aus Analyse/Root-Cause/Explore, sonst die im Auftrag
  genannten Pfade, sonst genau eine beschriebene Stelle (`S`). Nicht raten bei „alle“, „überall“, mehrfach Benutztem oder
  fehlender Stelle.
- **Unsicherheit:** höchstens einmal nachsehen und nur, wenn es die Rolle ändern kann: Umfang über `explorer` bzw. die
  Analyse-Stage, Ursache über `bug-feature-analyzer` (`ROOT_CAUSE: <cause with evidence file:line> | unknown`; `unknown`
  ergibt `unclear-cause`). Eine vertretbare Frage mit Ja/Nein wird mit Ja beantwortet.
- **Vollständiges Raster:** `_rating.md` (von hoch nach niedrig, Beispiele, Regeln für Größe, Unsicherheit, Rolle aus dem
  Plan und Bewertungszeile). Sie wird neben `_selections.md` erzeugt und ist auf 8.500 Bytes begrenzt; darüber meldet der
  Sync `routing.budget`. Provider ohne Detaildateien bekommen statt der Lesepflicht die Kurztexte (`COMPLEXITY_SHORT`).

**Matrix `selections.implement`.** `pick: one`, Regeln `frontend` (`**/*.{tsx,jsx,vue,svelte,css,scss}`, `sizes: [S, M]`,
`complexity: [C1, C2]` → `frontend-component-engineer`) und `refactoring` (`when: Umbau ohne Verhaltensänderung`,
`sizes: [L, XL]`, `complexity: [C2]` → `refactoring-specialist`; `when` entscheidet das LLM), Matrix und `fallback`:

| Größe | C1 | C2 | C3 | C4 |
|---|---|---|---|---|
| **S** | `junior-developer` | `junior-developer` | `senior-developer` | `senior-developer` |
| **M** | `developer` | `developer` | `senior-developer` | `senior-developer` |
| **L** | `developer` | `senior-developer` | `senior-developer` | `senior-developer` |
| **XL** | `developer` | `senior-developer` | `principal-developer` | `principal-developer` |

`fallback`: `junior-developer` → `developer`, `developer` → `senior-developer`, `senior-developer` → `developer`,
`principal-developer` → `senior-developer`. Die Kette endet an der ersten aktiven Rolle, sonst bei der Stage-Rolle.
`principal-developer` gilt nur mit freigegebenem Konzept oder nach zwei gescheiterten `senior-developer`-Läufen
(sonst `fallback`). `quick-fix` bleibt immer `developer`; ohne aktive Entwickler-Stufen geht alles an `developer` und die
Matrix wird nicht gerendert. Eine Klasse mit `base` (Projekt, Etappe 6c) zählt für die Zelle wie ihre Basis.

**Bewertungszeile.** Jeder Umsetzungs-Dispatch außer `quick-fix` beginnt mit:

```
rating: size=<S|M|L|XL>/<n|?> complexity=<Klasse> criterion=<id> evidence="<Beleg>" via=<matrix|rule:<id>|fallback|plan|stage> role=<Rolle>
```

`size` nennt Klasse und Dateizahl (`?` ohne Zählung), `criterion` das erste zutreffende Kriterium der höchsten Klasse oder
`path-floor`/`none`/`unknown`, `evidence` einen Pfad oder ein kurzes Zitat (höchstens 120 Zeichen). `via` und die
Rollenprüfung:

| `via` | Bedeutung | Prüfung |
|---|---|---|
| `matrix` | Zelle aus Größe und Klasse | Rolle gleich der Zelle |
| `rule:<id>` | passende Regel der Auswahl | Rolle der Regel, Regel gilt für Größe und Klasse |
| `fallback` | Zellenrolle inaktiv oder nicht erlaubt | Rolle in der `fallback`-Kette |
| `plan` | Plan nennt die Rolle und sie besteht vor der Tabelle | in der Auswahl, Entwickler-Stufe nicht unter der Zelle, Spezialist nur unterhalb der höheren Klassen |
| `stage` | Rolle stand vorher fest (Stage ohne `select`, Nachbesserung, Nutzer) | nur bekannte Rolle |

Der Plan kann anheben, nie senken. Fehlt die Zeile oder ist sie unvollständig, sollte der Orchestrator sie in der
Selbstprüfung ergänzen; die Rolle arbeitet sonst weiter und nennt das Fehlen. `check_rating` prüft nur die Form (Format,
Kriterium gehört zur Klasse, Dateizahl passt zur Größe, Pfaduntergrenze, Rolle passt zu `via`) — nicht, ob das Kriterium
inhaltlich zutrifft. Sieht die empfangende Rolle ein höheres Kriterium, meldet sie es per ESCALATE-Card (`metric` nennt
die ID). `_selections.md` und `_rating.md` werden nur bei Providern mit Pipeline-Detaildateien erzeugt und über
`SELECTIONS_PATH`/`RATING_PATH` verwiesen (`SELECTIONS_ENABLED`).

**Warnung `routing.matrix-clamped`.** Hat eine Rolle der Matrix eine `size_class` und senkt die aktive
`model_range`-Klammer ihre Stufe unter die Rollenstufe, meldet der Sync `routing.matrix-clamped` (WARNING) mit beiden
Werten, z. B. `routing.matrix-clamped: project: model_range.S: lowers senior-developer from powerful to balanced`. Im
Auslieferungsstand fehlt sie; Rollen mit `tier-overrides` und Rollen ohne Rang werden übersprungen.

**Geänderte Rollen-Templates (Stufe 6b):** `orchestrator` 8.28.0, `junior-developer` 1.9.0, `senior-developer` 1.12.0,
`developer` 4.12.0, `bug-feature-analyzer` 1.8.0; `rules/1-generic/spec-plan-workflow.md` verweist für die Rolle auf
Orchestrator §4.

#### Projektangaben zur Skala (Etappe 6c)

Quelle: `scripts/lib/routing_scale.py` (`merge_scale`, `known_rule_levels`, `ScaleResult`),
`scripts/lib/routing_manifest.py` (`_Resolver.merge_scale`), `scripts/lib/routing_fragments.py` (`_envelope_problem`),
`scripts/lib/config.py` (`plain_keys`), `config/project-config.schema.json`. Spec: `SPEC-intent-routing-manifest` IC-17,
OE-22 bis OE-25 (`docs/plans/2027-01-01-intent-routing-stages-2-9-overview-plan.md`).

Ein Projekt legt eigene Komplexitätsklassen an, verfeinert Framework-Klassen um Kriterien, ändert den Standard und
einzelne Zellen der Matrix. Ohne Projekteintrag bleibt jede Ausgabe byteidentisch. Ein Fehler in den Projektangaben lässt
die ganze Skala und Matrix des Frameworks gelten; bei Drift (siehe unten) gilt der feste Rückfall.

```yaml
# .meta-config/project.yaml
routing-extensions:
  schema: 1
  complexity:
    levels:
      x-C2b:                           # eigene Namen beginnen mit x-
        after: C2                      # Platz: direkt über C2
        base: C3                       # zählt für Zellen, Regeln und Modell wie C3
        short: "fremder Dienst über fertige Bibliothek"
        takes: [new-dependency]        # Kriterium wandert samt Beispielen von C3 hierher
        criteria:
          - id: x-external-service
            ask: "Ruft der geänderte Code einen fremden Dienst auf?"
            yes: "Zahlungsanbieter über dessen Bibliothek anbinden."
      C3:                              # vorhandene Klasse verfeinern: nur ergänzen
        criteria:
          - id: x-billing-run
            ask: "Ändert sich die Reihenfolge im Rechnungslauf?"
            yes: "Gutschriften vor den Rechnungen buchen."
routing-overrides:
  complexity: {default: C2}
  selections:
    implement:
      cells:
        - {size: S, level: x-C2b, role: developer, replaces: senior-developer}
```

- **Eigene Klasse** (`routing-extensions.complexity.levels.<name>`): Name `x-` + Großbuchstabe + bis zu sieben
  Buchstaben oder Ziffern; Pflichtfelder `after` und `base` (Framework-Klassen), `short` (2–80 Zeichen) und mindestens
  `takes` oder `criteria`; höchstens vier eigene Klassen. Jeder Eintrag mit `after` oder `base` zählt als eigene
  Klasse, jeder andere verfeinert eine Framework-Klasse. `x-`-Namen sind für Projekte reserviert; das Framework vergibt
  sie nie.
- **Verfeinerte Framework-Klasse:** trägt nur `criteria` (1–8 je Klasse und Quelle); jeder andere Schlüssel ist ein
  Fehler. Framework-Klassen lassen sich nicht löschen oder umbenennen, Projekte legen keine Größenklasse an.
- **Kriterien:** eigene IDs beginnen mit `x-`; Form und Textregeln entsprechen IC-17 (`ask` bis 160 Zeichen mit `?`,
  Beispiele bis 100 Zeichen). `takes` verschiebt ein Framework-Kriterium samt Beispielen in die Projektklasse; nötig,
  weil die Skala von hoch nach niedrig ausgewertet wird. Ein Kriterium lässt sich nur einmal über `takes` verteilen. Aus
  der Klasse mit `floor-for` gibt `takes` nichts ab: der Eintrag wirkt nie (Sync `routing.scale-drift`, Speichern
  HTTP 400); Projekte setzen `floor-for` nicht.
- **Zelle** (`routing-overrides.selections.implement.cells`): Liste aus Objekten mit genau `size`, `level`, `role`,
  `replaces`; `size` ist `S`, `M`, `L` oder `XL`, `role` eine bekannte Rolle außer `orchestrator`, `replaces` der
  Framework-Wert, der ohne den Eintrag gälte. Doppelte Zellen oder ein fehlendes `replaces` sind ein Fehler. Eine eigene
  Klasse erbt die ganze Spalte ihrer `base`; geerbt wird der Framework-Wert der Spalte, auch wenn das Projekt eine Zelle
  der `base` ändert (OE-24). Geerbte Zellen folgen dem Framework ohne Zutun.
- **Standard** (`routing-overrides.complexity.default`): eine wirksame Klasse; ohne Eintrag gilt der Framework-Standard
  (`C2`). Der Standard verschiebt die Untergrenze nicht.
- **`yes`/`no` in `project.yaml`:** PyYAML liest unquotierte Schlüssel `yes:`/`no:` als Wahrheitswerte; der Lader gibt
  sie über `plain_keys` als Namen zurück. Anführungszeichen sind nicht nötig (OE-22).
- **Konsumenten:** `_rating.md`, `_selections.md` und die Matrix (`DEVELOPER_MATRIX`) zeigen Projektklassen ohne
  Sonderfall: in der Reihenfolge der wirksamen Skala und mit den Zellen der Spalte ihrer `base`.
- **Grenze der Genauigkeit:** Eine höhere Zahl eigener Klassen belegt keine genauere Einstufung. Jede Klasse ist eine
  weitere Stufe, die das LLM weiterhin über ihre Kriterien beantworten muss.

**Fehler und Drift.** Ein Verstoß gegen die Grenzen (unbekannter `x-`-Name als Tippfehler, falscher Name, fehlendes
`after`/`base`, zwei Klassen am selben Platz, `base` unterhalb von `after`, ungültiges Kriterium oder `floor-for`, falsche
Zelle) ist `routing.invalid-scale`: der Sync bricht ab, `--validate` meldet ERROR, Speichern antwortet HTTP 400. Bei
einem Fehler gelten die Skala und Matrix des Frameworks.

Verweist ein Projekteintrag auf etwas, das ein Framework-Update entfernt oder umbenannt hat, gilt `routing.scale-drift`
(WARNING mit Fundort und Korrektur) und ein fester Rückfall; der Sync läuft weiter, das Speichern weist neu eingeführte
Drift ab (HTTP 400, `ValueError`), bestehende Drift an anderer Stelle bleibt speicherbar. `base` muss `after` sein oder
die Framework-Klasse direkt darüber: liegt eine Framework-Klasse dazwischen, ist es Drift (OE-23); unterhalb von `after`
ist es ein Fehler. Eine Projektregel, die eine weggefallene Framework-Klasse nennt, verliert diesen Namen auf
dieselbe Weise; bleibt keine Klasse übrig, ruht die Regel. Ein unbekannter `x-`-Name bleibt auch in einer Regel ein
Fehler (OE-25). Die Rückfall-Tabelle aus IC-17:

| Änderung im Framework | Rückfall |
|---|---|
| Kriterium aus `takes` entfernt, umbenannt oder in die Klasse mit der Untergrenze verschoben | dieser Eintrag in `takes` zählt nicht; die Klasse behält ihre übrigen Kriterien |
| Klasse des Projekts hat danach kein Kriterium mehr | sie ruht samt ihren Zellen; ihre Aufgaben stuft das Raster des Frameworks ein |
| `complexity.default` nennt eine ruhende Projektklasse | es gilt der Standard des Frameworks |
| Neue Framework-Klasse zwischen Projektklasse und ihrer `base` | die Projektklasse bleibt direkt über `after`, `base` und Zellen bleiben |
| Framework-Klasse aus `after` oder `base` gibt es nicht mehr | die Projektklasse ruht, ihre `takes` gehen zurück |
| Framework-Klasse aus `cells`, `complexity.default`, einem Gegenbeispiel (`level`) oder einer verfeinerten Klasse gibt es nicht mehr | der Eintrag zählt nicht; es gilt der Wert des Frameworks |

**Weitere Meldungen.** `routing.cell-outdated` (WARNING) meldet jeden Sync, wenn `replaces` einer Zelle nicht mehr dem
aktuellen Framework-Wert der Spalte entspricht; die Projektrolle bleibt bis dahin wirksam. Die Zelle bestätigen heißt:
`replaces` auf den neuen Framework-Wert setzen. `routing.floor-role-changed` (WARNING) erscheint bei jeder Zelle der
Klasse mit `floor-for` oder einer höheren Klasse, die eine andere Rolle nennt als das Framework. Beide Warnungen
blockieren kein Speichern. Die wirksamen Einträge listet der Sync in der Zeile `routing-overrides: in effect: …`
(`complexity.<Klasse>`, `complexity.default`, `implement.<Größe>/<Klasse>`).

Für das Framework selbst gilt: Wer ein Kriterium oder eine Klasse entfernt, umbenennt oder verschiebt, nennt im
CHANGELOG den alten und den neuen Namen.

#### Geschützte Trigger

Schutzliste sind die Framework-Trigger der Rollen in `tier-override-policy.security-critical-roles`
(`config/role-defaults.yaml`; derzeit `security-auditor`, `code-reviewer`) — heute `Security`, `Audit`, `OWASP`
(`security-auditor`) und `Code Review`, `Code-Qualität`, `Audit` (`code-reviewer`). Die Übereinstimmung zählt per
`exact` oder `token` (`match_triggers`, `scripts/lib/routing_text.py`).

| Quelle | Treffer auf einen geschützten Trigger |
|---|---|
| Skill (`triggers`, `examples`) | **Fehler** `routing.protected-trigger`, Sync-Abbruch |
| Plugin, an einer anderen Rolle | **Fehler** `routing.protected-trigger`, Sync-Abbruch |
| Plugin, Trigger den das Framework für dieselbe Rolle schon führt | Bestand, keine Meldung |
| `routing-extensions`, `project-roles`, `routing-overrides` | erlaubt, WARNING `routing.protected-trigger` bei jedem Sync und Hinweis beim Speichern |

Der Projekteigentümer entscheidet über sein Projekt selbst, soll die Umleitung aber sehen. Die Liste gilt auch dann, wenn
die geschützte Rolle im Projekt inaktiv ist.

#### Meldungen und Prüfungen

- **Fehler (Sync-Abbruch vor dem ersten Schreiben, ERROR in `--validate`, HTTP 400 beim Speichern):**
  `routing.invalid-entry`, `routing.invalid-scale` (Skala oder Matrix im Manifest oder in Projektangaben),
  `routing.field-not-allowed`, `routing.unsupported-schema`, `routing.unknown-role`, `routing.protected-trigger`
  (Skill/Plugin), `routing.owner-conflict`.
- **Warnungen:** `routing.skill-not-approved`, `routing.protected-trigger` (Projektquellen), `routing.scale-drift`
  (Grace-Code: Speichern weist neu eingeführte Drift ab), `routing.cell-outdated`, `routing.floor-role-changed`,
  `config.deprecated-key`, `routing.inactive-role`, `routing.selection-size`, `routing.security-rule-disabled`,
  `routing.security-role-inactive`, `routing.budget` (für `_selections.md` über 6.000 Bytes oder `_rating.md` über
  8.500 Bytes), `routing.matrix-clamped`.
- Format jeder Meldung: `<code>: <quelle>: <pfad>: <text>`.
- `check_routing_fragments` (`scripts/lib/consistency/routing_fragments_check.py`, eingehängt in
  `scripts/consistency-check.py`) prüft im Framework-Repo **alle** ausgelieferten Fragmente, auch die inaktiver Skills und
  Plugins (`everything=True`).
- `check_routing_targets` läuft am Sync-Ende und meldet WARNING `routing.target-missing`, wenn eine aktive Skill-Rolle
  keine Wrapper-Datei beim Provider hat.

**Sprache der Begriffe.** `triggers` sind kanonisch und sprachneutral: sie sind die einzige Quelle der Routing-Begriffe und werden unverändert durch alle Provider und Sprachen gereicht. Sprachliche Nuance liegt ausschließlich in `examples`: eine Liste ist sprachneutral, ein sprachgetagtes Mapping nutzt die Schlüssel `de` und `en` (Aliase `de` → `deutsch`, `en` → `english`). Der Generator löst die Variante über `COMMUNICATION_LANGUAGE` auf (`_select_examples`, `scripts/lib/delegation_table.py:267`) und fällt bei unbekanntem Schlüssel deterministisch auf die erste Variante zurück (nur Log als INFO `routing.examples-language-fallback`). Die 16 Einträge in `config/routing-language.yaml:keyword_allow` sind die eingefrorene Ist-Menge historisch gewachsener DE-Keywords (Entscheidung D-H3): bestehende DE-Keywords bleiben erlaubt, neue Umlaut- oder Stoppwort-Keywords sind verboten und die Liste darf nur schrumpfen (`PHASE0_ALLOW_MAX = 16`, Ratchet in `tests/test_routing_keywords_language_neutral.py`, Guard in `tests/test_routing_language_guard.py`).

### Kollisionen lesen und lösen

Quelle: `scripts/lib/consistency/routing_collisions.py` (`find_collisions`, `check_routing_collisions`, `is_resolved`), `scripts/lib/routing_text.py` (`match_triggers`); Regeln und Schweregrade: Spec `SPEC-intent-routing-manifest` IC-9.

Verglichen werden Trigger von Keyword-Rollen und Signale aktiver Pipelines, jeweils zwischen **verschiedenen Besitzern** (Rolle gegen Rolle, Rolle gegen Pipeline, Pipeline gegen Pipeline). Datenquelle im Projekt ist das effektive Modell, eingeschränkt auf die aktiven Zielrollen (`model.targets`); Pipelines kommen aus `effective_signal_pipelines`. Besitzer einer Pipeline ist `pipeline:<name>`.

| Regel | Definition (ohne Groß-/Kleinschreibung) | Beispiel |
|---|---|---|
| `exact` | gleicher Text | `Docs` ↔ `docs` |
| `token` | alle Wörter des einen stehen zusammenhängend im anderen; Trennung an Leerzeichen, `-`, `/`; Satzzeichen am Wortrand werden entfernt (`OWASP.` = `OWASP`) | `docs` ↔ `sdk docs` |
| `substring` | ein einzelnes Wort ab 4 Zeichen steckt in einem Wort des anderen | `design` ↔ `systemdesign` |

Ein Paar zählt nur in der **stärksten** zutreffenden Regel (`exact` vor `token` vor `substring`). Der Paartext `<besitzer>:<trigger> ~ <besitzer>:<trigger>` ist sortiert; `~` und `:` sind reine Trennzeichen des Schlüssels und werden nie zerlegt. Gehört derselbe Trigger drei Rollen, entstehen drei Paare und drei Einträge. Trigger derselben Rolle kollidieren nie; `name_only`-Rollen zählen nicht mit.

**Schweregrade je Oberfläche** (ein Paar ohne Eintrag):

| Regel | Framework (`consistency-check.py`) | Projekt `--validate` | Projekt-Sync | Admin speichern |
|---|---|---|---|---|
| `exact` | ERROR | ERROR | WARNING | HTTP 400 (ERROR) |
| `token` | ERROR | WARNING | INFO | Hinweis (WARNING) |
| `substring` | WARNING | INFO | keine Meldung | Hinweis (WARNING) |

`substring` geht nie über WARNING hinaus. Ein Sync bricht wegen einer Kollision **nie** ab. Prüf-Kennungen: `routing.collision` (Paar ohne Eintrag) und `routing.collision-baseline` (unbrauchbarer, veralteter oder doppelter Eintrag; im Projekt ohne `resolved_by` oder mit nicht gedecktem `resolved_by`: ERROR in `--validate` und Admin, WARNING im Sync; veraltet oder doppelt im Projekt: WARNING, im Framework ERROR).

**Umfang und Bestand.** Ein Projekt erhält keine Meldung für Paare, deren beide Trigger Bestand sind. Bestand entscheidet sich am **Text**, nicht an der Quelle: ein Override, der Framework-Trigger wiederholt und einen unkritischen ergänzt, erzeugt keinen Befund. Gemeldet wird nur, was mindestens einen eigenen Trigger des Projekts enthält.

**Einträge.** Ein Paar gilt nur als gelöst, wenn es einen eigenen Eintrag mit `resolved_by` hat; Priorität oder `not_for` ohne Eintrag ändern nichts am Befund.

- **Framework:** `config/routing/collision-baseline.yaml`. Gemessener Bestand vom 2027-01-01: **629 Paare** (`exact` 4, `token` 78, `substring` 547), davon offen: `exact` 1, `token` 78, `substring` 547. Bekannte offene Paare erscheinen in `consistency-check.py` nur als eine INFO-Summenzeile (`routing.collision: known routing collisions: exact 1, token 78, substring 547`). Die Datei wird nur geschrieben mit `python3 scripts/lib/consistency/routing_collisions.py --write` (vorhandene Einträge behalten `resolved_by` und `reason`, verschwundene Paare entfallen, neue kommen ohne `resolved_by` dazu; sortiert, eine Zeile je Paar). **Nur schrumpfen** — jede Vergrößerung ist eine Review-Entscheidung (Zahl im Test gepinnt). Fehlt die Baseline, ist das ein ERROR.
- **Projekt:** `routing-overrides.resolved-collisions` in `.meta-config/project.yaml`. Schlüssel ist neu (Stufe 4), **keine Übergangsfrist**; ein unbekanntes Feld, ein leerer `pair` oder ein ungültiges `resolved_by` ist der sofortige Fehler `routing.invalid-entry` (HTTP 400, Sync-Abbruch).

```yaml
# .meta-config/project.yaml
routing-overrides:
  resolved-collisions:
    - pair: "developer:Bugfix ~ tester:Bugfix"
      resolved_by: accepted
      reason: "tester prüft den Bugfix, developer behebt ihn."
```

| Feld | Pflicht | Bedeutung |
|---|---|---|
| `pair` | ja | sortierter Paartext `<besitzer>:<trigger> ~ <besitzer>:<trigger>`; löst genau dieses eine Paar |
| `resolved_by` | ja (Projekt) | `accepted`, `not_for` oder `priority` |
| `reason` | bei `accepted` | 1–250 Zeichen nach IC-7 (Textregeln wie oben; `;` ist hier erlaubt) |

- `accepted` verlangt einen nicht leeren `reason`.
- `not_for` wird nachgeprüft: zwischen den beiden Besitzern muss ein `not_for`-Fall auf den anderen zeigen.
- `priority` wird nachgeprüft: die beiden Rollen müssen verschiedene Prioritäten haben; Pipelines haben keine Priorität und sind mit `priority` nicht auflösbar.
- Ein Eintrag ohne `resolved_by` ist im Projekt ungültig; ein Eintrag mit `resolved_by`, den die Routing-Daten nicht decken, meldet `routing.collision-baseline`. Ein Eintrag ohne zugehöriges Paar (veraltet) oder ein doppelter Eintrag muss entfernt werden.

**Warnung: `--validate` scheitert an eigenen exakten Kollisionen.** Seit Stufe 4 nimmt `--validate` die Kollisionsbefunde der Oberfläche `validate` in die strengen Befunde auf und zählt ERRORs wie die übrigen: eine eigene exakte Kollision endet mit **Exit 1** (ERROR `routing.collision`). Das kann die CI eines Projekts brechen; der Sync läuft weiter (WARNING). Zwei Auswege:

1. **Auflösung eintragen:** passenden Eintrag in `routing-overrides.resolved-collisions` schreiben (Beispiel oben; in der Admin-UI **Accept overlap** mit Pflicht-Begründung; **Withdraw** nimmt sie für andere Regeln (`token`/`substring`) zurück, für exakte Paare ist der Knopf `aria-disabled` — fokussierbar, löst aber nichts aus, bis ein Trigger geändert ist).
2. **Trigger ändern oder verzichten:** einen der beiden Trigger schärfen/entfernen oder den neuen Trigger im Projekt nicht aufnehmen (Trigger-Verzicht).

**Orte der Ausgabe.** `python3 scripts/consistency-check.py` prüft das Framework (alle Rollen und Fragmente, auch inaktive; neue Paare als Befund, bekannte als Summenzeile). `python3 scripts/sync.py --validate` und der Sync prüfen das Projekt (Oberflächen `validate` und `sync`). Die Admin-UI zeigt die Hinweise im Routing-Modell unter `collisions` (Feldbeschreibung: `docs/api/admin-ui-reference.md`).

### Projekt-Szenarien schreiben (`.meta-config/routing-scenarios.yaml`)

Ein Projekt legt eigene Routing-Szenarien in `.meta-config/routing-scenarios.yaml` ab. Die
kostenlose Prüfung läuft offline und ohne Provider:
`python3 scripts/run_role_routing_eval.py --check --project <pfad>`. Sie belegt eindeutige
Daten, nicht das Verhalten eines LLM. Der Framework-Lauf ohne `--project` prüft den einen
Routing-Katalog unter `tests/routing-llm-eval/roles/` (`catalog.generated.yaml` +
`catalog.manual.yaml`); `tests/routing-llm-eval/catalog.behavior.yaml` enthält nur
behaviorale Fälle und gehört nicht zur Regelebene.

```yaml
# .meta-config/routing-scenarios.yaml
schema: 1
cases:
  - id: x-bug-fix-de
    task: "Behebe den Bug in der Preisberechnung."
    expected:
      target: "pipeline:bugfix"
      accept: [developer]
      not: [feedback]
  - id: x-triage-en
    task: "Please triage the issue for me."
    expected:
      target: bug-feature-analyzer
      tier_escalation: true
  - id: x-review-de
    task: "Prüfe die Änderung auf Lesbarkeit."
    expected:
      target: code-reviewer
```

- **Hülle:** `schema: 1` ist optional (Standard `1`); ein anderer Wert ist ein Fehler.
  `cases` ist eine Liste. Jeder Fall braucht `id`, `task` und `expected.target`.
- **IDs:** Projektfälle beginnen mit `x-` (`x-…`); doppelte IDs sind ein Fehler.
- **Aufgabe:** `task` darf nicht mit `-` beginnen (sonst würde der Text vom
  Provider-Wrapper als Option gelesen), keinen führenden/folgenden Leerraum enthalten und
  nicht leer sein. Verboten sind `|`, `` ` ``, `<`, `>`, `{`, `}`, Steuer- und
  Formatzeichen; `;` ist im Task erlaubt.
- **Ziele:** `expected.target` ist eine Rolle, `pipeline:<name>` oder `ASK`;
  `expected.accept` (optional) nennt weitere akzeptierte Ziele, `expected.not` (optional)
  verbotene Ziele und darf `expected.target` nicht enthalten. `tier_escalation` ist
  bool und wird in der Regelprüfung nicht ausgewertet. `core`, `group` und `lang` sind
  Katalog-Metadaten; `heldout: true` verschiebt einen Fall in die eigene `heldout`-Zeile.
- **Bekannt und aktiv:** Jedes Ziel muss dem effektiven Projektmodell bekannt sein; ein
  unbekanntes Ziel ist ein Fehler (Exit 1). Ein inaktives Ziel (oder eine Pipeline ohne
  Signale) wird **übersprungen** und gezählt, auch wenn `accept` eine aktive Rolle nennt.
- **Lage:** `--check` bestimmt je Fall die Trigger-Lage aus den Regeln `exact`/`token`
  (`eindeutig`, `mehrdeutig`, `irreführend`, `kein Treffer`) und löst `mehrdeutig` über
  geprüfte Kollisionseinträge des Projekts auf. Im Projekt gibt es keine Trigger-Baseline:
  jeder `irreführend`-Fall außerhalb von `heldout`/`ASK` ist ein Fehler.
- **Fehlende Datei:** Fehlt `.meta-config/routing-scenarios.yaml`, lautet die Ausgabe
  `keine Szenarien: <pfad> fehlt` und der Exitcode ist 0.
- **Exitcodes:** 0 in Ordnung, 1 Prüffehler (unbekanntes Ziel, Modellverletzung,
  `irreführend` über der Baseline), 2 unlesbare/ungültige Szenariendatei oder nicht
  ladbare Projekt-/Modell-Konfiguration.

Die Ausgabe nennt je Lage eine Zeile, dazu `heldout`, `ASK`, `aufgelöst` und
`übersprungen` (mit Fall-IDs) und endet mit dem Satz
„Die Prüfung belegt eindeutige Daten, nicht das Verhalten eines LLM.“
