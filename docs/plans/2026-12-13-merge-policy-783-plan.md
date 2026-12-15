# Konfigurierbare Merge-Policy für Agent-Merges nach `main` (#783) Implementation Plan

> Status: APPROVED (2026-12-15) — Freigabe durch den User (Mandat 2026-12-15); Spec APPROVED (2026-12-15)
> Slice-Status: S1 complete (2026-12-15) · S2 complete (2026-12-15) · S3 complete (2026-12-15) · S4 complete (2026-12-15)
> Plan-Status: complete (2026-12-15) — 0 generierte Render-Rebaselines; Restrisiken R10 (Push-to-main) / R11 (Attribuierbarkeit) dokumentiert.
> Hinweis S1-T3: ADR als `docs/adr/0011-merge-policy.md` nummeriert (0009 war durch 0009-domain-subfolders.md belegt).
> Rev.: 1 (2026-12-13) · Issue: #783 (offen, Phase I, „needs design"; Policy-Entscheidung des
> Nutzers, per Nutzer-Anweisung nicht autonom — `docs/plans/2026-10-07-bugfix-batch-2.md:283`)
> **Spec:** `docs/specs/2026-12-13-merge-policy-783-spec.md` — `spec-id: SPEC-merge-policy-783`
> (Rev. 2; `Status: PROPOSED`)
> Review-Grundlage: `docs/reviews/concept-review-merge-policy-783-2026-12-13.md` — Verdict
> `CHANGES_REQUESTED`, 16/16 Findings in Rev. 2 eingearbeitet, eine Teilablehnung (RVW-783-5:
> nur die Einstufungsfolge, nicht der Befund).
> Klassifikation: **XL** — 34 handgeschriebene Dateien, Architektur und Contracts betroffen
> (8 + 6 + 11 + 9), **0** generierte Rebaselines; ausgeliefert als **4 × M**-Scheiben (S3 trägt
> laut Spec L-Umfang, deshalb dort das Agent-Tier `senior-developer`).
> Basis: `agent-meta` v2.0.0-beta.17 (`README.md:3`), Arbeitsbaum 2026-12-13. Ein Basis-Commit-SHA
> ist aus dieser Plan-Runtime nicht ermittelbar (keine Git-Werkzeuge); die `datei:zeile`-Anker
> stammen aus dem Messstand der Spec (Anhang A, 45 Anker, 2026-12-13) und wurden für diesen Plan
> an den genannten Dateien gegengelesen, nicht neu gemessen.

**Goal:** Merge-Berechtigung von Prosa zu einer auflösbaren, geprüften Größe machen — zwei
schema-validierte Keys (`git.merge-policy` = Autorität, `git.merge-enforcement` = Durchsetzung)
mit Precedence `provider-override > project > default`, **ein** Resolver für Render, Hook,
Admin-UI und Consistency-Check, ein Gate im Guard, das beide realen Merge-Pfade (`git merge`,
`gh pr merge`) plus den REST-Pfad vor Strict- und Sentinel-Exempt klassifiziert und
rollenbewusst verweigert, ein capability-gesteuerter Prompt-Block, Admin-UI-Sichtbarkeit und
sieben `merge-policy.*`-Findings — ohne Verhaltensänderung im Default (`manual`/`off`).

**Architecture:** Single Source of Truth ist `.meta-config/project.yaml` (`git.merge-policy`,
`git.merge-enforcement`, `git.provider-overrides.<p>`), ergänzt um die Capability
`merge-gate-hook` in `config/ai-providers.yaml` (IC-10). Der Resolver
`scripts/lib/merge_policy.py` (IC-2) ist die einzige Auflösungslogik für Python-Konsumenten
(`build_variables`, Consistency-Check); die Hook-Seite implementiert denselben Kontrakt als
Shell-Primitiv in `hooks/1-generic/lib/hook_guard_policy.py` (IC-3) und wird über eine
Paritätstest-Matrix (AC-9) gebunden, weil das flache Deployment-Bundle keinen Import erlaubt.
Das Gate lebt als eigener Block in `hooks/1-generic/orchestrator-guard-impl.sh` unmittelbar vor
dem Strict-Block (Muster BOM-Gate `:683-694`), nicht in `hook_guard_scan.py` (5-Wort-Kontrakt
bleibt byte-stabil, N11). Der Render läuft über sechs neue Variablen (IC-5), die bei
`manual`/`off` leer bleiben, damit der `{{#if}}`-Block auf `""` fällt (AC-7) und **keine**
Golden-Rebaseline entsteht (AC-13).

**Tech Stack:** Python 3 (stdlib, kein `jsonschema`), Bash (Hook), JSON-Schema, Markdown/YAML,
pytest, `sync.py` (dry-run / validate / check), `scripts/consistency-check.py`,
`doc-index-check.py`.

## Ausführungs-Gate (bindend, vor jedem Task)

- **Gate 1 — Freigabe von Spec und Plan:** **erfüllt (2026-12-15)** — Kein Task startet, solange die Spec nicht
  `Status: APPROVED (<Datum>)` trägt; dieser Plan trägt bis dahin `Status: PROPOSED`. Die
  Freigabe erfolgt durch den Menschen (Issue #783 ist ausdrücklich nicht autonom entscheidbar,
  `docs/plans/2026-10-07-bugfix-batch-2.md:283`). Reviewer-Loops ersetzen die Freigabe nicht.
- **Gate 2 — OQ-3 (vor S2):** **Erfüllt (2026-12-15, User-Mandat): OQ-3 = Ja** — Gehört `gh pr merge` und der REST-Merge (`gh api -X PUT` auf
  `/pulls/<N>/merge`) in den Geltungsbereich des Guards, inklusive der Sicherheitsgrenze? Die
  Spec spezifiziert **ja** (IC-3/D6). Ohne bestätigte Entscheidung bleibt S2 bei `git merge`/
  `merge`-Token und **dokumentiert `gh pr merge` als offene Lücke** in der Denial-Message und im
  ADR; `merge-intent` gibt dann für `gh`-Formen `none` aus, AC-3 verliert die beiden `gh`-Fälle.
- **Gate 3 — OQ-4 (vor S3):** **Erfüllt (2026-12-15, User-Mandat): OQ-4 = (i)** — Default bei Providern ohne verifizierte Hook-Verdrahtung, wenn
  `merge-enforcement ∈ {warn, deny}` gesetzt ist. Spec-Default ist Prosa-Text
  (`merge-policy.no-hook-support` WARNING, `rc 0`, Claim „prompt-level convention only"); die
  Alternative wäre ein Deny-Seiteneffekt auf Config-Ebene. Ohne Entscheidung gilt der
  Spec-Default, und `MERGE_GATE_CLAIM` bleibt für nicht deklarierte Provider bei der schwachen
  Variante.
- **Gate 4 — OQ-9 (vor S2):** **Erfüllt (2026-12-15, User-Mandat): OQ-9 = (e2)** — Gate-Ausnahme und Aktor-Klasse bestätigen — Vorschlag (e2) aus
  IC-4/D12: `human` (kein `AGENT_ID`, keine Rolle, kein verworfener Sentinel) ist ausgenommen,
  `agent:git` und `agent:other` sind Adressaten; `git merge` im Main-Chat bleibt unabhängig
  davon durch das Mutations-Gate (`impl:826`) verboten. Ohne Bestätigung wird S2 nicht gestartet,
  weil die Aktor-Matrix die Semantik von `manual` definiert.

## Global Constraints

- **Provider-agnostisch:** kein Provider-Namensvergleich im Code, kein Provider-Name in neuem
  Code;
  Unterschiede laufen ausschließlich über `capabilities` (`config/ai-providers.yaml`, IC-10) und
  `git.provider-overrides` (AC-15, N5). Muster: `_git_sentinel_scope_vars`
  (`scripts/lib/agent_sync.py:743`).
- **Convention boundary, nicht Security boundary:** das Gate ist eine Konvention (N10,
  `docs/specs/2026-11-11-git-agent-merge-permission-spec.md:136-144`); weder Denial-Message noch
  Doku behaupten mehr. Attribuierbarkeitslücke (R11) bleibt offen dokumentiert.
- **Fail-closed bleibt fail-closed:** `hook_guard_scan.py` und sein 5-Wort-Ausgabeformat
  (`impl:595-603`, `:631`, `:665-680`) werden nicht abgeschwächt und nicht erweitert (N11);
  der Klassifizierer-Crash-Pfad (`:626-635`) und der Strict-Reader (`:780-783`) bleiben
  unverändert; ein fehlgeschlagenes `merge-intent` gilt als `none` **mit** stderr-Warnung, nie
  als stiller Durchlauf.
- **`auto_commit`-Semantik unberührt:** kein gemeinsamer Key, kein gemeinsamer Resolver, keine
  gemeinsame UI-Sektion (N2, `scripts/lib/auto_commit.py:334-357`).
- **`dod-push-check.sh` unberührt:** kein Task ändert `hooks/1-generic/dod-push-check.sh`,
  `hooks/1-generic/repo-containment-impl.sh`, `rules/1-generic/branch-guard.md` oder den
  #1217-Ask-Pfad (`impl:696-751`) (N3, AC-16). Push auf `main` bleibt Nicht-Ziel (D11, R10).
- **Null generierte Dateien (Invariante):** S3 erzeugt **keine** Rebaseline
  (`tests/fixtures/topology-golden/orchestrator.*.md` 13×,
  `baseline-aaed14c2-orchestrator.md`, `compact-golden/orchestrator.md`,
  `slimming-golden/{git,orchestrator}.md`, `standalone/agents/{git,orchestrator}.md`). Ein Diff
  dort ist ein Platzierungsfehler (IC-5-Gate-Invariante) und wird an der Ursache behoben, nie
  rebaselined (AC-13). Ausnahme bleibt allein das Schema-Pfad-Fixture in S1.
- **Keine `#783`-Zweitnennung** in `agents/1-generic/git.md`, `agents/1-generic/orchestrator.md`,
  `rules/1-generic/use-orchestrator.md`: der neue Policy-Text referenziert
  `SPEC-merge-policy-783` (AC-14). `rules/1-generic/use-orchestrator.md` bleibt unverändert (N8).
- **Kein Push, kein PR, kein Merge** im Rahmen der Planausführung durch diesen Plan; ein Branch je
  Scheibe (`feat/merge-policy-783-s1`, `-s2`, `-s3`, `-s4`, Branch-Guard).
- Ein Commit pro Task, Conventional Commits, Englisch, erste Zeile ≤ 72 Zeichen, kein BOM am
  Subject-Anfang; Tests grün vor dem Commit.
- pytest mit `--basetemp=/var/tmp/agent-meta-pytest`; keine Worktree-Isolation, alle Änderungen
  im Projektverzeichnis.

## File Structure

Zählung: **34 handgeschriebene Dateien** (S1 8 · S2 6 · S3 11 · S4 9), **0 generierte**.
Zusätzlich führt jede Abschluss-Aufgabe die Begleitdatei dieses Plans
(`docs/plans/2026-12-13-merge-policy-783-plan.md`, Statuszeile) — sie ist **nicht** Teil der
34er-Zählung.

**S1 — Config, Schema, Resolver, Decision Record (8)**

- Modify `config/project-config.schema.json` — IC-1: `properties.git.properties.merge-policy`
  (Enum `manual`/`agent-allowed`, Default `manual`) und `merge-enforcement` (Enum
  `off`/`warn`/`deny`, Default `off`), neuer Teilbaum `git.provider-overrides` mit
  `additionalProperties: false` je Ebene, Kombinations-Beschreibung (D14). → AC-1, AC-2
- Create `scripts/lib/merge_policy.py` — IC-2: `MERGE_POLICIES`, `MERGE_ENFORCEMENTS`,
  `INCOMPATIBLE`, `CHECK_PREFIX`, `MergePolicyResolution`, `resolve_merge_policy`,
  `merge_policy_violations`, `render_merge_policy_block`, `render_merge_policy_notice`. → AC-1,
  AC-2, AC-10
- Create `docs/adr/0011-merge-policy.md` — ADR zu D1/D2/D4/D12/D13/D14 inklusive Pflichtsatz
  „Default `manual` = gewünschte Autorität, nicht Ist-Zustand; Ist-Zustand heute =
  `agent-allowed`" (RVW-783-15). → AC-17
- Create `tests/test_merge_policy_schema.py` — Schema-Enum, Default-Invariante,
  `additionalProperties`-Negativfall (`merge-policyy`), `git: null`. → AC-1
- Create `tests/test_merge_policy_resolver.py` — Precedence-Matrix (mind. 8 Fälle), Fallback-
  Klassen (`default`/`invalid`/`unreadable`), `INCOMPATIBLE`, leere Block-Renderfälle. → AC-2,
  AC-10
- Modify `tests/test_orchestrator_topology_docs.py` — IC-8: exakte Pfade in
  `_AC26_ALLOWED_NEW_PROPERTY_PREFIXES` (`:1183-1209`) plus Begründungssatz, Spiegelkommentar an
  beiden in `:1181-1182` genannten Stellen. → AC-12
- Modify `tests/fixtures/topology-golden/schema-property-paths.json` — IC-8: Rebaseline **nur**
  dieses Schema-Fixtures (`git.merge-policy`, `git.merge-enforcement`, `git.provider-overrides`),
  erzeugt per Sync-Werkzeug, nicht per Hand-Edit. → AC-12
- Modify `tests/README.md` — IC-8: Spiegelung des Allowlist-Kommentars (RVW-783-10). → AC-12

**S2 — Gate, Aktor-Matrix und Denial (6) · setzt S1 voraus**

- Modify `hooks/1-generic/lib/hook_guard_policy.py` — IC-3: Primitiv `merge-intent <cwd>`
  (zweiter stdin-Leser im Dispatch `:195-214`), Primitiv `merge-policy <config-path> <provider>`
  (argv), Exit-Code- und stdout-Kontrakt, Token-Redaktion. → AC-3
- Modify `hooks/1-generic/lib/hook_guard_scan.py` — **nur** ein Kommentar an der Skip-Stelle
  `:852-854`, der auf das neue Primitiv verweist; Ausgabeformat und Kategorien unverändert.
  → AC-3, AC-16
- Modify `hooks/1-generic/orchestrator-guard-impl.sh` — IC-4: eigener Block nach der
  Strict-Auflösung (`:761-783`) und unmittelbar vor `if [ "$STRICT" = "true" ]` (`:796`),
  Aktor-Matrix, Denial-/Warn-Message, `warn` ohne Exit. → AC-4, AC-5, AC-8
- Modify `hooks/1-generic/lib/kernel/git_gate.py` — IC-3-Parität: dieselbe
  Merge-Klassifikation im nicht deployten Kernel (Mutationsmenge `:17-22`). → AC-3, AC-16
- Modify `tests/test_orchestrator_guard_hook.py` — additive Fälle: Default `off` unverändert,
  `warn`, `deny`, „Strict-Mode + `git`-Sentinel + `git merge` → exit 2", Ask-Pfad unverändert.
  → AC-5, AC-8, AC-16
- Create `tests/test_merge_policy_guard.py` — IC-3-Klassifikationsmatrix, IC-4-Message-Vertrag,
  Aktor-Matrix, Resolver/Hook-Parität. → AC-3, AC-4, AC-5, AC-9

**S3 — Prompt, Rule, Capability, Pins (11) · 0 generierte Dateien**

- Modify `scripts/lib/config.py` — IC-5: `build_variables` setzt `MERGE_POLICY_BLOCK`,
  `MERGE_POLICY_NOTICE`, `MERGE_POLICY_MODE`, `MERGE_ENFORCEMENT`, `MERGE_GATE_ENABLED`
  (Muster `:3488-3502`), `_VARIABLE_FALLBACKS` (`:266-292`) ergänzt. → AC-6, AC-7
- Modify `scripts/lib/variables.py` — IC-5: `MERGE_GATE_ENABLED` in
  `_FALSE_DEFAULT_CONDITIONALS` (`:104`), damit der Block bei Default **nicht** rendert
  (Default-true-Semantik `:843-853`). → AC-7
- Modify `scripts/lib/consistency/placeholders.py` — IC-5: sechs Variablen in `_BUILTIN_VARS`
  (`:12-37`), kein Leak-Warning, kein `{{MERGE_*}}`-Literal im Render. → AC-6, AC-7
- Modify `scripts/lib/agent_sync.py` — IC-10/IC-5: reine Funktion `_merge_gate_claim_vars(pc)`
  (Muster `_git_sentinel_scope_vars` `:743`), Einbindung in `_build_provider_vars` (`:803`),
  setzt `MERGE_GATE_CLAIM`. → AC-6, AC-15
- Modify `config/ai-providers.yaml` — IC-10: Capability `merge-gate-hook` **nur** bei Providern
  mit erfülltem `provider_hooks_supported(pc)` (`providers.py:1177`); der Codex-Eintrag mit
  `has_hooks: true` ohne `hook_protocol` (`:1051-1054`) erhält sie nicht. → AC-6
- Modify `agents/1-generic/git.md` — IC-5: Policy-Block unmittelbar nach dem #1172-Absatz
  (`:83`), keine zweite `#783`-Nennung. → AC-6, AC-14
- Modify `agents/1-generic/orchestrator.md` — IC-5: Block **außerhalb** des
  `{{#if ROLE_GIT_ACTIVE}}`-Blocks nach `:309`, keine zweite `#783`-Nennung. → AC-6, AC-14
- Modify `rules/1-generic/delivery-contract.md` — IC-9: ein zusätzlicher Satz in DC-8 (`:33`)
  mit Default, Autoritäts-Grenze, Akteuren und Verweis `SPEC-merge-policy-783`; DC-9 (`:37`)
  inhaltlich unverändert. → AC-6, AC-14, AC-16
- Create `tests/test_merge_policy_render.py` — Render-Matrix je Policy/Enforcement/Capability,
  Gate-Invariante, Leak-Negativfall, Anker-Adjazenz per `substitute()`-Render (Muster
  `tests/test_git_section_variables.py:88`), exakte Schreibweise der Capability. → AC-6, AC-7
- Modify `tests/test_merge_pattern_docs.py` — IC-8: `count("#783") == 1` und
  `count("#1172") == 1` für `agents/1-generic/git.md` und `agents/1-generic/orchestrator.md`
  (RVW-783-6). → AC-14
- Modify `tests/test_template_slimming_equivalence.py` — IC-10-Restrisiko: capability-sensitive
  Render-Erwartung (`:1440-1443`) auf die neue Capability prüfen und nur additiv anpassen,
  ohne Golden-Erwartung zu verschieben. → AC-6, AC-13

**S4 — Sichtbarkeit, Drift-Check, Doku (9)**

- Modify `scripts/admin-server.py` — IC-7: serverseitige Validierung der zwei neuen Felder
  (Enum-400, Kombinations-400, unbekannter Provider-Schlüssel-400) vor dem Schreiben;
  `PROJECT_WRITABLE_SECTIONS` (`:274`) bleibt unverändert. → AC-11
- Modify `docs/ui/admin-ui.html` — IC-7: Sektion `/project/git` (`:1654`) erhält
  `git-merge-policy`, `git-merge-enforcement`, `git-merge-policy-provider-override` im Formular
  (`:8124-8165`) mit Hilfetext und Quellenanzeige. → AC-11
- Modify `docs/api/admin-ui-reference.md` — IC-7: `### Git` (`:187-197`) plus
  `<!-- help-id: field-git-merge-policy -->`, `<!-- help-id: field-git-merge-enforcement -->` und
  `<!-- help-id: field-git-merge-policy-provider-override -->` (`docs.ui_help_mappings`,
  `docs.py:64,91`). → AC-17
- Create `scripts/lib/consistency/merge_policy.py` — IC-6: `check_merge_policy` mit allen sieben
  Finding-IDs (`invalid`, `incompatible`, `unreadable`, `unknown-key`, `no-hook-support`,
  `capability-mismatch`, `render-drift`) und Severity-Regel. → AC-10
- Modify `scripts/lib/cli_commands.py` — IC-6: Registrierung als Import+Aufruf (Muster
  `:892-894`, `:2110-2111`). → AC-10
- Create `tests/test_merge_policy_consistency.py` — je Finding eine Probe, Severity, `rc`-Verhalten
  (WARNING `rc 0`, ERROR rot), nicht parsebare Config ohne Crash. → AC-10
- Modify `tests/test_admin_server.py` — IC-7: Endpoint-Test HTTP 400 plus byte-unveränderte
  `project.yaml`, Default-Invariante (kein stilles Materialisieren). → AC-11
- Modify `CHANGELOG.md` — Feature-Eintrag plus Korrektur der Fehlzuordnung
  `docs/plans/2026-10-06-bugfix-wave-plan.md:307` (die Plan-Datei selbst bleibt historisch
  unverändert, OQ-8). → AC-17
- Modify `docs/INDEX.md` — Spec-Zeile prüfen und `## specs (n)`-Zähler konsistent halten
  (`doc_index`-Politik); als letzte Datei der letzten Scheibe anfassen (R8). → AC-17

**Bewusst unverändert:** `hooks/1-generic/dod-push-check.sh`,
`hooks/1-generic/repo-containment-impl.sh`, `rules/1-generic/branch-guard.md`,
`rules/1-generic/use-orchestrator.md`, `agents/1-generic/_reference-agent.md`,
`scripts/lib/auto_commit.py`, `tests/test_config_null_blocks.py` (Option a1 gewählt, RVW-783-16),
`rules/2-platform/**`, `agents/2-platform/**`, `platform-configs/**`, `templates/docs/**`
(paralleler HACS-Strang, R8).

---
pipeline_stages:
  implement: 1
---

Stage-Zuordnung: `implement` startet bei `S1-T1`; alle weiteren Tasks laufen im selben
Implement-Slot, sequenziell je Scheibe (Reihenfolge in `Depends on:`), Parallelität nur in den
unten ausgewiesenen Ownership-Gruppen.

## Agent-Tier je Task

| Task | Umfang | Tier | Agent |
|---|---|---|---|
| S1-T1 | Schema-Erweiterung mit `provider-overrides`-Teilbaum | M | `developer` |
| S1-T2 | neues Resolver-Modul, stdlib, 4 Funktionen | M | `developer` |
| S1-T3 | ADR-Dokument | S | `junior-developer` |
| S1-T4 | Allowlist-Pfade, Fixture-Rebaseline, Spiegelkommentar | M | `developer` |
| S1-T5 | Scheiben-Verifikation, Statuszeile | S | `junior-developer` |
| S2-T1 | Guard-Primitiv inkl. Dispatch- und Exit-Kontrakt | L | `senior-developer` |
| S2-T2 | Kernel-Parität, Kommentar an der Skip-Stelle | M | `senior-developer` |
| S2-T3 | Gate-Block, Aktor-Matrix, Denial-Message (fail-closed-Pfad) | L | `senior-developer` |
| S2-T4 | Paritäts- und Message-Matrix | M | `developer` |
| S2-T5 | Scheiben-Verifikation, Statuszeile | S | `junior-developer` |
| S3-T1 | Render-Testmatrix (Red-Phase) | M | `developer` |
| S3-T2 | Variablen-Registrierung an vier Stellen | M | `developer` |
| S3-T3 | Capability-Deklaration, reine Funktion | M | `developer` |
| S3-T4 | Render-Stellen in zwei Templates und einer Rule | M | `developer` |
| S3-T5 | Pins, Slimming-Equivalence, Null-Diff-Nachweis | M | `developer` |
| S4-T1 | neuer Consistency-Check, sieben Findings | M | `developer` |
| S4-T2 | Admin-Server-Validierung, Endpoint-Test | M | `developer` |
| S4-T3 | UI-Formular und Hilfetext-Marker | M | `developer` |
| S4-T4 | CHANGELOG und Doku-Index | S | `junior-developer` |
| S4-T5 | Gesamtverifikation, Abschlussstatus | S | `junior-developer` |

---

### Task S1-T1: Schema-Kontrakt `git.merge-policy` / `git.merge-enforcement` (IC-1)

**Files:** Modify `config/project-config.schema.json`; Create `tests/test_merge_policy_schema.py`
**Interfaces:** IC-1. Produces: in `properties.git.properties` die zwei Properties mit Enum und
Default, den Teilbaum `properties.git.properties.provider-overrides` mit
`additionalProperties: false` je Ebene und einer Beschreibung der zwei verbotenen Kombinationen;
in `tests/test_merge_policy_schema.py` die Tests
`test_git_schema_declares_merge_policy_enum`, `test_git_schema_declares_merge_enforcement_enum`,
`test_git_schema_defaults_are_manual_and_off`, `test_git_schema_rejects_unknown_merge_key`,
`test_git_schema_provider_overrides_closed`, `test_git_null_block_validates`.
Consumes: bestehender `git`-Block (`:2248-2297`) mit `additionalProperties: false` (`:2296`),
`provider-overrides`-Muster (`:2125`), Schema-Leser der Testsuite.
**Depends on:** Gate 1 · **Parallel:** —

- [ ] Step 1: Die sechs Tests schreiben — Enum-Mengen aus IC-1, Defaults `manual`/`off`,
      Negativfall `{"git": {"merge-policyy": "manual"}}` muss das Schema verletzen,
      `provider-overrides` je Provider-Objekt geschlossen, `git: null` gültig.
- [ ] Step 2: `python3 -m pytest tests/test_merge_policy_schema.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → rot (Properties fehlen).
- [ ] Step 3: `merge-policy` und `merge-enforcement` in `properties.git.properties` ergänzen;
      Defaults und Enum exakt wie IC-1; Beschreibungstext nennt `agent-allowed`+`warn` und
      `agent-allowed`+`deny` als verboten.
- [ ] Step 4: `provider-overrides` als Objekt mit `additionalProperties: false` und einem je
      Provider gleichen `properties`-Satz (`merge-policy`, `merge-enforcement`) einfügen,
      ebenfalls geschlossen.
- [ ] Step 5: `python3 -m pytest tests/test_merge_policy_schema.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/sync.py --validate` → rc 0.
- [ ] Step 6: Commit `feat: add merge policy keys to the project schema`.

**Acceptance:** AC-1 (Schema-Hälfte).

### Task S1-T2: Resolver `scripts/lib/merge_policy.py` (IC-2)

**Files:** Create `scripts/lib/merge_policy.py`; Create `tests/test_merge_policy_resolver.py`
**Interfaces:** IC-2. Produces: `MERGE_POLICIES: tuple[str, ...]`,
`MERGE_ENFORCEMENTS: tuple[str, ...]`, `INCOMPATIBLE: frozenset[tuple[str, str]]`,
`CHECK_PREFIX = "merge-policy."`, `@dataclass(frozen=True) MergePolicyResolution` mit
`policy`, `enforcement`, `policy_source`, `enforcement_source`, `invalid`,
`resolve_merge_policy(config: Mapping[str, Any], provider: str) -> MergePolicyResolution`,
`merge_policy_violations(config: Mapping[str, Any]) -> list[str]`,
`render_merge_policy_block(resolution: MergePolicyResolution) -> str`,
`render_merge_policy_notice(resolution: MergePolicyResolution) -> str`.
Consumes: Config-Mapping aus `load_config()` (`scripts/lib/config.py:506-539`), Null-Block-
Normalisierung, IC-1-Enum-Mengen.
**Depends on:** S1-T1 · **Parallel:** —

- [ ] Step 1: `tests/test_merge_policy_resolver.py` mit acht Precedence-Fällen schreiben:
      Projektwert ohne Override (`"project"`), Provider-Override (`"provider-override:<p>"`),
      anderer Provider ohne Override, kein `git`-Block (`"default"`), `git: null`,
      `provider-overrides: null`, unabhängige Auflösung von `policy_source` und
      `enforcement_source`, Override nur für `merge-enforcement`.
- [ ] Step 2: Fallback-Klassen testen: Key fehlt → `manual`/`off` ohne `invalid`; Wert `"aot"`
      → `invalid` gefüllt, `policy_source == "invalid"`; unlesbares Mapping → `unreadable`.
- [ ] Step 3: `INCOMPATIBLE`-Paare testen (`agent-allowed`+`warn`, `agent-allowed`+`deny`) und
      die Normalisierung im Hook-Kontrakt (Ausgabe `agent-allowed`/`off`).
- [ ] Step 4: Render-Kontrakt testen: `render_merge_policy_block` liefert `""` genau bei
      (`manual`, `off`) ohne `invalid`; `render_merge_policy_notice` liefert `""` sonst nur bei
      fehlerfreier Auflösung.
- [ ] Step 5: `python3 -m pytest tests/test_merge_policy_resolver.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → rot; dann `scripts/lib/merge_policy.py`
      implementieren (reine stdlib-Funktionen, keine Seiteneffekte, kein Provider-Name im Code).
- [ ] Step 6: `merge_policy_violations` gegen den Schema-Kontrakt binden: je Verstoß genau eine
      Meldung mit Präfix `merge-policy.`; Test prüft `sync.py --validate`-Relevanz über den
      Rückgabewert, nicht über den CLI-Lauf.
- [ ] Step 7: `python3 -m pytest tests/test_merge_policy_resolver.py
      tests/test_merge_policy_schema.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 8: Commit `feat: add merge policy resolver`.

**Acceptance:** AC-2, AC-1 (Validator-Hälfte), AC-10 (Violation-Anteil).

### Task S1-T3: ADR `docs/adr/0011-merge-policy.md`

**Files:** Create `docs/adr/0011-merge-policy.md`
**Interfaces:** IC-1, IC-4, IC-8, IC-10 (Dokumentation der Entscheidungen D1, D2, D4, D12, D13,
D14). Produces: MADR-konformes ADR mit Kontext, Entscheidung, Konsequenzen; enthält wörtlich
„Default `manual` = gewünschte Autorität, nicht Ist-Zustand; Ist-Zustand heute = `agent-allowed`"
(RVW-783-15), die Aktor-Matrix-Kurzform (D12, offene Bestätigung OQ-9), die
Null-Rebaseline-Entscheidung (D13) und den Verweis `SPEC-merge-policy-783`.
Consumes: `docs/adr/0001`–`0010` als Nummern- und Formvorlage.
**Depends on:** S1-T2 · **Parallel:** —

- [ ] Step 1: Nächste freie Nummer bestätigen (`docs/adr/0001`–`0010` belegt, 0011 frei) und den Kopf nach
      dem bestehenden ADR-Format anlegen (Status `proposed`, Datum 2026-12-13, Issue #783).
- [ ] Step 2: Kontext: heutige Prosa-Lage (`rules/1-generic/delivery-contract.md:33`,
      `agents/1-generic/git.md:81`, `agents/1-generic/orchestrator.md:308`), der blinde Fleck
      `hook_guard_scan.py:852-854` und das Spannungsfeld Default.
- [ ] Step 3: Entscheidung mit den sechs D-IDs und den Optionsverweisen (a1, b1, c1, d1, e2, f1,
      g2); Konsequenzen mit Convention-boundary-Einstufung, drei Fehlerklassen und der
      Abhängigkeit von `dod-push-check.sh` (R10).
- [ ] Step 4: Pflichtsatz aus RVW-783-15 wörtlich einfügen; OQ-3, OQ-4 und OQ-9 als offene
      Mensch-Entscheidungen mit Default benennen.
- [ ] Step 5: `python3 scripts/doc-index-check.py --index docs/INDEX.md` → kein neues Finding für
      diesen Pfad (ADR-Verzeichnis nach bestehender Politik geführt).
- [ ] Step 6: Commit `docs: record merge policy decision`.

**Acceptance:** AC-17 (ADR-Hälfte).

### Task S1-T4: Schema-Pfad-Gate und Fixture-Rebaseline (IC-8)

**Files:** Modify `tests/test_orchestrator_topology_docs.py`;
Modify `tests/fixtures/topology-golden/schema-property-paths.json`; Modify `tests/README.md`
**Interfaces:** IC-8. Produces: `_AC26_ALLOWED_NEW_PROPERTY_PREFIXES` (`:1183-1209`) enthält
exakt `git.merge-policy`, `git.merge-enforcement`, `git.provider-overrides` plus Issue-Nummer und
Begründungssatz; der Spiegelkommentar steht an beiden in `:1181-1182` genannten Stellen
(Testdatei und `tests/README.md`); `schema-property-paths.json` ist um genau diese Pfade
rebaselined. Consumes: S1-T1-Schema, bestehender Negativ-Test
`test_schema_guard_still_catches_topology_gate_drift` (`:1444-1467`).
**Depends on:** S1-T1 · **Parallel:** —

- [ ] Step 1: `python3 -m pytest tests/test_orchestrator_topology_docs.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → rot mit der Pfadliste der drei neuen Properties.
- [ ] Step 2: Drei exakte Pfade in die Allowlist aufnehmen (kein Präfix `"git"`, damit der
      Negativ-Test scharf bleibt) und den Begründungssatz mit Issue-Nummer ergänzen.
- [ ] Step 3: Denselben Kommentar in `tests/README.md` spiegeln (RVW-783-10).
- [ ] Step 4: Das Fixture über das Sync-/Testwerkzeug neu erzeugen (kein Hand-Edit); Diff zeigt
      ausschließlich die drei neuen Pfade.
- [ ] Step 5: `python3 -m pytest tests/test_orchestrator_topology_docs.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → grün, inklusive `:1444-1467`.
- [ ] Step 6: Commit `test: allow merge policy schema paths`.

**Acceptance:** AC-12.

### Task S1-T5: S1-Abschluss (Verifikation)

**Files:** Modify `docs/plans/2026-12-13-merge-policy-783-plan.md`
**Interfaces:** Produces: Statuszeile „S1 complete" im Plan; Consumes: S1-T1 bis S1-T4.
**Depends on:** S1-T3, S1-T4 · **Parallel:** —

- [ ] Step 1: `python3 -m pytest tests/test_merge_policy_schema.py
      tests/test_merge_policy_resolver.py tests/test_orchestrator_topology_docs.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 2: `python3 scripts/sync.py --dry-run` und `python3 scripts/sync.py --validate` → rc 0;
      `python3 scripts/consistency-check.py` ohne neues ERROR-Finding.
- [ ] Step 3: `git diff --stat` für `tests/fixtures/topology-golden/orchestrator.*.md`,
      `baseline-aaed14c2-orchestrator.md`, `compact-golden/`, `slimming-golden/`,
      `standalone/agents/` leer (Null-Rebaseline-Invariante, Vorgriff auf AC-13).
- [ ] Step 4: Plan-Status auf `S1 complete` setzen; Commit
      `docs: close plan slice 1 for merge policy`.

**Acceptance:** AC-1, AC-2, AC-12 (Abschlusslauf).

### Task S2-T1: Guard-Primitive `merge-intent` und `merge-policy` (IC-3)

**Files:** Modify `hooks/1-generic/lib/hook_guard_policy.py`;
Create `tests/test_merge_policy_guard.py`
**Interfaces:** IC-3. Produces: `merge-intent <cwd>` als **zweiter** stdin-Leser im Dispatch
(`if command in ("sentinel", "merge-intent")`), Ausgabe genau eines von
`none`/`git-merge`/`pr-merge`/`api-merge`; `merge-policy <config-path> <provider>` als
argv-Leser mit Ausgabe `ok <policy> <enforcement> <policy_source> <enforcement_source>` oder
`error <token>` (`missing-config`, `unreadable`, `invalid`, `incompatible`), Exit `0` in beiden
Fällen und `≠0` nur bei falscher Argumentzahl. Consumes: `hook_shell_scan.py`-Tokenizer-Grenzen,
`hook_lifecycle_event.py:208-211` (`is_pr_merge`-Semantik als Vorlage), IC-2-Kontrakt.
**Depends on:** Gate 2 (OQ-3), Gate 4 (OQ-9), S1-T2 · **Parallel:** —

- [ ] Step 1: In `tests/test_merge_policy_guard.py` die Klassifikationsmatrix schreiben:
      `git merge origin/main` → `git-merge`; `git -C repo merge` → `git-merge`;
      `gh pr merge 42 --merge` → `pr-merge`; `gh api -X PUT repos/o/r/pulls/42/merge` →
      `api-merge`; `git status` → `none`; `echo "git merge"` → `none`;
      gemischte Liste `git add . && gh pr merge 1` → `pr-merge`.
- [ ] Step 2: Den Shell-Vertrag testen: genau ein Wort plus Zeilenende auf stdout, keine weitere
      Ausgabe; Exit `≠0` und leerer/unbekannter stdout werden vom Guard als `none` **plus** genau
      eine stderr-Warnung `ORCHESTRATOR_GUARD: merge-intent check produced no result;
      merge classification skipped.` behandelt (Verhalten in `tests/test_orchestrator_guard_hook.py`
      durch S2-T3 gepinnt, hier nur die Primitiv-Seite).
- [ ] Step 3: `python3 -m pytest tests/test_merge_policy_guard.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → rot.
- [ ] Step 4: `merge-intent` implementieren (Wrapper-Grammatik und globale Optionen wie
      `hook_guard_scan.py:60-68` überspringen; Adjazenzregel `pr`+`merge` nach `gh`; `/merge`
      gemeinsam mit `PUT` als `api-merge`; stärkste Klasse gewinnt) und im Dispatch als zweiten
      stdin-Leser eintragen.
- [ ] Step 5: `merge-policy` implementieren — gleicher Kontrakt wie IC-2, ohne Import aus
      `scripts/lib/`; verbotene Kombination normalisiert auf `agent-allowed`/`off` und meldet
      `error incompatible`; unlesbare Config meldet `error unreadable`.
- [ ] Step 6: `python3 -m pytest tests/test_merge_policy_guard.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/consistency-check.py` ohne
      neues Finding.
- [ ] Step 7: Commit `feat: classify merge intents in the guard primitives`.

**Acceptance:** AC-3 (Primitiv-Hälfte).

### Task S2-T2: Kernel-Parität und Kommentar an der Skip-Stelle (IC-3, N11)

**Files:** Modify `hooks/1-generic/lib/kernel/git_gate.py`;
Modify `hooks/1-generic/lib/hook_guard_scan.py`
**Interfaces:** IC-3-Parität. Produces: dieselbe Merge-Klassifikation im nicht deployten Kernel
(Mutationsmenge `:17-22`, dokumentierte Migrationsschuld `:6-8`); in `hook_guard_scan.py`
ausschließlich ein Kommentar an `:852-854`, der auf das neue Primitiv verweist. Unverändert:
Ausgabeformat mit genau fünf Wörtern (`impl:595-603`, `:631`, `:665-680`) und die
`MUTATING`-Menge (`:24`). Consumes: Klassifikationslogik aus S2-T1.
**Depends on:** S2-T1 · **Parallel:** PG-S2-A (mit S2-T3)

- [ ] Step 1: In `tests/test_merge_policy_guard.py` einen Kernel-Paritätstest ergänzen, der für
      die sieben Fälle aus S2-T1 dieselbe Klasse aus `git_gate` erwartet.
- [ ] Step 2: `python3 -m pytest tests/test_merge_policy_guard.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → rot für den Kernel-Fall.
- [ ] Step 3: Klassifikation in `git_gate.py` nachziehen; bestehende Mutationsprüfung
      unverändert lassen.
- [ ] Step 4: Kommentar an `hook_guard_scan.py:852-854` einfügen; keine Kategorie, kein Feld, kein
      Rückgabewert ändern.
- [ ] Step 5: `python3 -m pytest tests/test_merge_policy_guard.py
      tests/test_orchestrator_guard_hook.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün;
      5-Wort-Assertions der Bestandssuite unverändert grün.
- [ ] Step 6: Commit `refactor: mirror merge classification in the guard kernel`.

**Acceptance:** AC-3 (Parität), AC-16 (Scan-Format unverändert).

### Task S2-T3: Gate-Block, Aktor-Matrix und Denial-Message (IC-4)

**Files:** Modify `hooks/1-generic/orchestrator-guard-impl.sh`;
Modify `tests/test_orchestrator_guard_hook.py`
**Interfaces:** IC-4. Produces: eigener Block nach der Strict-Auflösung (`:761-783`) und
unmittelbar vor `if [ "$STRICT" = "true" ]` (`:796`), Begründung wörtlich wie beim BOM-Gate
(`:683-694`) ergänzt um „und nicht vom Strict-Exempt des Mutation-Gates übersprungen"; Aktor-
Matrix `human`/`agent:git`/`agent:other` aus `AGENT_ID` (`:267`), `EFFECTIVE_ROLE`,
`IS_GIT_SENTINEL` (`:495-509`), `SENTINEL_DISCARDED` (`:377-382`); Denial-Message mit Kopfzeile
`ORCHESTRATOR_GUARD: merge denied by policy '<policy>' (issue #783, spec SPEC-merge-policy-783).`,
Actor-Zeile, Quelle-Zeile und Ausweg-Zeile ohne `git merge`-Empfehlung; `warn` schreibt dieselbe
Information auf stderr und läuft weiter. Consumes: `merge-intent`, `merge-policy` aus S2-T1;
Aktor-Signale des bestehenden Skripts; Gate 4 (OQ-9).
**Depends on:** S2-T1, Gate 4 · **Parallel:** PG-S2-A (mit S2-T2)

- [ ] Step 1: In `tests/test_orchestrator_guard_hook.py` additive Fälle schreiben (kein
      bestehender Fall wird umgeschrieben): `manual`/`off` + `git`-Sentinel-Merge → exit 0 ohne
      zusätzliche stderr-Zeile; `deny` + `git`-Sentinel → exit 2; **Strict-Mode + `git`-Sentinel +
      `git merge` + `deny` → exit 2** (nicht exit 0 aus `:806-807`); `warn` → exit 0 dieses Gates
      mit stderr-Zeile; `merge-enforcement` unlesbar → Warnung mit `merge enforcement disabled`
      und kein Deny; Ask-Pfad (`:696-751`) unverändert.
- [ ] Step 2: `python3 -m pytest tests/test_orchestrator_guard_hook.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → rot für die neuen Fälle.
- [ ] Step 3: Block an der Platzierung aus IC-4 einfügen; Ausführung nur wenn
      `_MERGE_INTENT != none` **und** `_MERGE_ENFORCEMENT ∈ {warn, deny}`; `warn` ohne Exit.
- [ ] Step 4: Aktor-Matrix implementieren; nicht ermittelbarer Aktor fällt auf `human`
      (Freilassung, R11). Denial-Message exakt nach Wortlaut-Kontrakt, Kommando-Echo auf 200
      Zeichen begrenzt, keine Tokens/Secrets (Redaktionsmuster `hook_guard_policy.py:174-178`).
- [ ] Step 5: `python3 -m pytest tests/test_orchestrator_guard_hook.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → grün inklusive aller Bestandsfälle.
- [ ] Step 6: `python3 scripts/sync.py --dry-run` fehlerfrei; Commit
      `feat: gate merge commands by policy in the orchestrator guard`.

**Acceptance:** AC-4 (Gate-Hälfte), AC-5, AC-8.

### Task S2-T4: Message-Vertrag, Aktor-Matrix und Resolver/Hook-Parität (AC-9)

**Files:** Modify `tests/test_merge_policy_guard.py`
**Interfaces:** IC-2, IC-3, IC-4. Produces: sechs Aktor-Fälle (`agent:git` + `deny` → deny,
`agent:other` + `gh pr merge` → deny, `human` ohne Signale → kein Deny, `SENTINEL_DISCARDED=1` →
`agent:other` + deny, `agent-allowed`/`off` → kein neuer Deny), die Message-Inhaltsprüfung
(Kopf, Actor-Zeile, Quelle-Zeile, keine `git merge`-Auswegbehauptung) und die Paritätsmatrix über
acht Konfigurationen (vier zulässige Basis-Kombinationen mit und ohne Provider-Override) zwischen
`resolve_merge_policy` und dem Primitiv `merge-policy`. Consumes: S1-T2, S2-T1, S2-T3.
**Depends on:** S2-T3 · **Parallel:** —

- [ ] Step 1: Die sechs Aktor-Fälle als parametrisierte Matrix ergänzen; jeder Fall setzt nur die
      Guard-Signale, keine neue Payload-Auswertung.
- [ ] Step 2: Message-Assertions ergänzen: Präfix `ORCHESTRATOR_GUARD: merge denied by policy`,
      Actor- und Quelle-Zeile vorhanden, kein Vorschlag „merge from the main chat".
- [ ] Step 3: Die Paritätsmatrix schreiben — Python-Resolver und Shell-Primitiv auf dieselbe
      Testconfig, Vergleich von `policy`, `enforcement`, `policy_source`, `enforcement_source`;
      verbotene Kombination liefert auf beiden Seiten `incompatible` und `agent-allowed`/`off`.
- [ ] Step 4: `python3 -m pytest tests/test_merge_policy_guard.py
      tests/test_orchestrator_guard_hook.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün; bei
      Abweichung wird die Shell-Seite korrigiert, nie der Resolver-Kontrakt aufgeweicht.
- [ ] Step 5: Commit `test: pin merge actor matrix and resolver parity`.

**Acceptance:** AC-4 (Test-Hälfte), AC-5 (Message), AC-9.

### Task S2-T5: S2-Abschluss (Verifikation)

**Files:** Modify `docs/plans/2026-12-13-merge-policy-783-plan.md`
**Interfaces:** Produces: Statuszeile „S2 complete"; Consumes: S2-T1 bis S2-T4.
**Depends on:** S2-T2, S2-T4 · **Parallel:** —

- [ ] Step 1: `python3 -m pytest tests/test_merge_policy_guard.py
      tests/test_orchestrator_guard_hook.py tests/test_merge_policy_resolver.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 2: `python3 scripts/sync.py --dry-run`, `python3 scripts/sync.py --validate`,
      `python3 scripts/consistency-check.py` → rc 0.
- [ ] Step 3: `git diff --stat` für `hooks/1-generic/dod-push-check.sh`,
      `hooks/1-generic/repo-containment-impl.sh` und den Ask-Block (`impl:696-751`) leer.
- [ ] Step 4: Plan-Status auf `S2 complete` setzen; Commit
      `docs: close plan slice 2 for merge policy`.

**Acceptance:** AC-3, AC-4, AC-5, AC-8, AC-9 (Abschlusslauf), AC-16.

### Task S3-T1: Render-Testmatrix (Red-Phase, IC-5/IC-10)

**Files:** Create `tests/test_merge_policy_render.py`
**Interfaces:** IC-5, IC-10. Produces: Tests `test_default_render_has_empty_policy_block`,
`test_policy_block_names_mode_source_and_enforcement`, `test_capability_gated_claim`,
`test_capability_absent_claim_is_convention_only`, `test_manual_deny_block_names_human_exception`,
`test_no_merge_variable_leaks_into_render`, `test_anchor_lines_are_adjacent_without_policy`,
`test_capability_name_is_spelled_exactly`, `test_invalid_config_renders_failsafe_notice`.
Consumes: `substitute()` (`variables.py:1074`, Muster `tests/test_git_section_variables.py:88`),
`tests/test_git_sentinel_gh_scope.py:32` (`_EXPECTED_SCOPE_WITHOUT`-Muster für den Byte-Fallback).
**Depends on:** Gate 3 (OQ-4), Gate 1, S1-T2 (Templates zu diesem Zeitpunkt unverändert)
· **Parallel:** —

- [ ] Step 1: Default-Fall schreiben: `MERGE_POLICY_BLOCK == ""`, `MERGE_POLICY_NOTICE == ""`,
      `MERGE_GATE_ENABLED == "false"`; Render von `agents/1-generic/git.md` und
      `agents/1-generic/orchestrator.md` mit dem Default-Variablensatz enthält kein
      `{{MERGE_`-Literal.
- [ ] Step 2: Anker-Adjazenz schreiben: die Zeilen vor und nach der Einfügestelle stehen direkt
      aufeinander (keine zusätzliche Leerzeile, kein Marker-Rest).
- [ ] Step 3: Opt-in-Fälle schreiben: `agent-allowed`/`off` mit Capability → Block nennt
      Modus-Wert, Herkunft `project`/`provider-override` und „enforced by the orchestrator guard
      for attributed agent calls"; ohne Capability → „prompt-level convention only, no verified
      hook wiring"; `manual`/`deny` → Block nennt die `human`-Ausnahme.
- [ ] Step 4: Negativfälle schreiben: Fail-safe-Hinweis bei ungültiger Config; exakte Schreibweise
      `merge-gate-hook` (Tippfehler-Variante muss im Test als nicht-deklariert erkannt werden).
- [ ] Step 5: `python3 -m pytest tests/test_merge_policy_render.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → rot (Variablen fehlen).
- [ ] Step 6: Commit `test: pin merge policy rendering contract`.

**Acceptance:** AC-6 (Testanteil), AC-7 (Testanteil).

### Task S3-T2: Variablen-Registrierung und Fail-safe-Gate (IC-5)

**Files:** Modify `scripts/lib/config.py`; Modify `scripts/lib/variables.py`;
Modify `scripts/lib/consistency/placeholders.py`
**Interfaces:** IC-5. Produces: `build_variables` setzt `MERGE_POLICY_BLOCK`,
`MERGE_POLICY_NOTICE`, `MERGE_POLICY_MODE`, `MERGE_ENFORCEMENT`, `MERGE_GATE_ENABLED`
(Gate-Invariante: `"true"` genau dann, wenn Block oder Notice nicht leer ist);
`_VARIABLE_FALLBACKS` (`:266-292`) führt alle fünf; `_FALSE_DEFAULT_CONDITIONALS` (`variables.py:104`)
führt `MERGE_GATE_ENABLED`; `_BUILTIN_VARS` (`placeholders.py:12-37`) führt alle sechs inklusive
`MERGE_GATE_CLAIM`. Consumes: `resolve_merge_policy` und die beiden Render-Funktionen aus S1-T2,
Muster `AUTO_COMMIT_ENABLED`/`AUTO_COMMIT_BLOCK` (`config.py:3488-3502`, Fail-safe-Gate
`:3491-3496`).
**Depends on:** S3-T1 · **Parallel:** PG-S3-A (mit S3-T3)

- [ ] Step 1: `MERGE_GATE_ENABLED` in `_FALSE_DEFAULT_CONDITIONALS` eintragen; ohne diesen
      Eintrag rendert der Block immer (Default-true `:843-853`) und AC-7 bricht.
- [ ] Step 2: Die fünf Variablen in `build_variables` aus der Auflösung ableiten; Gate-Invariante
      als eine Zuweisung, damit Block und Gate nicht auseinanderlaufen können.
- [ ] Step 3: `_VARIABLE_FALLBACKS` und `_BUILTIN_VARS` ergänzen (`MERGE_GATE_CLAIM` mit Default
      `"prompt-level convention only, no verified hook wiring"`).
- [ ] Step 4: Fail-safe-Pfad: bei `invalid`/`unreadable`/`incompatible` füllt
      `render_merge_policy_notice` den Hinweis und `MERGE_GATE_ENABLED` wird `"true"`.
- [ ] Step 5: `python3 -m pytest tests/test_merge_policy_render.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → Default- und Adjazenz-Fälle grün, Opt-in-Fälle
      weiter rot (Templates fehlen noch); `python3 scripts/consistency-check.py` ohne
      Placeholder-Leak.
- [ ] Step 6: Commit `feat: expose merge policy as render variables`.

**Acceptance:** AC-6 (Variablen-Anteil), AC-7.

### Task S3-T3: Capability `merge-gate-hook` und Claim-Funktion (IC-10)

**Files:** Modify `config/ai-providers.yaml`; Modify `scripts/lib/agent_sync.py`
**Interfaces:** IC-10, IC-5. Produces: `capabilities`-Liste je Provider-Eintrag um
`merge-gate-hook` erweitert — nur bei Providern, deren Eintrag `provider_hooks_supported(pc)`
erfüllt (`providers.py:1177`: `has_hooks` **und** `hook_protocol ∈ SUPPORTED_HOOK_PROTOCOLS`
`:1163-1167`); in `agent_sync.py` die reine Funktion
`_merge_gate_claim_vars(pc) -> dict[str, str]` (Muster `_git_sentinel_scope_vars` `:743`), in
`_build_provider_vars` (`:803`) eingebunden, liefert `MERGE_GATE_CLAIM`. Consumes: S3-T2
(Variablen-Default), `provider_has_capability` (`providers.py:885-893`, Absenz = `False`).
**Depends on:** S3-T1 · **Parallel:** PG-S3-A (mit S3-T2)

- [ ] Step 1: Für jeden Provider-Eintrag `provider_hooks_supported(pc)` prüfen (nicht raten):
      `hook_protocol: claude-code-json` (`:32`) und `hook_protocol: antigravity-hooks-json`
      (`:367`) qualifizieren; der Codex-Eintrag mit `has_hooks: true` ohne `hook_protocol`
      (`:1051-1054`, Begründung `:1045-1054`) erhält die Capability **nicht**.
- [ ] Step 2: `merge-gate-hook` additiv in die jeweilige `capabilities`-Liste eintragen; keine
      bestehende Capability entfernen oder umbenennen.
- [ ] Step 3: `_merge_gate_claim_vars(pc)` implementieren — rein, ohne I/O, ohne Provider-Name;
      Flag gesetzt → `"enforced by the orchestrator guard for attributed agent calls"`, nicht
      gesetzt → `"prompt-level convention only, no verified hook wiring"`.
- [ ] Step 4: `python3 -m pytest tests/test_merge_policy_render.py
      tests/test_git_sentinel_gh_scope.py tests/test_template_slimming_equivalence.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → Capability-Fälle grün, Fallback-Fälle
      byte-identisch.
- [ ] Step 5: `python3 scripts/sync.py --validate` rc 0; `grep -nE 'provider *(==|!=) *["'"'"']'`
      über die geänderten Python-Dateien → 0 neue Treffer (AC-15).
- [ ] Step 6: Commit `feat: declare merge gate hook capability`.

**Acceptance:** AC-6 (Capability-Anteil), AC-15.

### Task S3-T4: Render-Stellen in Templates und Rule (IC-5, IC-9)

**Files:** Modify `agents/1-generic/git.md`; Modify `agents/1-generic/orchestrator.md`;
Modify `rules/1-generic/delivery-contract.md`
**Interfaces:** IC-5, IC-9. Produces: `{{#if MERGE_GATE_ENABLED}}`-Block mit
`{{MERGE_POLICY_BLOCK}}` und `{{MERGE_POLICY_NOTICE}}` in `git.md` unmittelbar nach dem
#1172-Absatz (`:83`) und in `orchestrator.md` **außerhalb** des `{{#if ROLE_GIT_ACTIVE}}`-Blocks
nach `:309`; in `delivery-contract.md` ein zusätzlicher Satz in DC-8 (`:33`) mit Default
`manual`/`off`, der Grenze „`agent-allowed` erweitert nur die Autorität, DC-8 bleibt unverändert",
den Akteuren (`agent:git`, `agent:other`; `human` ausgenommen) und dem Verweis
`SPEC-merge-policy-783`. Unverändert: DC-9 (`:37`), der Branch-Cleanup-Verweis, die Marker in
`rules/1-generic/use-orchestrator.md` (N8). Consumes: S3-T2, S3-T3, Wortlaut aus IC-4/IC-9.
**Depends on:** S3-T2, S3-T3 · **Parallel:** —

- [ ] Step 1: Block in `git.md` einfügen; Marker stehen in eigenen Zeilen, damit die
      Zeilenumbrüche konsumiert werden (`variables.py:877-880`) und keine Leerzeile bleibt.
- [ ] Step 2: Block in `orchestrator.md` **nach** `:309` einfügen, nicht in den ROLE_GIT_ACTIVE-Zweig
      (Lehre aus `docs/superpowers/plans/2026-11-11-phase-d.md:189`).
- [ ] Step 3: DC-8-Satz ergänzen; `#783` **nicht** erneut nennen, nur `SPEC-merge-policy-783`;
      DC-9 und der Cleanup-Verweis bleiben byte-gleich.
- [ ] Step 4: `python3 -m pytest tests/test_merge_policy_render.py`
      `tests/test_merge_pattern_docs.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 5: `python3 scripts/sync.py --dry-run` fehlerfrei; `git diff --stat` für
      `tests/fixtures/topology-golden/`, `compact-golden/`, `slimming-golden/`,
      `standalone/agents/` leer (Null-Rebaseline).
- [ ] Step 6: Commit `docs: render the effective merge policy in prompts and rule`.

**Acceptance:** AC-6 (Render-Anteil), AC-14 (keine Zweitnennung), AC-16 (DC-9 unverändert).

### Task S3-T5: Pin-Invarianten, Slimming-Equivalence und Null-Diff-Nachweis (IC-8)

**Files:** Modify `tests/test_merge_pattern_docs.py`;
Modify `tests/test_template_slimming_equivalence.py`;
Modify `docs/plans/2026-12-13-merge-policy-783-plan.md`
**Interfaces:** IC-8. Produces: `count("#783") == 1` und `count("#1172") == 1` für
`agents/1-generic/git.md` und `agents/1-generic/orchestrator.md` zusätzlich zum bestehenden
Rule-Pin (`rules/1-generic/use-orchestrator.md:51-52`); die capability-sensitive
Render-Erwartung in `test_template_slimming_equivalence.py` (`:1440-1443`) ist um die neue
Capability ergänzt, ohne Golden-Erwartung zu verschieben; Statuszeile „S3 complete".
Consumes: S3-T4, `tests/test_git_sentinel_gh_scope.py:32`-Muster für Byte-Identität.
**Depends on:** S3-T4 · **Parallel:** —

- [ ] Step 1: Die zwei Zähler-Pins für `git.md` und `orchestrator.md` ergänzen (RVW-783-6); der
      Satz-Lage-Pin bleibt ausschließlich für `use-orchestrator.md`.
- [ ] Step 2: `python3 -m pytest tests/test_merge_pattern_docs.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → grün; eine temporäre zweite `#783`-Nennung im
      Testentwurf muss rot werden (Negativprobe einmalig, dann zurücknehmen).
- [ ] Step 3: `tests/test_template_slimming_equivalence.py` prüfen und nur additiv anpassen, damit
      die Capability-Liste die neue Deklaration kennt; Golden-Dateien unverändert.
- [ ] Step 4: `python3 -m pytest tests/test_template_slimming_equivalence.py
      tests/test_orchestrator_topology_docs.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 5: `git diff --stat` für `tests/fixtures/topology-golden/orchestrator.*.md` (13),
      `baseline-aaed14c2-orchestrator.md`, `compact-golden/orchestrator.md`,
      `slimming-golden/{git,orchestrator}.md`, `standalone/agents/{git,orchestrator}.md` leer →
      **0 generierte Dateien**; jeder Diff wäre ein Platzierungsfehler und wird in S3-T4 an der
      Ursache behoben.
- [ ] Step 6: Plan-Status auf `S3 complete` setzen; Commit
      `test: pin merge policy counters and slimming equivalence`.

**Acceptance:** AC-13, AC-14, AC-6 (Slimming-Anteil).

### Task S4-T1: Consistency-Check `merge-policy.*` (IC-6)

**Files:** Create `scripts/lib/consistency/merge_policy.py`;
Modify `scripts/lib/cli_commands.py`; Create `tests/test_merge_policy_consistency.py`
**Interfaces:** IC-6. Produces:
`check_merge_policy(agent_meta_root: Path, config_path: Path | None = None) -> list[Finding]` mit
den sieben IDs `merge-policy.invalid`, `merge-policy.incompatible`, `merge-policy.unreadable`,
`merge-policy.unknown-key` (ERROR), `merge-policy.no-hook-support` (WARNING),
`merge-policy.capability-mismatch`, `merge-policy.render-drift` (ERROR); Registrierung als
Import+Aufruf in `cli_commands.py` (`:892-894`, `:2110-2111`). Consumes: `merge_policy_violations`
(S1-T2), `provider_has_capability`/`provider_hooks_supported` (`providers.py:885`, `:1177`),
Muster `subagent_permissions.py:100-127`.
**Depends on:** S1-T2, S3-T3 · **Parallel:** PG-S4-A (mit S4-T2, S4-T3)

- [ ] Step 1: `tests/test_merge_policy_consistency.py` mit je einer Probe pro Finding schreiben:
      `deny` ohne Capability → genau ein `no-hook-support` und `rc 0`; `merge-enforcement:
      "denny"` → `invalid`; `git: {merge-polcy: manual}` → `unknown-key`;
      `agent-allowed`+`deny` → `incompatible`; nicht parsebare `project.yaml` → `unreadable`
      ohne Crash; Capability ohne `provider_hooks_supported` → `capability-mismatch`; gerenderter
      Block widerspricht der Auflösung → `render-drift`; fehlende Config → `[]`.
- [ ] Step 2: `python3 -m pytest tests/test_merge_policy_consistency.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → rot.
- [ ] Step 3: `check_merge_policy` implementieren; ERROR schlägt `sync.py --validate` fehl,
      WARNING lässt `rc 0`.
- [ ] Step 4: In `cli_commands.py` an beiden Registrierungsstellen einbinden, ohne die
      Reihenfolge bestehender Checks zu verändern.
- [ ] Step 5: `python3 -m pytest tests/test_merge_policy_consistency.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/consistency-check.py` rc 0
      für das unveränderte Repo (kein `git`-Block, Default-Opt-in).
- [ ] Step 6: Commit `feat: check merge policy consistency`.

**Acceptance:** AC-10.

### Task S4-T2: Admin-Server-Validierung und Endpoint-Test (IC-7)

**Files:** Modify `scripts/admin-server.py`; Modify `tests/test_admin_server.py`
**Interfaces:** IC-7. Produces: serverseitige Prüfung der zwei neuen Felder vor dem Schreiben —
unbekannter Enum-Wert → HTTP 400; Kombination `agent-allowed`+`deny` → HTTP 400; Schreiben von
`provider-overrides` mit unbekanntem Provider-Schlüssel → HTTP 400; in allen Fällen bleibt
`project.yaml` byte-unverändert. `PROJECT_WRITABLE_SECTIONS` (`:274`) bleibt unverändert.
Consumes: IC-1-Enums, IC-2-`INCOMPATIBLE`, bestehender Schreibpfad
`PUT /api/config/project/section`.
**Depends on:** S1-T2 · **Parallel:** PG-S4-A (mit S4-T1, S4-T3)

- [ ] Step 1: In `tests/test_admin_server.py` den Endpoint-Test schreiben: gültiger Wert wird
      geschrieben; `merge-policy: "aot"` → 400; `agent-allowed` + `deny` → 400; unbekannter
      Provider-Schlüssel unter `provider-overrides` → 400; nach jedem 400 ist die Datei
      byte-gleich (Hash-Vergleich); ohne gesetzte Felder entstehen keine Schlüssel.
- [ ] Step 2: `python3 -m pytest tests/test_admin_server.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → rot für die 400-Fälle.
- [ ] Step 3: Validierung im Schreibpfad ergänzen (Fehlerabbildung vor dem Dateischreiben, gleiche
      Quelle wie IC-2, keine zweite Regelkopie im HTML).
- [ ] Step 4: `python3 -m pytest tests/test_admin_server.py
      tests/test_admin_server_lifecycle_smoke.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 5: Commit `feat: validate merge policy fields in the admin server`.

**Acceptance:** AC-11 (Server-Hälfte).

### Task S4-T3: Admin-UI-Felder und Hilfetext-Marker (IC-7)

**Files:** Modify `docs/ui/admin-ui.html`; Modify `docs/api/admin-ui-reference.md`
**Interfaces:** IC-7. Produces: in der Sektion `/project/git` (`:1654`) die drei Steuerelemente
`git-merge-policy` (Werte `manual`/`agent-allowed`), `git-merge-enforcement` (`off`/`warn`/`deny`)
und `git-merge-policy-provider-override` mit Hilfetext und Quellenanzeige, eingebunden in
`saveProjectSection("git", <sektion>)` im Fließtext der UI-Datei (`:8144`); in
`docs/api/admin-ui-reference.md` je ein
`<!-- help-id: field-git-merge-policy -->`-Block für jedes neue Feld (`docs.ui_help_mappings`,
`scripts/lib/consistency/docs.py:64,91`). Consumes: IC-1-Enums, IC-7-Hilfetext-Kerne.
**Depends on:** S1-T1 · **Parallel:** PG-S4-A (mit S4-T1, S4-T2)

- [ ] Step 1: Drei Auswahlfelder im Formular (`:8124-8165`) ergänzen; Werte exakt aus IC-1/IC-7,
      Hilfetext-Kern je Feld wörtlich, Quellenanzeige für den aufgelösten Wert.
- [ ] Step 2: Sicherstellen, dass ohne gesetzte Felder **kein** Schlüssel geschrieben wird (kein
      stilles Materialisieren von `manual`/`off`).
- [ ] Step 3: Drei `help-id`-Blöcke in `admin-ui-reference.md` nach dem `### Git`-Abschnitt
      (`:187-197`, Muster `:188`) ergänzen — `field-git-merge-policy`,
      `field-git-merge-enforcement`, `field-git-merge-policy-provider-override`.
- [ ] Step 4: `python3 scripts/consistency-check.py` → kein `docs.ui_help_mappings`-Finding;
      `grep -c "git-merge-enforcement" docs/ui/admin-ui.html` ≥ 2.
- [ ] Step 5: `python3 -m pytest tests/test_admin_server.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 6: Commit `feat: expose merge policy fields in the admin ui`.

**Acceptance:** AC-11 (UI-Hälfte), AC-17 (Help-IDs).

### Task S4-T4: CHANGELOG und Doku-Index

**Files:** Modify `CHANGELOG.md`; Modify `docs/INDEX.md`
**Interfaces:** IC-8 (Doku-Folgen), OQ-8. Produces: Feature-Eintrag für die Merge-Policy plus
Korrekturvermerk zur Fehlzuordnung `docs/plans/2026-10-06-bugfix-wave-plan.md:307` (die
Plan-Datei bleibt als Zeitdokument unverändert); in `docs/INDEX.md` genau eine Spec-Zeile für
`SPEC-merge-policy-783` mit konsistentem `## specs (n)`-Zähler (Politik
`scripts/lib/consistency/doc_index.py`). Consumes: alle vorherigen Scheiben.
**Depends on:** S4-T1, S4-T2, S4-T3 · **Parallel:** —

- [ ] Step 1: `CHANGELOG.md`-Eintrag im bestehenden Format ergänzen (Feature, Verweis #783,
      `SPEC-merge-policy-783`, Default-Invariante).
- [ ] Step 2: Korrekturvermerk zu `bugfix-wave-plan:307` aufnehmen; die historische Plan-Datei
      nicht ändern.
- [ ] Step 3: `docs/INDEX.md` prüfen und die Spec-Zeile samt Zähler anpassen; als letzte Datei der
      letzten Scheibe anfassen (R8, gemeinsamer Berührungspunkt mit dem HACS-Strang).
- [ ] Step 4: `python3 scripts/doc-index-check.py --index docs/INDEX.md` → kein
      `doc-index.missing-entry` und kein Zähler-Finding.
- [ ] Step 5: Commit `docs: record merge policy in changelog and index`.

**Acceptance:** AC-17 (CHANGELOG/Index-Hälfte).

### Task S4-T5: Gesamtverifikation und Abschlussstatus

**Files:** Modify `docs/plans/2026-12-13-merge-policy-783-plan.md`
**Interfaces:** Produces: Statuszeile „complete" plus Abschlussnotiz (Null-Rebaseline,
Restrisiken R10/R11); Consumes: S1-T5 bis S4-T4.
**Depends on:** S4-T4 · **Parallel:** —

- [ ] Step 1: `python3 -m pytest tests/test_merge_policy_schema.py
      tests/test_merge_policy_resolver.py tests/test_merge_policy_guard.py
      tests/test_merge_policy_render.py tests/test_merge_policy_consistency.py
      tests/test_merge_pattern_docs.py tests/test_orchestrator_guard_hook.py
      tests/test_orchestrator_topology_docs.py tests/test_admin_server.py
      tests/test_template_slimming_equivalence.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 2: `python3 scripts/sync.py --dry-run`, `--validate`, `--check`,
      `python3 scripts/consistency-check.py`, `python3 scripts/doc-index-check.py --index
      docs/INDEX.md` → rc 0.
- [ ] Step 3: AC-15-Negativprobe: `grep -nE 'provider *(==|!=) *["'"'"']'` über die geänderten
      Python-/Shell-Dateien → 0 neue Treffer; `provider_literals`-Suite grün.
- [ ] Step 4: AC-16-Probe: `git diff --stat` leer für `hooks/1-generic/dod-push-check.sh`,
      `hooks/1-generic/repo-containment-impl.sh`, `rules/1-generic/branch-guard.md`,
      `rules/1-generic/use-orchestrator.md`; 5-Wort-Assertions von `hook_guard_scan` grün.
- [ ] Step 5: AC-13-Probe: `git diff --stat` leer für alle Golden-Pfade (0 generierte Dateien).
- [ ] Step 6: Plan-Status auf `complete` setzen; Commit
      `docs: close merge policy plan`.

**Acceptance:** AC-13, AC-15, AC-16, AC-17 (Abschlusslauf), AC-1 bis AC-12 (Regressionslauf).

## Verifikations-Kommandos je Scheibe

**S1** (`feat/merge-policy-783-s1`): `python3 -m pytest tests/test_merge_policy_schema.py
tests/test_merge_policy_resolver.py tests/test_orchestrator_topology_docs.py -q
--basetemp=/var/tmp/agent-meta-pytest` · `python3 scripts/sync.py --dry-run` ·
`python3 scripts/sync.py --validate` · `python3 scripts/consistency-check.py`

**S2** (`feat/merge-policy-783-s2`): `python3 -m pytest tests/test_merge_policy_guard.py
tests/test_orchestrator_guard_hook.py -q --basetemp=/var/tmp/agent-meta-pytest` ·
`python3 scripts/sync.py --dry-run` · `python3 scripts/sync.py --validate` ·
`python3 scripts/consistency-check.py`

**S3** (`feat/merge-policy-783-s3`): `python3 -m pytest tests/test_merge_policy_render.py
tests/test_merge_pattern_docs.py tests/test_template_slimming_equivalence.py
tests/test_git_sentinel_gh_scope.py -q --basetemp=/var/tmp/agent-meta-pytest` ·
`python3 scripts/sync.py --dry-run` · `python3 scripts/sync.py --validate` ·
`python3 scripts/sync.py --check` · `git diff --stat` über alle Golden-Pfade (leer)

**S4** (`feat/merge-policy-783-s4`): `python3 -m pytest tests/test_merge_policy_consistency.py
tests/test_admin_server.py tests/test_admin_server_lifecycle_smoke.py -q
--basetemp=/var/tmp/agent-meta-pytest` · `python3 scripts/sync.py --validate` ·
`python3 scripts/consistency-check.py` · `python3 scripts/doc-index-check.py --index
docs/INDEX.md`

**Querschnitt je Task:** `python3 -m pytest tests/test_merge_policy*.py -q
--basetemp=/var/tmp/agent-meta-pytest` (schnelle Policy-Suite) plus die im Task genannten
Dateien.

## Risiko- und Blast-Radius

- **R-1 (fail-closed-Infrastruktur):** Der Guard-Pfad in
  `hooks/1-generic/orchestrator-guard-impl.sh` ist fail-closed (Klassifizierer-Crash `:626-635`,
  Strict-Reader `:780-783`). Ein falsch platzierter Block kann entweder zu früh (vor der
  Strict-Auflösung, ohne `CONFIG_FILE`) oder zu spät (hinter dem Exempt) greifen. Minderung:
  Platzierung exakt nach `:761-783` und vor `:796` (BOM-Gate-Muster `:683-694`), S2-T3 prüft
  „Strict-Mode + `git`-Sentinel + `git merge` → exit 2", S2-T5 prüft den Ask-Pfad als unverändert.
- **R-2 (Lücke `hook_guard_scan.py:852-854`):** jedes Kommandowort ≠ `git` verlässt den Scan ohne
  Mutationsprüfung; ohne das neue Primitiv bleibt `gh pr merge` ungeprüft (R2 der Spec). Minderung:
  eigenes Primitiv (N11, kein 6. Feld), S2-T1-Klassifikationsmatrix, Parität in `git_gate.py`;
  Gate 2 (OQ-3) entscheidet vorher über den Geltungsbereich.
- **R-3 (Strict-Mode-Bypass `impl:806-807`):** der Strict-Exempt für `git`/Orchestrator-Sentinel
  beendet den Hook mit `exit 0`, bevor das Mutation-Gate (`:826`) greift; ein Block dahinter wäre
  auf Sentinel-Pfaden wirkungslos. Minderung: Platzierungsanker aus IC-4, Testfall in S2-T3.
- **R-4 (Pin `tests/test_merge_pattern_docs.py`):** der Zähler `#783 == 1` ist heute nur für
  `rules/1-generic/use-orchestrator.md` gepinnt (`:51-52`); die neuen Zähler-Pins für `git.md`
  und `orchestrator.md` machen die Design-Constraint erstmals testfest (AC-14). Minderung: der
  neue Policy-Text referenziert `SPEC-merge-policy-783`, nie `#783`; S3-T5 prüft die
  Negativprobe einmalig.
- **R-5 (Schema-Pfad-Fixture):** `tests/fixtures/topology-golden/schema-property-paths.json` hängt
  am Schema, nicht am Render, und muss in S1 rebaselined werden (`:1424`); ein zu breites
  Allowlist-Präfix (`"git"`) würde den Negativ-Test `:1444-1467` entwerten. Minderung: exakte
  Pfade, Rebaseline per Werkzeug, S1-T4.
- **R-6 (AC-7-Invariante, Default byte-identisch):** `MERGE_GATE_ENABLED` muss in
  `_FALSE_DEFAULT_CONDITIONALS` stehen, sonst rendert der Block immer (Default-true `:843-853`)
  und die 19 Golden-Artefakte diffen. Minderung: S3-T2 Schritt 1, AC-7-Tests in S3-T1, Null-Diff
  als Abschlusskriterium in S3-T5 und S4-T5; ein Diff wird an der Ursache behoben, nie
  rebaselined.
- **R-7 (`provider_has_capability`-Fallback):** fehlende Deklaration liefert `False` ohne Fehler
  (`providers.py:885-893`) — ein Tippfehler im Capability-Namen bleibt still. Minderung: exakte
  Schreibweise als Testfall in S3-T1, `merge-policy.capability-mismatch` als ERROR in S4-T1,
  Deklarationsregel über `provider_hooks_supported` (`:1177`).
- **R-8 (Push-to-main, R10 der Spec):** die Policy klassifiziert `git push origin main` nicht;
  Vollständigkeit hängt an `dod-push-check.sh` (`enabled_by_default: false`, `:8`). Minderung:
  Rollout-Hinweis in S4-T4/S4-T5 (Projekt prüfen, ob der Push-Hook aktiv ist); keine
  Intent-Erweiterung.
- **R-9 (Parallelarbeit HACS, R8 der Spec):** gemeinsame Berührungspunkte sind ausschließlich
  `docs/INDEX.md` und `CHANGELOG.md` (beide in S4, zuletzt). Minderung: kein Task berührt
  `rules/2-platform/**`, `agents/2-platform/**`, `tests/test_platform_hacs_preset.py`,
  `templates/docs/**`; S4 wird zuletzt gemergt beziehungsweise rebased.
- **R-10 (zwei Wahrheiten):** Resolver (Python) und Hook-Primitiv (Shell) implementieren denselben
  Kontrakt doppelt. Minderung: AC-9-Paritätsmatrix in S2-T4, jede künftige Änderung berührt beide
  Seiten.

## Offene Punkte

**Mensch-Entscheidungen (Gate-Vorbedingungen)**

1. **OQ-3 — Geltungsbereich `gh`/REST (vor S2, Gate 2):** ja oder nein; ohne Bestätigung bleibt S2
   bei `git merge`/`merge`-Token und die Lücke wird in Message und ADR benannt.
2. **OQ-4 — Provider ohne Hook-Verdrahtung (vor S3, Gate 3):** Prosa-Durchsetzung mit WARNING
   (Spec-Default) oder härtere Variante; die Entscheidung setzt `MERGE_GATE_CLAIM` und den
   Umgang mit `merge-policy.no-hook-support`.
3. **OQ-9 — Gate-Ausnahme (vor S2, Gate 4):** Bestätigung von (e2) aus IC-4 (Vorschlag
   `agent:git`/`agent:other` als Adressaten, `human` ausgenommen) inklusive des dokumentierten
   Restrisikos R11.

**Entschieden (kein Gate, nur Referenz)**

4. **OQ-1:** entschieden auf (a1) — `git.merge-policy` + `git.merge-enforcement` innerhalb des
   bestehenden `git`-Blocks; kein Kompatibilitätsrisiko, kein Konsument im Repo;
   `tests/test_config_null_blocks.py` bleibt unverändert (RVW-783-16).
5. **OQ-2:** entschieden — kein Modus `auto` (N9), Schema listet ihn nicht.
6. **OQ-5:** entschieden — `manual` ist die gewünschte Autorität, der Ist-Zustand ist
   `agent-allowed`; der Satz steht im ADR (S1-T3).
7. **OQ-6:** fachlich beantwortet — `api-merge` deckt nur die belegten Formen (`-X PUT` auf
   `/pulls/<N>/merge`); GraphQL bleibt `none` (Vorbehalt, Anhang B der Spec).
8. **OQ-7:** fachlich beantwortet — keine eigene UI-Hervorhebung für `warn`; der Hilfetext nennt
   die Semantik (S4-T3).
9. **OQ-8:** fachlich beantwortet — nur `CHANGELOG.md`-Vermerk, die historische Plan-Datei bleibt
   unverändert (S4-T4).

## Nicht-Ziele

- **Keine Implementierung durch diesen Plan:** keine Datei der 34er-Liste wird hier geändert;
  dieser Plan beschreibt Tasks, Reihenfolge, Ownership und Nachweise.
- **Keine OS-/GitHub-Branch-Protection:** weder Rulesets noch Required-Reviews noch
  Merge-Queue-Konfiguration; die Policy bleibt eine Harness-Konvention (N10).
- **Keine `auto_commit`-Änderung:** kein gemeinsamer Key, kein gemeinsamer Resolver, keine
  gemeinsame UI-Sektion (N2).
- **Keine `dod-push-check.sh`-Änderung:** Push-Compliance bleibt eine andere Grenze (N3, D11);
  `git push origin main` wird nicht klassifiziert.
- **Keine Render-Rebaseline:** 0 generierte Dateien in allen Scheiben (AC-13); kein Eingriff in
  `tests/fixtures/topology-golden/orchestrator.*.md`, `baseline-aaed14c2-orchestrator.md`,
  `compact-golden/`, `slimming-golden/`, `standalone/agents/`.
- **Keine Änderung an `agents/1-generic/_reference-agent.md`** (A2A-Merging, N7), an
  `rules/1-generic/use-orchestrator.md` (N8) oder am 5-Wort-Ausgabeformat von
  `hook_guard_scan.py` (N11).
- **Kein Push, kein PR, kein Merge** im Rahmen der Planerstellung.

## Self-Review (Spec ↔ Task ↔ Nachweis)

| AC | IC | Task(s) | Nachweis |
|---|---|---|---|
| AC-1 | IC-1, IC-2 | S1-T1, S1-T2, S1-T5 | `tests/test_merge_policy_schema.py` (Enum, Default, `additionalProperties`-Negativfall), `merge_policy_violations`-Präfix |
| AC-2 | IC-1, IC-2 | S1-T2, S1-T5 | Precedence-Matrix mit mind. 8 Fällen inkl. `git: null` und `provider-overrides: null` |
| AC-3 | IC-3 | S2-T1, S2-T2, S2-T5 | Klassifikationsmatrix (`git-merge`, `pr-merge`, `api-merge`, `none`), Exit-/stdout-Kontrakt, Kernel-Parität |
| AC-4 | IC-4 | S2-T3, S2-T4 | Aktor-Matrix (sechs Fälle), `SENTINEL_DISCARDED`-Fall, kein Deny unter `agent-allowed`/`off` |
| AC-5 | IC-4 | S2-T3, S2-T4, S2-T5 | Strict-Mode + Sentinel + `git merge` → exit 2; Message ohne `git merge`-Ausweg; `warn` ohne Exit |
| AC-6 | IC-5, IC-9, IC-10 | S3-T1 bis S3-T5 | Render-Matrix, Capability-Claim beider Varianten, `human`-Ausnahme, `SPEC-merge-policy-783` in DC-8, `capability-mismatch` |
| AC-7 | IC-1, IC-2, IC-5 | S3-T1, S3-T2 | leerer Block/Notice, `MERGE_GATE_ENABLED == "false"`, kein `{{MERGE_`-Leak, Anker-Adjazenz |
| AC-8 | IC-4 | S2-T3, S2-T5 | Default `off`: `git`-Sentinel-Merge → exit 0 ohne neue stderr-Zeile |
| AC-9 | IC-2, IC-3 | S2-T4, S2-T5 | Paritätsmatrix über acht Konfigurationen, `incompatible` auf beiden Seiten |
| AC-10 | IC-2, IC-6 | S1-T2, S4-T1 | `merge_policy_violations`, sieben Finding-IDs mit Severity und `rc`-Verhalten |
| AC-11 | IC-7 | S4-T2, S4-T3 | Endpoint-Test HTTP 400 + byte-unveränderte `project.yaml`, Feld-IDs im Formular, Default-Invariante |
| AC-12 | IC-8 | S1-T4 | drei exakte Pfade, Negativ-Assert gegen Präfix `"git"`, rebaselined Fixture, `tests/README.md`-Spiegel |
| AC-13 | IC-8 | S3-T5, S4-T5 | `git diff --stat` leer für alle 19 Render-Golden-Pfade, Golden-Suiten grün |
| AC-14 | IC-8 | S3-T4, S3-T5 | drei Zähler-Pins (`use-orchestrator.md`, `git.md`, `orchestrator.md`), keine zweite `#783`-Nennung |
| AC-15 | IC-5, IC-10 | S3-T3, S4-T5 | Provider-Literal-Negativprobe, `provider_literals`-Suite grün |
| AC-16 | IC-4, IC-9 | S2-T2, S3-T4, S2-T5, S4-T5 | `dod-push-check.sh`/`repo-containment-impl.sh`/`branch-guard.md`/`use-orchestrator.md` unverändert, Ask-Pfad unverändert, 5-Wort-Format |
| AC-17 | IC-6, IC-7, IC-9 | S1-T3, S4-T3, S4-T4, S4-T5 | `help-id`-Blöcke, ADR 0011 inkl. Default-Satz, `CHANGELOG.md`-Feature und -Korrektur, `docs/INDEX.md`-Zähler |

**Datei-Abdeckung:** alle 34 Dateien der File Structure stehen in mindestens einem `Files:`-Block —
`config/project-config.schema.json` (S1-T1), `scripts/lib/merge_policy.py` (S1-T2),
`docs/adr/0011-merge-policy.md` (S1-T3), `tests/test_merge_policy_schema.py` (S1-T1),
`tests/test_merge_policy_resolver.py` (S1-T2), `tests/test_orchestrator_topology_docs.py` (S1-T4),
`tests/fixtures/topology-golden/schema-property-paths.json` (S1-T4), `tests/README.md` (S1-T4),
`hooks/1-generic/lib/hook_guard_policy.py` (S2-T1), `hooks/1-generic/lib/hook_guard_scan.py`
(S2-T2), `hooks/1-generic/orchestrator-guard-impl.sh` (S2-T3),
`hooks/1-generic/lib/kernel/git_gate.py` (S2-T2), `tests/test_orchestrator_guard_hook.py` (S2-T3),
`tests/test_merge_policy_guard.py` (S2-T1, S2-T2, S2-T4), `tests/test_merge_policy_render.py`
(S3-T1), `scripts/lib/config.py` (S3-T2), `scripts/lib/variables.py` (S3-T2),
`scripts/lib/consistency/placeholders.py` (S3-T2), `scripts/lib/agent_sync.py` (S3-T3),
`config/ai-providers.yaml` (S3-T3), `agents/1-generic/git.md` (S3-T4),
`agents/1-generic/orchestrator.md` (S3-T4), `rules/1-generic/delivery-contract.md` (S3-T4),
`tests/test_merge_pattern_docs.py` (S3-T5), `tests/test_template_slimming_equivalence.py`
(S3-T5), `scripts/lib/consistency/merge_policy.py` (S4-T1), `scripts/lib/cli_commands.py` (S4-T1),
`tests/test_merge_policy_consistency.py` (S4-T1), `scripts/admin-server.py` (S4-T2),
`tests/test_admin_server.py` (S4-T2), `docs/ui/admin-ui.html` (S4-T3),
`docs/api/admin-ui-reference.md` (S4-T3), `CHANGELOG.md` (S4-T4), `docs/INDEX.md` (S4-T4).
Damit sind 34 von 34 abgedeckt; die Begleitdatei dieses Plans (Statuszeile) wird in S1-T5, S3-T5
und S4-T5 geführt und zählt nicht mit.

**Ownership- und Parallel-Disziplin:** keine Datei liegt in zwei Tasks derselben Parallel-Gruppe.
`tests/test_merge_policy_guard.py` ist sequenziell über S2-T1 → S2-T2 → S2-T4 (Red-Phase zuerst,
danach nur additiv). Parallel-Gruppen: **PG-S2-A** {S2-T2, S2-T3}, **PG-S3-A** {S3-T2, S3-T3},
**PG-S4-A** {S4-T1, S4-T2, S4-T3}. Alle übrigen Tasks sind sequenziell.

**Gate-Vollständigkeit:** Gate 1 (Spec/Plan-Approval) blockiert jeden Task; Gate 2 (OQ-3) und
Gate 4 (OQ-9) blockieren S2-T1 und S2-T3; Gate 3 (OQ-4) blockiert S3-T1. Ohne Gate 2 bleibt S2 auf
`git merge`/`merge`-Token beschränkt und `gh pr merge` ist als Lücke dokumentiert.

**Verbleibende Unsicherheiten:** die Attribuierbarkeit auf Providern ohne verifiziertes
`agent_id` (R11) ist nicht gemessen und bleibt als Convention-Grenze dokumentiert; die
`api-merge`-Heuristik deckt nur die belegten Schreibweisen (OQ-6); ob
`tests/test_template_slimming_equivalence.py` über eine additive Erwartung hinaus angepasst werden
muss, entscheidet der Testlauf in S3-T5, nicht dieser Plan.
