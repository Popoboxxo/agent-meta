# Project-owned Rules (#1349) Implementation Plan

> Status: umgesetzt (2026-12-12)
> Branch: `feat/spec-1113-1349`
> Rev.: 1 (2026-12-11) · gegen Spec Rev. 2 (`Status: APPROVED (2026-12-11)`)

**Goal:** Eine deklarative, provider-agnostische Projekt-Rule-Quelle über `project.yaml: rules:` (inline `text:` und dateibasiert `source:`/`path:`) umsetzen, die als Managed Artifact materialisiert und in alle Provider-Kanäle verteilt wird, mit harter Validierung, Schema, `gitignore.keep`-Schutz und Idempotenz.

**Architecture:** `rules.py` wird zur einzigen Quelle für Pfadkonstante, Deklarationsauflösung, Validierung und Materialisierung; `collect_rule_sources` erweitert die bestehende Quellenkette um die Schicht `3-project`; `gitignore.py` importiert die Pfadkonstante und injiziert den Keep-Pfad in-memory; das Schema beschreibt nur die Form, der semantische Validator erzwingt die harten Fehler. Kein Provider-Name im Rules-Layer; die Ausgabeform folgt `rules_read_channels`.

**Tech Stack:** Python 3.9+ (stdlib + PyYAML), Markdown/YAML/JSON, pytest, bestehende Szenario- und Gitignore-Suite.

**Spec:** `docs/specs/2026-12-11-project-rules-1349-spec.md` (`spec-id: SPEC-project-owned-rules-2026-12-11`)

**Beschlossene Defaults (Offene Fragen der Spec, 2026-12-11):**

- **OQ-1** (provider-spezifisches `skip`): Default **nein in v1**; bestehende Kanäle entscheiden über die Ausgabeform.
- **OQ-2** (YAML-Loader erkennt Doppelkeys): Default **a) kein Loader-Eingriff**; Fehlerfall 3 bleibt auf „Deklaration vs. vorhandene Datei" beschränkt, die Loader-Grenze wird dokumentiert, ein `construct_mapping` ist ein separates Follow-up.
- **OQ-3** (Admin-Server-Legacy `rules/3-project/`): Default **a) nur als deprecated dokumentieren**; keine Code-Änderung am Admin-Server.

## Global Constraints

- Keine neue Agenten-Rolle, kein neues Tool, keine Admin-UI für Projekt-Rules.
- Keine Änderung an `0-external`/`1-generic`/`2-platform`-Inhalten oder ihrer Override-Priorität.
- Kein Handedit am Managed Block; `.claude/rules/` wird nie als Quelle gelesen.
- Kein provider-spezifisches `skip` in v1 (OQ-1).
- Kein YAML-Loader-Eingriff (OQ-2); Doppelkey-Verhalten wird dokumentiert.
- Admin-Server-Legacy `rules/3-project/` wird nur dokumentiert (OQ-3).
- `PROJECT_RULES_DIR` existiert genau einmal in `rules.py`; `gitignore.py` importiert sie.
- Die Verteilung liest nie das Projekt-Rule-Verzeichnis per Glob; Quelle ist die aufgelöste Deklarationsliste oder der Managed Index; fremde Dateien werden nie verteilt.
- Kein Content-Override zwischen Framework- und Projekt-Rule: gleicher Name ist ein harter Fehler.
- `project_root` ist an `collect_rule_sources` required keyword-only ohne Default.
- Fremde Zieldateien in Provider-Rules-Verzeichnissen werden nie überschrieben: ERROR + Skip nur für diesen Provider, Exit 1 am Ende.
- `gitignore.keep`-Injektion ist in-memory; `.meta-config/project.yaml` wird nie mutiert.
- `MAX_PROJECT_RULE_BYTES = 32 * 1024` gilt für `source`/`path` und inline `text:` (UTF-8-Bytes).
- UTF-8-BOM wird gestrippt und geloggt; `filter_skill_tables` verwirft nie eine Projekt-Rule.
- Ohne Projekt-Rules bleiben Managed Block und Gitignore-Config byte-identisch.
- TDD pro Task: Test (fail) → Implementierung → Test (pass) → Commit.
- Nach jeder Code-Änderung: `python scripts/sync.py --dry-run` fehlerfrei; vor dem Task-Commit `python scripts/sync.py --validate`.
- pytest mit Basetemp außerhalb des Arbeitsbaums: `--basetemp=/var/tmp/agent-meta-pytest`.
- Neue Config-Option: Szenario 113 in `tests/scenarios/registry.md`, `configs/113-project-owned-rules.project.yaml` und `asserts/113-project-owned-rules.sh` (ausführbar); Szenario 74 wird um den Keep-Fall erweitert.
- Conventional Commits, Englisch, erste Zeile max. 72 Zeichen.
- Keine Worktree-Isolation (`rules/1-generic/no-worktree-isolation.md`).

## File Structure

**Modify:**

- `scripts/lib/rules.py` — `PROJECT_RULES_DIR`, `ProjectRule`, `resolve_project_rules`, `validate_project_rules`, `sync_project_rules`, `RuleSource`, `collect_rule_sources`-Projektlayer, Options-/Kanal-Routing, Fremdbesitz-Exit.
- `scripts/lib/gitignore.py` — Import der Pfadkonstante, `with_project_rules_keep`, `_drop_covered_keep_paths`.
- `scripts/lib/config.py` — Aufruf von `validate_project_rules` in der Config-Validierung.
- `scripts/lib/context.py` — `project_root` an drei `collect_rule_sources`-Call-Sites durchreichen.
- `scripts/lib/agent_sync.py` — `project_root` an zwei Call-Sites durchreichen.
- `scripts/lib/sync_pipeline.py` — `project_root` an `_skill_channel_universe` durchreichen; Materialisierung vor dem ersten Kanal-Write.
- `scripts/lib/consistency/shared_skills.py` — `project_root` an die Unreadable-Rule-Gate-Call-Site durchreichen.
- `scripts/lib/skill_channel.py` — `description`-Fallback in `resolve_skill_description`.
- `scripts/lib/rule_index.py` — gemeinsames Index-Muster für den Projekt-Rule-Managed-Index nutzen.
- `scratch/modify_context.py` — nicht-produktiver Aufruf auf die neue Signatur ziehen.
- `config/project-config.schema.json` — `rules`-Property, `$defs.projectRule`, `$defs.ruleOptionsLegacy`.
- `docs/guides/project.yaml.example` — kommentiertes `rules:`-Beispiel.
- `docs/guides/features/rules.md` — Abschnitt „Project-owned rules" und Abgrenzung der drei Orte.
- `docs/INDEX.md` — Spec-, Plan- und Doku-Einträge.
- `CHANGELOG.md` — Feature-Eintrag unter Unreleased.
- `VERSION` — Beta-Bump gemäß `conventions`-Skill.
- `AGENTS.md`, `CLAUDE.md` — versionstragende Managed Blocks nach dem Bump.
- `tests/test_rules_skill_channel.py` — Signatur-/Routing-Anpassung.
- `tests/test_embed_rules_channel.py` — Signatur-/Embedding-Anpassung.
- `tests/test_rule_index.py` — Index-Muster.
- `tests/test_gitignore_keep.py` — Keep-Injektor und Ancestor-Dedupe.
- `tests/scenarios/registry.md` — Szenario 113.
- `tests/scenarios/configs/74-gitignore-keep.project.yaml` — Projekt-Rule plus `.claude/3-project/NEW.md` für AC-15.
- `tests/scenarios/asserts/74-gitignore-keep.sh` — echtes `git check-ignore` für beide Pfade.

**Create:**

- `tests/test_project_rules_artifact.py` — Materialisierung, Managed Index, Hash-Konsistenz, Stale-Cleanup, Dry-Run/Check.
- `tests/test_project_rules_validation.py` — Namen, Kollisionen, Pfad-Escape, Symlink, Größe, Doppelquelle, Options-Only-Warnung.
- `tests/test_project_rules_channels.py` — Provider-Matrix, Options-Präzedenz, Description-Präzedenz, Skill-Channel-Überleben, Fremdbesitz.
- `tests/test_project_rules_schema.py` — gültige/ungültige Deklarationen, `additionalProperties`, Pfad-Muster, `null`, permissives `propertyNames`.
- `tests/scenarios/configs/113-project-owned-rules.project.yaml` — Inline- und Source-Rule mit Claude und Opencode.
- `tests/scenarios/asserts/113-project-owned-rules.sh` — Materialisierung, zwei Syncs ohne Diff, Kanal-Artefakte, Keep-Kette.

**Bewusst unverändert:**

- `scripts/admin-server.py` (OQ-3 Default a: Legacy nur deprecated).
- `scripts/lib/yaml_cache.py` (OQ-2 Default a: kein Loader-Eingriff).
- `.claude/rules/` als Claude-only native Ausgabe, nie Quelle.

---
pipeline_stages:
  implement: 1
---

### Task PRJ-01: Deklarationsmodell und Auflösung

**Files:** Modify `scripts/lib/rules.py`; Create `tests/test_project_rules_artifact.py`
**Interfaces:**
- Produces: `PROJECT_RULES_DIR = ".claude/3-project/rules"`; `@dataclass(frozen=True) class ProjectRule` mit `name: str`, `content: str`, `origin: str`, `options: dict`; `def resolve_project_rules(config: dict, project_root: Path) -> list[ProjectRule]`.
- Consumes: geladene `project.yaml`-Config als `dict`; `Path`.
**Depends on:** keine · **Parallel:** keine
- [x] Step 1: `test_resolve_inline_text` (Inhalt exakt, finales Newline garantiert) und `test_resolve_source_and_path_alias` (beide byte-identisch zur Quelle) schreiben.
- [x] Step 2: `test_resolve_sorted_by_name` (YAML-Reihenfolge `b, a` ergibt `a, b`) und `test_resolve_adds_final_newline` schreiben.
- [x] Step 3: `test_resolve_strips_bom_with_warning` mit `caplog` schreiben.
- [x] Step 4: `python3 -m pytest tests/test_project_rules_artifact.py -q --basetemp=/var/tmp/agent-meta-pytest` → fail.
- [x] Step 5: Konstante, Dataclass und `resolve_project_rules` implementieren; Deklaration ist ein Mapping mit mindestens einem von `text`/`source`/`path`; `source` und `path` sind Synonyme; Sortierung nach Namen.
- [x] Step 6: pytest → pass.
- [x] Step 7: Commit `feat: resolve project-owned rule declarations`.

### Task PRJ-02: `RuleSource` und Projekt-Schicht in `collect_rule_sources`

**Files:** Modify `scripts/lib/rules.py`; Modify `scripts/lib/context.py`; Modify `scripts/lib/agent_sync.py`; Modify `scripts/lib/sync_pipeline.py`; Modify `scripts/lib/consistency/shared_skills.py`; Modify `scratch/modify_context.py`; Modify `tests/test_rules_skill_channel.py`; Modify `tests/test_embed_rules_channel.py`; Create `tests/test_project_rules_channels.py`
**Interfaces:**
- Produces: `@dataclass(frozen=True) class RuleSource` mit `output_name: str`, `layer: str`, `path: Path | None`, `content: str | None` und `def read_text(self, encoding: str = "utf-8") -> str`; `def collect_rule_sources(agent_meta_root: Path, platforms: list[str], *, config: dict | None, project_root: Path) -> list[RuleSource]` mit required keyword-only `project_root`.
- Consumes: `resolve_project_rules` (PRJ-01); Call-Sites `rules.py:525`, `:667`, `:732`, `:814`, `context.py:2372`, `:2528`, `:2973`, `agent_sync.py:382`, `:443`, `sync_pipeline.py:1334`, `shared_skills.py:188`, `scratch/modify_context.py:53`.
**Depends on:** PRJ-01 · **Parallel:** keine
- [x] Step 1: `test_collect_rule_sources_requires_project_root` schreiben: Aufruf ohne `project_root` wirft `TypeError`.
- [x] Step 2: `test_project_layer_appended_after_platform` (Reihenfolge `0-external`, `1-generic`, `2-platform`, `3-project`) und `test_rule_source_read_text_prefers_content` schreiben.
- [x] Step 3: pytest → fail.
- [x] Step 4: `RuleSource` einführen, `collect_rule_sources` erweitern und `project_root=project_root` an allen gelisteten Call-Sites durchreichen.
- [x] Step 5: `python3 -m pytest tests/test_project_rules_channels.py tests/test_rules_skill_channel.py tests/test_embed_rules_channel.py -q --basetemp=/var/tmp/agent-meta-pytest` → pass; `python scripts/sync.py --dry-run` fehlerfrei.
- [x] Step 6: Commit `feat: include project-owned rules in the rule source collection`.

### Task PRJ-03: Semantischer Validator und Config-Verdrahtung

**Files:** Modify `scripts/lib/rules.py`; Modify `scripts/lib/config.py`; Create `tests/test_project_rules_validation.py`
**Interfaces:**
- Produces: `MAX_PROJECT_RULE_BYTES = 32 * 1024`; `def validate_project_rules(config: dict, project_root: Path, agent_meta_root: Path, *, active_set: set[str] | None = None, provider_config: dict | None = None) -> list[str]`; Aufruf in der Config-Validierung vor jedem Sync-Write.
- Consumes: `collect_rule_sources` (PRJ-02); `resolve_skills_targets` (`scripts/lib/shared_skills.py`); Provider-/Tool-Registries; `yaml_safe_load`-Grenze (`scripts/lib/yaml_cache.py:64-74`).
**Depends on:** PRJ-02 · **Parallel:** keine
- [x] Step 1: `test_name_rules_only_for_declarations` schreiben: `bad name`, `_x`, `speech-mode` und reservierter Präfix `mcp-`/`tool-` sind für Deklarationen harte Fehler; `mcp-x: {channel: skill}` bleibt grün.
- [x] Step 2: `test_collision_with_framework_and_registry_names` schreiben: Framework-Stem, aktive `mcp-<server>`-Rule, `tool-<name>`-Rule und externe Skill-ID kollidieren.
- [x] Step 3: `test_duplicate_source_vs_file` schreiben: Deklaration plus vorhandene fremde Datei gleichen Namens im Projekt-Rule-Verzeichnis ist ein Fehler.
- [x] Step 4: `test_path_escape_and_symlink` (`../x.md`, `/etc/x.md`, Symlink aus der Wurzel), `test_path_must_be_regular_utf8_markdown_file`, `test_size_limit_source_and_text` (jeweils über 32 KiB) und `test_self_reference_rejected` schreiben.
- [x] Step 5: `test_options_only_entry_warns` (Warnung mit Migrationshinweis, kein harter Fehler) und `test_active_mcp_override_does_not_warn` schreiben.
- [x] Step 6: pytest → fail.
- [x] Step 7: Validator implementieren; Meldungen nennen immer Rule-Name und Pfad; `active_set`/`provider_config` wie in der Spec auflösen; in `config.py` verdrahten.
- [x] Step 8: pytest → pass; `python scripts/sync.py --validate` → rc 0.
- [x] Step 9: Commit `feat: validate project-owned rule declarations`.

### Task PRJ-04: Materialisierung, Managed Index und Dry-Run/Check

**Files:** Modify `scripts/lib/rules.py`; Modify `scripts/lib/sync_pipeline.py`; Modify `scripts/lib/rule_index.py`; Modify `tests/test_project_rules_artifact.py`
**Interfaces:**
- Produces: `def sync_project_rules(project_root: Path, rules: list[ProjectRule], log, dry_run: bool) -> None`; Managed Index `.agent-meta-managed` im Projekt-Rule-Verzeichnis; SHA-256-Konsistenzprüfung; `record_pending`-Overlay im Dry-Run; Drift-Meldung in `--check`/`--validate`.
- Consumes: `ProjectRule` (PRJ-01); Index-Muster `rule_index.py:212-220`; `record_pending` (`io.dry_run_overlay`).
**Depends on:** PRJ-03 · **Parallel:** keine
- [x] Step 1: `test_materializes_rule_and_index` schreiben: Datei `<PROJECT_RULES_DIR>/<name>.md` und Index-Eintrag existieren.
- [x] Step 2: `test_second_sync_is_hash_identical` schreiben: verglichen werden Inhalt/SHA-256, nicht mtime.
- [x] Step 3: `test_stale_managed_file_removed` und `test_foreign_file_untouched_with_warning` schreiben.
- [x] Step 4: `test_dry_run_writes_nothing_but_records_pending` und `test_check_reports_declaration_without_file` schreiben.
- [x] Step 5: pytest → fail.
- [x] Step 6: `sync_project_rules` implementieren; im normalen Sync vor dem ersten Kanal-Write aufrufen.
- [x] Step 7: pytest → pass; `python scripts/sync.py --dry-run` fehlerfrei.
- [x] Step 8: Commit `feat: materialize project-owned rules as managed artifacts`.

### Task PRJ-05: Optionen, Description-Präzedenz und Kanal-Routing

**Files:** Modify `scripts/lib/rules.py`; Modify `scripts/lib/skill_channel.py`; Modify `tests/test_rules_skill_channel.py`; Modify `tests/test_project_rules_channels.py`
**Interfaces:**
- Produces: Options-Präzedenz `rules.<name>` > `rules-preset` > Default mit Voll-Ersetzung des Dicts; `resolve_skill_description` mit Präzedenz `skill-description` > `description` > erste Body-Zeile nach der H1; Projekt-Rules werden von `filter_skill_tables` nie verworfen; `embed: false`/`channel: skill` ohne Skill-Kanal betten ein statt zu verwerfen; `alwaysApply` wirkt wie heute.
- Consumes: `resolve_rules` (`scripts/lib/rules.py:94-121`), `rule_opts_lazy_channel` (`:429-439`), `resolve_skill_description` (`scripts/lib/skill_channel.py:73-82`), `first_body_line_after_h1`.
**Depends on:** PRJ-04 · **Parallel:** keine
- [x] Step 1: `test_options_override_replaces_whole_dict` schreiben: Preset `{channel: skill, alwaysApply: false}` plus Projekt `{channel: rule}` ergibt `{channel: rule}`.
- [x] Step 2: `test_description_precedence` schreiben: `skill-description` gewinnt vor `description`, `description` vor der ersten Body-Zeile.
- [x] Step 3: `test_skill_table_never_drops_project_rule` (Original eingebettet plus WARNUNG) und `test_no_skill_channel_embeds_project_rule` schreiben.
- [x] Step 4: `test_always_apply_for_continue` und `test_project_content_uses_placeholder_escape` (`{{%VAR%}}` bleibt literal) schreiben.
- [x] Step 5: pytest → fail.
- [x] Step 6: Präzedenz und Routing implementieren; `resolve_skill_description` um den `description`-Fall erweitern.
- [x] Step 7: pytest → pass.
- [x] Step 8: Commit `feat: route project rules through all rule channels`.

### Task PRJ-06: Skill-Channel-Universe enthält die Projekt-Schicht

**Files:** Modify `scripts/lib/sync_pipeline.py`; Modify `tests/test_project_rules_channels.py`
**Interfaces:**
- Produces: `_skill_channel_universe` enthält die Projekt-Schicht, sodass `cleanup_stale_skill_channel_rules`/`sweep_orphan_skill_channel_rules` eine Projekt-`SKILL.md` nicht als Waise löschen.
- Consumes: `collect_rule_sources`-Projektlayer (PRJ-02) an `sync_pipeline.py:1334`.
**Depends on:** PRJ-05 · **Parallel:** keine
- [x] Step 1: `test_project_skill_rule_survives_two_syncs_without_delete` schreiben: `channel: skill`, zwei Syncs, `SKILL.md` existiert danach, keine DELETE-Zeile für den Stem.
- [x] Step 2: pytest → pass statt fail: PRJ-02 hat `project_root` bereits an `_skill_channel_universe` durchgereicht; der Test ist die Regressionsabsicherung.
- [x] Step 3: Universe erweitern.
- [x] Step 4: pytest → pass.
- [x] Step 5: Commit `fix: keep project skill-channel rules out of stale cleanup`.

### Task PRJ-07: Fremdbesitz in Provider-Rules-Verzeichnissen

**Files:** Modify `scripts/lib/rules.py`; Modify `tests/test_project_rules_channels.py`
**Interfaces:**
- Produces: Nicht verwaltete Zieldatei gleichen Namens wird nie überschrieben; `sync_rules` meldet ERROR und überspringt sie nur für diesen Provider; Prozess endet nach allen Providern mit Exit 1; `--check` endet ebenfalls 1.
- Consumes: nativen Rules-Target-Loop in `sync_rules`.
**Depends on:** PRJ-06 · **Parallel:** keine
- [x] Step 1: `test_foreign_target_file_is_never_overwritten` schreiben.
- [x] Step 2: `test_other_provider_still_writes` und `test_exit_code_one_on_provider_error` schreiben.
- [x] Step 3: pytest → fail.
- [x] Step 4: Ownership-Prüfung und Exit-Code-Sammlung implementieren.
- [x] Step 5: pytest → pass.
- [x] Step 6: Commit `fix: never overwrite foreign files in provider rule directories`.

### Task PRJ-08: `gitignore.keep`-Injektion und Ancestor-Dedupe

**Files:** Modify `scripts/lib/gitignore.py`; Modify `tests/test_gitignore_keep.py`; Modify `tests/scenarios/configs/74-gitignore-keep.project.yaml`; Modify `tests/scenarios/asserts/74-gitignore-keep.sh`
**Interfaces:**
- Produces: `from .rules import PROJECT_RULES_DIR`; `PROJECT_RULES_KEEP_PATH = f"{PROJECT_RULES_DIR}/"`; `def with_project_rules_keep(gitignore_cfg: dict, has_project_rules: bool) -> dict`; `_drop_covered_keep_paths(paths: list[str]) -> list[str]`, aufgerufen in `_group_keep_paths_by_root`.
- Consumes: `with_agent_memory_keep` (`scripts/lib/gitignore.py:239-250`), `_keep_reinclude_entries` (`:166-205`), `_group_keep_paths_by_root` (`:208-220`).
**Depends on:** PRJ-02 · **Parallel:** keine
- [x] Step 1: `test_with_project_rules_keep_toggle` und `test_keep_injection_does_not_mutate_project_config` schreiben: ohne Projekt-Rule unverändert, mit Projekt-Rule enthält `keep` den Trailing-Slash-Pfad, idempotent; die Injektion ist in-memory, `.meta-config/project.yaml` bleibt unverändert.
- [x] Step 2: `test_ancestor_keep_dedupes_derived_path` schreiben: vorhandenes `.claude/3-project/` verdrängt den abgeleiteten `rules/`-Pfad.
- [x] Step 3: `test_claude_inactive_drops_keep_path_without_error` schreiben.
- [x] Step 4: Szenario 74 um eine Projekt-Rule und `.claude/3-project/NEW.md` erweitern; Assert prüft mit echtem `git check-ignore`, dass beide nicht ignoriert sind und keine `/.claude/3-project/*`-Zeile gekeep-te Geschwister ignoriert.
- [x] Step 5: pytest und `SCENARIO_PROFILE=dev tests/scenarios/run.sh 74` → fail.
- [x] Step 6: Injektor und Dedupe implementieren; in den Managed-Block-Pfad einhängen.
- [x] Step 7: pytest und Szenario 74 → pass.
- [x] Step 8: Commit `feat: keep project rule directory in gitignore`.

### Task PRJ-09: Szenario 113 (End-to-End)

**Files:** Modify `tests/scenarios/registry.md`; Create `tests/scenarios/configs/113-project-owned-rules.project.yaml`; Create `tests/scenarios/asserts/113-project-owned-rules.sh`
**Interfaces:**
- Produces: Szenario mit Claude und Opencode, je einer Inline- und einer Source-Rule; Assert prüft Materialisierung, Managed Index, Claude-native Datei, Opencode-Managed-Block, Keep-Kette, zweiten Sync ohne Diff und `--check` sauber.
- Consumes: PRJ-01 bis PRJ-08.
**Depends on:** PRJ-08 · **Parallel:** keine
- [x] Step 1: `configs/113-project-owned-rules.project.yaml` anlegen: `rules: {house-style: {text: ...}, api-conventions: {source: docs/team/api-conventions.md}}`, `ignore-provider-dirs: true`, Provider Claude und Opencode.
- [x] Step 2: `asserts/113-project-owned-rules.sh` schreiben und `chmod +x`; vergleicht Hashes aus zwei Sync-Läufen und sucht DELETE-Zeilen für die Rule-Stems.
- [x] Step 3: Katalogzeile in `tests/scenarios/registry.md` ergänzen.
- [x] Step 4: `SCENARIO_PROFILE=dev tests/scenarios/run.sh 113` → PASS.
- [x] Step 5: Commit `test: add project-owned rules scenario`.

### Task PRJ-10: Schema für `rules:`

**Files:** Modify `config/project-config.schema.json`; Modify `docs/guides/project.yaml.example`; Create `tests/test_project_rules_schema.py`
**Interfaces:**
- Produces: `rules`-Property mit Beschreibung, permissiven `propertyNames` (`^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$`) und `additionalProperties.oneOf` aus `null`, `$defs.ruleOptionsLegacy` und `$defs.projectRule`; `projectRule` mit `additionalProperties: false`, `text`/`source`/`path`/`description`/`channel`/`embed`/`alwaysApply` und `oneOf` über die drei Content-Keys; `ruleOptionsLegacy` mit `not.anyOf` auf denselben Keys.
- Consumes: bestehende `$defs`-Konventionen des Schema-Files.
**Depends on:** PRJ-09 · **Parallel:** keine
- [x] Step 1: `test_schema_accepts_inline_source_path_and_options` und `test_schema_rejects_unknown_project_rule_key` schreiben.
- [x] Step 2: `test_schema_rejects_text_and_source_together`, `test_schema_accepts_null_rule`, `test_schema_path_pattern_rejects_absolute_and_parent_segments` schreiben.
- [x] Step 3: `test_property_names_accepts_existing_stems` mit `mcp-playwright`, `speech-mode`, `threat-model-4-questions`, `tool-foo` und `a.b_c` schreiben.
- [x] Step 4: pytest → fail.
- [x] Step 5: Schema-Property und `$defs` ergänzen; `docs/guides/project.yaml.example` um die drei Deklarationsformen mit Optionen erweitern.
- [x] Step 6: pytest → pass; `python scripts/sync.py --dry-run` fehlerfrei.
- [x] Step 7: Commit `feat: validate project rules in the project config schema`.

### Task PRJ-11: Dokumentation, Changelog und Version

**Files:** Modify `docs/guides/features/rules.md`; Modify `docs/guides/project.yaml.example`; Modify `docs/INDEX.md`; Modify `CHANGELOG.md`; Modify `VERSION`; Modify `AGENTS.md`; Modify `CLAUDE.md`
**Interfaces:**
- Produces: Abschnitt „Project-owned rules" mit Pfad, Deklarationsformen, Kanälen, Validierung, `gitignore.keep` und Abgrenzung von `.claude/rules/` (Claude-only, unmanaged, nie Quelle), `.claude/3-project/rules/` (Managed Source) und `rules/3-project/` (Admin-Legacy, deprecated); Changelog-Eintrag; Versions-Bump.
- Consumes: finales Verhalten aus PRJ-01 bis PRJ-10.
**Depends on:** PRJ-10 · **Parallel:** keine
- [x] Step 1: `docs/guides/features/rules.md` um den Abschnitt ergänzen, inklusive Doppelkey-Grenze (OQ-2) und Admin-Legacy-Verweis (OQ-3).
- [x] Step 2: `CHANGELOG.md`-Eintrag unter Unreleased; `VERSION` per `conventions`-Skill bumpen; `AGENTS.md`/`CLAUDE.md` über `python scripts/sync.py` regenerieren.
- [x] Step 3: `docs/INDEX.md` um Plan- und Doku-Eintrag ergänzen.
- [x] Step 4: `python scripts/sync.py --validate` → rc 0.
- [x] Step 5: Commit `docs: document project-owned rules`.

### Task PRJ-12: Gesamt-Verifikation und Self-Review

**Files:** Modify `docs/plans/2026-12-11-project-rules-1349-plan.md`
**Interfaces:**
- Produces: aktualisierte Self-Review-Tabelle (jedes AC einem Task und Test zugeordnet) und Status-Zeile.
- Consumes: alle vorherigen Tasks.
**Depends on:** PRJ-11 · **Parallel:** keine
- [x] Step 1: `python3 -m pytest tests/test_project_rules_artifact.py tests/test_project_rules_validation.py tests/test_project_rules_channels.py tests/test_project_rules_schema.py tests/test_gitignore_keep.py -q --basetemp=/var/tmp/agent-meta-pytest` → pass.
- [x] Step 2: `python scripts/sync.py --dry-run` und `python scripts/sync.py --validate` → fehlerfrei.
- [x] Step 3: `SCENARIO_PROFILE=dev tests/scenarios/run.sh 74 113` → PASS.
- [x] Step 4: Self-Review-Tabelle gegen die Spec prüfen; jedes AC hat mindestens einen Task und einen exakt benannten Test.
- [x] Step 5: Nur bei Fixbedarf committen (`fix: correct project-rule implementation detail`); ohne Änderung bleibt der Lauf ohne Commit.

## Follow-ups und offene Punkte

- **AC-23 im eingebetteten Kanal (Follow-up, gefixt):** `context.py` filterte Lazy-Skill-Tabellen ohne Layer-Wissen; eine Projekt-Rule mit nicht auflösbarer Tabelle konnte im Managed Block still verworfen werden, obwohl `sync_rules()` sie behält. Fix: für `layer == "3-project"` bleibt der Original-Inhalt eingebettet und eine WARNUNG nennt die Rule (Test `test_project_rule_survives_embedded_skill_table_filter`).
- **PRJ-04 offener Punkt:** `--validate` prüft die semantische Gültigkeit der Deklarationen (IC-3, `validate_project_rules`); Materialisierungs-Drift (Deklaration ohne Managed-Datei oder mit abweichendem SHA-256) meldet `--check` über das Dry-Run-Overlay (`record_pending`). `--validate` materialisiert bewusst nicht und vergleicht das Artefakt nicht.
- **AC-20 Prozess-Exit (Follow-up, gefixt):** `sync_rules` gab die Zahl der Fremdbesitz-Fehler zurück, aber `sync_pipeline.py`/`cli_commands.py` verwarfen sie — ein normaler Sync blieb Exit 0, obwohl eine deklarierte Rule für einen Provider übersprungen wurde. Fix: `_sync_stage_per_provider` summiert die Rückgaben, `_SyncContext.provider_rule_errors` trägt sie, und der Common Tail beendet nach allen Providern mit Exit 1 (Test `test_process_exits_one_on_provider_error`). `--check` beendet weiterhin 1 über `log.errors`.

## Self-Review (Spec ↔ Task ↔ Test)

| AC | Task | Test |
|---|---|---|
| AC-1349-1 | PRJ-01, PRJ-02, PRJ-05 | `test_resolve_inline_text`, `test_project_layer_appended_after_platform` |
| AC-1349-2 | PRJ-01 | `test_resolve_source_and_path_alias` |
| AC-1349-3 | PRJ-10 | `test_schema_accepts_inline_source_path_and_options`, `test_schema_rejects_text_and_source_together`, `test_schema_accepts_null_rule` |
| AC-1349-4 | PRJ-03 | `test_name_rules_only_for_declarations`, `test_collision_with_framework_and_registry_names` |
| AC-1349-5 | PRJ-03 | `test_path_escape_and_symlink`, `test_size_limit_source_and_text` |
| AC-1349-6 | PRJ-04 | `test_second_sync_is_hash_identical` |
| AC-1349-7 | PRJ-05, PRJ-06 | `test_skill_table_never_drops_project_rule`, `test_no_skill_channel_embeds_project_rule`, `test_sync_rules_channel_skill_writes_skill_md_not_rules_dir` |
| AC-1349-8 | PRJ-05 | `test_options_override_replaces_whole_dict` |
| AC-1349-9 | PRJ-07 | `test_foreign_target_file_is_never_overwritten` |
| AC-1349-10 | PRJ-08 | `test_with_project_rules_keep_toggle`, `test_ancestor_keep_dedupes_derived_path`, `test_claude_inactive_drops_keep_path_without_error` |
| AC-1349-11 | PRJ-08 | `test_keep_injection_does_not_mutate_project_config` |
| AC-1349-12 | PRJ-11 | Abschnitt „Project-owned rules" und Index-Zeile |
| AC-1349-13 | PRJ-03, PRJ-11 | `test_duplicate_source_vs_file` und dokumentierte Loader-Grenze |
| AC-1349-14 | PRJ-04 | `test_dry_run_writes_nothing_but_records_pending`, `test_check_reports_declaration_without_file` |
| AC-1349-15 | PRJ-08 | Szenario 74 mit echtem `git check-ignore` |
| AC-1349-16 | PRJ-06 | `test_project_skill_rule_survives_two_syncs_without_delete` |
| AC-1349-17 | PRJ-03 | `test_options_only_entry_warns`, `test_active_mcp_override_does_not_warn` |
| AC-1349-18 | PRJ-03 | `test_name_rules_only_for_declarations` |
| AC-1349-19 | PRJ-05 | `test_description_precedence` |
| AC-1349-20 | PRJ-07 | `test_exit_code_one_on_provider_error` |
| AC-1349-21 | PRJ-04 | `test_foreign_file_untouched_with_warning` |
| AC-1349-22 | PRJ-08 | `test_claude_inactive_drops_keep_path_without_error` |
| AC-1349-23 | PRJ-01, PRJ-05, Follow-up | `test_resolve_strips_bom_with_warning`, `test_skill_table_never_drops_project_rule`, `test_project_rule_survives_embedded_skill_table_filter` |

**Self-Review-Ergebnis:** Jedes AC hat mindestens einen Task und einen exakt benannten Test. Jeder Task nennt Dateien, Symbole und Commit-Message. Die Ownership-Ketten sind disjunkt gehalten: `rules.py` PRJ-01 → PRJ-02 → PRJ-03 → PRJ-04 → PRJ-05 → PRJ-06 → PRJ-07, `sync_pipeline.py` PRJ-02 → PRJ-06, `gitignore.py` nur PRJ-08, Schema nur PRJ-10, Doku nur PRJ-11. Die OQ-Defaults (kein Provider-Skip, kein Loader-Eingriff, Admin-Legacy nur deprecated) sind als Constraints und in PRJ-03/PRJ-11 verankert.
