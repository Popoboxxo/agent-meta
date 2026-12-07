---
pipeline_stages:
  implement: 1
---

# ReqogniLoom Activation — PR B (Manifest + Domains) Implementation Plan

> Status: APPROVED (2026-12-07)
>
> **Freigabe:** Nutzerfreigabe der Spec Rev. 2 am 2026-12-07. Outline für den zweiten PR; die Detail-Tasks entstehen beim Start von PR B auf dem gemergten PR-A-Stand.

**Goal:** Das vendorte Tool-Manifest als Beweisquelle einführen, Rollen über Tool-Domänen opt-in schalten und den bisherigen 54-Tool-`allowed`-Block samt der drei `blocked`-Konsumenten auf `blocked_tools` migrieren — inklusive Rebaseline der generierten Frontmatter.
**Architecture:** Neues Stdlib-Modul `scripts/lib/mcp_manifest.py` (`load_manifest`, `domains`, `expand`) liest den Snapshot `config/mcp-manifests/reqogniloom.tool-manifest.json`, expandiert Präfix-Domänen deterministisch und fail-closed; `agent_sync.resolve_mcp_tools_for_role` konsumiert `mcp-tool-domains` je Rolle, während `mcp_deny`, `build_mcp_guardrails_list` und der Skill-Body weiterhin die Server-Sperre aus `tools.blocked_tools` lesen. `--validate` gewinnt die restlichen IC-8-Findings (`manifest-missing`, `manifest-integrity`, `domain-unknown`, `tool-unknown`, `role-domains-missing`, `legacy-tool-keys`).
**Tech Stack:** Python 3.9+ (Stdlib, PyYAML), pytest, JSON/YAML, `scripts/sync.py` (`--validate`, `--check`, `--json`), Rebaseline-Pipeline.
**Spec:** `docs/specs/2026-12-07-reqogniloom-activation-spec.md`
**Spec-ID:** `spec-id: SPEC-REQOGNILOOM-ACTIVATION-2026-12-07` (Rev. 2, APPROVED 2026-12-07)
**Vorbedingung:** PR A gemergt (Katalogform, `secrets`/`secrets-deprecated`, Guide, Doc-Test-Basis).

## Global Constraints

- **Eine Erlaubnisquelle:** Rollen-Domänen; kein Server-Ceiling/`allowed_domains` im Katalog (Review F1).
- **Sperre gewinnt:** `tools.blocked_tools` überschreibt jede Domäne; die drei Konsumenten (Deny-Regeln, Guardrails-Liste, Skill-Body) lesen denselben Key (Review F2, AC-11). Legacy-`tools.blocked` bleibt als Fallback gültig (Union bei beiden Schlüsseln) — die Key-Umbenennung darf keine Sperre verlieren und Consumer-Kataloge nicht brechen.
- **Determinismus und Fail-closed:** `expand()` sortiert, dedupliziert, wirft `ManifestDomainError` bei unbekannter Domäne, meldet `mcp.domain-unknown`; `expand()` läuft einmal je Sync (Q7).
- **Manifest-Integrität:** Snapshot stammt aus Tag `v1.9.0-beta.10` (318 Tools, 50 Präfixe, `source_commit` = `48153ad5d7a9240e4a6674352d2cedc05f188a7c`); `snapshot.tool_count == len(tools)`, `server_version`/`source_commit` nicht leer; Server ohne Manifest (`playwright`, `honcho`) bleiben grün (F7).
- **Schreibschutz:** Am gepinnten Tag `v1.9.0-beta.10` existiert von den 13 geprüften Default-Sperren nur `workspace.llm_system_prompt`; die übrigen 12 sind HEAD-only und entfallen ersatzlos. Zusätzlich `mcp-allow-write: false` für `validator` und `knowledge-querier`.
- **Provider-Agnostik und Netzwerkfreiheit:** keine Provider-Literale, kein Netzwerk in `--validate`.
- **Rebaseline:** Hash-/Golden-Bewegungen nur aus der Domänen-Expansion, mit Begründung im PR; kein zweiter VERSION-Bump.

## Scope (aus dem PR-Split der Spec)

| Spec-Baustein | Inhalt |
|---|---|
| IC-3 | Snapshot `config/mcp-manifests/reqogniloom.tool-manifest.json` aus Tag `v1.9.0-beta.10` (318 Tools, 50 Präfixe, Header mit `server_version`/`source_commit`/`note` zu ReqogniLoom #2310) |
| IC-6 | `scripts/lib/mcp_manifest.py` mit `load_manifest`/`domains`/`expand` |
| IC-4 | sechs Rollen-Sets in `config/role-defaults.yaml` (requirements, validator, planner, concept-specifier, concept-architect, knowledge-querier) inkl. Präzedenzmatrix |
| IC-5 | `agent_sync.resolve_mcp_tools_for_role` auf Domänen-Expansion umstellen |
| IC-2 | `mcp_deny`, `registry_query.build_mcp_guardrails_list`, `mcp.py`-Skill-Body auf `tools.blocked_tools` mit Legacy-Fallback auf `tools.blocked` (`registry_query.blocked_tools_of`) |
| IC-1-Rest | Katalog-Migration `tools.allowed`/`tools.blocked` → `tools.blocked_tools`; `mcp.legacy-tool-keys` (WARNING für reine Legacy-Einträge, ERROR bei beiden Schlüsselformen) |
| IC-8-Rest | `mcp.manifest-missing`, `mcp.manifest-integrity`, `mcp.domain-unknown`, `mcp.tool-unknown`, `mcp.role-domains-missing` |
| IC-10.5 | Guide-Tool-Tabelle nennt die Domänen der sechs Rollen-Sets, keine Einzeltools |

## File Structure (Voraussicht)

**Create:**
- `config/mcp-manifests/reqogniloom.tool-manifest.json` — vendorter Snapshot
- `scripts/lib/mcp_manifest.py` — Laden, Domänen, deterministische Expansion
- `tests/test_mcp_manifest.py` — Integrität, Determinismus, Fail-closed
- `tests/test_mcp_role_domains.py` — Präzedenzmatrix, `allow_write`, Rollen-Sets
- `tests/test_mcp_blocked_consumers.py` — drei Konsumenten-Assertions (AC-11)
- `tests/test_reqogniloom_manifest_consistency.py` — Snapshot ↔ Katalog ↔ Rollen ↔ Guide

**Modify:**
- `config/plugin-catalog.yaml` — `tools.blocked_tools`, `allowed_tools: []`
- `config/role-defaults.yaml` — `mcp-servers`, `mcp-tool-domains`, `mcp-allow-write`
- `scripts/lib/agent_sync.py` — Domänen-Expansion, `ManifestDomainError`-Behandlung
- `scripts/lib/mcp_deny.py`, `scripts/lib/registry_query.py`, `scripts/lib/mcp.py` — neuer Sperr-Key
- `scripts/lib/consistency/artifact_contracts.py` — strukturelle Katalog-/Manifest-Checks
- `scripts/lib/mcp_health.py` / Validate-Wiring — restliche IC-8-Findings
- `docs/guides/mcp/reqogniloom-setup.md` — Domänen-Tabelle (IC-10.5)
- `tests/test_reqogniloom_setup_guide_consistency.py` — IC-10.5 aktivieren
- Goldens/Hashes — Rebaseline der sechs Rollen-Frontmatter

## Trace-Anker

- `spec-id: SPEC-REQOGNILOOM-ACTIVATION-2026-12-07` (Rev. 2, APPROVED 2026-12-07)
- IC-3 → Snapshot · IC-6 → `mcp_manifest.py` · IC-4 → Rollen-Defaults · IC-5 → Generator · IC-2 → Sperr-Konsumenten · IC-8-Rest → Validate · IC-10.5 → Guide · AC-2/AC-5–AC-11/AC-15/AC-16 → PR-B-Tests
- Abhängigkeit: PR A (Katalogform); blockiert PR C.
