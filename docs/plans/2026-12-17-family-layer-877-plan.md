---
pipeline_stages:
  implement: 1   # Stage `implement` (plan-driven) -> Task-Uebersicht Zeile 1 (S1-T1).
                 # Alle 14 Tasks laufen im selben Implement-Slot, sequenziell je Scheibe.
status: geplant
date: 2026-12-17
rev: "1"
spec-id: SPEC-family-layer-877
issue: "#877"
klasse: XL
---

# Familien-Layer als Inhaltskanal (#877) Implementation Plan

> Status: geplant (2026-12-17) — Spec APPROVED (2026-12-17), Concept Rev. 2 APPROVED (2026-12-17),
> Review-Runde 2 APPROVED (2026-12-17).
> Rev. 1 (2026-12-17): Ersterstellung; Task-Schnitt gegen 10 ICs, 24 ACs, O1–O9, F1–F7, R1–R14 gelegt.
> Branch: `feat/877-family-layer-impl` (Worktree), Basis `main @ 39db339b`; alle `datei:zeile`-Anker
> am 2026-12-17 im Worktree nachgelesen (Abschnitt „Anker-Prüfung").
> Rev.: 1 · Issue: #877 (offen) · Datum: 2026-12-17
> Klassifikation: **XL** — 26 handgeschriebene Dateien (18 neu, 8 geändert), 0 generierte Artefakte,
> 0 Framework-Templates (`agents/**`), 0 physische Migration.
> Scheiben: **S1 4 · S2 3 · S3 1 · S4 2 · S5 2 · S6 2** → **14 Tasks**; S2–S6 setzen S1 voraus.
> **Concept (Hintergrund, bindend für F1–F7/O1–O9):**
> `docs/concepts/2026-12-14-domain-clusters-and-family-layer-877-concept.md`
> (`concept-id: CONCEPT-family-layer-877`, Rev. 2, APPROVED 2026-12-17)
> **Reviews:** `docs/reviews/2026-12-17-family-layer-877-review.md` und
> `docs/reviews/2026-12-17-family-layer-877-review-round2.md` (APPROVED)
> **Format-Vorbild:** `docs/plans/2026-12-14-project-roles-958-plan.md`,
> `docs/plans/2026-12-13-domain-subfolders-820-plan.md`

**Spec:** docs/specs/2026-12-17-family-layer-877-spec.md

`spec-id: SPEC-family-layer-877`

**Goal:** Einen Familien-Kanon (Entity-Namen, Attribute, Units, Options) als **gepinnten
Inhaltskanal** in Mitgliedsrepos deklarierbar machen — Opt-in über `family:` in
`.meta-config/project.yaml`, Auflösung zur Sync-Zeit aus einem lokalen Checkout **innerhalb** des
Mitgliedsrepos, Inhaltsklassen Rules / Snippets / Vertrags-Daten, Provenance an jedem Artefakt,
`--check`-Drift und `--validate`-Findings. Keine neue Layer-Stufe, keine Familien-Rollen, keine
Discovery-Änderung; ohne `family:`-Key bleibt jede Ausgabe byte-identisch.

**Architecture:** Drei neue, stdlib-only Module tragen den Vertrag:
`scripts/lib/family.py` (Deklaration, Containment, Roster/Identität, Resolver, Provenance-Helfer,
Rules-Namensqualifizierung, Kollisions-Helfer, IC-2/IC-3/IC-4),
`scripts/lib/family_contracts.py` (Vertrags-Daten normalisieren, JSON + Provenance-Sidecar +
Managed-Index materialisieren, IC-6) und `scripts/lib/consistency/family.py` (15 stabile Finding-IDs,
`check_family`, `check_family_provenance`, IC-7). Docking-Punkte bleiben bestehende Seams:
`config._validate_family` direkt nach `_validate_project_rules` (`config.py:1409`),
`config._build_family_variables` direkt nach `_build_snippet_variables` (`config.py:5072`), ein
fünfter Source-Slot in `rules.collect_rule_sources` nach `3-project` (`rules.py:427`),
`render_family_contracts` im Top von Stage 6 neben `sync_project_rules`
(`sync_pipeline.py:1639-1643`), `check_family` in `consistency-check.py:run_checks` neben
`check_pr_templates` (`:537`). `managed_block.py`, `discovery.py`, `frontmatter.py`,
`rule_channels.py`, `skills.py`, `io.py` und `agents/**` bleiben unverändert.

**Tech Stack:** Python 3 (Stdlib: `pathlib`, `re`, `dataclasses`, `typing`, `subprocess`, `json`,
`hashlib`), PyYAML (einzige dokumentierte Runtime-Ausnahme, ADR 0001), pytest mit
`--basetemp=/var/tmp/agent-meta-pytest`, `python3 scripts/sync.py`
(`--dry-run`/`--check`/`--validate`), `scripts/consistency-check.py`,
`scripts/doc-index-check.py`, Markdown/YAML/JSON-Schema.

## Anker-Prüfung (2026-12-17, Worktree `feat/877-family-layer-impl`, Basis `main @ 39db339b`)

- **Bestätigt:** `config/project-config.schema.json:7` (Root-`properties`), `:195-221`
  (`project` inkl. `required` `:216-220`), `:4023` (`additionalProperties: true`), `:4564-4615`
  (`projectRule`, `source`-Pattern `:4574-4583`);
  `scripts/lib/config.py:682` (`_validate_config`-Aufruf in `_finalize_config`), `:689`
  (`def load_config`), `:1305-1332` (`_validate_project_rules`), `:1409` (Aufruf
  `_validate_project_rules`), `:4692` (`_load_block_snippet`), `:4713-4729` (`AGENT_BLOCK_SNIPPETS`,
  11 Einträge), `:4732-4816` (`_build_snippet_variables`), `:4930-4933` (`build_variables` mit
  `project_root`), `:5072` (`_build_snippet_variables`-Aufruf);
  `scripts/lib/rules.py:54` (`PROJECT_RULES_DIR`), `:364-388` (`RuleSource`), `:399-429`
  (`collect_rule_sources`), `:427` (`_add_project_rule_sources`), `:497-508`
  (`_add_project_rule_sources`-Def.), `:1122-1173` (`sync_project_rules`), `:1811`, `:1889`
  (`rules/{layer}/{output_name}`);
  `scripts/lib/sync_pipeline.py:1359-1361` (`collect_rule_sources`), `:1568`
  (`_sync_stage_per_provider`), `:1639-1643` (`sync_project_rules`), `:1784`
  (`rules_read_channels`-Nutzung);
  `scripts/lib/rule_channels.py:1-73`; `scripts/lib/managed_block.py:16`, `:32-39`, `:42-46`,
  `:49-60`; `scripts/lib/skills.py:180-192` (`get_skill_commit`, `git rev-parse`, Timeout 5 s);
  `scripts/sync.py:740-744` (`--check`); `scripts/consistency-check.py:47-95` (Importe), `:296`
  (`_model_and_template_checks`), `:453-541` (`run_checks`), `:537` (`check_pr_templates`);
  `scripts/lib/cli_commands.py:165-208` (`_run_consistency_checks`), `:2148-2173` (`_handle_validate`),
  `:2467-2469` (`--validate-config-only`), `:2623-2628` (Stage-6-Aufruf), `:2841-2858`
  (`--check`-Exit), `:2860-2871` (`provider_rule_errors`-Exit);
  `scripts/lib/consistency/config_unknown_keys.py:23-24`, `:92-103` (Schema-`properties` sind die
  bekannte Top-Level-Key-Quelle — `family` wird nach S1-T2 automatisch anerkannt);
  `docs/architecture/01-layer-model.md:17-45`, Prioritätstabelle `:32`;
  `docs/adr/0009-domain-subfolders.md:127-133`; `docs/adr/0011-merge-policy.md` vorhanden,
  `0012` ist frei; `docs/INDEX.md:296` (Spec-Zeile APPROVED 2026-12-17), `:556` (Concept-Zeile
  APPROVED 2026-12-17), `:475-476` (Review-Zeilen).
- **Drift-Korrekturen (gegen Spec-Anhang A):**
  1. `scripts/lib/cli_commands.py`: `provider_rule_errors = 0` steht auf `:538` (Spec nennt `:536`;
     `:536-537` sind Kommentarzeilen). Kein Inhaltsunterschied.
  2. `scripts/lib/config.py:682` ist der `_validate_config`-Aufruf in `_finalize_config`, nicht
     `def load_config` (`:689`); die Spec-Aussage „load_config ruft `_validate_config`" bleibt
     korrekt.
  3. `scripts/lib/sync_pipeline.py`: der `collect_rule_sources`-Aufruf beginnt auf `:1359` (Spec-
     Bereich `:1356-1362` deckt ihn); `rules.py`-Provenance-Labels existieren zusätzlich auf `:2179`
     und `:2241` (gleiches `rules/{layer}/{output_name}`-Muster).
  4. `docs/INDEX.md`: Spec-, Concept- und Review-Zeilen für #877 sind bereits vorhanden; der Plan
     ergänzt nur die Plan-Zeile (`## plans (139)` → `140`). S6-T2 ergänzt nur ADR-0012- und
     Guide-Zeile (`## adr (11)` → `12`, `## guides (35)` → `36`), weil Spec/Concept schon stehen.
  5. `scripts/lib/config.py:4692` (`_load_block_snippet`) nutzt `_split_frontmatter`
     (`frontmatter.py:496`); `render_family_snippet_block` verwendet denselben Split statt eines
     neuen Frontmatter-Parsers.
  6. Keine Datei- oder Verhaltensdrift, die den Task-Schnitt verschiebt; alle von der Spec
     genannten Zielpfade existieren noch nicht (`docs/adr/0012-*`, `docs/guides/features/family-canon.md`,
     `scripts/lib/family.py`, `scripts/lib/family_contracts.py`,
     `scripts/lib/consistency/family.py`, alle 13 `tests/test_family_*.py`).

## Global Constraints

- **Byte-Invarianz ohne Key (AC-1, Invariante 1):** Ohne `family:`-Key sind Agents, Rules, Kontext,
  Gitignore, Sidecars und Vertrags-Dateien byte-identisch zu heute; `tests/fixtures/topology-golden/**`,
  `slimming-golden/**`, `compact-golden/**`, `standalone/agents/**`, `tests/fixtures/ac01-baseline/**`
  bleiben unverändert (Regressionsnachweis, **kein** Re-Baseline).
- **Kein neuer Layer (F1/N4/AC-22):** Prioritätstabelle `docs/architecture/01-layer-model.md:32`
  bleibt wörtlich; kein Ordner `2.5-*`/`3.5-*`, keine Änderung an `agents/**`.
- **Rollen-Discovery unberührt (F2/O4/AC-22):** `scripts/lib/discovery.py` und
  `scripts/lib/frontmatter.py` werden in keinem Task geändert (Diff leer).
- **Keine Familien-Rollen/Hooks/Commands in v1 (F2/O7/AC-19):** Kanon-Dateien außerhalb der
  Allowlist (`rules/*.md`, `snippets/*.md`, `contracts/*.json|*.yaml|*.yml`) werden ignoriert und als
  `family.unknown-file` WARN gemeldet; keine Auto-Injektion von Snippets in Framework-Templates.
- **Provider-agnostisch (N9/AC-11/AC-23):** kein `if provider ==` im Family-Code; Verteilung
  ausschließlich über bestehende Rules-Writer und `rules_read_channels`; kein hartes `.claude/rules/`.
- **Fail-closed (Z5/AC-3..AC-6):** fehlender Pin, fehlender Checkout, Checkout-Hidden ≠ Pin,
  formal ungültiger Pin oder Pfad außerhalb der Projektwurzel ⇒ ERROR, Exit ≠ 0, kein Schreibvorgang;
  kein Auto-Clone, kein `git clone`/`fetch` zur Sync-Zeit, höchstens ein `git rev-parse HEAD` je
  Checkout (Timeout 5 s).
- **Containment als Konvention (N11/F3):** `checkout` relativ, kein absoluter Pfad, kein `..`,
  `realpath` unter `project_root`; Schreibziele nur bestehende Provider-Ausgabepfade und
  `.meta-config/family/`. Keine Security-Boundary-Behauptung.
- **Managed Block unverändert (F5/O5/N10):** `scripts/lib/managed_block.py` wird nicht geändert;
  `v=` bleibt `sha256(body)[:12]`, kein neuer Marker-Key, Pin ist kein separater Hash-Input.
- **Project-owned Rules unberührt (F6/N5/AC-21):** `rules:`-Deklarationen,
  `.claude/3-project/rules`, `ProjectRule` und Managed-Index bleiben funktional unverändert; der
  Family-Slot hängt ausschließlich **nach** `3-project` an.
- **Abhängigkeiten (NFR):** stdlib-only, PyYAML bleibt die einzige Runtime-Ausnahme (ADR 0001); keine
  neue Python-Dependency; 32-KiB-Regelgrenze gilt auch für Family-Rules.
- **Trust-Boundary (F7/IC-9):** Opt-in durch Mitglied, Review beim Kanon-Owner, technische Gates
  (Containment, Pin==Checkout, Allowlist, Präfix-Namespace, Roster-WARN, Provenance); kein
  `approved`-Zentralgate; Restrisiko Supply-Chain wird in ADR 0012 und Guide dokumentiert.
- **Ownership/Disziplin:** Jede Datei hat in einer Parallel-Gruppe genau einen Writer; die 14 Tasks
  sind kettengebunden (keine Parallel-Gruppen, da die gemeinsamen Module `family.py`, `rules.py`,
  `config.py` sequenziell erweitert werden). Neue Testdatei-Autoren: S1-T1 (`test_family_containment.py`),
  S1-T2 (`test_family_schema.py`), S1-T3 (`test_family_identity.py`), S1-T4 (`test_family_resolver.py`),
  S2-T1 (`test_family_provenance_stability.py`), S2-T2 (`test_family_rules_channel.py`),
  S2-T3 (`test_family_project_rules_no_regression.py`), S3-T1 (`test_family_snippets.py`),
  S4-T1 (`test_family_contracts.py`), S4-T2 (`test_family_drift_check.py`,
  `test_family_sync_idempotence.py`), S5-T1 (`test_family_validation.py`, Append durch S5-T2),
  S6-T1 (`test_family_docs_contract.py`).
- **TDD & Commits:** pro Task Test schreiben (fail) → implementieren → Test (pass) → ein Commit;
  Conventional Commits, Englisch, erste Zeile ≤ 72 Zeichen, kein BOM; pytest mit
  `--basetemp=/var/tmp/agent-meta-pytest`; keine Worktree-Isolation; nach Code-Änderungen
  `python3 scripts/sync.py --validate` und `python3 scripts/consistency-check.py` prüfen.

## File Structure

Zählung: **26 Dateien** = 3 neue Module + 13 neue Testdateien + 1 ADR + 1 Guide + 8 Änderungen
(`config.py` hat zwei zeitlich getrennte Änderungen in S1 und S3).

**S1 — Config, Schema, Resolver (IC-1, IC-2, IC-4)**

- Create `scripts/lib/family.py` — Konstanten, `FamilyError`, `FamilyDeclaration`,
  `FamilyRoster`, `FamilySource`, `parse_family_declaration`, `normalize_canon_ref`,
  `validate_family_config`, `checkout_commit`, `read_family_roster`, `validate_family_identity`,
  `resolve_family_sources`, `qualify_rule_name`, `check_family_collisions`,
  `apply_family_provenance`, `render_family_snippet_block`. → AC-3..AC-9, AC-19, AC-23
- Modify `config/project-config.schema.json` — Root-Property `family` (IC-1, `additionalProperties: false`,
  `required: [slug, canon, pinned_commit]`, Slug-/SHA-Pattern, Klassen-Enum). → AC-2, AC-3, AC-4, AC-1
- Modify `scripts/lib/config.py` — `_validate_family` + Aufruf nach `_validate_project_rules`
  (`:1409`); später in S3 `_build_family_variables` + Aufruf nach `_build_snippet_variables` (`:5072`).
  → AC-1, AC-2, AC-3, AC-12
- Create `tests/test_family_containment.py` — IC-1/IC-2: Defaults, Pattern, Containment
  (absolut, `..`, Symlink-Escape), fehlender Checkout, Pin-Format, Pin-Mismatch, genau ein
  `git rev-parse`, kein Clone/Fetch. → AC-3, AC-4, AC-5, AC-6, AC-23
- Create `tests/test_family_schema.py` — IC-1: Schema-Block, gültige/ungültige Deklarationen,
  `_validate_family`-Exit und Fehlerpräfix, no-op ohne Key. → AC-1, AC-2, AC-3, AC-4
- Create `tests/test_family_identity.py` — IC-2: Roster fehlt (WARN), Roster unlesbar/strukturfehlerhaft
  (ERROR), Mitglied fehlt im Roster (WARN mit beiden Werten), Slug-/Canon-Abweichung (ERROR). →
  AC-7, AC-8
- Create `tests/test_family_resolver.py` — IC-2: leere Liste ohne Key und kein FS-/Git-Zugriff;
  Klassifikation `rules/`/`snippets/`/`contracts/` nur direkte Kinder; unbekannte Dateien
  (Rollen/Hooks/Commands/fremd) ignoriert + WARN; Provenance-String. → AC-5, AC-6, AC-8, AC-19

**S2 — Rules-Kanal und Provenance (IC-3, IC-4)**

- Modify `scripts/lib/rules.py` — `RuleSource.provenance`/`layer="family"`, `read_text`-Stempelung,
  `collect_rule_sources(..., log=None)`, `_add_family_rule_sources` nach `_add_project_rule_sources`
  (`:427`), Kollision `family.rule-collision` (log.error + Skip), interne Aufrufer reichen `log` durch.
  → AC-9, AC-10, AC-11, AC-21, AC-23
- Create `tests/test_family_rules_channel.py` — IC-3/IC-4: Output-Name `<slug>-<file>.md`,
  `layer == "family"`, Frontmatter `family-source` + Kopfzeile, Kollision (Framework bleibt,
  Family übersprungen, ERROR), `--validate`-Finding. → AC-9, AC-10
- Create `tests/test_family_project_rules_no_regression.py` — IC-3/IC-8: `rules:`-Kanal unverändert,
  Family-Slot nach `3-project`, Skills-Channel-Verteilung (`rules_read_channels: skills`) ohne
  hartes `.claude/rules/`, kein Provider-Literal, ein `git rev-parse`. → AC-11, AC-21, AC-23
- Create `tests/test_family_provenance_stability.py` — IC-4: `apply_family_provenance` idempotent,
  Frontmatter-Insert/Replace, Kopfzeile genau einmal, `render_family_snippet_block`,
  `managed_block.stamp_block`/`has_drift`/`body_hash` unverändert (Pin kein Hash-Input). → AC-9, AC-18

**S3 — Snippet-Namespace (IC-5)**

- Create `tests/test_family_snippets.py` — IC-5: `FAMILY_<STEM>_BLOCK` + `FAMILY_SOURCE` nur bei
  Key und Klasse `snippets`, Kopfzeile + Body (Frontmatter gestrippt), `AGENT_BLOCK_SNIPPETS`
  unverändert 11, keine `FAMILY_*`-Variablen ohne Key/Klasse, Substitution eines definierten
  `{{FAMILY_FOO_BLOCK}}`. → AC-1, AC-12, AC-13 (Substitution)

**S4 — Vertrags-Daten, `--check`-Drift, Idempotenz (IC-6, IC-8)**

- Create `scripts/lib/family_contracts.py` — `FAMILY_CONTRACTS_DIR`, `normalize_contract_data`,
  `render_family_contracts`; Ziele `.meta-config/family/<family>-<stem>.json` und
  `<family>-<stem>.meta.yaml` plus `.agent-meta-managed`; Content-Idempotenz über `sha256`,
  Stale-Cleanup, Foreign-WARN, Dry-Run `record_pending`/`record_pending_removal`. → AC-1,
  AC-14, AC-15, AC-16
- Modify `scripts/lib/sync_pipeline.py` — Stage-6-Top neben `sync_project_rules`
  (`:1639-1643`): `resolve_family_sources` + `render_family_contracts(_family_sources,
  project_root, log, args.dry_run)`; `FamilyError` → `log.error` + `SyncError` (Abbruch). → AC-15,
  AC-16, AC-17, AC-18
- Create `tests/test_family_contracts.py` — IC-6: JSON/YAML-Mapping-Normalisierung (sortiert, 2-Space,
  Trailing-Newline), Sidecar-Schlüssel, `sha256` entspricht JSON-Bytes, ungültige Quelle ⇒
  `family.contract-invalid` + keine Teilausgabe, Stale-Cleanup, Foreign unberührt (WARN), Dry-Run
  schreibt nichts, kein `contracts` ⇒ kein Verzeichnis. → AC-1, AC-14, AC-15, AC-16
- Create `tests/test_family_drift_check.py` — IC-8: `--check` Exit 0 bei aktuellen Artefakten,
  Exit 1 mit Report bei fehlender/abweichender Materialisierung, Stale-Removal als Drift. → AC-17,
  AC-18
- Create `tests/test_family_sync_idempotence.py` — IC-6/IC-8: zwei Syncs byte-identisch; Pin-Bump
  mit gleichem Datenergebnis ändert das `.json`-Datenartefakt nicht; Key-Entfernen entfernt alle
  managed Family-Artefakte, fremde Dateien bleiben. → AC-16, AC-17, AC-18

**S5 — Validierung und Consistency (IC-7)**

- Create `scripts/lib/consistency/family.py` — 15 stabile Finding-IDs, `check_family`,
  `check_family_provenance`, Snippet-Referenz-Scan (`{{FAMILY_[A-Z0-9_]+_BLOCK}}` in
  `agents/**/*.md` und `.claude/3-project/*-ext.md`). → AC-5..AC-10, AC-13, AC-15, AC-19, AC-20,
  AC-24
- Modify `scripts/consistency-check.py` — Import `check_family` und Aufruf in `run_checks` neben
  `check_pr_templates` (`:537`) nur bei `project_root is not None and config is not None`. →
  AC-20, AC-24
- Modify `scripts/lib/cli_commands.py` — Family-Findings laufen über `_run_consistency_checks`
  (`:165-208`) in Report und `consistency_errors`; im `--check`-Pfad zählen `log.errors`; im
  Normal-Sync-Tail zusätzlich Exit 1 bei `family.rule-collision`-Einträgen in `log.errors`
  (Muster `provider_rule_errors` `:2865-2871`). → AC-10, AC-20, AC-24
- Create `tests/test_family_validation.py` — IC-7: alle 15 Finding-IDs mit Severity, leere Liste
  ohne Key/`project_root=None`, Snippet-Variable unbekannt ⇒ ERROR, Snippet ungenutzt ⇒ INFO,
  unbekannte Kanon-Dateien ⇒ WARN + keine Ausgabe, keine Discovery-/Rollen-Findings; Wiring
  `run_checks`/`--validate` (ERROR ⇒ Exit 1, WARN/INFO ⇒ Exit 0), normaler Sync mit
  `family.rule-collision` ⇒ Exit 1. → AC-10, AC-13, AC-15, AC-19, AC-20, AC-24

**S6 — Trust-Boundary-Doku, ADR, Trace (IC-9, IC-10)**

- Create `docs/adr/0012-family-content-channel.md` — MADR-minimal: Kontext (F1/F3/F7, #877),
  Entscheidung (Inhaltskanal, gepinnter Checkout, Provenance, kein Layer), Konsequenzen
  (Pin-Bump-PR, Trust beim Mitglied, Restrisiko R12), Alternativen (2.5/3.5-Layer, External-Skills-
  Mechanik, Registry, projectRule-Transport). → AC-24
- Create `docs/guides/features/family-canon.md` — Kanon-Layout (`rules/`, `snippets/`,
  `contracts/`, `family.yaml`), Member-Config-Beispiel, Pin-Bump-PR-Ablauf, Provenance-Format,
  `--check`/`--validate`-Verhalten, Rollback per Key, Trust-Boundary (F7). → AC-24
- Modify `docs/architecture/01-layer-model.md` — Hinweis unter „Ordner-Tiefe ist keine
  Layer-Priorität" (`:17-45`): Familie ist eine **Quelle** im Rules-/Content-Kanal, keine
  Prioritätsstufe; Tabelle `:32` wörtlich unverändert. → AC-22, AC-24
- Modify `docs/INDEX.md` — Plan-Zeile (durch Planner); in S6-T2 ADR-0012-Zeile und
  `guides/features/family-canon.md`-Zeile, Zähler `adr (12)`/`guides (36)` konsistent. → AC-24
- Create `tests/test_family_docs_contract.py` — IC-9/IC-10: ADR 0012 vorhanden und nennt F1/F3/F7
  (kein Layer, Pin-Bump-PR, Trust beim Mitglied), Guide nennt Kanon-Layout/Beispiel/Rollback,
  Prioritätstabelle `:32` unverändert (Grep-Guard), kein `agents/**`-Family-Rollen-Rendering
  (Grep-Guard). → AC-22, AC-24

**Bewusst unverändert (kein Task fasst sie an):** `scripts/lib/managed_block.py`,
`scripts/lib/discovery.py`, `scripts/lib/frontmatter.py`, `scripts/lib/rule_channels.py`,
`scripts/lib/skills.py`, `scripts/lib/io.py`, `scripts/lib/rule_index.py`, `agents/**`, `rules/**`,
`config/provider-capabilities.yaml`, `tests/fixtures/**` (Goldens).

---

Stage-Zuordnung: `pipeline_stages` steht als **echtes Frontmatter** am Dateikopf (der kanonische
Splitter `scripts/lib/frontmatter.py:496` liest nur ein führendes `---`). `implement: 1` zeigt auf
Zeile 1 der Task-Übersicht (`S1-T1`); alle 14 Tasks laufen im selben Implement-Slot, sequenziell in
der Reihenfolge der Übersicht. Es gibt keine Parallel-Gruppen, weil die geteilten Dateien
(`scripts/lib/family.py`, `scripts/lib/rules.py`, `scripts/lib/config.py`, `docs/INDEX.md`)
nacheinander von genau einem Task geschrieben werden. Der Agent-Tier je Task steht in der Übersicht:
L-Tasks gehen an `senior-developer`, M-Tasks an `developer`, S-Tasks an `junior-developer`.

## Task-Übersicht (Agent-Tier, Abhängigkeit, Abnahme)

| # | Task | Agent | Depends on | Acceptance |
|---|---|---|---|---|
| 1 | S1-T1 `scripts/lib/family.py` Kern, Containment, Validierung | `senior-developer` | — | AC-3, AC-4, AC-5, AC-6, AC-23 |
| 2 | S1-T2 Schema `family` und `_validate_family` | `developer` | 1 | AC-1, AC-2, AC-3, AC-4 |
| 3 | S1-T3 Roster und Identität | `developer` | 1, 2 | AC-7, AC-8 |
| 4 | S1-T4 `resolve_family_sources`, Allowlist, Provenance | `senior-developer` | 3 | AC-5, AC-6, AC-8, AC-19 |
| 5 | S2-T1 Provenance-Helfer und Stabilität | `developer` | 4 | AC-9, AC-18 |
| 6 | S2-T2 Rules-Slot und Provenance-Stempelung | `senior-developer` | 5 | AC-9, AC-10 |
| 7 | S2-T3 Channel-Verteilung und Projekt-Rules-Regression | `senior-developer` | 6 | AC-11, AC-21, AC-23 |
| 8 | S3-T1 Snippet-Namespace `FAMILY_<STEM>_BLOCK` | `developer` | 5, 2 | AC-1, AC-12, AC-13 |
| 9 | S4-T1 Vertrags-Daten-Renderer und Sidecar | `senior-developer` | 4 | AC-1, AC-14, AC-15, AC-16 |
| 10 | S4-T2 Stage-6-Wiring, Drift und Idempotenz | `senior-developer` | 7, 8, 9 | AC-15, AC-16, AC-17, AC-18 |
| 11 | S5-T1 Consistency-Modul und Finding-IDs | `senior-developer` | 10 | AC-5..AC-10, AC-13, AC-15, AC-19, AC-20 |
| 12 | S5-T2 Consistency- und CLI-Wiring | `developer` | 11 | AC-10, AC-20, AC-24 |
| 13 | S6-T1 ADR 0012, Guide und Doku-Vertragstest | `developer` | 12 | AC-24 |
| 14 | S6-T2 Layer-Modell, INDEX, Abschlussverifikation | `junior-developer` | 13 | AC-1, AC-22, AC-24 |

## S1 — Config, Schema, Resolver

### Task S1-T1: `scripts/lib/family.py` Kern, Containment, Config-Validierung (IC-2, IC-1)

**Files:** Create `scripts/lib/family.py`; Create `tests/test_family_containment.py`
**Interfaces:**
- Produces: Konstanten `FAMILY_CLASSES = ("rules", "snippets", "contracts")`,
  `FAMILY_CANON_RULES_DIR = "rules"`, `FAMILY_CANON_SNIPPETS_DIR = "snippets"`,
  `FAMILY_CANON_CONTRACTS_DIR = "contracts"`, `FAMILY_ROSTER_FILE = "family.yaml"`,
  `FAMILY_SIDECAR_DIR = ".meta-config/family"`, `FAMILY_SOURCE_FIELD = "family-source"`,
  `FAMILY_HEADER_PREFIX = "> Family-Source: "`, `DEFAULT_CHECKOUT_TEMPLATE = "external/{slug}-canon"`;
  `class FamilyError(ValueError)`; `@dataclass(frozen=True) class FamilyDeclaration(slug: str,
  canon: str, member: str, checkout: str, pinned_commit: str, classes: tuple[str, ...])`;
  `parse_family_declaration(config: dict) -> FamilyDeclaration | None`;
  `normalize_canon_ref(canon: str) -> str` (strip, trailing `/` und `.git` entfernen);
  `validate_family_config(config: dict, project_root: Path) -> list[str]` (IC-1-Fehlercodes
  `family.invalid-config`, `family.checkout-invalid`, `family.checkout-missing`,
  `family.pin-not-a-commit`, `family.pin-mismatch`; leere Liste bei fehlendem Key);
  `checkout_commit(checkout_root: Path) -> str | None` (ein `git rev-parse HEAD`, `cwd=checkout_root`,
  `timeout=5`, volle 40-hex-SHA oder `None`).
- Consumes: `config`-Dict aus `.meta-config/project.yaml` (`project.name`), `pathlib.Path`,
  `subprocess.run`, `re`. Keine Netz-/Clone-Aufrufe.
**Depends on:** — · **Parallel:** —

- [x] Step 1: `tests/test_family_containment.py` schreiben (fail): `parse_family_declaration` ohne
  Key ⇒ `None`; Defaults `checkout == "external/ha-gauge-canon"`, `member == config["project"]["name"]`,
  `classes == ("rules", "snippets", "contracts")`; `normalize_canon_ref` streicht Leerraum, `/`,
  `.git`; ungültiger Slug (`^[a-z][a-z0-9-]*$`) und Nicht-40-hex-Pin ⇒ `family.invalid-config`/
  `family.pin-not-a-commit`; `checkout` absolut, mit `..` oder Symlink nach außen ⇒
  `family.checkout-invalid`; fehlendes Checkout-Verzeichnis ⇒ `family.checkout-missing` mit
  Handlungsanweisung `git submodule update --init <checkout>`; Nicht-Git-Checkout oder HEAD ≠ Pin ⇒
  `family.pin-mismatch` mit `actual=`/`expected=`; Spy auf `subprocess.run` belegt genau einen
  `git rev-parse HEAD`-Aufruf mit Timeout 5 s und keinen `clone`/`fetch`-Aufruf.
- [x] Step 2: Konstanten, `FamilyError`, `FamilyDeclaration`, `parse_family_declaration`,
  `normalize_canon_ref`, `validate_family_config`, `checkout_commit` in `scripts/lib/family.py`
  implementieren; Containment-Prüfung: `Path(checkout)` nicht absolut, kein Part `..`,
  `(project_root / checkout).resolve()` muss `project_root.resolve()`-relativ sein, Checkout-Root
  ist Verzeichnis.
- [x] Step 3: `python3 -m pytest tests/test_family_containment.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 -c "import sys;
  sys.path.insert(0,'scripts'); import lib.family"` fehlerfrei.
- [x] Step 4: Commit `feat: add family declaration resolver and containment validation`.

**Acceptance:** AC-3 (Pattern-Fehler), AC-4 (Containment), AC-5 (fehlender Checkout, keine
Auto-Clone), AC-6 (Pin-Mismatch), AC-23 (ein `git rev-parse`, kein Clone/Fetch).

### Task S1-T2: Schema-Key `family` und Loader-Validierung (IC-1)

**Files:** Modify `config/project-config.schema.json`; Modify `scripts/lib/config.py`
(Teil 1); Create `tests/test_family_schema.py`
**Interfaces:**
- Produces: Root-Property `family` in `config/project-config.schema.json` exakt nach Spec IC-1
  (`type: object`, `additionalProperties: false`, `required: ["slug", "canon", "pinned_commit"]`,
  `slug` Pattern `^[a-z][a-z0-9-]*$`, `canon`/`member`/`checkout` `minLength: 1`, `pinned_commit`
  Pattern `^[0-9a-f]{40}$`, `classes` Array `uniqueItems: true`, Enum `rules`/`snippets`/`contracts`,
  Default alle drei); `def _validate_family(config: dict, config_path: Path) -> None` in
  `scripts/lib/config.py`; Aufruf in `_validate_config` direkt nach `_validate_project_rules`
  (`config.py:1409`); Fehlerausgabe `ERROR: {config_path}: family: {message}` auf stderr + `sys.exit(1)`;
  abwesender Key = no-op.
- Consumes: `lib.family.validate_family_config` (S1-T1), `config_path.parent.parent` als
  `project_root`, Muster `_validate_project_rules` (`config.py:1305-1332`).
**Depends on:** S1-T1 · **Parallel:** —

- [x] Step 1: `tests/test_family_schema.py` schreiben (fail): Schema-JSON enthält `family`-Block mit
  allen Pattern/Enum/Required-Werten; gültige Deklaration akzeptiert; ungültige Slug-/SHA-/Klassen-/
  Pflichtfeld-Varianten liefern Fehler; `_validate_family` beendet mit `SystemExit(1)` und
  Fehlerpräfix `ERROR: <config_path>: family:`; ohne Key kehrt sie ohne Ausgabe zurück; kein
  Datei-Schreibvorgang.
- [x] Step 2: Schema-Property einfügen; `_validate_family` implementieren und in `_validate_config`
  verdrahten; Invariante 1 (Absenz = no-op) im Docstring festhalten.
- [x] Step 3: pytest `tests/test_family_schema.py` → grün; `python3 scripts/sync.py --validate` → rc 0
  (Selbst-Config ohne `family:`); `python3 scripts/consistency-check.py` ohne `config.unknown-key` für
  `family`.
- [x] Step 4: Commit `feat: add family config schema and loader validation`.

**Acceptance:** AC-1 (Key fehlt = keine Änderung), AC-2 (gültiger Block akzeptiert), AC-3 (Exit 1,
kein Write), AC-4 (Containment über Loader).

### Task S1-T3: Roster und Identität (IC-2, IC-7)

**Files:** Modify `scripts/lib/family.py` (Roster-Teil anhängen); Create
`tests/test_family_identity.py`
**Interfaces:**
- Produces: `@dataclass(frozen=True) class FamilyRoster(family: str, canon: str | None,
  members: tuple[str, ...])`; `read_family_roster(canon_root: Path) -> FamilyRoster | None`
  (`None` bei fehlender Datei; `FamilyError` bei unlesbarer/fehlgeformter `family.yaml` oder
  `members` nicht Liste von Strings); `validate_family_identity(declaration: FamilyDeclaration,
  roster: FamilyRoster) -> list[str]` (ERROR-Meldungen `family.identity-mismatch` für
  `roster.family != declaration.slug` oder vorhandene, abweichende normalisierte `roster.canon`).
- Consumes: `normalize_canon_ref`, `FamilyDeclaration`, `FamilyError` (S1-T1); YAML-Helfer des
  Repos (`lib.io.load_yaml_file`), stdlib-only.
**Depends on:** S1-T1, S1-T2 · **Parallel:** —

- [x] Step 1: `tests/test_family_identity.py` schreiben (fail): fehlende `family.yaml` ⇒ `None`;
  gültige Roster-Datei parst `family`/`canon`/`members`; unlesbare YAML, Nicht-String-Einträge oder
  `members` kein Listentyp ⇒ `FamilyError`; `validate_family_identity` bei Slug- oder
  Canon-Abweichung (inkl. `https://host/repo` vs. `https://host/repo.git` normalisiert gleich) ⇒
  `family.identity-mismatch`; identische Werte ⇒ leere Liste.
- [x] Step 2: `FamilyRoster`, `read_family_roster`, `validate_family_identity` implementieren;
  `family.yaml`-Form `family: ha-gauge`, optional `canon:`, `members: [..]`.
- [x] Step 3: `python3 -m pytest tests/test_family_identity.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [x] Step 4: Commit `feat: add family roster parsing and identity validation`.

**Acceptance:** AC-7 (Roster-Abgleich Grundlage), AC-8 (Identitätsabweichung ERROR).

### Task S1-T4: `resolve_family_sources`, Allowlist und Provenance (IC-2)

**Files:** Modify `scripts/lib/family.py` (`FamilySource`, `resolve_family_sources`); Create
`tests/test_family_resolver.py`
**Interfaces:**
- Produces: `@dataclass(frozen=True) class FamilySource(family: str, canon: str, member: str,
  root: Path, pinned_commit: str, rules: tuple[Path, ...], snippets: tuple[Path, ...],
  contracts: tuple[Path, ...], provenance: str)`; `resolve_family_sources(config: dict,
  project_root: Path, log: SyncLog) -> list[FamilySource]`; Provenance-Format
  `family@{canon}@{pinned_commit}` mit normalisiertem `canon`.
- Consumes: `parse_family_declaration`, `validate_family_config`, `checkout_commit`,
  `read_family_roster`, `validate_family_identity`, `FamilyError` (S1-T1/S1-T3); `SyncLog.warning`
  (`scripts/lib/log.py:47-67`).
**Depends on:** S1-T3 · **Parallel:** —

- [x] Step 1: `tests/test_family_resolver.py` schreiben (fail): ohne `family:` ⇒ `[]` und **kein**
  Zugriff auf Checkout/Git (Spy/Monkeypatch belegt keinen `subprocess.run`-Aufruf); gültiger Kanon
  klassifiziert nur direkte Kinder `rules/*.md`, `snippets/*.md`, `contracts/*.json|*.yaml|*.yml`,
  deterministisch sortiert; `roles/`, `hooks/`, `commands/` und sonstige Dateien ⇒ keine Ausgabe in
  den Listen und `log.warning` mit `family: ignored`; fehlende `family.yaml` ⇒ WARN `family: no
  family.yaml`; Mitglied nicht im Roster ⇒ WARN mit beiden Werten; Identitätskonflikt ⇒ `FamilyError`;
  `provenance` exakt `<family>@<normalized canon>@<40-hex>`; maximal ein `git rev-parse` je Checkout;
  fehlender Checkout/Pin-Mismatch ⇒ `FamilyError` mit allen IC-1-Meldungen.
- [x] Step 2: `FamilySource`, `resolve_family_sources` implementieren: Checkout unter `project_root`
  auflösen, `realpath` jedes Kandidaten unter Checkout-Root prüfen, Verzeichnis-Allowlist nur
  direkte Kinder, Roster-Warnungen und `FamilyError` bei Pfad-/Pin-/Identitätsfehlern.
- [x] Step 3: pytest `tests/test_family_resolver.py` → grün; `python3 scripts/sync.py --validate` → rc 0.
- [x] Step 4: Commit `feat: resolve pinned family canon sources with allowlisted classes`.

**Acceptance:** AC-5, AC-6 (fail-closed Fehlerbild), AC-8 (Identität), AC-19 (unbekannte Dateien
ignoriert + WARN), AC-23 (keine Netz-/Git-Fläche).

## S2 — Rules-Kanal und Provenance

### Task S2-T1: Provenance-Helfer und Stabilität (IC-4)

**Files:** Modify `scripts/lib/family.py` (Provenance-/Namens-Helfer anhängen); Create
`tests/test_family_provenance_stability.py`
**Interfaces:**
- Produces: `apply_family_provenance(body: str, provenance: str) -> str` (idempotent:
  `family-source: "<provenance>"` im führenden YAML-Frontmatter einfügen/ersetzen oder minimales
  Frontmatter voranstellen; danach genau eine Kopfzeile `> Family-Source: <provenance>`;
  mehrfacher Aufruf byte-gleich); `render_family_snippet_block(body: str, provenance: str) -> str`
  (Kopfzeile + Leerzeile + Body ohne Frontmatter, Trailing-Newline);
  `qualify_rule_name(family_slug: str, source: Path) -> str` (`{family_slug}-{source.name}`);
  `check_family_collisions(sources: list[FamilySource], rule_names: set[str]) -> list[str]`
  (`family.rule-collision`-Meldungen für jeden qualifizierten Namen in `rule_names`).
- Consumes: `_split_frontmatter` (`scripts/lib/frontmatter.py:496`) als Frontmatter-Split;
  `managed_block.py` nur lesend referenziert, **nicht** geändert.
**Depends on:** S1-T4 · **Parallel:** —

- [x] Step 1: `tests/test_family_provenance_stability.py` schreiben (fail): Body ohne Frontmatter
  erhält minimales `---`-Frontmatter mit doppelt gequotetem `family-source: "<provenance>"` und
  Kopfzeile; bestehendes Frontmatter wird nach der öffnenden `---`-Zeile ergänzt, vorhandene
  `family-source:`-Zeile ersetzt; zweimaliges Stempeln ändert kein Byte; Kopfzeile genau einmal;
  `render_family_snippet_block` strippt Frontmatter und endet mit genau einem Newline;
  `qualify_rule_name("ha-gauge", Path("entity-naming.md")) == "ha-gauge-entity-naming.md"`;
  `check_family_collisions` meldet belegten Namen einmal; `managed_block.stamp_block`,
  `has_drift`, `body_hash` verhalten sich unverändert (`v=` = `sha256(body)[:12]`, Pin kein
  Hash-Input).
- [x] Step 2: Helfer in `scripts/lib/family.py` implementieren; Frontmatter-Marker-Formatierung an
  `rules.py`-Stil orientieren; `managed_block.py` unberührt lassen.
- [x] Step 3: pytest `tests/test_family_provenance_stability.py` → grün.
- [x] Step 4: Commit `feat: add family provenance stamping helpers`.

**Acceptance:** AC-9 (Provenance-Träger), AC-18 (`v=`/Body-Hash stabil).

### Task S2-T2: Rules-Slot und Provenance-Stempelung (IC-3, IC-4)

**Files:** Modify `scripts/lib/rules.py` (Teil 1); Create `tests/test_family_rules_channel.py`
**Interfaces:**
- Produces: `RuleSource` um optionales Feld `provenance: str | None = None` erweitert, `layer`-Wert
  `"family"`, Docstring nennt fünf Layer; `RuleSource.read_text()` stempelt bei gesetztem
  `provenance` den Text mit `apply_family_provenance`; `collect_rule_sources(agent_meta_root,
  platforms, *, config, project_root, log: SyncLog | None = None) -> list[RuleSource]` (Signatur
  rückwärtskompatibel, Reihenfolge `0-external`, `1-generic`, `2-platform`, `3-project`, danach
  Family); `_add_family_rule_sources(seen, config, project_root, log)`; Kollision:
  `log.error("<output_name>", "family.rule-collision: ... <framework/project path> ... <canon path>")`
  und Familien-Eintrag deterministisch überspringen; `FamilyError` ⇒ `log.error` + `SyncError`.
- Consumes: `resolve_family_sources`, `qualify_rule_name`, `check_family_collisions`,
  `apply_family_provenance`, `FamilyError` (S1/S2-T1); `SyncLog` (`lib.log`), `SyncError`
  (`lib.errors`); `RuleSource` (`rules.py:364-388`), `collect_rule_sources` (`:399-429`).
**Depends on:** S2-T1 · **Parallel:** —

- [x] Step 1: `tests/test_family_rules_channel.py` schreiben (fail): Fixture-Kanon mit
  `rules/entity-naming.md`; `collect_rule_sources(..., config=family_config, project_root=...,
  log=log)` liefert `output_name == "ha-gauge-entity-naming.md"`, `layer == "family"`,
  `read_text()` enthält `family-source: "ha-gauge@<canon>@<sha>"` und
  `> Family-Source: ha-gauge@<canon>@<sha>`; Kollisionsfall mit belegtem Namen (Fixture-Regel
  `rules/1-generic/ha-gauge-entity-naming.md`): Family-Eintrag fehlt im Ergebnis, Framework-Eintrag
  bleibt, `log.errors` enthält `family.rule-collision`, kein Overwrite; `FamilyError` bei kaputtem
  Pin ⇒ `SyncError`.
- [x] Step 2: `RuleSource`-Feld/Signatur/Docstring, `read_text`-Stempelung, `_add_family_rule_sources`
  und Aufruf nach `_add_project_rule_sources` (`rules.py:427`) implementieren; bei `log=None`
  lokales `SyncLog()` für Warnungen verwenden, Fehler aber immer in den übergebenen Log schreiben.
- [x] Step 3: pytest `tests/test_family_rules_channel.py` → grün; `python3 scripts/sync.py --validate`
  → rc 0.
- [x] Step 4: Commit `feat: deliver family rules as a fifth rule source slot`.

**Acceptance:** AC-9 (Name, Layer, Frontmatter + Kopfzeile), AC-10 (Kollision: Framework bleibt,
Skip, `log.error`).

### Task S2-T3: Channel-Verteilung und Projekt-Rules-Regression (IC-3, IC-8)

**Files:** Modify `scripts/lib/rules.py` (Teil 2: interne `collect_rule_sources`-Aufrufer reichen
`log` durch; Channel-/Cleanup-Anschluss prüfen); Create
`tests/test_family_project_rules_no_regression.py`
**Interfaces:**
- Produces: bestehende Writer verteilen Family-Rules unverändert über `rules_read_channels`; interne
  Aufrufer in `rules.py` (`:745`, `:1561`, `:1706`, `:1866`, `:2013`) reichen `log=log` durch, soweit
  im Scope; `rel_source` bleibt `rules/{layer}/{output_name}` (`rules.py:1811`, `:1889`) ohne
  Provider-Literal; `collect_rule_sources`-Reihenfolge bleibt wörtlich, Family-Slot nach `3-project`.
- Consumes: `RuleSource`-Family-Slot (S2-T2), `sync_project_rules` (`rules.py:1122-1173`),
  `rule_channels`-Capabilities (`scripts/lib/rule_channels.py:1-73`).
**Depends on:** S2-T2 · **Parallel:** —

- [x] Step 1: `tests/test_family_project_rules_no_regression.py` schreiben (fail): (a) Projekt mit
  `rules:`-Deklaration und Familie aktiv: `collect_rule_sources`-Reihenfolge ist
  `0-external`, `1-generic`, `2-platform`, `3-project`, dann Family; `sync_project_rules` schreibt
  `.claude/3-project/rules/<name>.md` und Managed-Index unverändert; (b) Provider-Fixture mit
  `rules_read_channels: [skills]` erhält die Family-Regel im Skill-Kanal des bestehenden Writers,
  keine Datei unter `.claude/rules/`; (c) Grep-Guard: kein `if provider ==` in
  `scripts/lib/family.py`, `scripts/lib/family_contracts.py`,
  `scripts/lib/consistency/family.py` und im Family-Slot von `rules.py`; (d) Spy: genau ein
  `git rev-parse HEAD` je Checkout, kein `git clone`/`git fetch`.
- [x] Step 2: `log=log` an die internen Aufrufer in `rules.py` durchreichen, wo vorhanden; bei
  `sync_rules`/Skill-Channel-Writer verifizieren, dass `layer == "family"` ohne Sonderpfad durch die
  bestehenden Writer läuft; Provider-Literale nicht einführen.
- [x] Step 3: pytest `tests/test_family_project_rules_no_regression.py
  tests/test_project_rules_artifact.py tests/test_project_rules_channels.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/consistency-check.py` → keine
  neuen Provider-Literal-Findings.
- [x] Step 4: Commit `test: pin family rules channel distribution and project rule isolation`.

**Acceptance:** AC-11 (Skills-Channel, kein hartes `.claude/rules/`), AC-21 (project-owned Kanal
unverändert, Family nach `3-project`), AC-23 (Git-Aufrufe, kein Provider-Literal).

## S3 — Snippet-Namespace

### Task S3-T1: Snippet-Namespace `FAMILY_<STEM>_BLOCK` (IC-5)

**Files:** Modify `scripts/lib/config.py` (Teil 2); Create `tests/test_family_snippets.py`
**Interfaces:**
- Produces: `_build_family_variables(variables: dict, config: dict, project_root: Path) -> list[str]`
  in `scripts/lib/config.py`; setzt bei `family:`-Key und aktivierter Klasse `snippets`:
  `FAMILY_<STEM>_BLOCK` für jede Kanon-Datei `<canon>/snippets/<name>.md` mit
  `<STEM> = re.sub(r"[^A-Za-z0-9]+", "_", stem).upper()` und Wert
  `render_family_snippet_block(raw_body, provenance)` sowie `FAMILY_SOURCE = provenance`; gibt
  Warnungen als `unmapped`-kompatible Liste zurück; Aufruf in `build_variables` nach
  `_build_snippet_variables` (`config.py:5072`); `project_root is None` oder abwesender Key/Klasse ⇒
  keine Variablen, keine Dateisystemzugriffe.
- Consumes: `resolve_family_sources`, `render_family_snippet_block` (S1-T4/S2-T1);
  `_load_block_snippet`/`_split_frontmatter`-Muster (`config.py:4692`); `build_variables`
  (`config.py:4930-4933`).
**Depends on:** S2-T1 (Helfer), S1-T2 (`config.py`-Stand) · **Parallel:** —

- [x] Step 1: `tests/test_family_snippets.py` schreiben (fail): Fixture-Kanon mit
  `snippets/entity-naming.md` (YAML-Frontmatter + Body); `build_variables(config, agent_meta_root,
  project_root)` setzt `FAMILY_ENTITY_NAMING_BLOCK` mit Kopfzeile
  `> Family-Source: ha-gauge@<canon>@<sha>`, Leerzeile und Body ohne Frontmatter sowie
  `FAMILY_SOURCE == provenance`; `len(AGENT_BLOCK_SNIPPETS) == 11`; ohne `family:`-Key oder
  `classes` ohne `snippets` existiert kein `FAMILY_*`-Schlüssel; definierter
  `{{FAMILY_ENTITY_NAMING_BLOCK}}`-Platzhalter wird über die bestehende Platzhalter-Mechanik
  substituiert.
- [x] Step 2: `_build_family_variables` implementieren und in `build_variables` direkt nach
  `_build_snippet_variables` (`:5072`) aufrufen; `Build_variables`-Rückgabe `unmapped` um Family-
  Warnungen ergänzen; `AGENT_BLOCK_SNIPPETS` und `_build_snippet_variables` nicht erweitern.
- [x] Step 3: pytest `tests/test_family_snippets.py` → grün; `python3 scripts/sync.py --dry-run`
  fehlerfrei (Selbst-Config ohne Key).
- [x] Step 4: Commit `feat: add dynamic family snippet block variables`.

**Acceptance:** AC-1 (keine Variablen ohne Key), AC-12 (`FAMILY_ENTITY_NAMING_BLOCK`,
`FAMILY_SOURCE`, `AGENT_BLOCK_SNIPPETS` unverändert), AC-13 (definierter Verweis substituiert).

## S4 — Vertrags-Daten, Drift, Idempotenz

### Task S4-T1: Vertrags-Daten-Renderer und Sidecar (IC-6)

**Files:** Create `scripts/lib/family_contracts.py`; Create `tests/test_family_contracts.py`
**Interfaces:**
- Produces: `FAMILY_CONTRACTS_DIR = FAMILY_SIDECAR_DIR` (`".meta-config/family"`);
  `normalize_contract_data(path: Path) -> dict` (JSON oder YAML, mapping-validiert, sonst
  `FamilyError("family.contract-invalid: ...")`); `render_family_contracts(sources: list[FamilySource],
  project_root: Path, log: SyncLog, dry_run: bool) -> None`; Zielname
  `{family}-{source.stem}`; Dateien `.meta-config/family/<name>.json` (UTF-8,
  `json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n"`) und
  `.meta-config/family/<name>.meta.yaml` mit Schlüsseln `family-source`, `family`, `canon`, `pin`,
  `source` (`contracts/<file>`), `sha256` (Hex über normalisierte JSON-Bytes), deterministisch
  sortiert; Managed-Index `.meta-config/family/.agent-meta-managed`; Content-Vergleich über
  `sha256`; Dry-Run `record_pending`/`record_pending_removal` + `log.action`; Stale-Cleanup,
  Foreign-Dateien unberührt + WARN; keine Verzeichnisanlage, wenn keine Quelle Contracts hat.
- Consumes: `FamilySource` (S1-T4), `FamilyError` (S1-T1), `rule_index`-Helfer
  (`MANAGED_INDEX_FILENAME`, `read_managed_index`, `cleanup_stale_managed_files`,
  `write_managed_index`), `io.record_pending`/`io.record_pending_removal`, `SyncLog`.
**Depends on:** S1-T4 · **Parallel:** —

- [x] Step 1: `tests/test_family_contracts.py` schreiben (fail): YAML- und JSON-Quelle mit
  verschachtelter Map ergibt sortiertes 2-Space-JSON mit Trailing-Newline; Sidecar enthält
  `family-source`, `family`, `canon`, `pin`, `source`, `sha256`, wobei `sha256` den JSON-Bytes
  entspricht; Nicht-Mapping/Parse-Fehler ⇒ `FamilyError` mit `family.contract-invalid` und keine
  Datei/Teilausgabe; zweiter Lauf schreibt nicht (Content-Idempotenz); Stale-Managed-Datei wird
  entfernt, fremde Datei im Zielverzeichnis bleibt + WARN; Dry-Run schreibt nichts, ruft
  `record_pending`/`record_pending_removal` und `log.action`; leere `contracts`-Liste und kein
  Zielverzeichnis ⇒ Verzeichnis wird nicht angelegt.
- [x] Step 2: `normalize_contract_data` und `render_family_contracts` implementieren; alle Quellen
  vor dem ersten Write validieren (fail-closed, keine Teilausgabe); Managed-Index-Muster aus
  `sync_project_rules` (`rules.py:1122-1173`) übernehmen.
- [x] Step 3: pytest `tests/test_family_contracts.py` → grün; `python3 scripts/sync.py --validate`
  → rc 0.
- [x] Step 4: Commit `feat: render family contract data with provenance sidecar`.

**Acceptance:** AC-1 (no-op ohne Contracts/Key), AC-14 (JSON + Sidecar + sha256), AC-15 (invalid ⇒
ERROR, keine Teilausgabe), AC-16 (Cleanup/Foreign).

### Task S4-T2: Stage-6-Wiring, `--check`-Drift und Idempotenz (IC-8)

**Files:** Modify `scripts/lib/sync_pipeline.py`; Create `tests/test_family_drift_check.py`; Create
`tests/test_family_sync_idempotence.py`
**Interfaces:**
- Produces: Im Top von `_sync_stage_per_provider` (`sync_pipeline.py:1568`, neben
  `sync_project_rules` `:1639-1643`) Aufruf `resolve_family_sources(config, project_root, log)` und
  `render_family_contracts(_family_sources, project_root, log, args.dry_run)`; `FamilyError` ⇒
  `log.error("family", str(exc))` und `raise SyncError(str(exc))` (Abbruch mit Exit ≠ 0);
  `--check` setzt `dry_run=True` (`sync.py:740-744`), sodass fehlende/abweichende Materialisierung
  und Stale-Removal als Drift (Exit 1) erscheinen; kein Zugriff ohne `family:`-Key.
- Consumes: `resolve_family_sources` (S1-T4), `render_family_contracts` (S4-T1),
  `SyncError`, `args.dry_run`; `sync_project_rules`-Aufrufblock als Position.
**Depends on:** S2-T3, S3-T1, S4-T1 · **Parallel:** —

- [x] Step 1: `tests/test_family_drift_check.py` schreiben (fail): Fixture-Projekt mit Familie und
  `contracts/entities.yaml`; erster Sync materialisiert; `--check` auf aktuellem Stand Exit 0;
  `.meta-config/family/<name>.json` gelöscht oder inhaltlich verändert ⇒ `--check` Exit 1 und Report
  nennt ausstehende Materialisierung; entfernte Kanon-Datei ⇒ `--check` Exit 1 (Stale-Removal).
- [x] Step 2: `tests/test_family_sync_idempotence.py` schreiben (fail): zwei Syncs mit identischem
  Pin erzeugen byte-identische Family-Artefakte (Rule-Ausgabe, Snippet-Variable, Contract-JSON,
  Sidecar, Managed-Index); Pin-Bump mit gleichem Datenergebnis lässt das `<name>.json` byte-gleich
  (Sidecar aktualisiert `family-source`/`pin`, `sha256` unverändert); Key entfernen + Sync entfernt
  alle zuvor managed Family-Dateien, fremde Datei in `.meta-config/family/` bleibt + WARN; Sync
  ohne Key berührt das Verzeichnis nicht.
- [x] Step 3: Wiring in `sync_pipeline.py` implementieren; `FamilyError` abfangen und `SyncError`
  auslösen; `args.dry_run` unverändert durchreichen; keine Provider-spezifische Verzweigung.
- [x] Step 4: pytest `tests/test_family_drift_check.py tests/test_family_sync_idempotence.py
  tests/test_family_contracts.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün;
  `python3 scripts/sync.py --dry-run` fehlerfrei.
- [x] Step 5: Commit `feat: materialize family contracts in sync stage six with drift check`.

**Acceptance:** AC-15 (invalid Abbruch), AC-16 (Cleanup/Rollback/pin-stabiles Datenartefakt),
AC-17 (`--check` Exit 1/0), AC-18 (Byte-Idempotenz).

## S5 — Validierung und Consistency

### Task S5-T1: Consistency-Modul und Finding-IDs (IC-7)

**Files:** Create `scripts/lib/consistency/family.py`; Create `tests/test_family_validation.py`
**Interfaces:**
- Produces: Die 15 stabilen Finding-IDs aus Spec IC-7 (`family.invalid-config`,
  `family.checkout-invalid`, `family.checkout-missing`, `family.pin-not-a-commit`,
  `family.pin-mismatch`, `family.roster-missing`, `family.roster-invalid`,
  `family.roster-mismatch`, `family.identity-mismatch`, `family.rule-collision`,
  `family.unknown-file`, `family.contract-invalid`, `family.unknown-snippet-variable`,
  `family.provenance-missing`, `family.snippet-unused`) mit Severity gemäß Tabelle;
  `check_family(agent_meta_root: Path, project_root: Path | None, config: dict | None) ->
  list[Finding]` (leere Liste bei `project_root`/`config` `None` oder fehlendem `family:`-Key;
  wirft nie: jeder Fehler ist Finding); `check_family_provenance(project_root: Path, config: dict) ->
  list[Finding]` (materialisierte `.meta-config/family/*.json` mit passendem Sidecar inkl. Pin/
  sha256; gerenderte Rule-Ziele mit `family-source` + Kopfzeile); Snippet-Referenz-Scan über
  `agent_meta_root/agents/**/*.md` und `project_root/.claude/3-project/*-ext.md` nach
  `{{FAMILY_[A-Z0-9_]+_BLOCK}}`.
- Consumes: `lib.family` (S1/S2), `check_family_collisions` (S2-T1),
  `scripts/lib/consistency/report.py:Finding`/`Severity`; `scripts/lib/consistency/config_unknown_keys`
  bleibt unberührt.
**Depends on:** S4-T2 · **Parallel:** —

- [x] Step 1: `tests/test_family_validation.py` schreiben (fail): leere Liste bei `None`/ohne Key;
  für jede Finding-ID ein Fixture-Fall und Severity-Check (ERROR: invalid-config,
  checkout-invalid, checkout-missing, pin-not-a-commit, pin-mismatch, roster-invalid,
  identity-mismatch, rule-collision, contract-invalid, unknown-snippet-variable,
  provenance-missing; WARN: roster-missing, roster-mismatch, unknown-file; INFO: snippet-unused);
  unbekannte Kanon-Dateien (`roles/x.md`, `hooks/x.sh`, `commands/x.md`) erzeugen keine Ausgabe und
  genau ein `family.unknown-file` WARN; keine Discovery-/Rollen-Finding-IDs; Meldung nennt Datei/
  Deklaration; `check_family_provenance` erkennt fehlenden Sidecar oder fehlende Provenance-Zeile.
- [x] Step 2: `scripts/lib/consistency/family.py` implementieren; `FamilyError` je Fall in passendes
  Finding mappen (stabile IDs, kein neuer ID-Name); `Finding.file` mit relativer Datei/
  `.meta-config/project.yaml` füllen; Snippet-Scan deterministisch sortiert.
- [x] Step 3: pytest `tests/test_family_validation.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün;
  `python3 scripts/consistency-check.py` → rc 0 (Selbst-Config ohne Key liefert keine Family-Findings).
- [x] Step 4: Commit `feat: add family consistency checks with stable finding ids`.

**Acceptance:** AC-5..AC-10 (Finding-Diagnose), AC-13 (unbekannte Snippet-Variable), AC-15
(contract-invalid), AC-19 (unknown-file WARN), AC-20 (stabile IDs/Mengen), AC-24 (Datei genannt).

### Task S5-T2: Consistency- und CLI-Wiring (IC-7, IC-8)

**Files:** Modify `scripts/consistency-check.py`; Modify `scripts/lib/cli_commands.py`; Modify
`tests/test_family_validation.py` (Append, Autor S5-T1)
**Interfaces:**
- Produces: `scripts/consistency-check.py` importiert `check_family` im Import-Block (`:47-95`) und
  hängt das Ergebnis in `run_checks` (`:453-541`) neben `check_pr_templates` (`:537`) an, nur wenn
  `project_root is not None and config is not None`; `scripts/lib/cli_commands.py` überlässt
  Family-Findings dem bestehenden `_run_consistency_checks`-Pfad (Report +
  `consistency_errors` → Exit 1 bei ERROR, Exit 0 bei WARN/INFO) und ergänzt im normalen
  Sync-Tail (nach `provider_rule_errors`, `:2865-2871`) Exit 1, wenn `log.errors` einen
  `family.rule-collision`-Eintrag enthält.
- Consumes: `check_family` (S5-T1), `run_checks`-Signatur (`project_root`, `config`),
  `_run_consistency_checks` (`cli_commands.py:165-208`), `--check`-Exit (`:2841-2858`).
**Depends on:** S5-T1 · **Parallel:** —

- [x] Step 1: Tests an `tests/test_family_validation.py` anhängen (fail): `run_checks(root,
  project_root=project_root, config=config)` enthält Family-Findings; `run_checks(root,
  project_root=None, config=None)` enthält keine; `--validate`-äquivalenter Report druckt
  Family-IDs, ERROR-Finding erhöht den Exit auf 1, WARN/INFO lassen Exit 0; normaler Sync-Tail mit
  `family.rule-collision` in `log.errors` beendet mit Exit 1.
- [x] Step 2: `scripts/consistency-check.py` verdrahten (Import + Guard-Aufruf); in
  `scripts/lib/cli_commands.py` den Family-Kollisions-Exit im Sync-Tail implementieren (Kommentar auf
  IC-8/AC-10 verweisen; `--check` bleibt über `log.errors` gedeckt).
- [x] Step 3: pytest `tests/test_family_validation.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün;
  `python3 scripts/sync.py --validate` → rc 0; `python3 scripts/consistency-check.py` → rc 0.
- [x] Step 4: Commit `feat: wire family consistency checks into validate and sync exit`.

**Acceptance:** AC-10 (Kollision Exit 1), AC-20 (`--validate`-Report, Exit-Semantik), AC-24
(Report nennt Datei/Deklaration).

## S6 — Trust-Boundary-Doku, ADR, Trace

### Task S6-T1: ADR 0012, Guide und Doku-Vertragstest (IC-9, IC-10)

**Files:** Create `docs/adr/0012-family-content-channel.md`; Create
`docs/guides/features/family-canon.md`; Create `tests/test_family_docs_contract.py`
**Interfaces:**
- Produces: ADR `docs/adr/0012-family-content-channel.md` (MADR-minimal, Status Accepted,
  Datum 2026-12-17, Bezug #877/Spec/Plan; Kontext = Concept F1/F3/F7; Entscheidung = Inhaltskanal
  Rules/Snippets/Vertrags-Daten + gepinnter Checkout im Mitglied + Provenance; Konsequenzen = kein
  Layer, Pin-Bump-PR ohne Auto-Merge, Trust beim Mitglied/Kanon-Owner, Restrisiko Supply-Chain wie
  project-owned Rules; Alternativen = 2.5/3.5-Layer, External-Skills-Mechanik, Registry,
  projectRule-Transport); Guide `docs/guides/features/family-canon.md` (Kanon-Layout `rules/`,
  `snippets/`, `contracts/`, `family.yaml`; Member-Config-Beispiel mit `family:`; Pin-Bump-PR-Ablauf;
  Provenance-Format `family@canon@commit`; `--check`/`--validate`; Rollback per Key; Trust-Boundary
  und technische Gates); `tests/test_family_docs_contract.py`.
- Consumes: Spec IC-9/IC-10, IC-1/IC-2/IC-3/IC-4/IC-6-Fehler-/Provenance-Fakten (S1–S5),
  ADR-0011-Formatvorbild als Nummerierungs-Vorgänger.
**Depends on:** S5-T2 · **Parallel:** —

- [x] Step 1: `tests/test_family_docs_contract.py` schreiben (fail): beide Dateien existieren;
  ADR enthält Abschnitte Kontext/Entscheidung/Konsequenzen/Alternativen und die Begriffe
  `keine Layer`/`Quelle`, `Pin-Bump`/`PR`, `Trust`/`Mitglied`, `0012`; Guide enthält
  `family:`, `rules/`, `snippets/`, `contracts/`, `family.yaml`, `family-source`,
  `pinned_commit`, `git submodule update --init`, `--check`, `--validate`, Rollback per Key und den
  Hinweis, dass keine `approved`-Zentralfreigabe existiert; Grep-Guard: Guide verspricht keine
  Familien-Rollen/Hooks/Commands.
- [x] Step 2: ADR 0012 und Guide schreiben; keine neuen erfundenen Entscheidungen außerhalb von
  O1–O9/F1–F7; Status der Entscheidungen mit Verweis auf Spec/Concept belegen.
- [x] Step 3: pytest `tests/test_family_docs_contract.py` → grün.
- [x] Step 4: Commit `docs: document family content channel trust boundary and usage`.

**Acceptance:** AC-24 (ADR + Guide vorhanden und inhaltlich vollständig), AC-19 (Doku grenzt
Rollen/Hooks/Commands aus).

### Task S6-T2: Layer-Modell, INDEX und Abschlussverifikation (IC-9, IC-10)

**Files:** Modify `docs/architecture/01-layer-model.md`; Modify `docs/INDEX.md`
**Interfaces:**
- Produces: Hinweis unter „Ordner-Tiefe ist keine Layer-Priorität" (`01-layer-model.md:17-45`),
  dass Familie eine **Quelle** im Rules-/Content-Kanal ist, keine Prioritätsstufe; Tabelle `:32`
  wörtlich unverändert; `docs/INDEX.md` ergänzt ADR-0012-Zeile und
  `guides/features/family-canon.md`-Zeile, Zähler `## adr (12)`/`## guides (36)` konsistent; die
  Plan-Zeile (`docs/plans/2026-12-17-family-layer-877-plan.md`) ist bereits gesetzt.
- Consumes: ADR/Guide (S6-T1), bestehende `docs/INDEX.md`-Zeilen `:296`, `:556`, `:475-476`;
  `doc_index`-Policy (`docs`/`adr`/`guides` = indexed).
**Depends on:** S6-T1 · **Parallel:** —

- [x] Step 1: Absatz in `docs/architecture/01-layer-model.md` ergänzen (nicht umschreiben);
  `grep -n "0-external < 1-generic < 2-platform < 3-project" docs/architecture/01-layer-model.md`
  liefert `:32` unverändert; kein neuer Layer-Ordner (`ls agents/` unverändert
  `0-external`, `1-generic`, `2-platform`).
- [x] Step 2: `docs/INDEX.md` um ADR-0012- und Guide-Zeile erweitern; `adr (11)` → `adr (12)`,
  `guides (35)` → `guides (36)`; Plan-Zeile vorhanden, `plans (139)` → 140.
- [x] Step 3: Verifikationskommandos ausführen: `python3 scripts/doc-index-check.py --index
  docs/INDEX.md` → rc 0; `grep -rn "2.5-subplatform\|3.5-family" scripts/ agents/` → keine neue
  Quelle; `git diff --exit-code -- scripts/lib/discovery.py scripts/lib/frontmatter.py
  scripts/lib/managed_block.py agents/` → Diff leer (kein Output/rc 0); `python3 scripts/sync.py
  --validate` → rc 0; `python3 -m pytest tests/test_family_docs_contract.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [x] Step 4: Commit `docs: state family content channel as source not layer and index adr guide`.

**Acceptance:** AC-1 (`family:`-Key abwesend = byte-identisch; Goldens unverändert), AC-22
(keine Layer-Änderung, Discovery/frontmatter Diff leer), AC-24 (Layer-Doku + INDEX-Zeilen).

## Verification Commands (Gesamtlauf am Ende von S6)

```bash
python3 -m pytest \
  tests/test_family_containment.py tests/test_family_schema.py tests/test_family_identity.py \
  tests/test_family_resolver.py tests/test_family_provenance_stability.py tests/test_family_rules_channel.py \
  tests/test_family_project_rules_no_regression.py tests/test_family_snippets.py \
  tests/test_family_contracts.py tests/test_family_drift_check.py tests/test_family_sync_idempotence.py \
  tests/test_family_validation.py tests/test_family_docs_contract.py \
  -q --basetemp=/var/tmp/agent-meta-pytest
python3 scripts/sync.py --validate
python3 scripts/sync.py --dry-run
python3 scripts/consistency-check.py
python3 scripts/doc-index-check.py --index docs/INDEX.md
grep -n "0-external < 1-generic < 2-platform < 3-project" docs/architecture/01-layer-model.md
grep -rn "if provider ==" scripts/lib/family.py scripts/lib/family_contracts.py scripts/lib/consistency/family.py
```

## AC-Trace-Matrix (AC → IC → Task → Nachweis)

| AC | IC | Task(s) | Nachweis |
|---|---|---|---|
| AC-1 | IC-1/IC-5/IC-6 | S1-T2, S3-T1, S4-T1, S4-T2, S6-T2 | Ohne Key keine Family-Variablen/-Verzeichnisse/-Schreibzugriffe; Goldens und bestehende Tests unverändert (`test_family_schema.py`, `test_family_snippets.py`, `test_family_contracts.py`, `sync.py --dry-run`) |
| AC-2 | IC-1 | S1-T2 | Schema akzeptiert gültigen Block; `_validate_family` rc 0 |
| AC-3 | IC-1 | S1-T1, S1-T2 | Fehlerhafte Slug-/SHA-Deklaration ⇒ Exit 1 mit `ERROR: <config_path>: family:`, kein Write |
| AC-4 | IC-1/IC-2 | S1-T1, S1-T2 | `checkout` absolut/`..`/Symlink-Escape ⇒ `family.checkout-invalid` |
| AC-5 | IC-1/IC-2 | S1-T1, S1-T4, S5-T1 | Fehlendes Checkout ⇒ `family.checkout-missing` + Handlungsanweisung, kein Clone |
| AC-6 | IC-1/IC-7 | S1-T1, S4-T2, S5-T1 | HEAD ≠ Pin ⇒ `family.pin-mismatch` mit `actual`/`expected`; kein Write |
| AC-7 | IC-2/IC-7 | S1-T3, S1-T4, S5-T1 | Roster-Mitglied fehlt ⇒ WARN `family.roster-mismatch` mit beiden Werten, Exit 0 |
| AC-8 | IC-2/IC-7 | S1-T3, S1-T4, S5-T1 | Slug-/Canon-Abweichung ⇒ ERROR `family.identity-mismatch`, Exit ≠ 0 |
| AC-9 | IC-3/IC-4 | S2-T1, S2-T2 | Rule `ha-gauge-entity-naming.md`, `layer == "family"`, Frontmatter `family-source` + Kopfzeile |
| AC-10 | IC-3/IC-7/IC-8 | S2-T1, S2-T2, S5-T1, S5-T2 | Kollision: Family übersprungen, Framework bleibt, `log.error`/`--validate` `family.rule-collision`, Exit 1 |
| AC-11 | IC-3 | S2-T3 | Provider mit `rules_read_channels: skills` erhält Family-Rule über bestehenden Writer, kein hartes `.claude/rules/` |
| AC-12 | IC-5 | S3-T1 | `FAMILY_ENTITY_NAMING_BLOCK` mit Kopfzeile + Body, `FAMILY_SOURCE`; `AGENT_BLOCK_SNIPPETS` bleibt 11 |
| AC-13 | IC-5/IC-7 | S3-T1, S5-T1 | Definierter `{{FAMILY_FOO_BLOCK}}` substituiert; fehlende Kanon-Datei ⇒ `family.unknown-snippet-variable` ERROR |
| AC-14 | IC-6 | S4-T1 | `.meta-config/family/<family>-entities.json` sortiert/2-Space/Trailing-Newline + `.meta.yaml` mit `family-source`, `pin`, `sha256` |
| AC-15 | IC-6/IC-7 | S4-T1, S4-T2, S5-T1 | Nicht-Mapping/ungültig ⇒ `family.contract-invalid`, Exit ≠ 0, keine Teilausgabe |
| AC-16 | IC-6/IC-8 | S4-T1, S4-T2 | Key-Entfernen entfernt managed Family-Artefakte; Fremddateien unberührt + WARN; Pin-Bump ändert Datenartefakt nicht |
| AC-17 | IC-8 | S4-T2 | `--check` Exit 1 bei fehlender/abweichender Materialisierung, Exit 0 aktuell |
| AC-18 | IC-4/IC-8 | S2-T1, S4-T2 | Zwei Syncs byte-identisch; `managed_block.has_drift`/`stamp_block` unverändert (`v=` Body-Hash) |
| AC-19 | IC-2/IC-7 | S1-T4, S5-T1, S6-T1 | Kanon-Dateien außerhalb Allowlist ignoriert + `family.unknown-file` WARN; keine Rollen/Hooks/Commands |
| AC-20 | IC-7 | S5-T1, S5-T2 | Consistency-Report enthält alle Family-Findings mit stabilen IDs; ERROR ⇒ Exit 1, WARN/INFO ⇒ Exit 0; keine Discovery-/Rollen-Findings |
| AC-21 | IC-3/IC-8 | S2-T3 | `rules:`-Kanal unverändert, Family-Slot nach `3-project` |
| AC-22 | IC-9 | S6-T2, S6-T1 | Prioritätstabelle `:32` unverändert, kein neuer Layer-Ordner, `discovery.py`/`frontmatter.py` Diff leer |
| AC-23 | IC-2/IC-3 | S1-T1, S2-T3 | Ein `git rev-parse` je Checkout, kein Clone/Fetch, kein Provider-Literal |
| AC-24 | IC-7/IC-9/IC-10 | S5-T2, S6-T1, S6-T2 | `--validate`/Report nennt Datei/Deklaration; ADR 0012, Guide, Layer-Doku und INDEX-Zeilen vorhanden |

## Risiken und Minderung (Plan-Sicht)

| Risiko | Minderung im Plan | Restrisiko |
|---|---|---|
| **R1/R2** (zwei Gates, Rollen-Stem-Eindeutigkeit) | v1 ändert nur `collect_rule_sources`; `discovery.py`/`frontmatter.py` bleiben unberührt; S6-T2 prüft leeren Diff | gering in v1 |
| **R3** (Golden-Churn) | Invariante 1 über alle Slices; keine Golden-Datei geändert; bestehende Tests als Regressionsnachweis | gering |
| **R4** (Containment/Pfad-Traversal/Symlink) | `checkout` relativ, kein `..`, `realpath` unter `project_root`; Kandidaten-realpath unter Checkout-Root; Tests in `test_family_containment.py`/`test_family_resolver.py`; Konvention, keine Security Boundary | mittel (bewusst) |
| **R5** (Doku-Widerspruch Priority) | Korrektur bleibt #958 S5-T3; #877 dupliziert sie nicht; S6-T2 ändert nur Hinweis, nicht Tabelle | gering (wenn #958 vor #877 landet) |
| **R6** (Fehlentscheidung trifft drei HACS-Repos) | Rollback per Key (S4-T2 test); Provenance sichtbar; Pin-Bump-PR ohne Auto-Merge | mittel (Release-Kosten) |
| **R7** (Offline/Pin) | Kein Clone/Fetch; ein `git rev-parse` mit Timeout 5 s; Pin-Mismatch ERROR | gering |
| **R8** (Provenance vs. Byte-Stabilität) | Provenance nur für Mitglieder mit Key; `v=` Body-Hash unverändert; S2-T1 test | gering |
| **R9** (`ActiveSet.sources`) | Keine Änderung an Context-Profiles; Family-Rules materialisieren als normale Rules im Kanal | mittel (nur künftige Erweiterung) |
| **R10** (Roster vs. Opt-in) | Roster-Mismatch WARN mit beiden Werten, Identitätskonflikt ERROR; Forks bleiben möglich | gering |
| **R12** (Supply-Chain/Trust) | Opt-in + technische Gates + Provenance; Doku in ADR 0012/Guide; kein `approved`-Gate (bewusst) | mittel (dokumentiert) |
| **R13** (unbenutzte Routen) | Snippet nur per expliziter Referenz; `family.snippet-unused` INFO; `--check` erkennt Materialisierungsdrift | gering |
| **R14** (Config-Validierung bei jedem Load) | Gewollt fail-closed; Meldungen nennen exakte Handlungsanweisung | gering |

## Nicht-Ziele (Plan-Schnitt)

- **N1/N2:** kein Produktivcode in Spec; keine Familien-Rollen in v1; Rollen-Discovery bleibt
  unangetastet (kein `agents/**`-Edit).
- **N3/N4:** keine Rollen/Hooks/Commands im Kanon; kein neuer Layer-Ordner `2.5-*`/`3.5-*`.
- **N5/N6/N7:** keine Änderung am project-owned Rules-Kanal; keine Domänen für `rules/`/`hooks/`/
  `commands`; keine physische Migration bestehender Repos/Templates.
- **N8/N9:** kein Netzwerk/kein Clone zur Sync-Zeit; keine Provider-Sonderlogik (`if provider ==`),
  kein hartes `.claude/rules/`.
- **N10/N11/N12:** kein neuer Managed-Block-Marker-Key; keine Security-Boundary-Behauptung;
  kein `ActiveSet.sources`-Wert `family` in v1.

## Self-Review

- **Spec-Abdeckung:** 24 ACs (AC-1..AC-24) sind je mindestens einem Task und einem Test/Nachweis
  zugeordnet (AC-Trace-Matrix); 10 ICs (IC-1..IC-10) sind auf die Scheiben S1–S6 abgebildet.
- **Task-Granularität:** 14 bite-sized Tasks; jeder Task hat TDD-Steps (Test fail → Implementierung →
  Test pass → Commit), exakte `Files:`-Ownership und nicht-leere `Interfaces:` (Produces/Consumes).
- **Datei-Abdeckung:** 26/26 Dateien der Spec-Dateiliste sind einem Task zugeordnet:
  S1: `family.py` (S1-T1..S1-T4, S2-T1), `config/project-config.schema.json` (S1-T2), `config.py`
  (S1-T2, S3-T1), `test_family_containment.py` (S1-T1), `test_family_schema.py` (S1-T2),
  `test_family_identity.py` (S1-T3), `test_family_resolver.py` (S1-T4);
  S2: `rules.py` (S2-T2, S2-T3), `test_family_rules_channel.py` (S2-T2),
  `test_family_project_rules_no_regression.py` (S2-T3), `test_family_provenance_stability.py` (S2-T1);
  S3: `test_family_snippets.py` (S3-T1);
  S4: `family_contracts.py` (S4-T1), `test_family_contracts.py` (S4-T1), `sync_pipeline.py` (S4-T2),
  `test_family_drift_check.py` (S4-T2), `test_family_sync_idempotence.py` (S4-T2);
  S5: `consistency/family.py` (S5-T1), `test_family_validation.py` (S5-T1, Append S5-T2),
  `consistency-check.py` (S5-T2), `cli_commands.py` (S5-T2);
  S6: `adr/0012-family-content-channel.md` (S6-T1), `guides/features/family-canon.md` (S6-T1),
  `test_family_docs_contract.py` (S6-T1), `architecture/01-layer-model.md` (S6-T2), `INDEX.md`
  (S6-T2; Plan-Zeile durch Planner).
- **Ownership/Barrieren:** Keine Parallel-Gruppe deklariert; geteilte Dateien (`family.py`,
  `rules.py`, `config.py`, `docs/INDEX.md`) haben einen sequenziellen Writer; nur S5-T2 appended in
  die von S5-T1 erstellte Testdatei (nach S5-T1).
- **Nicht berührt:** `managed_block.py`, `discovery.py`, `frontmatter.py`, `rule_channels.py`,
  `skills.py`, `io.py`, `rule_index.py`, `agents/**`, `rules/**`, Goldens/Fixtures.
- **Offene Punkte:** Keine blockierenden. Detailentscheidungen innerhalb der ICs sind deterministisch
  festgelegt: Snippet-Warnungen nutzen lokales `SyncLog()` in `_build_family_variables`; der
  Normal-Sync-Exit für `family.rule-collision` wird im CLI-Tail über `log.errors`-Einträge mit
  `family.rule-collision` ermittelt (Muster `provider_rule_errors`, ohne `SyncLog` zu ändern);
  `config.py` wird in S1-T2 und S3-T1 sequenziell zweimal geändert.
