---
pipeline_stages:
  implement: 1
---

# ReqogniLoom Activation — PR A (Contract) Implementation Plan

> Status: APPROVED (2026-12-07)
>
> **Freigabe:** Nutzerfreigabe der Spec Rev. 2 am 2026-12-07 (Status `APPROVED`); dieser Plan setzt ausschließlich den Contract-Teil (PR A) um.

**Goal:** Den kanonischen ReqogniLoom-Aktivierungs-Contract veröffentlichen — ein URL-Var, ein Secret, genau ein Credential-Header (`X-API-Key`), Emitter-Alias für den Altnamen, zwei strukturelle `--validate`-Findings, konsistenter Setup-Guide und Secrets-Template — ohne Domänenmodell, ohne Tool-Listen-Migration und ohne Render-Skip.
**Architecture:** Der Katalog-Eintrag `reqogniloom` bleibt die einzige Quelle; `connection.headers` schrumpft auf exakt `X-API-Key: {{REQOGNILOOM_API_KEY}}`, `secrets`/`secrets-deprecated` trennen Pflicht- von Altnamen. Der Provider-Emitter kanonisiert `{{<deprecated>}}`-Platzhalter zu `{{<canonical>}}`, bevor er committed/lokale Konfigurationen rendert; `validate_mcp_health` prüft die Header-Struktur rein strukturell (kein Netzwerk, kein Secret-Echo), `check_mcp_health` warnt auf den Altnamen. Ein Doc-Consistency-Test koppelt Guide, Katalog und Secrets-Template.
**Tech Stack:** Python 3.9+ (Stdlib, PyYAML als dokumentierte Runtime-Ausnahme), pytest, YAML/Markdown, `scripts/sync.py` (`--validate`, `--check`, `--validate-spec-plan`, `--render-standalone`).
**Spec:** `docs/specs/2026-12-07-reqogniloom-activation-spec.md`
**Spec-ID:** `spec-id: SPEC-REQOGNILOOM-ACTIVATION-2026-12-07` (Rev. 2, APPROVED 2026-12-07)
**PR-Split:** PR A von drei (siehe `## PR-Split` der Spec); PR B/C haben eigene Pläne.

## Global Constraints

- **Scope-Grenze:** Keine Domänen (`mcp-tool-domains`), kein Manifest-Snapshot, keine `expand()`-Logik, kein Render-Skip und keine Änderung an `config/role-defaults.yaml`, `scripts/lib/agent_sync.py`, `scripts/lib/mcp_manifest.py`, `config/mcp-manifests/**` — alles PR B/C.
- **Tool-Listen bleiben:** `tools.allowed` und `tools.blocked` des Katalog-Eintrags bleiben in PR A unverändert; `mcp.legacy-tool-keys` wird deshalb noch nicht eingeführt (die Migration liefert PR B). `tools.blocked_tools` entsteht erst mit PR B.
- **Ein Credential:** `connection.headers` enthält genau `X-API-Key`; kein `Authorization`-Header, keine `X-*-ID`-Header. Kein Secret-Wert im Artefakt, kein zweiter Platzhalter: der Emitter emittiert den kanonischen `${REQOGNILOOM_API_KEY}`.
- **Provider-Agnostik:** Kein Provider-Name und kein `if provider == …` in geändertem Code; `tests/test_provider_agnostic_dispatch.py::test_no_provider_literal_usage_in_lib` bleibt grün.
- **Netzwerkfrei:** `--validate` bleibt strukturell, öffnet keinen Socket und gibt niemals Secret-Werte aus (`tests/test_mcp_health.py::test_validate_opens_no_network_socket`).
- **Kein stiller Bruch:** Alias-gesetzt ⇒ `mcp.secret-deprecated` (WARNING) mit Zielnamen; kanonisch gesetzt ⇒ keine Altnamen-Warnung; beides fehlt ⇒ heutiges `mcp.secret-empty` (WARNING).
- **Doku-Wahrheit:** Der Setup-Guide nennt `reqlo_`, `X-API-Key`, `{Basis-URL}/mcp/sse/` und genau die zwei Katalog-Secrets im Codeblock; der Absatz „beide Variablensätze setzen“ verschwindet ersatzlos.
- **TDD:** Jede Workstream beginnt mit einem roten Test; der beobachtete Lauf (rot → grün) wird im PR-Body belegt.
- **Byte-Stabilität:** Bis auf die VERSION-/CHANGELOG-Konsequenz bleibt jeder Render außerhalb des ReqogniLoom-Eintrags unverändert; Rebaseline nur für tatsächlich bewegte Hashes, mit Begründung.
- **Version:** genau ein Bump in PR A (`VERSION` `2.0.0-beta.10` → `2.0.0-beta.11`) plus `CHANGELOG.md`-Unreleased-Eintrag; PR B/C bumpen nicht erneut.
- **Commit/Push:** Conventional Commits, Englisch, Betreff ≤ 72 Zeichen, kein BOM; Commit lokal im Worktree, kein Push, kein PR.

## File Structure

**Create:**
- `docs/specs/2026-12-07-reqogniloom-activation-spec.md` — veröffentlichte, approvte Spec (Rev. 2)
- `docs/plans/2026-12-07-reqogniloom-activation-pr-a-plan.md` — dieser Plan
- `docs/plans/2026-12-07-reqogniloom-activation-pr-b-plan.md` — Manifest-/Domänen-Outline
- `docs/plans/2026-12-07-reqogniloom-activation-pr-c-plan.md` — Plugin-/Lazy-Outline
- `tests/test_reqogniloom_contract.py` — Katalogform + Emitter-Alias
- `tests/test_reqogniloom_setup_guide_consistency.py` — Guide ↔ Katalog ↔ Template (IC-10.1–4, 6)

**Modify:**
- `config/plugin-catalog.yaml` — `connection.headers`, `secrets`, `secrets-deprecated`, `agent-hint`-Schlussparagraph
- `scripts/lib/mcp_provider_config.py` — Alias-Kanonisierung im Emitter (IC-9)
- `scripts/lib/mcp_health.py` — `mcp.secret-deprecated`-WARN und `mcp.connection-header`-ERROR
- `docs/guides/mcp/reqogniloom-setup.md` — Auth, Präfix, Endpoint, Secrets, Einbindungs-Prosa
- `templates/configs/mcp-secrets.local-template.yaml` — ReqogniLoom-Abschnitt mit zwei Namen
- `docs/INDEX.md` — vier neue Einträge (Spec + drei Pläne)
- `docs/analysis/2026-09-30-provider-audit-docs-part2.md` — verbotenen Identitätsnamen aus dem historischen Zitat entfernen
- `tests/test_mcp_health.py` — Abdeckung für die zwei neuen Findings
- `VERSION`, `CHANGELOG.md` — Release-Bump und Eintrag
- generierte Artefakte/`standalone/**` — Folgen des VERSION-Bumps, per Sync und Rebaseline

## Workstreams

### A1 — Verbotene Identitätsnamen entfernen

- [ ] Step 1: Test `tests/test_reqogniloom_setup_guide_consistency.py` anlegen; Assertion IC-10.2 (Verbot in `docs/`, `rules/`, `templates/`, `config/`; Ausnahmen `CHANGELOG.md`, `knowledge/sources/**`) läuft rot gegen den historischen Audit-Snippet.
- [ ] Step 2: `docs/analysis/2026-09-30-provider-audit-docs-part2.md` auf die neue Contract-Aussage umstellen (nur Kommentarzeile, kein Identitätsname).
- [ ] Step 3: Test grün; Rest-Scan per `grep -rn` auf `docs/ rules/ templates/ config/` liefert 0 Treffer.

### A2 — Katalog-Contract

- [ ] Step 1: In `tests/test_reqogniloom_contract.py` Katalogform pinnen: `secrets`-Menge == `{MCP_REQOGNILOOM_URL, REQOGNILOOM_API_KEY}`, `secrets-deprecated` == `[MCP_REQOGNILOOM_API_KEY]`, `connection.headers` == `{X-API-Key: '{{REQOGNILOOM_API_KEY}}'}`, kein `Authorization`, kein `X-*-ID`, URL endet auf `/mcp/sse/`; Test rot.
- [ ] Step 2: `config/plugin-catalog.yaml` anpassen; `tools.allowed`/`tools.blocked` unverändert lassen.
- [ ] Step 3: `agent-hint`-Schlussparagraph („beide Variablen … setzen“) durch den Ein-Pfad-Hinweis ersetzen; keine Einzeltool-Tabellen, kein `REQOGNILOOM_MCP_URL` mehr.
- [ ] Step 4: Test grün.

### A3 — Emitter-Alias (IC-9)

- [ ] Step 1: In `tests/test_reqogniloom_contract.py` die **emittierte** Verbindung pinnen: synthetischer Server mit `secrets: [REQOGNILOOM_API_KEY]`, `secrets-deprecated: [MCP_REQOGNILOOM_API_KEY]`, `connection.headers.X-API-Key: '{{MCP_REQOGNILOOM_API_KEY}}'`; Secrets-Dict setzt nur den Altnamen. Erwartung: `X-API-Key == "${REQOGNILOOM_API_KEY}"`, kein Altname, kein Secret-Wert; Test rot.
- [ ] Step 2: `_subst`-Pfad unverändert lassen; in `_build_mcp_entries` je Server die Alias-Map aus `secrets`/`secrets-deprecated` ableiten (Suffix-Match, längster Treffer) und die Connection-Kopie vor der Substitution kanonisieren (`{{OLD}}` → `{{NEW}}`).
- [ ] Step 3: Fehlt der Alias im Katalog oder ist kein Ziel ableitbar, bleibt die Verbindung unverändert (heutiges Verhalten).
- [ ] Step 4: Test grün; `tests/test_mcp_config.py` bleibt grün.

### A4 — `mcp.secret-deprecated` (WARNING)

- [ ] Step 1: Test in `tests/test_mcp_health.py`: nur Altname gesetzt ⇒ genau eine `mcp.secret-deprecated`-Warnung, Meldung nennt Alt- und Zielnamen; `mcp.secret-empty` feuert für das kanonische Secret nicht; kanonisch gesetzt ⇒ keine Altnamen-Warnung; beide unset ⇒ `mcp.secret-empty` bleibt.
- [ ] Step 2: In `check_mcp_health` Alias-Ziele je aktivem Server auswerten und die WARNung emittieren; die `mcp.secret-empty`-Menge um alias-gedeckte Namen bereinigen.
- [ ] Step 3: Tests grün, bestehende Health-Tests unverändert grün.

### A5 — `mcp.connection-header` (ERROR)

- [ ] Step 1: Tests in `tests/test_mcp_health.py`: zwei Credential-Header (`Authorization` + `X-API-Key`) ⇒ ERROR; ein Identitäts-Header (`X-Project-ID`) ⇒ ERROR; genau `X-API-Key` ⇒ kein Finding; Meldung nennt Header-Namen, nie Werte.
- [ ] Step 2: In `validate_mcp_health` Header nur für Server mit `connection.auth-contract: single-credential` prüfen (opt-in, kein Server-Name im Code): `_is_sensitive_key` zählt Credential-Header (>1 ⇒ ERROR), `X-<name>-ID` (case-insensitiv) ist ein Identitäts-Header (⇒ ERROR); Ergebnis als ein Finding pro Server mit allen betroffenen Namen. Server ohne den Schlüssel bleiben unangetastet.
- [ ] Step 3: Tests grün; `test_validate_opens_no_network_socket` und die Plaintext-Redaktion bleiben grün.

### A6 — Setup-Guide und Secrets-Template

- [ ] Step 1: Doc-Consistency-Tests für IC-10.1, IC-10.3, IC-10.4, IC-10.6 schreiben (Codeblock-Variablen == Katalog-`secrets`; `X-API-Key` und `reqlo_` statt `Authorization: Bearer`/`rf_`; `/mcp/sse/`; Template-Abschnitt mit genau zwei Namen) plus Negativtest: mutierte Guide-/Template-Kopie ⇒ ERROR.
- [ ] Step 2: `docs/guides/mcp/reqogniloom-setup.md` korrigieren: Schlüsselpräfix `reqlo_`, Auth `X-API-Key`, Endpoint `{Basis-URL}/mcp/sse/`, Codeblock mit genau `MCP_REQOGNILOOM_URL` und `REQOGNILOOM_API_KEY`, drei Identitätsvariablen entfernen, Doppel-Einbindungs-Prosa durch den Ein-Pfad-Satz ersetzen; Altname nur in Prosa als Ein-Minor-Alias erwähnen.
- [ ] Step 3: `templates/configs/mcp-secrets.local-template.yaml` um den ReqogniLoom-Abschnitt ergänzen (zwei Keys, Kommentar zum Alias).
- [ ] Step 4: Tests grün.

### A7 — Doku-Index und Release

- [ ] Step 1: `docs/INDEX.md` um Spec und drei Pläne ergänzen (bestehendes Tabellenformat, Abschnitt `### 2026-12`, Zähler anpassen).
- [ ] Step 2: `VERSION` auf `2.0.0-beta.11` setzen; `CHANGELOG.md`-Unreleased-Eintrag mit Contract, Emitter-Alias, Findings, Guide/Template und Rebaseline-Hinweis.
- [ ] Step 3: `python3 scripts/sync.py --render-standalone` ausführen, `--render-standalone --check` grün.

### A8 — Sync, Rebaseline, Quality Gate

- [ ] Step 1: `python3 scripts/sync.py` (WRITE) einmal ausführen und `--json`-Summary sichern; `python3 scripts/sync.py --check` muss sauber sein.
- [ ] Step 2: Rebaseline nur für tatsächlich bewegte Hashes über `python3 scripts/rebaseline.py --reason "..."` (bzw. den dokumentierten Repo-Weg); bewegte Dateien protokollieren.
- [ ] Step 3: `python3 scripts/sync.py --validate` ohne neue ERRORs; `--validate-spec-plan` Exit 0.
- [ ] Step 4: Gate-Suite `tests/test_reqogniloom_contract.py tests/test_reqogniloom_setup_guide_consistency.py tests/test_mcp_config.py tests/test_mcp_health.py` grün; Commit mit Conventional-Commit-Betreff.

## Verification

| Nachweis | Kommando |
|---|---|
| Contract-Tests | `python3 -m pytest tests/test_reqogniloom_contract.py tests/test_reqogniloom_setup_guide_consistency.py tests/test_mcp_config.py tests/test_mcp_health.py -q` |
| Sync-Drift | `python3 scripts/sync.py --check` |
| Validate | `python3 scripts/sync.py --validate` |
| Standalone | `python3 scripts/sync.py --render-standalone --check` |
| Spec/Plan-Gate | `python3 scripts/sync.py --validate-spec-plan` |

## Trace-Anker

- `spec-id: SPEC-REQOGNILOOM-ACTIVATION-2026-12-07` (Rev. 2, APPROVED 2026-12-07)
- IC-1 → A2 · IC-9 → A3 · IC-8 (`secret-deprecated`, `connection-header`) → A4/A5 · IC-10.1–4, 6 → A6 · AC-1/AC-3/AC-4/AC-13/AC-14 → A2–A6 · AC-17 → A7/A8
- Tests: `tests/test_reqogniloom_contract.py::test_*`, `tests/test_reqogniloom_setup_guide_consistency.py::test_*`, `tests/test_mcp_health.py::test_validate_*`
