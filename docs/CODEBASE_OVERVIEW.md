# CODEBASE_OVERVIEW — agent-meta

> Letzte Aktualisierung: 2026-12-29 (Stand main @ 0cd0bc17: Delta seit 2026-11-29 — Beta.18–21 mit Fleet-Server (F1/F2), Model-Library/Model-Routing inkl. `local-delegation`/`spawn-limits`, Commands-System, Admin-Setup-Modus, Hermes als zehnter Provider, Plugin-Lifecycle-Schema, Doctor/Health, Repo-Containment-/Hook-Modul-Extraktion und YAML-Cache; vollständiges `scripts/`- und `scripts/lib/`-Inventar in Abschnitt 18; Historie: 2026-11-29 (feat/1188-p5-checks: Issue-Label-Taxonomie (#1188) — neue Modulabschnitte `scripts/lib/issue_conventions.py`, `scripts/lib/issue_adapters.py` und `scripts/lib/consistency/issue_labels.py` sowie der CLI-Pfad `sync.py --labels [--apply|--check|--explain]` dokumentiert; zuvor 2026-09-11 (docs/audit-batch-730-743-update: Audit-Batch #712/#730–#743 — Provider-Agnostik mit `commands`-Capability (22 `if provider ==`-Zweige entfernt, AST-verifiziert 0), read-only `--audit-config`, Drift-Backup via `generated_file_drift.py::backup_drifted_files()`, `.gitattributes`-LF-Regel; zuvor feat/issue-674-roadmap: Phase 4b Runtime-Backends — Orchestration-Contract-Modul `scripts/lib/orchestration.py` (#265), statische File-Affinity-Analyse `scripts/lib/file_affinity.py` (#266), Capability-Keys `fanout_mechanism`/`barrier_collect` + Post-sync-Drift-Check `fanout_contracts.py`, Checkpoint-Roh-Output-Archiv (#267), Intent-Routing-Tooldefinition `{{INTENT_ROUTING_TOOLS}}` (#264), neue Rolle `test-executor` (#517), `<output-guard>` in 48 bash-fähigen Templates (#506); zuvor feat/issue-558-pre-release-gates: Mechanized Pre-Release Gates — Plugin-Architektur für Pre-Release-Checks mit 3 eingebauten Gates (artifact-freshness, docker-image-scan, action-pin-validation), konfigurierbar via release-gates: in project.yaml und dod-presets, sync.py wiring via hooks.py::sync_release_gates() + dod.py::resolve_release_gates(), release.md v1.6.0 Integration; zuvor feat/hacs-platform-preset: HACS Platform Preset — 5 hacs-* Agent-Overrides, integration-development Skill via channel:skill, hacs.defaults.yaml mit Pflicht-Overrides; zuvor fix/admin-ui-model-loading: Admin-UI Model-Loading-Resilienz))

---

## Inhaltsverzeichnis

1. [SE-Agenten-Kaskade](#1-se-agenten-kaskade)
2. [Provider-Expert-Agenten](#2-provider-expert-agenten)
3. [Agent-Templates (1-generic)](#3-agent-templates-1-generic)
4. [Konfiguration](#4-konfiguration)
5. [Schemas](#5-schemas)
6. [Templates](#6-templates)
7. [Howto-Dokumentation](#7-howto-dokumentation)
8. [Model Discovery & Curation (REQ-MOD-01)](#8-model-discovery--curation-req-mod-01)
9. [Scripts](#9-scripts)
10. [Release Gates — Mechanized Pre-Release Checks (Issue #558)](#10-release-gates--mechanized-pre-release-checks-issue-558)
11. [Provider Abstraction Layer (PAL)](#11-provider-abstraction-layer-pal)
12. [A2A-Handoff-Protokoll](#12-a2a-handoff-protokoll)
13. [Singleton-Orchestrator-Guard](#13-singleton-orchestrator-guard)
14. [Knowledge Engine](#14-knowledge-engine)
15. [Review-Agent-Fleet](#15-review-agent-fleet)
16. [HACS Platform Preset](#16-hacs-platform-preset)
17. [Phase-4b Orchestration-Backends (Issues #264-#267, #506, #517)](#17-phase-4b-orchestration-backends-issues-264-267-506-517)
18. [Codebase-Stand 2026-12-29 — Scripts-, Modul- und Bestandsinventar](#18-codebase-stand-2026-12-29--scripts--modul--und-bestandsinventar)

---

## 1. SE-Agenten-Kaskade

Die SE-Agenten-Kaskade ist ein fraktales, rekursives Systems-Engineering-System mit 6 spezialisierten Agenten, die zusammen eine 6-stufige Black-Box → White-Box-Zerlegung koordinieren.

### 1.1 `agents/1-generic/se-orchestrator.md` (deprecated)

**Version:** 1.1.0
**Beschreibung:** Koordiniert den gesamten 6-stufigen rekursiven Systems-Engineering-Herunterbruch als Fraktal-Zellmaschine.

**Exportierte API (Frontmatter):**
```yaml
name: se-orchestrator
version: 1.1.0
description: "Coordinates the 6-level recursive breakdown."
tools: [read_file, write_file, edit_file, glob, grep]
```

**Interne Funktionen / Zuständigkeiten:**

| Funktion | Signatur | Zweck |
|----------|----------|-------|
| `Initialization` | `(stakeholder_feature) → se-requirements` | Startet die Kaskade mit Stakeholder-Input |
| `L1_Phase` | `(requirements) → se-architect → se-critic` | L1 Blackbox → Whitebox Definition + Verifikation |
| `L2_Phase` | `(l1_whitebox) → se-architect → se-critic → se-interface-mgr` | L2 Zerlegung + Interface-Sicherung |
| `L3_Phase` | `(l2_whitebox) → se-architect → se-critic → se-termination` | L3 Komponentendefinition + finaler Check + Abschluss |
| `Cell_Spawn` | `(component, propagation_map) → new_cell(n+1)` | Spawn einer neuen Zelle für `decision: continue` Komponenten |
| `Parallel_Execution` | `(cells[], max_parallel_cells) → results[]` | Parallele Ausführung unabhängiger Zellen |

**Output-Struktur:**
```json
{
  "orchestration_id": "ORCH-001",
  "level": 1,
  "status": "completed",
  "cells_spawned": [...],
  "leaf_components": [...],
  "propagation_map_ref": "IFM-001",
  "next_actions": ["await_cell_completion", "handover_to_disciplines"]
}
```

**Kritische Regeln:**
- **No Contamination:** Zelle n+1 darf nie auf Daten fremder Zellen zugreifen
- **Deterministic Depth:** `max_depth` wird strikt eingehalten
- **Idempotence:** Gleicher Input + gleiche Konfiguration = identische Zellsequenz
- **Context Window Rule:** Zelle n+1 erhält nur Parent Black-Box (~500 Tokens) + relevante Interfaces (~300 Tokens)

**Flows:**

```
Stakeholder Input → se-requirements → L1 Black-Box REQ
                                      ↓
                              se-architect (White-Box)
                                      ↓
                              se-critic (Quality Gate)
                                      ↓
                          se-interface-mgr (Verträge)
                                      ↓
                          se-termination (Leaf/Continue?)
                           ↙              ↘
                      Leaf Node        Neue Zelle (n+1)
```

---

### 1.2 `agents/1-generic/se-requirements.md`

**Version:** 1.1.0
**Beschreibung:** Nimmt Stakeholder-Bedürfnisse auf und erstellt formale L1-Blackbox-Anforderungen nach ISO/IEC 15288.

**Exportierte API (Frontmatter):**
```yaml
name: se-requirements
version: 1.1.0
description: "Elicits stakeholder needs and uses a 6-level template for requirements engineering."
tools: [read_file, write_file, run_command, ask_question]
```

**Interne Funktionen / Zuständigkeiten:**

| Funktion | Signatur | Zweck |
|----------|----------|-------|
| `Elicit_Requirements` | `(unstructured_input) → structured_dialog` | Dialog mit User zur Klärung von Unklarheiten |
| `Formulate_BB_Requirement` | `(need) → "The system shall X under Y with Z"` | Messbare Black-Box-Anforderung formulieren |
| `Assign_REQ_ID` | `(requirement) → REQ-NNN` | Eindeutige ID vergeben (REQ-001, REQ-042, ...) |
| `Assign_Domain` | `(requirement) → {system\|software\|hardware\|mechanics}` | Domänen-Tag aus kontrolliertem Vokabular |
| `Capture_External_Interfaces` | `(requirement) → [{direction, type, description}]` | Externe Schnittstellen erfassen |
| `Prioritize` | `(requirements[]) → ordered[mandatory, desired, optional]` | Priorisierung und Konfliktlösung |

**Output-JSON-Schema:**
```json
{
  "requirements": [{
    "req_id": "REQ-001",
    "statement": "The system shall heat 500ml of water to 90°C within 120 seconds.",
    "domain": "system",
    "priority": "mandatory",
    "rationale": "Stakeholder Need: Hot water preparation",
    "external_interfaces": [
      {"direction": "input", "type": "physical", "description": "230V AC power supply"}
    ]
  }]
}
```

**6-Level-Hierarchie:**
1. Stakeholder Requirement (REQ-L1-SH)
2. L1 System Blackbox
3. L1 System Whitebox
4. L2 System Blackbox
5. L2 System Whitebox
6. L3 Component Requirement

---

### 1.3 `agents/1-generic/se-architect.md`

**Version:** 1.1.0
**Beschreibung:** Zerlegt Black-Box-Anforderungen in White-Box-Architektur nach INCOSE-Methodik (funktionale Dekomposition).

**Exportierte API (Frontmatter):**
```yaml
name: se-architect
version: 1.1.0
description: "Designs system architecture using generic laws, CQRS routing, and defines L1/L2 whiteboxes."
tools: [read_file, write_file, run_command]
```

**Interne Funktionen / Zuständigkeiten:**

| Funktion | Signatur | Zweck |
|----------|----------|-------|
| `Analyze` | `(parent_requirement) → {functional, non-functional, constraints}` | Anforderung analysieren |
| `Define_SubComponents` | `(blackbox) → sub_components[]` | Minimale Sub-Komponenten definieren |
| `Assign_Domain` | `(sub_component) → {software\|hardware\|mechanics\|system}` | Domäne zuweisen |
| `Define_Internal_Interfaces` | `(sub_components[]) → internal_interfaces[]` | Interne Schnittstellen zwischen Komponenten |
| `Map_External_Interfaces` | `(external_ifaces, sub_components) → mapping` | Externe Interfaces Sub-Komponenten zuordnen |
| `Derive_BB_Requirement` | `(sub_component) → black_box_requirement` | Neue Black-Box-REQ für nächste Ebene ableiten |
| `Rationale` | `(decisions) → {chosen, rejected_alternative, reason}` | Architekturentscheidung begründen |

**Kontext-Grenze (Strict):**
- `parent_requirement`: Einzelne Black-Box-REQ (nicht der gesamte Baum)
- `external_interfaces`: Vom Parent-Level diktiert
- `system_domain`: `{system, software, hardware, mechanics}`
- `neighbor_contracts`: Interface-Verträge vom Interface Manager
- **MAX ~2k Tokens** — kein Zugriff auf höhere Level

**Output-JSON-Schema:**
```json
{
  "parent_req_id": "REQ-001",
  "sub_components": [{
    "id": "COMP-001-01",
    "name": "Heating Element Controller",
    "domain": "hardware",
    "black_box_requirement": "...",
    "assigned_external_interfaces": ["230V AC power supply"]
  }],
  "internal_interfaces": [{
    "source_id": "COMP-001-02",
    "target_id": "COMP-001-01",
    "interface_type": "analog_signal",
    "data_payload": "PWM control signal 0-100%, 5V logic level"
  }],
  "architectural_rationale": "...",
  "decomposition_completeness": "..."
}
```

**Architektur-Gesetze:**
- Problem Space von Solution Space trennen
- Orthogonalität (keine überlappenden Verantwortlichkeiten)
- Strenge Traceability (jede Sub-Komponente → Parent-REQ)
- Lose Kopplung, hohe Kohäsion
- Minimalität: Komponente nur wenn nötig

**Post-Decomposition-Handoff:**
Architect → Critic (Quality Gate) → bei `approved` → Interface Manager + Termination

---

### 1.4 `agents/1-generic/se-critic.md`

**Version:** 1.1.0
**Beschreibung:** Universeller Auditor und Quality Gate der System-Dekomposition (AutoGen Reflection Pattern).

**Exportierte API (Frontmatter):**
```yaml
name: se-critic
version: 1.1.0
description: "Audits architecture against generic laws (orthogonality, testability, traceability)."
tools: [read_file, write_file, run_command]
```

**Interne Funktionen / Zuständigkeiten:**

| Funktion | Signatur | Zweck |
|----------|----------|-------|
| `Check_Completeness` | `(architect_output) → {passed: bool, issues: []}` | Vollständigkeitsprüfung |
| `Check_Consistency` | `(architect_output) → {passed: bool, issues: []}` | Konsistenzprüfung |
| `Check_Verifiability` | `(architect_output) → {passed: bool, issues: []}` | Testbarkeitsprüfung |
| `Check_Traceability` | `(architect_output) → {passed: bool, issues: []}` | Traceability-Prüfung |
| `Render_Verdict` | `(checks[]) → {approved\|rejected\|blocked}` | Bindinges Urteil fällen |
| `Correction_Loop` | `(rejected, hints) → architect_retry` | Korrekturschleife (max. 3 Iterationen) |

**Prüfkriterien im Detail:**

| Check | Was wird geprüft |
|-------|-----------------|
| **Completeness** | Sub-Komponenten decken Parent-REQ vollständig ab? Alle externen Interfaces zugeordnet? Minimal? |
| **Consistency** | Keine Widersprüche zwischen Komponenten? Interface-Typen kompatibel mit Payloads? Domänen sinnvoll? |
| **Verifiability** | Jede abgeleitete BB-REQ messbar? Akzeptanzkriterien vorhanden? Binär verifizierbar? |
| **Traceability** | Gültige IDs? `source_id`/`target_id` existieren? Rationale referenziert Parent? |

**Entscheidungslogik:**
- `approved` → Weiter an Interface Manager + Termination
- `rejected` → Zurück an Architect mit `correction_hints` (max. 3 Iterationen)
- `blocked` → Eskalation an Parent-Zelle (fundamentale Fehler)

**Output-JSON-Schema:**
```json
{
  "status": "approved",
  "checks": {
    "completeness": {"passed": true, "issues": []},
    "consistency": {"passed": true, "issues": []},
    "verifiability": {"passed": true, "issues": []},
    "traceability": {"passed": true, "issues": []}
  },
  "correction_hints": [],
  "iteration": 1,
  "max_iterations": 3
}
```

---

### 1.5 `agents/1-generic/se-interface-mgr.md`

**Version:** 1.1.0
**Beschreibung:** Zentrales Management und Validierung aller Interface-Verträge zwischen Systemelementen über Level und parallele Zweige hinweg.

**Exportierte API (Frontmatter):**
```yaml
name: se-interface-mgr
version: 1.1.0
description: "Manages generic signal flow and deterministic synchronization across systems."
tools: [read_file, write_file, edit_file, glob, grep]
```

**Interne Funktionen / Zuständigkeiten:**

| Funktion | Signatur | Zweck |
|----------|----------|-------|
| `Register_Interface` | `(interface) → registry_entry` | Interface in zentrale Registry aufnehmen |
| `Validate_Contracts` | `(new_interface, existing_registry) → {valid, conflicts}` | Gegen bestehende Verträge prüfen |
| `Generate_Propagation_Map` | `(internal_interfaces, external_interfaces) → propagation_map` | Propagations-Map erzeugen |
| `Generate_Interface_Spec` | `(component_id, propagation_map) → iface_spec` | Interface-Spec pro Sub-Komponente |

**Propagations-Map (Zentraler Mechanismus):**
```json
{
  "propagation_map": {
    "COMP-001-01": {
      "inherited_external": ["230V AC power supply"],
      "new_internal_incoming": [],
      "new_internal_outgoing": ["IF-001-01"]
    }
  }
}
```

**Regeln:**
- **Orthogonality:** Kein Zugriff ohne expliziten Contract
- **Traceability:** Jedes Interface → L1/L2 Architekturelement
- **Deterministic Synchronization (Rule 11):** Asynchrone Berechnung, kontrollierte synchrone Anwendung

**Workflow:**
1. `internal_interfaces` vom Architect + `external_interfaces` vom Parent empfangen
2. Jedes Interface registrieren, IDs validieren, Typen klassifizieren
3. Gegen bestehende Contracts aus parallelen Zweigen validieren
4. Propagations-Bedarf identifizieren, Propagations-Map generieren
5. Interface-Spec pro Sub-Komponente für nächste Ebene erzeugen

---

### 1.6 `agents/1-generic/se-termination.md`

**Version:** 1.1.0
**Beschreibung:** Deterministische Entscheidung pro Sub-Komponente: Leaf Node (fertig) oder neue Zelle (weiter zerlegen).

**Exportierte API (Frontmatter):**
```yaml
name: se-termination
version: 1.1.0
description: "Deterministic termination at L3 (Component Requirement)."
tools: [read_file, write_file, edit_file, glob, grep]
```

**Interne Funktionen / Zuständigkeiten:**

| Funktion | Signatur | Zweck |
|----------|----------|-------|
| `Leaf_Decision` | `(component) → {decision: "leaf", rationale}` | Leaf-Kriterien prüfen |
| `Continue_Decision` | `(component) → {decision: "continue", rationale}` | Continue-Kriterien prüfen |
| `Apply_Protection_Rules` | `(component, depth, cell_count) → forced_leaf?` | Schutzregeln anwenden |
| `Generate_Summary` | `(decisions[]) → {total, leaf_nodes, continue_nodes, current_depth, max_depth}` | Terminierungs-Zusammenfassung |

**Leaf-Kriterien (mindestens eines muss gelten):**
- **Atomic Code Unit:** Als einzelne Funktion/Klasse/Modul implementierbar
- **COTS:** Commercial Off-The-Shelf, kaufbar
- **Exhausted Domain:** Keine sinnvolle weitere Zerlegung möglich
- **Explicit Boundary:** Anforderung definiert Zukaufteil

**Continue-Kriterien:**
- Multiple unterscheidbare Sub-Tasks (>1 Verantwortung)
- Komponente spannt mehrere Domänen auf
- Komponente zu komplex für atomare Implementierung

**Schutzregeln:**
- `max_depth`: Leaf wenn current_depth >= Limit
- `max_total_cells`: Leaf wenn Gesamtzellen >= Limit
- **Circular Reference:** Leaf wenn Parent-ID-Kette Zyklus enthält

**Harte Regel:** Kein L4 oder L5 — SE endet bei L3.

**Output-JSON-Schema:**
```json
{
  "termination_decisions": [
    {"component_id": "COMP-001-01", "decision": "continue", "rationale": "..."},
    {"component_id": "COMP-001-02", "decision": "leaf", "rationale": "..."}
  ],
  "termination_summary": {
    "total": 3,
    "leaf_nodes": 2,
    "continue_nodes": 1,
    "current_depth": 1,
    "max_depth": 5
  }
}
```

---

## 2. Provider-Expert-Agenten

Die Provider-Expert-Agenten wurden in v0.55.0 eingeführt und bieten Provider-spezifische Konfigurationsberatung, Best Practices und Troubleshooting. Sie basieren auf dem generischen Template `agents/1-generic/provider-expert.md` (v1.0.0) mit `based-on` Composition Pattern.

### 2.1 Generische Basis: `agents/1-generic/provider-expert.md`

**Version:** 1.0.0
**Beschreibung:** Provider-agnostische Basis für alle Expert-Agenten.

**Plattform-Instanziierungen (2-platform/):**

| Agent | Plattform-Datei | Provider |
|-------|----------------|----------|
| `claude-expert` | `agents/2-platform/agent-meta-claude-expert.md` | Claude Code (VS Code) |
| `gemini-expert` | `agents/2-platform/agent-meta-gemini-expert.md` | Gemini (VS Code/Antigravity) |
| `opencode-expert` | `agents/2-platform/agent-meta-opencode-expert.md` | Opencode |
| `continue-expert` | `agents/2-platform/agent-meta-continue-expert.md` | Continue |
| `copilot-expert` | `agents/2-platform/agent-meta-copilot-expert.md` | GitHub Copilot |

**Zuständigkeiten:**
- Provider-spezifische Konfigurationsvalidierung (`.claude/`, `.gemini/`, `.opencode/`, `.continue/`, `.github/copilot/`)
- MCP-Server-Integration pro Provider
- Best Practices für Agent-Template-Erstellung
- Troubleshooting bei Provider-spezifischen Fehlern
- Orchestrator Routing: User-Anfragen zu Provider-Konfiguration werden an den passenden Expert-Agent delegiert

---

## 2.5 4-Tier-Developer-System (v0.74.0 — erweitert um ultra-Tier)

Das System wurde vollständig in Orchestrator und Templates integriert. Vier spezialisierte Developer-Agenten mit Eskalations- und De-Eskalations-Protokoll:

### Tier-Übersicht

| Tier | Agent | Modell | Einsatz | Signale | Eskaliert zu |
|------|-------|--------|--------|---------|--------------|
| `fast` | `junior-developer` | Günstiger/Fast | Trivialer Fix ≤2 Dateien, offensichtliche Lösung | Typo, Off-by-one, Config-Wert, Logging, Boilerplate-nach-Vorlage | `developer` ODER `senior-developer` |
| `balanced` | `developer` | Balanced | Standard-Implementierung, klarer Scope | Feature mit Pattern, normaler Bugfix, ≤3 Dateien | `senior-developer` (bei Scope-Überschreitung) |
| `max` | `senior-developer` | Powerful/Max | Architektur-Impact, Risiko, unklare Ursache | API/Schema-Änderung, Cross-Cutting-Refactoring, Race Condition, Security, Performance | `principal-developer` (via dev-review-loop `on_blocked`) |
| `ultra` | `principal-developer` | Ultra (stärkstes Realmodell) | Last-Resort nach wiederholtem senior-developer-Versagen. Root-Cause-Diagnose vor Implementierung mandatiert. `orchestrator_only: true` | Nur über `on_blocked: escalate_to_principal-developer` im dev-review-loop | — (end-of-line) |

### Eskalations-Protokoll

Wenn Developer mit `ESCALATE`-Card antwortet (`reason`, `recommended_tier`, `findings`, `partial_work`):

1. KEINE Rückfrage an User → sofort an `recommended_tier` neu dispatchen
2. `findings` in `payload.ctx` des neuen Handoffs übernehmen (Context-Overhead sparen)
3. `trace_parent` auf ursprüngliche `handoff_id` setzen
4. **Maximal 1 Eskalation pro Task** — eskaliert auch Stufe 2, geht zum User

### De-Eskalation

Falls `senior-developer` ein Ergebnis mit `de_escalation_hint: <tier>` liefert, merkt Orchestrator sich das Muster für künftiges Routing ähnlicher Tasks.

### Routing-Entscheidung im Orchestrator

Intent-Routing-Tabelle mit {{#if DEVELOPER_TIERS_ENABLED}}-Blöcken:
- Trivialer Fix → `junior-developer` (fast)
- Komplexe Implementierung/Architektur-Impact/schwieriger Bug → `senior-developer` (max)
- Standard → `developer` (balanced, default)

**Entscheidungsregeln:**
- Im Zweifel zwischen zwei Stufen → höhere wählen (Fehlrouting nach unten kostet Eskalations-Runde)
- Batch gleichartiger Trivial-Tasks → FANOUT auf `junior-developer`

---

## 3. Agent-Templates (1-generic)

### Nicht-SE Agenten (Bestand)

| Datei | Version | Tools | Kurzbeschreibung |
|-------|---------|-------|-----------------|
| `orchestrator.md` | 7.13.0 | read, write, edit, glob, grep | Einstiegspunkt für alle Entwicklungsaufgaben; Pre-Delegation Gate, BARRIER Protocol, Error-Recovery Matrix, In-Context Tracker, Delegation-Syntax mit Laufzeit-Platzhaltern; Phase-4b-Backends: §3 `route_intent`-Tooldefinition (`{{INTENT_ROUTING_TOOLS}}`), §6 capability-gated Dispatch + Sync-Call-Contract, §7 BARRIER-Protocol, §9 Summarization-as-a-Contract |
| `developer.md` | 2.0.1 | read, write, edit, glob, grep | Feature-Implementierung und Bugfixes |
| `junior-developer.md` | 1.0.0 | read, write, edit, glob, grep | Fast-Tier: triviale Fixes ≤2 Dateien, kein Design nötig |
| `senior-developer.md` | 1.0.0 | read, write, edit, glob, grep | Max-Tier: Architektur-Impact, komplexe/riskante Änderungen, schwierige Bugs |
| `principal-developer.md` | 1.0.0 | read, write, edit, glob, grep | Ultra-Tier: Last-Resort-Eskalation nach wiederholtem senior-developer-Versagen; Root-Cause-Diagnose mandatiert; `orchestrator_only: true` |
| `intern-developer.md` | 1.0.0 | read, glob, grep | Nano-Tier: Easter-Egg/Gag-Agent, read-only, nie für Produktionsarbeit geroutet |
| `tester.md` | — | read, write, run_command | TDD, Test-Suite, Testabdeckung |
| `test-executor.md` | 1.1.0 | read, bash | Execution-only: bestehende Test-Suiten ausführen (Pass/Fail-Counts, Exit-Codes, Stdout-Auszüge), Sync-Turn-Contract; kein Test-Design, kein Code (#517) |
| `validator.md` | 2.0.1 | read, run_command | Code gegen REQs prüfen, DoD-Check |
| `documenter.md` | — | read, write, edit, glob, grep | CODEBASE_OVERVIEW, ARCHITECTURE, README |
| `requirements.md` | — | read, write, run_command, ask_question | Anforderungen aufnehmen, REQ-IDs |
| `git.md` | 2.2.0 | run_command | Commits, Branches, Tags, Push/Pull |
| `release.md` | — | read, write, run_command | Versioning, Changelog, GitHub Release |
| `ideation.md` | — | read, write, ask_question | Neue Ideen explorieren |
| `feature.md` | 1.8.0 | read, write, edit, glob, grep | Feature-Lifecycle-Subagent; A2A-Envelope Integration, standardisiertes Context-Handoff |
| `agent-meta-manager.md` | 1.9.0 | read, write, edit, glob, grep | agent-meta verwalten |
| `agent-meta-scout.md` | — | read, write, glob, grep | Ökosystem scouten |
| `security-auditor.md` | — | read, run_command | Sicherheits-Audit |
| `database-engineer.md` | 1.0.0 | read, write, edit, glob, grep, bash | Powerful-Tier: DB-Schema, backwards-kompatible Migrationen, Query-Optimierung |
| `incident-responder.md` | 1.0.0 | read, glob, grep, bash | Powerful-Tier: Live-Incident-Koordination, RCA (5-Whys/Fishbone), Hotfix-Priorisierung |
| `dependency-auditor.md` | 1.0.0 | read, glob, grep, bash | Balanced-Tier: Supply-Chain-Hygiene, SBOM-Analyse, CVE-Checks, Lizenz-Compliance |
| `docker.md` | — | run_command | Docker-Stack verwalten |
| `meta-feedback.md` | 2.0.0 | read, write, run_command | Verbesserungsvorschläge als Issues |
| `feedback.md` | — | read, write, run_command | Projekt-Feedback als Issues |
| `log-analyzer.md` | — | read, write, run_command | Log-Analyse, Fehler-Clustering |
| `effort-estimator.md` | — | read, write, run_command | Aufwandsschätzung mit Komplexitäts-Scoring |
| `code-reviewer.md` | — | read, write, edit, glob, grep | Clean Code Gatekeeper, Blast-Radius-Analyse |
| `ui-ux-designer.md` | — | read, write, glob, grep | UI-Spezifikationen, Mockups, Design-Systeme |
| `api-specialist.md` | — | read, write, edit, glob, grep | OpenAPI/Contract-First API-Design |
| `devops-engineer.md` | — | read, write, run_command | CI/CD, IaC, Kubernetes, Infrastruktur |
| `performance-optimizer.md` | — | read, write, run_command | Big-O Bottleneck-Identifikation |
| `export-manager.md` | — | read, write, run_command | Target-agnostisches Output-Routing |
| `bug-feature-analyzer.md` | — | read, write, glob, grep | Issue-Triage, Bug/Feature-Klassifikation |
| `openscad-developer.md` | — | read, write, run_command | Parametrische 3D-Modelle in OpenSCAD |
| `provider-expert.md` | 1.0.0 | read, write, edit, glob, grep | Basis-Template für Provider-Experten |

---

## 4. Konfiguration

### `config/role-defaults.yaml`

**SE-Rollen (neu, Zeilen 142-176):**

| Rolle | Model | Memory | Workflow-Tier | Description |
|-------|-------|--------|---------------|-------------|
| `se-requirements` | balanced | project | optional | Stakeholder-Bedürfnisse → L1-Blackbox-REQ |
| `se-architect` | powerful | project | optional | Blackbox → Whitebox (CQRS, Orthogonalität) |
| `se-critic` | powerful | — | optional | Vollständigkeit, Konsistenz, Testbarkeit |
| `se-interface-mgr` | balanced | project | optional | Schnittstellenverträge domänenübergreifend |
| `se-termination` | fast | — | optional | L3-Component-Leaf-Node Entscheidung |

### `config/ai-providers.yaml` & Provider Tier Mapping

**Zweck:** Provider-Konfiguration mit Capabilities-Matrix, Settings-Templates und Model-IDs (früher feste Zuordnung, jetzt via Presets).

**Felder pro Provider (Stand v0.66.0):**

| Feld | Typ | Zweck |
|------|-----|-------|
| `agents_dir` | string | Output-Verzeichnis für generierte Agenten |
| `agent_ext` | string | Dateiendung (`.md`) |
| `context_file` | string | Context-Datei (z.B. `CLAUDE.md`) |
| `context_template` | string | Template für Context-Datei |
| `has_rules` / `has_hooks` / `has_commands` / `has_settings` | bool | Feature-Flags |
| `capabilities` | string[] | Capability-Matrix: `agents`, `rules`, `hooks`, `commands`, `settings`, `snippets`, `skills`, `artifacts`, `checkpoints`, `mcp`, `context-managed-block`, `context-embedded-rules` |
| `artifact_dir` | string | Artifact-Verzeichnis (z.B. `.claude/artifacts`) |
| `checkpoint_dir` | string | Checkpoint-Verzeichnis |
| `settings_file` | string | Provider-Settings-Datei (z.B. `.claude/settings.json`) |
| `settings_template` | string | Template für Settings-Datei (z.B. `templates/configs/CLAUDE.settings-template.json`) |
| `settings_local_file` | string | Lokale/persönliche Override-Datei (z.B. `.claude/settings.local.json`) |
| `settings_local_template` | string | Template für lokale Settings |
| `model-tiers` | dict | `nano/fast/balanced/powerful/max` → konkrete Modell-ID |
| `model-aliases` | dict | Kurznamen → Modell-ID |
| `gitignore_entries` | string[] | Einträge für agent-meta managed Block in `.gitignore` |
| `isolation-dirs` | string[] | Verzeichnisse die isoliert werden (Cross-Provider-Contamination-Schutz) |

**Neue Settings-Templates (v0.66.0):**
- `templates/configs/CLAUDE.settings-template.json` — committed settings skeleton
- `templates/configs/CLAUDE.settings-local-template.json` — local/personal overrides (gitignored)

### `config/tier-presets.yaml` (NEU, REQ-MOD-01)

**Zweck:** Globale Tier-Presets mit direktem Modell-Assignment statt indirektem Mapping.

**Format — altes Format (backward-compat):**
```yaml
cheap:
  nano: cheap-nano
  fast: cheap-fast
  mapping:  # fallback layer
    nano: nano-tier
    fast: fast-tier
```

**Format — neues Format (direkt, REQ-MOD-01):**
```yaml
cheap:
  tiers:
    nano: openai/gpt-4-mini
    fast: openrouter/mistral/mistral-7b
    balanced: anthropic/claude-3-haiku
    powerful: anthropic/claude-3.5-sonnet
    max: anthropic/claude-opus
```

**5 vordefinierte Presets:**
1. `cheap` — günstigste echte Modelle pro Tier
2. `normal` — balanced Preis/Performance
3. `advanced` — stärkere Modelle, höhere Kosten
4. `expensive` — max Kosten, max Performance
5. `expensive-as-hell` — Claude max + Opus wo verfügbar

**Preset-Auflösung (resolve_model):**
1. Schaue `project.yaml:tier-preset` (project-lokal, überschreibt global)
2. Lade Preset aus `tier-presets.yaml:tiers` oder fallback `mapping`
3. Wenn Preset hat `tiers.tier` → direkt Model-ID (Provider-Registry `model-tiers` gewinnt vor den globalen `tiers` eines Framework-Presets)
   - Explizit leeres `model-tiers: {}` (Continue, Copilot, Hermes): kein Fallback auf die globalen `tiers`, kein `model:`-Feld (#1703); `model-overrides`, `provider-tier-overrides` und projektlokale Presets gelten weiter
4. Sonst: versuche `mapping` oder fallback zu `role-defaults.yaml:tiers`
5. SE-Rollen upgrade: +1 Tier via SE-Prefix (balanced → powerful, etc.)

### Main-Chat-Erbfolge `model-inherit-main-chat` (zweiter Super-Override)

Zweiter Super-Override neben `model-override-all`: project.yaml Key `model-inherit-main-chat:` (Provider→bool). Resolve-Reihenfolge in `lib/roles.py::resolve_model()`: (1) `model-override-all[provider]`, (2) truthy `model-inherit-main-chat[provider]` → Return `""` ⇒ `inject_model_field()` lässt das `model:`-Feld weg ⇒ Agent erbt zur Laufzeit das Main-Chat-Modell. Pro Provider exklusiv zu `model-override-all` — Verstoß bricht den Sync hart ab (`_validate_model_inheritance()` in `lib/config.py`, stderr + Exit 1; `false` zählt als unset). Admin-UI: Toggle-Balken auf der Models-Page + `POST /api/model-inherit` (`_handle_post_model_inherit()` in admin-server.py, HTTP 409 bei Konflikt; Disable entfernt den Provider-Key, leerer Block wird komplett entfernt). Template-Doku: agent-meta-manager v1.13.0 §8b.2.

### `config/pricing-overlay.yaml` & `config/generated/model-registry.json`

**Pricing Overlay:** Manueller Überschreib-Mechanismus für Preise. API-Preise werden bevorzugt, außer Overlay definiert einen eigenen Preis (z.B. 0.00$ für Zen-Subscriptions). Preise können direkt in der Admin-UI editiert werden.

**Model Registry:** Cacht die dynamisch von OpenRouter/Zen/Go abgerufenen Modelle (406 Modelle). Produziert von `sync.py --update-models`.

### Backup-Konfiguration (Phase 6 — v0.68.0)

**Zweck:** Automatische Versionierung von Konfigurationsdateien vor Änderungen über die Admin-UI.

**Konfiguration in `.meta-config/project.yaml`:**
```yaml
backup:
  retention:
    max_backups: 10          # maximale Anzahl Backups speichern
    max_age_days: 30         # alte Backups nach N Tagen löschen
  enabled: true              # default: true
```

**Backup-Verzeichnis:** `.meta-config/backups/` 
- Archivformat: `config-YYYYMMDD-HHMMSS.tar.gz`
- Enthält: `.meta-config/project.yaml` + `config/role-defaults.yaml` (vom Sync)

**Endpunkte für Admin-UI:**
- `GET /api/backups` — Liste aller verfügbaren Backups
- `POST /api/backups/create` — Neues Backup erstellen
- `POST /api/backups/restore` — Aus Backup wiederherstellen
- `DELETE /api/backups/<archive>` — Backup löschen

---

## 5. Schemas

### 5.0 A2A-Handoff-Envelope — Das EINZIGE Austauschformat

**A2A-Envelopes sind das einzige Format für Agent-zu-Agent-Daten.** Natural-Language-Prompts zwischen Agenten werden vollständig durch strukturierte Envelopes ersetzt. Alle bisherigen Payload-Schemas (ideation-output, se-decomposition, se-orchestrator) werden unverändert als `payload` in den Envelope eingebettet.

Neue Payload-Schemas (TaskSpec + Extensions) verwenden **kurze Feldnamen** (2–3 Zeichen) mit ausführlichen `title`/`description` im Schema für Lesbarkeit — Token-Ersparnis: 20–50 Tokens pro Handoff.

**Schema-Strategie:** 1 Core (TaskSpec) + 4 Extensions (Ideation, Design, API, Review) + 1 SE (se-decomposition). Reduziert die Schema-Anzahl von 19 auf 6.

### 5.1 `schemas/a2a-handoff.schema.json` — Envelope

**Version:** Draft-07 JSON Schema
**Zweck:** Standardisierter Envelope für ALLE Agent-zu-Agent-Handoffs. Umhüllt jedes domain-spezifische Payload mit Metadaten für Validierung, Supersession-Tracking und Traceability.

**Top-Level Required Fields:**
| Feld | Typ | Beschreibung |
|------|-----|-------------|
| `protocol_version` | string (SemVer) | Version des A2A-Protokolls (default = aktuell, nur explizit bei Major-Change) |
| `handoff_id` | string (`HOFF-YYYYMMDD-NNN`) | Eindeutige Handoff-ID |
| `source_agent` | string | Rolle des sendenden Agenten |
| `target_agent` | string | Rolle des empfangenden Agenten |
| `payload` | object | Domain-spezifische Daten (validiert gegen `schema_ref`) |

**Optionale Felder:**
| Feld | Beschreibung |
|------|-------------|
| `schema_ref` | URI zum Payload-Schema (implizit aus Route ableitbar — optional für Token-Ersparnis) |
| `compact_mode` | boolean: `true` = kurze Payload-Feldnamen (default: `false`) |
| `supersession` | Versionsinfo: `version`, `supersedes`, `history[]`, `reason`, `timestamp` |
| `trace_parent` | handoff_id des übergeordneten Handoffs (Delegationsbaum-Tracing) |
| `trace_context` | Erweitertes Tracing: `trace_id`, `span_id`, `parent_span_id`, `viz_task_id` |
| `metadata` | Extensible Key-Value-Map für provider-spezifische Metadaten |

**Definitionen:**
- `handoffRoute` — Registrierte Route zwischen zwei Rollen: `source`, `target`, `contract`, `input_schema`
- `agentContract` — Deklaration was eine Rolle konsumiert/produziert
- `handoffRegistry` — Vollständige Registry aller Routen

### 5.2 `schemas/handoffs/task-spec.schema.json` (NEU — Universelles Kern-Payload)

**Zweck:** Universelles Payload-Schema für 60-80% aller Delegationen. Kurze Feldnamen (2-3 Zeichen) für Token-Effizienz.

**Feld-Mapping (kurz → lang):**
| Feld | Key | Typ | Beschreibung |
|------|-----|-----|-------------|
| Task | `t` | string (Pflicht) | Task-Beschreibung in Natural Language |
| Context | `ctx` | string | Zusätzlicher Kontext |
| Constraints | `con` | string[] | Harte Randbedingungen |
| References | `refs` | string[] | Referenzen auf Dateien/Schemas/Issues |
| Priority | `pri` | enum | `low`, `medium`, `high`, `critical` |
| Depends on | `dep` | HOFF[] | Abhängigkeiten von anderen Handoffs |

**Token-Ersparnis vs. lange Feldnamen:** ~40 Tokens pro Handoff (31% Reduktion).

### 5.3 Extensions (NEU — 4 Dateien unter `schemas/handoffs/ext/`)

Jede Extension erweitert TaskSpec um domain-spezifische Felder via JSON Schema `allOf`:

| Extension | Datei | Route | Zusätzliche Felder |
|-----------|-------|-------|-------------------|
| IdeationExtension | `ideation-extension.schema.json` | ideation → requirements | `ci` (core_idea), `g` (goal), `sv1` (scope_v1), `oq`, `ref` |
| DesignExtension | `design-extension.schema.json` | ui-ux-designer → developer | `ds` (design_spec: components, theme), `lo` (layouts), `wf` (wireframes) |
| APIExtension | `api-extension.schema.json` | api-specialist → developer | `ct` (contract: endpoints, schemas), `cf`, `vr`, `gw` |
| ReviewExtension | `review-extension.schema.json` | code-reviewer → developer | `rd` (review_data: verdict, findings[], blast_radius), `ri` |

### 5.4 `schemas/handoffs/ideation-output.schema.json` (Existierend)

**Zweck:** Strukturiertes Payload-Schema für den Handoff von `ideation` → `requirements`. **Bleibt unverändert** — wird als `payload` in A2A-Envelope eingebettet. **Hinweis:** Dieses Schema hat noch lange Feldnamen. Neue Instanzen sollen stattdessen TaskSpec + IdeationExtension mit `compact_mode: true` nutzen.

**Required Fields:** `core_idea`, `goal`, `preliminary_requirements[]`, `scope_v1{in_scope[], out_of_scope[]}`

### 5.5 `schemas/se-decomposition.schema.json` (Existierend)

**Version:** Draft-07 JSON Schema
**Zweck:** Strukturiertes Output-Schema für generische L1-L3 Layer, CQRS-Events und SE-Agent-Konzept rekursive Zell-Outputs. **Bleibt unverändert** — wird als `payload` in A2A-Envelope eingebettet. `compact_mode: false` (lange Feldnamen erhalten).

**Top-Level Required Fields:**
- `feature_id` (string) — Eindeutige Feature-ID
- `stakeholder_requirement` (string) — Formalisierte Stakeholder-Anforderung
- `l1_system` (object) — `{blackbox: string, whitebox: string[]}`
- `l2_subsystems` (array) — `[{subsystem_id, blackbox, whitebox}]`
- `l3_components` (array) — `[{component_id, description, refines}]`
- `cqrs_interfaces` (object) — `{commands[], events[], queries[]}`

### 5.6 `schemas/se-orchestrator.schema.json` (Existierend, deprecated)

**Zweck:** Orchestrierungs-Metadaten (deprecated � Funktionalit�t jetzt im Haupt-orchestrator SE-Mode). **Bleibt unverändert** — wird als `payload` in A2A-Envelope eingebettet.

---

## 6. Templates

### `templates/SE-STRATEGY.template.md`

**Version:** 1.0.0
**Zweck:** Durable Anchor für SE-Projekte — definiert System-Ziel, Constraints, Scope, Stakeholder, Annahmen, Risiken und SE-Kaskaden-Konfiguration.

**Platzhalter:**
| Platzhalter | Zweck |
|-------------|-------|
| `{{PROJECT_NAME}}` | Projektname im Header |
| `{{SYSTEM_GOAL}}` | Primäres Systemziel |
| `{{SUCCESS_CRITERION_N}}` | Erfolgskriterien (1-3) |
| `{{HARD_CONSTRAINT_N}}` / `{{IMPACT_N}}` | Harte Constraints |
| `{{SOFT_CONSTRAINT_N}}` / `{{PRIORITY_N}}` | Weiche Constraints |
| `{{STAKEHOLDER_N}}` / `{{INTEREST_N}}` / `{{INFLUENCE_N}}` | Stakeholder-Tabelle |
| `{{IN_SCOPE_N}}` / `{{OUT_OF_SCOPE_N}}` / `{{BOUNDARY_N}}` | Scope-Definition |
| `{{ASSUMPTION_N}}` / `{{RISK_IF_FALSE_N}}` | Annahmen mit Risiken |
| `{{RISK_N}}` / `{{PROB_N}}` / `{{IMPACT_RISK_N}}` / `{{MITIGATION_N}}` | Risikotabelle |
| `{{DATE}}` | Letztes Update-Datum |

**SE-Kaskaden-Konfiguration (YAML-Block):**
```yaml
se-cascade:
  max_depth: 5
  max_total_cells: 20
  max_critic_iterations: 3
  max_parallel_cells: 4
  cost_limit_eur: 5.00
```

**Traceability-Tabelle:** Verweist auf `docs/se/requirements.md`, `architecture.md`, `interface-registry.md`, `traceability-matrix.md`.

---

## 7. Howto-Dokumentation

### `docs/se-cascade/se-workflow.md` (181 Zeilen)

**Zweck:** Vollständiger Ablauf des fraktalen SE-Workflows mit Mermaid-Diagrammen, Rollenbeschreibungen, Rekursionsregeln und Konfiguration.

**Inhalt:**
- Grundprinzip der System-Zelle (Eingabe → Ablauf → Ausgabe)
- Rekursiver Fluss (Mermaid-Diagramm)
- 5 Rollen im Detail
- Rekursion und Terminierung (Übergang n → n+1)
- Parallelisierung (`max_parallel_cells`)
- Artefakte pro Ebene (Tabelle)
- Korrekturschleifen (approved/rejected/blocked)
- Konfiguration in `.meta-config/project.yaml`

### `docs/se-cascade/se-blackbox-to-whitebox.md` (154 Zeilen)

**Zweck:** Erklärung des zentralen BB → WB-Übergangs mit 7-Schritte-Methode, Beispiel (Wassererhitzungssystem), Regeln und Critic-Checkliste.

**Inhalt:**
- Black-Box vs. White-Box Definition
- 7 Schritte des Architects
- Vollständiges Beispiel mit Mermaid-Diagramm
- 6 Regeln für den Übergang
- Häufige Fehler-Tabelle
- Critic-Checkliste (8 Punkte)

### `docs/se-cascade/se-interface-management.md` (190 Zeilen)

**Zweck:** Detaillierte Erklärung des Interface-Managements mit Propagations-Map, Lifecycle, Vererbungsregeln und Fehlerbeispielen.

**Inhalt:**
- Warum ein eigener Agent?
- 4 Aufgaben des Interface Managers
- Interface-Lifecycle (Mermaid)
- Propagations-Map mit vollständigem JSON-Beispiel
- Interface-Vererbung (extern + intern)
- 5 Validierungs-Regeln
- Interface-Registry-Format
- 3 Fehlerbeispiele (Spannung, Zuordnung, Drift)

### `docs/se-cascade/se-mcp-adapters.md` (250 Zeilen)

**Zweck:** MCP-Adapter-Konzept für Export von SE-Artefakten in externe Ticket-Systeme (Markdown, GitHub Issues, Jira, Linear, ReqIF).

**Inhalt:**
- Export-Architektur (JSON-Graph → Adapter)
- Phasen-Roadmap (Phase 1-3)
- Adapter-Schnittstelle (Python-Klasse)
- Konfiguration für alle 5 Export-Typen
- Mapping-Tabellen (GitHub Issues, Jira)
- MCP-Server-Konfiguration (JSON)
- Export-Workflow (Mermaid)
- Sicherheit und Secrets

---

## 8. Model Discovery & Curation (REQ-MOD-01)

### 8.1 `scripts/lib/model_discovery.py`

**Version:** 1.0.0 (neu in v0.65.0)
**Beschreibung:** Keyless API-basierte Modell-Discovery von OpenRouter (338 Modelle), OpenCode Zen (48 Modelle) und OpenCode Go. Schreibt ein dedupliziertes Registry nach `config/generated/model-registry.json` mit Fallback bei Netzwerkausfällen.

**Exportierte API:**

| Funktion | Signatur | Zweck |
|----------|----------|-------|
| `fetch_openrouter_models` | `(blacklist: List[str] \| None) → List[Dict]` | OpenRouter keyless Endpoint (`https://openrouter.ai/api/v1/models`), Provider-Attribution via ID-Präfix, Preise in `pricing.prompt`/`completion` |
| `fetch_opencode_zen_models` | `(blacklist: List[str] \| None) → List[Dict]` | OpenCode Zen Endpoint (`https://opencode.ai/zen/v1/models`), IDs namespaced als `opencode/<raw_id>` |
| `fetch_opencode_go_models` | `(blacklist: List[str] \| None) → List[Dict]` | OpenCode Go Endpoint (`https://opencode.ai/zen/go/v1/models`), IDs als `opencode-go/<raw_id>` |
| `discover_models` | `(_project_root: str \| None) → Dict` | Orchestriert alle Fetcher, dedupliciert nach ID, appliziert Registry-Guard (min. 10 Modelle) |
| `_load_blacklist` | `(project_root: str) → List[str]` | Lädt `config/model-curation.yaml` → `blacklist` Sektion |

**Kritische Flows:**

1. **Network-resilience:** Jeder Fetcher returniert `[]` bei HTTP/Parse-Fehler → `discover_models` merged mit leerer Liste
2. **Registry Guard:** Falls Discovery < 10 Modelle zurückgibt, preserviert existentes Registry (Netzwerkausfall-Schutz)
3. **Deduplication:** Sorted nach ID, erste Occurrence wins (kein Merge von Duplikaten)
4. **Blacklist-Integration:** Modelle in `config/model-curation.yaml:blacklist` werden gefiltert WÄHREND Discovery (nicht nachträglich)

**Provider Attribution (REQ-MOD-01):**
- OpenRouter: Prefix vor erstem `/` ist Provider (`qwen/qwen3` → `qwen`)
- OpenCode Zen: Alle als `opencode-zen` (später merged zu `opencode`)
- OpenCode Go: Alle als `opencode-go` (später merged zu `opencode`)

### 8.2 `scripts/lib/curation.py` (NEU)

**Version:** 1.0.0
**Beschreibung:** Typsichere Curation-File-Verwaltung mit Fallback auf Default-Dicts bei fehlender/malformed YAML.

**Exportierte API:**

| Funktion | Signatur | Zweck |
|----------|----------|-------|
| `load_curation` | `(root: str) → Dict[str, List[str]]` | Lädt `config/model-curation.yaml`, returns `{"blacklist": [...], "disabled": [...]}` oder Default `{}` |
| `save_curation` | `(root: str, data: Dict) → None` | Schreibt Curation-Datei atomar (temp → rename) mit PyYAML |
| `_normalize` | `(data: Any) → Dict[str, List[str]]` | Coercion zu kanonischer Form (nur `blacklist` + `disabled`, beide Lists) |
| `_default` | `() → Dict[str, List[str]]` | Fresh copy der Default-Struktur |

**Curation-Semantik:**
- `blacklist` — hard exclusion, gefiltert während Discovery, nie in Registry
- `disabled` — soft exclusion, in Registry aber hidden in Admin-UI Dropdowns/Pickers
- **Fallback:** Beide Listen default zu empty `[]`, so Callers brauchten nicht auf fehlende YAML zu prüfen

### 8.3 `config/model-curation.yaml` (NEU)

**Zweck:** Single source of truth für Modell-Sichtbarkeit (Blacklist + Disabled).

**Format:**
```yaml
blacklist:
  - google/gemini-3.1-flash-image  # entfernt während discovery
  - google/gemini-3-pro-image
disabled: []                         # hidden in UI, aber in registry
```

**Migrationspfad:** Legacy `pricing-overlay.yaml:excluded_models` wurde nach `blacklist` migriert (2026-06-21).

### 8.4 `config/generated/model-registry.json` (NEU, generiert)

**Zweck:** Cache der echten Modelle von OpenRouter + Zen + Go. Produziert von `sync.py --update-models` via `model_discovery.discover_models()`.

**Schema:**
```json
{
  "models": [
    {
      "id": "openrouter/anthropic/claude-3.5-sonnet",
      "name": "Claude 3.5 Sonnet",
      "provider": "anthropic",
      "input_cost_api": 3.0,        // Million-Token-Äquiv., z.B. 0.003 = 3.0
      "output_cost_api": 15.0,
      "context_length": 200000,
      "tier": "Standard"
    }
  ]
}
```

**Fakten:**
- 406 echte Modelle nach Dedup (38 OpenRouter-Provider, 48 Zen, max ~9 Go)
- Preise von OpenRouter API oder `config/pricing-overlay.yaml` (Overlay wins)
- Admin-UI lädt Registry und zeigt `[API]` / `[Overlay]` / `[Calc]` Badges pro Modell

---

## 9. Scripts

### `scripts/sync.py`

**Zweck:** Generiert `.claude/agents/` aus Templates. Liest `config/role-defaults.yaml` für Modell-Konfiguration, Memory, Permission-Modes.

**SE-Integration:** Die 6 SE-Rollen werden wie alle anderen Rollen generiert. `workflow_tier: optional` bedeutet sie werden nur generiert wenn in `project.yaml` unter `roles` aufgelistet.

**Bekannte Flows:**
1. `sync.py` liest alle Templates aus `agents/1-generic/`, `agents/2-platform/`, `agents/3-project/`
2. Substitution der Platzhalter (`{{VAR}}`) aus `build_variables()`
3. Composition-Auflösung (`extends:` + `patches:`)
4. Output nach `.claude/agents/<rolle>.md`
5. Rules und Hooks werden nach `.claude/rules/` und `.claude/hooks/` kopiert

**Dynamisches Crawling (`--update-models`):**
Ruft das Modul `scripts/lib/model_discovery.py` auf, um aktuelle Modelle von den Provider-APIs zu laden und lokal in der `model-registry.json` zu cachen.

**Audit- und Check-Verhalten (Audit-Batch #730–#743):**
- `--check` behandelt legitim fehlende, gitignorierte Provider-Wurzeln als Non-Drift (fail-open, #752).
- `--check` endet mit Exit 1, wenn `log.errors` nicht leer ist (`[ERROR]` in `sync.log`), auch ohne ausstehende Datei-Aktionen (#1155). Ein normaler Sync bleibt bei `[ERROR]` report-only (Exit 0) — bewusste Policy (D6), damit ein einzelner Befund keine Regeneration blockiert.
- `--audit-config` arbeitet read-only: keine `env.*`-Dateien, kein `sync.log` (#738, WP7).
- `AGENT_META_DATE` ist reproduzierbar aufgelöst: `SOURCE_DATE_EPOCH` → CHANGELOG-Release-Datum → `now()` (#752).

### `scripts/lib/config.py` — `build_variables()`

**Zweck:** Zentrale Template-Variablen-Auflösung für alle Placeholder-Substitutionen in Agent-Templates.

**Neue Platzhalter (Phase 6 — Token Efficiency):**

| Platzhalter | Typ | Beschreibung |
|-------------|-----|-------------|
| `ORCH_MODE_DISABLED` | bool | Orchestrator komplett deaktiviert (statt {{#if}} Nesting) |
| `ORCH_MODE_STRICT` | bool | Orchestrator aktiv + strict mode (immer delegieren) |
| `ORCH_MODE_ADVISORY` | bool | Orchestrator aktiv + advisory mode (Main-Chat kann fallback nutzen) |
| `AGENT_HINTS_CLAUDE` | string | Agent-Hints ohne Tabelle (für Claude native agent injection) |
| `A2A_HANDOFF_BLOCK` | string | A2A-Envelope-Dokumentation (leer wenn deaktiviert) |
| `SE_MODE_BLOCK` | string | SE-Mode-Sektion aus `snippets/orchestrator/se-mode.md` |
| `A2A_PROTOCOL_BLOCK` | string | A2A-Protokoll-Sektion aus `snippets/orchestrator/a2a-protocol.md` |
| `CHECKPOINTING_BLOCK` | string | Checkpointing-Sektion aus `snippets/orchestrator/checkpointing.md` |
| `QUALITY_PIPELINES_BLOCK` | string | Quality-Pipelines-Sektion aus `snippets/orchestrator/quality-pipelines.md` |
| `RELEASE_VERSIONING_BLOCK` | string | Versionierungs-Tabelle in `release.md`, gerendert aus `config/conventions-presets.yaml` (Domain `release`). Nicht gesetzt wenn `release` nicht aktiv |
| `RELEASE_CHANGELOG_BLOCK` | string | CHANGELOG-Format-Codeblock in `release.md`, gerendert aus `config/conventions-presets.yaml` (Domain `release`). Nicht gesetzt wenn `release` nicht aktiv |
| `RELEASE_CUTOFF_BLOCK` | string | "Seit letztem Release"-Cutoff-Rezept in `release.md`, gerendert aus `changelog.cutoff_method` (`config/conventions-presets.yaml`, Domain `release`). `exact-timestamp` (Default) liefert die Duplikat-sichere Recipe (Tag-Timestamp als Untergrenze), `calendar-day` rendert eine Deprecation-Warnung (Issue #726). Nicht gesetzt wenn `release` nicht aktiv |
| `GIT_ISSUE_NAMING_BLOCK` | string | Issue-Naming-Block in `git.md`, gerendert aus `config/conventions-presets.yaml` (Domain `issues`). Nicht gesetzt wenn `git` nicht aktiv |
| `ISSUE_LANGUAGE` | string | Sprache für GitHub-Issues, die `feedback` für dieses Projekt erstellt (`feedback.md`, `dependency-auditor.md`). Aus `config/conventions-presets.yaml` (Domain `issues`, Feld `language`), überschreibbar via `conventions.issues.language` in `project.yaml`. Immer gesetzt (nicht rollen-gegated), Default `"english"`. `meta-feedback` bleibt unverändert immer Englisch (Issue #579) |

**Flat-Mode-Flags (statt nested {{#if}}/{{else}}):**
- Genau ein ORCH_MODE_*-Flag ist `true`, alle anderen `false`
- Ermöglicht deterministische Conditional Stripping ohne Nesting-Risiken
- Auflösung aus orchestrator-Block in project.yaml

**Lazy-Loaded Snippets:**
Template-Inhalte für SE-Mode, A2A-Protokoll, Checkpointing und Quality-Pipelines werden zur Build-Zeit aus `snippets/orchestrator/<name>.md` geladen, statt hardcodiert in Agents zu stehen. Bei Deaktivierung werden die Variablen leer (""), so Conditional Stripper können sie zuverlässig entfernen.

**hint/description-Deduplication:**
Redundante `hint`-Felder werden automatisch aus Agent-Frontmattern gelöscht wenn identisch mit `description` (Zeile 220-227 in agents.py). AGENT_HINTS wird immer aus Quell-Templates gebaut (nicht aus generierten Dateien), daher keine Token-Verschwendung.

### `scripts/admin-server.py` & `docs/ui/admin-ui.html` (Phase 5: CRUD + Reflection + Model Mapping)

**Zweck:** Interaktive webbasierte Admin UI für Modell-Management, Provider-Config, Tier-Presets, Pricing, Quality Pipelines, Reflection Pairs, Prompt Modes und Agent→Model-Mapping.
**Architektur:** Single-File Frontend (`docs/ui/admin-ui.html`, Vanilla JS, Zero Dependencies) + Python-Backend (`scripts/admin-server.py`).

**Bestehende Sektionen (REQ-MOD-01):**

| Sektion | Features | Button-Flow |
|---------|----------|------------|
| **Models & Pricing** | Sortierbare Tabelle (400+ Modelle), Filter-Strip (Claude/OpenCode/GitHub/OpenAI/Google), Preis-Heatmap, `[API]`/`[Overlay]`/`[Calc]` Badges | Edit → Save/Cancel, Enable/Disable/Blacklist per Modell, Crawl Button |
| **Provider Tier Mappings** | Per-Provider Datalist-Filtering, display-name Anzeige | Edit → Save/Cancel |
| **Tier Presets** | 2 Tabs: **Resolved View** (aktuell aufgelöste Modelle) + **Edit Mappings** (direkte Modell-Inputs), Tier-Dropdown-Picker | Save/Cancel, Quick-Preset-Switcher |
| **Project General** | tier-preset Dropdown (fixed), Global Framework Setup Link | Edit → Save/Cancel |
| **AI Providers** | Project Tier Override Panel | Enable/Disable pro Provider |

**Neue CRUD-Endpunkte (Phase 5 — v0.66.0 + Phase 6 — v0.68.0 Backups):**

| Endpunkt | Methoden | Zweck |
|----------|----------|-------|
| `/api/pipelines` | `GET` · `PUT` | Liste aller Quality Pipelines lesen / ersetzen |
| `/api/pipelines/{name}` | `GET` · `PUT` · `DELETE` | Einzelne Pipeline lesen / anlegen/aktualisieren / löschen |
| `/api/reflection-pairs` | `GET` · `POST` · `PUT` | Liste aller Reflection Pairs lesen / neu anlegen (mit auto-generierter ID) / ersetzen |
| `/api/reflection-pairs/{id}` | `GET` · `PUT` · `DELETE` | Einzelnes Pair lesen / aktualisieren / löschen |
| `/api/prompt-modes` | `GET` · `PUT` | Prompt-Mode-Config (`agent-prompts` Block) lesen / schreiben |
| `/api/prompt-modes/roles/{role}` | `GET` · `PUT` · `POST` · `DELETE` | Prompt-Mode-Override für eine Rolle setzen / löschen |
| `/api/model-mapping` | `GET` | Matrix: Rolle × Provider → resolved model ID + source |
| `/api/backups` | `GET` · `POST` | Liste aller Config-Backups lesen / neue Backup erstellen |
| `/api/backups/<archive>` | `DELETE` | Backup löschen |
| `/api/backups/restore` | `POST` | Konfiguration aus Backup wiederherstellen |
| `/api/model-inherit` | `POST` | Main-Chat-Erbfolge pro Provider togglen (`{"provider", "enabled"}`); 409 bei `model-override-all`-Konflikt |

**Neue UI-Pages (Phase 5):**

| Page | Route | Beschreibung |
|------|-------|-------------|
| **Reflection Pairs** | `/reflection-pairs` | CRUD-Oberfläche für Generator-Critic-Paare (z.B. developer↔code-reviewer) mit `max_iterations` und `enabled`-Flag |
| **Model Mapping** | `/model-mapping` | Lese-Ansicht der aufgelösten Modelle pro Rolle und Provider — Zellen zeigen Modell-ID + Source (`role-default`, `explicit-override`). Write-Overrides via `/api/config/project/section` oder `/api/models/update` |

**Hilfsmethode `_update_role_defaults_section()`:**

Ersetzt einen einzelnen Top-Level-YAML-Schlüssel in `config/role-defaults.yaml` kind-spezifisch: unveränderte Pipelines oder Reflection-Pair-Einträge behalten ihre ursprüngliche Formatierung und Kommentare bei. Nur geänderte oder neue Kinder werden mit PyYAML neu serialisiert. Kommentare, Leerzeilen und andere Top-Level-Sektionen außerhalb der bearbeiteten Sektion bleiben ebenfalls erhalten.

```python
def _update_role_defaults_section(self, key: str, value: Any) -> dict:
    # Regex extrahiert den Sektions-Body
    # Kinder werden einzeln geparst und nur bei Änderung neu gedumpt
    # Backup + atomares replace
```

**Agent→Model-Mapping-Endpunkt (`/api/model-mapping`):**

Ruft `lib.roles.resolve_model()` für jede aktive Rolle × Provider-Kombination auf. Pro Zelle wird zurückgegeben:
- `model_id` — die aufgelöste konkrete Modell-ID
- `source` — `"role-default"`, `"explicit-override"` oder `"fallback"`

Die Auflösungslogik ist identisch mit der in `scripts/lib/agents.py` (`_compose_agent()`).

**UI Patterns (REQ-MOD-01):**
1. **Quick-Filter Strip** oben in Models-Tabelle → Click-to-filter nach Provider
2. **Enable/Disable/Blacklist Row Buttons** statt Inline-Checkboxen → weniger Jitter, bessere UX
3. **Datalist-Filtering** in Provider-Mappings → zeigt nur verfügbare Modelle per Provider
4. **Resolved View Tab** → Users sehen aktuell aufgelöste Modelle VOR Bearbeitung

### Admin-UI Model-Loading-Chain (fix/admin-ui-model-loading, 2026-08-29)

**Zweck:** Resiliente Modell- und Preisladung für alle Provider in der Admin-UI. Behobene Defekte: stiller models.dev-Fetch-Fehler ohne Fallback (OpenCode-Datalists blieben leer), Bare-ID-Persistenz im Overlay-Import (importierte Preise unsichtbar in `/api/models`), fehlendes `opencode-go/`-Präfix bei Suggestions sowie All-Provider-"Soup" bei nicht zuordenbaren Providern. Audit-Report: `docs/plans/audit-admin-ui-model-loading.md`.

**Data-Flow:**

```
model-registry.json ← sync.py --update-models (scripts/lib/model_discovery.py)
      │
      ├─> _collect_models() ─────────── /api/models · /api/models/active
      └─> _load_models_dev_data() ───── /api/models-dev · /api/model-suggestions
            (SDK-Snapshot → Live-API → Stale-Cache → Negative-Cache)
      │
      v
docs/ui/admin-ui.html (Registry-/models.dev-Tabellen, per-Provider Datalists)
      │
      v
scripts/lib/roles.py resolve_model() — persistiert gewählte Tier-IDs VERBATIM
in das `model:`-Frontmatter → die persistierte ID muss die lauffähige ID sein
(OpenCode: `opencode-go/<raw>`, Claude: bare).
```

**Kernfunktionen (`scripts/admin-server.py`):**

| Funktion | Signatur | Zweck |
|----------|----------|-------|
| `_normalized_model_id` | `(model_id: str) → str` (Modul-Level) | Drift-toleranter Vergleichsschlüssel für `curation.disabled`: lowercase, Namespace-Strip (letztes `/`-Segment), Punkte→Striche (`claude-opus-4-1` ≡ `anthropic/claude-opus-4.1`). Nur für den Disabled-Check — served IDs werden nie umgeschrieben. Bewusster Trade-off: Namespace-Strip matched den Tail über alle Provider (Curation-Intent ist modell-level) |
| `_collect_models` | `(self) → list[dict]` | Merged Registry + `pricing-overlay.yaml` per `(provider, model_id)`, wendet `disabled` über normalisierte IDs an; speist `/api/models` und `/api/models/active` |
| `_load_models_dev_data` | `(self, force_refresh: bool = False) → dict` | models.dev-Katalog (class-level cached). Normale Reihenfolge: frischer Cache (SDK: forever, API: 1h) → SDK-Snapshot (`node_modules/@opencode-ai/models`) → Live-API (`https://models.dev/catalog.json`) → Stale-Cache → Negative-Cache. Totale Failure → `{"source": "error", "error": <reason>, "providers": {}, "models": {}}` |
| `_MODELS_DEV_ERROR_TTL_SECONDS` | `= 60.0` (Klassenkonstante) | Negative-Cache-TTL: ein unerreichbares Netzwerk kann nicht jeden Request in einen frischen 30-s-Blocking-Fetch verwandeln; die Auslieferung eines abgelaufenen Stale-Cache stampft ebenfalls den Negative-Cache; erfolgreicher Load räumt ihn ab |
| `_resolve_registry_model_id` | `(self, provider_slug: str, raw_id: str, ids_by_provider: dict[str, set[str]] \| None = None) → str` | **Per-Modell**-Registry-ID-Auflösung (Registry-Konventionen sind per Modell, nicht per Provider): bare ID existiert → bare; namespaced nur unter der Unanimity-Konvention (ALLE Registry-IDs des Providers namespaced, auch für noch nicht synced Modelle); sonst bare. Keine hartcodierten Providernamen — Mixed-Convention-Provider (anthropic: bare kanonisch + `anthropic/…`-OpenRouter-Extras) resolven immer bare, ein Namespaced-Extra wird nie promotet |
| `_registry_model_ids_by_provider` | `(self) → dict[str, set[str]]` | Mappt Registry-Provider-Slug → Set seiner Registry-IDs (gleiche Quelle wie `_collect_models()`), damit Resolver-Ergebnis und Overlay-Lookup immer übereinstimmen |
| `_suggestions_from_registry` | `(self, provider_name: str) → list[dict]` | Registry-Suggestions nur für die über die Tier-Werte zuordenbaren Slugs; ohne zuordenbaren Slug → `[]` (statt vorher ALLER aktiven Modelle — Cross-Provider-Soup); Namespaced-Extras eines bare-Konvention-Providers werden gefiltert |
| `_suggestions_from_models_dev` | `(self, provider_name: str) → list[dict]` | models.dev-Suggestions mit per-Modell aufgelösten, registry-konformen IDs (`_resolve_registry_model_id`); `provider`-Feld trägt den models.dev-Slug als Namespace-Info |
| `_handle_get_model_suggestions` | `(self) → None` | `/api/model-suggestions?provider=<name>` — zieht ausschließlich aus der konfigurierten Quelle; Degrade `modelsdev` → Registry (ersetzender Fail-over, nie ein Mix beider Kataloge) wenn Katalog unerreichbar/Node leer; reportet die effektive Quelle. Registry-only-Provider (Mammouth, Continue) werden erzwungen |
| `_handle_post_models_dev_import` | `(self) → None` | Persistiert Overlay-Keys unter dem EXAKTEN Registry-ID via `_resolve_registry_model_id` (per Modell, kein Blanket-Präfix); Backup nur bei existierender `pricing-overlay.yaml` (First-Import-Crash `FileNotFoundError` → 500 behoben) |
| `_handle_post_models_dev_refresh` | `(self) → None` | ↻-Endpoint; `force_refresh=True` umgeht alle Caches und versucht die **Live-API zuerst**, SDK-Snapshot nur als Offline-Fallback |

**Endpunkte (Model-Loading):**

| Endpunkt | Methoden | Zweck |
|----------|----------|-------|
| `/api/models` | `GET` | Registry-Modelle inkl. Overlay-Preise |
| `/api/models/active` | `GET` | Aktive Modelle (Curation angewandt) |
| `/api/models/update` | `POST` | `sync.py --update-models` (Master: Framework-Registry, Consumer: `.meta-config/`) |
| `/api/models/enable` · `/disable` · `/exclude` | `POST` | Curation-Flags pro Modell |
| `/api/models-dev` | `GET` | models.dev-Katalog (Source: `sdk`/`api`/`error` inkl. Fetch-Failure-Reason) |
| `/api/models-dev/refresh` | `POST` | Force-Refresh (API-First) |
| `/api/models-dev/import` | `POST` | Modell inkl. Preise in `pricing-overlay.yaml` importieren (registry-konforme Keys) |
| `/api/model-source` | `GET` · `POST` | Per-Provider Model-Source-Map (`model-source-preference` in `project.yaml`) lesen/setzen |
| `/api/model-suggestions` | `GET` | Suggestions pro Provider mit effektiver Source-Angabe |

**UI-Fallbacks (`docs/ui/admin-ui.html`):**
- `modelsDevRowsAsRegistryRows()` → Registry-Fallback-Zeilen (Flag `_registryFallback`, Warn-Badge "registry fallback") statt Zeilen-Wipe, wenn der models.dev-Node fehlt
- `getEffectiveModelsDevRows()` → ersetzt fehlende/leere Katalog-Nodes durch Registry-Zeilen (Source-Badge "registry (models.dev offline)"); Kandidaten-Provider-IDs inkludieren konfigurierte Provider ohne Katalog-Node; Provider-Name-Auflösung im Filter-Strip/Header-Select dereferenziert keine fehlenden Nodes mehr
- Ehrliche Empty-States: bei `source === "error"` zeigt die models.dev-Tabelle den Server-Reason + Remediation-Hinweise statt der generischen "no data"-Meldung
- Provider-Tier-Overrides-Datalist hängt die aktuell persistierten Override-Werte als Optionen an (konsistent mit Tier-Editor und Tier-Presets)

**Tests:** `tests/test_admin_server.py` (19 neue Regression-Tests: Per-Modell-Präfix-Resolution, Mixed-Convention-Registry-Resolution inkl. Import-E2E, Degrade `modelsdev`→Registry, Import-Overlay-Keys, Disabled-Normalisierung, Negative-Cache/Stale-Stamping/Force-Refresh) · `tests/browser/test_models_page.py` (2 neue Browser-Tests: registry-runnable OpenCode-Kandidaten ohne Anthropic-Leak, Registry-Tabelle rendert trotz modelsdev-Override).

### `scripts/viz-logger.py` & `scripts/lib/viz.py`

**Zweck:** Steuerung und Ausführung der Visualisierung von Agenten-Netzwerken.
- `viz-logger.py`: MCP-Server und CLI-Fallback für agenten-seitiges Event-Logging (`agent_start`, `delegate_out`, `agent_end`). Primärer Weg für MCP-fähige Provider (kein Prompt-Bloat, keine Bestätigungs-Popups). CLI-Modus als Fallback für Provider ohne MCP-Unterstützung.
- `lib/viz.py`: Beinhaltet Kernlogiken zur Mindmap/HTML-Generierung (Architektur-Graphen) und zur Injection (`inject_viz_prompt_block`), um die kurzen Logging-Instruktionen (MCP/CLI-Fallback) in die generierten Agenten-Templates zu integrieren. Die Prompt-Blöcke wurden in v0.55.2 um ~60% reduziert durch Auslagerung der Logging-Logik in das MCP-Tool.

**Architektur-Entscheidung (MCP + CLI Fallback):**
- Vermeidung von Prompt-Bloat durch Auslagerung langer Inline-Python-Skripte
- Höhere Zuverlässigkeit durch MCP-Tools (keine Bash-Bestätigungs-Popups bei Copilot, Continue, Claude Code)
- Robustes Cross-Process File-Locking mit Exponential Backoff gegen Windows `PermissionError`
- Explizites Handshake-Tracking via `task_id`/`caller`/`target` für lückenlose Delegationspfade

### `scripts/lib/mcp.py`

**Zweck:** Zentrale Verwaltung und Generierung der MCP-Server-Integrationen aus der `config/plugin-catalog.yaml`.

**Hauptfunktionen:**
- `load_mcp_registry()`: Lädt und mergt globale und projektspezifische MCP-Registries.
- `resolve_active_mcp_servers()`: Bestimmt aktive Server (explizit aus `project.yaml` und implizit über Provider-Defaults).
- `generate_mcp_artifacts()`: Generiert Markdown-Regeldateien (`mcp-<server>.md`) pro Provider und fügt Provider-Konfigurationen (`mcpServers` in `.mcp.json` für Claude, providerspezifisch für andere) ein.
- `sync_secrets_template()`: Erstellt bzw. ergänzt bei jedem Sync-Lauf die lokale, gitignorierte `.meta-config/secrets.local.yaml` um die Secret-Keys aller aktiven MCP-Server (z.B. API-Keys) — neu aktivierte Server bekommen ihre fehlenden Keys automatisch angehängt, bestehende Werte bleiben unangetastet.

**Integrierte MCP-Server (Registry):**
- **ReqogniLoom:** Plattform für Requirements-Engineering, Architektur, Tests und Traceability (via SSE).
- **Honcho:** Lokaler Memory- und Kontext-Server für persistente Cross-Session-Speicherung (via SSE).
- **Home Assistant:** Smart Home Integration (Read-only).
- **InfluxDB:** Zeitreihendaten-Analyse (Read-only via Flux).
- **Playwright:** E2E-Tests und Browser-Automatisierung.
- Weitere System-MCPs wie `viz-logger`.

### `scripts/lib/pipelines.py`

**Zweck:** Quality Pipeline Configuration Management — definiert Execution-Modes (sequential/loop/parallel_group) und Pipeline-Strukturen.

**Neue Features (v2026-06-12):**
- **Execution-mode Headers:** Jede Pipeline-Definition erhält einen Ausführungsmodus mit Wait/Check-Cues pro Schritt
  - `sequential`: Schritte nacheinander, warten bis fertig
  - `loop`: Generator → Critic → Feedback → Generator (max N Iterationen)
  - `parallel_group`: Mehrere unabhängige Agenten parallel mit BARRIER
- **Pipeline Loading:** `load_quality_pipelines()` liest `config/role-defaults.yaml` → `quality_pipelines` Sektion
- **Overrides Management:** `apply_overrides()` merged base pipelines mit projekt-spezifischen Overrides aus `.meta-config/project.yaml` → `quality-pipelines` Sektion
- **Validation:** `validate_pipelines()` prüft Agent-Existenz, Loop-Definitionen, Circular-Orchestration-Prevention

**Exportierte API:**

| Funktion | Signatur | Zweck |
|----------|----------|-------|
| `load_quality_pipelines` | `(agent_meta_root: str) → dict` | Lädt `config/role-defaults.yaml` → `quality_pipelines` |
| `load_pipeline_overrides` | `(config_path: str) → dict` | Lädt `.meta-config/project.yaml` → `quality-pipelines` |
| `apply_overrides` | `(base: dict, overrides: dict) → dict` | Merged base+overrides, Stage-Level-Merging unterstützt |
| `validate_pipelines` | `(pipelines: dict, available_roles: list) → list[str]` | Validiert Agent-Existenz, Loop-Definition, Circular-Checks |

### `scripts/lib/generated_file_drift.py`

**Zweck:** Drift-Erkennung für sync.py-eigene Dateien (über `.agent-meta-managed`-Indizes getrackt) gegen eine Hash-Baseline (`.meta-config/generated-file-hashes.json`) — und Sicherung manuell editierter Dateien vor dem Überschreiben. Die Datei wird weiterhin in-place überschrieben; das Backup ist ein Sicherheitsnetz, keine Preservation. Pro Provider-Surface wird der *deklarierte* Indexname gelesen (`commands_managed_index`, z. B. Continue: `.agent-meta-commands-managed`) **plus** der Basis-Index `.agent-meta-managed` im selben Verzeichnis — so bleiben Rollen-Prompts und Command-Renders in `.continue/prompts` beide erfasst (#1486).

**Exportierte API:**

| Funktion | Signatur | Zweck |
|----------|----------|-------|
| `scan_generated_file_drift` | `(agent_meta_root, project_root, config, provider_config) → list[dict]` | Vergleicht Managed-Dateien aktiver Provider + `.meta-config/platform-defaults.resolved.yaml` mit der Baseline; rein lesend (keine Writes/Warnungen — der Sync-Pipeline-Stage loggt). Dateien ohne Baseline sind kein Finding; `drift-allowlist.yaml` (`allow-edits`) und `drift-detection.enabled: false` werden respektiert |
| `backup_drifted_files` | `(findings, project_root, log, dry_run=False) → list[str]` | **Neu in #734 (WP6):** schreibt pro Finding ein `<datei>.sync-backup-<YYYYmmdd-HHMMSS>`-Sibling mit exakt dem Pre-Overwrite-Inhalt; ein Zeitstempel pro Sync-Lauf. Fail-soft (unlesbare/unschreibbare Datei → debug-Log + skip); dry-run schreibt nichts, liefert aber die geplanten Backup-Pfade |
| `capture_generated_file_hashes` | `(agent_meta_root, project_root, config, provider_config, dry_run) → None` | Schreibt die frische Baseline aus dem On-Disk-Zustand aller aktiven Provider, nachdem alle Writer gelaufen sind |

**Flow (Sync-Pipeline):** `scan_generated_file_drift()` (vor der Per-Provider-Write-Phase, sieht den Pre-Overwrite-Zustand) → `backup_drifted_files()` → Warnungen → Writer → `capture_generated_file_hashes()`.

**`.gitignore`:** Managed-Block-Eintrag `*.sync-backup-*` hält die Backup-Siblings aus dem Repo (#734).

### `scripts/lib/issue_conventions.py`

**Zweck:** Deklarative Issue-Label-Taxonomie (#1188). Lädt die Framework-Presets, löst die Konfiguration über sieben Präzedenzstufen pro Schlüsselpfad auf (mit gemeldeter `source` je Wert), gated über die Achsen, projiziert Label-Namen, rendert die sechs Rollen-Variablen, `docs/issue-labels.md` und die optionalen Tracker-Templates. Standardmäßig aktiv (`issue-conventions.enabled: true`, #1211); mit explizitem `enabled: false` bleiben die sechs Issue-Variablen neutral/leer, `docs/issue-labels.md` und Tracker-Templates werden nicht geschrieben, der Consistency-Check bleibt still. Kein Adapter- oder Provider-Name im Kontrollfluss; Verzweigung ausschließlich über Daten und Capability-Flags.

**Resolver-Präzedenz** (stärkste zuerst, pro Schlüsselpfad): `project:platform-overrides:<adapter>` → `project` → `project:preset:<name>` (nur bei explizit gesetztem Preset) → `framework:platform:<adapter>` → `preset:<name>` → `adapter:<id>` (nur `defaults.*`) → `schema-default`. Stufe 3 und 5 schließen sich aus: ein explizit konfiguriertes Projekt-Preset besitzt den Inhalt. `ISSUE_LANGUAGE` folgt einer eigenen Kette (enabled: Projekt → `conventions.issues.language` → `english`; disabled: nur die Legacy-Kette).

**Modulkonstanten:** `ISSUE_PRESETS_CONFIG_YAML` (`config/issue-conventions-presets.yaml`), `ISSUE_LABELS_DOC_REL` (`docs/issue-labels.md`), `GENERATED_MARKER` (Ownership-Marker, IC-7), `ISSUE_TEMPLATE_MODES` (`off|scaffold|manage`, D12), `TRIAGE_LABELS` (`triage`, `needs-info` — Status, nie Teil der Taxonomie, D15), `CREATE_POLICY_MODES` (`warn-and-omit|create|fail`), `TYPE_AXIS_DISABLED_WARNING`, `SCOPED_MULTI_SEPARATOR_WARNING`, `IssueConfigError` (die CLI mappt sie auf Exit 2 und macht keinen API-Call).

**Datenmodell:** `SourcedValue(value, source)`, `AxisValue(name, color, description, source)`, `Axis(name, enabled, cardinality, color, label_case, max_length, allowed_pattern, values, source)`, `Projection` (Separator je Kardinalität, `color-format`, Case, Limits + `sources`), `ResolvedTaxonomy` (`enabled`, `preset`, `adapter`, `language`, `axes`, `mapping`, `defaults`, `projection`, `sources`, `overridden_sources`, `create_policy`, `templates`; `active_axes()` ist das Achsen-Gate), `CreatePolicy`.

**Exportierte API:**

| Funktion | Signatur | Zweck |
|----------|----------|-------|
| `load_issue_presets` | `(agent_meta_root: Path) → dict` | `presets.<name>` aus der Presets-Datei (Content-Ebene, `_`-Keys gefiltert) |
| `load_platform_defaults` | `(agent_meta_root: Path) → dict` | `platform.<adapter>` — Projektions-Defaults (Präzedenzstufe 4) |
| `resolve_issue_conventions` | `(config: dict, agent_meta_root: Path, *, adapter=None) → ResolvedTaxonomy` | Sieben-Stufen-Resolver; fehlende Sektion ⇒ Default `enabled=True` (Adapter aus `variables.GIT_PLATFORM` > `git.platform` > Schema-Default); explizites `enabled: false` ⇒ sofort `enabled=False` mit nur der Legacy-Sprache (kein Adapter-Load); validiert jedes projizierte Label vor jedem HTTP (AC-20) |
| `project_label` | `(axis: Axis, value, projection: Projection) → str` | `<axis><separator><value>` mit Label-Case; liefert den **unkodierten** Namen (Encoding nur im Transport, K-7) |
| `format_color` | `(value: str, projection: Projection) → str` | Anzeigeform (`#d73a4a`); das Präfix kommt aus `color-format`, führende `#` werden vorher entfernt |
| `validate_label_name` | `(name: str, projection: Projection, *, axis=None, value="", source="") → None` | `max-length`/`allowed-pattern`; ein Achsenlimit schlägt den Default; wirft `IssueConfigError` mit Achse, Wert und Quelle |
| `render_explain` | `(resolved: ResolvedTaxonomy) → list` | stabile `<key> ← <source>`-Zeilen inkl. `(overruled: …)` |
| `render_issue_variables` | `(resolved: ResolvedTaxonomy) → dict` | die sechs immer gesetzten Template-Variablen (`ISSUE_TAXONOMY_TABLE`, `ISSUE_LABEL_MAP`, `ISSUE_TITLE_FORMAT`, `ISSUE_CLOSING_KEYWORDS`, `ISSUE_TRIAGE_LABELS`, `ISSUE_TAXONOMY_ENABLED`); disabled ⇒ neutrale leere Werte (`ISSUE_TAXONOMY_ENABLED: "false"`) |
| `render_taxonomy_table` / `render_label_map` / `render_title_format` / `render_closing_keywords` | `(resolved: ResolvedTaxonomy) → str` | einzelne Block-Renderer; disabled ⇒ `""` |
| `render_triage_labels` | `(resolved: ResolvedTaxonomy) → str` | Triage-Labels ausschließlich aus `TRIAGE_LABELS` (Framework-Konstante, D15); disabled ⇒ `""` |
| `creation_policy` / `normalize_create_policy` | `(mode) → CreatePolicy` / `(mode) → str` | `create.on-missing-label` → `pre_sync` / `omit_on_missing` / `abort_on_missing`; unbekannt ⇒ `warn-and-omit` |
| `render_creation_policy` | `(resolved: ResolvedTaxonomy) → str` | aktive Regel plus die drei Modusnamen; disabled ⇒ `""` |
| `render_issue_labels_doc` | `(resolved: ResolvedTaxonomy, project_name: str) → str` | deterministisches `docs/issue-labels.md` (Marker, Achsen-Tabellen mit `deaktiviert`, Mapping, Anwendungsregel, Triage-Abschnitt, Quellen-Fußnote); nie ein Token |
| `write_issue_labels_doc` | `(project_root: Path, resolved, *, dry_run: bool, force: bool, log) → bool` | schreibt atomar; handgeschriebene Datei ohne Marker bleibt unberührt (Warnung), `force` überschreibt; fail-soft |
| `issue_template_targets` | `(agent_meta_root: Path, config: dict, *, resolved=None) → list` | Kandidaten als Daten `{adapter, rel_path, format, axis, value}` aus aktiver `type`-Achse + Adapter-Capabilities |
| `render_issue_template` | `(target: dict, resolved: ResolvedTaxonomy) → str` | Issue-Form-YAML (GitHub) oder Markdown-Template mit Ownership-Marker und projiziertem Label |
| `write_issue_templates` | `(project_root: Path, resolved, *, agent_meta_root, config, dry_run, force, log) → list` | `templates.mode` `off`/`scaffold`/`manage` (+`force`); gibt die geschriebenen Rel-Pfade zurück |
| `validate_issue_conventions` | `(resolved: ResolvedTaxonomy) → tuple` | harte Fehler (aktive Achse ohne Werte; `enabled: true` ohne aktive Achse) und Warnungen (`type` deaktiviert, gescopter Multi-Separator) |

**Flow (Sync):** `resolve_issue_conventions()` in `config.py::_build_convention_variables()` → `render_issue_variables()` in die Template-Variablen (rollenunabhängig) → `docs/issue-labels.md` und optional die Tracker-Templates im Common Tail.

### `scripts/lib/issue_adapters.py`

**Zweck:** YAML-getriebene Tracker-Adapter-Registry (#1188, IC-3). Lädt `config/issue-adapters.yaml`, merged `issue-conventions.platform-overrides.<adapter>`, erzwingt HTTPS/Host-Pinning/Auth-Header bereits **beim Laden** (ein kaputter Adapter scheitert vor dem ersten HTTP-Call), wählt den Adapter über `variables.GIT_PLATFORM` / `git.platform` (Fallback Schema-Default `GitHub`) und die `aliases`-Tabelle, leitet die Repository-Identität offline ab, führt den Transport (No-Redirect, ein einziger `429`-Retry), kodiert Pfadsegmente, berechnet Diff/Prune/Rename-Infos, schreibt das Manifest und wendet den Diff an. Kein Adapter-Name im Kontrollfluss.

**Modulkonstanten:** `ISSUE_ADAPTERS_CONFIG_YAML`, `LOOPBACK_HOSTS`, `PATH_PLACEHOLDERS` (`name`, `id`, `owner`, `repo`, `project_id`), `STATE_REL_PATH` (`.meta-config/issue-labels-state.json`), `STATE_VERSION`, `DIGEST_PREFIX` (`sha256:`), `DIFF_OPS` (`create|update|no-op|delete`; `rename` bleibt reserviert), `APPLY_STATUSES`, `APPLY_OPERATIONS`, `ABORT_STATUSES` (`401`/`403`), `SINGLE_AXIS_MODES` (`error|warn|off`) / `SINGLE_AXIS_DECISIONS` (`allow|replace|refuse`), `RETRY_STATUS` (`429`), `RETRY_AFTER_DEFAULT_SECONDS`/`RETRY_AFTER_CAP_SECONDS`, `DEFAULT_TIMEOUT_SECONDS`, `BODY_PLACEHOLDERS`, `MAX_PAGES`, `TransportError`, `TrackerRequestError`, `IssueConfigError` (re-exportiert).

**Exportierte API:**

| Funktion / Klasse | Signatur | Zweck |
|-------------------|----------|-------|
| `AdapterConfig` | frozen dataclass | `id, kind, auth_env, auth_header, base_url, defaults, api, ids, pagination, capabilities, aliases`; `auth_env` ist der Variablenname, nie das Token |
| `load_issue_adapters` | `(agent_meta_root: Path, config: dict = None) → dict` | Registry laden + Projekt-Overrides mergen; unbekannter Override-Name ⇒ `IssueConfigError` |
| `select_adapter` | `(adapters: dict, configured: str, config=None) → AdapterConfig` | `inherit` ⇒ `git.platform` → Alias-Tabelle; sonst Id/Alias case-insensitiv |
| `resolved_adapter_dump` | `(adapter: AdapterConfig) → dict` | Admin-/Explain-sichere Projektion (`auth.env` statt Token) |
| `RepositoryIdentity` | frozen dataclass | `owner, repo, project_id, host`; `project_id` ist der URL-kodierte volle Projektpfad |
| `parse_remote_url` | `(url: str) → RepositoryIdentity` | https/ssh/scp-Form und Subgruppenpfad, offline; sonst `IssueConfigError` mit der URL |
| `parse_github_repository_env` / `parse_ci_project_path` | `(value: str) → RepositoryIdentity` oder `None` | CI-Slugs (`owner/repo` bzw. `group/sub/repo`) |
| `resolve_repository` | `(config, resolved, *, env=None) → RepositoryIdentity` | Präzedenz D9/K-12: `repository.*` → `git.remote-url` → CI-Env; eine Quelle gilt nur, wenn sie vollständig parst |
| `resolve_token` | `(adapter, *, env=None, project_root=None) → str` | `auth.env` aus der Umgebung, sonst `.env` im Projekt-Root; fehlt ⇒ Fehler vor dem Request (nennt die Variable, nie den Wert) |
| `build_headers` | `(adapter, token: str) → dict` | rendert `auth.header` mit `{token}` — nichts anderes (H-6) |
| `check_request_url` | `(adapter, url: str) → str` | Host-Pin vor jedem Austausch (Scheme/Host/Port gegen `base-url`) |
| `build_target_url` | `(adapter, identity, op, *, fields=None, id_map=None) → str` | jeder Platzhalter pro Pfadsegment kodiert (`{name}` → `type%2Fbug`); `{id}` aus der Namens→ID-Map |
| `UrllibTransport` / `HttpTransport` | `send(method, url, headers, body=None) → (status, payload)` | stdlib-Transport mit No-Redirect-Opener; `sleep`/`urlopen` injizierbar |
| `request` | `(adapter, identity, op, *, transport=None, id_map=None, env=None, project_root=None, **fields) → (status, payload)` | genau ein Austausch inkl. eines einzigen `429`-Retries; Transportfehler ⇒ `(0, {"error"})`, nie ein Retry |
| `iter_pages` | `(adapter, identity, transport, *, env=None, project_root=None) → list` | `list` über alle Seiten (Adapter-Daten `{param, size-param, size}`, `MAX_PAGES`-Grenze); non-2xx ⇒ `TrackerRequestError` |
| `resolve_id_map` | `(adapter, identity, transport, *, env=None, project_root=None) → dict` | Namens→ID-Map für `{id}`-Adapter, pro Transport genau einmal aufgelöst |
| `build_desired_labels` | `(resolved) → dict[str, DesiredLabel]` | Soll-Set der aktiven Achsen; Farbe roh ohne `#`, `digest` = `sha256` über `name + color + description` |
| `normalize_color` / `label_digest` | `(value) → str` / `(name, color, description) → str` | Vergleichsform (lowercase, `#` entfernt) / `sha256:<hex>` |
| `axis_prefix` / `owned_prefixes` / `active_prefixes` / `inactive_prefixes` | `axis_prefix(axis, projection) → str`; die übrigen `(projection)` bzw. `(resolved) → tuple` | Namespace-Marker (nur Klassifikation, nie Löschgrund) und Achsen-Präfixe |
| `label_diff` | `(desired, actual, projection, *, prune=False, manifest=None, prune_allow=None, inactive_prefixes=(), active_prefixes=()) → list[DiffEntry]` | `create`/`update`/`no-op` je Soll-Label, dann Rename-Infos, dann Prune-Zeilen; `delete` nur bei `prune=True` |
| `prune_candidates` | `(actual, desired, manifest, prune_allow, *, inactive_prefixes=(), active_prefixes=()) → (deletes, infos)` | Kandidaten `(manifest ∖ desired) ∖ labels(inaktive Achsen)`; ohne Manifest und Allow-Liste nur `prune-needs-manifest`; fremde Labels im Namespace ⇒ `prune-candidate-unowned` |
| `rename_candidates` | `(desired, manifest, *, prune_allow=(), inactive_prefixes=(), active_prefixes=()) → list[DiffEntry]` | `info: rename-candidate <alt>` — nie `update.new_name`, nie `delete` (D10) |
| `State` / `load_state` / `save_state` | `load_state(project_root) → State`; `save_state(project_root, state, *, applied_names, adapter_id, repo_key) → Path` | Manifest schema-frei lesen (fehlend = leer) / atomar schreiben (nur erfolgreiche Labels, additiver Merge, sortierte Keys) |
| `apply_labels` | `(adapter, identity, diff, *, transport, log=None, id_map=None) → ApplyResult` | sequenziell je Aktion; `5xx`/Transport ⇒ `failed` und weiter, `401`/`403` ⇒ Abbruch; `no-op` wird `skipped`; kein Rollback |
| `render_apply_table` | `(result) → list[str]` | stabile Ergebniszeilen (`created type/bug`, `failed area/core: HTTP 500`) |
| `enforce_single_axis` | `(adapter, labels, *, mode="error") → SingleAxisOutcome` | AC-7: mit `scoped-labels` deterministisches `replace` (erster Name je Scope, sortiert), sonst `refuse`/`allow` nach Modus `error`/`warn`/`off` |
| `scoped_separator` | `(labels) → str` | Separator des Label-Sets (`::` vor `/`, Default `::`) — reine Dateninferenz |

**Flow (`sync.py --labels`):** `load_issue_adapters` → `select_adapter` → `resolve_repository` → `iter_pages` → `check_issue_labels(tracker=…)` (Online-Regeln) → `build_desired_labels` → `label_diff` → optional `apply_labels` + `save_state`.

### `scripts/lib/consistency/issue_labels.py`

**Zweck:** Die sechs Konsistenzregeln der Issue-Label-Taxonomie (#1188). Sechs Check-IDs in zwei Kontexten: Regeln 4–6 laufen offline in `--validate` (registriert in `scripts/consistency-check.py`), Regeln 1–3 brauchen einen Tracker und laufen nur, wenn `sync.py --labels` den bereits geholten `list`-Payload als duck-typisierten Tracker übergibt (`labels()`, optional `source`). Der Offline-Pfad öffnet nie einen Transport. Fail-soft: fehlende/deaktivierte Sektion, unlesbares Template oder unerwarteter Fehler ⇒ keine Findings statt Exception (AC-9).

**Check-IDs:**

| Check-ID | Schwere | Kontext | Bedeutung |
|----------|---------|---------|-----------|
| `issue-labels.tracker-missing` | INFO | online (1) | Taxonomie-Label fehlt auf dem Tracker; behebbar mit `--labels --apply` |
| `issue-labels.tracker-unknown` | WARNING | online (2) | Label im eigenen Namespace (beginnt mit einem projizierten Achsen-Präfix aus `active_prefixes`/`inactive_prefixes`, z. B. `type/`), aber nicht in der Taxonomie — ein bloßer Separator genügt nicht (menschliche Labels wie `human-owned` bleiben still), nur Klassifikation, nie Löschgrund (RVW-1188-04) |
| `issue-labels.tracker-metadata-drift` | WARNING | online (3) | Farbe/Beschreibung weichen ab; die Meldung nennt die aufgelöste `source` des Werts |
| `issue-labels.template-literal` | ERROR | offline (4) | Rollen-Template hardcodet ein Label-Literal in Backticks statt eines Platzhalters (`_ROLE_TEMPLATES`, Triage-Labels ausgenommen) |
| `issue-labels.role-placeholder-missing` | ERROR | offline (5) | Issue-erzeugende Rolle trägt einen Pflicht-Platzhalter nicht: `ISSUE_TAXONOMY_TABLE` für alle, zusätzlich `ISSUE_LABEL_MAP` (meta-feedback), `ISSUE_TRIAGE_LABELS` (bug-feature-analyzer), `ISSUE_TITLE_FORMAT`+`ISSUE_LABEL_MAP`+`ISSUE_CLOSING_KEYWORDS` (git) |
| `issue-labels.cardinality` | ERROR | offline (6) | Kardinalitätsverstoß aus `validate_issue_conventions` (aktive Achse ohne Werte, `enabled: true` ohne aktive Achse) |

**Exportierte API:**

| Funktion / Konstante | Signatur | Zweck |
|----------------------|----------|-------|
| `check_issue_labels` | `(root: Path, project_config: dict = None, *, tracker=None) → list[Finding]` | Offline-Regeln 4–6 auf `root` (Templates und Presets kommen aus dem Framework-Checkout); mit `tracker` zusätzlich 1–3; disabled/fehlend ⇒ `[]` |
| `ONLINE_CHECK_IDS` | `tuple[str, ...]` | die drei Online-IDs (Regeln 1–3) — macht den Kontext-Split prüfbar |
| `OFFLINE_CHECK_IDS` | `tuple[str, ...]` | die drei Offline-IDs (Regeln 4–6) |

### `scripts/lib/delegation_syntax.py` & `scripts/lib/bootstrap.py`

**Zweck:** Provider Abstraction Layer (PAL) — syntaktische Isolation generischer Templates.
- `delegation_syntax.py`: `DelegationSyntaxEngine` substituiert `{{PAL_*}}` Platzhalter in provider-native Syntax während der Agent-Generierung. Lädt `config/delegation-syntax.yaml` und `config/provider-capabilities.yaml`.
- `bootstrap.py`: `BootstrapEngine` führt provider-spezifische Registrierungsaktionen aus. Gemini: `define_subagent` Instruktionen in GEMINI.md injizieren. Continue: Agent-Einträge in `.continue/config.yaml` schreiben.

---

## 10. Release Gates — Mechanized Pre-Release Checks (Issue #558)

> **Status:** Vollständig implementiert (Branch feat/issue-558-pre-release-gates)
> **Dokumentation:** `docs/RELEASE_GATES.md` (Vollständige Benutzer- und Entwickler-Dokumentation)
> **Konzept:** Plugin-Architektur für Pre-Release-Checks mit eingebauten Gates und benutzerdefinierten Erweiterungen

### 10.1 Architektur: Dispatcher + Plugin-Verzeichnis

**`hooks/1-generic/pre-release-check.sh` (v2.0.0):**

Reiner Dispatcher ohne Gate-Logik. Führt zur Laufzeit jedes `*.sh`-Script in seinem eigenen `release-gates/`-Unterverzeichnis aus, sammelt Exit-Codes und liefert am Ende Exit 1 bei Fehlschlag, sonst Exit 0.

**Verzeichnisstruktur (Consumer-Projekt nach `sync.py`):**
```
<hooks_dir>/                                    (z.B. .claude/hooks)
  pre-release-check.sh                         (Dispatcher, agent-meta-managed)
  release-gates/
    artifact-freshness.sh                      (eingebaut, agent-meta-managed)
    docker-image-scan.sh                       (eingebaut, agent-meta-managed)
    action-pin-validation.sh                   (eingebaut, agent-meta-managed)
    scenario-suite.sh                          (eingebaut, agent-meta-managed)
    my-project-custom-check.sh                 (projekteigen — sync.py fasst nicht an)
```

**Schlüsselmerkmale:**
- Dispatcher ist namenlos gegenüber Gates (keine Registry, nur Glob + Exec)
- Jedes Gate-Script entscheidet selbst über Aktivierung und Voraussetzungen
- Projekteigene Gates werden via direktes Ablegen in `release-gates/` hinzugefügt (kein Framework-Änderung nötig)
- Gates sind **nicht** native Hook-Events — `pre-release-check.sh` wird explizit vom `release`-Agent aufgerufen (siehe `agents/1-generic/release.md`, Workflow-Schritt "Mechanized pre-release gates")

### 10.2 Die vier eingebauten Gates

**1. `artifact-freshness.sh`**
- Prüft ob generierte Artefakte nach Quelländerungen neu gebaut wurden
- Konfiguriert via `.meta-config/generated-artifacts.yaml` (Projekt-Konsument; Fallback, wenn diese Datei fehlt: `generated-artifacts.yaml` im Projekt-Root)
- Quelle-vs-Artefakt-Vergleich über git-Commit-Timestamps; Dateisystem-mtime nur als Fallback für Pfade ohne git-Historie

**2. `docker-image-scan.sh`**
- Scannt Dockerfile Base-Images mit Trivy auf HIGH/CRITICAL-CVEs
- Voraussetzung: `Dockerfile` vorhanden + `trivy` installiert
- Env-Var `PRE_RELEASE_DOCKERFILE_PATH` zur Pfad-Konfiguration

**3. `action-pin-validation.sh`**
- Prüft ob gepinnte GitHub Actions in `.github/workflows/*.yml` noch auf existierende Refs zeigen
- Verhindert Supply-Chain-Risiken durch gelöschte/rebasierte Tags
- Voraussetzung: `gh` CLI installiert und authentifiziert

**4. `scenario-suite.sh`**
- Läuft den vollständigen Szenario-Katalog (`tests/scenarios/run.sh`, Profil `release`)
- Voraussetzung: agent-meta-Checkout mit `tests/scenarios/run.sh` (`AGENT_META_ROOT`, `.agent-meta/`-Submodul oder Framework-Repo); sonst `[SKIP]`
- Setzt `SCENARIO_PROFILE=release` explizit — `dev` ist kein Release-Beweis

**Plattform-Gate:** `release-migration-test-gate` (bei `platforms: [hacs]` aus
`hooks/2-platform/release-gates/` deployt) ist kein 1-generic-Built-in, steht in keinem
DoD-Preset und fällt auf seinen Script-Header (`enabled_by_default: false`) zurück.

**Graceful Skipping:** Jedes Gate überspringt sich selbst (Exit 0, `[SKIP]`-Log) wenn deaktiviert oder eine Voraussetzung fehlt.

### 10.3 Konfiguration: 3-stufige Auflösung

Zwei unabhängige Gate-Familien: das flache `dod:`-Block / die DoD-Kriterien des `dod-preset`
(`tests-required`, `req-traceability`, …) sind von den Release-Gates getrennt —
`resolve_dod()` schließt `release-gates` aus. Ein `dod:`-Override ändert kein Gate, ein
`release-gates:`-Override ändert kein DoD-Kriterium.

**Ablauf (höchste zu niedrigste Priorität, pro Gate-Key):**

1. **Project Override** — `.meta-config/project.yaml: release-gates:`
   ```yaml
   release-gates:
     artifact-freshness: { enabled: true }
     docker-image-scan: { enabled: true, dockerfile: Dockerfile }
     action-pin-validation: { enabled: false }
     scenario-suite: { enabled: true }
     custom-gate: { enabled: true }          # projekteigenames Gate
   ```
   Pro Key: nicht gelistete Gates fallen auf Stufe 2/3 durch (kein Block-Ersatz).

2. **Preset-Default** — `config/dod-presets.yaml: presets.<dod-preset>.release-gates:`
   - Nur für die 4 eingebauten Gate-Namen definiert (`artifact-freshness`, `docker-image-scan`, `action-pin-validation`, `scenario-suite`)
   - Beispiel `spec-certified` Preset: alle 4 Gates `enabled: true`
   - Andere Presets (rapid-prototyping, standard, etc.): alle 4 Gates `enabled: false`

3. **Gate-Script's `enabled_by_default` Header** — Fallback wenn Name in keiner anderen Quelle vorhanden (z. B. Plattform-Gate `release-migration-test-gate` oder neues Built-in)

**Laufzeit-Override `PRE_RELEASE_GATE_ENABLED`** ist eine separate One-off-Ebene (beim direkten
Script-Aufruf, nicht Teil dieser Konfigurations-Precedence).

**Beispiel-Auflösung:**
- `dod-preset: rapid-prototyping` (alle DoD-Flags aus) + explizite `release-gates` für
  `artifact-freshness`, `docker-image-scan`, `action-pin-validation`: diese drei Gates sind an,
  `scenario-suite` bleibt aus (Preset-Default), DoD-Flags bleiben aus.
- Gate `artifact-freshness` im `spec-driven` Preset: `enabled: false` (Preset-Default)
- Projekt überschreibt: `release-gates.artifact-freshness.enabled: true` → Effektiv `true`
- Andere Gates der gleichen Quelle bleiben auf ihrem Preset-Default

### 10.4 Integration in Scripts

**`scripts/lib/dod.py::resolve_release_gates()` (neu)**

```python
def resolve_release_gates(config: dict, agent_meta_root: Path) -> dict[str, bool]:
    """Resolve enabled/disabled defaults for release-gate scripts.
    
    Returns: dict[gate_name] → bool
    """
```

Führt die 3-stufige Auflösung durch, wird von `sync.py` aufgerufen.

**`scripts/lib/hooks.py::sync_release_gates()` (neu)**

```python
def sync_release_gates(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    log: SyncLog,
    dry_run: bool,
    provider: str = "Claude",
    provider_config: dict | None = None,
    release_gates_resolved: dict | None = None,
) -> None:
```

Kopiert die 4 eingebauten Gate-Scripts aus `hooks/1-generic/release-gates/` nach `<hooks_dir>/release-gates/`, mit Platzhalter-Substitution:
- Sync-Zeit-Platzhalter `{{RELEASE_GATE_ENABLED_DEFAULT}}` wird mit Preset-Default ersetzt (keine One-off-Override, sondern Fallback)
- Projekteigene Gates (nicht in `.agent-meta-managed`) werden nie angefasst

**Integration in `scripts/sync.py`:**
- `resolve_release_gates()` aufgerufen nach `resolve_dod()`
- Ergebnis via `release_gates_resolved` an `sync_release_gates()` übergeben
- Nur für Provider mit `has_hooks: true` durchgeführt (Claude, Codex, Gemini; Mammouth ohne Hook-Surface seit #1417)

### 10.5 Release-Agent Integration

**`agents/1-generic/release.md` (v1.5.0 → v1.6.0)**

Neuer Workflow-Schritt vor Tag/Push:

```
0. Mechanized pre-release gates
   └─> Wenn .claude/hooks/pre-release-check.sh existiert:
       - Ausführung per Bash
       - Exit ≠ 0 → Release blockiert, fehlgeschlagene Gates auflisten
       - Exit 0 → Release fortsetzt
```

Falls Hook fehlt (Provider ohne Hook-Support oder noch nicht synced): Schritt wird übersprungen (rein additiv).

### 10.6 Konfiguration in `config/dod-presets.yaml`

**Struktur (neu):**

```yaml
presets:
  full:
    release-gates:
      artifact-freshness: false
      docker-image-scan: false
      action-pin-validation: false
      scenario-suite: false
  standard:
    release-gates:
      artifact-freshness: false
      docker-image-scan: false
      action-pin-validation: false
      scenario-suite: false
  spec-certified:
    release-gates:
      artifact-freshness: true    # Strenge QA-Anforderung
      docker-image-scan: true
      action-pin-validation: true
      scenario-suite: true
  rapid-prototyping:
    release-gates:
      artifact-freshness: false
      docker-image-scan: false
      action-pin-validation: false
      scenario-suite: false
  # ... weitere Presets
```

Alle Presets enthalten explizit ein `release-gates:` Feld (leere oder gefüllte Defaults), so dass `resolve_release_gates()` deterministisch arbeitet. Top-Level `release-gates:` in `project.yaml` überschreibt pro Gate-Key und ist unabhängig vom flachen `dod:`-Block; nicht gelistete Keys fallen auf diese Preset-Defaults durch.

### 10.7 One-Off-Override per Umgebungsvariable

Jedes eingebaute Gate-Script liest `PRE_RELEASE_GATE_ENABLED` zur Laufzeit:

```bash
PRE_RELEASE_GATE_ENABLED=true bash .claude/hooks/release-gates/docker-image-scan.sh
```

Nur wirksam für direktes Script-Aufrufen, nicht beim Dispatcher-Aufruf.

### 10.8 Projekteigene Gates schreiben

Minimal-Beispiel (`.claude/hooks/release-gates/no-todo-in-changelog.sh`):

```bash
#!/bin/bash
set -u
cd "${PROJECT_ROOT:-$PWD}" || exit 1

if [ -f CHANGELOG.md ] && grep -q "TODO" CHANGELOG.md; then
  echo "[FAIL] no-todo-in-changelog: CHANGELOG.md enthält noch TODO-Marker"
  exit 1
fi
echo "[INFO] no-todo-in-changelog: OK"
exit 0
```

**Vertrag für alle Gate-Scripts:**
- Exit `0` = bestanden oder übersprungen
- Exit ungleich `0` = fehlgeschlagen, blockiert Release
- Eigenständig lauffähig (`bash release-gates/mein-check.sh`)
- Metadata-Header (optional für projekteigene Gates)
- Env-Var `PRE_RELEASE_GATE_ENABLED` respektieren (optional)

**Keine Sync-Zeit-Injektion** — projekteigene Gates sind statisch, `{{RELEASE_GATE_ENABLED_DEFAULT}}` funktioniert nur bei eingebauten Gates.

### 10.9 Referenzen

- **Vollständige Dokumentation:** `docs/RELEASE_GATES.md` (Deutsch)
  - Architektür-Überblick
  - Alle 4 Gate-Implementierungen im Detail (+ Plattform-Gate `release-migration-test-gate`)
  - Konfiguration & Precedence
  - 2 komplette Anwendungsbeispiele (Django+Docker, Next.js+CDN)
  - Manuelles Testen
- **Template-Repository:** Diese Repo (`agent-meta`)
- **Konzept-Issue:** GitHub #558

---

## 11. Provider Abstraction Layer (PAL)

Der Provider Abstraction Layer (PAL) isoliert generische Agent-Templates von provider-spezifischer Delegationssyntax. Er verhindert "Syntax Leaks" und handhabt provider-spezifische Bootstrap-Mechanismen.

### 10.1 `config/delegation-syntax.yaml` — Provider-Delegation Syntax Registry

**Zweck:** Registry die abstrakte `{{PAL_*}}` Platzhalter auf provider-native Delegationssyntax mappt. Neu: Laufzeit-Platzhalter verwenden `<angle-brackets>` statt `{{}}` um LLM-Verwirrung bei Template-Substitution zu vermeiden.

**Root-Cause Bug (Issue #277):** LLM bei Runtime interpretierten `{{agent}}`/`{{task}}`/`{{calls}}`/`{{foreground}}`/`{{background}}` als ungelöste sync.py-Platzhalter → weigerte sich zu delegieren. **Fix:** Umgestellt auf `<angle-brackets>` — die LLM konkret mit Agenten-Namen und Task-Text füllt.

**Struktur:**
```yaml
delegation_syntax:
  <Provider>:
    delegate: '<native syntax mit <ziel-agent> und <vollständiger-task-text>>'
    fanout: '<parallel execution instruction>'
    parallel_group: '<mixed agent parallel instruction>'
    fallback: '<fallback instruction>'
    bootstrap: 'file-based | api-based | config-based'
    tool_preamble: true | false
    handoff: '<A2A-Envelope-Instruktion mit <quelle> <ziel> <schema-uri>>'
```

**PAL-Platzhalter-Mapping (Compile-Zeit):**

| PAL-Platzhalter | YAML-Key | Laufzeit-Form | Bedeutung |
|-----------------|----------|---------------|-----------|
| `{{PAL_DELEGATE}}` | `delegate` | `<ziel-agent>`, `<vollständiger-task-text>` | Native Agent-Delegationssyntax |
| `{{PAL_FANOUT}}` | `fanout` | `<agent_1>`, `<task_1>`, `<agent_2>`, `<task_2>` | Parallele Ausführung gleicher Agenten |
| `{{PAL_PARALLEL_GROUP}}` | `parallel_group` | `<fg_agent>`, `<fg_task>`, `<bg_agent>`, `<bg_task>` | Parallele Ausführung verschiedener Agenten |
| `{{PAL_FALLBACK}}` | `fallback` | `<task>` | Fallback bei nicht verfügbaren Tool-Calls |
| `{{PAL_HANDOFF}}` | `handoff` | `<quelle>`, `<ziel>`, `<schema-uri>`, `<parent-HOFF>` | A2A-Envelope-Strukturierung |
| `{{PAL_TOOL_PREAMBLE}}` | `tool_preamble` | — | Tool-Auflistung im Agent-Template |

**Kritische Änderung v2 (2026-06-12):**
- Alte Syntax: `{{agent}}`, `{{task}}` → Verwirrung bei LLM
- Neue Syntax: `<agent>`, `<task>` → LLM erkennt korrekt als Platzhalter für Laufzeit-Substitution

### 10.2 `config/provider-capabilities.yaml`

**Zweck:** Capability Matrix — dokumentiert welche Features jeder Provider unterstützt.

**Capability-Flags:**

| Flag | Typ | Bedeutung |
|------|-----|-----------|
| `subagent_dispatch` | boolean | Native Subagent-Dispatch-Tools verfügbar |
| `parallel_execution` | boolean | Parallele Subagent-Ausführung möglich |
| `file_based_agents` | boolean | Agenten werden aus Dateien automatisch geladen |
| `text_mentions` | boolean | `@agent` Text-Mentions als Dispatch |
| `hooks` | boolean | Git-Hook-Integration unterstützt |
| `commands` | boolean | Provider erhält die generierten Slash-Commands aus `commands/*.md`; Gate in `scripts/lib/commands.py::sync_commands_for_provider()` — ein nicht unterstützter Provider erhält eine explizite "not supported"-Info-Zeile statt des früheren stillen `return`; ein Provider, der Support deklariert aber keine `commands_dir` hat, bricht hart ab (#735/#743). Belegung: Claude/Gemini/Opencode/Continue `true`; Copilot/Mammouth/Codex/ZCode/KimiCode explizit `false` (verifizierte Aussage "keine Command-Oberfläche"); alle 9 Provider tragen den Key explizit |
| `native_agent_tools` | string[] | Namen der nativen Agent-Tools |
| `bootstrap_required` | boolean | Session-Bootstrap erforderlich |
| `fanout_mechanism` | enum | FANOUT/PARALLEL_GROUP-Dispatch-Mechanismus: `native-batch` \| `tool-mediated` \| `swarm` \| `background-report` \| `sequential-fallback` (#265; `background-report` = #1426, OpenCode v2.4.2: paralleler Dispatch, Report-basierte Collection; konservativ verifiziert — unverified paralleler Contract → `sequential-fallback`) |
| `barrier_collect` | boolean | Ergebnisse arrive an einem echten Barrier als Tool-Daten — muss `expects_barrier_collect(mechanism)` entsprechen: `false` bei `sequential-fallback` UND `background-report` (#265/#1426) |

### 10.3 `config/provider-bootstrap.yaml`

**Zweck:** Definiert Registrierungsmechanismus pro Provider.

**Mechanismen:**

| Mechanismus | Provider | Aktion |
|-------------|----------|--------|
| `file-based` | Claude, Opencode, Copilot | `none` — Auto-Discovery |
| `api-based` | Gemini | `inject-bootstrap-instructions` in GEMINI.md |
| `config-based` | Continue | `update-config` in `.continue/config.yaml` |

### 10.4 `scripts/lib/delegation_syntax.py`

**Klasse:** `DelegationSyntaxEngine`

**Exportierte API:**

| Methode | Signatur | Zweck |
|---------|----------|-------|
| `__init__` | `(config_dir: Path \| None) → None` | Initialisiert mit Config-Verzeichnis |
| `syntax_registry` | property → `dict` | Lädt `delegation-syntax.yaml` (lazy, cached) |
| `capabilities_registry` | property → `dict` | Lädt `provider-capabilities.yaml` (lazy, cached) |
| `get_syntax` | `(provider: str) → dict` | Syntax-Map für Provider |
| `get_capabilities` | `(provider: str) → dict` | Capabilities für Provider |
| `apply` | `(content: str, provider: str) → str` | Substituiert `{{PAL_*}}` in Template-Content |
| `needs_bootstrap` | `(provider: str) → bool` | Prüft ob Bootstrap erforderlich |
| `has_native_subagent_dispatch` | `(provider: str) → bool` | Native Dispatch verfügbar? |
| `has_file_based_agents` | `(provider: str) → bool` | File-based Agent-Discovery? |
| `get_fanout_mechanism` | `(provider: str) → str \| None` | `fanout_mechanism`-Key des Providers (#265) — fail-closed validiert gegen `FANOUT_MECHANISMS` (unbekannter Key → `ValueError`) |
| `has_async_fanout` | `(provider: str) → bool` | Parallel-Mechanismus (nicht `sequential-fallback`)? |
| `get_barrier_collect` | `(provider: str) → bool` | `barrier_collect`-Key des Providers (deklarierter Wert; Erwartung pro Mechanismus in `expects_barrier_collect()`) |
| `has_async_fanout_mechanism` / `expects_barrier_collect` | `(mechanism: str \| None) → bool` | Pure Prädikate über den Mechanismus-Key (Single Source of Truth). `expects_barrier_collect()` liest `_BARRIER_EXPECTATION` (exhaustiv über `FANOUT_MECHANISMS`); `background-report` ⇒ async, aber kein Barrier — #1426. Fail-loud: ein Mechanismus ohne expliziten Eintrag → `ValueError` (nie ein stiller Default); `None`/unbekannter Provider-Key bleibt fail-closed `False` |

**PLACEHOLDERS-Mapping (Klassenkonstante):**
```python
PLACEHOLDERS = {
    "PAL_DELEGATE": "delegate",
    "PAL_FANOUT": "fanout",
    "PAL_PARALLEL_GROUP": "parallel_group",
    "PAL_FALLBACK": "fallback",
    "PAL_HANDOFF": "handoff",
    "PAL_TOOL_PREAMBLE": "tool_preamble",
}
```

**Flow (überarbeitete Reihenfolge nach Issue #284-286):**
```
1. Template wird eingelsen, Platzhalter identifiziert
2. {{#if PAL_*}}-Blöcke werden ZUERST evaluiert (VOR strip_inactive_conditional_blocks)
   → behebt Bug wo inaktive PAL-Blöcke fälschlicherweise entfernt wurden
3. _compose_agent() ruft DelegationSyntaxEngine.apply(content, provider) auf
4. Engine lädt delegation-syntax.yaml (lazy, einmalig)
5. Für jeden PAL-Platzhalter: Regex-Substitution mit provider-spezifischer Syntax
6. Verbleibende {{PAL_*}} Placeholder werden entfernt (no-op für diesen Provider)
7. PAL_PREFIX: Marker-Zeilen werden entfernt
8. Return: bereinigter Content mit nativer Provider-Syntax
```

### 10.5 `scripts/lib/bootstrap.py`

**Klasse:** `BootstrapEngine`

**Exportierte API:**

| Methode | Signatur | Zweck |
|---------|----------|-------|
| `__init__` | `(config_dir: Path \| None) → None` | Initialisiert mit Config-Verzeichnis |
| `bootstrap_registry` | property → `dict` | Lädt `provider-bootstrap.yaml` (lazy, cached) |
| `get_bootstrap_config` | `(provider: str) → dict` | Bootstrap-Konfiguration für Provider |
| `run_bootstrap` | `(provider, agents_dir, project_root) → dict` | Führt provider-spezifischen Bootstrap aus |
| `generate_gemini_bootstrap_instructions` | `(agents_dir: Path) → str` | Generiert lesbare Bootstrap-Instruktionen für GEMINI.md |

**Bootstrap-Mechanismen:**

| Mechanismus | Methode | Beschreibung |
|-------------|---------|-------------|
| `api-based` | `_bootstrap_api_based()` | Liest Agent-Dateien, extrahiert Descriptions, generiert define_subagent Calls |
| `config-based` | `_bootstrap_config_based()` | Trägt Agenten in `.continue/config.yaml` ein (managed block mit Markern) |
| `none` | — | Skip — file-based Provider benötigen keinen Bootstrap |

**Flow für Gemini:**
```
1. BootstrapEngine.generate_gemini_bootstrap_instructions(agents_dir)
2. Liest alle .md-Dateien aus .gemini/agents/
3. Extrahiert description aus Frontmatter jeder Datei
4. Generiert Schritt-für-Schritt Instruktionen (Session-Start Pflicht)
5. _inject_gemini_bootstrap() injiziert in GEMINI.md (managed block)
```

**Flow für Continue:**
```
1. BootstrapEngine.run_bootstrap(provider, agents_dir, project_root)
2. Liest alle .md-Dateien aus .continue/agents/
3. Öffnet .continue/config.yaml
4. Findet/erstellt managed block (agent-meta:managed-agents-begin/end)
5. Schreibt Agent-Einträge (name + prompt-Pfad)
6. Nur bei Änderungen → Datei wird aktualisiert
```

### 10.6 `templates/bootstrap/gemini-session-bootstrap.md`

**Zweck:** Bootstrap-Template für Gemini/Antigravity Session-Start.

**Inhalt:**
- Erklärung warum Bootstrap nötig ist (keine dateibasierte Registry)
- 4-Schritte-Workflow: Dateien einlesen → define_subagent → Orchestrator zuerst → Anfragen bearbeiten
- Hinweise: Ephemere Registrierung, Version-Abhängigkeit von sync.py, Konsequenzen ohne Bootstrap

### 10.7 `scripts/lib/context.py` — Provider-Kontext-Management (Phase 5 Refactoring)

**Zweck:** Erzeugen und Aktualisieren von provider-spezifischen Context-Dateien (CLAUDE.md, GEMINI.md, AGENTS.md, .continue/rules/project-context.md), Settings-Dateien und `.gitignore`-Managed-Blöcken.

**Capability-Driven Dispatch (`sync_context_for_provider()`):**

Die Dispatch-Logik verwendet die `capabilities`-Matrix aus `config/ai-providers.yaml` statt hartkodierter Provider-Namen:

| Capability | Strategie | Betroffene Provider |
|------------|-----------|-------------------|
| `context-embedded-rules` | Opencode-Strategie: Regeln in AGENTS.md managed block | Opencode |
| `provider == "Continue"` | Continue-Strategie: project-context.md + config.yaml comment block | Continue |
| `context-managed-block` | Generische HTML-Managed-Block-Strategie | Claude, Gemini |

**Neue Initialisierungs-Funktionen (v0.66.0, provider-config-getrieben):**

| Funktion | Signatur | Zweck |
|----------|----------|-------|
| `init_settings_json()` | `(agent_meta_root, project_root, log, dry_run, providers, provider_config, variables)` | Erstellt committed Settings-Dateien für alle aktiven Provider aus deren `settings_template` |
| `init_settings_local_json()` | `(agent_meta_root, project_root, log, dry_run, providers, provider_config, variables)` | Erstellt lokale/persönliche Settings-Dateien aus `settings_local_template` (gitignored) |
| `only_variables()` | `(project_root, variables, log, dry_run, providers, provider_config, config=None, agent_meta_root=None)` | Rendert den statischen Teil bestehender Context-Dateien mit den aktuellen Variablen neu (Managed-Block bleibt unverändert) und substituiert offene `{{VARIABLE}}`-Platzhalter; Agenten werden nicht regeneriert (Issue #806) |
| `ensure_gitignore_entries()` | `(project_root, log, dry_run, gitignore_entries, exact_entries)` | Stellt agent-meta Managed-Block in `.gitignore` sicher (additiv oder exakt) |

**Provider-Eigenschaften (`_init_provider_settings_json()`):**
- Liest `settings_file` und `settings_template` aus `config/ai-providers.yaml`
- Template-Substitution via `substitute()` — Variablen werden eingesetzt
- Fallback auf minimales JSON/YAML-Skelett wenn Template fehlt

### 10.8 Integration in `scripts/lib/agents.py`

**Stelle:** `_compose_agent()` Funktion, Zeile ~1082

```python
# Apply PAL delegation syntax per provider (Issue #277)
from .delegation_syntax import DelegationSyntaxEngine
pal_engine = DelegationSyntaxEngine(config_dir=agent_meta_root / "config")
content = pal_engine.apply(content, provider)
```

**Stelle:** `sync_agents_for_provider()`, nach Agent-Generierung

```python
_inject_gemini_bootstrap(provider, target_dir, ...)  # Gemini: GEMINI.md
BootstrapEngine.run_bootstrap(...)                    # Continue: config.yaml
```

---

---

## 12. A2A-Handoff-Protokoll

> **Status:** Vollständig implementiert (Phasen 1–4) — 22 Dateien, 818 Zeilen
> **Basiert auf:** [GitHub Issue #212](https://github.com/Popoboxxo/agent-meta/issues/212) — W3C ANP White Paper
> **Dokument:** `docs/concepts/a2a-handoff-protocol.md`
> **Analyse:** `docs/concepts/archive/2026-06-a2a-best-practice-analysis.md`

### 11.1 Prinzip: A2A als EINZIGES Format

**A2A-Envelopes sind das einzige Format für Agent-zu-Agent-Daten.** Natural-Language-Prompts zwischen Agenten werden vollständig durch strukturierte Envelopes ersetzt. Dies eliminiert Context Loss, ermöglicht deterministische Validierung und schafft lückenloses Supersession-Tracking.

Ausnahme: Continue/Copilot (`structured_handoff: false`) erhalten einen YAML-Text-Block statt JSON — identisches Konzept, anderes Transport-Format.

### 11.2 Kernkonzepte

| Konzept | Beschreibung |
|---------|-------------|
| **A2A-Envelope** | Standardisierter JSON-Wrapper mit Metadaten — das **einzige** Austauschformat |
| **TaskSpec** | Universelles Kern-Payload-Schema für 60-80% aller Delegationen (kurze Feldnamen) |
| **Extensions** | 4 domain-spezifische Erweiterungen zu TaskSpec (Ideation, Design, API, Review) |
| **compact_mode** | Envelope-Flag: `true` = kurze Payload-Namen (Token-sparend), `false` = lesbare Namen |
| **Supersession** | Version-Tracking mit `history[]`-Array für vollständige Revisionsketten |
| **Contract** | Jede Route deklariert Schema + Extension + compact_mode in der Routing-Tabelle |
| **Delegation Gates** | Anti-Re-Delegation: `delegation_depth` (konfigurierbar via `project.yaml`, Default 10), Self-Handoff-Verbot (`source_agent ≠ target_agent`), T-Size-Limit, Re-Delegation-Detection — 4 Hard-Reject-Gates in `rules/1-generic/a2a-delegation-gates.md` |

### 11.3 A2A vs. viz-Debug — Separate Konzepte

Das A2A-Protokoll und der viz-Handshake sind **separate Systeme** mit loser Kopplung:

| Ebene | System | ID | Default | Token-Kosten |
|-------|--------|-----|---------|-------------|
| **Data Contract Layer** | A2A-Envelope | `handoff_id` | **Immer aktiv** | Envelope-Overhead (~60 Tokens) |
| **Operational Layer** | viz-Handshake | `viz_task_id` | Aktiv (basic) | 0 (MCP-basiert) |
| **Debug-Ebene** | viz A2A-Events | `viz_task_id` | **AUS** (`viz.debug: false`) | 0 Tokens |

**Lose Kopplung via `trace_context.viz_task_id`** — das einzige Feld das beide Systeme verbindet. Der A2A-Envelope funktioniert vollständig ohne viz, und viz funktioniert ohne A2A.

### 11.4 Schema-Strategie: 1 Core + 4 Extensions + 1 SE

```
schemas/handoffs/
├── task-spec.schema.json              ← Core (60-80% Abdeckung)
├── ext/
│   ├── ideation-extension.schema.json  ← ideation → requirements
│   ├── design-extension.schema.json    ← ui-ux-designer → developer
│   ├── api-extension.schema.json       ← api-specialist → developer
│   └── review-extension.schema.json    ← code-reviewer → developer
└── (se-decomposition.schema.json)      ← SE-Kaskade (existierend, unverändert)
```

Reduziert die Schema-Anzahl von 19 auf 6 (84% Routen-Abdeckung mit Core + Extensions).

### 11.5 Orchestrator als Envelope-Fabrik

Der Orchestrator ist der primäre Envelope-Produzent:

| Orchestrator-Funktion | A2A-Rolle |
|-----------------------|-----------|
| Intent-Routing | Bestimmt `target_agent` + `schema_ref` + `compact_mode` aus Routing-Tabelle |
| FANOUT | Produziert N parallele Envelopes mit gemeinsamem `trace_context.trace_id` |
| BARRIER | Konsumiert Response-Envelopes, aggregiert Ergebnisse |
| PIPELINE | Verkettet Envelopes via `trace_parent` |
| REPEAT_UNTIL | Managed Supersession-Ketten via `supersession.history[]` |

### 11.6 Provider-Matrix: Transport-Format

| Provider | structured_handoff | handoff_format | Envelope-Transport |
|----------|-------------------|----------------|-------------------|
| Claude | `true` | `json` | JSON im Task-Tool-Prompt |
| Opencode | `true` | `json` | JSON im task()-Prompt |
| Gemini | `true` | `json` | JSON im define_subagent-Prompt |
| Continue | `false` | `yaml_text_block` | YAML-Block im Prompt-Text |
| Copilot | `false` | `yaml_text_block` | YAML-Block im Prompt-Text |

### 11.7 Token-Budget & Optimierungen

| Optimierung | Ersparnis | Status |
|-------------|-----------|--------|
| Kurze Payload-Feldnamen (TaskSpec + Extensions) | 20–50 Tokens/Handoff | ✓ Umgesetzt |
| `schema_ref` optional (implizit aus Route) | ~20 Tokens | ✓ Im Schema |
| `protocol_version` default = aktuell | ~9 Tokens | ✓ Konvention |
| `compact_mode`-Flag zur Steuerung | — (schaltet #1) | ✓ Im Envelope |
| viz.debug: false (default) | 30 Tokens/Handoff | ✓ In Config |

### 11.8 Betroffene Artefakte

| Artefakt | Änderung | Status |
|----------|----------|--------|
| `schemas/a2a-handoff.schema.json` | Envelope: `batch`, `retry_count`, `requires_human_approval`, `negotiated_format`, `supersession.history[]`, `delegation_depth` (required, max 50) | ✓ Phase 1 (erweitert) |
| `schemas/handoffs/task-spec.schema.json` | Universelles Kern-Payload (NEU) — kurze Feldnamen | ✓ Phase 1 |
| `schemas/handoffs/ext/*.schema.json` | 4 Extensions (NEU): Ideation, Design, API, Review | ✓ Phase 1 |
| `schemas/se-decomposition.schema.json` | **Unverändert** — in Envelope eingebettet | — |
| `schemas/se-orchestrator.schema.json` | **Unverändert** — in Envelope eingebettet | — |
| `.meta-config/project.yaml` | `orchestrator.handoff`-Block + `viz.debug` + `viz.a2a_events` | ✓ Phase 1 |
| `docs/concepts/a2a-handoff-protocol.md` | Implementation-nahes Konzept (v2.0, 872 Zeilen) | ✓ Phase 1 |
| `docs/CODEBASE_OVERVIEW.md` | Abschnitte 5 + 10 aktualisiert | ✓ Phase 1 |
| `rules/1-generic/a2a-delegation-gates.md` | Anti-Re-Delegation Gates: Self-Handoff-Verbot, Tiefenlimit, T-Size-Limit, Re-Delegation-Detection | ✓ Phase 4 (erweitert) |
| `config/delegation-syntax.yaml` | `handoff:`-Block für alle 5 Provider (JSON + YAML-Fallback) | ✓ Phase 2 |
| `config/provider-capabilities.yaml` | `structured_handoff` + `handoff_format` + `handoff_envelope_support` Flags | ✓ Phase 2 |
| `scripts/lib/delegation_syntax.py` | `PLACEHOLDERS` um `PAL_HANDOFF` erweitert | ✓ Phase 2 |
| `config/role-defaults.yaml` | 16 Rollen-Contracts: `input_contracts`, `output_contract`, `input_schema`, `output_schema`, `target_roles` | ✓ Phase 3 |
| `agents/1-generic/orchestrator.md` | Handoff-Routing-Tabelle + Envelope-Fabrik + Supersession-Tracking | ✓ Phase 3 |
| `agents/1-generic/ideation.md` | Envelope-basierte Handoffs | ✓ Phase 3 |
| `agents/1-generic/feature.md` | A2A-Handoff-Integration | ✓ Phase 3 |
| `agents/1-generic/developer.md` | A2A-Envelope-Consumer | ✓ Phase 3 |
| `agents/1-generic/se-*.md` | Envelope-basierte Handoffs in SE-Kaskade (6 Agenten) | ✓ Phase 3 |
| `scripts/lib/viz.py` | A2A-Events in `inject_viz_prompt_block()` hinter `viz.debug`-Flag | ✓ Phase 4 |

### 11.9 Roadmap

| Phase | Inhalt | Status |
|-------|--------|--------|
| 1 — Konzept + Schemas | Core-Schema + 4 Extensions + Envelope-Anpassungen + Config + Doku | ✓ Abgeschlossen |
| 2 — Provider-Capabilities | `{{PAL_HANDOFF}}`-Platzhalter + `structured_handoff`-Flags + delegation-syntax.yaml | ✓ Abgeschlossen |
| 3 — Agent-Updates | Orchestrator-Envelope-Fabrik + handoff-Contracts + ideation, feature, developer, SE-Agenten | ✓ Abgeschlossen |
| 4 — MCP & Tooling | MCP-Tools (resolve-handoff-schema, validate-handoff, resolve-handoff) + viz-Integration | ✓ Abgeschlossen |

### 11.10 Handoff-Contracts in `config/role-defaults.yaml`

16 Rollen deklarieren A2A-Handoff-Contracts in ihrer `handoff:`-Sektion:

| Rolle | input_contracts | output_contract | target_roles | output_schema |
|-------|----------------|-----------------|--------------|---------------|
| **orchestrator** | — | `task-spec-v1` | — | — |
| **developer** | `task-spec-v1` | `dev-result-v1` | — | — |
| **requirements** | `ideation-output-v1, task-spec-v1` | `req-output-v1` | developer, tester | — |
| **ideation** | — | `ideation-output-v1` | requirements | `ext/ideation-extension.schema.json` |
| **feature** | `task-spec-v1` | `feature-result-v1` | — | — |
| **tester** | `task-spec-v1, req-output-v1` | `test-result-v1` | — | — |
| **validator** | `task-spec-v1, dev-result-v1` | — | — | `a2a-handoff.schema.json` |
| **code-reviewer** | `dev-result-v1` | `review-output-v1` | developer | `ext/review-extension.schema.json` |
| **ui-ux-designer** | — | `design-spec-v1` | developer | `ext/design-extension.schema.json` |
| **api-specialist** | — | `api-spec-v1` | developer | `ext/api-extension.schema.json` |
| **se-requirements** | `task-spec-v1` | `se-req-output-v1` | se-critic | — |
| **se-architect** | `task-spec-v1` | `se-arch-output-v1` | se-critic | `se-decomposition.schema.json` |
| **se-critic** | `se-arch-output-v1` | `critic-result-v1` | se-architect, se-interface-mgr | — |
| **se-interface-mgr** | `critic-result-v1` | `interface-result-v1` | se-termination | — |
| **se-termination** | `interface-result-v1` | `termination-result-v1` | — | — |

Die `input_schema`- und `output_schema`-Felder referenzieren JSON-Schemas für optionale Schema-Validierung vor/nach Delegation. `target_roles` deklariert die typischen Empfänger — der Orchestrator nutzt dies für dynamisches Routing.

---


## 13. Singleton-Orchestrator-Guard

**Eingeführt:** v0.65.1 (2026-06-30) — Branch `feat/orchestrator-singleton-guard`
**Session-Fix:** 2026-07-01 (Commit 139eab7) — HITL-Gate-Deadlock behoben

**Problem:** 
1. Opencode-Worker-Agents konnten mehrere Orchestrator-Instanzen spawnen → Routing-Konflikte.
2. HITL-Gates ("Destruktive Aktionen IMMER bestätigen") machten User-Freigaben via main_chat ungültig → Endlos-Bestätigungsschleife.

**Lösung:**
- Body-Constraint-Injection in alle Worker-Agenten + Gate #5 in A2A-Delegation-Gates
- main_chat als legitimer User-Proxy etabliert — seine relayten Freigaben zählen

### 13.1 Durchsetzungs-Mechanismus

| Schicht | Datei | Mechanismus |
|---------|-------|-------------|
| Gate #5 (Doku) | `rules/1-generic/a2a-delegation-gates.md` | HARD REJECT bei `subagent_type="orchestrator"` durch Worker |
| Body-Constraint | `scripts/lib/agents.py` (sync) | `SINGLETON_CONSTRAINT_BLOCK` wird in alle Worker-Agenten injiziert |
| Orchestrator-Doku | `agents/1-generic/orchestrator.md` | Singleton-Regel in `<persona>` + Bullet in Anti-Recursion-Sektion |
| Projekt-Hinweis | `CLAUDE.md` | Singleton-Regel nach Rollen-Tabelle |
| HITL-Gate-Fix | `agents/1-generic/orchestrator.md` | main_chat als User-Proxy: "seine Anweisungen und relayten Freigaben tragen User-Autorität" |

### 13.2 Singleton-Regel

> **Wer den `orchestrator` spawnen darf, hängt von `orchestrator.topology` und `orchestrator.mode` ab.**
> Unter `mode: main-chat` gibt es **gar keinen** Orchestrator-Agenten (POS-1): der `main_chat`
> übernimmt Router- und Worker-Rolle selbst. Unter `subagent`/`hybrid` spawnt ihn der `main_chat`
> (POS-2); unter `primary` **ist** der Orchestrator der Session-Einstieg (POS-3).
> Beide Opencode-Positionen sind first-class: POS-2 (`strict × subagent`) ist die Empfehlung,
> POS-3 (`strict × primary`) die **optionale** Session-Einstiegs-Variante.
> Worker-Agents (`delegation_depth >= 2`) dürfen `task(subagent_type="orchestrator", ...)` NIEMALS aufrufen.

### 13.3 HITL-Gate-Deadlock-Fix (Session 2026-07-01)

**Problem:** Orchestrator-Dokumentation sagte "Destruktive Aktionen IMMER bestätigen — auch bei explizitem Befehl". Das machte relayten User-Freigaben durch main_chat ungültig → User hatte keinen direkten Kanal zum Orchestrator, nur indirekt via main_chat → Deadlock.

**Lösung:** Orchestrator erkennt main_chat als User-Proxy an:
- main_chat ist der autorisierte User-Vertreter
- main_chat Anweisungen ("mach jetzt") zählen als gültige Freigabe
- Orchestrator warnt für destruktive Ops TROTZDEM, respektiert aber main_chat-Freigabe
- Schutzwirkung bleibt (Agenten-to-Agenten Freigaben sind weiter ungültig)

- `agents/1-generic/orchestrator.md`: "<persona>"-Block nennt main_chat explizit

Konzept: `docs/concepts/active/singleton-orchestrator-architecture.md`

---

## 14. Knowledge Engine

**Eingeführt:** v0.82.0 (2026-07-24) — Branch `main` (gemergt aus `feat/knowledge-engine-phase-abc`)
**Status:** Vollständig implementiert, Phase A (Scaffolding) + B (Agenten + Routing) + C (AdminUI) abgeschlossen.

Die Knowledge Engine ist ein **optional per Schalter aktivierbares Wissensmanagement-System**, das Karpathys LLM-Wiki-Pattern und Googles Open Knowledge Format (OKF v0.1) fusioniert. Die Engine liefert **7 spezialisierte Agenten** aus, die von der Erstmigration bis zur täglichen Wissens-Pflege spezialisierte Arbeiten übernehmen.

**Designprinzipien:**
- **Zero-Overhead-Garantie:** Agenten werden nur generiert wenn der Schalter aktiv ist (analog SE-Kaskade)
- **Zwei bewusste Abweichungen vom Konzept-Dokument:**
  - Templates `knowledge-index.template.md`/`knowledge-log.template.md` existieren NICHT als Dateien — Inhalte werden zur Laufzeit in `scripts/lib/knowledge.py` generiert (Funktionen `generate_initial_index()` / `generate_initial_log()`)
  - `config/knowledge-presets.yaml` existiert NICHT — 6 Domain-Presets liegen **inline** als JavaScript-Objekt `const PRESETS = {...}` in `docs/ui/admin-ui.html`
- **Framework-Integration:** Realisiert in allen 22 bestehenden Framework-Mechanismen (DoD, Orchestrator-Routing, Hooks, MCP, Lifecycle-Tasks, etc.)

### 14.1 Die 7 Agenten

**Agenten-Rollen (neu in `agents/1-generic/`):**

| Datei | Version | Tier | Beschreibung |
|-------|---------|------|-------------|
| `knowledge-curator.md` | 1.0.0 | balanced | Überwacht Knowledge-Bundle-Gesundheit: Findung von Widersprüchen, veralteten Claims, Orphan-Seiten, fehlenden Concepts. Integration in Lint-Workflows. |
| `knowledge-ingestor.md` | 1.0.0 | balanced | Migriert externe Quellen (Artikel, Papiere, Bilder, Daten) in Bundle-Struktur: Summary schreiben, Entity-/Concept-/Topic-Seiten aktualisieren, Index/Log pflegen. |
| `knowledge-querier.md` | 1.0.0 | balanced | Antwortet auf Fragen durch Index-Navigieren, Seiten-Drilling, Synthese mit Citations. **File-Back:** Gute Antworten werden als neue Wiki-Seiten abgelegt (Wissen compoundiert). |
| `knowledge-linter.md` | 1.0.0 | fast | Automatisierte Formatkontrolle: Frontmatter-Validierung, Dead Links, Markdown-Syntax, OKF-Konformität. Schnelle asynchrone Checks, kein LLM-Reasoning. |
| `knowledge-indexer.md` | 1.0.0 | fast | Generiert/aktualisiert `index.md` und `log.md` in OKF-Format. Parsinglogik via `grep "^## \["` für chronologische Einträge. |
| `knowledge-gardener.md` | 1.0.0 | balanced | Proaktive Wartung: Obsolete Seiten archivieren, Konzept-Verzeichnung erweitern, Verlinkung optimieren, periodische Knowledge-Kompression. |
| `knowledge-migrator.md` | 1.0.0 | balanced | Basis-Initialisierer: Neue Bundle-Struktur scaffolden, Bestands-Wikis migrieren (z.B. Obsidian → OKF), Domänen-Concept-Types definieren. |

**Routing im Orchestrator (per `{{#if KNOWLEDGE_ENGINE_ENABLED}}`):**
- `query` über Knowledge-Bundle → `knowledge-querier`
- `lint` Knowledge-Bundle → `knowledge-linter`
- `ingest` externe Quelle → `knowledge-ingestor`
- `curate` oder `health-check` → `knowledge-curator`
- Komplexe Domain-Setup-Anfrage → `knowledge-migrator`
- Archivieren/Kompression → `knowledge-gardener`
- Index/Log aktualisieren → `knowledge-indexer`

### 14.2 Aktivierungsmechanismus

**Konfiguration in `.meta-config/project.yaml`:**

```yaml
knowledge-engine:
  enabled: true                      # Aktiviert Agenten-Generierung + Routing
  domain: research                   # Domain aus DOMAIN_CONCEPT_TYPES
  bundle_path: docs/knowledge        # Wo soll Bundle liegen?
  bundle_init_template: default      # Aus PRESETS: default, minimal, advanced, research, business
```

**Konfigurierbare Domänen (in `scripts/lib/knowledge.py:DOMAIN_CONCEPT_TYPES`):**

| Domain | Concept Types | Anwendungsfall |
|--------|---------------|----------------|
| `research` | paper, finding, method, dataset | Wissenschaftliche Literatur, Papers, Forschungsergebnisse |
| `personal` | person, event, place, memory | Persönliches Tagebuch, Ziele, Selbstverbesserung |
| `business` | customer, deal, product, decision | Geschäftsmodelle, Kunden, Projekte, Geschäftsentscheidungen |
| `book` | character, location, theme, chapter | Buchanalyse, Roman-Handlung, Charakterentwicklung |
| `custom` | concept | Generische Fallback-Domain |

**Auswirkungen bei Aktivierung:**
1. `sync.py` generiert 7 Knowledge-Agenten-Dateien in `.claude/agents/`
2. `scripts/lib/delegation_table.py:generate_intent_routing_table()` injiziert Knowledge-Intent-Routen (gated per `KNOWLEDGE_ENGINE_ENABLED`)
3. `admin-server.py` allowlisted Knowledge-Engine-Config-Writes
4. `docs/ui/admin-ui.html` rendert `/project/knowledge-engine` Route mit Preset-Picker

**Bei Deaktivierung (`enabled: false`):**
- Agenten NICHT generiert
- No Intent-Routing-Pollution
- `knowledge-*.md` Zeilen in `.claude/agents/` existieren nicht
- Zero Runtime-Overhead

### 14.3 Bundle-Struktur (OKF v0.1 Format)

```
docs/knowledge/                      # Konfigurierbar via bundle_path
├── schema.md                        # Steuerungsdokument (generiert via knowledge.py)
├── index.md                         # Content-Katalog (generiert via knowledge.py)
├── log.md                           # Chronologisches Event-Log (generiert via knowledge.py)
├── papers/                          # Subdirectories gruppieren Concepts
│   ├── index.md
│   ├── transformer-attention.md     # Concept-Dokumente (Frontmatter + Body)
│   └── bert-pretraining.md
├── entities/
│   ├── index.md
│   ├── author-yoshua-bengio.md
│   └── dataset-imagenet.md
└── topics/
    ├── index.md
    └── self-attention-mechanisms.md
```

**Spezial-Dateien (generiert von `knowledge.py`):**

| Datei | Generierungspunkt | Mutable | Beschreibung |
|-------|-----------------|--------|-------------|
| `schema.md` | `knowledge_migrator` → `sync_knowledge_engine()` | Co-evolved | Steuerungsdokument: Bundle-Domäne, Concept-Types, Konventionen, Workflows (ähnlich CLAUDE.md) |
| `index.md` | `knowledge_indexer` + `generate_initial_index()` | Append-only | Directory Listing nach Konzept-Kategorie; LLM navigiert zuerst hier hin |
| `log.md` | `knowledge_indexer` + `generate_initial_log()` | Append-only | Chronologisches Change-Log, Format: `YYYY-MM-DD HH:MM — <op> — <summary>`, parsebar |

**Frontmatter pro Concept-Dokument (OKF §4):**
```yaml
---
concept_id: papers/transformer-attention     # Dateipfad ohne .md
created: 2026-07-24
updated: 2026-07-24
category: paper                              # Aus DOMAIN_CONCEPT_TYPES
tags: [attention, nlp, neural-networks]
links: [papers/bert-pretraining]             # Inbound/Outbound Cross-Links
citations:
  - url: https://arxiv.org/abs/1706.03762
    title: "Attention Is All You Need"
---
```

### 14.4 Runtime-Generierung (scripts/lib/knowledge.py)

**Exportierte Funktionen:**

| Funktion | Signatur | Zweck |
|----------|----------|-------|
| `generate_schema` | `(domain: str, bundle_path: str, agent_meta_root: Path) → str` | Rendert `schema.md` aus Template mit Domain-Concept-Types |
| `generate_initial_index` | `() → str` | Leeres `index.md` Skeleton |
| `generate_initial_log` | `() → str` | Leeres `log.md` Skeleton mit Format-Dokumentation |
| `DOMAIN_CONCEPT_TYPES` | dict | Mapping Domain → Concept-Type-Liste (Quelle der Wahrheit) |

**Caller:** `scripts/sync.py:sync_knowledge_engine()` (Phase A Scaffolding)

**Keine Dateien-Persistence in knowledge.py** — `sync.py` besitzt alle I/O- und Idempotenz-Entscheidungen.

### 14.5 Admin-UI-Integration

**Route:** `/project/knowledge-engine` (neu in `docs/ui/admin-ui.html`)

**Komponenten:**

| Komponente | Datei | Zweck |
|-----------|-------|-------|
| Preset-Picker | `admin-ui.html:const PRESETS` | 6 Domain-Presets inline als JS-Objekt: `research`, `personal`, `business`, `book`, `internal-docs`, `custom` |
| Toggle-Switch | `admin-ui.html` | Enable/Disable Schalter für `knowledge-engine.enabled` |
| Domain-Selector | `admin-ui.html` | Dropdown aus `DOMAIN_CONCEPT_TYPES` |
| Bundle-Path-Input | `admin-ui.html` | Text-Input für `bundle_path` |
| Config-Save-Button | `admin-ui.html` → `POST /api/project/config` | Speichert zu `.meta-config/project.yaml` |
| Status-Panel | `admin-ui.html` | Zeigt Anzahl Generierter Agenten, Bundle-Größe, Last-Index-Update |

**Presets inline in HTML (Abweichung vom Konzept):**

```javascript
const PRESETS = {
  research: { domain: "research", "bundle-path": "knowledge", ... },
  personal: { domain: "personal", "bundle-path": "knowledge", ... },
  business: { domain: "business", "bundle-path": "knowledge", ... },
  book: { domain: "book", "bundle-path": "knowledge", ... },
  "internal-docs": { domain: "internal-docs", "bundle-path": "knowledge", ... },
  custom: { domain: "custom", "bundle-path": "knowledge", ... },
};
```

**Admin-Server Allowlist (`scripts/admin-server.py`):**
- Schreibzugriffe auf `knowledge-engine.*` in `.meta-config/project.yaml` erlaubt
- GET `/project/knowledge-engine` → gibt aktuellen Config zurück
- POST `/project/knowledge-engine` → validated gegen Schema und speichert

### 14.6 Role-Defaults-Einträge

**In `config/role-defaults.yaml` (neu):**

```yaml
# Knowledge Engine Agents (v0.82.0+)
knowledge-curator:
  model: balanced
  memory: project
  workflow_tier: optional
  description: "Monitors knowledge bundle health — finds contradictions, stale claims, orphans."

knowledge-ingestor:
  model: balanced
  memory: project
  workflow_tier: optional
  description: "Migrates external sources into bundle structure with summaries and link updates."

knowledge-querier:
  model: balanced
  memory: project
  workflow_tier: optional
  description: "Answers questions by navigating index and synthesizing with citations."

knowledge-linter:
  model: fast
  memory: —
  workflow_tier: optional
  description: "Automated format validation (YAML, Dead Links, OKF Compliance)."

knowledge-indexer:
  model: fast
  memory: —
  workflow_tier: optional
  description: "Generates/updates index.md and log.md in OKF format."

knowledge-gardener:
  model: balanced
  memory: project
  workflow_tier: optional
  description: "Proactive maintenance — archive obsolete pages, optimize linking."

knowledge-migrator:
  model: balanced
  memory: project
  workflow_tier: optional
  description: "Base initializer — scaffold new bundles, migrate from existing wikis."
```

### 14.7 Intent-Routing-Integration

**In `scripts/lib/delegation_table.py:generate_intent_routing_table()`:**

```python
if config.get("knowledge-engine", {}).get("enabled"):
    routes.extend([
        ("query", "knowledge-querier"),
        ("lint.*knowledge", "knowledge-linter"),
        ("ingest.*knowledge", "knowledge-ingestor"),
        ("knowledge.*health", "knowledge-curator"),
        ("migrate.*wiki", "knowledge-migrator"),
        ("archive.*knowledge", "knowledge-gardener"),
        ("index.*knowledge", "knowledge-indexer"),
    ])
```

**Skip-Logik:** `role_name.startswith("knowledge-")` → übersprungen wenn `KNOWLEDGE_ENGINE_ENABLED == false`.

### 14.8 Testing

**Test-Datei:** `tests/test_knowledge_engine.py` (44 Tests, alle grün)

| Test-Kategorie | Anzahl | Fokus |
|---|---|---|
| Domain Validation | 8 | Gültige/ungültige Domänen, Concept-Types |
| Template Generation | 10 | `generate_schema()`, `generate_initial_index()`, `generate_initial_log()` |
| OKF Compliance | 12 | Frontmatter-Parsing, Concept-ID-Validierung, Link-Format |
| Bundle Scaffolding | 8 | Verzeichnisstruktur, Datei-Erstellen, Fallback-Verhalten |
| Sync Integration | 6 | `sync_knowledge_engine()` in sync.py, Idempotenz |

**Integration-Tests:** `tests/test_knowledge_sync_integration.py`
- E2E Bundle-Scaffolding
- Orchestrator-Routing bei aktiviertem Knowledge Engine
- Config-Fallback bei deaktiviertem Feature

### 14.9 Dokumentation & Referenzen

| Datei | Zweck |
|-------|-------|
| `docs/concepts/knowledge-engine-concept.md` | Detailliertes Designdokument mit OKF/Karpathy Fusion, 42 Abschnitte |
| `templates/knowledge-schema.template.md` | Domain-spezifisches Steuerungsdokument-Template |

---

*Ende der Bestandsaufnahme*

---

## 15. Review-Agent-Fleet

> Seit feat/review-agent-fleet (#531) · Konzept: `docs/concepts/planned/review-agent-fleet.md` (#529) · Tracking: #530

Fünf Domain-Reviewer mit einheitlichem Contract (Prinzipien P1–P6):

| Rolle | Tier | Scope | Rules-Index |
|-------|------|-------|-------------|
| `frontend-reviewer` | balanced | Komponenten, State, SSR/Hydration, Browser-APIs | FE-01…06 |
| `backend-reviewer` | balanced | API-Contracts, Silent Failures, Concurrency, Middleware | BE-01…06 |
| `database-reviewer` | powerful | Migration-Safety, N+1, Injection (CWE-89), Transaktionen | DB-01…06 |
| `ui-reviewer` | balanced | Design-Token, Layout, Interaction-States, i18n (WCAG-Tiefe → accessibility-specialist) | UI-01…05 |
| `security-auditor` v2.0.0 | powerful | OWASP Top 10 + ASVS/CWE-Mapping, Secrets, Supply-Chain | SEC-01…06 |

**Gemeinsame Mechanik:** P1 Output-Contract (`STATUS/RESULT/ARTIFACTS` + `MERGE_SCORE: 0-100`) ·
P2 Two-Pass (Recall → Adversary, Confidence ≥80 %) · P3 Rules-Index (findings nur mit gültiger
`rule_id` — „suggest, never define") · P4 Evidence-Pflicht (file:line + Snippet + Fix) ·
P6 explizite Tiers in `config/role-defaults.yaml`.

**Config-Artefakte:** `config/review-rules/{frontend,backend,database,ui,security}.yaml`
(projekt-eigene Rule-IDs, überschreibbar) · `config/routing/reviewers.yaml`
(pfadklassen-basiertes Reviewer-Routing für den Orchestrator, Synthesis-Flag, max_parallel).

**Tests:** `tests/test_review_fleet.py` erzwingt P1/P3/P4/P5/P6 strukturell (8 Tests).

---

## 16. HACS Platform Preset

> Seit feat/hacs-platform-preset (#534) · Audit/Contract: `docs/plans/hacs-platform-preset-audit.md` · Tests: `tests/test_platform_hacs_preset.py` (23 Testfälle, alle grün)

**Aktivierung im Konsumenten-Projekt:** `platforms: [hacs]` in `project.yaml`. Der Sync
generiert daraus: (1) 5 HACS-Agent-Overrides, die via `role_from_platform_file`
(`agents.py:496-501`) auf die generischen Rollen komponiert werden — die Output-Dateien
bleiben generisch benannt (`developer.md`, `code-reviewer.md`, `devops-engineer.md`,
`release.md`, `tester.md`); (2) die Platform-Rule `hacs-integration-development.md`,
auto-collectet **nur** bei aktiver `hacs`-Plattform, Output-Stem mit gestripptem
Plattform-Präfix; (3) den Skill `integration-development` via `channel: skill`
(Claude-only, lazy → `.claude/skills/integration-development/SKILL.md`; andere Provider
fallen auf den normalen Rules-Pfad zurück — Opencode: embedded in `AGENTS.md`).

### Neue Artefakte

| Artefakt | Zweck |
|----------|-------|
| `platform-configs/hacs.defaults.yaml` | Platform-Defaults: 5 Keys als `{{platform.hacs.*}}`-Platzhalter-Quelle (Tabelle unten) |
| `rules/2-platform/hacs-integration-development.md` | Skill-Quell-Rule **ohne Frontmatter**: 7-Schritte-Workflow (Ist-Analyse live per API → Konzept → HA-freie Logik → Build → Tests grün → Release-Dreiklang → erst danach Dev-Test & Alt-Cleanup), eiserne Regeln mit Begründung/Fehlerklasse, Meta-Datei-Skelette (hacs.json/manifest.json/translations/CI — händisch, kein Generator), Test-Trick (pytest ohne HA via Fake-Package), Debugging-Checkliste, Live-Referenz-Block mit allen 5 `{{platform.hacs.*}}`-Platzhaltern |
| `config/rules-presets.yaml` → `presets.lazy.integration-development` | Preset-Key = **gestrippter Output-Stem** (`collect_rule_sources` stript den `hacs-`-Präfix, `rules.py:141`) — nicht der literale Dateiname; `channel: skill` + englische `skill-description` |
| `tests/test_platform_hacs_preset.py` | Regression-Suite: 19 Testfunktionen → 23 Testfälle (1 parametrisiert ×5), 3 Tiers |

### Agent-Override-Verkettung (Composition, `extends` + `patches`)

| Datei (`agents/2-platform/`) | `name:` | Version | `based-on` |
|---|---|---|---|
| `hacs-developer.md` | `developer` | 1.1.1 | `1-generic/developer.md@4.0.1` |
| `hacs-code-reviewer.md` | `code-reviewer` | 1.0.0 | `1-generic/code-reviewer.md@1.2.2` |
| `hacs-devops-engineer.md` | `devops-engineer` | 1.0.0 | `1-generic/devops-engineer.md@1.1.3` |
| `hacs-release.md` | `release` | 1.0.0 | `1-generic/release.md@1.6.0` |
| `hacs-tester.md` | `tester` | 1.0.2 | `1-generic/tester.md@2.1.4` |

Die Meta-Keys `extends`/`patches` werden aus dem generierten Output-Frontmatter
gestrippt (`agents.py:910-911`); Composition ist Build-Zeit, der Output enthält das
Vollbild. Patch-Ops: ausschließlich `append-after` auf `<persona>`/`<context>`-Anker
(`prompt_mode: modern`).

### Keys in `platform-configs/hacs.defaults.yaml`

| Key | Default | Semantik |
|-----|---------|----------|
| `custom_components_path` | `custom_components` | Working-Default |
| `integration_repo_url` | `""` | Pflicht — Live-Referenz Integrations-Repo |
| `reference_repo_url` | `""` | Pflicht — Live-Referenz zweites Repo (z.B. home-assistant/core) |
| `project_skills` | `""` | Pflicht — komma-separierte Projekt-Skills |
| `dev_instance_url` | `""` | Pflicht — Dev-HA-Instanz (Dev-Test, HACS-Update-Test) |

**Warn-Semantik (sync.log):** definierter, aber leerer (Pflicht-)Key → Leerstring
substituiert + `[WARN]` bis zum Projekt-Override; **undefinierter** Key → literaler
`{{platform.hacs.*}}`-Platzhalter bleibt + Warnung. Override-Mechanik:
`.claude/platform-config.yaml` (geladen einmal für alle Plattformen; Defaults zuerst,
Projekt-Override gewinnt — Details in `scripts/lib/platform.py` bzw.
[Layer Model](architecture/01-layer-model.md#platform-config--platform-substitution)).

### Test-Suite (`tests/test_platform_hacs_preset.py`)

| Tier | Fokus |
|------|-------|
| 1 — Config-Load | `load_platform_config()`: Defaults-Datei, Projekt-Override, Flatten, fehlende Datei → skip silently, Required-Empty-Warns; `substitute_platform()` |
| 2 — Collection | `collect_rule_sources`/`collect_command_sources`/`collect_hook_sources` gate `hacs-*`-Dateien auf `platforms:[hacs]` (inkl. Negativ-Test ohne Plattform); `role_from_platform_file` Mapping; Preset-Resolution auf gestripptem Stem |
| 3 — Temp-Project | Minimaler Konsumenten-Projekt-Sync (pytest tmp_path, hermetisch) über dieselben Lib-Entry-Points wie der sync.py-Hauptpfad: Composition angewandt, Skill geroutet (`integration-development`), Platzhalter substituiert, ohne Plattform → kein HACS-Output |

Ausführen: `python -m pytest tests/test_platform_hacs_preset.py -q` (lokal mit
`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`).

---

## 17. Phase-4b Orchestration-Backends (Issues #264-#267, #506, #517)

> Seit feat/issue-674-roadmap (2026-09-06) · Roadmap: `docs/plans/2026-09-05-issue-674-roadmap.md` (Phase 4b) · Design Spike #265: `docs/spikes/2026-09-06-issue-265-async-fanout-spike.md` · Harness-Abhängigkeiten/Follow-ups: `docs/plans/2026-09-06-issue-674-phase4b-harness-dependencies.md`
>
> **Grenze:** agent-meta kontrolliert nur Templates/Configs/Rules/lib. Laufzeit-Anteile
> (Generation anhalten, Subagent-Dispatch, Blocking-Collect, Tool-Response-Injection,
> BARRIER-Parsing, Roh-Output-Stripping) sind harness-seitige, dokumentierte
> Abhängigkeiten — siehe die konsolidierte Harness-Doku (pro Issue: Implemented /
> Harness-side dependency / Follow-ups).

### 17.1 `scripts/lib/orchestration.py` (neu, #265/#267)

Plan-/Barrier-Contract-Modul (stdlib-only). agent-meta owns PLAN + CONTRACT +
VALIDATION; Live-Dispatch bleibt Harness-Sache, injiziert über das `Dispatcher`-Protokoll
(Spike §7: ein synchroner Tool-Call IST der harte Interrupt).

**Exportierte API:**

| Element | Signatur | Zweck |
|---|---|---|
| `FanoutTask` | dataclass (frozen) | Ein Sub-Agent-Dispatch: `task_id`, `target_agent`, `prompt`, `files_touched` (#266-Input), `tier_override` (#346), `handoff` (A2A-Envelope), `dependencies` (In-Plan-Prerequisites) |
| `FanoutPlan` | dataclass (frozen) | Dispatch-Plan für EINE Barrier-Gruppe: `kind`, `tasks`, `barrier`, `max_parallel` (spiegelt project.yaml `max-parallel-agents`) |
| `BarrierEntry` | dataclass (frozen) | Outcome je Task am Barrier — die NUR orchestrator-sichtbaren Daten: `status`, `summary` (#267), `checkpoint_ref`, `overlap_warnings`, `duration_s`, `raw_output` (transientes Transportfeld — von `execute_plan` konsumiert/geleert, nie gerendert) |
| `BarrierResult` | dataclass (frozen) | Aggregiertes Barrier-Ergebnis als EINE Tool-Response: `plan_id`, `status`, `entries`, `total_duration_s` |
| `Dispatcher` | Protocol | Harness-seitiger Dispatch-Adapter: `dispatch(tasks) → Sequence[BarrierEntry]` in Task-Order; Implementierungen: Stub, SubagentBarrierRuntime-Subprocess-Bridge, in-harness native batch |
| `BARRIER_ENTRY_MARKER` | `= "||| agent="` | §7-Result-Wrapper-Marker (Single Source of Truth; Drift-Check in `fanout_contracts.py`) |
| `find_dependency_errors` | `(tasks) → list[str]` | Graph-Checks: leerer Plan, doppelte task_ids, Dangling-Dependency (= Deadlock), Zyklen (Kahn Topological Sort) |
| `validate_plan` | `(plan, *, max_parallel=2, file_overlap=None) → list[str]` | Statische Plan-Validierung ohne Agents/I/O: Graph-Checks, Over-Commitment (> max_parallel → in mehrere Barrier-Gruppen splitten), #266-File-Overlap-Seam (vorberechneter Dict oder Callable; `None` = Check übersprungen — niemals stilles Safety-Claim), `tier_override`-Grobprüfung (vollständige Guardrails bleiben in `resolve_tier_override`) |
| `check_plan_file_overlap` | `(plan, project_root=None) → dict` | #266-Analyse über die Plan-Tasks (Projektion auf dict-Input-Shape), Rückgabe `{"safe", "conflict"}` |
| `execute_plan` | `(plan, dispatcher, *, store=None, session_id=None, plan_id=None) → BarrierResult` | Barrier-Aggregation über den injizierten Dispatcher: deterministische Entry-Reihenfolge = Plan-Task-Order, Status-Aggregation (any timeout → `timeout`; all failed → `failed`; some failed → `partial`; sonst `success`), #267-Archivierung (`raw_output` → `CheckpointStore.save_raw_output`, Entry fährt nur mit `checkpoint_ref` weiter) |
| `summarize_result` | `(raw_output, *, max_sentences=3) → str` | #267-Exit-Summary-Extraktion: `SUMMARY:`-Marker zuerst (Multi-line-Block bis Leerzeile/`KEY:`-Sektion), Fallback erste N Sätze (Soft-Cap 400 Zeichen); reine String-Verarbeitung |
| `render_barrier_result` | `(result) → str` | Rendert EINEN orchestrator-facing Textblock, §7-kompatibel: `BARRIER <plan_id>: <status>` + je Entry `||| agent=<name> result_key=<task_id> status=<status> |||` + Summary + `Full output: <checkpoint_ref>` + Overlap-Warnings + `[N] agents completed` |

**Deliberate Non-Goals (Spike §3):** kein HTTP/API-Client, kein Provider-CLI-Subprocess,
kein Provider-Name-Branch.

### 17.2 `scripts/lib/file_affinity.py` (neu, #266)

Deterministische, task-basierte statische File-Affinity-Analyse (stdlib-only) —
Ersatz für das LLM-geführte "Check file ranges for overlap" vor
FANOUT/PARALLEL_GROUP-Dispatch. Jeder gemeldete Konflikt basiert auf geparstem
Datei-/Task-Content, nie auf einer Modell-Schätzung.

**Exportierte API:**

| Element | Signatur | Zweck |
|---|---|---|
| `check_file_overlap` | `(tasks, project_root=None) → dict` | `{"safe": [task_id, …], "conflict": [(task_a, task_b, [files]), …]}` — deterministisch (safe in Input-Order, conflict aufsteigend nach Paar), fail-closed; Input: `str` \| `dict` \| duck-getypte Task-Objekte (z. B. Dry-Run `SubTask`) |
| `extract_file_references` | `(text) → list[str]` | Dateireferenzen aus freiem Task-Text (Regex über bekannte Endungen, Backslash-Normalisierung, dedupliziert) |
| `format_overlap_report` | `(overlap) → str` | Markdown-Report inkl. `BOUNDARY_NOTE` — Reports schlagen nie vor, dass das Modul selbst dispatcht |
| `BOUNDARY_NOTE` | Konstante | Dokumentierte Grenze: nur Analyse — echtes Enforcement (Call vor echtem Dispatch) harness-seitig; agent-meta liefert Analyse + Dry-Run-Integration (`tests/orchestration/dry_run/engine.py`: konflikthafte Tasks werden vor simuliertem Fanout sequentialisiert) |

**Analyse (4 Schritte):** (1) Regex-Dateireferenzen aus Task-Text + explizitem
`files`-Feld, (2) Python-AST: Top-Level-Symbole (min. 6 Zeichen) → Symbol→Datei-Index,
(3) Markdown/YAML-Referenz-Pass (ein normalisierter Pass deckt Inline-Text,
Code-Fences und Frontmatter ab), (4) Import-Graph via
`analysis.FileAffinityAnalyzer`. Konflikt-Semantik konservativ/fail-closed: Hard
Overlap (gleiche Datei in beiden Write-Sets) gewinnt, sonst Import-/Doc-Referenz-Kopplung
mit verlinkten Dateipaaren. Kein globaler Cache (Ergebnisse müssen während
Session-Edits korrekt bleiben); Dateien >1 MB und Junk-Verzeichnisse werden übersprungen.

### 17.3 `scripts/lib/consistency/fanout_contracts.py` (neu, #265)

Post-sync FANOUT/PARALLEL_GROUP-Backend-Contract-Check:
`check_fanout_backend_contract(agent_meta_root) → list[Finding]`, registriert in
`scripts/consistency-check.py`. Cross-validiert die drei FANOUT-Oberflächen
(`config/provider-capabilities.yaml`, `config/delegation-syntax.yaml`,
`agents/1-generic/orchestrator.md` §7-Marker).

**Checks (alle fail-closed als ERROR, außer explizit WARNING):**
1. Mechanism-Validity — `fanout_mechanism` ∈ `FANOUT_MECHANISMS`; Provider mit
   `parallel_execution: true` brauchen einen Mechanismus.
2. Mechanism-/Capability-Konsistenz — `sequential-fallback` ⊕ `parallel_execution: true`;
   async Mechanismen ⊕ `parallel_execution: false`; `barrier_collect` exakt gleich
   `expects_barrier_collect(mechanism)` — bewusst NICHT der Async-Set: `background-report`
   dispatcht parallel und sammelt Reports, erwartet also keinen Barrier (#1426).
3. Syntax-Coverage — async ⇒ nicht-leere `fanout`/`parallel_group`-Syntax;
   `sequential-fallback` ⇒ Text muss sequenzielle Formulierung tragen (sonst
   Re-Introduction der "Parallel Illusion"); Syntax ohne Mechanism-Mapping → WARNING.
4. §7-Marker-Drift — `BARRIER_ENTRY_MARKER` muss im Orchestrator-Template referenziert sein.
5. Native-Tool-Surface — `tool-mediated`/`swarm` brauchen nicht-leere `native_agent_tools`.

**Einordnung:** Convention boundary (fail-closed gegen akzidentellen Drift, Guard-Terminologie
AGENTS.md) — keine Security-Boundary.

### 17.4 `scripts/lib/checkpoint.py` — Roh-Output-Archiv (#267)

Session-Layout zweistufig: `<session-id>.json` (strukturierte Checkpoints/Summaries,
append-only) + `<session-id>/`-Verzeichnis mit dem VOLLSTÄNDIGEN Roh-Output je
Worker-Task (`.txt`).

| Funktion | Signatur | Zweck |
|---|---|---|
| `save_raw_output` | `(session_id, task_id, agent, raw_output) → Path` | Archiviert vollständigen Roh-Output — append-only (uuid-Suffix, nie Overwrite), `_sanitize_component`-Filename-Hygiene (Path-Escape unmöglich), `write_atomic` |
| `load_raw_output` | `(session_id, filename) → str \| None` | Fail-soft-Load (None bei fehlend/unlesbar + Logger-Warning, wie #576-Session-Loader) |
| `list_raw_outputs` | `(session_id) → list[Path]` | Sortierte Archiv-Liste (älteste zuerst), leer bei fehlendem Verzeichnis |

**Harness-Grenze (Modul-Docstring):** das Modul archiviert ausschließlich Bytes —
Parsen der Worker-Results nach dem BARRIER-Marker und Roh-Output-Stripping aus dem
Orchestrator-Kontext sind harness-seitig (Backend: `scripts/lib/orchestration.py`
liefert `summarize_result`/`render_barrier_result`).

### 17.5 Capability-Keys & Getter (#265)

`config/provider-capabilities.yaml` um zwei Keys für alle 9 Provider erweitert
(Werte konservativ verifiziert — unverified paralleler Contract →
`sequential-fallback`/`false`):

| Key | Werte | Bedeutung |
|---|---|---|
| `fanout_mechanism` | `native-batch` \| `tool-mediated` \| `swarm` \| `background-report` \| `sequential-fallback` | WIE der Provider FANOUT/PARALLEL_GROUP dispatcht: alle Dispatch-Calls in einer Response (BARRIER = Turn-Semantik) / expliziter Collect-Schritt via benanntem Tool / ein Tool-Call mit Aggregat-Report (Barrier by construction) / paralleler Dispatch mit report-basierter Collection (kein Barrier, #1426) / konservativer sequentieller Fallback |
| `barrier_collect` | boolean | Ergebnisse arrive als Tool-Daten an echtem Barrier, bevor Generation weiterläuft — `false` bei `sequential-fallback` und `background-report` |

Belegung: Claude/Gemini → `native-batch` · Opencode → `background-report` (`subagent-background: always`, #1426) · Codex → `tool-mediated`
(`wait_agent`) · KimiCode → `swarm` (`AgentSwarm`) · Continue/Copilot/Mammouth/ZCode →
`sequential-fallback`. Getter in `DelegationSyntaxEngine`:
`get_fanout_mechanism()` / `has_async_fanout()` / `get_barrier_collect()` —
Mechanism-Key-Dispatch statt `if provider ==` (Provider-Agnostik-Policy).

### 17.6 Intent-Routing-Tooldefinition (`{{INTENT_ROUTING_TOOLS}}`, #264)

`build_variables()` prerendert die strukturierte `route_intent`-Tooldefinition pro
Provider (`_INTENT_ROUTING_TOOL_DEFS` via
`agents.py::build_routing_tool_definitions_for_providers()`, Serialisierung durch
`render_routing_tool_definition()` — mechanism-keyed auf den `handoff_format`-Key,
fail-closed bei unbekanntem Format). Aufgelöst wird der Platzhalter pro synchronisiertem
Provider in `agent_sync._build_provider_vars()`; Provider ohne `handoff_format`
rendern `""` (fail-soft, wie PAL-Missing-Definition). Registriert in
`consistency/placeholders.py`. Der Orchestrator (§3) referenziert die generierte
Definition statt einer Prose-Routing-Tabelle; §4 verweist auf `routing.rules`.
**Konsum** der Definition (Registrierung als callable Tool, Routing realer Intent-Calls)
ist Provider/Harness-Verhalten.

### 17.7 Neue Rolle `test-executor` (#517) & #506-Output-Guard

- `agents/1-generic/test-executor.md` (v1.1.0): execution-only (`Read`+`Bash`),
  bestehende Suiten unverändert ausführen (kein Test-Design, kein Code, kein
  Architektur-/Context-Eingriff), Sync-Turn-Contract (§4 — Hintergrundprozesse werden
  im eigenen Turn awaited, Turn endet nie auf "waiting"), strukturierte Result-Capture
  (Counts/Exit-Codes/Stdout-Auszüge/Log-Pfade), Pflicht-Zusammenfassung (#267).
  Rolle in `config/role-defaults.yaml` (`model: nano`, `workflow_tier: optional`,
  `parallel: true`); Delegation-Guidance in
  `docs/guides/features/agent-delegation-map.md`.
- **#506 Background-Process Guard:** alle 48 bash-fähigen `1-generic`-Templates
  (je minor-bumped) tragen eine `<output-guard>`-Sektion — ein gestarteter
  Hintergrundprozess MUSS im eigenen Turn awaited werden (`docker wait`, Polling mit
  Timeout, synchrones Foreground); der Turn endet nie auf einem
  "waiting"-Platzhalter. Orchestrator §6 dokumentiert den Sync-Call-Contract.
  Prompt-Konvention = convention boundary; echte Turn-Semantik ist harness-seitig.

---

## 18. Codebase-Stand 2026-12-29 — Scripts-, Modul- und Bestandsinventar

> **Zweck:** Vollständige, codegenaue Bestandsaufnahme der Dateien unter `scripts/`, `scripts/lib/` sowie der Agent-, Command-, Rule-, Config- und Docs-Bestände zum Stand HEAD `0cd0bc17` (Version `2.0.0-beta.21`, Changelog-Stand 2026-12-28).
> **Geltungsbereich:** Gelesen wurden die Kopf-Docstrings der Module, `config/project-config.schema.json` (Top-Level-Properties), Verzeichnislisten von `agents/`, `commands/`, `rules/`, `hooks/`, `docs/`, `deploy/fleet/`, `config/` sowie `CHANGELOG.md` (Beta.18–21). Tests (`tests/`) und `knowledge/`-Inhalte wurden nicht im Detail gelesen.
> **Datenquelle:** Repo-Checkout `/home/hermes/repos/agent-meta`, Branch `main`, HEAD `0cd0bc17`.
> **Hinweis:** Frühere Abschnitte 1–17 dokumentieren Detail-APIs einzelner Bereiche zu ihrem jeweiligen Stand; bei Widerspruch gilt dieses Inventar. Abschnitt 18.3 beschreibt die Delta-Bereiche seit der letzten Aktualisierung (2026-11-29).

### 18.1 Top-Level-Scripts (`scripts/*.py`)

| Datei | Zweck (aus Modul-Docstring) |
|---|---|
| `sync.py` | Haupt-CLI: Agenten/Rules/Hooks/Commands/Config-Sync, Validate, Modelle, Labels u. a. (Dispatcher auf `lib.cli_commands`/`lib.sync_pipeline`) |
| `admin-server.py` | Admin-UI-Server (Konfiguration, Backups, Routen, Fleet-Client-Einstieg, Setup-Modus) |
| `fleet-server.py` | Fleet-Server: Registry, Enrollment/Rotation/Widerruf, HTTP(S)-API, Operator-CLI, TLS |
| `consistency-check.py` | Einstieg für die Consistency-Checks unter `scripts/lib/consistency/` |
| `doc-index-check.py` | Doc-Index-Frische-Guard (`docs/INDEX.md`, Issue #1314) |
| `check_plan_refs.py` | Prüft Dateien/Symbole/Issues aus Plänen gegen einen Git-Ref |
| `check_plan_scope.py` | Prüft, ob eine Änderung in den vom Plan deklarierten Dateien bleibt |
| `ci_workflow_conventions.py` | CI-Workflow-Namenskonvention und Approval-Gate-Tabelle (#1562) |
| `ci-local.sh` | Lokales CI-Skript (Shell, nicht gelesen) |
| `bench_hooks.py` | Reproduzierbarer Hook-Latenz-/Spawn-Benchmark (#1169) |
| `issue_hygiene_check.py` | Meldet Issue-Task-Listen, die vom Stand abweichen |
| `lifecycle_check.py` | Wird vom `lifecycle-check.sh`-Hook aufgerufen |
| `memory-consolidation-check.py` | Read-only-Guard für ein `agent-memory`-Verzeichnis (#1569) |
| `measure_context.py` / `measure_context_repin.py` | Kontextgrößen-Messung bzw. Re-Pin-Hilfe (#1115) |
| `migrate-config.py` | Config-Migrations-CLI |
| `migrate-plugin-registry.py` | Einmal-Migration alter `mcp-servers:`-Listen auf die Plugin-Registry |
| `rebaseline.py` | Rebaseline-Einstieg (#1237) |
| `gen_promptfoo_config.py` | Erzeugt promptfoo-Konfig aus `catalog.behavior.yaml` (#535) |
| `gen_role_routing_eval_catalog.py` | Erzeugt den einen Routing-Eval-Katalog `roles/catalog.generated.yaml` und die zugehörige promptfoo-Konfig (IC-13, IC-15) |
| `run_role_routing_eval.py` | Führt Routing-Eval aus und schreibt IC-13/IC-36-Baseline; `--check [--project PATH]` prüft Routing-Szenarien ohne Modell (Logik in `scripts/lib/routing_scenarios.py`) |
| `run-cascade.py` | SE-Kaskaden-Runner (provider-agnostisch sequenziell) |
| `se-export.py` | Exportiert SE-Dekompositionsgraphen über konfigurierte Adapter |
| `hermes_export.py` | Exportiert Rollen als Hermes-Skill-Pack (#527) |
| `hermes_plugin_install.py` | Installiert das generierte Hermes-Plugin ins Hermes-Profil (ADR 0020) |
| `topology-probe.py` | Read-only-Probe für Orchestrator-Topologie (#1077) |
| `translate_docs.py` | Übersetzt deutsche `docs/`-Dateien mit Gemini ins Englische |
| `viz-logger.py` / `viz-report.py` / `viz-server.py` | Viz-Event-Log, Report, dünner Admin-UI-Kompatibilitäts-Wrapper |

### 18.2 Modul-Inventar `scripts/lib/` (174 Python-Dateien)

| Modul | Zweck (aus Modul-Docstring) |
|---|---|
| `active_set.py` | Active-Set-Vertrag (IC-17): pro Sync berechnete Rollenmenge |
| `agent_description_lint.py` | Description-only-Lint für Agent-Templates (Rubrik R1, E-29) |
| `agent_report.py` | Messung pro Rolle × Provider (Agent-Improvement-Loop) |
| `agent_sync.py` | Agent-Sync-Orchestrierung: Compose, Patch, Path-Rules, Provider-Write-out |
| `agent_toml.py` | Codex-Agent-Dokument-Builder (Frontmatter-Mechanismus `codex-toml`) |
| `agents.py` | Agent-Hint-/Tabellen-Builder für Config-/Context-Dateien |
| `analysis.py` | AST-basierte File-Affinity-Analyse für Parallelisierungs-Hinweise |
| `approval.py` | Einzige Quelle für Approval-Mode-Auflösung und Approval-Marker (#1337) |
| `artifact_locations.py` | Resolver der `artifact-locations`-Matrix (#1186 T4) |
| `artifact_migration.py` | Alias-Migration für die Artefakt-Matrix (#1186 T23/D1) |
| `artifact_scaffold.py` | Generalisiertes Artefakt-Scaffolding (#1186 T8) |
| `artifact_status.py` | Report-/Datenhelfer der Artefakt-Matrix (#1186 T15) |
| `artifact_validate.py` | Provider-agnostische Artefakt-Validatoren |
| `ask_user.py` | Provider-neutraler Ask-User-Frage-Vertrag (#1113, IC-6) |
| `auto_commit.py` | Opt-in, gestufte Commit-Authority für schreibfähige Agenten (#694) |
| `auto_github_release.py` | Entscheidungslogik für den `auto-github-release`-PostToolUse-Hook (#518/#622) |
| `backup.py` | Backup- & Restore-System für agent-meta |
| `bootstrap.py` | PAL-Bootstrap-Engine |
| `cache.py` | Outcome-Cache für Orchestrator-Delegationen |
| `checkpoint.py` | Checkpointing langer Orchestrierungen |
| `checkpoint_record.py` | Produktions-Checkpoint-Writer hinter `sync.py --checkpoint` |
| `ci_workflows.py` | CI-Workflow-Namenskonvention und Approval-Gate-Inventar (#1562) |
| `cli_commands.py` | CLI-Command-Layer für `sync.py` (#481-Extraktion) |
| `commands.py` | Commands-Layer (collect, sync, create) analog `rules.py` |
| `commit_trailers.py` | Commit-Trailer-Vertrag (E-19): validieren/rendern von `commit.trailers` |
| `config_audit.py` | Config-Audit: Inkonsistenzen project.yaml/role-defaults/Templates |
| `config_audit_apply.py` | Zeilenbasierte Behebung von `config_audit`-Befunden |
| `config_audit_providers.py` | Provider-Registry-Vollständigkeitsprüfung (#625) |
| `config_audit_types.py` | gemeinsame Audit-Datentypen (#478) |
| `config.py` | Config-Laden, Validierung, Variablen-Bau, Substitution |
| `containment_extra_roots.py` | Sync-Validierung der Repo-Containment-Zusatzwurzeln (#1415) |
| `context.py` | Context-Dateimanagement: CLAUDE.md-Managed-Block, Provider-Context, Gitignore, Settings |
| `context_profile.py` | Context-Profil-Auflösung `full`/`compact` (IC-01/IC-02) |
| `context_profile_gate.py` | Context-Profil-Verifikationsgate (IC-36) |
| `context_report.py` | Kontextgrößen-Messung und `--context-report` (IC-11) |
| `conventions.py` | Konventions-Presets (Naming/Versionierung) in Blöcke gerendert |
| `curation.py` | Curation-Helfer für die Model-Registry |
| `deactivation.py` | Provider-Deaktivierung: Verzeichnisse als Zip sichern und entfernen |
| `delegation_syntax.py` | PAL-Delegation-Syntax-Engine |
| `delegation_table.py` | (kein Modul-Docstring; Delegations-Tabellen-Helfer) |
| `discovery.py` | Rollen-Discovery für `agents/1-generic` (einzige Rollen-Wahrheitsquelle) |
| `dispatch_depth.py` | Provider-Dispatch-Depth-Config (IC-15/SPEC-CONTEXT-PROFILES) |
| `doctor.py` | Doctor-Runner (IC-22) + `--health`-Report (#1389, `doctor.health.*`) |
| `doctor_detectors.py` | Registry-getriebene Detektoren des Doctor-Runners |
| `doctor_formats.py` | Format-Helfer der Doctor-Detektoren |
| `doctor_model_library.py` | Health-Check `doctor.health.model-library` |
| `doctor_predicates.py` | Prädikat-, Binding- und Verified-State-Auswertung (IC-21) |
| `doctor_registry.py` | Registry-Validator für `config/known-issues.yaml` (IC-21 Task 0d.1) |
| `dod.py` | DoD-Preset-Laden und -Auflösung (inkl. `resolve_release_gates`) |
| `env.py` | Environment-Variablen-Management: project.yaml → Plattform-Skripte |
| `errors.py` | Domain-Fehlertypen (Blattmodul) |
| `eval_gate.py` | Eval-Toleranzmodell und Execution-Approval-Wrapper (IC-36) |
| `extensions.py` | Extension-Dateiverwaltung: Anlegen, Update des Managed-Blocks |
| `external_tools.py` | External-Dev-Tool-Framework: Registry, Aktivierung |
| `external_tools_drift.py` | Drift-Scan/Artefakt-Rendering externer Tool-Injektionen |
| `family.py` | Family-Content-Channel: Deklaration, Containment, Pin, Roster (#877) |
| `family_contracts.py` | Family-Contract-Datenkanal: normalisierte JSON-Artefakte + Provenienz-Sidecars |
| `file_affinity.py` | Task-basierte statische File-Affinity-Analyse (#266) |
| `fleet_auth.py` | OIDC-Bearer-JWT-Authentifizierung des Fleet-Servers (#1518), RS256, stdlib-only |
| `fleet_client.py` | Fleet-Instanz-Client: Settings, TLS-Transport, Heartbeat, Poll, Read-/Write-Handler |
| `fleet_protocol.py` | Fleet-Wire-Primitive: Tokens, Fingerprints, Secret-Dateien (F1, IC-2) |
| `frontmatter.py` | Frontmatter-Parsing, Feldinjektion, Agent-Source-Discovery |
| `generated_file_drift.py` | Drift-Erkennung sync-eigener Dateien (über `.agent-meta-managed`) |
| `gitignore.py` | Managed-`.gitignore`-Berechnung (#557) |
| `handback.py` | Handback-State-Vertrag für Orchestrator-Reports (#1176, IC-2) |
| `harnesses.py` | Harness-Abstraktion für Cross-Harness-Dev-Isolation (#547) |
| `hash_report.py` | `--hash-report FILE`: Dry-Run-Messkanal (#1475) |
| `hermes_plugin.py` | Managed Hermes-Plugin-Export (#800, IC-2) |
| `hermes_plugin_install.py` | Installation des Hermes-Plugins ins Hermes-Profil (IC-4, ADR 0020) |
| `hook_plugins.py` | Hook-Plugin-Verzeichnis-Sync (`release-gates/`, `lib/`) |
| `hook_state.py` | Importfreies Prädikat für effektive Hook-Enablement-Auflösung (#1181) |
| `hooks.py` | Hooks-Layer: collect, sync, create |
| `http_origin.py` | Gemeinsame Origin/Host-Entscheidung für Loopback-HTTP-Server (#1272) |
| `intent_routing.py` | Deterministische Intent-Routing-Artefakte (PR 4.1 / P26) |
| `io.py` | I/O-Helfer für YAML/JSON-Laden und atomares Schreiben |
| `isolation.py` | Provider-Isolation: gegenseitige Verzeichnis-Lesbarkeit verhindern |
| `issue_adapters.py` | YAML-getriebene Tracker-Adapter-Registry |
| `issue_conventions.py` | Deklarative Issue-Label-Taxonomie: Presets, Auflösung, Projektion, Rendering |
| `json_persistence.py` | Gemeinsame JSON-Persistenzhelfer für `cache.py` und `checkpoint.py` |
| `knowledge.py` | Knowledge-Engine Phase A — Bundle-Scaffolding |
| `log.py` | `SyncLog` — sammelt Aktionen, Warnungen, Skips, Infos |
| `managed_block.py` | Einzige Implementierung des `<id>:managed-begin/-end`-Block-Replacers |
| `managed_block_regen.py` | Sanktionierte Managed-Block-Regeneration generierter Context-Dateien |
| `mcp.py` | MCP-Framework: Server-Registry, Rule-Generierung, Gitignore |
| `mcp_deny.py` | MCP-Tool-Deny-Enforcement (#1263, #1707), provider-agnostisch |
| `mcp_deny_opencode.py` | OpenCode-nativer MCP-Deny-Writer (#1707) |
| `mcp_health.py` | MCP-Health-Checks (#1080, #1262) |
| `mcp_manifest.py` | Vendored MCP-Tool-Manifeste und deterministische Tool-Domain-Expansion |
| `mcp_plugin_preference.py` | Plugin-vs-Katalog-Auswahl für MCP-Server (IC-7) |
| `mcp_provider_config.py` | MCP-Provider-Config-Generierung (JSON/YAML `mcp-server`-Einträge) |
| `mcp_registry.py` | Neutraler MCP-Registry-Kern — Fassade über `registry_query` |
| `measure_coverage.py` | Coverage-Invariante der Check-only-Messung (#1475) |
| `memory_consolidation.py` | Memory-Consolidation-Checks für `agent-memory`-Verzeichnisse (#1569) |
| `merge_policy.py` | Merge-Policy-Resolver (#783, IC-2) |
| `meta_optimizer.py` | Config-Optimizer-Runner und Losslessness-Beweis (IC-24/IC-25) |
| `model_catalog.py` | Generische Modellkatalog-Deprecation-Helfer (pure, non-mutating) |
| `model_discovery.py` | Modell-Discovery für die agent-meta-Registry |
| `model_library.py` | Model-Library: welche Registry/Preise/Curation für ein Projekt gelten (SPEC-model-library-update-models) |
| `model_resolution.py` | Modellauflösung: Tier→Modell, Routing-Scope, Collectors (aus `roles.py` ausgelagert, #1556) |
| `opencode_model_catalog.py` | OpenCode-Modellkatalog-Writer: Runtime-Probe, Format-Guard, Hot-Load (#1609) |
| `opencode_v2_config.py` | Managed-Merge-Engine für die OpenCode-v2-Config |
| `orchestration.py` | Orchestrierungsplan, Barrier-Contract, Dispatch-Seam (#265) |
| `path_guard.py` | Strikte Repo-Root-Containment für konfigurierte Leseziele |
| `permissions.py` | (kein Modul-Docstring; Permission-Mapping-Helfer) |
| `pipelines.py` | Quality-Pipeline-Konfiguration und Provider-Injektion |
| `plan_blocks.py` | Plan-Task-Block-Geometrie (sektions- und fence-bewusster Splitter) |
| `plan_closeout.py` | Fail-soft Plan-Ledger-Closeout in `orchestration.execute_plan` |
| `plan_identity.py` | Stabile Plan-/Task-Identitätsprimitive für Progress/Ledger |
| `plan_ledger.py` | Plan-Ledger-Writer hinter `sync.py --update-plan-ledger` |
| `platform.py` | Platform-Config-Laden und Substitution (`{{platform.*}}`) |
| `plugin_export.py` | Managed Plugin-Export für die dokumentierte Plugin-Oberfläche (#1535) |
| `plugin_lifecycle.py` | Plugin-Lifecycle-Schema und Projekt-Overlay-Allowlist (#1523 P0a) |
| `plugin_test.py` | Aktiver Health-Check eines einzelnen Plugins (origin-type-dispatched) |
| `plugins.py` | Unified-Plugin-Catalog-Fassade: Probe, Compact-Channel, Browse-Layer |
| `progress.py` | Metadaten-only Progress-Events für Progress/Ledger |
| `progress_paths.py` | Konfigurierbare Progress-/Checkpoint-Pfade (Blatt-Resolver) |
| `progress_view.py` | Read-only Live-Progress-View für den Checkpoint-Store (#1279) |
| `project_roles.py` | Projektlokale Rollendeklarationen (#958, IC-3): Loader + Validierung |
| `provider_catalog.py` | Provider-agnostischer Modellkatalog mit Adaptern, Cache, Budget (#1609) |
| `provider_transform.py` | Provider-spezifische Agent-Transformationen (Claude → Gemini/OpenCode/Continue) |
| `providers.py` | Provider-Config-Laden und -Auflösung |
| `rebaseline.py` | Rebaseline-Helferinterna: Root-Auflösung, Subprozess-Runner, Snapshots |
| `rebaseline_ceilings.py` | Rebaseline-Ceiling-Re-Pin-Block (#1115) |
| `rebaseline_check_only.py` | Check-only-Helfer: schreibfreies Would-be-Delta (#1434) |
| `rebaseline_pipeline.py` | Rebaseline-Pipeline: Preflight und Write-Schritte (#1237) |
| `rebaseline_scratch_guard.py` | Link-/Junction-Guard für Rebaseline-Render-Scratch (F7, D9) |
| `rebaseline_sync_measure.py` | Check-only-Messung der zwei Hash-Sinks (#1475) |
| `recovery.py` | Read-only Recovery-Resolver für Progress/Ledger (IC-03, G-02) |
| `redaction.py` | Redaction für Fleet-Views: Allowlist-Config-Views, Secret-Masking |
| `reflection.py` | Reflection-Loop-Konfigurationsmanagement |
| `registry_query.py` | Registry-Query-Layer des Unified-Plugin-Catalogs (#478) |
| `rehydrate.py` | Read-only `--rehydrate`-CLI-Modus (IC-04, G-02) |
| `release_checklist.py` | Strukturierte Release-Checkliste: Normalizer, Validator, Resolver, Renderer |
| `release_scaffold.py` | Scaffold für `docs/RELEASE_PROCESS.md` aus Distributions-Template |
| `repo_containment.py` | Repo-Containment-"Prison-Mode"-Auflösung und Tmp-Sink-Provisionierung |
| `role_attributes.py` | Rollen-Frontmatter-Attribute aus Projekt-Config + Defaults |
| `role_config.py` | Rollen-Registry-Laden aus `config/role-defaults.yaml` |
| `roles.py` | Rollen-Fassade: kanonischer Aktivierungs-Resolver + Re-Exports |
| `rule_channels.py` | Rule-Delivery-Channels eines Providers (SPEC-CONTEXT-PROFILES) |
| `rule_index.py` | Gemeinsame Managed-Index-Helfer für Provider-Rule-Write-Loops |
| `rules.py` | Rules-Layer: collect, sync, speech-mode, create |
| `runtime.py` | Barrier-Runtime für parallele Subagent-Ausführung |
| `runtime_gate.py` | Runtime-Gate-Seam: kanonisches Tier-Vokabular |
| `schema.py` | Schema-Utilities — Auto-Generierung abgeleiteter Schema-Felder |
| `se_validate.py` | SE-Kaskaden-Validierung (`sync.py --validate-se`) |
| `secret_scan.py` | Konfigurierbare Secret-Scan-Modi für den Commit-Pfad (#1482) |
| `secret_scan_allow.py` | Konfigurierbare Secret-Scan-Allowlists |
| `secrets.py` | Leichtes Secrets-Detection für generierte Dateien |
| `settings_dirs.py` | Additiver Local-Allow-List-Writer (#1079/D20) |
| `settings_flags.py` | Additiver Permission-Flag-Writer für Provider-Settings (#1533) |
| `setup.py` | Interaktiver Setup-Wizard für neue Projekte |
| `shared_skills.py` | Shared-Skills-Target-Prädikat (#1427) |
| `skill_admin.py` | External-Skill-Admin-Operationen (`sync.py --add-skill`) |
| `skill_channel.py` | Gemeinsames `channel: skill`-Routing für Rule-emittierende Registries |
| `skills.py` | External Skills: Laden, Commit-Checks, Sync, Add |
| `spec_plan_scaffold.py` | Sync-Scaffolding der nativen Spec/Plan/Spike-Pfade (R1) |
| `spec_plan_validate.py` | Spec-/Plan-Workflow-Validierung (`sync.py --validate-spec-plan`) |
| `standalone.py` | Rendert 1-generic-Templates als eigenständige Standalone-Personas |
| `subagent_controls.py` | Capability-gesteuerte Subagent-Frontmatter-Controls (#1531) |
| `subagent_permissions.py` | Subagent-Permission-Policy (Feature A) — read-only-Auflösung |
| `substitution.py` | Gemeinsamer escape-sicherer Platzhalter-Substitutionskern |
| `surface_view.py` | Surface-Profile und aufgelöste Surface-View (#1411, ADR-B) |
| `sync_pipeline.py` | Sync-Ausführungspipeline für den Default-Sync/`--init`-Modus (#481) |
| `test_environments.py` | Validierung des `test-environments`-Projektblocks (#1089) |
| `tier_mapping.py` | Abstraktes Tier-Vokabular und Tier-Preset-Laden |
| `tmp_paths.py` | Zentraler Tmp-Sink-Pfad-Resolver (ADR-01, IC-01) |
| `toml_writer.py` | Minimaler Stdlib-TOML-Serializer (nur Writer) |
| `topology.py` | Orchestrator-Topologie-Auflösung (IC-2) |
| `variables.py` | Reine Variablen-Auflösungshelfer — keine zyklischen Abhängigkeiten |
| `viz.py` | Agent-Visualisierung: statische Mindmap-Generierung, Event-Log-Management |
| `yaml_cache.py` | YAML-Laden + prozesslokaler Parse-Cache für `scripts/lib` (Blattmodul) |
| `yaml_patch.py` | Kommentar-erhaltender Top-Level-YAML-Patcher (#1074, #1092) |
| `yaml_roundtrip.py` | Save-time Roundtrip-Guard gegen stillen Kommentar-/Key-Verlust |

**Unterverzeichnisse in `scripts/lib/`:**

- `consistency/` (57 Module, u. a. `fanout_contracts.py`, `issue_labels.py`, `spec_plan.py`, `orchestrator_strict.py`, `provider_literals.py`, `surface_*.py`, `model_contracts.py`, `model_routing.py`, `repo_containment.py`, `doc_index.py`, `template_*.py`)
- `context_templates/`
- `se_export/` (`base.py`, `github_issues_adapter.py`, `markdown_adapter.py`)

### 18.3 Funktionsbereiche — Delta seit 2026-11-29 (Releases 2.0.0-beta.18 bis -beta.21)

**Fleet-Server (F1 + F2)**
- `scripts/fleet-server.py`: zentrale Instanz-Registry, Enrollment/Rotation/Widerruf, Operator-CLI, HTTP(S)-API, TLS; Tokens nur als `sha256:<hex>`, Klartext nur über `--out` (0600).
- `scripts/lib/fleet_protocol.py` (Wire-Primitive: Tokens, Fingerprints, Secret-Dateien), `lib/fleet_client.py` (Settings, gepinnter TLS-Transport, Heartbeat, Long-Poll, Read-Handler `get-logs`/`get-config`, Write-Worker `fleet-write` mit `FLEET_WRITE_GATE`), `lib/fleet_auth.py` (OIDC-Bearer-JWT, RS256, stdlib-only), `lib/redaction.py` (Allowlist-Views, Secret-Masking).
- Schreibpfad F2: Write-Gates, Nonce-Bestätigung, Write-Token, Remote-`trigger-sync` und `put-config`; Admin-Server injiziert Handler (`docs/howto/fleet-server.md`).
- Deploy: `deploy/fleet/{docker-compose.oidc.yml,Caddyfile,fleet.yaml.example,oauth2-proxy.env.example}`; Fleet-Image auf `v*`-Tags (`ghcr.io/<owner>/agent-meta-fleet:<version>`).
- OIDC provider-neutral über `auth.oidc` (Zitadel, Keycloak, Authentik, Entra ID, Okta, Dex); Discovery muss den konfigurierten Issuer nennen; RSA-Keys < 2048 Bit abgelehnt; Cross-Origin-Browser-POSTs → `403 cross_origin`. ADR 0023 (Fleet-Host-Connector).
- Abgrenzung: nicht die Review-Agent-Fleet (#528–#531, Abschnitt 15).

**Model Library, Model Catalog und Model Routing**
- `scripts/lib/model_library.py` + `docs/howto/model-library.md`: Consumer-Projekte besitzen Modelle/Preise/Curation unter `.meta-config/`; `model-library.source: local|global` (Default/Freeze: `local`), `model-library.entries` gewinnen immer; `sync.py --update-models [--adopt-upstream]`; Health-Check `doctor.health.model-library` (`lib/doctor_model_library.py`).
- `scripts/lib/model_resolution.py` (aus `roles.py` ausgelagert, #1556), `lib/model_catalog.py`, `lib/provider_catalog.py`, `lib/opencode_model_catalog.py`, `config/model-sources.yaml`, Admin-/Fleet-Endpunkte und UI-Kontrollen (PR #1779).
- Local Model Routing (SPEC-local-model-routing, D1–D11): `local`-Token, `local-models`-Collector, `ignore-local`, `allow-local-for-security`, statische `local-workers`, dynamische `orchestrator.local-delegation` (`off|allowlist|all-workers`, `allowed-roles`, `max-task-size`, `on-zero-write`), `delegation.task-sizes`/`max-files-per-dispatch`/`local-max-files`, `delegation.spawn-limits` (9 Klassen, `max-parallel`/`max-total`), `max-parallel-agents`-Validator (1..5). Consistency-Check `local-delegation.zero-write-escalate`, `model-routing.*` in `scripts/lib/consistency/model_routing.py`.
- Kontext-/Routing-Keys: `model-range`, `model-source-preference`, `model-catalog`, `model-catalog-hotload`, `provider-tier-overrides`.

**Commands-System**
- `commands/{0-external,1-generic,2-platform}/`; `scripts/lib/commands.py` (collect, sync, create analog `rules.py`, `requires_roles`-Direktive), `scripts/lib/consistency/commands.py`.
- `commands/1-generic/` (25 Dateien): `add-mcp-server`, `add-project-role`, `add-provider`, `admin`, `analysis`, `analyze-logs`, `checkpoint`, `commit`, `consistency-check`, `diagnose`, `doc-now`, `feedback`, `handoff`, `merge`, `open-docs`, `pipelines`, `release-check`, `report-bug`, `set-preset`, `set-release-checklist`, `test-orchestration`, `update-extensions`, `update-meta`, `upgrade-meta`, `what-is`. `0-external/` und `2-platform/` enthalten nur `.gitkeep`.

**Admin-Setup-Modus**
- `scripts/lib/setup.py` (interaktiver Setup-Wizard: `.meta-config/project.yaml` Schritt für Schritt, optional `--init`-Sync) und Setup-Endpunkte/Wizard in `scripts/admin-server.py` + Admin-UI; Sync-Guard `setup_required` ohne Config; read-only-Sektionen werden abgewiesen.

**Hooks, Repo-Containment, MCP-Deny**
- `hooks/1-generic/` (17 Shell-Einstiege + `lib/` + `release-gates/`), `hooks/2-platform/release-gates/`; Python-Anteile (u. a. hook_common, repo-containment, guard, dod-push, gate) wurden in Module unter `hooks/1-generic/lib/` extrahiert (u. a. hook_common, repo-containment, guard, dod-push, gate).
- `scripts/lib/repo_containment.py` (Prison-Mode-Auflösung, `protected_paths`-Projekt-Scope, Tmp-Sink), `lib/containment_extra_roots.py`, `lib/path_guard.py`, `lib/tmp_paths.py`, `rules/1-generic/repo-containment.md`; ADR 0006.
- `scripts/lib/hook_plugins.py` (Subdir-Sync `release-gates/`, `lib/`, Checksum-Marke), `lib/hook_state.py` (Import-freies Enablement-Prädikat, nur echtes `bool True`), `lib/mcp_deny.py` und `lib/mcp_deny_opencode.py` (ein Deny-Quelle aus `config/plugin-catalog.yaml:blocked` → native Permission bzw. `mcp-deny.json`-Hook-Fallback).
- Sync-Backup-Retention konfigurierbar; fehlender Framework-Checkout bricht mit Exit 3 ab; `user-backup-<ts>`-Sicherung und Provenienzmarker-Schutz gegen Überschreiben von Nutzerdateien (#1742).

**Plugin-Lifecycle, Doctor, Secret-Scan, Release-Checkliste**
- `scripts/lib/plugin_lifecycle.py` (Framework-`lifecycle:`-Schema, Projekt-Overlay nur `enabled/params/version/secrets-ref/description`, Fehlercodes `PLUGIN_OVERRIDE_FORBIDDEN`, `PLUGIN_PROFILE_UNKNOWN`), `lib/plugins.py`, `lib/plugin_export.py`, `lib/plugin_test.py`, `lib/registry_query.py`, `config/plugin-catalog.yaml`; Rolle `plugin-lifecycle-manager` (nur Tier-Pin).
- `scripts/lib/doctor.py`, `doctor_registry.py`, `doctor_detectors.py`, `doctor_formats.py`, `doctor_predicates.py`, `doctor_model_library.py`; Registry `config/known-issues.yaml`; `sync.py --health` (read-only Health-Report, `doctor.health.*`).
- `scripts/lib/secret_scan.py` (Modi `commit`/`manual`/`off`, `auto_commit.secret_scan_mode`), `secret_scan_allow.py`, `secrets.py`; managed `pre-commit`-Hook ruft `sync.py --scan-staged` nur am Git-Root (#1741).
- `scripts/lib/release_checklist.py` (Default-Modus `advisory`; Kern-Items `repo-ready`, `github-release`, `release-verified` reserviert), `release_scaffold.py`, `conventions-presets.yaml` (CHANGELOG-Format, ADR 0021).

**Hermes als zehnter Provider (opt-in)**
- `config/ai-providers.yaml` (`agents_dir: .hermes/agents`, `plugin_dir: .hermes/plugins`), fünf boolesche Capability-Flags `hermes-plugin-export`, `-skills`, `-routes`, `-rules`, `-hooks` (Default `false`); `scripts/lib/hermes_plugin.py` (projektseitiger Managed-Plugin-Export), `lib/hermes_plugin_install.py` (separater Install-Befehl ins Profil), `scripts/hermes_export.py` (Legacy-Skill-Pack); ADRs 0016–0020; `docs/howto/hermes-plugin.md`, `docs/howto/hermes-skill-pack.md`.

**Weitere neue Module/Felder**
- Fortschritt/Ledger/Recovery: `progress.py`, `progress_paths.py`, `progress_view.py`, `plan_blocks.py`, `plan_closeout.py`, `plan_identity.py`, `plan_ledger.py`, `recovery.py`, `rehydrate.py`, `checkpoint_record.py`, `handback.py`, `rules/1-generic/plan-ledger.md`.
- Artefakt-Ablageorte (#1186): `artifact_locations.py`, `artifact_migration.py`, `artifact_scaffold.py`, `artifact_status.py`, `artifact_validate.py`, `config/artifact-locations-presets.yaml`.
- Kontext-/Surface-Profile: `context_profile.py`, `context_profile_gate.py`, `context_report.py`, `surface_view.py`, `dispatch_depth.py`, `rule_channels.py`, `runtime_gate.py`.
- YAML/IO: `io.py` (`yaml_safe_load`), `yaml_cache.py` (prozesslokaler LRU-Parse-Cache, stat-invalidiert), `yaml_patch.py`, `yaml_roundtrip.py`; `AGENT_META_FSYNC=0`-Opt-out für Testläufe.
- Standalone-Render: `lib/standalone.py` → `standalone/agents/`; External-Tools: `external_tools.py`, `external_tools_drift.py`, `config/plugin-catalog.yaml`; Evaluation: `eval_gate.py`, `config/review-rules/`, `config/routing/`.

### 18.4 Bestand: Agenten, Rules, Schemas, Configs, Docs

**Agent-Templates**
- `agents/1-generic/`: 99 Rollen-Templates plus `_README.md`, `_reference-agent.md`, `_wf-orchestrator-reference.md`. Rollen (alphabetisch): accessibility-specialist, agent-meta-manager, agent-meta-scout, ai-governance-engineer, ai-observability-engineer, ai-security-guardian, api-specialist, app-lifecycle-governor, backend-reviewer, bug-feature-analyzer, chaos-engineer, code-reviewer, concept-architect, concept-reviewer, concept-specifier, context-engineer, control-framework-assessor, copyeditor, data-engineer, database-engineer, database-reviewer, dependency-auditor, design-system-architect, developer, devops-engineer, docker, documenter, e2e-tester, effort-estimator, explorer, export-manager, feedback, fraud-risk-assessor, frontend-component-engineer, frontend-reviewer, git, ideation, incident-responder, intern-developer, junior-developer, knowledge-curator, knowledge-gardener, knowledge-indexer, knowledge-ingestor, knowledge-linter, knowledge-migrator, knowledge-querier, llm-evaluator, log-analyzer, mammouth-expert, memory-architect, meta-doctor, meta-feedback, meta-optimizer, openscad-developer, orchestrator, performance-optimizer, planner, plugin-lifecycle-manager, principal-developer, privacy-compliance-officer, product-manager, prompt-engineer, prompt-governor, proofreader, provider-expert, rag-engineer, red-team-agent, refactoring-specialist, release, reproducible-builds-engineer, requirements, risk-based-audit-planner, se-architect, se-component-requirements, se-critic, se-developer, se-integration-and-test-manager, se-interface-mgr, se-junior-developer, se-requirements, se-senior-developer, se-termination, se-test-engineer, se-testreviewer, se-validator, se-verifier, secrets-manager, security-auditor, senior-developer, sre-engineer, technical-writer, template-auditor, test-executor, tester, ui-reviewer, ui-ux-designer, ux-researcher, validator.
- `agents/2-platform/` (18): `agent-meta-{claude,continue,copilot,gemini,mammouth,opencode}-expert.md`, `agent-meta-developer.md`, `hacs-{code-reviewer,developer,devops-engineer,release,tester}.md`, `homeassistant-{developer,documenter,log-analyzer}.md`, `sharkord-{developer,docker,release}.md`.
- `agents/0-external/`: `_skill-wrapper.md`.

**Rules und Schemas**
- `rules/1-generic/` (34 + `.gitkeep`): u. a. a2a-delegation-gates, agent-memory-boundary, artifact-locations, ask-user-default, brainstorming-gate, branch-guard, commit-conventions, delivery-contract, doc-index-freshness, dod-criteria, issue-lifecycle, language, lifecycle-tasks, mcp-guardrails, no-worktree-isolation, plan-ledger, pr-template, repo-containment, report-contract, root-cause-gate, se-cascade-{adr-standard,artifact-taxonomy,review-lifecycle}, security-paved-roads, session-conclusion, session-recovery, spec-plan-workflow, submodule-protection, threat-model-4-questions, use-lazy-rules, use-orchestrator, worker-liveness, worker-shell-hygiene, writing-plans.
- `schemas/`: `a2a-handoff.schema.json`, `provider-entry.schema.json`, `review-rules.schema.json`, `se-{adr,critic,decomposition,requirements,review,state}.schema.json`, Unterordner `handoffs/`.

**Konfiguration (`config/`)**
- Dateien: active-set-references, ai-providers, artifact-locations-presets, context-anchors, conventions-presets, delegation-syntax, dod-presets, domains, export, issue-adapters, issue-conventions-presets, known-issues, model-curation, model-sources, plugin-catalog, pricing-overlay, project-config.schema.json, provider-bootstrap, provider-capabilities, provider-migrations, provider-tools, recommended-skills, role-defaults, routing-language, rules-presets, runtime-config-readers, skills-registry, spec-plan-groups, template-rubric-baseline, tier-presets (jeweils `.yaml` außer `project-config.schema.json`).
- Unterordner: `generated/` (`model-registry.json`), `harnesses/` (`claude.yaml`, `opencode.yaml`, `third.yaml`), `mcp-manifests/`, `review-rules/`, `routing/`.
- Top-Level-Keys der `project.yaml` laut Schema (121 Properties, Auswahl der Bereiche): Provider/Rollen (`ai-providers`, `roles`, `project-roles`), Modelle (`model-library`, `model-catalog`, `model-range`, `model-overrides`, `provider-tier-overrides`, `tier-presets`), Verhalten (`orchestrator`, `delegation`, `dod-preset`, `release-checklist`, `release-gates`, `auto_commit`, `commit`, `subagent_permissions`), Inhalte (`rules`, `hooks`, `plugins`, `plugin-catalog`, `mcp-servers`, `mcp-registry`, `external-skills`, `external-tools`), Struktur (`artifact-locations`, `context-profile`, `repo_containment`, `provider-isolation`, `progress`, `spec-plan-workflow`, `knowledge-engine`, `fleet`, `auth`, `admin-ui`, `family`).
- Zentrale Einstiegspunkte: `config/role-defaults.yaml`, `config/ai-providers.yaml`, `config/provider-capabilities.yaml`, `config/dod-presets.yaml`, `config/issue-conventions-presets.yaml`, `config/project-config.schema.json`.

**Dokumentation (`docs/`)**
- Top-Level-Dateien: `INDEX.md`, `CODEBASE_OVERVIEW.md`, `REQUIREMENTS.md`, `RELEASE_GATES.md`, `CI_GATES.md`, `issue-labels.md`, `agent-mindmap.md`, `process-capability-gaps.md`, `spec-plan-workflow-coverage.md`, `hook-latency-baseline.md`, `test-scenario.md`, `test-validation-checklist.md`.
- Verzeichnisse: `adr/` (0001–0023, 0015 nicht belegt), `analysis/`, `api/`, `architecture/`, `audits/`, `concepts/`, `conclusions/`, `guides/`, `howto/` (admin-ui-remote-access, fleet-server, handoff, hermes-plugin, hermes-skill-pack, model-library, new-mcp-server, rebaseline), `issues/`, `plans/`, `providers/`, `reports/`, `reviews/`, `runbooks/`, `se-cascade/`, `specs/`, `spikes/`, `superpowers/`, `testing/`, `traceability/`, `ui/`.
- `knowledge/`: `schema.md`, `sources/`, `wiki/` (nur Existenz geprüft; Inhalte gehören den Knowledge-Agenten).

**Weitere Projektwurzeln:** `deploy/fleet/`, `templates/` (bootstrap, configs, context, docs, plugins, reports + Einzeltemplates), `platform-configs/` (`hacs.defaults.yaml`, `homeassistant.defaults.yaml`, `sharkord.defaults.yaml`), `standalone/`, `schemas/`, `hooks/`, `knowledge/`, `tests/`.

### 18.5 Abdeckung und Grenzen dieser Aktualisierung

- **Gelesen:** Kopf-Docstrings aller `scripts/*.py` und `scripts/lib/*.py`, `config/project-config.schema.json` (Property-Namen), Verzeichnislisten der genannten Ordner, `CHANGELOG.md` (Beta.18–21), `docs/howto/{fleet-server,model-library}.md` (Kopf), `scripts/lib/`-Unterverzeichnisse.
- **Nicht im Detail geprüft:** Funktionskörper der Module, Shell-Skripte unter `hooks/` und `deploy/`, `tests/`, `knowledge/`-Inhalte, `external/`, `.claude/`, `.gemini/`, `.opencode/`, `graphify-out/`.
- **Offene Punkte:** Abschnitte 1–17 enthalten historische Detailbeschreibungen (u. a. SE-Kaskade, PAL, A2A, Knowledge Engine, HACS); bei Detailfragen ist der Modul-Code bzw. die jeweilige Spezifikation maßgeblich.
