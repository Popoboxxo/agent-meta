# Scenario-Katalog

> Persistenter Katalog realistischer Consumer-Projekt-Configs, um `sync.py`
> gegen unterschiedliche Projekt-Aufbauten laufen zu lassen — jedes Szenario
> ist eine eigenständige `.meta-config/project.yaml`. Läuft via
> `tests/scenarios/run.sh` (dry-run + echter Sync + `--validate` pro
> Szenario, in einem frischen Temp-Verzeichnis, nie gegen dieses Repo selbst).
>
> **Konvention:** Jedes neue Feature/jede neue Config-Option bekommt ein
> eigenes Szenario hier (siehe `.claude/skills/conventions/SKILL.md` →
> Change Checklist). `agent-meta-manager` kennt diesen Katalog und verweist
> bei Framework-Änderungen darauf.

## Framework-Szenario-Konvention

Jedes neue Framework-Feature oder jede neue `project.yaml`-Option erhält **zeitgleich** mit der Implementierung mindestens ein neues Testszenario:

1. **Nicht nachträglich**: Szenario und Feature sind Teil **desselben PRs/Commits** — nicht als separater Nachzug.
2. **Konkrete Assertions**: Das Szenario prüft den tatsächlichen Effekt, nicht nur Datei-Existenz:
   - Neue `project.yaml`-Option → `tests/scenarios/asserts/<szenario-name>.sh` validiert die generierte Agent/Config/Regel
   - Neue Agent-Rolle → Szenario prüft erwartete Tools und Settings im generierten Agent
3. **Katalog aktualisieren**: Entry in der Tabelle unten (ID, Beschreibung) + korrespondierendes `configs/<id>.project.yaml`
4. **Lokale Validierung vor Commit**: `tests/scenarios/run.sh` ausführen — `PASS` für alle Szenarien ist Teil der DoD

Diese Konvention stellt sicher, dass Framework-Änderungen durch konkrete, ausführbare Tests validiert werden und nicht nachträglich vergessen.

## Ausführen

```bash
tests/scenarios/run.sh              # alle Szenarien, volles Profil (release)
SCENARIO_PROFILE=dev tests/scenarios/run.sh 105   # schnelles Iterations-Profil
tests/scenarios/run.sh 12 17        # nur Szenarien, deren ID mit "12" oder "17" beginnt
```

`release` (Default) = dry-run + echter Sync + volles `--validate` + Assert —
der einzige Modus für Release-Entscheidungen (auch im `scenario-suite`-Gate).
`dev` = echter Sync + `--validate-config-only` pro Szenario, der identische
Source-Scan läuft einmal pro Aufruf, der Dry-Run entfällt (optional
`SCENARIO_KEEP_DRY_RUN=1`). Katalog, Asserts und PASS/FAIL-Semantik sind in
beiden Profilen identisch; PR-CI nutzt `dev`, Tag-Pushes und Nightly `release`.

`PASS`/`FAIL` pro Szenario; bei `FAIL` bleibt das Temp-Verzeichnis erhalten
(Pfad wird ausgegeben) zur Fehleranalyse.

Szenarien mit optionalem Content-Assertions-Script
(`tests/scenarios/asserts/<szenario-name>.sh`, ausführbar) führen nach dem
`--validate`-Schritt echte Prüfungen gegen den Sync-Output aus (cwd =
Temp-Dir, `REPO_ROOT` als Env-Var und `$1`). Ein nicht bestandener Assert
ergibt `FAIL` und zeigt die Assertion-Ausgabe; Szenarien ohne Assert-File
verhalten sich exakt wie bisher.

## Katalog

| ID | Provider | Orchestrator-Mode | Feature unter Test |
|----|----------|--------------------|---------------------|
| `01-minimal-claude` | Claude | strict (default) | Minimaler Single-Provider-Smoke-Test |
| `02-multi-provider` | Claude, Gemini, Opencode, Continue | strict (default) | Provider-Isolation, Multi-Provider-Generierung |
| `03-plugin-catalog` | Claude | strict (default) | Plugin-Catalog-Aktivierung (MCP + CLI-Tools) |
| `04-platform-bundle` | Claude | strict (default) | 2-platform-Layer-Override (Sharkord) |
| `05-knowledge-engine` | Claude | strict (default) | Knowledge-Engine-Bundle-Scaffolding |
| `06-se-cascade` | Claude | strict (default) | Systems-Engineering-Kaskade |
| `07-new-providers` | Codex, ZCode, KimiCode | strict (default) | Neuere Provider, Lazy-Channel-Erhalt; Command-Surface-Capability (#807): ZCode emittiert `.zcode/commands/`, Codex/KimiCode nicht |
| `08-release-automation` | Claude | strict (default) | Release-Gates + Auto-GitHub-Release-Hook |
| `09-legacy-config` | Claude | strict (default) | Legacy `mcp-servers`/`external-tools`-Fallback |
| `10-model-tiers` | Claude, Gemini | strict (default) | Model-Override-Präzedenz + `model-inherit-main-chat` |
| `11-readme-standard` | Claude | strict (default) | README-Struktur-Standard (#682 §3): `readme.badges/warnings/sections` inkl. opt-in-Typ `agent-meta` |
| `12-gitignore-hardening` | Claude, Gemini, Opencode | strict (default) | `.gitignore`-Context-File-Schutz unter `settings: true` (#682 §4) |
| `13-status-table` | Claude, Gemini, Opencode | strict (default) | `STATUS_TABLE_BLOCK`-Rendering über alle Provider-Formate (#678/#682 §5) |
| `14-progress-checkpointing` | Claude | strict (default), `checkpointing: true` | Progress-File-Dokumentation + `.gitignore`-Eintrag (#682 §6) |
| `15-orchestrator-strict` | Claude | **strict** (explizit) | Dedizierter Orchestrator-Subagent, Pflicht |
| `16-orchestrator-advisory` | Claude | **advisory** | Dedizierter Orchestrator-Subagent, empfohlen |
| `17-orchestrator-main-chat` | Claude | **main-chat** | Kein Orchestrator-Subagent — Main Chat routet selbst (agent-metas eigener Modus) |
| `18-auto-commit` | Claude, Gemini, Opencode | strict (default) | Auto-commit tiers: role eligibility, direct/delegate/notify AUTO_COMMIT_BLOCK rendering (incl. root-cause Opencode), allowlist generation (#694/#767) |
| `19-auto-commit-suggest` | Claude, Gemini | strict (default) | Auto-commit suggest tier: propose-not-pause prose, eligibility excludes git/explorer (#694) |
| `20-auto-commit-custom` | Claude | strict (default) | Auto-commit custom tier: `custom_script` contract + sentinel prefix, no trigger prose (#694) |
| `21-auto-commit-off-ignores-config` | Claude, Gemini, Opencode | strict (default) | Auto-commit off tier: stray config values ignored, zero block rendering, byte-identical output vs. unconfigured sync (#694) |
| `22-platform-defaults-hacs-passthrough` | Claude | strict (default) | Platform-preset cascade: hacs defaults flow through unmodified (dod-preset/PLATFORM/TEST_COMMANDS) |
| `23-platform-defaults-sharkord-explicit-override` | Claude | strict (default) | Platform-preset cascade: explicit project `variables.TEST_COMMANDS` fully replaces the platform default |
| `24-platform-defaults-homeassistant-additive` | Claude | strict (default) | Platform-preset cascade: project `variables.TEST_COMMANDS+` appends onto the platform default with `&&` |
| `25-platform-defaults-order-hacs-sharkord` | Claude | strict (default) | Platform-preset cascade: `platforms: [hacs, sharkord]` — last platform (sharkord) wins for a plain scalar |
| `26-platform-defaults-order-sharkord-hacs` | Claude | strict (default) | Platform-preset cascade: swapped order flips the winner (order-sensitivity proof) |
| `27-platform-defaults-additive-three-platforms` | Claude | strict (default) | Platform-preset cascade: 3 platforms, additive field set by only 2 — concatenation excludes the third |
| `28-platform-defaults-no-platforms-regression` | Claude | strict (default) | Platform-preset cascade: no `platforms:` key at all — old framework-default behavior unchanged (regression) |
| `29-platform-defaults-dod-preset-explicit-override` | Claude | strict (default) | Platform-preset cascade: explicit project `dod-preset` wins over the platform default |
| `30-platform-defaults-dod-preset-platform-fallback` | Claude | strict (default) | Platform-preset cascade: platform `dod-preset` wins over the old implicit `"full"` |
| `31-platform-defaults-unknown-platform` | Claude | strict (default) | Platform-preset cascade: unknown platform without a `defaults.yaml` — empty cascade, no crash |
| `32-roles-restriction` | Claude | strict (default) | `roles:`-Whitelist generiert NUR die gelisteten Rollen (developer+tester); nicht-gelistete Standardrolle (code-reviewer/orchestrator) fehlt |
| `33-memory-overrides` | Claude | strict (default) | `memory.default_scope` global + `memory-overrides.<role>` — überschriebene Rolle zeigt Override, andere fallen auf globalen Default zurück |
| `34-mcp-role-overrides` | Claude | strict (default) | `mcp-role-overrides.<role>` bindet Tools eines aktiven MCP-Servers (playwright) an eine Rolle, andere Rolle bleibt ohne |
| `35-permission-mode-overrides` | Claude | strict (default) | `permission-mode-overrides.<role>` injiziert `permissionMode`; Rolle ohne Override/Default bekommt kein Feld |
| `36-temperature-overrides` | Claude, Opencode | strict (default) | `temperature-overrides.<role>` rendert in Opencode-Frontmatter (Claude-Markdown hat kein temperature-Feld) für eine Rolle |
| `37-provider-isolation-disabled` | Claude, Gemini | strict (default) | `provider-isolation: disabled` unterdrückt die Cross-Provider-Deny-Einträge (`.gemini/**`) in `.claude/settings.json` |
| `38-dod-custom-overrides` | Claude | strict (default) | `dod:`-Dict überschreibt einzelne Kriterien über dem Preset (rapid-prototyping + req-traceability/security-audit an), untouched bleibt Preset-Wert |
| `39-conventions-custom-overrides` | Claude | strict (default) | `conventions:`-Dict überschreibt Einzelfeld (`issues.title_format`) über dem conventions-preset in `git.md` |
| `40-hooks-opt-in-toggle` | Claude | strict (default) | `hooks:`-Registrierung: default-on Hook deaktiviert (orchestrator-guard nicht in settings.json), opt-in Hook aktiviert (dod-push-check), Skript stets synchronisiert; Event-Capabilities (#1529/#1530) default off (sync-on-config-change nur auf PostToolUse, kein PostToolUseFailure/FileChanged; subagent-lifecycle ohne SessionStart/SubagentStart/SubagentStop) |
| `41-quality-pipelines-custom` | Claude | strict (default) | `quality-pipelines.custom-pipelines` fügt Custom-Pipeline hinzu, gerendert in `orchestrator.md` PIPELINE_DETAIL_BLOCKS |
| `42-external-skills-gitignore` | Claude | strict (default) | Approved+enabled External-Skill mit `gitignore: true` fügt Skill-Dir zum managed `.gitignore`-Block hinzu (offline, config-only) |
| `43-tier-overrides` | Claude | strict (default) | `tier-overrides.<role>` hebt tester von 'fast' auf 'powerful' (claude-opus); developer behält Default — Ersatz für nicht-testbares `backup:` (siehe Auslassungen) |
| `44-speech-mode-childish` | Claude | strict (default) | Nicht-Default `speech-mode: childish` kopiert `speech/childish.md` nach `.claude/rules/speech-mode.md` (Default 'full' erzeugt keine Regel) |
| `45-debug-mode` | Claude | strict (default) | `debug-mode: true` injiziert den Debug-Block-Marker (`<!-- agent-meta:debug-mode -->`) in jeden generierten Agenten |
| `46-progress-tierb-append-rotation` | Opencode | strict (default), `checkpointing: true` | Tier-B (hook-less provider) progress file appends per checkpoint + rotates on new session (live-progress-channel design, 2026-09-10) |
| `47-progress-pipeline-stage-field` | Opencode | strict (default), `checkpointing: true` | `Pipeline/Stage`-Spalte unterscheidet gleichzeitige `se-cascade`/`concept-driven-dev`-Einträge in der Tier-B-Datei (live-progress-channel design) |
| `48-progress-provider-neutral-path` | Opencode | strict (default), `checkpointing: true` | Root-Cause-Fix: `.meta-viz/progress/current.md` statt hartcodiertem `.claude/progress/` für einen Nicht-Claude-Provider (live-progress-channel design) |
| `49-hacs-entity-naming` | Claude | strict (default) | HACS entity-naming + Migration (#1106): `_attr_has_entity_name`+`_attr_translation_key`, English-master `strings.json`, reviewer Gate 11 + F4 (`await er.async_migrate_entries`) + F6 (dirty-registry), Migrations-Rezept per `ast` geparst (`async_migrate_entries` ist direkter Operand eines `Await`, genau ein `async_update_entry`), dirty-registry/error-path-Tokens (`custom_entity_id`, `_ANCHOR_MIN_SUPPORT`, `async_create_issue`, `MIGRATION_ERROR`, `statistics_meta`), release-Gates (Migrations-Block, README-Callout, Recovery-Pfad), deploytes HACS-Release-Gate `release-migration-test-gate` und Tester-Pflichtmatrix (Downgrade-Fenster) |
| `50-spec-plan-workflow` | Claude | strict (default) | Nativer Spec/Plan-Workflow: Scaffolding, Rule-Gate/Skill-Channel, Approval-Stage, file-index-Fallback, `--validate-spec-plan`-No-op (F2–F12) |
| `51-spec-plan-disabled` | Claude | strict (default) | `spec-plan-workflow.enabled:false` schlägt das `concept-driven`-Preset: No-op für gated Rules, Scaffold, file-index-Fallback und Conditional-/Approval-Flags; allgemeine read-only Rollen-Capabilities (z.B. explorer-Spike-Modus) bleiben bestehen |
| `52-spec-plan-enabled` | Claude | strict (default) | `enabled:true` + KE aktiv: alle 4 gated Rules, `docs/specs|plans|spikes` gescaffoldet, `spec-plan-enabled`-Gate/Approval-Stage an, KE-Index autoritativ (kein file-index) |
| `53-spec-plan-traceability` | Claude | strict (default) | `spec-driven` (spec-plan-traceability:true) → `--validate-spec-plan` ist für ein gültiges Spec/Plan-Paar clean (rc 0) und meldet für ein ungültiges Paar ERRORs (`required_sections`/`no_placeholder`/`traceability`, rc 1) |
| `54-spec-plan-external-override` | Claude | strict (default) | `external-system-override.enabled:true` + KE aktiv: alle KE-Schreibpfade übersprungen (kein `knowledge/`), `docs/INDEX.md`-Fallback geschrieben |
| `55-spec-plan-ke-off-fallback` | Claude | strict (default) | KE deaktiviert (`enabled:false`, kein Override): `index.mode:knowledge-engine` degradiert zum file-index-Fallback, kein `knowledge/`-Bundle |
| `56-spec-plan-preset-coupling` | Claude | strict (default) | Absenz-Semantik: ohne expliziten Block aktiviert `dod-preset:concept-driven` (spec-plan-required) den Workflow, `rapid-prototyping` bleibt No-op |
| `57-spec-plan-provider-agnostic` | Claude, Gemini, Opencode | strict (default) | Gated Rules je Provider (Claude/Opencode/Gemini Skill-Channel; IC-15 Nr. 8: Gemini's unread Rules-Channel ist retired), identischer Body ohne Provider-Literale in Output und Rule-Quelle |
| `58-spec-plan-spike` | Claude | strict (default) | Spike-Route in der gated Master-Rule; read-only `explorer`-Spike-Modus (allgemeine Rollen-Capability, nicht am Master-Switch gegated — prüft nur den enabled-Pfad) mit SPIKE-CODE-Marker/Spike-Doc-Pfad, Plan-/Spec-Templates sichtbar |
| `59-progress-ledger` | Claude | strict (default) | Progress-/Ledger-Verdrahtung (SPEC-PROGRESS-LEDGER-2026-09-13, AC-28): `execute_plan`-Checkpoint + Ledger-Close-out, `--update-plan-ledger`-Writer, `spec_plan_ledger_drift`-WARNING für einen synthetischen Mismatch und `--rehydrate`-`next_task_ref`; #1337: `approval.mode: delegated` rendert die Delegationstexte, `spec_plan_approval_provenance` warnt genau einmal, der Writer schreibt/idempotiert die Provenienz-Zeile und verweigert mehrzeilige bzw. user-only-APPROVED-Status |
| `60-progress-paths-config` | Claude | strict (default) | Konfigurierbare Progress-/Checkpoint-Pfade (SPEC-PROGRESS-PATHS-CONFIG-2026-09-13, AC-13): `progress.dir`/`progress.checkpoint-dir`-Override im `progress`-Block, Default-`.meta-viz`-Layout ohne Block, `CheckpointStore.from_config`-Wiring |
| `61-hook-deploy-lf-newlines` | Claude, Gemini | strict (default) | Deployed Hooks sind LF-only (#754): `write_atomic` schreibt Text mit `newline="\n"`, `is_unchanged` erkennt CRLF-Drift; Assert scannt `.claude/hooks/**/*.sh` + `.agents/hooks/**/*.sh` (inkl. `antigravity-json-adapter`) auf CR |
| `62-stale-role-cleanup` | Claude | strict (default) | Stale-Role-Cleanup (SPEC-STALE-ROLE-CLEANUP-2026-09-13, AC-10/AC-15/AC-19): `--cleanup-preview` klassifiziert ein index-getracktes `stale-role.md` als stale und ein marker-loses `foreign-notes.md` als foreign (`legacy_unmarked`) ohne jede Mutation; der Apply-Sync entfernt das stale File backup-first (`*.sync-backup-*` mit Pre-Delete-Inhalt), das foreign File überlebt byte-identisch |
| `63-context-file-modes` | Claude, Gemini, Opencode | strict (default) | Context-File-Topologie (SPEC-CONTEXT-FILE-MODES-2026-09-13, AC-21): Default `unified` ist byte-stabil (kein Adapter-Index, kein `@AGENTS.md`, kein `GATE_NEUTRAL`; explizites `topology: unified` rendert byte-identisch); `per-provider`-Opt-in rendert den kanonischen Kern `AGENTS.md` mit neutralem Gate-State + Claude-Adapter `CLAUDE.md` (`@AGENTS.md`), Nicht-Adapter bleiben Direkt-Leser des Kerns; Rollback auf `unified` räumt den index-getrackten Adapter backup-first ab und konvergiert (`--check` rc 0) |
| `64-codex-toml-validity` | Codex | strict (default) | all `.codex/agents/*.toml` parse + singleton in developer_instructions (AC-1) |
| `65-kimicode-model-namespace` | KimiCode | strict (default) | all emitted model IDs are `kimi-code/*` exactly once (AC-2) |
| `66-mammouth-tools-map` | Mammouth | strict (default) | `tools:` frontmatter is an object, never a list (AC-6) |
| `67-copilot-artifact-paths` | Copilot | strict (default) | corrected artifact paths `.github/agents/*.agent.md` (AC-8) |
| `68-antigravity-discovery-paths` | Gemini | strict (default) | `agent-discovery` gates the `.agents/*` surface + remote `url`/no-`type` MCP entry contract (AC-9, #1578) |
| `69-opencode-v2-surface` | Opencode | strict (default) | unset default + v2 `surface-version` → nested `mcp.servers`, `default_agent`, `experimental.subagent_depth` (IC-15 Nr. 16 amended, SPEC-OPENCODE-V2-SUPPORT, #1727); explicit v1: flat `mcp` + entry point (`default_agent`, `mode: primary`) (#1006) (AC-5/AC-21, AC-15 b.1) |
| `70-bootstrap-marker-convergence` | Gemini, ZCode | strict (default) | scoped bootstrap sub-markers + legacy discard + user notes (AC-10/AC-16) |
| `71-check-idempotency-all-providers` | all 9 | strict (default) | all-provider tree byte-identical across syncs + `--check` rc 0 (AC-4/AC-19) |
| `72-continue-config-validity` | Continue | strict (default) | valid `.continue/config.yaml` (roles enum, no dead agents block, name/version) (AC-7) |
| `73-continue-prompts-one-sync` | Continue | strict (default) | `generate-prompts: true` converges after ONE sync: `--check` rc 0 before any second sync (issue #802) |
| `74-gitignore-keep` | Claude, Gemini | strict (default) | `ignore-provider-dirs: true` + `keep` re-includes project-owned paths — verified with REAL `git check-ignore` (ordering bug #746) |
| `75-web-platform-preset` | Claude | strict (default) | `web`-Platform-Preset (#679): `web-{seo,accessibility,privacy}.md` rendern als plain `seo/accessibility/privacy.md`, Prefix gestrippt, keine Platzhalter |
| `76-template-auditor-role` | Claude, Opencode | main-chat (default) | read-only `template-auditor` generated per provider: no `Write`/`Edit`/`Agent` tools, `edit: deny` in Opencode permission, no `model:` in source template, placeholders resolved, excluded from `route_intent` enum (name_only), output contract present |
| `77-meta-doctor-role` | Claude, Opencode | main-chat (default) | `meta-doctor` generated per provider (IC-23/IC-28): no `Write`/`Edit` tools, `edit: deny` in Opencode permission, no `model:` in source template, placeholders resolved, no keyword rule in routing rules (name_only, still in `target_agents`/`name_index`), `doctor-findings-v1` output contract present, no `.tmp` literal, no "strictly read-only" wording, exact bash allowlist lines |
| `78-meta-optimizer-role` | Claude, Opencode | main-chat (default) | `meta-optimizer` generated per provider (IC-28/AC-59): exact read-only tool set `Read`/`Glob`/`Grep`/`TodoWrite` (no `Bash`/`Write`/`Edit`/`Agent`), `edit: deny` in Opencode permission, no `model:` in source template, placeholders resolved (except escaped `{{ALLEVAR}}`), no keyword rule in routing rules (name_only, still in `target_agents`/`name_index`), `config-patch-proposal-v1` contract markers `STATUS`/`RESULT`/`PROPOSALS`/`PROOF` with the literal `ARTIFACTS: none` (no artifact of its own), mandatory warnings taken verbatim (`wörtlich`, AC-79) plus the anti-softening rule, the literal hint label `nicht anwendbar — manuelle Nutzeränderung bzw. Framework-Issue` for non-applicable candidates (AC-91), and the no-execution-channel check (no Bash wording, no command lines, no write/edit tool instruction) |
| `79-opencode-v2-full-surface` | Opencode | strict | full v2 option surface through the project channel (SPEC-OPENCODE-V2-SUPPORT, AC-T1, Amendment B1): `experimental.subagent_depth` (>= 2) + `experimental.todo`, no top-level `subagent_depth`; `mcp.servers` entries without `enabled`; the two managed deny triples close the `permissions` list; native agent frontmatter (`permissions:` list, `model: …#high` from `model-variants.developer`); `cli.json` with exactly the documented `plugins` key (no `theme`/`autoupdate`, no `small-model`); runtime-gate plugin artifact; `--check` rc 0 — negative probe: the same fixture as `surface-version: v1` fails the assert |
| `88-release-checklist-off` | Claude | strict (default) | `release-checklist.mode: "off"` renders no checklist block (SPEC-RELEASE-CHECKLIST-2026-10-31, AC-REL-1): `release.md` carries neither `CHECKLIST_MODE` nor `RELEASE_CHECKLIST`, and a second sync with the same config minus the block renders the default mode `advisory` |
| `89-release-checklist-advisory` | Claude | strict (default) | `mode: "advisory"` renders the checklist contract — `CHECKLIST_MODE`, `APPROVAL_REQUEST`, `APPROVED:`, `n/a (nicht ausgeführt)` — plus the agent, script (`python3 scripts/sync.py --validate`) and step (`applies-when`) items, with no `{{` residue (AC-REL-6/9/11/21-23) |
| `90-release-checklist-strict` | Claude | strict (default) | `mode: "strict"` renders the `Prompt-/Konventions-Boundary` wording, maps `required_failed` to `STATUS: failed` and lists the project item (AC-REL-7/8/24/25) |
| `91-test-env-local` | Claude | strict (default) | A `local` only `test-environments` target renders the `## Test environments` table into all six gated roles, but never the remote approval protocol (SPEC-TEST-ENVIRONMENTS-2026-10-31, AC-ENV-16/7) |
| `92-test-env-remote-ask` | Claude | strict (default) | A remote HA dev target with `remote-access: ask` renders the `APPROVAL_REQUEST`/`APPROVED` protocol and the `${HA_DEV_TOKEN}` name reference into all six roles; `env.sh` carries `[SECRET]`, `settings.json` gains no ssh/curl permission pattern (AC-ENV-6/8/11/16) |
| `93-test-env-unset` | Claude | strict (default) | An unconfigured `test-environments` block stays byte-clean: no block, no `TEST_ENVIRONMENT`/`{{TEST_ENV` residue, zero `APPROVAL_REQUEST` in the six gated roles (AC-ENV-1/16) |
| `106-auto-commit-authority-grant` | Claude, Opencode | strict (default) | `auto_commit.authority_overrides` (Issue #1181): Grant (mit Pflicht-Ack) eskaliert `documenter` → `direct` (Allowlist v2 + `Bash`-Render, Grant-Zeile), hook-loser Provider warnt statt zu rendern, deaktivierter Guard rendert nichts, Nicht-Grant-Rollen bleiben byte-identisch, Schrumpf-Warnung mit disjunktem Grund |
| `99-artifact-locations-matrix` | Claude | strict (default) | Artifact-Locations-Matrix (Issue #1186, T21): default 23-class matrix scaffolds 11 `files`-Verzeichnisse + `docs/conclusions/.gitkeep`, Stage 14c schreibt `.meta-config/artifact-locations.resolved.json` (Schema `"1"`, Attribute `project`/`preset:default`/`schema-default`, Legacy/Unmanaged-Listen, Baseline), und die generierte Klassen-Tabelle spiegelt die aufgelösten Pfade — IDs 95–98 bleiben für #1187 reserviert |
| `100-strict-subagent-opencode-v2` | Opencode (v2) | strict × `topology: subagent` (POS-2, neuer Default) | POS-2 auf der v2-Projekt-Channel-Fläche (SPEC-orchestrator-mode-topology-2026-11-09 §3.8.3/§12.3, D-OQ1, AC-29/AC-35): `opencode.json` trägt **keinen** `default_agent` und **keine** Gate-Tripel in `permissions[]` (MCP-Deny-Einträge bleiben erlaubt), das emittierte Agent-Frontmatter ist `mode: subagent`, und genau **eine** Sync-Log-Warnung nennt beide §6.4-Teilstrings (`opencode-v2 gate (permissions deny) NOT written for provider` **und** `effective orchestrator topology is 'subagent'`); kein `orchestrator-topology.gate-inactive`-Finding (v2 = Tier `plugin`). Enthält den Prefix-Guard, dass `run.sh --list 10` die vier Szenarien wählt und `blocked-103-…` nicht |
| `101-strict-primary-opencode-v2` | Opencode (v2) | strict × `topology: primary` (POS-3) | POS-3-Regression (AC-29): `default_agent == "orchestrator"`, Agent-Frontmatter `mode: primary`, genau zwei Gate-`permissions`-Tripel (`{edit,**,deny}`, `{shell,**,deny}`) plus die vier aktiven Playwright-MCP-Deny-Tripel und keine v1-`permission`-Map, keine Gate-Suspendierungs-Warnung, `--validate` rc 0 |
| `102-main-chat-derived-primary` | Opencode | `mode: main-chat`, `topology` ungesetzt (POS-1) | POS-1 + D-Q1 (AC-29/AC-34): `providers.Opencode.primary-role` leitet `primary` ab, obwohl `mode: main-chat` die Rolle nicht emittiert — kein `.opencode/agents/orchestrator.md`, kein `default_agent`, keine Gate-Denies (weder `permissions[]`-Tripel noch v1-`permission`-Keys; MCP-Deny-Einträge erlaubt), genau **eine** `orchestrator-topology.main-chat-derived-primary`-WARNUNG (Kanal `consistency/topology.py`, siehe Assert-Header) und `--validate` rc 0 |
| `103` — `blocked-103-advisory-subagent` | Opencode (v2) | advisory × `topology: subagent` + `context-profile: compact` (POS-2) | **BLOCKED (#1182)** — `context-profile: compact` bricht `advisory` ab (§12.3, D-OQ3, AC-29/AC-37). Nicht ausgeführt: der Name liegt **außerhalb** des `10*`-Matches (`run.sh` kennt kein `SKIP`), der Assert prüft nur die dokumentierten BLOCKED-Vorbedingungen. Empfehlung erst nach dem Fix von #1182 |
| `104-claude-strict-subagent` | Claude | strict × `topology: subagent` (POS-2) | POS-2 auf dem Tier `hook` (AC-29, §12.4): Rolle wird emittiert, aber ohne Entry-Point (`default_agent` in keinem Settings-Dokument); `.claude/rules/use-orchestrator.md` trägt **genau eine** Gate-Fassung, und zwar die erzwungene (`# CRITICAL GATE` ohne Suffix + Strict-Satz), nicht die POS-3-Behauptung „Session-Einstieg“; keine Orphan-Platzhalter in generierten Agents/Rules |
| `105-validate-config-only` | Claude | strict (default) | `SCENARIO_PROFILE` Regression: `dev` schreibt `validate.rc=0` mit config-only-Marker (Source-Scan läuft einmal pro Aufruf), `release` mit vollem `agent-meta consistency-check`; generierte CLAUDE.md existiert in beiden Profilen |
| `107-commands-system` | Claude, Continue, Opencode, Gemini, Codex, KimiCode | strict (default) | Commands-System (Spec commands-system-gaps, AC-6.1/6.2): capability-getriebene Emission aus `ai-providers.yaml` — Markdown (Claude/Opencode), Continue-Prompts mit `.agent-meta-commands-managed`-Index, Gemini-TOML; Codex/KimiCode ohne Commands-Dir; gleiche Command-Menge je Provider (Rollenfilter), `doc-now` ohne `requires_roles`, zweiter Sync ohne Diff |
| `108-fleet-config-opt-in` | Claude | strict (default) | Opt-in `fleet`-Block (SPEC-FLEET-SERVER-2026-10-23, AC-31): Schema akzeptiert alle Keys, sync/dry-run/--validate laufen fehlerfrei, generierter Baum enthält keine Fleet-Datei |
| `109-orchestrator-model-routing` | Claude, Opencode | strict (default) | Orchestrator model routing (SPEC-ORCHESTRATOR-MODEL-ROUTING-2026-12-07, IC-11, AC-15/AC-20): `model-routing: orchestrator-decides` mit Opencode `ignore-tiers`+`ignore-preferred` (Pool nur `free`, Pin `opencode-go/kimi-k3` im Frontmatter, Degradations-Hinweis) und Claude ohne Ignore-Override (`tiers`/`free`/`preferred`-Zeilen), genau ein Orchestrator-Artefakt je Provider (kein `orchestrator--*`) |
| `110-orchestrator-model-routing-security` | Opencode | strict (default) | Orchestrator model routing (SPEC-ORCHESTRATOR-MODEL-ROUTING-2026-12-07, IC-11, AC-10/AC-20): Free-only-Pool + aktive Security-Rolle `code-reviewer` + `allow-free-for-security: true` — die Security-Rolle erhält das erste Free-Modell, Validierung rc 0 und (nur `release`, da `dev` nur `--validate-config-only` läuft) die Consistency-WARNUNG `model-routing.security-free-optin`; der Negativfall ohne Opt-in bleibt in `tests/test_orchestrator_model_routing_config.py::test_security_free_only` |
| `111-fleet-oidc-auth` | Claude | strict (default) | Fleet-Server-OIDC-Auth (Issue #1518): Schema akzeptiert `auth.oidc` + `break_glass_token`, `--validate` rc 0 ohne Warnung (Issuer/Audience gesetzt), der Assert liest die generierte Projekt-Config über `fleet_auth.load_auth_config`, prüft Role-Map/Break-Glass und dass ein leeres JWKS fail-closed abgelehnt wird — bei gesetztem `jwks_uri` ohne Discovery-Fetch |
| `112-ask-user-tool` | Claude, Opencode, Gemini, KimiCode | strict (default) | Ask-User-Tool (#1113, SPEC-ask-user-tool-2026-12-11; #1767 Default-Regel): das Native-Guide-Gate rendert nur für die drei true-Provider und nennt je Surface `AskUserQuestion`/`question`/`ask_user`; KimiCode verliert den Token im `keep`-Modus stumm (kein WARNING); der Relay/Prosa-Absatz bleibt bei allen vier Providern; die gemeinsame Ask-User-Default-Direktive erreicht auch `developer` (native zuerst für fähige Provider, fallback-only für KimiCode); Gemini-CLI mappt via `tool-name-map`, Opencode erhält die `question`-Permission |
| `113-project-owned-rules` | Claude, Opencode | strict (default) | Project-owned Rules (#1349, SPEC-project-owned-rules-2026-12-11): inline und `source:`-Deklarationen materialisieren als Managed Artifacts (Managed Index), erreichen Claude's natives Rules-Verzeichnis und den Opencode-Managed-Block, `gitignore.keep` re-includiert `.claude/3-project/rules/` (echtes `git check-ignore`), zweiter Sync byte-identisch und `--check` rc 0 |
| `114-provider-isolation-exceptions` | Claude, Opencode, Gemini | strict (default) | Provider-Isolation default ON mit Rollen-Ausnahme: `provider-isolation-exceptions.opencode-expert` macht `.opencode/` read-only (Claude `Edit`/`Write` statt Bare-Glob, Gemini-TOML nur Schreib-Tools), private Pfade (`.opencode/agent-meta-state.json`) behalten den vollen Read+Write-Deny (Gemini-Priority 990), nicht-exemptes `.claude/` bleibt hart |
| `115-pr-templates` | Claude | strict (default) | PR-Templates (#957, SPEC-PR-TEMPLATES-2026-10-11): Default aus schreibt keine Datei und keinen Index; `scaffold` schreibt `default`; benanntes `bugfix` entsteht; Projekt-Override gewinnt gegen Generic; Divergenz erzeugt `.sync-backup-*` und `pr-templates.diverged`-Warnung; `--create-pr-template` überschreibt nie; unbekannter Host warnt `pr-templates.unknown-host` bei Exit 0 |
| `116-delegation-first-default` | Claude | strict (default) | Delegation-first (SPEC-delegation-first-orchestrator, AC-14): `orchestrator.delegation-first` unset = Default `true` rendert `### 1a. Delegation-first — Direct-Read Policy`, `When in doubt, delegate.` und den Research Brief in `orchestrator.md`, `## 1. Briefing intake` mit `Research Brief`/`STOP_CONDITIONS` in `explorer.md`; `Read`/`Write` bleiben |
| `117-delegation-first-off` | Claude | strict (default) | Delegation-first opt-out (SPEC-delegation-first-orchestrator, AC-14): `orchestrator.delegation-first: false` rendert keine Delegation-first-Marker (`Direct-Read Policy`, `Research Brief`, `SCOPE:`/`QUESTIONS:`/`STOP_CONDITIONS:`/`FOLLOW_UP:`), aber das Legacy-`**Context format (mandatory):**`; `Read`/`Write` bleiben, `explorer.md` ohne Briefing-Intake |
| `118-plugin-lifecycle-manager-role` | Claude, Opencode | strict (default) | Rollen-Registrierung `plugin-lifecycle-manager` (Issue #1523 P0a): für beide Provider generiert, Rollen-Tier `fast` zu einem konkreten Modell aufgelöst, kein `model:` in der Quelle, keine Platzhalter-Reste, `name_only`-Routing ohne Keyword-Regel, Output-Contract-Marker (`STATUS:`/`RESULT:`/`ARTIFACTS:`) inkl. `scripts/plugin_manager.py` (Backend selbst bleibt P0d) |
| `119-local-model-routing` | Claude, Opencode | strict (default) | Lokales Modell-Routing (SPEC-local-model-routing, D8a/D9/D10/D11): statisch `local-workers: true` + `local-models` + `allow-local-for-security: true` mit Orchestrator-Pin (`opencode-go/kimi-k3`) und orthogonalem `model-routing: orchestrator-decides`; Worker (inkl. Security-Rolle `code-reviewer`) erhalten das erste lokale Modell, Orchestrator bleibt unverändert, §4a-Pool-Zeile `- local:`, keine Platzhalter-Reste, D9 Write-Verifikation + Mini-Task-Hülle + Zero-Write-Regel, D10-Default-ON-§4b inkl. §6/§11-Zeiger und D11-Spawn-Limit-Block/Tracker `SPAWN_COUNTS`/`SPAWN_INFLIGHT` gerendert |
| `120-local-model-routing-delegation` | Claude, Opencode | strict (default) | Dynamische lokale Delegation (D3/D5/D9/D10/D11): `model-routing: orchestrator-decides`, globale `local-delegation`-Allowlist (`developer`, `max-task-size: S`, `on-zero-write: escalate`), Provider-Override `all-workers` für Claude, D10 `runtime-instructions: true` je Provider, custom `delegation.task-sizes`/`max-files-per-dispatch: 3`/`local-max-files: 2` und D11 `spawn-limits` (`local.max-total: 2`, `powerful.max-parallel: 5` geclamped, `ultra` explizit `null`); Policy-Zeilen, Degraded-Hinweis, Chunking-Caps ohne Zahlen-Duplikat im Mini-Task-Block, Schwellen aus Config, D10-Ausrichtung nur im A2A-Rule-Lokalblock und D11-Rule-Hinweis/Blockwerte geprüft |
| `121-local-model-routing-runtime-instructions` | Claude, Opencode | strict (default) | D10-Abschaltung pro Provider: aktive `local-models`, globale `local-delegation`-Policy (`mode: all-workers`), `runtime-instructions: false` nur für Claude, kein `spawn-limits`-Key; Claude §4b zeigt nur den deaktivierten Else-Zweig (`runtime-instructions-disabled`, kein Erkennungs-/Override-Text, keine §6/§11-Zeiger), Policy/Pool/Degraded-Hinweis bleiben unverändert, Opencode bleibt Default-ON, A2A-Rule byte-identisch über den Switch und ohne Spawn-Limit-Hinweis |

## Bewusste Auslassungen

- **Setup-Wizard-Secret-Patterns** (`sync.py --setup`, #682 §4.3): interaktiver
  CLI-Flow, kein `project.yaml`-gesteuertes Szenario möglich. Bereits
  abgedeckt durch `tests/test_setup_wizard_secrets_prompt.py`.
- **`CheckpointStore.save_checkpoint()` selbst**: hat laut finalem
  Whole-Branch-Review (2026-09-07, PR #689) noch KEINEN produktiven
  Call-Site — Szenario `14-progress-checkpointing` prüft nur die
  Doku-/Config-Oberfläche (Wortlaut, `.gitignore`-Eintrag), nicht das
  tatsächliche Schreiben von `.claude/progress/current.md` zur Laufzeit.
  Nachziehen, sobald ein Call-Site verdrahtet ist.
- **`backup:`-Block** (`scripts/lib/backup.py`): steuert ausschließlich den
  `--backup`/`--restore`-CLI-Pfad und hat während eines normalen `sync.py`-Laufs
  keinen beobachtbaren Output (keine generierte Config/Doku) — über dieses
  Szenario-Harness (dry-run + sync + `--validate`) also nicht sinnvoll prüfbar.
  Ursprünglich als Szenario 43 geplant, ersetzt durch `43-tier-overrides` aus
  derselben Kategorie (per-role Override mit deterministischem Sync-Footprint).
- **`explorer`-Spike-Modus** (`agents/1-generic/explorer.md:51-67`, Plan-Task 14):
  Der Spike-Modus ist eine allgemeine, strikt **read-only Rollen-Capability**
  ohne Write-Side-Effect und ist bewusst **nicht** am Master-Switch
  `spec-plan-workflow.enabled` gegated — spec-konform, da §10.1 mindestens
  `orchestrator.md` als Pflicht-Conditional nennt und Plan-Task 14 keine
  Gating-Pflicht verlangt. Szenario `58-spec-plan-spike` prüft deshalb nur den
  **enabled-Pfad**; der disabled-Pfad wird über die gated Master-Rule in
  `51-spec-plan-disabled` abgedeckt (dort fehlen die gated Rules vollständig).
- **`sync.py --hash-report` and the `placeholders.consumer-only` consistency check**
  (#1475/#1476): both are single-provider CLI paths with no `project.yaml`-driven
  multi-provider surface to vary. Covered instead by real-subprocess tests —
  `tests/test_rebaseline_check_only.py`, `tests/test_rebaseline_measure_overlay.py`
  (tmp-sink containment, tree-less checkout) and `tests/test_placeholder_consumer_only.py`
  (bidirectional ratchet), plus `tests/test_cli_docs_writing_flags.py` for the documented
  write set. A scenario would re-run the same assertion through the harness without adding
  a provider shape.

## Bekannte, unrelated Eigenheit

Minimale Szenario-Configs (z.B. `01-minimal-claude`, `13-status-table`), die
`variables.DOCS_LANGUAGE` nicht explizit setzen, behalten ein unaufgelöstes
`{{DOCS_LANGUAGE}}` im generierten `orchestrator.md` — `DOCS_LANGUAGE` hat
keinen Default in `scripts/lib/config.py`. Vorbestehendes, von diesem Katalog
unabhängiges Verhalten (bereits in `01-minimal-claude` vor jeder Erweiterung
so), kein Scenario-Bug.
| 79 | `79-memory-architect-role` | neue Rolle `memory-architect` (Review-Runde 2, IC-28) |
| 80 | `80-context-engineer-role` | neue Rolle `context-engineer` (Review-Runde 2, IC-28) |
| 81 | `81-red-team-agent-role` | neue Rolle `red-team-agent` (Review-Runde 2, IC-28) |
| 82 | `82-secrets-manager-role` | neue Rolle `secrets-manager` (Review-Runde 2, IC-28) |
| 83 | `83-chaos-engineer-role` | neue Rolle `chaos-engineer` (Review-Runde 2, IC-28) |
| 84 | `84-reproducible-builds-engineer-role` | neue Rolle `reproducible-builds-engineer` (Review-Runde 2, IC-28) |
| 85 | `85-ux-researcher-role` | neue Rolle `ux-researcher` (Review-Runde 2, IC-28) |
| 86 | `86-privacy-compliance-officer-role` | neue Rolle `privacy-compliance-officer` (Review-Runde 2, IC-28) |
| 87 | `87-project-description` | `project.description` seedet `PROJECT_DESCRIPTION` (Issue #1037): Beschreibung landet in CLAUDE.md/AGENTS.md, kein literales Token; `AGENT_META_REPO` wird ohne `variables:`-Eintrag aus dem Checkout abgeleitet |
