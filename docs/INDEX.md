# Dokumentations-Index

Hauptindex der Dokumentation unter `docs/`; zugleich Fallback-Index für `spec-plan-workflow` (`.meta-config/project.yaml`, Schlüssel `fallback-index`).

- Stand: 2027-01-01 — 753 Dateien unter `docs/`, davon 656 Markdown-Dateien.
- Pflege: neue Datei unter `docs/` -> hier eintragen. Titel, Status und Datum nur aus dem Dateikopf übernehmen; fehlender Status = „—“.
- Weitere Übersichten: [plans/README.md](plans/README.md), [concepts/archive/README.md](concepts/archive/README.md).
- `knowledge/wiki/index.md` ist ein separater (Wiki-)Index und hier nicht enthalten.
- Nicht-Markdown-Dateien (97; nicht einzeln indexiert): .gitkeep in adr, analysis, audits, concepts, conclusions, plans, reports, reviews, runbooks, specs, spikes, traceability; `guides/project.yaml.example`; `guides/ci/github-actions-sync-check.yml`; HTML/PNG in `ui/` (live-dashboard.html, fleet-ui.html, favicon.png, admin-ui.html, agent-graph.html); selbst gehostete Browser-Bibliotheken in `ui/vendor/` (mermaid-10.9.8.min.js, d3-7.9.0.min.js, manifest.json, NOTICE.txt); 29 Rohlogs unter `analysis/evidence/2026-12-14-antigravity-logs/` (dort über `INDEX.md` erschlossen); 12 Rohlogs unter `analysis/evidence/2026-12-14-antigravity-tool-registry-logs/` (dort über `INDEX.md` erschlossen); 33 Rohlogs unter `analysis/evidence/2026-12-20-antigravity-gate-probes/` (dort über `INDEX.md` erschlossen).

## Root-Dateien

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [test-scenario.md](test-scenario.md) | Test-Szenario — Smart-Light IoT Controller | Entwurf | 2026-05-24 |
| [CI_GATES.md](CI_GATES.md) | CI Workflows and Approval Gates | — | 2026-12-13 |
| [hook-latency-baseline.md](hook-latency-baseline.md) | Hook latency baseline (#1169) | — | 2026-11-20 |
| [CODEBASE_OVERVIEW.md](CODEBASE_OVERVIEW.md) | CODEBASE_OVERVIEW — agent-meta | — | — |
| [issue-labels.md](issue-labels.md) | Issue labels — agent-meta (generiert von `sync.py`) | — | — |
| [RELEASE_GATES.md](RELEASE_GATES.md) | Mechanized Pre-Release Gates | — | — |
| [REQUIREMENTS.md](REQUIREMENTS.md) | Anforderungen — agent-meta | — | — |
| [agent-mindmap.md](agent-mindmap.md) | Agenten-Übersicht | — | — |
| [process-capability-gaps.md](process-capability-gaps.md) | Prozess-/Capability-Gaps — Fortschritts-, Ausführungs- und Verifikationssystem | — | — |
| [spec-plan-workflow-coverage.md](spec-plan-workflow-coverage.md) | Spec/Plan-Workflow — Coverage-Matrix | — | — |
| [test-validation-checklist.md](test-validation-checklist.md) | Test Validation Checklist — SE Framework Extensions | — | — |

## analysis (50)

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [analysis/274-industry-bestpractices.md](analysis/274-industry-bestpractices.md) | Industry Best Practices: Agentic Systems (#274) | — | 2026-06-15 |
| [analysis/276-architecture-robustness-audit.md](analysis/276-architecture-robustness-audit.md) | Audit: Architecture Robustness (Issue #276) | — | 2026-06-15 |
| [analysis/402-systemaudit-kernziele.md](analysis/402-systemaudit-kernziele.md) | Systemaudit: Kernziele (Issue #402) | — | 2026-08-06 |
| [analysis/2026-09-30-provider-audit-docs-part1.md](analysis/2026-09-30-provider-audit-docs-part1.md) | Provider Audit — Online-Doc Contract Comparison (Part 1) | — | 2026-09-30 |
| [analysis/2026-09-30-provider-audit-docs-part2.md](analysis/2026-09-30-provider-audit-docs-part2.md) | Provider Audit — Online-Doc Contract Comparison (Part 2) | — | 2026-09-30 |
| [analysis/2026-09-30-provider-audit-generation.md](analysis/2026-09-30-provider-audit-generation.md) | Provider Audit — AGENT-Artifact Generation (9 Providers) | — | 2026-09-30 |
| [analysis/2026-09-30-provider-audit-runtime-consolidation.md](analysis/2026-09-30-provider-audit-runtime-consolidation.md) | Provider Audit — Phase C Runtime Consolidation (Single Source of Truth) | — | 2026-09-30 |
| [analysis/2026-10-11-context-budget-provider-study.md](analysis/2026-10-11-context-budget-provider-study.md) | Context-Budget-Studie — was die 9 Provider tatsächlich laden und was es kostet | FINAL (Evidenzbasis, keine Spezifikation); Nachtrag §10 (Rev… | 2026-10-11 |
| [analysis/2026-10-11-context-tokenizer-measurement.md](analysis/2026-10-11-context-tokenizer-measurement.md) | Kontext-Messung: Bytes und Token je Artefakt | Messung Bytes real, Token approximiert (Bytes / 4) — Tokeniz… | 2026-10-11 |
| [analysis/2026-10-22-opencode-permission-precedence.md](analysis/2026-10-22-opencode-permission-precedence.md) | Permission-Rangfolge in Opencode (OQ-1) — Evidenz | — | 2026-10-22 |
| [analysis/2026-11-11-hook-api-ask-permission.md](analysis/2026-11-11-hook-api-ask-permission.md) | Hook-API-Prüfung: 'ask'-Permission vs. exit 2 | Analyse (Vorbedingung für Task 1 der Phase D), kein Beschlus… | 2026-11-13 |
| [analysis/2026-11-14-audit-prioritization.md](analysis/2026-11-14-audit-prioritization.md) | Audit-Priorisierung agent-meta — 2026-11-14 | Analyse (kein Beschluss) | 2026-11-14 |
| [analysis/2026-11-14-fable-concept-audit.md](analysis/2026-11-14-fable-concept-audit.md) | Grobe Konzeptprüfung agent-meta — 2026-11-14 | Analyse (kein Beschluss) | 2026-11-14 |
| [analysis/2026-11-14-fable-provider-hooks-audit.md](analysis/2026-11-14-fable-provider-hooks-audit.md) | Vertiefte Konzeptprüfung: Provider-Agnostik + Hooks (Claude / Opencode v2) | Analyse (kein Beschluss) | 2026-11-14 |
| [analysis/2026-11-14-fable-viz-extensions-audit.md](analysis/2026-11-14-fable-viz-extensions-audit.md) | Audit: viz, Extensions-Mechanik, ReqogniLoom-Integration, Agent Meta gesamt | Analyse (kein Beschluss) | 2026-11-14 |
| [analysis/2026-11-15-fable-framework-settings-audit.md](analysis/2026-11-15-fable-framework-settings-audit.md) | Framework-Settings-Audit agent-meta — 2026-11-15 (Fable) | Analyse (kein Beschluss) | 2026-11-15 |
| [analysis/2026-11-15-fable-language-feature-audit.md](analysis/2026-11-15-fable-language-feature-audit.md) | Audit: Sprach-Feature (Language / Speech-Mode) — warum es nicht greift | Analyse (kein Beschluss) | 2026-11-15 |
| [analysis/2026-11-15-fable-orchestration-rollout-audit.md](analysis/2026-11-15-fable-orchestration-rollout-audit.md) | Audit: Orchestrierungs-Einstellungen & -Modus — Rollout je Provider | Analyse (kein Beschluss) | 2026-11-15 |
| [analysis/2026-11-15-fable-verification-of-unchecked.md](analysis/2026-11-15-fable-verification-of-unchecked.md) | Verifikation der „NICHT GEPRÜFT / Lücken“-Punkte der Audits 2026-11-14/15 | Analyse (kein Beschluss) | 2026-11-15 |
| [analysis/2026-04-template-gap-analysis.md](analysis/2026-04-template-gap-analysis.md) | Template Gap-Analyse — Stand 2026-04-01 | — | — |
| [analysis/2026-11-20-agent-id-evidence.md](analysis/2026-11-20-agent-id-evidence.md) | Evidence: `agent_id` / `agent_type` in the PreToolUse payload (#1250, #1210) | evidence note, not a design decision. Recorded 2026-11-20 for PR 4.2. | 2026-11-20 |
| [analysis/2026-11-20-audit-top5-admin-ui-a11y.md](analysis/2026-11-20-audit-top5-admin-ui-a11y.md) | Audit: Admin-UI — Security + Accessibility (PR 0.5 / P32, Stufe A) | — | 2026-11-20 |
| [analysis/2026-11-20-audit-top5-doc-truth.md](analysis/2026-11-20-audit-top5-doc-truth.md) | DOCUMENTATION-TRUTH Audit — Roadmap PR 0.5 / P32 (Stufe A) | done | 2026-11-20 |
| [analysis/2026-11-20-audit-top5-knowledge-lint.md](analysis/2026-11-20-audit-top5-knowledge-lint.md) | Knowledge-Lint Audit — PR 0.5 / P32 (Stufe A) | — | 2026-11-20 |
| [analysis/2026-11-20-audit-top5-test-suite.md](analysis/2026-11-20-audit-top5-test-suite.md) | Audit: Test-Suite (P32 / PR 0.5 / E-06) | — | 2026-11-20 |
| [analysis/2026-11-20-issue-946-decision-table.md](analysis/2026-11-20-issue-946-decision-table.md) | Entscheidungstabelle #946 / PR 1.4 — Konfigurations-Hygiene (Entwurf) | **ENTWURF — dem Nutzer vorzulegen.** Es wurde **nichts gelöscht**, kein | 2026-11-20 |
| [analysis/2026-12-25-config-defaults-audit.md](analysis/2026-12-25-config-defaults-audit.md) | Audit: Projekt-Config und Framework-Defaults | ABGESCHLOSSEN | 2026-12-25 |
| [analysis/2026-12-30-intent-routing-analysis.md](analysis/2026-12-30-intent-routing-analysis.md) | Intent-Routing des Orchestrators: Analyse (2026-12-30) | — | 2026-12-30 |
| [analysis/2026-12-31-fleet-host-connector-audit.md](analysis/2026-12-31-fleet-host-connector-audit.md) | Audit: Fleet Host-Connector (Spec, ADR, Plan, Entscheidungsstand) gegen Code und v15-Entwurf | ABGESCHLOSSEN | 2026-12-31 |
| [analysis/analysis-2026-12-13-review-provenance-778.md](analysis/analysis-2026-12-13-review-provenance-778.md) | Analyse: Review-Provenienz — Quellklassen und Prüfstatus der Review-Rollen (F-5) | FINAL | 2026-12-13 |
| [analysis/analysis-2026-12-13-mcp-tool-needs-778.md](analysis/analysis-2026-12-13-mcp-tool-needs-778.md) | Analyse: MCP-/Tool-Bedarf — Bedarfsentscheidung je Item (F-4) | FINAL | 2026-12-13 |
| [analysis/2027-01-01-intent-routing-implementation-review.md](analysis/2027-01-01-intent-routing-implementation-review.md) | Umsetzungs-Review: Intent-Routing Stufen 1a, 1b, 1c | ABGESCHLOSSEN | 2027-01-01 |

### analysis/evidence

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [analysis/evidence/2026-09-30-entry-file-verification.md](analysis/evidence/2026-09-30-entry-file-verification.md) | Evidence — Entry-/Kontextdatei-Verifikation (Phase B) | — | 2026-09-30 |
| [analysis/evidence/2026-09-30-regression-tests.md](analysis/evidence/2026-09-30-regression-tests.md) | Regression Tests — Provider-Audit OpenCode v2 (Phase D) | — | 2026-09-30 |
| [analysis/evidence/2026-09-30-runtime-claude-antigravity.md](analysis/evidence/2026-09-30-runtime-claude-antigravity.md) | Runtime Evidence — Claude Code + Gemini/Antigravity (real harness load) | — | 2026-09-30 |
| [analysis/evidence/2026-09-30-runtime-codex-kimi-zcode.md](analysis/evidence/2026-09-30-runtime-codex-kimi-zcode.md) | Runtime-Evidenz — Codex (D1) · KimiCode (H6) · ZCode (H5) | — | 2026-09-30 |
| [analysis/evidence/2026-09-30-runtime-continue.md](analysis/evidence/2026-09-30-runtime-continue.md) | Runtime-/Schema-Evidenz — Continue (H7 Auto-Discovery · H8 SSE-'headers' · H9 'skills' · bare Model-Alias) | — | 2026-09-30 |
| [analysis/evidence/2026-09-30-runtime-mammouth-copilot.md](analysis/evidence/2026-09-30-runtime-mammouth-copilot.md) | Runtime-Evidenz — Mammouth (H10 / MM-2 / MM-4) · Copilot (Artefakt-Validierung) | — | 2026-09-30 |
| [analysis/evidence/2026-09-30-runtime-opencode-v1.md](analysis/evidence/2026-09-30-runtime-opencode-v1.md) | Runtime Evidence — Opencode **v1** (real harness load + dispatch errors) | — | 2026-09-30 |
| [analysis/evidence/2026-09-30-runtime-opencode-v2.md](analysis/evidence/2026-09-30-runtime-opencode-v2.md) | Runtime Evidence — Opencode **v2** (installability + schema validation) | — | 2026-09-30 |
| [analysis/evidence/2026-10-22-opencode-jsonc-loading.md](analysis/evidence/2026-10-22-opencode-jsonc-loading.md) | Evidence — Ladeverhalten 'opencode.json' + 'opencode.jsonc' | — | 2026-10-23 |
| [analysis/evidence/2026-12-08-gemini-cli-hook-source-pin.md](analysis/evidence/2026-12-08-gemini-cli-hook-source-pin.md) | Gemini CLI hook source-pin evidence (PR C prerequisites, #1430) | — | 2026-12-08 |
| [analysis/evidence/2026-12-10-gemini-cli-hook-u3-payload-exit.md](analysis/evidence/2026-12-10-gemini-cli-hook-u3-payload-exit.md) | Gemini CLI hook U3 (payload/exit semantics) + cwd anchor - source pin | — | 2026-12-10 |
| [analysis/evidence/2026-12-14-runtime-antigravity-gates.md](analysis/evidence/2026-12-14-runtime-antigravity-gates.md) | Runtime-Evidenz — Antigravity-Gates (#860 / #1432) | ABGESCHLOSSEN | 2026-12-14 |
| [analysis/evidence/2026-12-14-antigravity-tool-registry-probe.md](analysis/evidence/2026-12-14-antigravity-tool-registry-probe.md) | Runtime-Evidenz — Antigravity Tool-Registry-Probe (#1577) | ABGESCHLOSSEN | 2026-12-14 |
| [analysis/evidence/2026-12-14-hermes-source-probe.md](analysis/evidence/2026-12-14-hermes-source-probe.md) | Evidenzbericht — Hermes-Plugin-/Provider-Seams (O11 Quelltext-Probe) | ABGESCHLOSSEN | 2026-12-14 |
| [analysis/evidence/2026-12-15-hermes-runtime-probe.md](analysis/evidence/2026-12-15-hermes-runtime-probe.md) | Evidenzbericht — Hermes-Runtime-Probe (O19) in laufender 1.0.6, P1–P8 + Korrekturen K1–K10 | TEILWEISE (W0b-Freigabe ja) | 2026-12-21 |
| [analysis/evidence/2026-12-20-antigravity-gate-probes.md](analysis/evidence/2026-12-20-antigravity-gate-probes.md) | Runtime-Evidenz — Antigravity-Gate-Proben (#1432), `agy` 1.6.1 | ABGESCHLOSSEN | 2026-12-20 |

### analysis/runbooks

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [analysis/runbooks/antigravity-runtime-probe.md](analysis/runbooks/antigravity-runtime-probe.md) | Antigravity-Runtime-Runbook — Restgates für einen Hermes-Host (#1432, #860) | WIP — Runbook vollständig; Gates R-1…R-7 auf keinem Host ausgeführt | 2026-12-21 |
| [analysis/runbooks/hermes-o19-runtime-probe.md](analysis/runbooks/hermes-o19-runtime-probe.md) | Hermes-O19-Runtime-Probe — Runbook (P1–P8, Evidenzpfad, Gate-2-Abnahme) | AUSGEFÜHRT (2026-12-21) — Lauf Hermes 1.0.6, Evidenz `TEILWEISE`/W0b-Freigabe ja | 2026-12-21 |

## plans (171)

### 2027-01

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [plans/2027-01-01-intent-routing-stages-2-9-overview-plan.md](plans/2027-01-01-intent-routing-stages-2-9-overview-plan.md) | Intent-Routing Etappen 2 bis 9 Overview Plan | APPROVED (2027-01-01) | 2027-01-01 |
| [plans/2027-01-01-handover.md](plans/2027-01-01-handover.md) | Übergabe-Prompt Intent-Routing, Fleet und offene Branches | DRAFT | 2027-01-01 |
| [plans/2027-01-01-intent-routing-stage-2-plan.md](plans/2027-01-01-intent-routing-stage-2-plan.md) | Intent-Routing Etappe 2 (Manifest) Implementation Plan | APPROVED (2027-01-01) | 2027-01-01 |
| [plans/2027-01-01-intent-routing-stage-3-plan.md](plans/2027-01-01-intent-routing-stage-3-plan.md) | Intent-Routing Etappe 3 (Fragmente) Implementation Plan | APPROVED (2027-01-01) | 2027-01-01 |
| [plans/2027-01-01-intent-routing-stage-4-plan.md](plans/2027-01-01-intent-routing-stage-4-plan.md) | Intent-Routing Etappe 4 (Kollisions-Lint) Implementation Plan | APPROVED (2027-01-01) | 2027-01-01 |
| [plans/2027-01-01-intent-routing-stage-5-plan.md](plans/2027-01-01-intent-routing-stage-5-plan.md) | Intent-Routing Etappe 5 (Szenarien und Regelebene) Implementation Plan | APPROVED (2027-01-01) | 2027-01-01 |
| [plans/2027-01-01-intent-routing-stage-6a-plan.md](plans/2027-01-01-intent-routing-stage-6a-plan.md) | Intent-Routing Etappe 6a (Spezialisten im Review) Implementation Plan | APPROVED (2027-01-01) | 2027-01-01 |
| [plans/2027-01-01-intent-routing-stage-6b-plan.md](plans/2027-01-01-intent-routing-stage-6b-plan.md) | Intent-Routing Etappe 6b (Umsetzung nach Größe und Komplexität) Implementation Plan | APPROVED (2027-01-01) | 2027-01-01 |
| [plans/2027-01-01-intent-routing-stage-6c-plan.md](plans/2027-01-01-intent-routing-stage-6c-plan.md) | Intent-Routing Etappe 6c (Skala und Matrix je Projekt) Implementation Plan | APPROVED (2027-01-01) | 2027-01-01 |
| [plans/2027-01-01-intent-routing-stage-7-plan.md](plans/2027-01-01-intent-routing-stage-7-plan.md) | Intent-Routing Etappe 7 (Inhalte schärfen) Implementation Plan | APPROVED (2027-01-01) | 2027-01-01 |
| [plans/2027-01-01-intent-routing-stage-8a-plan.md](plans/2027-01-01-intent-routing-stage-8a-plan.md) | Intent-Routing Etappe 8a (Admin-UI: Übersicht, „Wohin?“, Lücken, Regelebene) Implementation Plan | APPROVED (2027-01-01) | 2027-01-01 |
| [plans/2027-01-01-intent-routing-stage-8b-plan.md](plans/2027-01-01-intent-routing-stage-8b-plan.md) | Intent-Routing Etappe 8b (Admin-UI: Bearbeiten und Speichern) Implementation Plan | APPROVED (2027-01-01) | 2027-01-01 |
| [plans/2027-01-01-intent-routing-stage-9-plan.md](plans/2027-01-01-intent-routing-stage-9-plan.md) | Intent-Routing Etappe 9 (Simulation mit Modell) Implementation Plan | APPROVED (2027-01-01) | 2027-01-01 |
| [plans/2027-01-01-intent-routing-preliminary-fixes-plan.md](plans/2027-01-01-intent-routing-preliminary-fixes-plan.md) | Intent-Routing Vorab-PRs V1, V2, V3 Implementation Plan | APPROVED (2027-01-01) | 2027-01-01 |
| [plans/2027-01-01-intent-routes-correction-plan.md](plans/2027-01-01-intent-routes-correction-plan.md) | Intent-Routen: Korrektur im heutigen Format — Implementation Plan | APPROVED (2027-01-01) | 2027-01-01 |

### 2026-12

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [plans/archive/2026-12-03-bugfix-bundle-plan.md](plans/archive/2026-12-03-bugfix-bundle-plan.md) | Bugfix-Bundle 2026-12-03 — Plan | umgesetzt | 2026-12-03 |
| [plans/archive/2026-12-04-bugfix-wave-2a-1428-plan.md](plans/archive/2026-12-04-bugfix-wave-2a-1428-plan.md) | Bugfix-Welle 2 / PR-A (#1428) — Implementation Plan | umgesetzt (2026-12-04) | 2026-12-04 |
| [plans/archive/2026-12-04-bugfix-wave-2b-1201-plan.md](plans/archive/2026-12-04-bugfix-wave-2b-1201-plan.md) | Bugfix-Welle 2 / PR-B (#1201) — Implementation Plan | umgesetzt (2026-12-04) | 2026-12-04 |
| [plans/2026-12-04-framework-hygiene-wave-plan.md](plans/2026-12-04-framework-hygiene-wave-plan.md) | Framework-Hygiene-Welle (2026-12-04) — Implementation Plan | geplant | 2026-12-04 |
| [plans/archive/2026-12-05-1427-shared-skills-plan.md](plans/archive/2026-12-05-1427-shared-skills-plan.md) | Shared `.agents/skills` Between Gemini and Codex (#1427) — Implementation Plan | umgesetzt | 2026-12-05 |
| [plans/archive/2026-12-05-doctor-skip-visibility-manager-handover-plan.md](plans/archive/2026-12-05-doctor-skip-visibility-manager-handover-plan.md) | Doctor-Skip-Sichtbarkeit & Manager-Clean-Handover (#1461) — Implementation Plan | umgesetzt (PR #1469 offen, Merge ausstehend) | 2026-12-05 |
| [plans/archive/2026-12-05-foreign-frontmatter-allowlists-plan.md](plans/archive/2026-12-05-foreign-frontmatter-allowlists-plan.md) | Fremd-Frontmatter-Allowlists für Claude/OpenCode (#1429) — Implementation Plan | umgesetzt (2026-12-05) | 2026-12-05 |
| [plans/2026-12-05-opencode-v2-frontmatter-plan.md](plans/2026-12-05-opencode-v2-frontmatter-plan.md) | OpenCode-V2-Frontmatter-Shape + Metadaten im Provenance-Kommentar (#1464) — Implementation Plan | offen (2026-12-05) | 2026-12-05 |
| [plans/2026-12-06-fleet-f2-followups-plan.md](plans/2026-12-06-fleet-f2-followups-plan.md) | Fleet F2 Phase-4 Follow-ups (2026-12-06) — Implementation Plan | geplant | 2026-12-06 |
| [plans/2026-12-06-handoff-command-plan.md](plans/2026-12-06-handoff-command-plan.md) | `/handoff` Command (2026-12-06) — Implementation Plan | geplant | 2026-12-06 |
| [plans/2026-12-06-specpath-digest-plan.md](plans/2026-12-06-specpath-digest-plan.md) | Spec-Pfad-Sichtbarkeit + Digest-Konsolidierung (2026-12-06) — Implementation Plan | geplant | 2026-12-06 |
| [plans/2026-12-06-viz-origin-guard-plan.md](plans/2026-12-06-viz-origin-guard-plan.md) | Viz-Logger Origin/Host-Guard (2026-12-06) — Implementation Plan | geplant | 2026-12-06 |
| [plans/2026-12-07-opencode-gate-deny-plan.md](plans/2026-12-07-opencode-gate-deny-plan.md) | OpenCode Runtime-Gate: Deny über `effect`/`message` — Implementation Plan | APPROVED (2026-12-07) — Spec rev 1.1 APPROVED (zweites Concept-Review, User-Freigabe | 2026-12-07 |
| [plans/2026-12-07-reqogniloom-activation-pr-a-plan.md](plans/2026-12-07-reqogniloom-activation-pr-a-plan.md) | ReqogniLoom Activation — PR A (Contract) Implementation Plan | APPROVED | 2026-12-07 |
| [plans/2026-12-07-reqogniloom-activation-pr-b-plan.md](plans/2026-12-07-reqogniloom-activation-pr-b-plan.md) | ReqogniLoom Activation — PR B (Manifest + Domains) Implementation Plan | APPROVED | 2026-12-07 |
| [plans/2026-12-07-reqogniloom-activation-pr-c-plan.md](plans/2026-12-07-reqogniloom-activation-pr-c-plan.md) | ReqogniLoom Activation — PR C (Plugin Preferred + Lazy) Implementation Plan | APPROVED | 2026-12-07 |
| [plans/2026-12-07-secret-scan-modes-plan.md](plans/2026-12-07-secret-scan-modes-plan.md) | Secret-Scan-Modi — Implementation Plan | ready | 2026-12-07 |
| [plans/2026-12-07-viz-event-source-plan.md](plans/2026-12-07-viz-event-source-plan.md) | viz.event_source (#1479) Implementation Plan | geplant | 2026-12-07 |
| [plans/2026-12-07-viz-event-writers-pr-a-plan.md](plans/2026-12-07-viz-event-writers-pr-a-plan.md) | Viz Event Writers PR-A Implementation Plan | geplant | 2026-12-07 |
| [plans/2026-12-07-viz-event-writers-pr-b-plan.md](plans/2026-12-07-viz-event-writers-pr-b-plan.md) | Viz Event Writers PR-B Implementation Plan | geplant | 2026-12-07 |
| [plans/2026-12-07-viz-event-writers-pr-c-plan.md](plans/2026-12-07-viz-event-writers-pr-c-plan.md) | Viz Event Writers PR-C Implementation Plan | geplant | 2026-12-07 |
| [plans/archive/2026-12-08-orchestrator-model-routing-plan.md](plans/archive/2026-12-08-orchestrator-model-routing-plan.md) | Orchestrator Model Routing (OMR) Implementation Plan | umgesetzt (2026-12-11) · Rev. 2 (Plan-Review RVW-PLAN-1…23 eingearbeitet, 2026-12-08) | 2026-12-08 |
| [plans/2026-12-09-progress-reporting-1357-plan.md](plans/2026-12-09-progress-reporting-1357-plan.md) | Provider-agnostic Progress Reporting (#1357) Implementation Plan | geplant | 2026-12-09 |
| [plans/archive/2026-12-11-ask-user-tool-1113-plan.md](plans/archive/2026-12-11-ask-user-tool-1113-plan.md) | Ask-User Tool (#1113) Implementation Plan | umgesetzt (2026-12-11) | 2026-12-11 |
| [plans/archive/2026-12-11-project-rules-1349-plan.md](plans/archive/2026-12-11-project-rules-1349-plan.md) | Project-owned Rules (#1349) Implementation Plan | umgesetzt (2026-12-12) | 2026-12-11 |
| [plans/archive/2026-12-13-antigravity-plugin-components-1535-plan.md](plans/archive/2026-12-13-antigravity-plugin-components-1535-plan.md) | Antigravity Plugin Components (#1535, Teil 2) Implementation Plan | umgesetzt (2026-12-14) | 2026-12-13 |
| [plans/plan-2026-12-13-cross-cutting-778-rest.md](plans/plan-2026-12-13-cross-cutting-778-rest.md) | Cross-Cutting-Findings #778 — Rest-Scope (F-2/F-3/F-4/F-5) Implementation Plan | APPROVED (2026-12-15) | 2026-12-13 |
| [plans/2026-12-13-domain-subfolders-820-plan.md](plans/2026-12-13-domain-subfolders-820-plan.md) | Domain-Unterordner unter `agents/1-generic` (#820) Implementation Plan | APPROVED (2026-12-14) | 2026-12-13 |
| [plans/2026-12-13-hacs-best-practice-676-plan.md](plans/2026-12-13-hacs-best-practice-676-plan.md) | HACS-Best-Practice-Lücken (#676) Implementation Plan | APPROVED (2026-12-13) | 2026-12-13 |
| [plans/2026-12-13-merge-policy-783-plan.md](plans/2026-12-13-merge-policy-783-plan.md) | Konfigurierbare Merge-Policy für Agent-Merges nach `main` (#783) Implementation Plan | APPROVED (2026-12-15) · 4 Scheiben / 20 Tasks · Rev. 1 | 2026-12-13 |
| [plans/2026-12-14-antigravity-tool-vocabulary-1577-plan.md](plans/2026-12-14-antigravity-tool-vocabulary-1577-plan.md) | Antigravity-Tool-Vokabular (#1577) Implementation Plan | APPROVED (2026-12-14) | 2026-12-14 |
| [plans/2026-12-14-template-conformity-residual-885-plan.md](plans/2026-12-14-template-conformity-residual-885-plan.md) | Framework-Konformitäts-Audit der Templates — Rest-Scope (#885) Implementation Plan | APPROVED (2026-12-16) | 2026-12-14 |
| [plans/2026-12-14-model-range-960-plan.md](plans/2026-12-14-model-range-960-plan.md) | model_range — Tier-Range-Routing nach Taskgröße (#960) Implementation Plan | APPROVED (2026-12-14) | 2026-12-14 |
| [plans/archive/2026-12-14-pr-templates-957-plan.md](plans/archive/2026-12-14-pr-templates-957-plan.md) | PR-Templates (#957) Implementation Plan | complete (2026-12-16) | 2026-12-14 |
| [plans/2026-12-14-project-roles-958-plan.md](plans/2026-12-14-project-roles-958-plan.md) | Projektlokale Rollen aus Konsumentenprojekten (#958) Implementation Plan | APPROVED — Gate 1–3 geschlossen (B1-a, B2-a; O8/O9 entschieden) | 2026-12-14 |
| [plans/2026-12-15-hermes-plugin-and-provider-plan.md](plans/2026-12-15-hermes-plugin-and-provider-plan.md) | Hermes-Plugin + Hermes-Provider-Target inkl. Fleet-Anbindung Implementation Plan | APPROVED (2026-12-20); O19 ausgeführt (`TEILWEISE`, W0b-Freigabe ja), Rev. 5 mit K1–K10; W0b umgesetzt, W1/W2 an O19-Restpunkten gesperrt | 2026-12-21 |
| [plans/2026-12-16-delegation-first-orchestrator-plan.md](plans/2026-12-16-delegation-first-orchestrator-plan.md) | Delegation-first Orchestrator mit Projekt-Option `orchestrator.delegation-first` Implementation Plan | APPROVED (2026-12-17, OQ-1..OQ-8 entschieden) · Rev. 3 | 2026-12-16 |
| [plans/2026-12-17-memory-consolidation-1569-plan.md](plans/2026-12-17-memory-consolidation-1569-plan.md) | Memory-Konsolidierung für `agent-memory` (#1569) Implementation Plan | APPROVED (2026-12-17) · 6 Tasks | 2026-12-17 |
| [plans/2026-12-17-model-catalog-hotload-1609-plan.md](plans/2026-12-17-model-catalog-hotload-1609-plan.md) | Model-Catalog Hot-Load (#1609) Implementation Plan | APPROVED (2026-12-17) | 2026-12-17 |
| [plans/2026-12-17-family-layer-877-plan.md](plans/2026-12-17-family-layer-877-plan.md) | Familien-Layer als Inhaltskanal (#877) Implementation Plan | geplant | 2026-12-17 |
| [plans/2026-12-20-planner-parallel-plan-contract-plan.md](plans/2026-12-20-planner-parallel-plan-contract-plan.md) | Planner-Parallelitäts- und Plan-Vertrag (#1004) Implementation Plan | APPROVED (2026-12-20) — Gate 1 geschlossen; Umsetzung Tasks 1–12 komplett, Commit/PR offen (Plan Rev. 3) | 2026-12-20 |
| [plans/2026-12-20-secret-scan-allowlist-plan.md](plans/2026-12-20-secret-scan-allowlist-plan.md) | Secret-Scan-Allowlists (`security.secret-scan-allow`) Implementation Plan | APPROVED (2026-12-20, user decision) | 2026-12-20 |
| [plans/2026-12-23-fleet-oidc-generic-plan.md](plans/2026-12-23-fleet-oidc-generic-plan.md) | Fleet-OIDC generisch Implementation Plan | APPROVED (2026-12-23) | 2026-12-23 |
| [plans/2026-12-25-config-defaults-followup-plan.md](plans/2026-12-25-config-defaults-followup-plan.md) | Config-Defaults-Folgearbeiten Implementation Plan | Entwurf | 2026-12-25 |
| [plans/2026-12-26-local-model-routing-plan.md](plans/2026-12-26-local-model-routing-plan.md) | Local Model Routing Implementation Plan | APPROVED (2026-12-26) | 2026-12-26 |
| [plans/2026-12-28-fleet-host-connector-decisions.md](plans/2026-12-28-fleet-host-connector-decisions.md) | Fleet Host-Connector / Multi-Host Bridge — Entscheidungsstand | E-1 bis E-14, N-1 bis N-7, D-1 bis D-4, O-3 und O-4 entschieden (2027-01-01) | 2026-12-28 |
| [plans/2026-12-28-fleet-host-connector-plan.md](plans/2026-12-28-fleet-host-connector-plan.md) | Fleet Host-Connector Implementation Plan | APPROVED (2027-01-01) | 2027-01-01 |
| [plans/2026-12-28-hermes-plugin-hardening-demo-plan.md](plans/2026-12-28-hermes-plugin-hardening-demo-plan.md) | Umsetzungsplan — Hermes-Plugin-Härtung & repo-gebundene agent-meta-Abarbeitung (v0.1 draft) | DRAFT (Review) | 2026-12-28 |
| [plans/2026-12-29-hermes-repo-scoped-activation-plan.md](plans/2026-12-29-hermes-repo-scoped-activation-plan.md) | Hermes repo-scoped agent-meta activation — Umsetzungsplan / implementation plan | Draft for review (docs-only) | 2026-12-29 |
| [plans/2026-12-29-model-inherit-scope-plan.md](plans/2026-12-29-model-inherit-scope-plan.md) | model-inherit-main-chat Scope (off\|all\|orchestrator) Implementation Plan | geplant | 2026-12-29 |
| [plans/2026-12-31-intent-routing-stages-1a-1c-plan.md](plans/2026-12-31-intent-routing-stages-1a-1c-plan.md) | Intent-Routing Etappen 1a, 1b, 1c Implementation Plan | APPROVED (2026-12-31) | 2026-12-31 |
| [plans/archive/2026-12-30-status-command-plan.md](plans/archive/2026-12-30-status-command-plan.md) | Agent-Status-Reporter (`/status` + `sync.py --agent-status`) Implementation Plan | complete (2026-12-30) | 2026-12-30 |
| [plans/archive/2026-12-31-model-source-allowlist-plan.md](plans/archive/2026-12-31-model-source-allowlist-plan.md) | Model Source Allowlist Implementation Plan | complete (2026-12-31) | 2026-12-31 |

### 2026-09

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [plans/2026-09-04-provider-codex-zcode.md](plans/2026-09-04-provider-codex-zcode.md) | Implementation Plan: New Providers "Codex" (OpenAI Codex CLI), "ZCode" (zcode.z.ai) & "Kimi Code" (Moonshot AI Kimi Code CLI) | — | 2026-09-04 |
| [plans/2026-09-04-verification-results.md](plans/2026-09-04-verification-results.md) | P1 Verification Results — Plan "Codex / ZCode / Kimi Code" (2026-09-04) | — | 2026-09-04 |
| [plans/2026-09-05-issue-674-roadmap.md](plans/2026-09-05-issue-674-roadmap.md) | Implementation Plan: Issue #674 — Consolidated Backlog Roadmap (P0–P4 Batches) | — | 2026-09-05 |
| [plans/2026-09-05-plugin-catalog-unification.md](plans/2026-09-05-plugin-catalog-unification.md) | Design: Vereinheitlichter Plugin-Katalog (External Tools + MCP Server) | — | 2026-09-05 |
| [plans/2026-09-06-issue-523-agent-eval-plan-v2.md](plans/2026-09-06-issue-523-agent-eval-plan-v2.md) | Agent-Eval-Plan v2 — Revision zu Concept-Review #523 (promptfoo-basiertes Agent-Eval-Framework) | — | 2026-09-06 |
| [plans/2026-09-06-issue-674-phase4b-harness-dependencies.md](plans/2026-09-06-issue-674-phase4b-harness-dependencies.md) | Phase 4b Harness Dependencies & Follow-ups (Issues #264–#267, #506, #517) | — | 2026-09-06 |
| [plans/2026-09-06-issue-674-phase4d-followups.md](plans/2026-09-06-issue-674-phase4d-followups.md) | Phase 4d SE-Cascade Follow-ups & Design-Artefakte (Issues #207, #548, #452, #534, #317, #318) | — | 2026-09-06 |
| [plans/2026-09-06-phase4c-blast-radius.md](plans/2026-09-06-phase4c-blast-radius.md) | Blast-Radius-Analyse: Strangler-Refactor Phase 4c (#481/#482/#483) | — | 2026-09-06 |
| [plans/archive/2026-09-11-audit-batch-730-743-plan.md](plans/archive/2026-09-11-audit-batch-730-743-plan.md) | Audit Batch Triage & Implementation Plan — #712, #730–#743 | — | 2026-09-11 |
| [plans/2026-09-12-issue-763-hacs-entity-rules-plan.md](plans/2026-09-12-issue-763-hacs-entity-rules-plan.md) | Plan — Issue #763: HACS-Preset — englische Entity-Namen via 'translation_key' + Entity-Registry-Migration bei Rename | — | 2026-09-12 |
| [plans/2026-09-12-literature-anchored-agent-improvements-plan.md](plans/2026-09-12-literature-anchored-agent-improvements-plan.md) | Literature-Anchored Agent Improvements — Triage & Implementation Plan (#769–#780) | — | 2026-09-12 |
| [plans/2026-09-13-context-file-modes.md](plans/2026-09-13-context-file-modes.md) | Implementierungsplan — Context-File Modes (Phase 1 / Phase 2) | Phase 1 (Tasks 1–6) implementiert — Stand 2026-09-14 im Arbe… | 2026-09-13 |
| [plans/archive/2026-09-13-opencode-runtime-gate.md](plans/archive/2026-09-13-opencode-runtime-gate.md) | Implementierungsplan — OpenCode Runtime Gate (Problem A) | PHASE 0 COMPLETE — PHASE 1 (Tasks 8-9) DECLINED (won't-do) | 2026-09-13 |
| [plans/2026-09-13-progress-ledger-system.md](plans/2026-09-13-progress-ledger-system.md) | Progress / Ledger System Implementation Plan | geplant | 2026-09-13 |
| [plans/2026-09-13-progress-paths-config.md](plans/2026-09-13-progress-paths-config.md) | Implementierungsplan — Konfigurierbare Progress-/Checkpoint-Pfade | geplant | 2026-09-13 |
| [plans/archive/2026-09-13-stale-role-cleanup.md](plans/archive/2026-09-13-stale-role-cleanup.md) | Implementierungsplan — Stale Role Cleanup (B1 → B3 → B2) | complete | 2026-09-13 |
| [plans/2026-09-15-bugfix-block-744-749-750.md](plans/2026-09-15-bugfix-block-744-749-750.md) | Bugfix Block #744 / #749 / #750 Implementation Plan | planned (spec 'Status: APPROVED', 2026-09-15; 'git commit'/'… | 2026-09-15 |
| [plans/2026-09-15-reference-standards.md](plans/2026-09-15-reference-standards.md) | Implementierungsplan — Framework-Support für 'reference_standards' | geplant | 2026-09-15 |
| [plans/archive/2026-09-16-lit-cluster-core-agents-stacking-note.md](plans/archive/2026-09-16-lit-cluster-core-agents-stacking-note.md) | Stacking-Note — 'feat/lit-cluster-core-agents' (Cluster aus PR #795 + #791) | aufgelöst — Branch auf 'origin/main' rebased, PR-Basis auf '… | 2026-09-16 |
| [plans/archive/2026-09-16-lit-cluster-product-planning-stacking-note.md](plans/archive/2026-09-16-lit-cluster-product-planning-stacking-note.md) | Stacking-Note — 'feat/lit-cluster-product-planning' (Cluster aus PR #787 + #793) | aufgelöst — Branch auf 'origin/main' rebased, PR-Basis auf '… | 2026-09-16 |
| [plans/archive/2026-09-16-lit-cluster-review-security-stacking-note.md](plans/archive/2026-09-16-lit-cluster-review-security-stacking-note.md) | Stacking-Note — 'feat/lit-cluster-review-security' (Cluster aus PR #790 + #792) | aufgelöst — Branch auf 'origin/main' rebased, PR-Basis auf '… | 2026-09-16 |
| [plans/archive/2026-09-16-lit-cluster-se-test-stacking-note.md](plans/archive/2026-09-16-lit-cluster-se-test-stacking-note.md) | Stacking-Note — 'feat/lit-cluster-se-test' (Cluster aus PR #788 + #789) | aufgelöst — Branch auf 'origin/main' rebased, PR-Basis auf '… | 2026-09-16 |
| [plans/archive/2026-09-19-dynamic-routing-template-slimming-diff-manifest.md](plans/archive/2026-09-19-dynamic-routing-template-slimming-diff-manifest.md) | Dynamic Routing + Template Slimming — B2b-Diff-Manifest | abgeschlossen (Task 16) | 2026-09-19 |
| [plans/archive/2026-09-19-dynamic-routing-template-slimming-plan.md](plans/archive/2026-09-19-dynamic-routing-template-slimming-plan.md) | Dynamic Routing + Template Slimming — Implementation Plan | complete (umgesetzt, PR #833 gemergt; alle 68 Checkboxen ges… | 2026-09-19 |
| [plans/archive/2026-09-19-dynamic-routing-template-slimming-snippet-preflight.md](plans/archive/2026-09-19-dynamic-routing-template-slimming-snippet-preflight.md) | Snippet-Pre-Flight-Audit (RVW-20) | abgeschlossen | 2026-09-19 |
| [plans/archive/2026-09-19-dynamic-routing-template-slimming-verification.md](plans/archive/2026-09-19-dynamic-routing-template-slimming-verification.md) | Dynamic Routing + Template Slimming — Task 17 Verification Report | — | 2026-09-19 |
| [plans/archive/2026-09-19-dynamic-routing-template-slimming-worktree-preflight.md](plans/archive/2026-09-19-dynamic-routing-template-slimming-worktree-preflight.md) | Worktree-Preflight — Dynamic-Routing Template-Slimming | — | 2026-09-19 |
| [plans/2026-09-30-provider-audit-opencode-v2-plan.md](plans/2026-09-30-provider-audit-opencode-v2-plan.md) | Provider-Audit Gap Closure + Opencode v2 Support — Implementation Plan | ACTIVE (Spec APPROVED 2026-10-01) | 2026-09-30 |

### 2026-10

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [plans/2026-10-03-admin-ui-opencode-surface-plan.md](plans/2026-10-03-admin-ui-opencode-surface-plan.md) | Admin-UI + Project-Level 'surface-version' Gap Closure — Implementation Plan | geplant (amendment APPROVED 2026-10-03) | 2026-10-03 |
| [plans/2026-10-04-oreilly-cybersecurity-2026-role-enrichment.md](plans/2026-10-04-oreilly-cybersecurity-2026-role-enrichment.md) | Literature-Anchored Role Enrichment — O'Reilly "Cybersecurity Month 2026" | — | 2026-10-04 |
| [plans/2026-10-04-prioritized-issue-backlog-plan.md](plans/2026-10-04-prioritized-issue-backlog-plan.md) | Priorisierter Issue-Backlog — Ausführungsplan | proposed | 2026-10-04 |
| [plans/archive/2026-10-05-backlog-execution-status.md](plans/archive/2026-10-05-backlog-execution-status.md) | Backlog-Abarbeitungsstatus — 2026-10-05 | complete (Track A final) | 2026-10-05 |
| [plans/2026-10-06-bugfix-wave-plan.md](plans/2026-10-06-bugfix-wave-plan.md) | Bugfix-Wave — Implementierungsplan (52 Issues, 8 Cluster) | APPROVED | 2026-10-06 |
| [plans/2026-10-07-admin-ui-network-and-manager-plan.md](plans/2026-10-07-admin-ui-network-and-manager-plan.md) | Admin-UI Network-Mode (#897, #896) + Status #899/#855 — Spec + Implementation Plan | DRAFT | 2026-10-07 |
| [plans/2026-10-07-bugfix-batch-2.md](plans/2026-10-07-bugfix-batch-2.md) | Bugfix-Batch 2 — Umsetzung System-Review 2026-10-07 — Implementation Plan | APPROVED | 2026-10-08 |
| [plans/2026-10-11-context-profiles-plan.md](plans/2026-10-11-context-profiles-plan.md) | Context Profiles — Phase 0/1 Implementation Plan | geplant | 2026-10-11 |
| [plans/2026-10-17-context-profiles-phase2-plan.md](plans/2026-10-17-context-profiles-phase2-plan.md) | Context Profiles — Phase 2 Implementation Plan (Profil 'compact', Config-Optimizer) | APPROVED | 2026-10-17 |
| [plans/2026-10-18-context-profiles-phase2-status.md](plans/2026-10-18-context-profiles-phase2-status.md) | Context Profiles — Phase 2 Status / Handoff | — | 2026-10-18 |
| [plans/archive/2026-10-22-opencode-entrypoint-1006-plan.md](plans/archive/2026-10-22-opencode-entrypoint-1006-plan.md) | Opencode-Einstiegspunkt (#1006) — Implementation Plan | complete (APPROVED 2026-10-22; umgesetzt, PR #1010 gemergt) | 2026-10-22 |
| [plans/archive/2026-10-22-opencode-execution-status.md](plans/archive/2026-10-22-opencode-execution-status.md) | Opencode v2-Support — Ausführungsstatus (Plan B / Issue #1007) | — | 2026-10-22 |
| [plans/archive/2026-10-22-opencode-v2-support-plan.md](plans/archive/2026-10-22-opencode-v2-support-plan.md) | Opencode v2-Support (Phasen C0, B, C1/C2, C3, D) — Implementation Plan | complete (APPROVED 2026-10-22; umgesetzt, Phasen C0-D gemerg… | 2026-10-22 |
| [plans/2026-10-23-fleet-server-f1-plan.md](plans/2026-10-23-fleet-server-f1-plan.md) | Fleet-Server F1 (Phase 1+2: Read-Only-Dashboard + Config-Ansicht) Implementation Plan | geplant | 2026-10-23 |
| [plans/2026-10-23-fleet-server-f2-plan.md](plans/2026-10-23-fleet-server-f2-plan.md) | Fleet-Server F2 (Schreibpfad, Phase 3+4) — Implementation Plan | geplant | 2026-10-23 |
| [plans/archive/2026-10-24-tmp-sink-injection-plan.md](plans/archive/2026-10-24-tmp-sink-injection-plan.md) | Tmp-Sink-Injektion Implementation Plan | complete (APPROVED 2026-10-24; umgesetzt, PR #1023 gemergt, … | 2026-10-24 |
| [plans/archive/2026-10-24-tmp-sink-injection-status.md](plans/archive/2026-10-24-tmp-sink-injection-status.md) | Tmp-Sink-Injection — Ausführungsstatus | — | 2026-10-24 |
| [plans/archive/2026-10-29-bugfix-wave-3-plan.md](plans/archive/2026-10-29-bugfix-wave-3-plan.md) | Bugfix-Welle 3 (Rest-Welle) — Implementation Plan | complete (2026-10-30) — PR A #1047 (Merge '6f52326a'), PR B … | 2026-10-29 |
| [plans/ci-test-improvement-plan.md](plans/ci-test-improvement-plan.md) | CI- und Test-Verbesserungsplan | APPROVED | 2026-10-29 |
| [plans/2026-10-30-wave-4-continuation-plan.md](plans/2026-10-30-wave-4-continuation-plan.md) | Welle 4 — Fortsetzungsplan (Tracking) | Entwurf | 2026-10-30 |
| [plans/archive/2026-10-31-bug-batch-plan.md](plans/archive/2026-10-31-bug-batch-plan.md) | Bug Batch Implementation Plan | DONE (2026-11-04) — alle 22 Batch-Issues geschlossen; 9 PRs … | 2026-10-31 |
| [plans/archive/2026-10-31-release-checklist-plan.md](plans/archive/2026-10-31-release-checklist-plan.md) | Release Checklist Implementation Plan | DONE (2026-10-31) — branch 'feat/release-checklist', PR open… | 2026-10-31 |
| [plans/archive/2026-10-31-test-environments-plan.md](plans/archive/2026-10-31-test-environments-plan.md) | Test Environments Implementation Plan | DONE (2026-11-01) — branch 'feat/test-environments', PR open… | 2026-10-31 |
| [plans/archive/2026-10-31-wave-4-p1-timeout-contract-plan.md](plans/archive/2026-10-31-wave-4-p1-timeout-contract-plan.md) | Welle 4 / P1 — Timeout-Contract + Hook-Slice-Isolation (Implementation Plan) | abgeschlossen | 2026-10-31 |
| [plans/2026-10-31-wave-4-status.md](plans/2026-10-31-wave-4-status.md) | Welle 4 (Test-Hygiene #945) — Status / Pause-Punkt | pausiert (2026-10-31) | 2026-10-31 |

### 2026-11

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [plans/archive/2026-11-04-orchestrator-topology-p3-plan.md](plans/archive/2026-11-04-orchestrator-topology-p3-plan.md) | Orchestrator-Topologie P3 (Multi-Instanz) — Implementation Plan | geplant | 2026-11-04 |
| [plans/archive/2026-11-04-orchestrator-topology-v1-plan.md](plans/archive/2026-11-04-orchestrator-topology-v1-plan.md) | Orchestrator-Topologie v1 (P0–P2 + P4) — Implementation Plan | geplant | 2026-11-04 |
| [plans/2026-11-06-system-audit-remediation-plan.md](plans/2026-11-06-system-audit-remediation-plan.md) | System-Audit-Remediation 2026-11-06 — Implementation Plan | geplant | 2026-11-06 |
| [plans/2026-11-09-1189-tmp-sink-pin-plan.md](plans/2026-11-09-1189-tmp-sink-pin-plan.md) | Tmp-Sink-Pin vs. System-Temp-Root (Issue #1189) — Implementation Plan | APPROVED | 2026-11-09 |
| [plans/2026-11-09-artifact-locations-matrix-plan.md](plans/2026-11-09-artifact-locations-matrix-plan.md) | Artifact-Locations-Matrix für alle Artefakt-Klassen (Issue #1186) — Implementation Plan | APPROVED | 2026-11-09 |
| [plans/2026-11-09-commit-authority-grant-plan.md](plans/2026-11-09-commit-authority-grant-plan.md) | Projektseitiger Commit-Authority-Grant für Edit-only-Rollen (Issue #1181) — Implementation Plan | APPROVED | 2026-11-09 |
| [plans/2026-11-09-config-wave-overview.md](plans/2026-11-09-config-wave-overview.md) | Config-Welle #1187 / #1186 / #1188 / #1181 — Wave-Overview | APPROVED — Approved: 2026-11-09 (User-Freigabe via main_chat… | 2026-11-09 |
| [plans/2026-11-09-issue-label-taxonomy-plan.md](plans/2026-11-09-issue-label-taxonomy-plan.md) | Deklarative Issue-Label-Taxonomie mit steckbaren Tracker-Adaptern (#1188) — Umsetzungsplan | APPROVED | 2026-11-09 |
| [plans/2026-11-09-orchestrator-mode-topology-plan.md](plans/2026-11-09-orchestrator-mode-topology-plan.md) | Orchestrator 'mode' × 'topology' — Umsetzungsplan (#1190) | APPROVED | 2026-11-09 |
| [plans/2026-11-09-project-context-injection-scope-plan.md](plans/2026-11-09-project-context-injection-scope-plan.md) | Project-Context-Injection Scope — Implementation Plan | APPROVED — Approved: 2026-11-09 (User-Freigabe via main_chat… | 2026-11-09 |
| [plans/2026-11-14-agent-improvement-loop-plan.md](plans/2026-11-14-agent-improvement-loop-plan.md) | Agent-Verbesserungsschleife (alle Rollen) — Analyse und Implementation Plan | DRAFT | 2026-11-14 |
| [plans/2026-11-14-audit-top5-execution-plan.md](plans/2026-11-14-audit-top5-execution-plan.md) | Audit Top-5 Abarbeitung — Ausführungsplan | DRAFT | 2026-11-14 |
| [plans/2026-11-14-bugfix-batch-3-plan.md](plans/2026-11-14-bugfix-batch-3-plan.md) | Bugfix-Batch 3 — Implementation Plan | DRAFT | 2026-11-14 |
| [plans/2026-11-14-intent-routing-table-plan.md](plans/2026-11-14-intent-routing-table-plan.md) | Intent-Routing-Tabelle — Modernisierung (Konzept + Plan) | DRAFT | 2026-11-14 |
| [plans/2026-11-15-master-roadmap.md](plans/2026-11-15-master-roadmap.md) | Master-Roadmap — agent-meta (Stand origin/main 6bdc31ec, 2026-11-15) | DRAFT — Roadmap | 2026-11-15 |
| [plans/2026-11-15-rebaseline-helper-plan.md](plans/2026-11-15-rebaseline-helper-plan.md) | Rebaseline-Helper Implementation Plan | geplant | 2026-11-15 |
| [plans/2026-11-15-git-trailer-contract-plan.md](plans/2026-11-15-git-trailer-contract-plan.md) | Git-Trailer-Vertrag Implementation Plan | teilweise umgesetzt (PR #1282) | 2026-11-15 |
| [plans/2026-11-16-bug-backlog-working-plan.md](plans/2026-11-16-bug-backlog-working-plan.md) | Arbeitsplan Bug-Backlog (Draft) | DRAFT | 2026-11-16 |
| [plans/2026-11-16-batch3-pr2-addendum-plan.md](plans/2026-11-16-batch3-pr2-addendum-plan.md) | Batch 3 PR 2 (Guard/Sync) — Addendum Implementation Plan | APPROVED (User, 2026-11-16, "P2 Nachtrag passt") | 2026-11-16 |
| [plans/2026-11-17-issue-hygiene-beleg.md](plans/2026-11-17-issue-hygiene-beleg.md) | Issue-Hygiene C3 — Beleggestütztes Schließen bereits gefixter Bugs | APPROVED (User, 2026-11-17, Wahl A — nur C3 Issue-Hygiene; E-08 explizit freigegeben) | 2026-11-17 |
| [plans/2026-11-18-1300-speech-mode-embed-channel.md](plans/2026-11-18-1300-speech-mode-embed-channel.md) | Speech-Mode Embed-Kanal für has_rules:false-Provider — Spec + Plan | geplant | 2026-11-18 |
| [plans/2026-11-19-worker-control-capability-plan.md](plans/2026-11-19-worker-control-capability-plan.md) | Worker-Control-Capability (PR B / P12 / E-17) Implementation Plan | APPROVED | 2026-11-19 |
| [plans/2026-11-19-sentinel-gh-allow-matching.md](plans/2026-11-19-sentinel-gh-allow-matching.md) | Sentinel-Präfix verhindert Allow-Matching für reine gh-Aufrufe — Spec + Plan | APPROVED | 2026-11-19 |
| [plans/archive/2026-11-19-git-trailer-contract-task10-verification.md](plans/archive/2026-11-19-git-trailer-contract-task10-verification.md) | Verifikation Task 10 — git-trailer-contract (#1247) | — | 2026-11-19 |
| [plans/2026-11-19-1247-trailer-value-check.md](plans/2026-11-19-1247-trailer-value-check.md) | #1247 Commit-Trailer gegen konfigurierten Wert prüfen — Spec und Plan | APPROVED | 2026-11-19 |
| [plans/plan-2026-11-23-improvement-wave-5.md](plans/plan-2026-11-23-improvement-wave-5.md) | Provider-agnostic Sync/Hooks/MCP — Wave 5 Implementation Plan | APPROVED | 2026-11-23 |
| [plans/2026-11-23-decision-t21-scope-gap-plan.md](plans/2026-11-23-decision-t21-scope-gap-plan.md) | T21-Scope-Gap (#1167) Implementation Plan | geplant | 2026-11-23 |
| [plans/2026-11-23-decision-1335-payload-attribution-plan.md](plans/2026-11-23-decision-1335-payload-attribution-plan.md) | Payload-Attribution (#1210) als Allow-Matching-Quelle für die git-Rolle (#1335) — Implementation … | geplant | 2026-11-23 |
| [plans/2026-11-23-decision-1329-shell-grant-plan.md](plans/2026-11-23-decision-1329-shell-grant-plan.md) | Decision #1329 — Opencode-Worker Shell-Grant Implementation Plan | geplant | 2026-11-23 |
| [plans/2026-11-23-decision-1204-adminui-plan.md](plans/2026-11-23-decision-1204-adminui-plan.md) | Admin-UI: inerte conventions.issues.* kennzeichnen, issues.language editierbar (#1204) — Implemen… | geplant | 2026-11-23 |
| [plans/systemaudit-umsetzungsplan-2026-11-25.md](plans/systemaudit-umsetzungsplan-2026-11-25.md) | Systemaudit & Umsetzungsplan — agent-meta | — | 2026-11-25 |
| [plans/plan-2026-11-27-commands-system-gaps.md](plans/plan-2026-11-27-commands-system-gaps.md) | Commands-System Restlücken Implementation Plan | geplant | 2026-11-27 |
| [plans/plan-2026-11-28-perf-test-cycles.md](plans/plan-2026-11-28-perf-test-cycles.md) | Testzyklen verkürzen (Perf-PR) Implementation Plan | geplant | 2026-11-28 |
| [plans/archive/plan-2026-11-28-admin-setup-mode.md](plans/archive/plan-2026-11-28-admin-setup-mode.md) | Admin-UI Setup-Modus Implementation Plan | erledigt | 2026-11-28 |
| [plans/2026-11-30-harness-compat-wave-plan.md](plans/2026-11-30-harness-compat-wave-plan.md) | Harness-Kompatibilitäts-Welle Implementation Plan | APPROVED (2026-12-01) — Plan rev 11, Spec rev 3.7 APPROVED. Ablage: `docs/plans/2026-11-30-harness-compat-wave-plan.md`… | 2026-11-30 |

### ohne Datum

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [plans/README.md](plans/README.md) | docs/plans/ | — | — |
| [plans/admin-server-split-backlog.md](plans/admin-server-split-backlog.md) | admin-server.py Split — Backlog | open | — |
| [plans/archive/admin-ui-token-report.md](plans/archive/admin-ui-token-report.md) | Admin-UI Remote-Token Fix — Report (#514) | — | — |
| [plans/archive/audit-2026-08-refactoring-roadmap.md](plans/archive/audit-2026-08-refactoring-roadmap.md) | Refactoring-Roadmap — Deep-Dive-Audit 2026-08-31 (Issues #560–#602) | — | — |
| [plans/archive/audit-2026-09-system-concept.md](plans/archive/audit-2026-09-system-concept.md) | Grobaudit: System-Konzept & Provider-Agnostik — 2026-09-02 | — | — |
| [plans/archive/issue-546-report.md](plans/archive/issue-546-report.md) | Issue #546 — Compact-Modus verlustfrei (Fix-Report) | — | — |
| [plans/archive/merge-main-report.md](plans/archive/merge-main-report.md) | Merge Report — beide Fix-Branches auf main (#514) | done | — |
| [plans/archive/model-inherit-activate-report.md](plans/archive/model-inherit-activate-report.md) | Report — Main-Chat Modell-Vererbung aktivieren | done | — |
| [plans/archive/push-main-report.md](plans/archive/push-main-report.md) | Push Report — main an origin gepusht (#514) | done | — |
| [plans/archive/report-2026-09-provider-support-claude-opencode-gemini.md](plans/archive/report-2026-09-provider-support-claude-opencode-gemini.md) | Kompakt-Bericht: Provider-Support — Claude Code / OpenCode / Antigravity (Gemini) | — | — |
| [plans/audit-2026-09-detailed-system-audit.md](plans/audit-2026-09-detailed-system-audit.md) | Detail-Audit: System, Templates, Doku, Config — 2026-09-03 | — | — |
| [plans/audit-admin-ui-model-loading.md](plans/audit-admin-ui-model-loading.md) | Audit: Admin-UI Model / Pricing Loading (All Providers) | — | — |
| [plans/hacs-platform-preset-audit.md](plans/hacs-platform-preset-audit.md) | HACS Platform Preset Audit (Issue #534) | — | — |
| [plans/issue-540-baseline.md](plans/issue-540-baseline.md) | Issue #540 — Context-Baseline (Phase A2) | — | — |
| [plans/issue-540-context-compression.md](plans/issue-540-context-compression.md) | Implementation Plan: #540 Context-File-Overhead Compression | — | — |

## specs (170)

### 2026-12

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [specs/2026-12-03-bugfix-bundle-spec.md](specs/2026-12-03-bugfix-bundle-spec.md) | Bugfix-Bundle 2026-12-03 — Spec | APPROVED (2026-12-03) | 2026-12-03 |
| [specs/2026-12-04-framework-hygiene-wave-spec.md](specs/2026-12-04-framework-hygiene-wave-spec.md) | Framework-Hygiene-Welle (2026-12-04) — Spec | APPROVED (2026-12-04) | 2026-12-04 |
| [specs/2026-12-05-1427-shared-skills-spec.md](specs/2026-12-05-1427-shared-skills-spec.md) | Shared `.agents/skills` Between Gemini and Codex (#1427) — Spec | APPROVED (2026-12-05, user gate: Option A + C) | 2026-12-05 |
| [specs/2026-12-05-doctor-skip-visibility-manager-handover-spec.md](specs/2026-12-05-doctor-skip-visibility-manager-handover-spec.md) | Doctor-Skip-Sichtbarkeit & Manager-Clean-Handover (#1461) — Spec | APPROVED (2026-12-05) | 2026-12-05 |
| [specs/2026-12-05-foreign-frontmatter-allowlists-spec.md](specs/2026-12-05-foreign-frontmatter-allowlists-spec.md) | Fremd-Frontmatter-Allowlists für Claude/OpenCode (#1429) — Spec | APPROVED (2026-12-05; Rev. 1.4 reviewed and approved 2026-12-05) | 2026-12-05 |
| [specs/2026-12-05-gemini-cli-hook-target-design.md](specs/2026-12-05-gemini-cli-hook-target-design.md) | Gemini-CLI-Hook-Ziel — Design | Entwurf | 2026-12-05 |
| [specs/2026-12-05-opencode-v2-frontmatter-spec.md](specs/2026-12-05-opencode-v2-frontmatter-spec.md) | OpenCode-V2-Frontmatter-Shape + Metadaten in den Provenance-Kommentar (#1464) — Spec | APPROVED (2026-12-05) | 2026-12-05 |
| [specs/2026-12-07-opencode-gate-deny-spec.md](specs/2026-12-07-opencode-gate-deny-spec.md) | OpenCode Runtime-Gate: Deny über `effect`/`message` statt Throw — Spec | APPROVED (2026-12-07) | 2026-12-07 |
| [specs/2026-12-07-orchestrator-model-routing-spec.md](specs/2026-12-07-orchestrator-model-routing-spec.md) | Orchestrator Model Routing (OMR) — Spec | APPROVED (2026-12-08) · Rev. 4 (Review Runde 3 eingearbeitet, 2026-12-08) | 2026-12-07 |
| [specs/2026-12-07-reqogniloom-activation-spec.md](specs/2026-12-07-reqogniloom-activation-spec.md) | ReqogniLoom-Aktivierung — Spec | APPROVED | 2026-12-07 |
| [specs/2026-12-07-secret-scan-modes-spec.md](specs/2026-12-07-secret-scan-modes-spec.md) | Configurable Secret-Scan Modes — Spec | APPROVED (2026-12-07) | 2026-12-07 |
| [specs/2026-12-08-doc-index-freshness-1314-spec.md](specs/2026-12-08-doc-index-freshness-1314-spec.md) | Doc-Index-Freshness als Framework-Konvention + wiederverwendbarer Guard (#1314) — Spec | APPROVED (2026-12-08) | 2026-12-08 |
| [specs/2026-12-08-gemini-cli-hook-target-implementation-spec.md](specs/2026-12-08-gemini-cli-hook-target-implementation-spec.md) | Gemini-CLI-Hook-Ziel — Implementierungs-Spec | APPROVED | 2026-12-08 |
| [specs/2026-12-08-issue-body-drift-1379-spec.md](specs/2026-12-08-issue-body-drift-1379-spec.md) | Issue-Body-Drift: Checkbox-Sync-Konvention + mechanischer Check (#1379) — Spec | APPROVED (2026-12-08) | 2026-12-08 |
| [specs/2026-12-08-orchestrator-handback-waiting-spec.md](specs/2026-12-08-orchestrator-handback-waiting-spec.md) | Orchestrator-Handback bei offenen Background-Reports — Spec | APPROVED | 2026-12-08 |
| [specs/2026-12-08-report-contract-1278-spec.md](specs/2026-12-08-report-contract-1278-spec.md) | Report-Completeness-Contract für Analyse-/Audit-Berichte (#1278) — Spec | APPROVED | 2026-12-08 |
| [specs/2026-12-08-worker-liveness-681-spec.md](specs/2026-12-08-worker-liveness-681-spec.md) | Liveness Verification für langlebige Subagent-Dispatches (#681) — Spec | APPROVED | 2026-12-09 |
| [specs/2026-12-09-approval-delegation-spec.md](specs/2026-12-09-approval-delegation-spec.md) | Approval-Delegation für Spec/Plan-Status (`spec-plan-workflow.approval`) — Spec | APPROVED | 2026-12-09 |
| [specs/2026-12-09-delivery-contract-spec.md](specs/2026-12-09-delivery-contract-spec.md) | Delivery-Contract (implement → commit → push → PR → merge) — Spec | APPROVED (2026-12-09) | 2026-12-09 |
| [specs/2026-12-09-local-config-overlay-spec.md](specs/2026-12-09-local-config-overlay-spec.md) | Local Config Overlay (`project.yaml.local`) — Spec | APPROVED (2026-12-09) | 2026-12-09 |
| [specs/2026-12-09-minimal-config-placeholders-spec.md](specs/2026-12-09-minimal-config-placeholders-spec.md) | Minimal-Config-Platzhalter im Root-Kontext (#1517) — Spec | APPROVED (2026-12-09) | 2026-12-09 |
| [specs/2026-12-09-progress-reporting-1357-spec.md](specs/2026-12-09-progress-reporting-1357-spec.md) | Provider-agnostisches Progress-Reporting für Tasks und Plan-Umsetzung (#1357) — Spec | APPROVED (2026-12-09) | 2026-12-09 |
| [specs/2026-12-09-spec-plan-paths-1510-spec.md](specs/2026-12-09-spec-plan-paths-1510-spec.md) | Spec/Plan-Pfade erreichen die Agenten nicht (Legacy-Ablagen bleiben De-facto-Konvention) (#1510) — Spec | APPROVED (2026-12-09) · Rev. 2 | 2026-12-09 |
| [specs/2026-12-09-subagent-depth-stale-spec.md](specs/2026-12-09-subagent-depth-stale-spec.md) | Subagent-Depth bleibt bei Re-Sync veraltet (#1519) — Spec | APPROVED (2026-12-09) | 2026-12-09 |
| [specs/2026-12-09-subagent-write-scope-spec.md](specs/2026-12-09-subagent-write-scope-spec.md) | Subagent-Schreibbereiche (Permission-Profil) — Spec | APPROVED (2026-12-09) | 2026-12-09 |
| [specs/2026-12-09-test-suite-slow-tier-spec.md](specs/2026-12-09-test-suite-slow-tier-spec.md) | Test-Suite Slow Tier (#1362) — Spec | APPROVED (2026-12-09) | 2026-12-09 |
| [specs/2026-12-11-ask-user-tool-1113-spec.md](specs/2026-12-11-ask-user-tool-1113-spec.md) | Provider-portables Ask-User-Tool (#1113) — Spec | APPROVED (2026-12-11) | 2026-12-11 |
| [specs/2026-12-11-project-rules-1349-spec.md](specs/2026-12-11-project-rules-1349-spec.md) | Projekt-eigene Rules/Konventionen (#1349) — Spec | APPROVED (2026-12-11) | 2026-12-11 |
| [specs/2026-12-13-cross-cutting-findings-778-spec.md](specs/2026-12-13-cross-cutting-findings-778-spec.md) | Cross-Cutting-Findings #778 — Rest-Scope (F-2/F-3/F-4/F-5) — Spec | APPROVED (2026-12-15) | 2026-12-13 |
| [specs/2026-12-13-domain-subfolders-820-spec.md](specs/2026-12-13-domain-subfolders-820-spec.md) | Domain-Unterordner unter `agents/1-generic` (#820) — Spec | APPROVED (2026-12-14) | 2026-12-13 |
| [specs/2026-12-13-hacs-best-practice-676-spec.md](specs/2026-12-13-hacs-best-practice-676-spec.md) | HACS-Best-Practice-Lücken schließen (#676) — Spec | APPROVED (2026-12-13) | 2026-12-13 |
| [specs/2026-12-13-merge-policy-783-spec.md](specs/2026-12-13-merge-policy-783-spec.md) | Konfigurierbare Merge-Policy für Agent-Merges nach `main` (#783) — Spec | APPROVED (2026-12-15) · Rev. 2.1 | 2026-12-13 |
| [specs/2026-12-14-template-conformity-residual-885-spec.md](specs/2026-12-14-template-conformity-residual-885-spec.md) | Framework-Konformitäts-Audit der Templates — Rest-Scope (#885) — Spec | APPROVED (2026-12-16) | 2026-12-14 |
| [specs/2026-12-14-project-roles-958-spec.md](specs/2026-12-14-project-roles-958-spec.md) | Projektlokale Rollen aus Konsumentenprojekten (#958) — Spec | APPROVED — User-Freigabe 2026-12-17 (B1-a, B2-a, O8 nein, O9 erwartet) | 2026-12-14 |
| [specs/2026-12-14-antigravity-plugin-components-1535-spec.md](specs/2026-12-14-antigravity-plugin-components-1535-spec.md) | Antigravity Plugin Component Bundling (#1535, Teil 2) — Retro-Spec | APPROVED (2026-12-14) | 2026-12-14 |
| [specs/2026-12-14-antigravity-tool-vocabulary-1577-spec.md](specs/2026-12-14-antigravity-tool-vocabulary-1577-spec.md) | Antigravity-Tool-Vokabular (#1577) — Spec | APPROVED (2026-12-14) | 2026-12-14 |
| [specs/2026-12-15-complexity-tier-routing-spec.md](specs/2026-12-15-complexity-tier-routing-spec.md) | Complexity-basiertes Tier-Routing mit Rollen-Tier-Floors, Free-Tier-Nutzung und direkter Modellwahl — Spec | PROPOSED — Freigabe durch den User steht aus (O1–O16 offen) · Rev. 4 | 2026-12-15 |
| [specs/2026-12-15-hermes-plugin-and-provider-spec.md](specs/2026-12-15-hermes-plugin-and-provider-spec.md) | Hermes-Plugin + Hermes-Provider-Target inkl. Fleet-Anbindung — Spec | APPROVED (2026-12-20); Rev. 3 (2026-12-21) mit O19-Korrekturen K1–K10 | 2026-12-21 |
| [specs/2026-12-15-memory-consolidation-1569-spec.md](specs/2026-12-15-memory-consolidation-1569-spec.md) | Memory-Konsolidierung für `agent-memory` (#1569) — Spec | APPROVED (2026-12-17) · Rev. 2 (OQ-1…OQ-5 entschieden) | 2026-12-15 |
| [specs/2026-12-16-delegation-first-orchestrator-spec.md](specs/2026-12-16-delegation-first-orchestrator-spec.md) | Delegation-first Orchestrator mit Projekt-Option `orchestrator.delegation-first` — Spec | APPROVED (2026-12-17, OQ-1..OQ-8 entschieden) · Rev. 3 | 2026-12-16 |
| [specs/2026-12-17-model-catalog-hotload-1609-spec.md](specs/2026-12-17-model-catalog-hotload-1609-spec.md) | Model-Catalog Hot-Load (#1609) — Spec | APPROVED (2026-12-17) · Rev. 3 | 2026-12-17 |
| [specs/2026-12-17-family-layer-877-spec.md](specs/2026-12-17-family-layer-877-spec.md) | Familien-Layer als Inhaltskanal (#877) — Spec | APPROVED (2026-12-17; O1–O9 bindend entschieden) | 2026-12-17 |
| [specs/2026-12-20-planner-parallel-plan-contract-spec.md](specs/2026-12-20-planner-parallel-plan-contract-spec.md) | Planner-Parallelitäts- und Plan-Vertrag (#1004) — Spec | APPROVED (2026-12-20) — O1–O6 mit der Freigabe angenommen (Rev. 2); Teile A–F umgesetzt | 2026-12-20 |
| [specs/2026-12-20-secret-scan-allowlist-spec.md](specs/2026-12-20-secret-scan-allowlist-spec.md) | Konfigurierbare Secret-Scan-Allowlists (`security.secret-scan-allow`) — Spec | APPROVED (2026-12-20, user decision) | 2026-12-20 |
| [specs/2026-12-23-model-library-spec.md](specs/2026-12-23-model-library-spec.md) | Modell-Bibliothek: --update-models Master/Consumer — Spec | APPROVED (2026-12-23) | 2026-12-23 |
| [specs/2026-12-23-fleet-oidc-generic-spec.md](specs/2026-12-23-fleet-oidc-generic-spec.md) | Fleet-Server: generisches OIDC, Browser-Login, Image-Publish — Spec | APPROVED (2026-12-23, mit Änderung: Abmelden beendet auch die IdP-Sitzung) | 2026-12-23 |
| [specs/2026-12-25-config-defaults-followup-spec.md](specs/2026-12-25-config-defaults-followup-spec.md) | Config-Defaults-Folgearbeiten (H-01, H-02, E-1 bis E-6) — Spec | Entwurf | 2026-12-25 |
| [specs/2026-12-26-local-model-routing-design.md](specs/2026-12-26-local-model-routing-design.md) | Local Model Routing — Design | Entwurf | 2026-12-26 |
| [specs/2026-12-26-local-model-routing-spec.md](specs/2026-12-26-local-model-routing-spec.md) | Local Model Routing — Spec | Entwurf | 2026-12-26 |
| [specs/2026-12-27-model-catalog-deprecated-commandcode-plan.md](specs/2026-12-27-model-catalog-deprecated-commandcode-plan.md) | Spec + Umsetzungsplan: models.dev `deprecated` filtern + Modellquellen vereinheitlichen (Admin-UI, Fleet-Server-UI, Discovery) | Implemented on branch (local, unpushed) | 2026-12-27 |
| [specs/2026-12-29-hermes-repo-scoped-activation-spec.md](specs/2026-12-29-hermes-repo-scoped-activation-spec.md) | Hermes repo-scoped agent-meta activation — trust boundaries, three-layer runtime model, and repo-aware operation | Draft for review (docs-only) | 2026-12-29 |
| [specs/2026-12-29-model-inherit-scope-spec.md](specs/2026-12-29-model-inherit-scope-spec.md) | model-inherit-main-chat Scope (off\|all\|orchestrator) — Spec | APPROVED (2026-12-29) | 2026-12-29 |
| [specs/2026-12-30-status-command-design.md](specs/2026-12-30-status-command-design.md) | Agent-Status-Reporter (`/status`, `sync.py --agent-status`) — Design | APPROVED (2026-12-30) | 2026-12-30 |
| [specs/2026-12-30-status-command-spec.md](specs/2026-12-30-status-command-spec.md) | Agent-Status-Reporter (`/status` + `sync.py --agent-status`) — Spec | APPROVED (2026-12-30) | 2026-12-30 |
| [specs/2026-12-31-intent-routing-manifest-spec.md](specs/2026-12-31-intent-routing-manifest-spec.md) | Intent-Routing-Manifest: Design und Spec | APPROVED (2026-12-31) | 2026-12-31 |
| [specs/2026-12-31-model-source-allowlist-design.md](specs/2026-12-31-model-source-allowlist-design.md) | Model Source Allowlist — Design | Entwurf (2026-12-31) | 2026-12-31 |
| [specs/2026-12-31-model-source-allowlist-spec.md](specs/2026-12-31-model-source-allowlist-spec.md) | Model Source Allowlist — Spec | APPROVED (2026-12-31) | 2026-12-31 |
| [specs/2026-12-31-canonical-section-schema-1859.md](specs/2026-12-31-canonical-section-schema-1859.md) | Canonical Section Schema for Role Templates (#1859) | Proposed (Entwurf) | 2026-12-31 |

### 2026-09

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [specs/2026-09-13-context-file-modes-design.md](specs/2026-09-13-context-file-modes-design.md) | Context-File Modes (unified / per-provider) — Technical Specification | APPROVED | 2026-09-13 |
| [specs/2026-09-13-context-file-modes-rereview.md](specs/2026-09-13-context-file-modes-rereview.md) | Context-File Modes — Spec Re-Review (independent critic, iteration 2) | — | 2026-09-13 |
| [specs/2026-09-13-context-file-modes-review.md](specs/2026-09-13-context-file-modes-review.md) | Context-File Modes (unified / per-provider) — Spec Review (independent critic) | — | 2026-09-13 |
| [specs/2026-09-13-context-file-modes-system-design.md](specs/2026-09-13-context-file-modes-system-design.md) | Context-File Modes — System Design | Entwurf | 2026-09-13 |
| [specs/2026-09-13-opencode-runtime-gate-design.md](specs/2026-09-13-opencode-runtime-gate-design.md) | OpenCode Runtime Gate (Problem A) — Technical Specification | APPROVED | 2026-09-13 |
| [specs/2026-09-13-opencode-runtime-gate-review-2.md](specs/2026-09-13-opencode-runtime-gate-review-2.md) | OpenCode Runtime Gate (Problem A) — Spec Re-Review (iteration 2) | — | 2026-09-13 |
| [specs/2026-09-13-opencode-runtime-gate-review.md](specs/2026-09-13-opencode-runtime-gate-review.md) | OpenCode Runtime Gate (Problem A) — Spec Review (independent critic) | — | 2026-09-13 |
| [specs/2026-09-13-opencode-runtime-gate-system-design.md](specs/2026-09-13-opencode-runtime-gate-system-design.md) | OpenCode Runtime Gate — System Design (Problem A) | Entwurf | 2026-09-13 |
| [specs/2026-09-13-progress-ledger-system-design.md](specs/2026-09-13-progress-ledger-system-design.md) | Progress / Ledger System Design | APPROVED | 2026-09-13 |
| [specs/2026-09-13-progress-paths-config-design.md](specs/2026-09-13-progress-paths-config-design.md) | Configurable Progress / Checkpoint Paths | APPROVED | 2026-09-13 |
| [specs/2026-09-13-stale-role-cleanup-design.md](specs/2026-09-13-stale-role-cleanup-design.md) | Stale Role Cleanup — Technical Specification | APPROVED | 2026-09-13 |
| [specs/2026-09-13-stale-role-cleanup-rereview.md](specs/2026-09-13-stale-role-cleanup-rereview.md) | Stale Role Cleanup — Spec Re-Review (independent critic) | — | 2026-09-13 |
| [specs/2026-09-13-stale-role-cleanup-review.md](specs/2026-09-13-stale-role-cleanup-review.md) | Stale Role Cleanup — Spec Review (independent critic) | — | 2026-09-13 |
| [specs/2026-09-13-stale-role-cleanup-system-design.md](specs/2026-09-13-stale-role-cleanup-system-design.md) | Stale Role Cleanup — System Design | Entwurf | 2026-09-13 |
| [specs/2026-09-15-bugfix-block-744-749-750-design.md](specs/2026-09-15-bugfix-block-744-749-750-design.md) | Bugfix Block — Release-Gate Artifact-Config Path (#744), Plugin-Catalog ProjectAtlas Entry (#749), Generated MCP Block Source Reference (#750) | APPROVED | 2026-09-15 |
| [specs/2026-09-15-reference-standards-design.md](specs/2026-09-15-reference-standards-design.md) | Framework-Support für das Agent-Frontmatter-Feld 'reference_standards' | APPROVED | 2026-09-15 |
| [specs/2026-09-15-reference-standards-review.md](specs/2026-09-15-reference-standards-review.md) | Reference Standards — Spec Review (independent critic) | APPROVED' was set (user pre-approved the direction/policy on… | 2026-09-15 |
| [specs/2026-09-19-dynamic-routing-template-slimming-final-rereview.md](specs/2026-09-19-dynamic-routing-template-slimming-final-rereview.md) | Finales Re-Review — Spec '2026-09-19-dynamic-routing-template-slimming.md' (Revision 3) | — | 2026-09-19 |
| [specs/2026-09-19-dynamic-routing-template-slimming-rereview.md](specs/2026-09-19-dynamic-routing-template-slimming-rereview.md) | Re-Review — Spec '2026-09-19-dynamic-routing-template-slimming.md' (Revision 2) | — | 2026-09-19 |
| [specs/2026-09-19-dynamic-routing-template-slimming-review.md](specs/2026-09-19-dynamic-routing-template-slimming-review.md) | Review — Spec '2026-09-19-dynamic-routing-template-slimming.md' | — | 2026-09-19 |
| [specs/2026-09-19-dynamic-routing-template-slimming.md](specs/2026-09-19-dynamic-routing-template-slimming.md) | Dynamic Routing + Template Slimming — Spec | APPROVED (2026-09-19) | 2026-09-19 |
| [specs/2026-09-30-provider-audit-opencode-v2-amendment-step1-review.md](specs/2026-09-30-provider-audit-opencode-v2-amendment-step1-review.md) | Amendment Step-1 Review — Provider-Audit Gap Closure + Opencode v2 | — | 2026-09-30 |
| [specs/2026-09-30-provider-audit-opencode-v2-design.md](specs/2026-09-30-provider-audit-opencode-v2-design.md) | Provider-Audit Gap Closure + Opencode v2 Support — System Design | Entwurf | 2026-09-30 |
| [specs/2026-09-30-provider-audit-opencode-v2-review.md](specs/2026-09-30-provider-audit-opencode-v2-review.md) | Review — Provider-Audit Gap Closure + Opencode v2 Support (Spec + Design) | — | 2026-09-30 |
| [specs/2026-09-30-provider-audit-opencode-v2.md](specs/2026-09-30-provider-audit-opencode-v2.md) | Provider-Audit Gap Closure + Opencode v2 Support — Spec | APPROVED (2026-10-01) | 2026-09-30 |

### 2026-10

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [specs/2026-10-03-admin-ui-opencode-surface-amendment.md](specs/2026-10-03-admin-ui-opencode-surface-amendment.md) | Admin-UI + Project-Level 'surface-version' Gap Closure — Spec Amendment | APPROVED (2026-10-03) | 2026-10-03 |
| [specs/2026-10-05-838-post-render-verification-review.md](specs/2026-10-05-838-post-render-verification-review.md) | Review — SPEC-838-POST-RENDER-VERIFICATION-2026-10-05 | — | 2026-10-05 |
| [specs/2026-10-05-838-post-render-verification.md](specs/2026-10-05-838-post-render-verification.md) | Post-Render Verification Stage — Mini-Spec / Design Note | proposed | 2026-10-05 |
| [specs/2026-10-06-844-compress-root-context-review.md](specs/2026-10-06-844-compress-root-context-review.md) | Spec-Review — Compress Generated Root Context (#844) | — | 2026-10-06 |
| [specs/2026-10-06-844-compress-root-context.md](specs/2026-10-06-844-compress-root-context.md) | Compress Generated Root Context (AGENTS.md/CLAUDE.md) — Technical Specification | APPROVED | 2026-10-06 |
| [specs/2026-10-06-852-mammouth-provider-fixes-review.md](specs/2026-10-06-852-mammouth-provider-fixes-review.md) | Concept-Review — Mammouth Provider Fixes (#852/#853/#857) | — | 2026-10-06 |
| [specs/2026-10-06-852-mammouth-provider-fixes.md](specs/2026-10-06-852-mammouth-provider-fixes.md) | Mammouth Provider Fixes — model-format, settings_file, mcp-config — Mini-Spec | APPROVED | 2026-10-06 |
| [specs/2026-10-06-855-copilot-subagent-capability-review.md](specs/2026-10-06-855-copilot-subagent-capability-review.md) | Spec Review — Copilot Subagent-Dispatch Capability Correction | — | 2026-10-06 |
| [specs/2026-10-06-855-copilot-subagent-capability.md](specs/2026-10-06-855-copilot-subagent-capability.md) | Copilot subagent-dispatch capability correction — Mini-Spec | APPROVED | 2026-10-06 |
| [specs/2026-10-07-339-se-housekeeper-standardization-review.md](specs/2026-10-07-339-se-housekeeper-standardization-review.md) | Concept-Review — SPEC-339-SE-HOUSEKEEPER-2026-10-07 | — | 2026-10-07 |
| [specs/2026-10-07-339-se-housekeeper-standardization.md](specs/2026-10-07-339-se-housekeeper-standardization.md) | SE-Kaskaden-Standardisierung — se-housekeeper & Rest-Arbeit (#339) | APPROVED | 2026-10-07 |
| [specs/2026-10-11-context-profiles-spec.md](specs/2026-10-11-context-profiles-spec.md) | Context Profiles (full/compact) — token-effiziente Kontextartefakte für alle 9 Provider | APPROVED | 2026-10-11 |
| [specs/2026-10-11-pr-templates-spec.md](specs/2026-10-11-pr-templates-spec.md) | PR-Templates (generic / platform / project, mit Variablen) — Feature-Spezifikation | APPROVED (2026-12-16) | 2026-10-11 |
| [specs/2026-10-22-opencode-entrypoint-1006-spec.md](specs/2026-10-22-opencode-entrypoint-1006-spec.md) | Opencode-Einstiegspunkt (#1006) — mode primary + default_agent auch auf v1, Gate-Kopplung, Managed-Merge | APPROVED | 2026-10-22 |
| [specs/2026-10-22-opencode-v2-support-spec.md](specs/2026-10-22-opencode-v2-support-spec.md) | Opencode v2-Support Phasen B-D (Config-Keys, Permissions/MCP/Gate-Plugin, Agent-Frontmatter nativ) | APPROVED | 2026-10-22 |
| [specs/2026-10-23-fleet-server-spec.md](specs/2026-10-23-fleet-server-spec.md) | Fleet-Server (Phasen 1-4) — Read-Only-Dashboard, Config-Ansicht, Remote-Sync-Trigger, Remote-Config-Edit | APPROVED (2026-10-29) | 2026-10-23 |
| [specs/2026-10-24-tmp-sink-injection-spec.md](specs/2026-10-24-tmp-sink-injection-spec.md) | Tmp-Sink-Injektion — Spec | APPROVED (2026-10-24) | 2026-10-24 |
| [specs/2026-10-29-bugfix-wave-3-spec.md](specs/2026-10-29-bugfix-wave-3-spec.md) | Bugfix-Welle 3 — Spec (Rest-Welle) | APPROVED (2026-10-29) | 2026-10-29 |
| [specs/2026-10-30-test-hygiene-945-design.md](specs/2026-10-30-test-hygiene-945-design.md) | Test-Hygiene #945 (Wave 4) — Spec | APPROVED (2026-10-31) | 2026-10-30 |
| [specs/2026-10-31-release-checklist-spec.md](specs/2026-10-31-release-checklist-spec.md) | Strukturierte Release-Checkliste (off\|advisory\|strict) mit Dry-Check | APPROVED | 2026-10-31 |
| [specs/2026-10-31-test-environments-spec.md](specs/2026-10-31-test-environments-spec.md) | Test-Umgebungen (lokal/remote) pro Projekt mit Remote-Freigabemodell | APPROVED | 2026-10-31 |

### 2026-11

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [specs/2026-11-03-orchestrator-topology-design.md](specs/2026-11-03-orchestrator-topology-design.md) | Orchestrator-Topologie konfigurierbar (primary \| subagent \| hybrid) — Systemdesign | Entwurf | 2026-11-03 |
| [specs/2026-11-04-orchestrator-topology-spec.md](specs/2026-11-04-orchestrator-topology-spec.md) | Orchestrator-Topologie konfigurierbar — Spec | APPROVED (2026-11-04) | 2026-11-04 |
| [specs/2026-11-06-system-audit-remediation-spec.md](specs/2026-11-06-system-audit-remediation-spec.md) | System-Audit-Remediation 2026-11-06 — Spec | APPROVED (2026-11-06) | 2026-11-06 |
| [specs/2026-11-08-1189-tmp-sink-pin-vs-system-temp-approval-note.md](specs/2026-11-08-1189-tmp-sink-pin-vs-system-temp-approval-note.md) | Freigabe-Vermerk (Rev 4) — 'SPEC-1189-tmp-sink-pin-vs-system-temp' | — | 2026-11-08 |
| [specs/2026-11-08-1189-tmp-sink-pin-vs-system-temp-rereview.md](specs/2026-11-08-1189-tmp-sink-pin-vs-system-temp-rereview.md) | Re-Review — Spec 'SPEC-1189-tmp-sink-pin-vs-system-temp' (Issue #1189), Revision 2 | — | 2026-11-08 |
| [specs/2026-11-08-1189-tmp-sink-pin-vs-system-temp-rereview2.md](specs/2026-11-08-1189-tmp-sink-pin-vs-system-temp-rereview2.md) | Re-Review-Nachtrag (Rev 3) — Spec 'SPEC-1189-tmp-sink-pin-vs-system-temp' | — | 2026-11-08 |
| [specs/2026-11-08-1189-tmp-sink-pin-vs-system-temp-review.md](specs/2026-11-08-1189-tmp-sink-pin-vs-system-temp-review.md) | Review — Spec 'SPEC-1189-tmp-sink-pin-vs-system-temp' (Issue #1189) | — | 2026-11-08 |
| [specs/2026-11-08-1189-tmp-sink-pin-vs-system-temp-spec.md](specs/2026-11-08-1189-tmp-sink-pin-vs-system-temp-spec.md) | Tmp-Sink-Pin vs. System-Temp-Root (Issue #1189) — Spec | APPROVED (2026-11-09) — durch den User freigegeben. Der Appr… | 2026-11-08 |
| [specs/2026-11-09-artifact-locations-matrix-spec.md](specs/2026-11-09-artifact-locations-matrix-spec.md) | Artifact-Locations-Matrix für alle Artefakt-Klassen (Issue #1186) — Spec | APPROVED — Approved: 2026-11-09 (User-Freigabe via main_chat… | 2026-11-09 |
| [specs/2026-11-09-commit-authority-grant-spec.md](specs/2026-11-09-commit-authority-grant-spec.md) | Projektseitiger Commit-Authority-Grant für Edit-only-Rollen | APPROVED | 2026-11-09 |
| [specs/2026-11-09-issue-label-taxonomy-spec.md](specs/2026-11-09-issue-label-taxonomy-spec.md) | Issue #1188 — Deklarative Issue-Label-Taxonomie mit steckbaren Tracker-Adaptern — Spec | APPROVED — Approved: 2026-11-09 (User-Freigabe via main_chat… | 2026-11-09 |
| [specs/2026-11-09-orchestrator-mode-topology-design.md](specs/2026-11-09-orchestrator-mode-topology-design.md) | Orchestrator 'mode' × 'topology' — Entscheidungs- und Design-Spec | APPROVED | 2026-11-09 |
| [specs/2026-11-09-project-context-injection-scope-spec.md](specs/2026-11-09-project-context-injection-scope-spec.md) | Project-Context-Injection Scope — Spec | APPROVED — Approved: 2026-11-09 (User-Freigabe via main_chat… | 2026-11-09 |
| [specs/2026-11-11-context-token-1161-spec.md](specs/2026-11-11-context-token-1161-spec.md) | Kontext-Token-Reduktion (#1161 Punkt 2) — Full-Profil-Agentverzeichnis nur ohne eigene Agent-Liste | APPROVED | 2026-11-11 |
| [specs/2026-11-11-1000-checkpoint-tracking-spec.md](specs/2026-11-11-1000-checkpoint-tracking-spec.md) | Checkpoint-Tracking (#1000) — Spec | APPROVED (User, 2026-11-12) | 2026-11-12 |
| [specs/2026-11-11-phase-c-sync-config-spec.md](specs/2026-11-11-phase-c-sync-config-spec.md) | Phase C Sync/Config-Robustheit — Spec | APPROVED (User, 2026-11-12) | 2026-11-12 |
| [specs/2026-11-11-git-agent-merge-permission-spec.md](specs/2026-11-11-git-agent-merge-permission-spec.md) | Machbarkeit einer Permission-Regel nur für den git-Agenten (Merge) | DRAFT | 2026-11-13 |
| [specs/2026-11-11-guard-destructive-ask-spec.md](specs/2026-11-11-guard-destructive-ask-spec.md) | ask-Approval-Pfad für destruktive Git-Operationen im Orchestrator-Guard | DRAFT | 2026-11-13 |
| [specs/2026-11-11-guard-role-attribution-spec.md](specs/2026-11-11-guard-role-attribution-spec.md) | Rollenbindung im Orchestrator-Guard über ein Payload-Feld (Sentinel-Fälschbarkeit) | APPROVED | 2026-11-13 |
| [specs/2026-11-11-hook-single-parse-spec.md](specs/2026-11-11-hook-single-parse-spec.md) | Einmal-Parse der Hook-Payload (hook_json_get_many) im Orchestrator-Guard | APPROVED | 2026-11-13 |
| [specs/2026-11-15-rebaseline-helper-spec.md](specs/2026-11-15-rebaseline-helper-spec.md) | Rebaseline-Helper — Spec | APPROVED (Nutzer, 2026-11-16) — Entscheidungen OF-1/5/6 entschieden (Nutzer, 2026-11-16) | 2026-11-15 |
| [specs/2026-11-15-git-trailer-contract-spec.md](specs/2026-11-15-git-trailer-contract-spec.md) | Git-Trailer-Vertrag — Spec | APPROVED (User, 2026-11-15, mit Änderungen: auto_commit-Rollen und Admin-UI im selben PR) | 2026-11-15 |
| [specs/2026-11-16-temp-root-and-reqogniloom-duplicate-spec.md](specs/2026-11-16-temp-root-and-reqogniloom-duplicate-spec.md) | Temp-Root-Determinismus und ReqogniLoom-Doppel-Einbindung — Spec | APPROVED (Nutzer, 2026-11-16) | 2026-11-16 |
| [specs/2026-11-19-worker-control-capability-spec.md](specs/2026-11-19-worker-control-capability-spec.md) | Worker-Control-Capability (PR B / P12 / E-17) — Spec | APPROVED | 2026-11-19 |
| [specs/2026-11-20-phase-i-896-concept.md](specs/2026-11-20-phase-i-896-concept.md) | Phase-I-Konzept #896 — Admin-UI Startmodus local/network | APPROVED | 2026-11-20 |
| [specs/2026-11-20-phase-i-681-concept.md](specs/2026-11-20-phase-i-681-concept.md) | Phase-I-Konzept #681 — Liveness Verification für langlebige Subagent-Dispatches | APPROVED | 2026-11-20 |
| [specs/2026-11-20-phase-i-339-concept.md](specs/2026-11-20-phase-i-339-concept.md) | Phase-I-Konzept — SE-Kaskaden-Standardisierung / Rest-Arbeit (#339) | APPROVED | 2026-11-20 |
| [specs/2026-11-20-phase-f-children-addendum-spec.md](specs/2026-11-20-phase-f-children-addendum-spec.md) | Kinder-Addendum Phase F (#1201/#1202) — Spec (Roadmap PR 3.5 / P20, Task 0) | APPROVED (User, 2026-11-21, direkt freigegeben ohne Review) | 2026-11-20 |
| [specs/2026-11-20-p10-orchestration-checks-spec.md](specs/2026-11-20-p10-orchestration-checks-spec.md) | P10 — Orchestration-Checks (PR 0.3 / E-05) — Spec | APPROVED (User, 2026-11-19, Roadmap approved — E-05; Spec nachgereicht durch Orchestrator, keine neue Entscheidung) | 2026-11-20 |
| [specs/2026-11-20-intent-routing-spec.md](specs/2026-11-20-intent-routing-spec.md) | Intent-Routing-Tabelle — Spec (Roadmap PR 0.6 / P25) | APPROVED | 2026-11-20 |
| [specs/2026-11-20-artifact-mode-gating-spec.md](specs/2026-11-20-artifact-mode-gating-spec.md) | Artifact-Mode-Gating — Spec (Roadmap PR 3.4 / P18 / #1209, E-T7) | APPROVED (User, 2026-11-21, direkt freigegeben ohne Review) | 2026-11-20 |
| [specs/2026-11-20-agent-improvement-loop-batch0-spec.md](specs/2026-11-20-agent-improvement-loop-batch0-spec.md) | Agent-Verbesserungsschleife Batch 0 — Mess-CLI, Rubrik-Lint, Ratsche, Sektionsschema | APPROVED | 2026-11-20 |
| [specs/2026-11-11-routing-language-779-780-spec.md](specs/2026-11-11-routing-language-779-780-spec.md) | Routing-Sprache und Keyword-Hygiene (#779 Rest + #780) — Spec | APPROVED | 2026-11-22 |
| [specs/2026-11-11-req-id-format-1167-spec.md](specs/2026-11-11-req-id-format-1167-spec.md) | REQ-ID-Format (Issue #1167, Phase H Task 19) — Spec | APPROVED | 2026-11-22 |
| [specs/2026-11-11-model-range-960-spec.md](specs/2026-11-11-model-range-960-spec.md) | model_range — Tier-Range-Routing nach Taskgröße (S/M/L/XL) — Spec (Issue #960, Phase H Task 16) | APPROVED | 2026-11-22 |
| [specs/2026-11-11-evidence-discipline-1014-spec.md](specs/2026-11-11-evidence-discipline-1014-spec.md) | Evidence Discipline (#1014) — Spec (Issue #1014, Phase H Task 0) | APPROVED | 2026-11-22 |
| [specs/2026-11-23-se-base-dir-placeholder-1198-spec.md](specs/2026-11-23-se-base-dir-placeholder-1198-spec.md) | SE_BASE_DIR single-brace placeholder (#1198) — Spec | APPROVED | 2026-11-23 |
| [specs/2026-11-23-schema-unknown-keys-warn-1141-spec.md](specs/2026-11-23-schema-unknown-keys-warn-1141-spec.md) | Unknown top-level config keys → WARNING (#1141) — Spec | APPROVED | 2026-11-23 |
| [specs/2026-11-23-provider-agnostic-sync-hooks-wave-5-spec.md](specs/2026-11-23-provider-agnostic-sync-hooks-wave-5-spec.md) | Provider-agnostic Sync/Hooks/MCP — Bundle Wave 5 — Spec | APPROVED (2026-11-23) — Freigabe: User (Hauptsitzung); gibt den Plan frei | 2026-11-23 |
| [specs/2026-11-23-opencode-worker-shell-tool-1329-spec.md](specs/2026-11-23-opencode-worker-shell-tool-1329-spec.md) | Opencode-Worker Shell-Capability Contract (#1329) — Spec | APPROVED | 2026-11-23 |
| [specs/2026-11-23-destructive-gate-approval-1217-spec.md](specs/2026-11-23-destructive-gate-approval-1217-spec.md) | Destructive-Gate: user-approval path (#1217) — Spec | APPROVED | 2026-11-23 |
| [specs/2026-11-23-decision-t21-scope-gap-spec.md](specs/2026-11-23-decision-t21-scope-gap-spec.md) | T21-Scope-Gap (Punkt 4) — Spec | APPROVED | 2026-11-23 |
| [specs/2026-11-23-decision-1344-opencode-dispatch-spec.md](specs/2026-11-23-decision-1344-opencode-dispatch-spec.md) | OpenCode-Orchestrator Dispatch-Form (#1344) — Spec | APPROVED | 2026-11-23 |
| [specs/2026-11-23-decision-1335-payload-attribution-spec.md](specs/2026-11-23-decision-1335-payload-attribution-spec.md) | Payload-Attribution (#1210) als Allow-Matching-Quelle für die git-Rolle (#1335) | APPROVED | 2026-11-23 |
| [specs/2026-11-23-decision-1329-shell-grant-spec.md](specs/2026-11-23-decision-1329-shell-grant-spec.md) | Opencode-Worker Shell-Grant Entscheidung (#1329) — Spec | APPROVED | 2026-11-23 |
| [specs/2026-11-23-decision-1323-doctor-check-spec.md](specs/2026-11-23-decision-1323-doctor-check-spec.md) | Doctor-Consistency-Check für unbekannte Tool-Namen (#1323) — Spec | APPROVED | 2026-11-23 |
| [specs/2026-11-23-decision-1204-adminui-conventions-spec.md](specs/2026-11-23-decision-1204-adminui-conventions-spec.md) | Admin-UI: inerte conventions.issues.* kennzeichnen, issues.language editierbar machen (#1204) | APPROVED | 2026-11-23 |
| [specs/2026-11-23-decision-1203-labels-flags-spec.md](specs/2026-11-23-decision-1203-labels-flags-spec.md) | Entscheidung #1203 — `--label` / `--backup-label` vs. `--labels` — Spec | APPROVED | 2026-11-23 |
| [specs/2026-11-23-decision-1201-label-namespace-spec.md](specs/2026-11-23-decision-1201-label-namespace-spec.md) | Issue-Label-Namespace: plattformkonforme Projektion (#1201) — Spec | APPROVED | 2026-11-23 |
| [specs/2026-11-23-1217-ask-live-test-anleitung.md](specs/2026-11-23-1217-ask-live-test-anleitung.md) | Harness-Live-Test: Destructive-Gate `ask`-Pfad (#1217) — Anleitung | INSTRUCTIONS-ONLY | 2026-11-23 |
| [specs/2026-11-27-commands-system-gaps-spec.md](specs/2026-11-27-commands-system-gaps-spec.md) | Commands-System Restlücken (REQ-CMD-01..10) — Spec | APPROVED (2026-11-27) | 2026-11-27 |
| [specs/2026-11-28-perf-test-cycles-spec.md](specs/2026-11-28-perf-test-cycles-spec.md) | Testzyklen verkuerzen (Perf-PR) — Spec | APPROVED (User-Freigabe 2026-11-28) | 2026-11-28 |
| [specs/2026-11-28-admin-setup-mode-spec.md](specs/2026-11-28-admin-setup-mode-spec.md) | Admin-UI Setup-Modus — Spec | APPROVED (User-Freigabe 2026-11-28) | 2026-11-28 |
| [specs/2026-11-30-fleet-server-rev-1.7-errata-spec.md](specs/2026-11-30-fleet-server-rev-1.7-errata-spec.md) | Errata zu SPEC-FLEET-SERVER-2026-10-23 Rev. 1.7 | — | 2026-11-30 |
| [specs/2026-11-30-harness-compat-wave-spec.md](specs/2026-11-30-harness-compat-wave-spec.md) | Harness-Kompatibilitäts-Welle (Audit #1409-#1420, #1256-Kommentar) — Spec | APPROVED (2026-12-01) | 2026-11-30 |
| [specs/2026-12-04-bugfix-wave-2-spec.md](specs/2026-12-04-bugfix-wave-2-spec.md) | Bugfix-Welle 2: Surface-Runtime-Gate + Label-Namespace (#1428, #1201) — Spec | APPROVED (2026-12-04) | 2026-12-04 |
| [specs/2026-12-06-viz-origin-guard-spec.md](specs/2026-12-06-viz-origin-guard-spec.md) | Viz-Logger Origin/Host-Guard (#1272) — Spec | APPROVED (2026-12-06) | 2026-12-06 |
| [specs/2026-12-06-specpath-and-digest-spec.md](specs/2026-12-06-specpath-and-digest-spec.md) | Spec-Pfad sichtbar machen (deaktivierter Workflow) + Digest-Test-Konsolidierung (#1406, #1425) — Spec | APPROVED (2026-12-06) | 2026-12-06 |
| [specs/2026-12-06-fleet-f2-followups-spec.md](specs/2026-12-06-fleet-f2-followups-spec.md) | Fleet F2 Phase-4 Follow-ups (Rest) (#1407) — Spec | APPROVED (2026-12-06) | 2026-12-06 |
| [specs/2026-12-06-handoff-command-spec.md](specs/2026-12-06-handoff-command-spec.md) | `/handoff` — resumable Session-Prompt erzeugen (#1405) — Spec | APPROVED (2026-12-06) | 2026-12-06 |
| [specs/2026-12-07-viz-event-source-spec.md](specs/2026-12-07-viz-event-source-spec.md) | Viz Event Source (`viz.event_source`) — Spec | APPROVED (2026-12-07) | 2026-12-07 |
| [specs/2026-12-07-viz-event-writers-spec.md](specs/2026-12-07-viz-event-writers-spec.md) | Viz Event Writers: ein Writer, Lock-Verfall, Legacy-Rotation (#1267) | APPROVED (2026-12-07) | 2026-12-07 |
| [specs/2026-12-28-fleet-host-connector-spec.md](specs/2026-12-28-fleet-host-connector-spec.md) | Fleet Host-Connector — Spec | APPROVED (2027-01-01) | 2026-12-28 |
| [specs/2027-01-01-fleet-pixel-office-spec.md](specs/2027-01-01-fleet-pixel-office-spec.md) | Fleet Live-Ansicht („Pixel-Büro“) — Spec | Entwurf (DRAFT) | 2027-01-01 |
| [specs/2026-12-28-hermes-plugin-hardening-demo-spec.md](specs/2026-12-28-hermes-plugin-hardening-demo-spec.md) | Hermes-Plugin-Härtung & repo-gebundene agent-meta-Abarbeitung — Specification (draft v0.1) | DRAFT (Review) | 2026-12-28 |

### ohne Datum

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [specs/767-auto-commit-permission-authority.md](specs/767-auto-commit-permission-authority.md) | auto_commit Commit-Authority vs. tatsächliche Permissions — Spec | Entwurf \| Issue: #767 \| verwandt: #694, #706 | — |

## adr (26)

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [adr/0001-pyyaml-runtime-ausnahme.md](adr/0001-pyyaml-runtime-ausnahme.md) | ADR 0001: PyYAML als dokumentierte Runtime-Ausnahme | Accepted | 2026-10-30 |
| [adr/0002-orchestrator-mode-topology.md](adr/0002-orchestrator-mode-topology.md) | ADR 0002: Orchestrator 'mode' × 'topology' — Positionen, Gate-Zusagen und Defaults | Accepted | 2026-11-09 |
| [adr/0003-entry-prefix-ic4-ausnahme.md](adr/0003-entry-prefix-ic4-ausnahme.md) | ADR 0003: `entry_prefix` — Ausnahme von IC-4 (byte-identische Migrations-Invariante) | Superseded by ADR 0021 (2026-12-23) | 2026-11-23 |
| [adr/0004-gemini-frontmatter-foreign-keys.md](adr/0004-gemini-frontmatter-foreign-keys.md) | ADR 0004: Gemini-Fremd-Keys im Frontmatter — Strip über `frontmatter_strip_fields` plus `--validate`-Allowlist | Accepted | 2026-12-01 |
| [adr/0005-opencode-surface-version-default.md](adr/0005-opencode-surface-version-default.md) | ADR 0005: OpenCode-Default `surface-version` bleibt v1 — SDK-Paketnamen V1 vs. V2 | Superseded by ADR 0024 (2026-12-30) | 2026-12-01 |
| [adr/0006-containment-extra-roots.md](adr/0006-containment-extra-roots.md) | ADR 0006: Containment-Zusatzwurzeln (Harness-Scratchpad / `additionalDirectories`) | Accepted (2026-12-01) | 2026-12-01 |
| [adr/0007-gemini-antigravity-surface-profiles.md](adr/0007-gemini-antigravity-surface-profiles.md) | ADR 0007: Gemini-/Antigravity-Surface-Profile per Config-Key, Default unverändert | Accepted | 2026-12-01 |
| [adr/0008-opencode-v2-frontmatter-provenance.md](adr/0008-opencode-v2-frontmatter-provenance.md) | ADR 0008: OpenCode-v2-Frontmatter — Metadaten in den Provenance-Kommentar, surface-scoped gestrippt | Accepted | 2026-12-05 |
| [adr/0009-domain-subfolders.md](adr/0009-domain-subfolders.md) | ADR 0009: Domänen-Unterordner in `agents/1-generic` — genau eine Ebene, global eindeutige Stems, Allowlist | Accepted | 2026-12-14 |
| [adr/0010-model-range-tier-clamp.md](adr/0010-model-range-tier-clamp.md) | ADR 0010: `model_range` als Tier-Klemme — Projekt-Policy, Empfehlungstabelle, Klemmsemantik (P1–P5) | Accepted | 2026-12-14 |
| [adr/0011-merge-policy.md](adr/0011-merge-policy.md) | ADR 0011: Konfigurierbare Merge-Policy — `manual` als gewünschte Autorität, Durchsetzung opt-in (#783) | Proposed | 2026-12-13 |
| [adr/0012-family-content-channel.md](adr/0012-family-content-channel.md) | ADR 0012: Familien-Kanon als Inhaltskanal — Quelle statt Layer (#877) | Accepted | 2026-12-17 |
| [adr/0013-google-generativeai-dev-tool-ausnahme.md](adr/0013-google-generativeai-dev-tool-ausnahme.md) | ADR 0013: `google-generativeai` als dokumentierte Dev-/Tool-Ausnahme (#1593) | Accepted | 2026-12-18 |
| [adr/0014-project-roles.md](adr/0014-project-roles.md) | ADR 0014: Projektlokale Rollen — zweite Rollen-Quelle, Kollision als ERROR (#958) | Accepted | 2026-12-17 |
| [adr/0016-hermes-provider-target.md](adr/0016-hermes-provider-target.md) | ADR 0016: Hermes als opt-in Provider-Target — vier Registries, PAL-Profil §6a, strikt bool (#800) | Accepted (Gate 1, 2026-12-20) | 2026-12-20 |
| [adr/0017-hermes-thin-plugin.md](adr/0017-hermes-thin-plugin.md) | ADR 0017: Dünnes Hermes-Plugin — JSON-Manifest als einzige Datenquelle, Fail-loud-Guard (#800) | Accepted (Gate 1, 2026-12-20) | 2026-12-20 |
| [adr/0018-hermes-fleet-speaker.md](adr/0018-hermes-fleet-speaker.md) | ADR 0018: Fleet-Sprecher bleibt der Admin-Server-Client — Hermes nur als `providers`-String (#800) | Accepted (Gate 1, 2026-12-20) | 2026-12-20 |
| [adr/0019-hermes-model-range-routing.md](adr/0019-hermes-model-range-routing.md) | ADR 0019: Delegation-Routen tragen `model_range`-geklemmte abstrakte Tiers, keine Modell-IDs (#800) | Accepted (Gate 1, 2026-12-20) | 2026-12-20 |
| [adr/0020-hermes-plugin-install-contract.md](adr/0020-hermes-plugin-install-contract.md) | ADR 0020: Plugin-Installation als separater Schritt — `$HERMES_HOME/plugins/agent-meta` (#800) | Accepted (Gate 1, 2026-12-20) | 2026-12-20 |
| [adr/0021-changelog-default-ebenen.md](adr/0021-changelog-default-ebenen.md) | ADR 0021: CHANGELOG-Default in drei Ebenen — `entry_prefix` folgt der REQ-Traceability | Accepted | 2026-12-23 |
| [adr/0022-self-host-root-sync-allow.md](adr/0022-self-host-root-sync-allow.md) | ADR 0022: Self-Host Root Full-Sync Allow für Claude Code (Option B) — governte Umkehr des #1735-Root-Ausschlusses mit akzeptiertem Selbstmodifikations-/TOCTOU-/`provider-isolation`-Auto-Run-Risiko (Q1=B/Q2=Claude Code, #1735, PR #1736) | Accepted (APPROVED 2026-12-25) | 2026-12-25 |
| [adr/0023-fleet-host-connector.md](adr/0023-fleet-host-connector.md) | ADR-0023: Fleet Host-Connector — ein Client-Dienst je Host für mehrere Repos | Accepted (2027-01-01) | 2026-12-28 |
| [adr/0024-opencode-default-surface-version-v2.md](adr/0024-opencode-default-surface-version-v2.md) | ADR 0024: OpenCode-Default `surface-version` v2 — v1 bleibt expliziter Opt-in | Accepted | 2026-12-30 |
| [adr/0025-commit-sentinel-refusal-fallback.md](adr/0025-commit-sentinel-refusal-fallback.md) | ADR 0025: Abgelehnter Sentinel-Commit — dokumentierter Fallback über die `git`-Rolle | Accepted | 2026-12-30 |
| [adr/0026-user-approved-release-command-main-chat.md](adr/0026-user-approved-release-command-main-chat.md) | ADR 0026: Nutzer-freigegebener Release-Befehl im strict Main Chat — dokumentierter Fallback statt Guard-Lockerung | Accepted | 2026-12-31 |
| [adr/0027-intent-routing-manifest.md](adr/0027-intent-routing-manifest.md) | ADR 0027: Intent-Routing-Manifest — eigene Datei `config/routing/manifest.yaml` | Accepted | 2027-01-01 |

## reviews (33)

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [reviews/2026-10-07-system-review.md](reviews/2026-10-07-system-review.md) | System-Review agent-meta — 2026-10-07/08 | — | 2026-10-07 |
| [reviews/2026-10-11-context-profiles-spec-review-2.md](reviews/2026-10-11-context-profiles-spec-review-2.md) | Re-Review: SPEC-CONTEXT-PROFILES-2026-10-11 (Rev. 3, DRAFT) | — | 2026-10-11 |
| [reviews/2026-10-11-context-profiles-spec-review-3.md](reviews/2026-10-11-context-profiles-spec-review-3.md) | Drittes Review (begrenzt): SPEC-CONTEXT-PROFILES-2026-10-11 (Rev. 3.3, DRAFT) | — | 2026-10-11 |
| [reviews/2026-10-11-context-profiles-spec-review.md](reviews/2026-10-11-context-profiles-spec-review.md) | Review: SPEC-CONTEXT-PROFILES-2026-10-11 (Rev. 2.2, DRAFT) | — | 2026-10-11 |
| [reviews/2026-10-11-provider-support-und-bug-reduktionsplan.md](reviews/2026-10-11-provider-support-und-bug-reduktionsplan.md) | Provider-Support-Analyse und Bug-Reduktionsplan — 2026-10-11 | — | 2026-10-11 |
| [reviews/2026-10-11-w2-b1-dod-push-check-review-findings.md](reviews/2026-10-11-w2-b1-dod-push-check-review-findings.md) | Review-Befunde W2-B1 — 'dod-push-check.sh' (SR-B-02/03/04/21, SR-B-07) | — | 2026-10-11 |
| [reviews/2026-10-22-opencode-entrypoint-1006-spec-rereview.md](reviews/2026-10-22-opencode-entrypoint-1006-spec-rereview.md) | Re-Review: Opencode-Einstiegspunkt (#1006) — Spec Rev. 1.1 + Plan | — | 2026-10-22 |
| [reviews/2026-10-22-opencode-entrypoint-1006-spec-review.md](reviews/2026-10-22-opencode-entrypoint-1006-spec-review.md) | Review: Opencode-Einstiegspunkt (#1006) — Spec | — | 2026-10-22 |
| [reviews/2026-10-22-opencode-v2-support-spec-rereview.md](reviews/2026-10-22-opencode-v2-support-spec-rereview.md) | Re-Review: SPEC-OPENCODE-V2-SUPPORT-2026-10-22 (Rev. 1.1) und Plan | — | 2026-10-22 |
| [reviews/2026-10-22-opencode-v2-support-spec-review.md](reviews/2026-10-22-opencode-v2-support-spec-review.md) | Review: SPEC-OPENCODE-V2-SUPPORT-2026-10-22 (Rev. 1.0, Entwurf) | — | 2026-10-22 |
| [reviews/2026-10-24-tmp-sink-injection-spec-review.md](reviews/2026-10-24-tmp-sink-injection-spec-review.md) | Review — Tmp-Sink-Injektion Spec | — | 2026-10-24 |
| [reviews/2026-10-30-test-hygiene-945-rev3-narrow-review.md](reviews/2026-10-30-test-hygiene-945-rev3-narrow-review.md) | Narrow Review — SPEC-test-hygiene-945, Revision 3 | — | 2026-10-30 |
| [reviews/2026-11-03-orchestrator-topology-design-review.md](reviews/2026-11-03-orchestrator-topology-design-review.md) | Review — Orchestrator-Topologie (SPEC-orchestrator-topology-2026-11-03) | — | 2026-11-03 |
| [reviews/2026-11-09-orchestrator-mode-topology-rereview.md](reviews/2026-11-09-orchestrator-mode-topology-rereview.md) | Re-Review — Orchestrator 'mode' × 'topology' (#1190), Rev. 2 | — | 2026-11-09 |
| [reviews/2026-11-09-orchestrator-mode-topology-review.md](reviews/2026-11-09-orchestrator-mode-topology-review.md) | Review — Orchestrator 'mode' × 'topology' (#1190) | — | 2026-11-09 |
| [reviews/2026-11-20-agent-loop-batch0-spec-review.md](reviews/2026-11-20-agent-loop-batch0-spec-review.md) | Concept-/Spec-Review — Agent-Verbesserungsschleife Batch 0 | — | 2026-11-20 |
| [reviews/2026-11-23-decision-1323-doctor-check-spec-review.md](reviews/2026-11-23-decision-1323-doctor-check-spec-review.md) | Spec-Review — Doctor-Consistency-Check für unbekannte Tool-Namen (#1323) | — | 2026-11-23 |
| [reviews/concept-review-systemaudit-umsetzungsplan-2026-11-25.md](reviews/concept-review-systemaudit-umsetzungsplan-2026-11-25.md) | Concept Review — Systemaudit-Umsetzungsplan | — | 2026-11-25 |
| [reviews/2026-11-30-fleet-f2-threat-model-review.md](reviews/2026-11-30-fleet-f2-threat-model-review.md) | Threat-Model-Re-Review — Fleet-Server Schreibpfad (Phase 3+4) | — | 2026-11-30 |
| [reviews/2026-12-04-framework-hygiene-wave-spec-review.md](reviews/2026-12-04-framework-hygiene-wave-spec-review.md) | Review — Framework-Hygiene-Welle (2026-12-04) — Spec, Runde 1 | — | 2026-12-04 |
| [reviews/2026-12-05-doctor-skip-visibility-manager-handover-spec-review-r2.md](reviews/2026-12-05-doctor-skip-visibility-manager-handover-spec-review-r2.md) | Review — Doctor-Skip-Sichtbarkeit & Manager-Clean-Handover (#1461) — Spec, Runde 2 | — | 2026-12-05 |
| [reviews/2026-12-05-doctor-skip-visibility-manager-handover-spec-review-r3.md](reviews/2026-12-05-doctor-skip-visibility-manager-handover-spec-review-r3.md) | Review — Doctor-Skip-Sichtbarkeit & Manager-Clean-Handover (#1461) — Spec, Runde 3 (FINAL) | — | 2026-12-05 |
| [reviews/2026-12-05-doctor-skip-visibility-manager-handover-spec-review.md](reviews/2026-12-05-doctor-skip-visibility-manager-handover-spec-review.md) | Review — Doctor-Skip-Sichtbarkeit & Manager-Clean-Handover (#1461) — Spec, Runde 1 | — | 2026-12-05 |
| [reviews/2026-12-05-opencode-v2-frontmatter-spec-review.md](reviews/2026-12-05-opencode-v2-frontmatter-spec-review.md) | Review — OpenCode-V2-Frontmatter-Shape & Metadaten-Provenance (#1464) — Spec | — | 2026-12-05 |
| [reviews/spec-review-foreign-frontmatter-allowlists.md](reviews/spec-review-foreign-frontmatter-allowlists.md) | Spec-Review — Fremd-Frontmatter-Allowlists für Claude/OpenCode (#1429) | — | 2026-12-05 |
| [reviews/concept-review-merge-policy-783-2026-12-13.md](reviews/concept-review-merge-policy-783-2026-12-13.md) | Concept Review — Merge-Policy #783 (Spec `2026-12-13-merge-policy-783-spec.md`) | — | 2026-12-14 |
| [reviews/concept-review-hermes-plugin-provider-2026-12-14.md](reviews/concept-review-hermes-plugin-provider-2026-12-14.md) | Concept Review — Hermes Plugin + Provider Target + Fleet (`2026-12-14-hermes-plugin-and-provider-concept.md`) | CHANGES_REQUESTED | 2026-12-14 |
| [reviews/concept-review-complexity-tier-routing-2026-12-15.md](reviews/concept-review-complexity-tier-routing-2026-12-15.md) | Spec Review — Complexity Tier Routing (`2026-12-15-complexity-tier-routing-spec.md`) | APPROVE | 2026-12-15 |
| [reviews/2026-12-17-family-layer-877-review.md](reviews/2026-12-17-family-layer-877-review.md) | Concept Review — Domain-Cluster und Familien-Layer (#877) (`2026-12-14-domain-clusters-and-family-layer-877-concept.md`) | CHANGES_REQUESTED | 2026-12-17 |
| [reviews/2026-12-17-family-layer-877-review-round2.md](reviews/2026-12-17-family-layer-877-review-round2.md) | Concept Review — Domain-Cluster und Familien-Layer (#877) — Runde 2 (`2026-12-14-domain-clusters-and-family-layer-877-concept.md`, Rev. 2) | APPROVED | 2026-12-17 |
| [reviews/2026-12-29-model-inherit-scope-spec-review.md](reviews/2026-12-29-model-inherit-scope-spec-review.md) | Concept Review: model-inherit-main-chat Scope (orchestrator-only) | — | 2026-12-29 |
| [reviews/2027-01-01-intent-routing-plans-review-r2.md](reviews/2027-01-01-intent-routing-plans-review-r2.md) | Review Runde 2 — Intent-Routing Plan-Satz Etappen 2–9 | APPROVED | 2027-01-01 |
| [reviews/2027-01-01-intent-routing-plans-review.md](reviews/2027-01-01-intent-routing-plans-review.md) | Review — Intent-Routing Plan-Satz Etappen 2–9 | CHANGES_REQUESTED | 2027-01-01 |

## guides (37)

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [guides/ci-workflow-conventions.md](guides/ci-workflow-conventions.md) | CI Workflow Conventions | — | 2026-12-13 |
| [guides/context-block-inventory.md](guides/context-block-inventory.md) | Context-Block-Inventory (Issue #540, Phase A3) | — | — |
| [guides/cross-harness-dev-isolation.md](guides/cross-harness-dev-isolation.md) | Cross-Harness Dev-Isolation via Separate Git Checkouts | — | — |
| [guides/framework-reference.md](guides/framework-reference.md) | Framework-Referenz | — | — |
| [guides/mcp-onboarding-checklist.md](guides/mcp-onboarding-checklist.md) | MCP Onboarding-Checkliste | — | — |
| [guides/mcp-setup.md](guides/mcp-setup.md) | MCP Setup — Best Practices | — | — |
| [guides/quality-pipelines.md](guides/quality-pipelines.md) | Quality Pipelines | — | — |
| [guides/reflection-loops.md](guides/reflection-loops.md) | Reflection-Loops — Generische Iterative Verbesserung | — | — |
| [guides/test-repo-validation.md](guides/test-repo-validation.md) | Test-Repository Validation | — | — |
| [guides/agent-meta-manager-playbook.md](guides/agent-meta-manager-playbook.md) | agent-meta-manager playbook | — | — |

### guides/ci

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [guides/ci/sync-check.md](guides/ci/sync-check.md) | CI: Provider Context Sync Check | — | — |

### guides/features

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [guides/features/agent-composition.md](guides/features/agent-composition.md) | Agent Composition — extends & patches | — | — |
| [guides/features/agent-delegation-map.md](guides/features/agent-delegation-map.md) | Agent Delegation Map | — | — |
| [guides/features/agent-isolation.md](guides/features/agent-isolation.md) | Agent Isolation — 'isolation: worktree' | — | — |
| [guides/features/agent-memory.md](guides/features/agent-memory.md) | Agent Memory — Persistentes Agenten-Gedächtnis | — | — |
| [guides/features/agent-versioning.md](guides/features/agent-versioning.md) | Agent-Versionierung | — | — |
| [guides/features/commands.md](guides/features/commands.md) | Commands — Slash Commands im agent-meta Layer-System | — | — |
| [guides/features/consistency-check.md](guides/features/consistency-check.md) | Howto: Consistency-Check | — | — |
| [guides/features/external-skills.md](guides/features/external-skills.md) | External Skills — Vollständige Anleitung | — | — |
| [guides/features/family-canon.md](guides/features/family-canon.md) | Familien-Kanon als Inhaltskanal (`family:`) | — | 2026-12-17 |
| [guides/features/hooks.md](guides/features/hooks.md) | Hooks — Shell-Hooks im agent-meta Layer-System | — | — |
| [guides/features/lifecycle-triggers.md](guides/features/lifecycle-triggers.md) | Lifecycle Triggers — Agenten-Tasks bei Git-Events | — | — |
| [guides/features/platform-config.md](guides/features/platform-config.md) | Platform Config Instantiation | — | — |
| [guides/features/pr-templates.md](guides/features/pr-templates.md) | PR-Templates (`pr-templates`) | — | 2026-12-16 |
| [guides/features/provider-abstraction-layer.md](guides/features/provider-abstraction-layer.md) | Provider Abstraction Layer (PAL) — Syntax-Isolation | — | — |
| [guides/features/recommended-skills.md](guides/features/recommended-skills.md) | Recommended Skills Registry — Anleitung | — | — |
| [guides/features/rules-preset-optimization.md](guides/features/rules-preset-optimization.md) | Rules-Optimierung für Token-Effizienz | — | — |
| [guides/features/rules.md](guides/features/rules.md) | Rules — Projekt-globale Regeln für alle Agenten | — | — |
| [guides/features/sync-concept.md](guides/features/sync-concept.md) | agent-meta Sync-Konzept | — | — |
| [guides/features/test-environments.md](guides/features/test-environments.md) | Test-Umgebungen ('test-environments') | — | — |

### guides/mcp

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [guides/mcp/honcho-setup.md](guides/mcp/honcho-setup.md) | Honcho MCP Setup | — | — |
| [guides/mcp/playwright-setup.md](guides/mcp/playwright-setup.md) | Playwright MCP — Setup | — | — |
| [guides/mcp/reqogniloom-setup.md](guides/mcp/reqogniloom-setup.md) | ReqogniLoom MCP Setup | — | — |

### guides/setup

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [guides/setup/config-layout.md](guides/setup/config-layout.md) | Config-Layout — Drei Ebenen, klare Zuständigkeiten | — | — |
| [guides/setup/first-steps.md](guides/setup/first-steps.md) | First Steps — agent-meta einrichten | — | — |
| [guides/setup/instantiate-project.md](guides/setup/instantiate-project.md) | Howto: Neues Projekt mit agent-meta einrichten | — | — |
| [guides/setup/upgrade-guide.md](guides/setup/upgrade-guide.md) | Upgrade Guide — agent-meta auf neue Version aktualisieren | — | — |

## api (8)

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [api/fleet-api-reference.md](api/fleet-api-reference.md) | Fleet-Server API-Referenz (F1, F2 Phase 3 und 4) | — | 2026-10-23 |
| [api/admin-ui-reference.md](api/admin-ui-reference.md) | Admin UI & Function Reference | — | — |
| [api/cli-reference.md](api/cli-reference.md) | CLI Reference: 'sync.py' | — | — |
| [api/composition-system.md](api/composition-system.md) | Agent-Meta Composition System | — | — |
| [api/pal-variables.md](api/pal-variables.md) | Provider Abstraction Layer (PAL) Variables | — | — |
| [api/slash-commands.md](api/slash-commands.md) | Slash Commands Reference | — | — |
| [api/viz-api.md](api/viz-api.md) | Viz-Report API-Dokumentation | — | — |
| [api/viz-event-schema.md](api/viz-event-schema.md) | Viz-Event-Schema | — | — |

## concepts (43)

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [concepts/2026-08-18-convention-profiles.md](concepts/2026-08-18-convention-profiles.md) | Konzept: Konfigurierbare Namens-/Versionierungs-Konventionen ("Convention Profiles") | Draft für Review-Stufe. Kein REQ-ID vergeben — Ideation-Phas… | 2026-08-18 |
| [concepts/2026-12-14-domain-clusters-and-family-layer-877-concept.md](concepts/2026-12-14-domain-clusters-and-family-layer-877-concept.md) | Domain-Cluster und Familien-Layer (#877) — Concept (Rev. 2, RVW-FAM877-01..21 adressiert) | APPROVED (2026-12-17) | 2026-12-14 |
| [concepts/2026-12-14-project-roles-958-concept.md](concepts/2026-12-14-project-roles-958-concept.md) | Projektlokale Rollen (#958) — Concept | PROPOSED | 2026-12-14 |
| [concepts/2026-12-14-hermes-plugin-and-provider-concept.md](concepts/2026-12-14-hermes-plugin-and-provider-concept.md) | agent-meta Hermes-Plugin + Hermes-Provider-Ausbau inkl. Fleet-Anbindung — Concept | PROPOSED | 2026-12-14 |
| [concepts/2026-12-15-complexity-tier-routing-concept.md](concepts/2026-12-15-complexity-tier-routing-concept.md) | Complexity-basiertes Tier-Routing mit Rollen-Tier-Floors, Free-Tier-Nutzung und direkter Modellwahl — Concept | PROPOSED | 2026-12-15 |
| [concepts/cross-cutting-findings-778.md](concepts/cross-cutting-findings-778.md) | Konzept: Cross-cutting Role Findings (#778) — Dispositionen | APPROVED (Nutzergo 22.11 — Konzept auf Basis des freigegebenen Phasenplans 2026-11-11-phase-h-context-eval.md nachgetra… | 2026-11-11 |
| [concepts/evidence-discipline-1014.md](concepts/evidence-discipline-1014.md) | Konzept: Evidence Discipline (#1014) — Muster, Dedupe und Abgrenzung | APPROVED (Nutzergo 22.11 — Konzept auf Basis des freigegebenen Phasenplans `2026-11-11-phase-h-context-eval.md` (Task 0… | 2026-11-11 |
| [concepts/a2a-handoff-protocol.md](concepts/a2a-handoff-protocol.md) | A2A-Handoff-Protokoll — Implementationsnahe Konzeptschärfung | Konzept v2.1 — Implementation-nah, entschlackt | — |
| [concepts/agent-meta-version-badge.md](concepts/agent-meta-version-badge.md) | Konzept — agent-meta Version-Badge | Draft (entschieden: Q1 Offer statt Force, Q2 tag-spezifische… | — |
| [concepts/architecture_law.md](concepts/architecture_law.md) | Overall Architectural Systems Engineering Breakdown Rules | — | — |
| [concepts/branch-guard-known-limits.md](concepts/branch-guard-known-limits.md) | Branch-Guard: Guard-Terminologie und bekannte Grenzen | — | — |
| [concepts/context-compaction-v2.md](concepts/context-compaction-v2.md) | Konzept: Modulare Context-Templates (Erweitert) | — | — |
| [concepts/integrations-framework.md](concepts/integrations-framework.md) | Generalisiertes Integrations-Framework für agent-meta — paket-verwaltete MCP-Tools (Referenz-Implementierung: semble v0.3.4) | — | — |
| [concepts/knowledge-engine-concept.md](concepts/knowledge-engine-concept.md) | Knowledge Engine für agent-meta — Konzept v4 (Final Deep-Dive) | Implementiert (Phase A-C abgeschlossen, main gemerged). Zwei… | — |
| [concepts/repo-containment-prison-mode.md](concepts/repo-containment-prison-mode.md) | Konzept — Repo-Containment („Gefängnis-Modus") & '.tmp'-Scratch-Sink | Accepted (Implementierung freigegeben; Umsetzung in diesem L… | — |
| [concepts/runtime-gate-tiers.md](concepts/runtime-gate-tiers.md) | Konzept — Runtime-Gate-Tiers des CRITICAL GATE | Accepted (Phase 0 abgenommen; Phase 1 Plugin-Tier v2 seit P6 grün `MODE=enforce`/`STRICT=true`; v1 `permission`) | — |
| [concepts/subagent-permissions-git-admin-ui.md](concepts/subagent-permissions-git-admin-ui.md) | Technische Spezifikation — Subagent-Permission-Policy & Admin-UI-Sektion „Git" | Draft v2 (Review-CHANGES_REQUESTED B1/B2/M1-M5/m1-m8/n1-n3 e… | — |
| [concepts/viz-logging-mcp.md](concepts/viz-logging-mcp.md) | Konzept: Visualisierung & Logging Simplifizierung (MCP / CLI Fallback) | — | — |

### concepts/active

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [concepts/active/circuit-breaker-dod-gate-judge-pattern.md](concepts/active/circuit-breaker-dod-gate-judge-pattern.md) | Circuit-Breaker, DoD-as-Gate, and Judge/Validator Pattern | Concept (planned) | 2026-07-12 |
| [concepts/active/main-chat-orchestrator-mode.md](concepts/active/main-chat-orchestrator-mode.md) | Konzept: Main-Chat-Orchestrator-Modus | Umgesetzt — aktiv | — |
| [concepts/active/orchestrator-topology.md](concepts/active/orchestrator-topology.md) | Orchestrator-Topologie ('primary \| subagent \| hybrid') | Aktiv (v1, P0–P4) — implementiert am 2026-11-04; P3 (Multi-I… | — |
| [concepts/active/singleton-orchestrator-architecture.md](concepts/active/singleton-orchestrator-architecture.md) | Architektur: Provider-agnostische Subagent-Spawn-Restriction (Singleton-Orchestrator) | Aktiv — Body-Constraint Phase implementiert (2026-06-30) | — |

### concepts/archive

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [concepts/archive/2026-05-se-agent-concept.md](concepts/archive/2026-05-se-agent-concept.md) | Konzept: Systems Engineering Agenten-Kaskade | Konzept-Phase \| Branch: 'feat/se-agent-concept' | 2026-05-20 |
| [concepts/archive/2026-05-orchestrator-first-architecture.md](concepts/archive/2026-05-orchestrator-first-architecture.md) | Konzept: Orchestrator-First Architecture — Provider-agnostische Delegations-Pyramide | Konzept-Phase \| Branch: 'feat/orchestrator-first-architectu… | 2026-05-21 |
| [concepts/archive/2026-06-a2a-best-practice-analysis.md](concepts/archive/2026-06-a2a-best-practice-analysis.md) | A2A Best Practice Analysis | Konzept-Ergänzung | 2026-06-07 |
| [concepts/archive/2026-05-agent-visualization-dashboard-v1.md](concepts/archive/2026-05-agent-visualization-dashboard-v1.md) | Konzept: Agent-Visualisierungs-Dashboard (AVD) | Konzept-Entwurf \| Branch: 'feat/agent-visualization-dashboa… | — |
| [concepts/archive/2026-05-agent-visualization-v2.md](concepts/archive/2026-05-agent-visualization-v2.md) | Konzept: Agent-Visualisierung Dashboard v2 | Feature-Spezifikation \| Branch: 'feat/agent-visualization-d… | — |
| [concepts/archive/2026-06-prompt-modernization-draft-v2.md](concepts/archive/2026-06-prompt-modernization-draft-v2.md) | Konzept: Prompt-Modernisierung durch Two-Mode-Prompt-Architektur | Konzept-Entwurf v2.1 — überarbeitet nach Machbarkeits-Analys… | — |
| [concepts/archive/2026-06-prompt-modernization-phase1.md](concepts/archive/2026-06-prompt-modernization-phase1.md) | Prompt-Modernisierung — Konzept (Aktiv) | Aktiv — Phase 1 implementiert | — |
| [concepts/archive/2026-06-se-agent-implementation-plan.md](concepts/archive/2026-06-se-agent-implementation-plan.md) | Implementierungsplan: Systems Engineering Agenten-Kaskade (Generic Edition) | Entwurf | — |
| [concepts/archive/2026-06-se-cascade-optimization-339.md](concepts/archive/2026-06-se-cascade-optimization-339.md) | Konzept: SE-Kaskaden-Standardisierung — Issue #339 | Konzept-Entwurf v1.2 \| Datum: 2026-06-28 | — |
| [concepts/archive/2026-06-se-pipeline-extension.md](concepts/archive/2026-06-se-pipeline-extension.md) | Konzept: SE-Pipeline-Erweiterung — Teilresultat-Protokoll & Rollentrennung | Konzept-Phase \| Datum: 2026-06-21 | — |
| [concepts/archive/2026-06-se-principles-evaluation.md](concepts/archive/2026-06-se-principles-evaluation.md) | Evaluierung der generischen Systems-Engineering-Prinzipien | — | — |
| [concepts/archive/2026-06-se-und-prompt-modernisierung.md](concepts/archive/2026-06-se-und-prompt-modernisierung.md) | Konzept: SE-Kaskaden-Standardisierung & Prompt-Modernisierung | Konzept-Entwurf v1.0 — zusammengeführt aus se-cascade-optimi… | — |
| [concepts/archive/2026-08-a2a-best-practice-analysis.md](concepts/archive/2026-08-a2a-best-practice-analysis.md) | A2A Best-Practice-Analyse — Update 2026-08-07 | — | — |
| [concepts/archive/README.md](concepts/archive/README.md) | Archiv | — | — |

### concepts/archive/1-generic-modern

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [concepts/archive/1-generic-modern/developer.md](concepts/archive/1-generic-modern/developer.md) | Developer — {{PROJECT_NAME}} (Modern Mode) | — | — |

### concepts/planned

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [concepts/planned/admin-ui-architecture.md](concepts/planned/admin-ui-architecture.md) | Architektur: agent-meta Admin-UI — Technische Spezifikation | Architektur-Entwurf v1.0 \| 2026-06-14 | — |
| [concepts/planned/admin-ui-concept.md](concepts/planned/admin-ui-concept.md) | Konzept: agent-meta Admin-UI — Config Surface & Workflow Editor | Konzept-Entwurf v1.0 \| 2026-06-14 | — |
| [concepts/planned/dynamic-model-presets.md](concepts/planned/dynamic-model-presets.md) | Konzept: Dynamische Modellerfassung & Tier-Presets | Umgesetzt | — |
| [concepts/planned/orchestrator-routing-test-suite.md](concepts/planned/orchestrator-routing-test-suite.md) | Konzept: Multi-Provider-Test-Suite für Orchestrator-Intent-Routing | Konzept-Entwurf v1.1 \| 2026-08-15 | — |
| [concepts/planned/review-agent-fleet.md](concepts/planned/review-agent-fleet.md) | Concept: Review-Agent Fleet (Frontend / Backend / Database / UI / Security) | PLANNED · Source: content audit (#528) + web research (2026-… | — |
| [concepts/planned/ui-expert-agents.md](concepts/planned/ui-expert-agents.md) | Konzept: UI-Experten-Rollen (Design-System & Frontend-Komponenten) | Konzept-Entwurf v1.2 (Owner-Override, siehe Abschnitt 10) \|… | — |

## reports (2)

| Datei | Titel | Status | Datum |
|---|---|---|---|
| [reports/2026-11-21-intent-routing-eval-baseline.md](reports/2026-11-21-intent-routing-eval-baseline.md) | Intent-Routing Eval — Baseline (separate artefact, P27 / Task 16) | DRAFT — NOT RUN | 2026-11-21 |
| [reports/fleet-oidc-acceptance.md](reports/fleet-oidc-acceptance.md) | Fleet-Server OIDC — Abnahmebericht (task-14) | unvollständig (Keycloak bestanden, Zitadel offen) | 2026-12-24 |

## Weitere Verzeichnisse

| Verzeichnis | Anzahl .md | Hinweis |
|---|---|---|
| [architecture/](architecture/) | 10 | Architektur-Dokumente |
| [conclusions/](conclusions/) | 9 | Abschlussberichte |
| [howto/](howto/) | 9 | Anleitungen |
| [issues/](issues/) | 5 | Issue-Notizen |
| [providers/](providers/) | 6 | Provider-Dokumentation |
| [se-cascade/](se-cascade/) | 9 | SE-Kaskaden-Artefakte |
| [spikes/](spikes/) | 5 | Spike-Ergebnisse |
| [superpowers/](superpowers/) | 42 | Massen-/generierte Artefakte; nur nach Anzahl gelistet, nicht einzeln indexiert |
| [testing/](testing/) | 1 | Testdokumentation |
| [ui/](ui/) | 1 | UI-Dateien (HTML/PNG, siehe Hinweis oben) plus Markdown |
