# agent-meta — Development Conventions

## Hard Invariants

1. `{{AGENTS_DIR}}` is generated output — never edit manually. Make changes in `agents/` or `.meta-config/project.yaml`.
2. Bump agent version in frontmatter on every content change:
   - Major (`X.0.0`): renamed variable, changed behavior, new mandatory section
   - Minor (`x.Y.0`): new optional section, expanded scope
   - Patch (`x.y.Z`): text improvements, clarifications, config path fixes
   - Platform agents (`2-platform/`) also keep `based-on` up to date.
3. Placeholders are always `{{%GROSS_MIT_UNTERSTRICH%}}`. Lowercase or mixed case will not match.

## Naming-Konvention (Frontmatter `name:`)

Generische Templates in `agents/1-generic/` verwenden `name: template-<rolle>`. Ausnahme:
SE-Rollen (`se-*.md`) verwenden `name: se-<rolle>` ohne `template-`-Präfix — bewusste
Abweichung, um SE-Cascade-spezifische Rollen visuell von generischen Rollen zu
unterscheiden (Audit #412). Keine funktionale Abhängigkeit vom Präfix — reine Konvention,
nirgends in `scripts/lib/` oder den Consistency-Checks geprüft. Neue Rollen außerhalb der
SE-Kaskade folgen der Standardkonvention; weitere Ausnahmen sollten hier dokumentiert werden.

## Composition-Risiko: Instruction Bleed

Bei `extends + patches` in `2-platform/` und `3-project/` gilt:

**Instruction Bleed:** Text-Level-Composition kann Behavioral-Logic ungewollt zwischen Schichten übertragen — ein `append-after` an einer Section, die in einer anderen Schicht semantisch umdefiniert wurde, produziert widersprüchliche Instruktionen im generierten Agent.

**Prüfpunkte vor einem Patch-Commit:**
- Überschreibt der Patch eine Section, die in der übergeordneten Schicht eine andere Semantik trägt?
- Erzeugt `append-after` doppelte oder widersprüchliche Regelaussagen?
- Ist der Override vollständig (replace) oder additiv (append-after)? Additiv = höheres Bleed-Risiko.

> Empirische Grundlage: Instruction Bleed Paper (arXiv:2606.26356) belegt Cross-Module-Interference bei Text-Level-Composition als häufige Fehlerquelle.

## Domain Subfolders (#820)

A role template sits directly in `agents/1-generic/<role>.md` (depth 0) or in **exactly one** domain
folder `agents/1-generic/<domain>/<role>.md` (depth 1). Contract and rationale:
`docs/specs/2026-12-13-domain-subfolders-820-spec.md` (D1/D2/D3/D8).

- **Declare before use:** a domain folder must be listed in `config/domains.yaml` (start set: `se`,
  `knowledge`). A folder that is missing there is an ERROR (`discovery.unknown-domain-folder`).
- **One level only:** `<domain>/<sub>/<role>.md` is not supported (`MAX_DEPTH = 1`) and is reported as
  the same ERROR instead of being read silently.
- **Role identity stays the file stem:** stems are globally unique across domains. `<domain>/<role>` is
  an addressing form only (admin UI, `role_path`), never a role name in prompts, configs or pins. A
  duplicate stem is an ERROR (`discovery.duplicate-role-stem`).
- **`_`-reserved files stay reserved:** `_README.md`, `_wf-*-reference.md` and the like are not roles,
  at any level.
- **`based-on:` accepts both forms:** `1-generic/<role>.md@<version>` and
  `1-generic/<domain>/<role>.md@<version>`. An unresolvable pin is a WARNING, not a silent skip.
- **Output names stay flat:** `standalone/agents/<role>.md` and the Hermes pack stay `<role>`; only
  provenance and messages name the nested path.
- **One discovery implementation:** `scripts/lib/discovery.py` (`iter_role_templates`, `role_path`,
  `load_domains`) is the single role discovery — a new path reader consumes it instead of globbing its
  own tree; `tests/test_discovery_single_source.py` enforces this.
- **No migration here:** the existing templates stay flat; the physical re-clustering is a separate
  slice with its own approval (D10).

## Adding a New Agent Role

Manual (required):
1. Create `agents/1-generic/<role>.md` with frontmatter: `name`, `version`, `description`, `hint`, `tools`.
   A domain role goes into `agents/1-generic/<domain>/<role>.md` (declare the domain in
   `config/domains.yaml` first, see "Domain Subfolders" above)
2. Add entry in `config/role-defaults.yaml`
3. Update `docs/guides/setup/instantiate-project.md`

Optional frontmatter field `reference_standards`: a YAML list of strings naming the
standards a role applies, in the MVP format `<STANDARD>[@<version>][#<section>]`
(e.g. `["Diátaxis", "C4 model", "arc42@9#5"]`). It is validated structurally by the
consistency check (no registry) and is **stripped from every generated provider
frontmatter by default** — opt-in keep is config-only via
`provider-options.<Provider>.frontmatter-keep-fields` (see
`docs/providers/multi-provider.md`).

### Standard section schema (workers)

Every new worker role in `agents/1-generic/` — flat or in one domain folder — must use the
canonical English section names in this fixed order (the order is the cache prefix, stable → variable):

`Purpose` → `Boundaries` → `Parse input` → `Workflow` → `Output contract` →
`Don'ts` → `Escalation` → `Project context` → `Language`

They map to the template blocks `frontmatter` → `> Extension` → `<persona>` →
`<workflow>` → `<rules>` → `<context>` → trailing blocks. Legacy names (`Sprache`,
`Projektkontext`, `Return`, `JSON Output Schema`, …) are deprecated: rename them and
follow the `patches`-anchor rule in `docs/guides/features/agent-composition.md`
(IC-7). The rubric lint enforces the schema via R1 (frontmatter `description` ≤ 160
chars), R2 (`Boundaries` + `Does not` ≤ 5 + escalation target), R4 (exactly one
`Output contract`, schema ≤ 25 lines), R5 (`Don'ts` ≤ 7, no reasoning prose), R9
(no `Issue #N` in the body) and R11 (< 5 % DE markers + canonical section names).

Auto-generated by `sync.py` (never edit manually):
- `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `.continue/config.yaml`
- `.*/agents/*.md`
- `docs/agent-graph.html`, `docs/agent-mindmap.md`
- `.*/rules/conventions.md`
- `config/project-config.schema.json` roles enum

Only `1-generic/<role>.md` (or `1-generic/<domain>/<role>.md`), `config/role-defaults.yaml`, and `docs/guides/setup/instantiate-project.md` are maintained manually.

## Neue-Rolle-Checkliste

Gilt für jede neue Rolle (geprüft bei `meta-doctor`, Spec IC-28). Je Rolle vollständig, sonst kein Merge.

1. Template `agents/1-generic/<role>.md`: `name: template-<role>`, `version: "1.0.0"`, kein `model:`, Tools je Rolle minimal (read-only-Rollen ohne `Write`/`Edit`/`Agent`), `prompt_mode: modern`, Extension-Pointer, Platzhalter `PROJECT_CONTEXT`, `PROMPT_INJECTION_DEFENSE_BLOCK` und `OUTPUT_GUARD_BLOCK` (jeweils als doppelt geklammerter Platzhalter), Output-Contract; alle Platzhalter in `consistency/placeholders.py` bekannt, jedes bedingte Flag in `standalone.py` eingetragen. Prüfung: `consistency-check` grün.
   Domänen-Rolle: Datei unter `agents/1-generic/<domain>/<role>.md`, Domäne vorher in
   `config/domains.yaml` deklarieren; der Rollen-Stem bleibt über alle Domänen global eindeutig
   (`discovery.duplicate-role-stem`, ERROR).
2. `config/role-defaults.yaml`-Eintrag: `routing.addressability: name_only` mit `name_only_reason`, `orchestrator_only: true`, kein `routing_patterns`; `target_roles` nur mit Consumer-Contract in `agent-meta-manager`. Prüfung: `crossrefs.*`, `handoff.*` grün; Test `test_name_only_roles_have_no_routing_patterns`.
3. Schema-Rollen-Enum in `config/project-config.schema.json` per `sync.py` regenerieren (`update_roles_enum`) und committen.
4. Gepinnte Tests: `_EXPECTED_TOTAL` und Verteilung (`_EXPECTED_DISTRIBUTION`: keyword/name_only/excluded) in `tests/test_role_addressability_coverage.py`, sortierte Liste in `test_name_only_roles_have_reason`; `_GOLDEN_ROLE_COUNT` (zählt das eingefrorene Golden-Verzeichnis) bleibt unverändert; `_EXPECTED_GROUPS` nur bei neuer Aktivierungsgruppe.
5. Standalone-Export regenerieren (`python3 scripts/sync.py --render-standalone`); `standalone/agents/<role>.md` und `standalone/README.md` committen. Prüfung: `tests/test_standalone_export_in_sync.py`.
6. Szenario NN: Zeile in `tests/scenarios/registry.md`, `configs/NN-<role>.project.yaml`, `asserts/NN-<role>.sh` mit `chmod +x` (`run.sh` prüft `-x`). Asserts: je Provider generiert, kein Write/Edit/Agent, OpenCode `edit: deny`, kein `model:` in der Quelle, Platzhalter aufgelöst, Contract-Marker vorhanden, keine Keyword-Regel in `routing.rules`.
7. `CHANGELOG.md`: Eintrag unter Unreleased. Prüfung: `crossrefs.changelog-missing-entry`.
8. Doku: `docs/guides/setup/instantiate-project.md` (Rollenliste), README-Rollentabelle (Englisch), `docs/api/cli-reference.md` für neue CLI-Flags der Rolle (`cli-reference` muss `docs.cli_reference` grün halten).
9. Optional Self-Hosting: Rolle in `.meta-config/project.yaml` unter `roles:` eintragen und neu synchronisieren (aktualisiert `generated-file-hashes.json`). Prüfung: `--check` grün.
10. Aktivierungsgruppe: standardmäßig keine; nur bei bewusster Entscheidung `_EXPECTED_GROUPS` und Schema anpassen.
11. Provider-agnostisch: keine `if provider == "Name"`-Zweige, nur Capability-Keys. Prüfung: `test_no_provider_literal_usage_in_lib`.
12. Version-Bumps berührter Templates (`agent-meta-manager`, `orchestrator` bei Delegationsänderung). Prüfung: `frontmatter.version-bump`.

### Praxis-Hinweise

Belegt bei `meta-doctor` (Tasks 0e.1–0e.2):

- **slimming-golden:** Der Orchestrator-Golden (Enum, `name_index`, Roster, Tabelle) und der Golden von `agent-meta-manager` ändern sich durch die neue Rolle; Rebaseline in `tests/fixtures/slimming-golden/` im selben PR, mit Begründung.
- **AC-01-Hash-Rebaseline:** `tests/fixtures/ac01-baseline/hashes.json` neu erzeugen; Begründung im Rebaseline-Log in `tests/test_ac01_render_identity.py` und im Commit-Body. Rollenspezifische Artefakte gehören zusätzlich in `AC01_EXCEPTIONS` (rollenspezifische Pattern, nie pauschal).
- **Rollen-Zähl-Tests:** `_EXPECTED_TOTAL` (und die `keyword`/`name_only`/`excluded`-Verteilung) in `tests/test_role_addressability_coverage.py` sowie weitere Tests mit fester Rollenzahl werden rot, sobald die Rolle in `role-defaults.yaml` steht.
- **Eval-Korpus:** Katalog neu erzeugen mit `python3 scripts/gen_role_routing_eval_catalog.py`; `catalog.generated.yaml` und `promptfooconfig.generated.yaml` committen (der Korpus-Hash ändert sich).
- **Budget-Re-Pin:** Neue Rolle plus geänderter Manager/Orchestrator vergrößern Harness-Roster, Orchestrator und `AGENTS.md`; `_IST_FULL` in `tests/test_context_budgets.py` nur re-pinnen, wenn ein Budget-Test rot wird, und die Ursache im Kommentar festhalten. Den einfügefertigen Block liefert `python3 scripts/measure_context_repin.py` (`--profile` Default `full`, verglichen mit `_IST_FULL`); für das opt-in-Profil `compact` wörtlich `python3 scripts/measure_context_repin.py --profile compact` (misst die Compact-Matrix, verglichen mit `_IST_COMPACT`). Nach Übernahme des Blocks ist der zweite Lauf leer mit Exit 0; eine Abweichung bleibt ein Prüfauftrag an den Menschen, kein Auto-Rebaseline.
- **Schema-Drift:** `sync.py --validate` kann `config/project-config.schema.json` nur umformatieren; reine Formatierungsdrift nicht committen.

Belegt bei `meta-optimizer` (Tasks 2e.1–2e.6):

- **Name-only bleibt ohne Keyword-Route:** Die Rolle steht in `target_agents`/`name_index` (addressability
  `name_only`), hat aber keine Regel in `routing.rules`; Szenario `78-meta-optimizer-role` prüft genau das
  über `get_routing_rules`.
- **Read-only heißt hier wörtlich:** exakt `Read`/`Glob`/`Grep`/`TodoWrite`, kein `Bash`/`Write`/`Edit`/`Agent`,
  Opencode `edit: deny`, kein `model:` im Quell-Template, alle Platzhalter aufgelöst (Ausnahme: das escapte
  Doku-Beispiel `{{%ALLEVAR%}}`). Kein Bash-Block im Template.
- **Contract-Marker sind Assertions, keine Prosa:** `STATUS`, `RESULT`, `ARTIFACTS: none`, `PROPOSALS`, `PROOF`
  und `config-patch-proposal-v1`; `Candidate.warnings` werden `wörtlich` übernommen, das Hinweis-Label lautet
  literal `nicht anwendbar — manuelle Nutzeränderung bzw. Framework-Issue`.
- **Ausführung bleibt beim Consumer:** `meta-optimizer` führt nichts aus; der einzige Anwendungspfad ist
  `agent-meta-manager` mit `--apply-config-patch … --dry-run` (Vorschau) und `--preview <preview.json>`
  (Anwendung). `--fill-defaults` kommt im Optimizer-Pfad nicht vor. Beide Flags inkl. Exit-Codes stehen in
  `docs/api/cli-reference.md`.
- **Golden-/Baseline-Folgen:** Mit der Rolle bewegen sich `agent-meta-manager`- und `orchestrator`-Golden sowie
  die AC-01-Baseline; der Provider-Render bleibt provider-agnostisch (keine Provider-Literale).

## Adding a New Placeholder

1. Add to `scripts/lib/config.py` → `build_variables()` or `_inject_dod()`
2. Document in `CLAUDE.md` variables table
3. Add to `howto/configs/project.yaml.example` (optional)

## Change Checklist (before commit)

| Changed | Check |
|---|---|
| `1-generic/<role>.md` | bump version; sync affected projects |
| `1-generic/<domain>/<role>.md` | same as `1-generic/<role>.md`, plus: domain declared in `config/domains.yaml`, stem unique across domains |
| `config/domains.yaml` | re-sync projects (allowlist entry only, no code change) |
| `2-platform/<platform>-<role>.md` | `version` and `based-on` current? |
| `agents/0-external/_skill-wrapper.md` | re-sync all enabled skills |
| `config/skills-registry.yaml` | re-sync projects |
| `config/role-defaults.yaml` (new role) | update CLAUDE.md + howto files |
| `config/project-config.schema.json` | test IDE autocomplete / jsonschema |
| `hint:` in agent template | sync projects (regenerates `AGENT_HINTS`) |
| `rules/` or `hooks/` | sync projects (overwrites generated copies) |
| New feature or new `project.yaml` option | add/extend a scenario in `tests/scenarios/` (`registry.md` + a `configs/<id>.project.yaml`), run `tests/scenarios/run.sh` |
