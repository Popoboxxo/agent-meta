---
plan-id: hermes-plugin-and-provider
pipeline_stages:
  implement: 1
---
# Hermes-Plugin + Hermes-Provider-Target inkl. Fleet-Anbindung Implementation Plan

> Status: APPROVED (2026-12-20) — Gate 1 geschlossen (User-Freigabe 2026-12-20, Plan wie vorgelegt); W0a-T0 (ADRs 0016–0020) und W0a-T1 (O19-Runbook) liegen vor; W0a-T2 (O19-Lauf) ist ausgeführt: Evidenz `TEILWEISE`, **W0b-Freigabe ja** (Hermes 1.0.6). W0b umgesetzt, W1/W2 bleiben bis zu den offenen O19-Punkten gesperrt.
> Rev.: 5 · Datum: 2026-12-15 · Issue: #527, #800
> **Rev. 6 (2026-12-21, Review W0b):** W0b-Review-Blocker F1/F2/F3/F5 umgesetzt — Ownership-Gate für den Leftover-Rollback (F1), `agents_dir: .hermes/agents` statt `.hermes/plugins/agent-meta/roles` (F2, generische Writer außerhalb des managed Baums), `context_file: null`-Renderfix (F3), Symlink-Containment im Reconcile (F5). Neuer Test `tests/test_hermes_w0b_writer_isolation.py`; kein W1/W2, kein Default-Flip.
> **Rev. 5 (2026-12-21):** O19-Evidenz eingearbeitet (`docs/analysis/evidence/2026-12-15-hermes-runtime-probe.md`, `Status: TEILWEISE`, W0b-Freigabe ja, Hermes 1.0.6). Korrekturen K1–K10 in Spec/AC und in die betroffenen Tasks übernommen: K1 Versionsquelle (`plugins_manifest.running_hermes_version()` / `get_version_info().base_version`, private-Core-Import als Admission-Notiz), K2 Hermes-Marker `.install-metadata.json` ≠ agent-meta `.agent-meta-install.json`, K3 Symlink/realpath-Containment im Installer **und** Plugin-Guard, K4 AC-12-Fehlercodes (401 / 404 Profil / 404 Mutation bzw. eigener 405-Handler / Origin nur Cookie-OAuth / W1 GET-only), K5 Staleness ist agent-meta-Pflicht, K6 Projekt-Plugin-env-Gate + separates `plugins.enabled`, K7 `plugin_dir` nur in `ai-providers.yaml`, K8 Load-Deadline 10 s. K9/K10 bestätigt ohne Codeänderung. **Keine** „verifiziert"-Behauptung: runtime-abhängige Teile bleiben `[R-O19]`; W1 bleibt an Gateway-Load, echtem Dashboard-Port/Cookie-Origin, `isolation: host` und Katalog-Install blockiert.
> **Rev. 4 (2026-12-21):** W0a-T0 ausgeführt — ADRs `0016`–`0020` geschrieben (Status `Accepted` aus Gate 1), W0a-T1 abgeschlossen und **ready for O19**. Gate 3 ist mit dem Commit von W0a-T0 erfüllt. Kein W1/W2 begonnen, kein Default umgestellt, keine O19-Evidenz vorweggenommen.
> **Rev. 3 (2026-12-20):** Gate 1 geschlossen — Status `PROPOSED` → `APPROVED` nach User-Entscheidung 2026-12-20 (Spec und Plan wie vorgelegt freigegeben). W0a-T1 gestartet; Runbook-Pfad auf `docs/analysis/runbooks/hermes-o19-runtime-probe.md` korrigiert (zuvor als Evidenzdatei `…-runtime-probe-runbook.md` geführt). Task-Schnitt, Dateizahlen der übrigen Wellen und Umfang unverändert; Gate 2 (O19) und Gate 3 (ADRs) bleiben offen.
> **Rev. 2 (2026-12-19):** ADR-Serie von 0013–0017 auf **0016–0020** umnummeriert — 0013 (`google-generativeai-dev-tool-ausnahme`), 0014 (`project-roles`) und 0015 (`complexity-tier-routing`, reserviert) sind vergeben; Task-Schnitt, Dateizahlen und Umfang unverändert.
> **Rev. 1 (2026-12-15):** Ersterstellung; ADR-Serie damals als 0013–0017 reserviert (Annahme: 0011 = Merge-Policy, 0012 = Complexity-Tier-Routing).
> Klassifikation: **XL** — grobe Schätzung 48–82 Dateien über W0a–W2 (±30 %); gegen den Arbeitsbaum geprüft: **53 einzigartige Repo-Dateien** (59 Datei-Berührungen über alle Wellen, inkl. Wiederverwendung von `scripts/lib/hermes_plugin.py`, `config/provider-capabilities.yaml` und zwei Doku-Dateien).
> **Trace-Anker:** `spec-id: SPEC-hermes-plugin-provider`
> **Concept:** `docs/concepts/2026-12-14-hermes-plugin-and-provider-concept.md` (Rev. 6, `CONCEPT-hermes-plugin-provider`)
> **Evidenz:** `docs/analysis/evidence/2026-12-14-hermes-source-probe.md` · Logs `docs/analysis/evidence/2026-12-14-hermes-source-probe-logs/INDEX.md`
> **Format-Vorbild:** `docs/plans/2026-12-13-domain-subfolders-820-plan.md`

**Goal:** Hermes als opt-in Provider-Target (vier Registries/PAL-Dateien + Schema-Enum, strikt bool, Default `false`) und ein dünnes, managed erzeugtes Hermes-Plugin `agent-meta` unter `plugin_dir: .hermes/plugins` ausliefern: Projekt-Writer mit JSON-Manifest/`files[]`/`content-hash`, Rollen-Skills, `model_range`-geklemmte Delegation-Routen, Fail-loud-Guard (`>=0.23.6` plus Seam-Prüfung), separater Install-Schritt ins Profil (`$HERMES_HOME/plugins/agent-meta`), W0b-Datenexporte (Rules/Hooks/MCP/Projekt-Config) und W1-Erweiterungen (Commands 1:1, Dashboard read-only, DoD/Status, A2A-/Subagent-Permission-Export). Ohne Opt-in bleibt die Ausgabe byte-identisch; der Sync schreibt nie nach `$HERMES_HOME`/`~/.hermes`.

**Architecture:** Ein zentraler stdlib-only Writer `scripts/lib/hermes_plugin.py` (Muster `scripts/lib/plugin_export.py`: `.agent-meta-managed`, Reconcile/Prune/Rollback, `safe_path`/`write_atomic`, Dry-Run) erzeugt das Projekt-Plugin rein aus Config + `ActiveSet` + `render_standalone_agent` (getrennter Render-Kontext, Neutralisierungen unverändert). Die generierte Plugin-Shell `__init__.py` liest ausschließlich `hermes-plugin-manifest.json` und registriert quelltext-belegte Hermes-Seams (`register_skill`, `register_delegation_provider`, W1 `register_command`/`register_cli_command`, W1 Dashboard-Mount `/api/plugins/agent-meta/`). Der Install-Befehl `scripts/hermes_plugin_install.py` ist die einzige Stelle, die `$HERMES_HOME/plugins/agent-meta` schreibt (O2-Grenze). Fleet bleibt beim bestehenden Admin-Server-Client; Hermes erscheint über die bestehende `providers`-Liste.

**Tech Stack:** Python 3 (stdlib, `pathlib`/`json`/`hashlib`/`dataclasses`/`re`), PyYAML (einzige dokumentierte Runtime-Ausnahme, nur Sync-/Testseite), pytest (`--basetemp=/var/tmp/agent-meta-pytest`), `scripts/sync.py` (`--validate`, `--check`, `--dry-run`), `scripts/consistency-check.py`, `scripts/doc-index-check.py`, Markdown/YAML/JSON, Hermes-Seams quelltext-belegt aus `NousResearch/hermes-agent` `@6cef38a0`; in Hermes 1.0.6 gemessene Runtime-Punkte sind mit „O19" markiert, alles Übrige bleibt `[R-O19]`.

**Spec:** `docs/specs/2026-12-15-hermes-plugin-and-provider-spec.md` — `spec-id: SPEC-hermes-plugin-provider`

## Ausführungs-Gate (bindend, vor jedem Task)

- **Gate 1 — Spec + Plan `APPROVED`: GESCHLOSSEN (2026-12-20).** Spec und dieser Plan tragen `APPROVED (2026-12-20)` durch die User-Entscheidung vom 2026-12-20 (Freigabe wie vorgelegt). Tasks ab `W0a-T0`/`W0a-T1` sind startfähig; der Consistency-Finding `spec_plan_approval_marker` ist damit nicht mehr erwartet.
- **Gate 2 — O19 (Runtime-Probe in laufender Hermes-Installation): AUSGEFÜHRT (2026-12-21), Status der Evidenz `TEILWEISE`, W0b-Freigabe `ja`.** Gemessen in Hermes `1.0.6` (`bfc3c81c`, Docker); Evidenzdatei `docs/analysis/evidence/2026-12-15-hermes-runtime-probe.md`. `TEILWEISE` ist hier bewusst **kein** „verifiziert": die „Nicht geprüft"-Liste (laufender Gateway-Load, echter Dashboard-Port/Cookie-Origin, `isolation: host`, Katalog-Install) bleibt offen. Die Korrekturen K1–K10 sind vor der W0b-Abnahme in Spec/AC und Code eingearbeitet (Rev. 5). W0b ist damit freigegeben und umgesetzt; **W1 bleibt gesperrt**, bis die O19-Restpunkte nachgezogen sind.
  - **Durch O19 freigegeben:** `W0b-T1` bis `W0b-T8` (umgesetzt; runtime-abhängige Teile weiter `[R-O19]`).
  - **Durch die O19-Restpunkte gesperrt:** `W1-T1` bis `W1-T5` (Gateway-Load, echter Dashboard-Port mit Cookie-/OAuth-Origin, `isolation: host`, Katalog-/Netzwerk-Install fehlen), `W2-T1` bis `W2-T4` (bauen auf W1 auf).
  - **Nicht durch O19 blockiert:** `W0a-T0` (Pflicht-ADRs), `W0a-T1` (O19-Runbook selbst), `W0a-T2` (Evidenzausführung, ausgeführt).
- **Gate 3 — Task 0 (Pflicht-ADRs H1/H2/H4/H7/H8): GESCHLOSSEN (committed 2026-12-21, `docs: add hermes w0a adrs and o19 runbook`).** `W0a-T0` hat die fünf ADRs geschrieben: `docs/adr/0016-hermes-provider-target.md` (H1), `0017-hermes-thin-plugin.md` (H2), `0018-hermes-fleet-speaker.md` (H4), `0019-hermes-model-range-routing.md` (H7), `0020-hermes-plugin-install-contract.md` (H8) — Status `Accepted` aus Gate 1, Serie 0016–0020 (0011–0015 vergeben bzw. reserviert).

## Global Constraints

- **Spec-Treue:** Umsetzungsentscheidungen der Spec werden übernommen, nicht neu entschieden — eigener Install-Befehl `scripts/hermes_plugin_install.py` (O2-Grenze), fester Plugin-Name `agent-meta`, Manifest JSON mit `files[]` (Pfad/sha256/bytes) ohne `generated-at`, `plugin.yaml` minimal (`name`, `version`, `description`, `manifest_version: 2`, `requires_hermes: ">=0.23.6"`), `plugin_dir: .hermes/plugins`, `requires_hermes: ">=0.23.6"` plus Fail-loud-Guard, W0b = Rules/Hooks/MCP-Config/Projekt-Config, W1 = Commands 1:1 + Dashboard read-only + DoD/Status, `ActiveSet`-Konsum, Fleet nur `providers`/Sync-Status, `put-config` nie auf Hermes/`plugins`.
- **Provider-agnostisch:** kein `if provider == "Hermes"` und kein Provider-Literal im Lib-Code; Steuerung ausschließlich über Capability-Flags/Config-Keys (`scripts/lib/providers.py::provider_capability_flag_enabled`), Skill `provider-agnostic`.
- **Byte-Invarianz ohne Opt-in (AC-1):** Default-Flags `false` ⇒ keine neue Datei, kein `.hermes/plugins`-Verzeichnis, `sync.py --check`/`sync.py` byte-identisch; `standalone/agents/**` und Golden-Fixtures (`tests/fixtures/topology-golden`, `slimming-golden`, `compact-golden`, `ac01-baseline`) bleiben byte-identisch.
- **`standalone.py`-Neutralisierung unverändert (R1):** kein Edit an `_ORCHESTRATION_FALLBACKS`/`_CONDITIONAL_FALSE_FLAGS`; Plugin-Persona nutzt `render_standalone_agent` in getrenntem Render-Kontext; W1-Zusatzblöcke nur hinter eigenen Flags.
- **O2-Grenze (AC-13):** `sync.py`, `scripts/lib/sync_pipeline.py` und `scripts/lib/hermes_plugin.py` importieren `hermes_plugin_install` nicht und schreiben nie nach `$HERMES_HOME`/`~/.hermes`; nur `scripts/hermes_plugin_install.py`/`scripts/lib/hermes_plugin_install.py` schreiben ins Profil.
- **Keine Secrets, keine Modell-IDs:** keine Tokens/API-Keys/URLs in Manifest, Skills, Referenzen, Fleet-Payloads oder Logs; Routen tragen nur Rolle, abstrakten Tier (`nano|fast|balanced|powerful|max`), Beschreibung; `model_range`-Klemme nutzt bestehende Logik (`scripts/lib/model_resolution.py`, ADR 0010 P1–P5); MCP-Export lässt Secret-Felder weg; Projekt-Config-Export nur Allowlist-Subset.
- **Keine erfundenen Hermes-APIs:** nur quelltext-belegte Seams/Keys aus `docs/analysis/evidence/2026-12-14-hermes-source-probe.md`; alles Runtime-Ungeprüfte ist `[R-O19]` markiert und wird durch O19 bestätigt oder korrigiert. **O19-Stand (Rev. 5):** P1–P8 sind in Hermes 1.0.6 gemessen (`Status: TEILWEISE`), Korrekturen K1–K10 eingearbeitet; ein gemessener `[R-O19]`-Punkt wird als „gemessen in 1.0.6" zitiert, nie als generell „verifiziert".
- **Managed Writer:** Schreibziele nur `project_root/plugin_dir/agent-meta` via `safe_path`/`write_atomic`/`is_unchanged`; `.agent-meta-managed`-Index; Prune leerer Verzeichnisse nur bis `<plugin_dir>/agent-meta`; projekt-eigene Dateien nie überschreiben (Warnung); `dry_run=True` schreibt/löscht nichts; vollständiger Rollback bei Master-Flag aus; Symlink-/Traversal-Einträge übersprungen und gewarnt.
- **Plugin-Guard (fail-closed/fail-loud):** `register(ctx)` prüft **vor** jeder Registrierung Hermes-Version (`>=0.23.6`, `"unknown"`/unparsebar/zu alt ⇒ `HermesPluginGuardError`) über `hermes_cli.plugins_manifest.running_hermes_version()` mit Fallback `get_version_info().base_version` (O19 K1), Seam-Existenz, Manifest-Format/Major-Version/Name/Pflichtfelder/`files[]`-Hashes/`content-hash`/**Marker-Staleness gegen `.agent-meta-install.json` sofern vorhanden** (O19 K5) und Pfad-Containment auf dem **unaufgelösten** Pfad (Symlink-Komponenten ablehnen, O19 K3); pro Registrierung `try/except` (keine Teilregistrierung); kein Rendern, kein Config-/Template-Lesen, kein Schreibzugriff, kein Netzwerk.
- **Install-Fremdschutz:** Ziel `$HERMES_HOME/plugins/agent-meta`; Ziel-Symlink, Symlink-Komponente im Zielpfad (inkl. `$HERMES_HOME`-Eltern) oder Symlink im Quellbaum ⇒ rc 1 auch mit `--force` (O19 K3, beidseitiges Containment); fremder Ordner ohne gültigen `.agent-meta-install.json`-Marker ⇒ rc 1, Überschreiben nur mit `--force` und Warnung; Trust-Hinweis auf stderr; kein Schreiben in Hermes-Config. Hermes' eigenes `.install-metadata.json` ist **nicht** unser Marker (O19 K2).
- **TDD und Konventionen:** jeder Task schreibt zuerst den roten Test, dann Implementierung, dann grünen Lauf; pytest mit `--basetemp=/var/tmp/agent-meta-pytest`; ein Commit pro Task, Conventional Commits, Englisch, erste Zeile ≤ 72 Zeichen, kein UTF-8-BOM; Tests grün vor Commit; der Planer führt kein Git aus.
- **Ownership:** nur der jeweils genannte Task besitzt seine Dateien; Parallelgruppen nur mit disjunkter Dateiliste (`PG-W0a-A`, `PG-W0b-A`, `PG-W0b-B`, `PG-W2-A`). `docs/INDEX.md` und Knowledge-Wiki-Einträge führt der Orchestrator nach Plan-Erstellung nach (nicht Task-Ownership dieses Plans).

## File Structure

Zählung gegen den Arbeitsbaum: **53 einzigartige Repo-Dateien**, **59 Datei-Berührungen** (W0a 7 · W0b 32 · W1 10 · W2 10). Repo-Dateien sind in genau mindestens einem `**Files:**`-Block unten als `Create:`/`Modify:` owned. Zur Laufzeit erzeugte Plugin-Artefakte (separater Abschnitt unten) sind keine Repo-Dateien und kein `Files:`-Eigentum.

### W0a — Gate (7 Dateien; Spec-Schätzung 4–7)

- Create `docs/adr/0016-hermes-provider-target.md` — H1: Provider-Eintrag in vier Dateien + Schema-Enum, strikt opt-in, PAL-Profil §6a, Test-Inventar/Rebaseline-Verweis. → IC-1, AC-2, AC-3
- Create `docs/adr/0017-hermes-thin-plugin.md` — H2: dünnes Plugin, JSON-Manifest als einzige Datenquelle, kein Generator/YAML in Hermes-Runtime, Fail-loud-Guard. → IC-3, IC-11, AC-7
- Create `docs/adr/0018-hermes-fleet-speaker.md` — H4: Admin-Server-Client bleibt einziger Fleet-Sprecher, `providers`-String-Liste, `plugins`/Hermes never-writable, kein Plugin-Netzwerk-Client. → IC-8, AC-17
- Create `docs/adr/0019-hermes-model-range-routing.md` — H7: `model_range`-Klemme (ADR 0010 P1–P5) auf Routen, abstrakter Tier je Rolle, keine Modell-IDs, R20-Ein-Tier-Grenze, `tiers_by_size` W2. → IC-5, AC-8
- Create `docs/adr/0020-hermes-plugin-install-contract.md` — H8: separater Install-Schritt nach `$HERMES_HOME/plugins/agent-meta`, Manifest `version`/`content-hash`/`files[]`, Staleness, O2-Grenze, Symlink-Ablehnung, Trust explizit. → IC-4, IC-13, AC-5, AC-6, AC-13, AC-15
- Create `docs/analysis/runbooks/hermes-o19-runtime-probe.md` — O19-Runbook P1–P8 mit Evidenzpfad und Abnahmekriterium. → O19, IC-11, IC-14, AC-7
- Create `docs/analysis/evidence/2026-12-15-hermes-runtime-probe.md` — O19-Evidenzbericht (Gate-2-Ausführung; Ergebnis `Status: TEILWEISE`, W0b-Freigabe `ja`). → O19, IC-4, IC-9, IC-10, IC-11, IC-14

### W0b — MVP, erst nach Gate 2 (32 Dateien; Spec-Schätzung 26–39)

**W0b-T1 — Provider/PAL-Eintrag + Schema (6 Dateien)**

- Modify `config/ai-providers.yaml` — `providers.Hermes` gemäß IC-1/§6a (`plugin_dir`, `agents_dir`, Q29-Keys, `surface_verified_state` alle `UNVERIFIED`, keine Modell-IDs). → IC-1, AC-2, AC-3
- Modify `config/provider-capabilities.yaml` — `capabilities.Hermes` mit §6a-Werten, IC-09-Keys, Topologie-Strukturen, Opt-in-/Mechanics-Flags alle strikt bool `false`. → IC-1, AC-2, AC-3, AC-8
- Modify `config/provider-bootstrap.yaml` — `bootstrap.Hermes` (`mechanism: file-based`, `action: none`, `marker_id: Hermes`, `context_file: null`, `instructions_mode: static`). → IC-1, AC-2, AC-3
- Modify `config/delegation-syntax.yaml` — `delegation_syntax.Hermes` vollständige `pipeline_notation`, sequentielle `parallel_start`/`fanout_start`/`fanout`, `bootstrap: file-based`, `tool_preamble: "false"`, `auto_parallel: false`. → IC-1, AC-2, AC-3
- Modify `config/project-config.schema.json` — Provider-Enums (`ai-provider`, `default-provider`, `ai-providers.items`) über `update_providers_enum` um `Hermes` erweitert. → IC-1, AC-3
- Create `tests/test_hermes_provider_pal.py` — PAL-Wert-/Typ-/Enum-/Flag-/Leak-Tests (keine Modell-ID-Muster, Schema-Enum, strikt bool). → IC-1, AC-2, AC-3, AC-8

**W0b-T2 — PAL-Pin-Rebaseline und Test-Inventar (11 Dateien)**

- Modify `tests/test_capability_keys_ic09.py` — IC-09-Keys für Hermes; `test_roster_in_harness_spec_values` (`:114-132`) erwartet `"Hermes": False`. → AC-2
- Modify `tests/conftest.py` — `ALL_PROVIDERS` (`:50-78`) liefert 10 Provider inkl. Hermes, kein Fallback. → AC-2
- Modify `tests/test_provider_three_file_invariant.py` — AC-15/24/25-Invarianten laufen parametrisiert über Hermes. → AC-2
- Modify `tests/test_provider_agnostic_dispatch.py` — `commands`/`runtime_gate`/`route_intent_tool`/`runtime_model_override`-Pins (`:570-608`, `:683-704`) für Hermes grün. → AC-2
- Modify `tests/test_provider_config_contracts.py` — `surface-version`/`agent-discovery`/`model-format`/`agent-transform`-Vertrag für Hermes grün. → AC-2
- Modify `tests/test_subagent_controls.py` — fünf Subagent-Control-Flags für Hermes `false` (`:91-101`). → AC-2
- Modify `tests/test_subagent_lifecycle_hooks.py` — drei Lifecycle-Hook-Flags für Hermes `false` (`:85-96`). → AC-2
- Modify `tests/test_claude_hook_mechanics.py` — Mechanics-Flags für Hermes `false` (`:198-207`). → AC-2
- Modify `tests/test_topology_capability_invariant.py` — AC-16-Zählsnapshot 40→44 Zellen, `_PRE_P0_UNVERIFIED` 15→19, per-axis UNVERIFIED primary 2→3, subagent 0→1, hybrid 9→10. → AC-2
- Modify `tests/test_topology_probe_evidence.py` — `PRE_P0_BASELINE` um vier Hermes-Zellen `false|UNVERIFIED`, Provider 9→10, Baseline-Einträge 36→40, Basis `25/15`→`25/19`, Matrix 40→44, `upgrade_n`-Obergrenze 15→19. → AC-2
- Modify `tests/test_ask_user_capability.py` — feste `_PROVIDERS`-Liste (`:20-24`) um `Hermes` erweitern; `ask_user_tool: false` wird mitgeprüft. → AC-2

**W0b-T3/T4 — Managed Writer, Plugin-Shell, Routen, Guards (5 Dateien)**

- Create `scripts/lib/hermes_plugin.py` — IC-2/3/5/6/7/12/13-Konstanten, `HermesRoute`, `desired_hermes_plugin_files`, `sync_hermes_plugin`, `build_hermes_manifest`, `resolve_hermes_route_tier`, Shell-Generator für `plugin.yaml`/`__init__.py`. → IC-2, IC-3, IC-5, IC-6, IC-7, IC-11, IC-12, IC-13, IC-14
- Modify `scripts/lib/sync_pipeline.py` — Hookpoint direkt nach `sync_plugin_export` (`:1972-1980`) ruft `sync_hermes_plugin` capability-gated (kein Provider-Name-Branch). → IC-2, AC-1, AC-4
- Modify `scripts/lib/cli_commands.py` — Test-Repo-Pfad (`:472-478`) ruft denselben Writer. → IC-2, AC-1, AC-4
- Create `tests/test_hermes_plugin_export.py` — Writer-/Manifest-/Skill-/ActiveSet-/Rollback-/Dry-Run-/Containment-Tests. → IC-2, IC-3, IC-6, IC-12, IC-13, AC-1, AC-4, AC-5, AC-9, AC-16, AC-18
- Create `tests/test_hermes_plugin_shell.py` — Fake-`ctx`-Tests für Version-/Seam-/Manifest-Guard, Failure-Isolation, `register_skill`, `DelegationProvider.route_task`, `model_range`-Klemme, keine Modell-IDs. → IC-5, IC-11, IC-14, AC-7, AC-8, AC-15, AC-16

**W0b-T5 — Install-Schritt ins Profil (3 Dateien)**

- Create `scripts/hermes_plugin_install.py` — CLI `--config`, `--hermes-home`, `--dry-run`, `--force`, `--json`; rc-1-Fehlerpfade; stderr-Trust-Hinweis. → IC-4, IC-13, AC-5, AC-6
- Create `scripts/lib/hermes_plugin_install.py` — `HermesInstallRef`, `InstallResult`, `install_hermes_plugin`, Hash-/Marker-/Fremdschutz-/Symlink-Logik, kein Sync-Import. → IC-4, IC-13, AC-5, AC-6, AC-13, AC-15, AC-18
- Create `tests/test_hermes_plugin_install.py` — install/update/unchanged, `--dry-run`, Marker, Fremdschutz, `--force`, Symlink-immer-rc1, Pfad-Escape, Rollback bei Hash-Mismatch. → IC-4, IC-13, AC-5, AC-6, AC-15, AC-18

**W0b-T6 — W0b-Datenexporte Rules/Hooks/MCP/Projekt-Config (1 neue Testdatei, Writer-Erweiterung in `hermes_plugin.py`)**

- Create `tests/test_hermes_plugin_features.py` — Flags strikt bool, inert ohne Master (Warnung), Referenzdateien + Manifest-Einträge + Index, Prune/Rollback je Feature, Secret-/Leckmuster-Tests. → IC-7, AC-10, AC-14, AC-15

**W0b-T7 — Legacy-Kompatibilität, Fleet-Grenze, Doku (5 Dateien)**

- Modify `scripts/hermes_export.py` — Legacy-CLI/Layout/`manifest.yaml` `hermes-skillpack` `0.1.0` additiv-only unverändert; mit Projektkontext dieselbe `ActiveSet`-Auswahl, ohne Projektkontext dokumentierte Abweichung. → IC-12, AC-9
- Modify `docs/howto/hermes-skill-pack.md` — Q29-/ActiveSet-Abweichung ohne Projektkontext dokumentiert, Verweis auf neuen Plugin-Pfad/Install-Schritt. → IC-12, AC-9
- Create `docs/howto/hermes-plugin.md` — Plugin-Layout, Projekt-Writer, separater Install-Befehl, Trust, `$HERMES_HOME`-Grenze, keine Secrets/Modell-IDs. → IC-4, IC-8, IC-12, AC-9, AC-13, AC-17
- Modify `docs/api/fleet-api-reference.md` — Hermes als Eintrag der `providers`-String-Liste (keine Installations-/Versionsaussage), `plugins`/Hermes never-writable. → IC-8, AC-17
- Create `tests/test_hermes_plugin_fleet_and_legacy.py` — Fleet-`providers` nur bei aktivem Hermes, `put-config`-Reject für `plugins`/`hermes`/`hermes-plugin`, `get-config` redigiert, Legacy-Format/ActiveSet-Abweichung. → IC-8, IC-12, AC-9, AC-10, AC-17

**W0b-T8 — Gesamt-Idempotenz, Determinismus, Golden-/Sentinel-Nachweis (1 Datei)**

- Create `tests/test_hermes_plugin_determinism.py` — zweimal Sync + zweimal Install byte-identisch, stabiler `content-hash`, Sentinel unter `$HERMES_HOME` unberührt (inkl. `--check` und Test-Repo-Pfad), Import-Guard gegen `hermes_plugin_install`, Golden-Diff-Belege. → IC-2, IC-3, IC-4, AC-1, AC-13, AC-18

### W1 — Feature-Breite, erst nach Gate 2 und W0b (10 Datei-Berührungen; 7 neue Dateien; Spec-Schätzung 10–18)

- Modify `scripts/lib/hermes_plugin.py` — Manifest-`commands[]`, Handler-Generierung, Dashboard-Dateien, DoD-/Status-Blöcke, A2A-/Subagent-Permission-/Referenz-Bundling, Manifest-Minor `1.1.0`. → IC-3, IC-6, IC-7, IC-9, IC-10, AC-11, AC-12, AC-16, AC-18
- Modify `config/provider-capabilities.yaml` — W1-Flags strikt bool `false`: `hermes-plugin-commands`, `hermes-plugin-dashboard`, `hermes-plugin-dod-status`, `hermes-plugin-a2a`, `hermes-plugin-subagent-permissions` (inert ohne Master). → IC-1, IC-9, IC-10, AC-11, AC-12, AC-14
- Modify `docs/howto/hermes-plugin.md` — Commands 1:1, Dashboard read-only, W1-Flags, Trust-/Profilgrenze. → IC-9, IC-10, AC-11, AC-12
- Create `tests/test_hermes_plugin_commands.py` — 1:1-Mengengleichheit Command-Quellen ↔ Manifest/Handler, keine Duplikate/Auslassungen, kein `sync.py`-Aufruf, Seam-Signaturen, Fehler-Isolation. → IC-10, AC-11
- Create `tests/test_hermes_plugin_dashboard.py` — read-only GET `/api/plugins/agent-meta/status`/`routes`, 405 für Mutationen, 401/403 ohne Auth/Origin/falsches Profil, 503 bei ungültigem Manifest, redigiert. → IC-9, AC-12
- Create `tests/test_hermes_plugin_dod_status.py` — DoD-/Status-Blöcke nur hinter W1-Flag, Plugin-Persona ohne Flag byte-gleich zu Standalone. → IC-6, AC-16, AC-18
- Create `tests/test_hermes_plugin_manifest_v1_1.py` — additive Minor-Felder gleiche Major-Version, Alt-Manifest `1.0.0` akzeptiert, Major ≠ 1 fail-closed, doppelte `path`/`name` ungültig. → IC-3, AC-18
- Create `tests/test_hermes_plugin_w1_features.py` — W1-PAL-Flags, A2A-/Subagent-Permission-Datenexport, Plugin-Bundling, Provenance/`sha256`, Rollback/Prune, keine Runtime-Seam-Erfindung. → IC-7, AC-10, AC-14
- Create `tests/test_hermes_plugin_w1_security.py` — Leckmuster über alle W1-Dateien und Fleet-Payloads, Dashboard-Auth-Negativfälle, Traversal/Symlink-Ablehnung für Handler-/Referenzpfade. → IC-9, IC-10, IC-13, AC-10, AC-12, AC-15
- Create `docs/api/hermes-plugin-api.md` — Endpunkte `status` und `routes`, Auth/Origin/Profil-Scope, 401/403/405/503, Projekt-Plugin-Mount existiert nicht. → IC-9, AC-12

### W2 — Vertiefung nach W1, Gate 2 und jeweiliger Concept-Freigabe (10 Datei-Berührungen; 7 neue Repo-Pfade; Spec-Schätzung 8–18)

- Create `scripts/lib/hermes_plugin_presets.py` — optionaler Preset-Generator: leitet Routenname/Tier-Zuordnung ohne Modell-IDs aus Manifest ab (O5). → IC-5, AC-8
- Create `tests/test_hermes_plugin_presets.py` — deterministische Presets, keine Modell-ID-Muster, unbekannte Rolle ⇒ Fehler. → IC-5, AC-8
- Modify `scripts/lib/hermes_plugin.py` — Manifest-Minor `1.2.0` mit `tiers_by_size` je Route (aus `size_class`, weiter `model_range`-geklemmt), additive Felder; #877/#958 nur Versionsraum, keine Inhalte. → IC-3, IC-5, AC-8, AC-18
- Create `tests/test_hermes_plugin_tiers_by_size.py` — `tiers_by_size`-Klemme, Ein-Tier-Default bleibt, Alt-Manifest kompatibel, keine Familien-/Projektrollen-Inhalte. → IC-3, IC-5, AC-8, AC-18
- Create `scripts/lib/hermes_plugin_status.py` — optionale C3-Statusbrücke (read-only Statusdatei, Pfad-Allowlist, keine Secrets). → IC-8, AC-17
- Modify `scripts/admin-server.py` — liest die C3-Statusdatei read-only in den Fleet-Status, nur nach eigenem C3-Concept/Threat-Model (O15). → IC-8, AC-17
- Create `tests/test_hermes_plugin_status_bridge.py` — Statusfelder ohne Secrets, Pfad-Containment, kein neuer Netzwerk-Client, `put-config`-Grenze bleibt. → IC-8, AC-10, AC-17
- Modify `docs/api/fleet-api-reference.md` — C3-Statusfelder, `providers`-String-Liste (R17), never-writable Hermes-Sektion, #877/#958-Schnittstelle. → IC-8, AC-17
- Modify `docs/howto/hermes-plugin.md` — Preset-/`tiers_by_size`-Hinweis, C3-Opt-in-Nutzung, Grenzen. → IC-5, IC-8, AC-8, AC-17
- Create `tests/test_hermes_plugin_w2_contracts.py` — Doku-/Vertragsstrings, keine Modell-IDs/Secrets, keine neuen Fleet-Endpunkte, Determinismus. → IC-5, IC-8, AC-8, AC-17, AC-18

### Zur Laufzeit generierte Plugin-Artefakte (keine Repo-Dateien, kein `Files:`-Eigentum; Vertrag in Interfaces)

- `<plugin_dir>/agent-meta/plugin.yaml` — minimales Hermes-Manifest (`name`, `version`, `description`, `manifest_version: 2`, `requires_hermes: ">=0.23.6"`). → IC-14
- `<plugin_dir>/agent-meta/__init__.py` — Plugin-Shell `register(ctx)` mit Version-/Seam-/Manifest-Guard, Skill-/Routen-Registrierung, W1 Commands/Dashboard-Hinweis. → IC-5, IC-6, IC-10, IC-11, IC-14
- `<plugin_dir>/agent-meta/hermes-plugin-manifest.json` — JSON-Datenvertrag inkl. `files[]`, `content-hash`, `skills`, `routes`, `commands`, `flags`, `rules`, `hooks`, `mcp`, `project-config`. → IC-3
- `<plugin_dir>/agent-meta/.agent-meta-managed` — Managed-Index (POSIX-relative Pfade). → IC-2, IC-13
- `<plugin_dir>/agent-meta/roles/agent-meta-<role>/SKILL.md` und `references/persona.md` — Rollen-Skills aus `ActiveSet` + `render_standalone_agent`. → IC-6, IC-12
- W0b optional: `references/rules/<relpath>`, `references/hooks/<name>`, `references/mcp.json`, `references/project-config.json` — opt-in Datenexporte mit `sha256`-Provenance. → IC-7
- W1: `commands/…`, `dashboard/manifest.json`, `dashboard/api.py`, `references/a2a/…`, `references/subagent-permissions/…`, `references/skills/…`. → IC-3, IC-9, IC-10
- Install-Ziel: `$HERMES_HOME/plugins/agent-meta/` mit `files[]`, Manifest und `.agent-meta-install.json` (`{plugin, format-version, version, content-hash}` ohne Zeitstempel). → IC-4

## Agent-Tier je Task

| Task | Umfang | Tier | Agent |
|---|---|---|---|
| W0a-T0 | Pflicht-ADRs H1/H2/H4/H7/H8 | L | `senior-developer` |
| W0a-T1 | O19-Runbook P1–P8 mit Evidenzpfad | M | `developer` |
| W0a-T2 | O19-Evidenzausführung (Hermes-Host, Gate 2) | M | `developer` |
| W0b-T1 | Provider/PAL-Eintrag + Schema-Enum + PAL-Tests | L | `senior-developer` |
| W0b-T2 | PAL-Pin-Rebaseline über 11 Testdateien | L | `senior-developer` |
| W0b-T3 | Managed Writer, Manifest, Skills, Sync-Hooks | L | `senior-developer` |
| W0b-T4 | Plugin-Shell, Guards, Routen, `model_range` | L | `senior-developer` |
| W0b-T5 | Install-CLI + Bibliothek + Fehlerpfade | L | `senior-developer` |
| W0b-T6 | W0b-Feature-Exporte + Secret-Schutz | L | `senior-developer` |
| W0b-T7 | Legacy-ActiveSet, Fleet-Grenze, Doku | M | `developer` |
| W0b-T8 | Gesamt-Determinismus/Golden-/Sentinel-Nachweis | M | `developer` |
| W1-T1 | Commands 1:1 + Handler | L | `senior-developer` |
| W1-T2 | Dashboard-API read-only | L | `senior-developer` |
| W1-T3 | DoD/Status + Manifest-Minor `1.1.0` | L | `senior-developer` |
| W1-T4 | A2A-/Permission-Export, Bundling, W1-Flags | L | `senior-developer` |
| W1-T5 | W1-Security-Tests + Doku-Abschluss | M | `developer` |
| W2-T1 | Preset-Generator optional | M | `developer` |
| W2-T2 | `tiers_by_size` + Manifest-Minor `1.2.0` | L | `senior-developer` |
| W2-T3 | C3-Statusbrücke optional | L | `senior-developer` |
| W2-T4 | W2-Doku/Vertrag + #877/#958-Schnittstelle | M | `developer` |

---

### Task W0a-T0: Pflicht-ADRs H1/H2/H4/H7/H8 (Task 0, Gate 3)

**Agent:** senior-developer
**Files:**
- Create: `docs/adr/0016-hermes-provider-target.md`
- Create: `docs/adr/0017-hermes-thin-plugin.md`
- Create: `docs/adr/0018-hermes-fleet-speaker.md`
- Create: `docs/adr/0019-hermes-model-range-routing.md`
- Create: `docs/adr/0020-hermes-plugin-install-contract.md`
**Interfaces:** Entscheidungspunkte H1/H2/H4/H7/H8 aus Spec §4; ADR-Serie im Anschluss an 0011–0015 (MADR-minimal: Kontext, Entscheidung, Alternativen, Konsequenzen, Status). **Produces:** fünf ADRs mit Status `Accepted` (Gate 1 ist seit 2026-12-20 geschlossen); Verweise auf IC-1/IC-4/IC-5/IC-8/IC-11/IC-14 und AC-2/AC-5/AC-6/AC-7/AC-8/AC-13/AC-15/AC-17. **Consumes:** `docs/adr/0010-model-range-tier-clamp.md` (P1–P5), Spec `SPEC-hermes-plugin-provider`, Concept Rev. 6.
**Depends on:** Gate 1 (Spec + Plan `APPROVED`)
**Parallel:** PG-W0a-A (mit W0a-T1)
**Stand (2026-12-21): FERTIG — fünf ADRs `0016`–`0020` liegen vor (Status `Accepted`), Gate-3-Prüfungen aus Step 7 erfüllt. Offen ist nur Step 8 (Commit), weil dieser Stand bewusst uncommitted übergeben wird.**

- [x] Step 1: Nummern/Form gegen `docs/adr/0001`–`0014` prüfen; MADR-minimal-Felder und Status-Konvention übernehmen (ADR 0016–0020 frei; 0013 und 0014 vergeben, 0015 reserviert; `docs/adr/0009`/`0010` als Vorlagen lesen).
- [x] Step 2: ADR 0016 (H1) schreiben — Provider-Eintrag `Hermes` in `ai-providers.yaml` + drei PAL-Dateien + Schema-Enum, strikt opt-in Default `false`, PAL-Profil §6a (O14), Pin-Rebaseline-Verweis auf W0b-T1/W0b-T2.
- [x] Step 3: ADR 0017 (H2) schreiben — dünnes Plugin, JSON-Manifest als einzige Datenquelle, `register(ctx)` registriert nur, kein Rendern/Config-Lesen/YAML in Hermes-Runtime, Fail-loud-Guard IC-11/IC-14 gegen Fail-open `requires_hermes`.
- [x] Step 4: ADR 0018 (H4) schreiben — Admin-Server-Client bleibt einziger Fleet-Sprecher, `providers` nur String-Liste, `put-config` nie auf `plugins`/`hermes`/`hermes-plugin`, kein Plugin-Netzwerk-Client, C2/C3 out of MVP (C3 optional W2).
- [x] Step 5: ADR 0019 (H7) schreiben — `model_range`-Klemme aus `scripts/lib/model_resolution.py` (ADR 0010 P1–P5) auf Routen; Preset-Normalisierung, Overrides/`ignore-tiers` gewinnen; abstrakter Tier je Rolle; keine Modell-IDs; R20-Grenze; `tiers_by_size` W2.
- [x] Step 6: ADR 0020 (H8) schreiben — separater Install-Befehl `scripts/hermes_plugin_install.py` (kein Sync-Flag), Ziel `$HERMES_HOME/plugins/agent-meta`, Manifest `version`/`content-hash`/`files[]` ohne `generated-at`, Staleness/Marker, O2-Grenze, Symlink-Ablehnung auch mit `--force`, Trust explizit beim Nutzer.
- [x] Step 7: Verifikation: `grep -c '^## ' docs/adr/0016-hermes-provider-target.md docs/adr/0017-hermes-thin-plugin.md docs/adr/0018-hermes-fleet-speaker.md docs/adr/0019-hermes-model-range-routing.md docs/adr/0020-hermes-plugin-install-contract.md` liefert je Datei ≥ 4; jede Datei nennt Alternativen und Konsequenzen; `python3 scripts/doc-index-check.py --index docs/INDEX.md` nach Orchestrator-INDEX-Nachtrag ohne Finding für die fünf ADRs.
- [ ] Step 8: Commit `docs: add hermes plugin provider adrs`.

**Acceptance:** Gate 3 erfüllt: fünf ADR-Dateien 0016–0020 existieren, jede trägt genau ihren H-Entscheidungspunkt, Alternativen, Konsequenzen und Aufgabenbezug; ADR 0019 referenziert ADR 0010 P1–P5; ADR 0020 nennt O2-Grenze und Profil-Ziel; keine neue Entscheidung außerhalb der Spec.

### Task W0a-T1: O19-Runbook für die laufende-Hermes-Probe (Evidenzpfad)

**Agent:** developer
**Files:**
- Create: `docs/analysis/runbooks/hermes-o19-runtime-probe.md`
**Interfaces:** O19-Runbook (Muster `docs/analysis/evidence/2026-12-14-hermes-source-probe.md` und #860/#1577); **Produces:** Prüfpunkte P1–P8, Kommandos, erwartete Seam-/Vertrags-Antworten, Evidenz-Zielpfad `docs/analysis/evidence/2026-12-15-hermes-runtime-probe.md`, Gate-2-Abnahmekriterium (`Status: ABGESCHLOSSEN` plus alle P1–P8 mit Verdikt/Beleg). **Consumes:** Quelltext-Evidenz `docs/analysis/evidence/2026-12-14-hermes-source-probe.md:16-28`, `docs/analysis/evidence/2026-12-14-hermes-source-probe-logs/INDEX.md:32-149`; IC-4, IC-9, IC-10, IC-11, IC-14.
**Depends on:** Gate 1 (Spec + Plan `APPROVED`)
**Parallel:** PG-W0a-A (mit W0a-T0)
**Stand (2026-12-21): FERTIG — ready for O19 (Probelauf nicht ausgeführt).** Runbook `docs/analysis/runbooks/hermes-o19-runtime-probe.md` ist vollständig: P1–P8 mit Frage/Erwartung/Beleg-Slot/Pass-Fail, konkrete Kommandos je Prüfpunkt, Artefakt-Namensschema, Evidenz-Zielpfad und Gate-2-Abnahmekriterium; Statuszeile `WIP — ready for O19`. Der Probelauf selbst ist `W0a-T2` und verlangt einen Host mit laufender Hermes-Installation; alle Ergebnis-Slots sind leer, es wird keine O19-Evidenz vorweggenommen.

- [x] Step 1: Runbook-Kapitel aus dem Evidenzbericht übernehmen: Kopf (`Status: WIP` gemäß Report-Contract, Datum, Quelle/Hermes-Version, Methode), Zweck, Messmatrix, Kommandos/Belege, Nicht geprüft, Folgen für Spec/Plan.
- [x] Step 2: Prüfpunkte P1–P8 mit Frage, Setup/Kommando, erwartetem Ergebnis laut Spec, Beleg-Slot (`Datei:Zeile`/Logzitat), Pass/Fail-Kriterium schreiben: P1 Install/Trust/Copy (`$HERMES_HOME/plugins/agent-meta`, Symlink-Ablehnung, `.agent-meta-install.json`, untrusted-Hinweis); P2 `register(ctx)`/`register_skill`/`register_delegation_provider` inkl. Exception- und Load-Deadline-Verhalten; P3 `plugin.yaml`-Keys/`manifest_version: 2`/`requires_hermes: ">=0.23.6"`-Gate inkl. Fail-open-Nachweis bei `"unknown"`; P4 Fail-loud-Guard (Version `"unknown"`/zu alt/unparsebar und fehlender Seam ⇒ sichtbarer Abbruch, keine Registrierung); P5 Projekt-Plugin-Pfad `.hermes/plugins` (env-gated Project-Scan); P6 `delegation.backend`/`route_task`-Mapping auf `ROUTE_KEYS`, unbekannte Rolle ⇒ `DelegationRouteError`; P7 Staleness über `version`/`content-hash` Projekt ↔ Profil; P8 W1-Seams `register_command`/`register_cli_command` und Dashboard-Mount `/api/plugins/agent-meta/` (Auth/Origin/Profil-Scope, read-only).
- [x] Step 3: Je Prüfpunkt ein reproduzierbares Kommando/Config-Beispiel (Fixture-Plugin, Fake-Manifest, Hermes-Version) und einen Ergebnis-Slot in der Messmatrix des Zielberichts festlegen; keine erfundenen Hermes-APIs, jede Aussage mit `[Q]`-Anker aus der Quelltext-Probe oder als `[R-O19]`-offen markieren.
- [x] Step 4: Abschnitt „Gate-2-Schließung" schreiben: Evidenzdatei `docs/analysis/evidence/2026-12-15-hermes-runtime-probe.md` mit `Status: ABGESCHLOSSEN`, alle P1–P8 beantwortet, Abweichungen als Korrekturliste; Abweichung ohne Korrektur blockiert W0b-Start.
- [x] Step 5: Verifikation: `grep -nE "P[1-8]" docs/analysis/runbooks/hermes-o19-runtime-probe.md` findet je Prüfpunkt genau eine Messmatrix-Zeile und einen Ergebnis-Slot; `grep -n "2026-12-15-hermes-runtime-probe.md"` findet den Evidenzpfad; `grep -n "ABGESCHLOSSEN"` findet das Gate-2-Kriterium.
- [ ] Step 6: Commit `docs: add hermes runtime probe runbook for o19`.

**Acceptance:** Runbook-Datei existiert, enthält P1–P8 mit Kommandos, Erwartung, Beleg-Slot, Evidenz-Zielpfad und Gate-2-Abnahmekriterium; Quelltext-Anker sind zitiert; kein Prüfpunkt verlangt eine unbelegte Hermes-API.

### Task W0a-T2: O19-Evidenz in laufender Hermes-Installation (Gate-2-Ausführung)

**Agent:** developer
**Files:**
- Create: `docs/analysis/evidence/2026-12-15-hermes-runtime-probe.md`
**Interfaces:** O19-Runbook aus W0a-T1 (P1–P8); **Produces:** Evidenzbericht mit Gate-2-Status (`ABGESCHLOSSEN` oder `TEILWEISE` mit Freigabe-Satz), Messmatrix je P1–P8, Kommandos/Belege, Nicht geprüft, Folgen/Korrekturliste; bestätigt oder korrigiert alle `[R-O19]`-Punkte für IC-4/IC-9/IC-10/IC-11/IC-14. **Consumes:** laufende Hermes-Installation (Version ≥ 0.23.6) auf dem Ausführungshost; Runbook `docs/analysis/runbooks/hermes-o19-runtime-probe.md`; Quelltext-Evidenz `docs/analysis/evidence/2026-12-14-hermes-source-probe.md`.
**Depends on:** W0a-T1
**Parallel:** -
**Stand (2026-12-21): AUSGEFÜHRT — `Status: TEILWEISE`, „W0b-Freigabe: ja" (Hermes 1.0.6, Docker, `bfc3c81c`).** P1–P8 vollständig beantwortet, Korrekturliste K1–K10; die „Nicht geprüft"-Punkte (Gateway-Load, echter Dashboard-Port/Cookie-Origin, `isolation: host`, Katalog-Install) sind bewusst keine O19-Gate-Blocker für W0b, blockieren aber W1.

- [ ] Step 1: Runbook auf einem Host mit laufender Hermes-Installation ausführen; Phase, Hermes-Version (`running_hermes_version()`/`install-stamp.json`), Datum und Kommandos protokollieren.
- [ ] Step 2: P1–P8 je mit Befund, Belegzitat (`Datei:Zeile` der laufenden Installation oder Logzeile) und Verdikt `bestätigt`/`korrigiert` in die Messmatrix eintragen; P3 zusätzlich mit Nachweis des Fail-open-Verhaltens (`"unknown"` passiert das Gate) und P4 mit Nachweis des laufenden Abbruchs.
- [ ] Step 3: „Nicht geprüft"-Liste mit konkreten Lücken schreiben; jede Abweichung von Spec/Plan als Korrekturpunkt mit betroffener IC/AC-Nummer und Aufgabenfolge aufführen.
- [ ] Step 4: Abschnitt „Gate-2-Status" mit `Status: ABGESCHLOSSEN` und Satz „W0b-Freigabe: ja/nein" schreiben; bei offenen blockierenden Abweichungen bleibt der Status `TEILWEISE` und Gate 2 offen.
- [ ] Step 5: Verifikation: `grep -c "bestätigt\|korrigiert"` deckt P1–P8 ab; `head -5` zeigt `Status: ABGESCHLOSSEN`; `python3 scripts/doc-index-check.py --index docs/INDEX.md` nach Orchestrator-INDEX-Nachtrag ohne Finding.
- [ ] Step 6: Commit `docs: record hermes runtime probe evidence`.

**Acceptance:** Gate-2-Ausführung belegt: Evidenzdatei existiert mit Gate-2-Status (`ABGESCHLOSSEN` oder begründetem `TEILWEISE` inkl. Freigabe-Satz), P1–P8 vollständig beantwortet, Fail-open-Verhalten und Fail-loud-Guard belegt, Hermes-Version und Host/Datum dokumentiert; jede Abweichung hat einen Korrekturpunkt oder ein explizites „keine Abweichung".

### Task W0b-T1: Provider-Registry/PAL-Eintrag `Hermes` und Schema-Enum (IC-1)

**Agent:** senior-developer
**Files:**
- Modify: `config/ai-providers.yaml`
- Modify: `config/provider-capabilities.yaml`
- Modify: `config/provider-bootstrap.yaml`
- Modify: `config/delegation-syntax.yaml`
- Modify: `config/project-config.schema.json`
- Create: `tests/test_hermes_provider_pal.py`
**Interfaces:** IC-1. **Produces:** `providers.Hermes` (`agents_dir: .hermes/agents` -- generische Writer-Koordinate AUSSERHALB des managed Plugin-Baums, Review W0b F2; `agent_ext: ".md"`, `surface-version: "v1"`, `agent-discovery: false`, `model-format: "{model}"`, `agent-transform` mit `tools-format`, `tool-name-map: {}`, `reject-fields: []`, `plugin_dir: .hermes/plugins`, `has_rules/has_hooks/has_commands/has_settings: false`, `capabilities: []`, `rules_read_channels: []`, `roster_in_harness: false`, `surface_verified_state` alle `UNVERIFIED`); `capabilities.Hermes` mit §6a-Providerwerten, IC-09-Pflichtkeys, `runtime_model_override`, `topology_support`/`topology_degrade`/`orchestrator_instances`/`topology_verified_state` (`UNVERIFIED`), Opt-in-Flags `hermes-plugin-export`, `hermes-plugin-skills`, `hermes-plugin-routes`, `hermes-plugin-rules`, `hermes-plugin-hooks`, `hermes-plugin-mcp`, `hermes-plugin-project-config` sowie allen Mechanics-/Opt-in-Flags der Bestandstests strikt bool `false`; `bootstrap.Hermes` (`mechanism: "file-based"`, `action: "none"`, `marker_id: "Hermes"`, `context_file: null`, `instructions_mode: "static"`); `delegation_syntax.Hermes` vollständige `pipeline_notation` mit sequentiellem `parallel_start`/`fanout_start`/`fanout`, `bootstrap: "file-based"`, `tool_preamble: "false"`, `auto_parallel: false`, `parallel_pattern`, `handoff`; Schema-Enum `Hermes` in `ai-provider`, `default-provider`, `ai-providers.items`. **Consumes:** ADR 0016/0019 (W0a-T0), O19-Evidenz (W0a-T2), §6a-Werte, `scripts/lib/providers.py::provider_capability_flag_enabled` (strikt bool).
**Depends on:** W0a-T0, W0a-T2 (Gate 2 + Gate 3)
**Parallel:** -

- [ ] Step 1: `tests/test_hermes_provider_pal.py` rot schreiben: Hermes-Key in `ai-providers.yaml` und allen drei PAL-Dateien; exakte §6a-Werte; alle IC-09-Keys vorhanden/typkorrekt; Topologie-Strukturen exakt; Opt-in- und Mechanics-Flags strikt bool `false`; `plugin_dir == ".hermes/plugins"`; `agents_dir == ".hermes/agents"` und nicht unter `<plugin_dir>/agent-meta`; `skills_discovery_dirs == [".hermes/plugins/agent-meta/roles"]`; keine Modell-ID-Muster `^[a-z]+-[0-9]` und keine Provider-Modellnamen im Hermes-Block; Schema-Enum `Hermes` in allen drei Schema-Knoten; `surface_verified_state` und `topology_verified_state` nur `UNVERIFIED`.
- [ ] Step 2: `config/ai-providers.yaml` um `providers.Hermes` nach IC-1 ergänzen (ohne Modell-IDs, ohne neuen Top-Level-Key).
- [ ] Step 3: `config/provider-capabilities.yaml` um `capabilities.Hermes` nach §6a ergänzen: Providerwerte, IC-09-Keys, Topologie-Strukturen, `hermes-plugin-*`-Flags `false`, alle Mechanics-/Opt-in-Flags aus §6a explizit `false`.
- [ ] Step 4: `config/provider-bootstrap.yaml` um `bootstrap.Hermes` und `config/delegation-syntax.yaml` um `delegation_syntax.Hermes` (vollständige Notation, sequentielle Parallel-/Fanout-Formulierung, keine Modell-IDs) ergänzen.
- [ ] Step 5: Schema-Enums über die bestehende Funktion regenerieren: `python3 -c "import sys; from pathlib import Path; sys.path.insert(0, 'scripts'); from lib.schema import update_providers_enum; update_providers_enum(Path('.'))"`; `config/project-config.schema.json` wird aktualisiert (3 Enum-Knoten).
- [ ] Step 6: `python3 -m pytest tests/test_hermes_provider_pal.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün; bestehende Pin-Tests dürfen bis W0b-T2 rot sein und werden dort re-baselined; `python3 scripts/sync.py --validate` → rc 0.
- [ ] Step 7: Commit `feat: register Hermes provider pal profile`.

**Acceptance:** AC-2 (PAL-Keys/§6a-Werte/IC-09 vollständig), AC-3 (Registry akzeptiert Hermes, Schema-Enum enthält Hermes, Invarianten-Pin-Rebaseline in W0b-T2), AC-8 (kein Modell-ID-Muster in Hermes-PAL).

### Task W0b-T2: PAL-Pin-Rebaseline und Test-Inventar (eigener Slice)

**Agent:** senior-developer
**Files:**
- Modify: `tests/test_capability_keys_ic09.py`
- Modify: `tests/conftest.py`
- Modify: `tests/test_provider_three_file_invariant.py`
- Modify: `tests/test_provider_agnostic_dispatch.py`
- Modify: `tests/test_provider_config_contracts.py`
- Modify: `tests/test_subagent_controls.py`
- Modify: `tests/test_subagent_lifecycle_hooks.py`
- Modify: `tests/test_claude_hook_mechanics.py`
- Modify: `tests/test_topology_capability_invariant.py`
- Modify: `tests/test_topology_probe_evidence.py`
- Modify: `tests/test_ask_user_capability.py`
**Interfaces:** IC-1, AC-2, AC-16. **Produces:** re-baselinede Provider-Pins über genau die folgenden realen Testdateien: `tests/test_capability_keys_ic09.py` (IC-09-Keys `:75-78`; `test_roster_in_harness_spec_values` `:114-132` erwartet `"Hermes": False`), `tests/conftest.py:50-78` (`ALL_PROVIDERS` über `registered_provider_names`, enthält Hermes; 10 Provider), `tests/test_provider_three_file_invariant.py:37-41,71-92,104-179` (AC-15/24/25), `tests/test_provider_agnostic_dispatch.py:570-608,683-704` (`commands`, `runtime_gate`, `route_intent_tool`, `runtime_model_override`), `tests/test_provider_config_contracts.py:107-160` (`surface-version`, `agent-discovery`, `model-format`, `agent-transform`), `tests/test_subagent_controls.py:91-101` (fünf Flags `false`), `tests/test_subagent_lifecycle_hooks.py:85-96` (drei Lifecycle-Hooks `false`), `tests/test_claude_hook_mechanics.py:198-207` (Mechanics-Flags `false`), `tests/test_topology_capability_invariant.py:55-56,251-283` (40→44 Zellen, `_PRE_P0_UNVERIFIED` 15→19, per-axis UNVERIFIED primary 2→3/subagent 0→1/hybrid 9→10), `tests/test_topology_probe_evidence.py:58-95,474-508` (`PRE_P0_BASELINE` plus vier Hermes-Zellen `false|UNVERIFIED`, Provider 9→10, Einträge 36→40, Basis `25/15`→`25/19`, Matrix 40→44, `upgrade_n`-Grenze 15→19), `tests/test_ask_user_capability.py:20-24` (`_PROVIDERS` um Hermes erweitern, `ask_user_tool: false`). **Consumes:** PAL-Eintrag aus W0b-T1; `_roster_in_harness`-erwarteter Dict.
**Depends on:** W0b-T1
**Parallel:** PG-W0b-A (mit W0b-T3)

- [ ] Step 1: Pin-Inventar rot erheben: `python3 -m pytest tests/test_capability_keys_ic09.py tests/test_provider_three_file_invariant.py tests/test_provider_agnostic_dispatch.py tests/test_provider_config_contracts.py tests/test_subagent_controls.py tests/test_subagent_lifecycle_hooks.py tests/test_claude_hook_mechanics.py tests/test_topology_capability_invariant.py tests/test_topology_probe_evidence.py tests/test_ask_user_capability.py -q --basetemp=/var/tmp/agent-meta-pytest` und rote Liste vor Rebaseline festhalten.
- [ ] Step 2: `tests/test_capability_keys_ic09.py` — `test_roster_in_harness_spec_values` (`:114-132`) explizit um `"Hermes": False` erweitern; Docstring-Hinweis auf zehn Provider; IC-09-Key-Tests laufen über `_PROVIDERS = sorted(_CAPS)` und decken Hermes ab.
- [ ] Step 3: `tests/test_topology_probe_evidence.py` — `PRE_P0_BASELINE` um `("Hermes","primary")`/`("Hermes","subagent")`/`("Hermes","hybrid")`/`("Hermes","multiple")` mit `(False,"UNVERIFIED")` erweitern; `test_ac16_counts_are_measured_from_the_capability_data` (`:474-508`) auf `len(caps) == len(registered_providers()) == 10`, `len(PRE_P0_BASELINE) == 40`, Basis `(25,19)`, Matrix `44`, `upgrade_n <= 19` anpassen; `test_every_support_yes_cell_passes_the_three_condition_gate` bleibt bei 17 support-yes-Zellen.
- [ ] Step 4: `tests/test_topology_capability_invariant.py` — `_PRE_P0_UNVERIFIED` 15→19; Zellzahl 40→44 in `test_ac16_matrix_count_is_measured_not_asserted`; per-axis-Split `primary: 2→3`, `subagent: 0→1`, `hybrid: 9→10` und `multiple`-UNVERIFIED-Zähler um eins erhöhen; alle übrigen AC-13/15-Invarianten unverändert lassen.
- [ ] Step 5: `tests/test_ask_user_capability.py` — feste `_PROVIDERS`-Liste um `"Hermes"` erweitern; `tests/conftest.py` keiner Codeänderung bedürfen (`ALL_PROVIDERS` liest Registry), aber per Lauf belegen (`ALL_PROVIDERS` enthält `"Hermes"` und hat Länge 10); in `tests/test_provider_agnostic_dispatch.py`, `tests/test_provider_config_contracts.py`, `tests/test_provider_three_file_invariant.py`, `tests/test_subagent_controls.py`, `tests/test_subagent_lifecycle_hooks.py`, `tests/test_claude_hook_mechanics.py` nur dort re-baselinen, wo ein Pin/eine Zählung bricht; keine Testabschwächung.
- [ ] Step 6: Grep nach weiteren gepinnten Provider-Dicts/Listen: `grep -rn "KimiCode" tests/ | grep -v "test_context_budgets.py"` und jeden Treffer mit festem 9-Provider-Pin entweder re-baselinen oder mit Begründung unverändert lassen.
- [ ] Step 7: Alle elf Testdateien + conftest-Lauf: `python3 -m pytest tests/test_capability_keys_ic09.py tests/test_provider_three_file_invariant.py tests/test_provider_agnostic_dispatch.py tests/test_provider_config_contracts.py tests/test_subagent_controls.py tests/test_subagent_lifecycle_hooks.py tests/test_claude_hook_mechanics.py tests/test_topology_capability_invariant.py tests/test_topology_probe_evidence.py tests/test_ask_user_capability.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 8: Commit `test: rebaseline provider pins for Hermes`.

**Acceptance:** AC-2 vollständig: alle genannten Testdateien grün; `test_roster_in_harness_spec_values` enthält `Hermes: False`; `ALL_PROVIDERS` liefert 10 Provider inkl. Hermes; Topologie-Snapshots 44 Zellen = 25 derived / 19 UNVERIFIED, `PRE_P0_BASELINE` 40 Einträge, Provider 10; drei-PAL-Invariant und AC-15/24/25 grün.

### Task W0b-T3: Managed Writer, Manifest, Rollen-Skills, Sync-Hooks (IC-2/3/6/12/13)

**Agent:** senior-developer
**Files:**
- Create: `scripts/lib/hermes_plugin.py`
- Modify: `scripts/lib/sync_pipeline.py`
- Modify: `scripts/lib/cli_commands.py`
- Create: `tests/test_hermes_plugin_export.py`
- Create: `tests/test_hermes_w0b_writer_isolation.py` (Review W0b F1/F2/F3/F5: Fremd-Writer-Schutz, Plugin-Baum-Eigentum im vollen Sync, `context_file: null`, Symlink-Containment)
**Interfaces:** IC-2, IC-3, IC-6, IC-12, IC-13. **Produces:** Konstanten `HERMES_PLUGIN_NAME = "agent-meta"`, `CAPABILITY_EXPORT = "hermes-plugin-export"`, `CAPABILITY_SKILLS = "hermes-plugin-skills"`, `CAPABILITY_ROUTES = "hermes-plugin-routes"`, `CAPABILITY_RULES = "hermes-plugin-rules"`, `CAPABILITY_HOOKS = "hermes-plugin-hooks"`, `CAPABILITY_MCP = "hermes-plugin-mcp"`, `CAPABILITY_PROJECT_CONFIG = "hermes-plugin-project-config"`, `CAPABILITY_COMMANDS = "hermes-plugin-commands"`, `CAPABILITY_DASHBOARD = "hermes-plugin-dashboard"`, `PLUGIN_MANIFEST_NAME = "hermes-plugin-manifest.json"`, `MANAGED_INDEX_NAME = ".agent-meta-managed"`; `@dataclass(frozen=True) class HermesRoute(role: str, tier: str, description: str, keywords: tuple[str, ...])`; `desired_hermes_plugin_files(project_root: Path, config: dict, provider_config: dict, capabilities: dict | None, *, agent_meta_root: Path, active_set: ActiveSet, log: SyncLog | None = None) -> dict[str, bytes]`; `sync_hermes_plugin(project_root: Path, config: dict, provider_config: dict, capabilities: dict | None, log: SyncLog, dry_run: bool, *, agent_meta_root: Path, active_set: ActiveSet) -> None`; `build_hermes_manifest(config: dict, *, agent_meta_root: Path, files: dict[str, bytes], skills: list[dict], routes: list[dict], flags: dict, commands: list[dict], rules: list[dict], hooks: list[dict], mcp: list[dict], project_config: dict | None) -> dict` mit `format: "agent-meta-hermes-plugin"`, `format-version: "1.0.0"`, `name: "agent-meta"`, `version`, `agent-meta-version`, `requires_hermes: ">=0.23.6"`, `content-hash` (canonical JSON sha256), `files[]` (sortiert, `path`/`sha256`/`bytes`, ohne Manifest selbst, ohne `generated-at`), `skills`, `routes`, `commands: []`, `flags`, `rules: []`, `hooks: []`, `mcp: []`, `project-config: null`; `plugin.yaml`-Inhalt minimal; Basis-Shell `__init__.py` mit `def register(ctx) -> None`; Rollen-Skills `roles/agent-meta-<role>/SKILL.md` (`name: agent-meta-<role>`, `metadata.hermes.*`, Verweis `references/persona.md`) und `references/persona.md` aus `render_standalone_agent(role, agent_meta_root)`; Rollenmenge ausschließlich `active_set`; Hookpoint in `sync_pipeline.py` nach `sync_plugin_export` und im Test-Repo-Pfad `cli_commands.py` mit signaturgleichem Aufruf. Reconcile nach `scripts/lib/plugin_export.py:404-565`: `.agent-meta-managed`-Index, `safe_path`, `write_atomic`, `is_unchanged`, Prune leerer Verzeichnisse bis `<plugin_dir>/agent-meta`, Rollback bei Master-Flag aus, Projektdateien unangetastet mit Warnung, `dry_run` ohne Schreib-/Löschoperation, Escape-Einträge übersprungen/gewarnt, **Ownership-Gate für den Leftover-Rollback** (Index muss `plugin.yaml`/`hermes-plugin-manifest.json` listen, Review W0b F1), **Symlink-Einträge im Index/Zielpfad übersprungen und gewarnt** (`plugin_rel_path` auf dem unaufgelösten Pfad statt `safe_path`, Review W0b F5), inert-Warnung für Komponenten-Flags ohne Master. **Consumes:** IC-1-PAL-Flags (W0b-T1), `scripts/lib/active_set.py::compute_active_set`/`ActiveSet`, `scripts/lib/standalone.py::render_standalone_agent`, `scripts/lib/io.py` (`safe_path`, `write_atomic`, `is_unchanged`), `scripts/lib/providers.py::provider_capability_flag_enabled`, `scripts/lib/plugin_export.py` als Muster; ADR 0017/0020 (W0a-T0).
**Depends on:** W0b-T1
**Parallel:** PG-W0b-A (mit W0b-T2)

- [ ] Step 1: `tests/test_hermes_plugin_export.py` rot schreiben: Master-Flag aus ⇒ `desired_hermes_plugin_files` leer, kein `<project_root>/.hermes/plugins`-Verzeichnis; Flag an ⇒ exakte Dateimenge (`plugin.yaml`, `__init__.py`, `hermes-plugin-manifest.json`, `.agent-meta-managed`, `roles/agent-meta-<role>/SKILL.md`, `roles/agent-meta-<role>/references/persona.md`), Manifest-Schema/`files[]`/Hash/`content-hash` ohne `generated-at`, `files[]` sortiert, je Eintrag `sha256`/`bytes`; zweiter Lauf byte-identisch; `.agent-meta-managed` listet genau die verwalteten Dateien; Rolle entfällt ⇒ Datei gelöscht + leere Verzeichnisse gepruned; projekt-eigene Datei bleibt mit Warnung; `dry_run` schreibt/löscht nichts; Flag aus ⇒ Rollback nur indexierter Dateien/Index, kein Restverzeichnis, zweiter Lauf No-op; `plugin_dir`-Escape ⇒ Warnung ohne Schreiben; Symlink-Eintrag im Index übersprungen/gewarnt.
- [ ] Step 2: Rollen-Skill-/ActiveSet-/Dual-Render-Tests rot schreiben: inaktive Rolle fehlt in Skills; `SKILL.md`-Frontmatter `name`/`description`/`metadata.hermes.*`; `references/persona.md` byte-gleich zu `render_standalone_agent` für identische Rolle ohne Plugin-Flags; `hermes-plugin-skills` ohne Master inert + Warnung; `standalone/agents/**`-Golden bleibt unberührt.
- [ ] Step 3: `scripts/lib/hermes_plugin.py` implementieren (`desired_hermes_plugin_files`, `build_hermes_manifest`, `sync_hermes_plugin`, Reconcile/Index/Prune/Rollback, Skill-Rendering über `render_standalone_agent`, `safe_path`/`write_atomic`/`is_unchanged`); `__init__.py`-Basis-Shell mit `register(ctx)`-Rumpf wird Teil der Desired-Files (Guard-/Routen-Inhalt folgt in W0b-T4, Dateimenge bleibt stabil).
- [ ] Step 4: `scripts/lib/sync_pipeline.py` an `:1972-1980` nach `sync_plugin_export` um `sync_hermes_plugin(project_root, config, pc, caps, log, args.dry_run, agent_meta_root=agent_meta_root, active_set=active_set)` ergänzen; `scripts/lib/cli_commands.py` im Test-Repo-Pfad `:472-478` denselben Aufruf mit `test_repo_path`/`dry_run` ergänzen; kein Provider-Name-Branch, nur Capability-Flags im Writer.
- [ ] Step 5: `python3 -m pytest tests/test_hermes_plugin_export.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/sync.py --dry-run` ohne Hermes-Opt-in byte-stabil (keine Aktion unter `.hermes/`).
- [ ] Step 6: Commit `feat: add managed hermes plugin writer`.

**Acceptance:** AC-1 (Opt-out keine Datei/keine Verzeichnis), AC-4 (Reconcile/Prune/Rollback/Dry-Run/Projektdateischutz), AC-5 (Manifest `content-hash` und `files[]`), AC-9 (Skills nur aus `ActiveSet`), AC-16 (Skill-Name/Persona-Dual-Render und Golden unverändert), AC-18 (Byte-Determinismus im Writer).

### Task W0b-T4: Plugin-Shell, Delegation-Routen, `model_range`-Klemme, Fail-loud-Guards (IC-5/11/14)

**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/hermes_plugin.py`
- Create: `tests/test_hermes_plugin_shell.py`
**Interfaces:** IC-5, IC-11, IC-14. **Produces:** `resolve_hermes_route_tier(role: str, config: dict, agent_meta_root: Path, log: SyncLog | None = None) -> str` (abstrakter Tier aus `role-defaults`/Export-Tier, `model_range`-Klemme nach ADR 0010 P1–P5 inkl. Preset-Normalisierung, Overrides/`ignore-tiers` gewinnen, unbekannt/leer ⇒ `SyncError`, kein Modell-ID-Wert); Manifest-`routes` je aktiver Rolle genau ein Tier aus `nano|fast|balanced|powerful|max`; generated `plugin.yaml` exakt `name: agent-meta`, `version: <agent-meta-Version>`, `description: "agent-meta Hermes plugin (managed; thin registration shell)"`, `manifest_version: 2`, `requires_hermes: ">=0.23.6"` (**kein** `plugin_dir` — O19 K7, in 1.0.6 ignoriert/gewarnt); generated `__init__.py`: `class HermesPluginGuardError(RuntimeError)`, `def _hermes_version_ok(raw) -> bool` (`M.m.p`, optional führendes `v`, Vergleich `(0,23,6)`; `"unknown"`/leer/Nicht-String/unparsebar ⇒ `False`), `class AgentMetaDelegationProvider`, `def register(ctx) -> None` mit Reihenfolge Version-Guard → Seam-Guard (`ctx.register_skill`, `ctx.register_delegation_provider`; bei Commands zusätzlich `register_command`/`register_cli_command`) → Manifest-Guard (`format`, Major-Version `1`, `name == "agent-meta"`, Pflichtfelder, `files[]`-Hashes, `content-hash`, Pfad-Containment) → **Marker-/Staleness-Guard** (`.agent-meta-install.json` gegen `content-hash`/`version`, wenn vorhanden; O19 K5) → Einzelregistrierung in je eigenem `try/except` ohne Teilregistrierung; **Versionsquelle** `hermes_cli.plugins_manifest.running_hermes_version()` mit Fallback `hermes_cli.version_info.get_version_info().base_version` (O19 K1; private-Core-Import-Warnung von `hermes plugins validate` als bekannte Admission-Notiz dokumentiert); **Symlink-Containment auf dem unaufgelösten Pfad** (jede Komponente `is_symlink()` vor `resolve()`, auch Links, die im Root bleiben — O19 K3); `route_task(task, config) -> dict` (liest nur geprüftes Manifest, unbekannte Rolle/Route ⇒ `DelegationRouteError`, Antwort nur Rolle/Tier/Beschreibung, keine Modell-IDs/Keys/URLs); jede Skill-Registrierung über `ctx.register_skill(name, plugin_root / rel_path, description)` mit vorheriger Pfadprüfung; Manifest-Pfadvollständigkeit gegen IC-13. **Consumes:** Writer/Manifest/Shell-Basis aus W0b-T3, `scripts/lib/model_resolution.py:517-532,584-623`, `scripts/lib/hermes_export.py:130-133` (Tier-Vokabular), ADR 0019 (W0a-T0); Hermes-Seams `[Q]` aus Evidenz (`plugins_loader.py:743-748`, `plugins_content.py:32-67`, `plugins_context.py:974-975`, `agent/delegation_provider.py:45-125`); **O19-Evidenz P2/P3/P4/P7** (`docs/analysis/evidence/2026-12-15-hermes-runtime-probe.md`).
**Depends on:** W0b-T3
**Parallel:** -

- [ ] Step 1: `tests/test_hermes_plugin_shell.py` rot schreiben (Fake-`ctx`, Fixture-Manifest, dynamischer Import des generierten `__init__.py` aus Fixture-Projekt): `register(ctx)` wirft `HermesPluginGuardError` und ruft kein `register_*` bei Version `"unknown"`, `"0.23.5"`, leer, unparsebar sowie bei fehlendem `ctx.register_skill`/`ctx.register_delegation_provider`; Version `"v0.23.6"`/`"0.23.6"` plus Seams registriert Skills und Routen; fehlendes/inkompatibles Manifest (`format` anders, Major `2`), Hash-Mismatch, `files[]` mit `../x`, absolutem Pfad, Backslash oder Symlink-Escape ⇒ fail-closed ohne Registrierung; doppelte `path`/`name` ⇒ Manifest ungültig; `route_task` unbekannte Rolle ⇒ `DelegationRouteError`; Antwort enthält keine Modell-ID-Muster/Keys/URLs.
- [ ] Step 2: `resolve_hermes_route_tier`-Tests rot: `model_range`-Klemme inkl. Preset-Normalisierung, `tier-overrides`/`ignore-tiers`-Vorrang, genau ein Tier je Rolle, unbekannte Rolle ⇒ `SyncError`, keine Modell-ID im Manifest/Routenfeld.
- [ ] Step 3: `scripts/lib/hermes_plugin.py` um `resolve_hermes_route_tier`, Routen-Manifestbefüllung, `plugin.yaml`-Minimalinhalt und generierten Shell-Code erweitern; Manifest-`routes` aus `ActiveSet`-Rollen speisen; keine Modell-IDs.
- [ ] Step 4: Guard-/Fehlerpfade vollständig implementieren (Version, Seams, Manifest/Pfad/Hash, Failure-Isolation); jede Registrierung einzeln kapseln, Fehler loggen und keine Teilregistrierung hinterlassen; kein Schreiben/Netzwerk/Templatezugriff in `register(ctx)`.
- [ ] Step 5: `python3 -m pytest tests/test_hermes_plugin_shell.py tests/test_hermes_plugin_export.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün; Manifest-Leak-Grep auf Modell-ID-Muster `^[a-z]+-[0-9]` in generierten Dateien leer.
- [ ] Step 6: Commit `feat: add hermes plugin shell guards and routes`.

**Acceptance:** AC-7 (Fail-loud vor jeder Registrierung, kein Fallback, fail-closed Manifest), AC-8 (`model_range`-Klemme, ein Tier je Rolle, keine Modell-IDs, `DelegationRouteError`), AC-15 (Plugin-Validator/Pfad-Containment), AC-16 (Skill-Registrierung über `register_skill`), AC-18 (deterministischer Manifestinhalt).
**O19-Nachtrag (Rev. 5, K1/K3/K5/K8):** Version über `hermes_cli.plugins_manifest.running_hermes_version()` mit Fallback `get_version_info().base_version` (K1; `hermes_cli.version_info` hat die Funktion **nicht**), Marker-Staleness gegen `.agent-meta-install.json` als Pflichtprüfung wenn vorhanden (K5), Symlink-Komponentenprüfung auf dem unaufgelösten Pfad (K3), Load-Deadline-Framing: „sichtbarer Abbruch" = Abbruch der Plugin-Registrierung, Hermes-Start läuft weiter (K8). Tests: `tests/test_hermes_plugin_shell.py::test_running_version_falls_back_to_get_version_info_base_version`, `::test_symlinked_file_inside_root_is_rejected_despite_matching_hash`, `::test_stale_install_marker_fails_closed`.

### Task W0b-T5: Separater Install-Befehl ins Hermes-Profil (IC-4)

**Agent:** senior-developer
**Files:**
- Create: `scripts/hermes_plugin_install.py`
- Create: `scripts/lib/hermes_plugin_install.py`
- Create: `tests/test_hermes_plugin_install.py`
**Interfaces:** IC-4, IC-13. **Produces:** CLI `python3 scripts/hermes_plugin_install.py --config .meta-config/project.yaml [--hermes-home DIR] [--dry-run] [--force] [--json]`; `@dataclass(frozen=True) class HermesInstallRef(project_root: Path, plugin_root: Path, hermes_home: Path, target: Path, manifest_path: Path)`; `@dataclass(frozen=True) class InstallResult(status: str, content_hash: str, copied: tuple[str, ...], removed: tuple[str, ...], message: str)`; `install_hermes_plugin(ref: HermesInstallRef, *, dry_run: bool = False, force: bool = False, log: SyncLog | None = None) -> InstallResult`; Statuswerte `installed|updated|unchanged|would-install|would-update`; Zielauflösung `--hermes-home` > `$HERMES_HOME` > `$HOME/.hermes`, Ziel `hermes_home/plugins/agent-meta`; Kopie ausschließlich `files[]` + Manifest, Hash-Prüfung je Datei nach Kopie, `.agent-meta-install.json` (`{plugin, format-version, version, content-hash}`, kein Zeitstempel), keine Symlinks, Fremdschutz ohne gültigen Marker rc 1 (nur `--force` erlaubt Übernahme mit Warnung), Ziel-Symlink/Symlink-Komponente rc 1 auch mit `--force`, Entfernen alter `files[]`-Dateien bei Update, stderr-Trust-Hinweis, keine Hermes-Config-Schreibzugriffe, kein Render. **Consumes:** Manifest/Writer aus W0b-T3, Guard-/Validierungslogik aus W0b-T4 (Manifest-Format/Hash/Pfad), `scripts/hermes_export.py:688-747` CLI-Muster, `scripts/lib/io.py::safe_path`; O19-Evidenz (W0a-T2).
**Depends on:** W0b-T4
**Parallel:** PG-W0b-B (mit W0b-T6)

- [ ] Step 1: `tests/test_hermes_plugin_install.py` rot schreiben: Projekt-Plugin bauen (Fixture) und in temporäres Hermes-Home installieren ⇒ target enthält genau `files[]` + Manifest + `.agent-meta-install.json`, jede Datei mit gelistetem `sha256`; zweiter Lauf `unchanged` ohne Schreiboperation; `--dry-run` meldet `would-install`/`would-update` ohne Schreiben/Löschen; geänderter `content-hash` ⇒ `updated` mit Entfernen nicht mehr gelisteter Dateien; Ziel-Datei verändert/Hash-Mismatch ⇒ rc 1; Marker fehlt/fremder Ordner ohne `--force` ⇒ rc 1, mit `--force` Übernahme mit Warnung; Ziel-Symlink auch mit `--force` rc 1; `files[]` mit `../x`, absolutem Pfad/Backslash ⇒ rc 1; fehlendes Projekt-Manifest, Master-Flag aus, nicht existentes `--hermes-home` ⇒ rc 1 mit klarer secret-freier Meldung; stderr enthält Trust-Hinweis; Kopierfehler/Rollback lässt Ziel unverändert.
- [ ] Step 2: `scripts/lib/hermes_plugin_install.py` implementieren (Ref/Result, Zielauflösung, Manifest-Validierung, Hash-Prüfung, Marker-/Fremdschutz, Symlink-Ablehnung, deterministische Kopie, Rollback, kein `sync.py`-Import).
- [ ] Step 3: `scripts/hermes_plugin_install.py` als CLI mit `main(argv: list[str] | None = None) -> int` implementieren (`--config`, `--hermes-home`, `--dry-run`, `--force`, `--json`; stderr-Trust-Hinweis; rc 1 bei allen Fehlerpfaden; keine Secrets/Pfade mit `~` in Meldungen außer dem Zielargument).
- [ ] Step 4: `python3 -m pytest tests/test_hermes_plugin_install.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün; Import-Guard-Test belegen: `scripts/lib/hermes_plugin.py` und `scripts/lib/sync_pipeline.py` importieren `hermes_plugin_install` nicht (`grep -n "hermes_plugin_install"` leer).
- [ ] Step 5: Commit `feat: add hermes plugin install command`.

**Acceptance:** AC-5 (Install idempotent/Hash-Check/Update/Staleness), AC-6 (alle Fehlerpfade rc 1, Symlink auch mit `--force` abgelehnt, Trust-Hinweis stderr), AC-13 (nur Install-Befehl berührt `$HERMES_HOME`, kein Sync-Import), AC-15 (Pfad-Containment/Symlink auf Install-Seite), AC-18 (Install-Determinismus/Marker unverändert).
**O19-Nachtrag (Rev. 5, K2/K3/K5):** Hermes' Marker heißt `.install-metadata.json` und ist **nicht** unser Marker; `.agent-meta-install.json` bleibt agent-meta-eigen und einzige Staleness-Quelle (K2/K5). Symlink-/realpath-Containment gilt beidseitig und für **jede** Pfadkomponente (inkl. `$HERMES_HOME`-Eltern und Quellbaum), `--force` hebt es nicht auf (K3). Tests: `tests/test_hermes_plugin_install.py::test_symlinked_hermes_home_parent_is_rejected`, `::test_symlinked_component_inside_target_is_rejected`, `::test_symlinked_source_file_is_rejected`.

### Task W0b-T6: W0b-Datenexporte Rules, Hooks, MCP-Config, Projekt-Config (IC-7)

**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/hermes_plugin.py`
- Create: `tests/test_hermes_plugin_features.py`
**Interfaces:** IC-7, IC-3. **Produces:** Flags `hermes-plugin-rules`, `hermes-plugin-hooks`, `hermes-plugin-mcp`, `hermes-plugin-project-config` (strikt bool, Default `false`, inert ohne Master mit Warnung); Rules: `references/rules/<relpath>` + Manifest `rules[]` `{name, path, sha256, source}` aus aktiven Framework-/Projekt-Rules (gleiche Quellen wie `sync_rules`); Hooks: `references/hooks/<name>` + Manifest `hooks[]` aus `hooks/`-Quelldateien/Metadaten (keine Runtime-Hook-Registrierung, keine erfundenen Hook-Namen); MCP: `references/mcp.json` + Manifest `mcp[]` nur `{name, transport: stdio|http|sse, command, args}` ohne `env`/Header/Token/URL-Credentials/Query-Secrets, Secret-Referenzen/`{{SECRET}}` weggelassen, Werte gegen `scripts/lib/redaction.py`-Muster geprüft; Projekt-Config: `references/project-config.json` + Manifest `project-config` mit Allowlist `{project: {name, description}, default-provider, ai-providers, platforms, model_range, tier-preset, roles}`, ausgeschlossen `fleet`, `variables`, `mcp-servers`-Secrets, `repo_containment`, `allow-committed-secrets`, Tokens, Pfade mit `~`/`$HOME`; Provenance in `.agent-meta-managed` + `files[]` `sha256`; Fehler: Secret-Muster in generierter Datei ⇒ Fehler/Abbruch ohne Export, Quelle fehlt/unlesbar ⇒ Warnung + Feature leer + Flag `false` + kein Halbexport. **Consumes:** Writer/Manifest aus W0b-T3, `scripts/lib/redaction.py`, Rules-/Hooks-Quellen des Repos, PAL-Flags W0b-T1.
**Depends on:** W0b-T4
**Parallel:** PG-W0b-B (mit W0b-T5)

- [ ] Step 1: `tests/test_hermes_plugin_features.py` rot schreiben: Default-Flags ⇒ keine `references/rules|hooks|mcp.json|project-config.json`-Dateien, Manifest-Teile leer/`null`, Ausgabe byte-identisch; Komponenten-Flag ohne Master ⇒ Warnung, kein Export; Master + jeweiliges Flag ⇒ erwartete Dateien, Manifest-Einträge, `.agent-meta-managed`-Einträge, `sha256`-Provenance; Flag aus nach Lauf ⇒ Prune/Rollback je Feature; projekt-eigene Datei unter `references/` unangetastet mit Warnung.
- [ ] Step 2: Secret-/Leckmuster-Tests rot schreiben: MCP-Quelle mit `env`/Authorization-Header/Token/URL-Query-Secret/`{{SECRET}}` ⇒ keine Secret-Werte in `references/mcp.json`/Manifest; Projekt-Config-Quelle mit `fleet`/`variables`/`repo_containment`/`allow-committed-secrets`/Token/`~`/`$HOME` ⇒ nur Allowlist-Subset exportiert; Regex-Leak-Test über alle generierten Dateien (Token-/Key-/Modell-ID/-URL-Muster) grün; Secret-Muster in generierter Referenz ⇒ Writer-Fehler ohne Datei; fehlende Quelle ⇒ Warnung + Feature leer + Flag `false`.
- [ ] Step 3: Feature-Desired-Files/Manifest-Builder in `scripts/lib/hermes_plugin.py` implementieren: `_hermes_rules_component`, `_hermes_hooks_component`, `_hermes_mcp_component`, `_hermes_project_config_component` (Arbeitsnamen intern); Manifest-Felder `rules`/`hooks`/`mcp`/`project-config` und `flags` korrekt befüllen; `files[]`/Index-Provenance erweitern; keine Hermes-Runtime-Seam-Aufrufe erfinden.
- [ ] Step 4: `python3 -m pytest tests/test_hermes_plugin_features.py tests/test_hermes_plugin_export.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün; Default-Lauf-Golden unverändert (`git diff --stat -- standalone/agents tests/fixtures` leer, ausgeführt durch Orchestrator/`git`-Rolle).
- [ ] Step 5: Commit `feat: add opt-in hermes plugin data exports`.

**Acceptance:** AC-10 (keine Secrets/Modell-IDs in Manifest/Referenzen/Logs; MCP-Export lässt Secret-Felder weg; Lecktest grün), AC-14 (W0b-Opt-in/inert/Provenance/Reconcile/Prune/Rollback je Feature), AC-15 (Writer-Containment/Projektdateischutz), AC-18 (Determinismus der Referenzdateien).

### Task W0b-T7: Legacy-Kompatibilität, Fleet-Grenze und Doku (IC-8, IC-12)

**Agent:** developer
**Files:**
- Modify: `scripts/hermes_export.py`
- Modify: `docs/howto/hermes-skill-pack.md`
- Create: `docs/howto/hermes-plugin.md`
- Modify: `docs/api/fleet-api-reference.md`
- Create: `tests/test_hermes_plugin_fleet_and_legacy.py`
**Interfaces:** IC-8, IC-12. **Produces:** `scripts/hermes_export.py` behält CLI, Layout, `manifest.yaml` (`format: hermes-skillpack`, `format-version: 0.1.0`), `roles/agent-meta-<role>/SKILL.md`/`references/persona.md`, additiv-only; mit `--config`/Projekt-Checkout dieselbe `ActiveSet`-Auswahl (`compute_active_set`), ohne Projektkontext bisherige Rollenmenge als dokumentierte Abweichung; Doku-Abschnitt in `docs/howto/hermes-skill-pack.md` + neuer Plugin-Howto `docs/howto/hermes-plugin.md` (Layout, Install-Befehl, Trust, `$HERMES_HOME`-Grenze, keine Secrets/Modell-IDs); Fleet-Vertrag: `fleet-status-v1.providers` enthält `"Hermes"` nur bei aktivem Hermes-Provider im enrolled Checkout (String-Liste, keine Version/Installation), `put-config` auf `plugins`/`hermes`/`hermes-plugin` ⇒ Reject durch `REMOTE_NEVER_WRITABLE`/Never-Writable-Prüfung, `get-config`/Logs redigiert, kein neuer Netzwerk-Client. **Consumes:** W0b-T1 (Hermes-Provider), W0b-T3 (Writer), W0b-T5 (Install-CLI für Doku), `scripts/lib/fleet_client.py:67,74-82`, `scripts/lib/fleet_protocol.py:194-200`, `scripts/lib/active_set.py::compute_active_set`, `scripts/lib/redaction.py`.
**Depends on:** W0b-T5, W0b-T6
**Parallel:** -

- [ ] Step 1: `tests/test_hermes_plugin_fleet_and_legacy.py` rot schreiben: Legacy `hermes_export.py` erzeugt Format/Layout wie heute und ist additiv-only; mit Projektkontext/deaktivierter Rolle fehlt diese in `roles`; Standalone-Aufruf ohne Projektkontext behält bisherige Rollenmenge (dokumentierte Abweichung) und Doku enthält den Hinweis; Fleet-Status-Builder mit aktivem Hermes in `ai-providers` enthält `"Hermes"` in `providers`, ohne Hermes nicht; `put-config` auf `plugins`, `hermes`, `hermes-plugin` wird abgelehnt; `get-config`-Redaction-Fall; kein Secret/Modell-ID-Muster in erzeugten Plugins/Fleet-Payloads.
- [ ] Step 2: `scripts/hermes_export.py` an `ActiveSet` anbinden: wenn Projektkontext/`--config` vorhanden, Rollen aus `compute_active_set` filtern; ohne Projektkontext bestehende Rollenmenge unverändert; Format/Manifest/CLI unverändert.
- [ ] Step 3: `docs/howto/hermes-skill-pack.md` um ActiveSet-Abweichung (Q29, ohne Projektkontext) und Verweis auf Plugin/Install ergänzen; `docs/howto/hermes-plugin.md` neu schreiben (Dateiliste, Projekt-Writer, `scripts/hermes_plugin_install.py`, `--hermes-home`/`$HERMES_HOME`/`~/.hermes`-Auflösung, Trust-Hinweis, keine Secrets/Modell-IDs, `plugin_dir: .hermes/plugins`).
- [ ] Step 4: `docs/api/fleet-api-reference.md` um Hermes-`providers`-Eintrag (nur Provider-Auswahl im enrolled Projekt-Checkout, keine Installations-/Versionsaussage, R17) und Never-Writable-Hinweis für `plugins`/`hermes`/`hermes-plugin` ergänzen.
- [ ] Step 5: `python3 -m pytest tests/test_hermes_plugin_fleet_and_legacy.py tests/test_hermes_export.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/doc-index-check.py --index docs/INDEX.md` nach Orchestrator-INDEX-Nachtrag für `docs/howto/hermes-plugin.md` ohne Finding.
- [ ] Step 6: Commit `feat: align hermes legacy export and fleet boundary`.

**Acceptance:** AC-9 (Legacy mit/ohne Projektkontext, Doku-Abweichung, Testpin), AC-10 (Fleet/Plugin-Payloads secret-frei, `get-config` redigiert), AC-17 (`providers`-Sichtbarkeit, `put-config`-Reject, kein neuer Netzwerk-Client), AC-18 (Legacy-Format byte-stabil).
**O19-Nachtrag (Rev. 5, K6/K7):** `docs/howto/hermes-plugin.md` nennt den doppelten Projekt-Plugin-Gate (`HERMES_ENABLE_PROJECT_PLUGINS=1` **und** eigener `plugins.enabled`-Eintrag, `source=project`) sowie die Grenze, dass Hermes die Projekt-Dashboard-API nie importiert (K6), und stellt klar, dass `plugin_dir` nur in `config/ai-providers.yaml` gehört und in `plugin.yaml` ignoriert wird (K7).

### Task W0b-T8: W0b-Abschluss — Gesamt-Idempotenz, Sentinel, Golden-Nachweis (AC-1/AC-13/AC-18)

**Agent:** developer
**Files:**
- Create: `tests/test_hermes_plugin_determinism.py`
**Interfaces:** IC-2, IC-3, IC-4 gesamt; AC-1, AC-13, AC-18. **Produces:** Integrationsnachweise: zweimal `sync_hermes_plugin` + zweimal `install_hermes_plugin` ⇒ Projekt-Plugin-Dateien und Profilkopie byte-identisch, `content-hash` stabil, `.agent-meta-managed`/`.agent-meta-install.json` unverändert, `sync.py --check` ohne Drift; Entfernen einer Rolle/Option rollt betroffene managed Dateien beim nächsten Sync/Install konsistent zurück; Sentinel-Datei unter Fixture-`$HERMES_HOME` bleibt bei `sync.py` inkl. `--check` und Test-Repo-Pfad unverändert, keine neuen Dateien unter `$HERMES_HOME`/`~/.hermes`; Import-Guard `sync_pipeline.py`/`hermes_plugin.py` importieren `hermes_plugin_install` nicht; Golden-Pfade (`tests/fixtures/topology-golden`, `slimming-golden`, `compact-golden`, `ac01-baseline`, `standalone/agents/**`) ohne Diff. **Consumes:** W0b-T1 bis W0b-T7.
**Depends on:** W0b-T7
**Parallel:** -

- [ ] Step 1: `tests/test_hermes_plugin_determinism.py` rot schreiben: Doppellauf-Sync+Install-Idempotenz (Byte-Vergleich, stabiler Hash, unveränderte Index-/Marker-Dateien); Options-/Rollen-Rücknahme mit anschließendem Rollback; Sentinel-Test mit Fixture-Home (`sync.py`/`--check`/Test-Repo-Pfad berühren Sentinel nicht); Import-Guard per AST/Regex über `scripts/lib/hermes_plugin.py`, `scripts/lib/sync_pipeline.py`, `scripts/lib/cli_commands.py`; Golden-Diff-Vertrag im Test dokumentiert.
- [ ] Step 2: Fehlende Bausteine in der Integration schließen, die der Test aufdeckt; keine Testabschwächung; Golden-Dateien werden nicht aktualisiert.
- [ ] Step 3: `python3 -m pytest tests/test_hermes_plugin_determinism.py tests/test_hermes_plugin_export.py tests/test_hermes_plugin_shell.py tests/test_hermes_plugin_install.py tests/test_hermes_plugin_features.py tests/test_hermes_plugin_fleet_and_legacy.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 4: Wellenverifikation ausführen (siehe Verifikations-Kommandos W0b); `python3 scripts/sync.py --validate` und `--check` rc 0; `python3 scripts/consistency-check.py` rc 0; `git diff --stat -- tests/fixtures/ agents/ standalone/` leer (Ausführung durch Orchestrator/`git`-Rolle).
- [ ] Step 5: Commit `test: pin hermes plugin determinism and sync boundary`.

**Acceptance:** AC-1 (Opt-out byte-invariant, keine Golden-Änderung), AC-13 (Sentinel und Import-Guard belegt), AC-18 (Gesamt-Idempotenz/Determinismus/Rollback über Projekt und Profil).

### Task W1-T1: Commands 1:1 als Hermes-Commands (IC-10)

**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/hermes_plugin.py`
- Create: `tests/test_hermes_plugin_commands.py`
**Interfaces:** IC-10, IC-11. **Produces:** Manifest-`commands[]`-Einträge `{name, source, description, args_hint, mode: "command"|"cli", handler}` aus den bestehenden Command-Quellen (`commands/`, Auflösung wie bestehende Command-Discovery); generierte Plugin-Handler-Dateien unter `commands/…` (Plugin-Code, kein Aufruf von `sync.py`, keine Template-/Config-Auswertung zur Laufzeit); `register(ctx)` ruft `ctx.register_command(name, handler, description, args_hint, argument_mode, busy_policy)` und `ctx.register_cli_command(name, help, setup_fn, handler_fn, description)` mit den belegten Signaturen (`hermes_cli/plugins_context.py:543-570`/`:529-541`); Flag `CAPABILITY_COMMANDS = "hermes-plugin-commands"` strikt bool, Default `false`, inert ohne Master; nicht semantisch abbildbare Argument-/Kontextfälle sind je Command dokumentiert und werfen eine klare Fehlermeldung statt still abzuweichen; Handler-Exception einzeln gefangen/geloggt, Rückgabe klare Meldung; fehlender Seam ⇒ Guard-Abbruch. **Consumes:** Writer/Shell aus W0b, Command-Quellen im Repo, `[Q]`-Seam-Signaturen aus Evidenz.
**Depends on:** W0b-T8, Gate 2 (O19)
**Parallel:** -

- [ ] Step 1: `tests/test_hermes_plugin_commands.py` rot schreiben: Mengengleichheit agent-meta-Command-Quellen ↔ `manifest.commands[]`/Handler-Registry (Name + Quelle, keine Duplikate/Auslassungen, jede Datei genau einmal); Flag aus ⇒ keine Commands/Handler; Flag an ohne Master ⇒ inert + Warnung; Handler-Quelltext enthält keinen `sync.py`-Aufruf; `register_command`/`register_cli_command` erhalten exakt die belegten Signaturen; fehlender Command-Seam ⇒ `HermesPluginGuardError` vor jeder Registrierung; Handler-Exception isoliert ohne Abbruch anderer Commands; Kontext-/Argument-Konfliktfall wirft klare Fehlermeldung.
- [ ] Step 2: Command-Mapping-Erzeugung und Handler-Generierung in `scripts/lib/hermes_plugin.py` implementieren; Manifest-Feld `commands` befüllen; Handler-Code in Desired-Files/Index/`files[]` mit `sha256` aufnehmen; keine Modell-IDs/Secrets.
- [ ] Step 3: Shell-Generator um Command-Registrierung und Seam-Guard-Erweiterung ergänzen; Mapping-Tabelle als Single Source aus den Command-Quellen.
- [ ] Step 4: `python3 -m pytest tests/test_hermes_plugin_commands.py tests/test_hermes_plugin_shell.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün; Leak-Grep über generierte Command-Dateien leer.
- [ ] Step 5: Commit `feat: map agent-meta commands 1:1 to hermes commands`.

**Acceptance:** AC-11 vollständig: 1:1-Mengengleichheit, keine Duplikate/Auslassungen, Plugin-Code ohne `sync.py`-Aufruf, Seam-Signaturen, Flag ohne Master inert; dokumentierte Kontextabweichungen mit klarer Fehlermeldung.

### Task W1-T2: Dashboard-API read-only (IC-9)

**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/hermes_plugin.py`
- Create: `tests/test_hermes_plugin_dashboard.py`
- Create: `docs/api/hermes-plugin-api.md`
**Interfaces:** IC-9. **Produces:** generierte Dateien `dashboard/manifest.json` (Feld `api` mit relativem Pfad) und `dashboard/api.py` (FastAPI-`APIRouter`, Mount-Erwartung `/api/plugins/agent-meta/`); Endpunkte `GET /api/plugins/agent-meta/status` (Manifest-Version, `content-hash`, `requires_hermes`, aktive Flags, Staleness gegen `.agent-meta-install.json`) und `GET /api/plugins/agent-meta/routes` (`{role, tier, description}` aus Manifest); **W1-API strikt GET-only**; Fehlerantworten nach O19 K4 (in 1.0.6 gemessen): fehlende Auth ⇒ **401**, unbekanntes Profil ⇒ **404** (`Profile '…' does not exist.`), Mutationsmethode ⇒ **404** (Hermes-Wildcard-Fallback `/api/plugins/{name}/{path:path}`) **oder 405**, wenn der Router selbst einen Mutations-Handler registriert — beides ist zu testen; **Origin-Gate nur im Cookie/OAuth-Pfad**: `Origin: http://evil.example` mit gültigem Bearer liefert 200 und wird **nicht** als geschützt behauptet; Manifest fehlt/ungültig ⇒ 503 ohne Stacktrace/Secrets; keine Pfade außerhalb des Plugin-Roots, keine Modell-IDs/Secrets; Flag `CAPABILITY_DASHBOARD = "hermes-plugin-dashboard"` strikt bool, Default `false`, inert ohne Master; Doku `docs/api/hermes-plugin-api.md` beschreibt Endpunkte, Schutz, Fehlercodes und Projekt-Plugin-Grenze (Backend-`api` wird nie vom Projekt-Plugin importiert, O19 P5c/P8g). **Consumes:** Writer/Shell-Manifest aus W0b, W1-T1-Commands unberührt, `[Q]`-Mount-Mechanik `web_server_dashboard.py:1305-1326,1447-1455,1483-1486`, O19-Evidenz P8a–P8g.
**Depends on:** W1-T1
**Parallel:** -

- [ ] Step 1: `tests/test_hermes_plugin_dashboard.py` rot schreiben: Flag aus ⇒ keine Dashboard-Dateien; Master + Flag ⇒ `dashboard/manifest.json` (relativer `api`-Pfad), `dashboard/api.py` existiert und exponiert `router`; Contract-Tests der Handler-Funktionen mit leichtem Request-/Auth-Stub (kein neues Repo-Dependency): Status JSON redigiert und enthält Version/`content-hash`/`requires_hermes`/Flags/Staleness; Routes JSON `{role,tier,description}` ohne Modell-IDs/Secrets; fehlende Auth ⇒ 401, unbekanntes Profil ⇒ 404, Mutationsmethode ⇒ 404 (Hermes-Fallback) **und** 405 (eigener Handler), Origin-Fall **nur** im Cookie-/OAuth-Pfad; fehlendes/ungültiges Manifest ⇒ 503 redigiert; Projekt-Plugin-Grenze über Quelltext-Assertion (kein Import aus Projekt-Backend); Pfad-Containment.
- [ ] Step 2: `dashboard/manifest.json`/`dashboard/api.py`-Erzeugung in `scripts/lib/hermes_plugin.py` implementieren; Desired-Files/`files[]`/Index um Dashboard-Dateien erweitern; Flag-Gate/Inert-Warnung; keine Schreibzugriffe/Netzwerk/Secrets.
- [ ] Step 3: `docs/api/hermes-plugin-api.md` neu schreiben (Endpunkte, Methoden, Auth/Origin/Profil-Scope, Statuscodes, Projekt-Plugin-Grenze, Profil-Installationsvoraussetzung).
- [ ] Step 4: `python3 -m pytest tests/test_hermes_plugin_dashboard.py tests/test_hermes_plugin_export.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 5: Commit `feat: add readonly hermes dashboard api export`.

**Acceptance:** AC-12 (read-only GET, Auth 401, Profil 404, Mutation 404 **oder** 405, Origin nur Cookie/OAuth, 503 bei ungültigem Manifest, Projekt-Plugin ohne Mount), AC-15 (Pfad-Containment), AC-18 (deterministische Dashboard-Dateien). **W1 bleibt gesperrt**, bis die O19-Restpunkte (echter Dashboard-Port/Cookie-Origin, Gateway-Load, `isolation: host`, Katalog-Install) nachgezogen sind.

### Task W1-T3: DoD-/Status-Blöcke und Manifest-Minor `1.1.0` (IC-3, IC-6)

**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/hermes_plugin.py`
- Create: `tests/test_hermes_plugin_dod_status.py`
- Create: `tests/test_hermes_plugin_manifest_v1_1.py`
**Interfaces:** IC-3, IC-6. **Produces:** additive Manifest-Minor-Version `format-version: "1.1.0"` (gleiche Major `1`): additive Felder für Command-/Dashboard-/DoD-Status-Metadaten, keine Entfernung/Umbennung bestehender Felder; `CAPABILITY_DOD_STATUS = "hermes-plugin-dod-status"` (strikt bool, Default `false`, inert ohne Master); Plugin-Persona/Zusatzblöcke (DoD-/Status-Hinweise) nur bei diesem Flag; ohne Flag byte-gleiche Persona zu `render_standalone_agent`; Manifest-Validator akzeptiert Major 1 für `1.0.0`/`1.1.0` und ignoriert unbekannte additive Minor-Felder, lehnt Major ≠ 1, doppelte `path`/`name`, unbekanntes `format` fail-closed ab. **Consumes:** Writer/Shell aus W0b, W1-T1/T2-Manifestfelder, `standalone.py::render_standalone_agent` (unverändert).
**Depends on:** W1-T2
**Parallel:** -

- [ ] Step 1: `tests/test_hermes_plugin_manifest_v1_1.py` rot schreiben: `1.1.0`-Manifest akzeptiert; `1.0.0`-Manifest weiter akzeptiert und vom Plugin gelesen; Major `2`/`0` ⇒ fail-closed; unbekanntes additives Minor-Feld gleicher Major-Version toleriert; `format` ungleich `agent-meta-hermes-plugin`, doppelte `path`/`name`, fehlende Pflichtfelder ⇒ ungültig; `content-hash` canonical sha256 über Manifest ohne `content-hash`.
- [ ] Step 2: `tests/test_hermes_plugin_dod_status.py` rot schreiben: Flag aus ⇒ Persona byte-gleich zu `render_standalone_agent` (Dual-Render-Schutz), keine Zusatzblöcke; Master + Flag ⇒ DoD-/Status-Block-Metadaten im Manifest und markierter Zusatzblock in der Plugin-Persona; Flag ohne Master inert + Warnung; `standalone/agents/**`-Golden unberührt.
- [ ] Step 3: Manifest-Minor-/Validierungslogik und DoD-/Status-Block-Erzeugung in `scripts/lib/hermes_plugin.py` implementieren; `format-version` auf `1.1.0` setzen; bestehende Felder stabil halten; keine Änderung an `scripts/lib/standalone.py`.
- [ ] Step 4: `python3 -m pytest tests/test_hermes_plugin_manifest_v1_1.py tests/test_hermes_plugin_dod_status.py tests/test_hermes_plugin_shell.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 5: Commit `feat: add hermes manifest minor 1.1 with dod status blocks`.

**Acceptance:** AC-16 (Dual-Render-Schutz bei Flag aus, Persona-Gleichheit), AC-18 (Manifest-Kompatibilität/Determinismus), W1-Manifest-Erweiterung additiv dokumentiert.

### Task W1-T4: A2A-/Subagent-Permission-Datenexport, Plugin-Bundling, W1-Flags (IC-1, IC-7)

**Agent:** senior-developer
**Files:**
- Modify: `config/provider-capabilities.yaml`
- Modify: `scripts/lib/hermes_plugin.py`
- Create: `tests/test_hermes_plugin_w1_features.py`
**Interfaces:** IC-1, IC-7, IC-5. **Produces:** W1-Flags in `capabilities.Hermes` strikt bool `false`: `hermes-plugin-commands`, `hermes-plugin-dashboard`, `hermes-plugin-dod-status`, `hermes-plugin-a2a`, `hermes-plugin-subagent-permissions`; Datenexporte: A2A-Regel-/Schema-Referenzen unter `references/a2a/…` (aus `rules/1-generic/a2a-delegation-gates.md`, Schemas) und Subagent-Permission-Policy-Abbild unter `references/subagent-permissions/…` (aus `scripts/lib/subagent_permissions.py`-Daten, nur Daten ohne Secrets), Plugin-Bundling von Framework-Skills/Referenzen unter `references/skills/…`; Manifest-Einträge mit `sha256`/Provenance, Index-Einträge, Prune/Rollback je Feature; alle W1-Flags inert ohne Master mit Warnung; keine Runtime-Hermes-Seam-Erfindung, keine Modell-IDs/Secrets. **Consumes:** W0b-Writer/Feature-Muster, W1-T1..T3 Manifest-Schema, `config/provider-capabilities.yaml` Hermes-Block (W0b-T1).
**Depends on:** W1-T3
**Parallel:** -

- [ ] Step 1: `tests/test_hermes_plugin_w1_features.py` rot schreiben: Hermes-PAL enthält alle fünf W1-Flags bool `false`; Default-Flags ⇒ keine W1-Dateien; Flag ohne Master ⇒ Warnung, kein Export; Master + jeweiliges Flag ⇒ erwartete Referenzdateien, Manifest-Einträge, `.agent-meta-managed`/`files[]`-Provenance; Flag aus ⇒ Prune/Rollback; Secret-/Modell-ID-Leckmuster über alle generierten W1-Dateien leer; A2A-/Subagent-Permission-Inhalte enthalten keine Tokens/URLs/Keys; keine erfundenen Seam-Aufrufe im generierten Shell-Code.
- [ ] Step 2: W1-Desired-Files-/Manifest-Logik in `scripts/lib/hermes_plugin.py` erweitern (A2A-, Subagent-Permission-, Skills-Bundling-Komponenten, Flag-Gating, Provenance, Prune/Rollback).
- [ ] Step 3: `config/provider-capabilities.yaml` Hermes-Block um die fünf W1-Flags ergänzen (strict bool `false`).
- [ ] Step 4: `python3 -m pytest tests/test_hermes_plugin_w1_features.py tests/test_hermes_provider_pal.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/sync.py --validate` rc 0.
- [ ] Step 5: Commit `feat: add w1 hermes feature exports and flags`.

**Acceptance:** AC-10 (Secret-/Modell-ID-Freiheit der W1-Exporte), AC-14 (Opt-in/inert/Provenance/Reconcile/Prune/Rollback auch für W1-Features), AC-18 (Determinismus der W1-Referenzen).

### Task W1-T5: W1-Security-Abschluss und Doku (IC-9, IC-10, IC-13)

**Agent:** developer
**Files:**
- Modify: `docs/howto/hermes-plugin.md`
- Create: `tests/test_hermes_plugin_w1_security.py`
**Interfaces:** IC-9, IC-10, IC-13; AC-10, AC-11, AC-12, AC-15, AC-18. **Produces:** W1-Abschluss-Sicherheitstests (Leckmuster über Commands/Dashboard/Referenzen/Manifest/Fleet-Payloads; Dashboard-Auth/Origin/Profil-Negativfälle; Handler-/Referenzpfad-Containment/Symlink-Ablehnung; kein `sync.py`-Aufruf in Handler-Code; Guard-Isolation); Doku-Abschnitt in `docs/howto/hermes-plugin.md` für Commands 1:1, Dashboard read-only, W1-Flags, Trust/Profilgrenze. **Consumes:** W1-T1 bis W1-T4.
**Depends on:** W1-T4
**Parallel:** -

- [ ] Step 1: `tests/test_hermes_plugin_w1_security.py` rot schreiben: Leckmuster-Regex über alle mit W1-Flags erzeugten Dateien und Fleet-Payloads; Dashboard ohne Auth/Origin/falsches Profil abgelehnt; Mutationsmethoden 405; Handler-/Referenzpfad mit `../`/Symlink/absolutem Pfad abgelehnt; Command-Handler ohne `sync.py`-Import/Aufruf; defekter Command-Handler isoliert; Manifest-/Hash-Fehler fail-closed.
- [ ] Step 2: Aufgedeckte Lücken in `scripts/lib/hermes_plugin.py`/Generator-Templates schließen (Datei ist in W1-T4 owned; Korrektur hier nur, falls der Test eine Lücke belegt — Ownership-Prüfung vorher beim Orchestrator melden, sonst reine Test-/Doku-Änderung).
- [ ] Step 3: `docs/howto/hermes-plugin.md` um W1-Abschnitt ergänzen (Commands 1:1, Dashboard-Endpunkte/Scopes, W1-Flags, Trust, keine Secrets/Modell-IDs).
- [ ] Step 4: `python3 -m pytest tests/test_hermes_plugin_w1_security.py tests/test_hermes_plugin_commands.py tests/test_hermes_plugin_dashboard.py tests/test_hermes_plugin_dod_status.py tests/test_hermes_plugin_manifest_v1_1.py tests/test_hermes_plugin_w1_features.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün; W1-Wellenverifikation unten.
- [ ] Step 5: Commit `test: pin w1 hermes plugin security and document features`.

**Acceptance:** AC-10 (W1-Leckmuster grün), AC-11 (Commands-Vertrag mit Sicherheitsfall), AC-12 (Dashboard-Auth/Origin/Profil/Methoden), AC-15 (Pfad-Containment W1), AC-18 (W1-Determinismus).

### Task W2-T1: Optionaler Preset-Generator (O5, IC-5)

**Agent:** developer
**Files:**
- Create: `scripts/lib/hermes_plugin_presets.py`
- Create: `tests/test_hermes_plugin_presets.py`
**Interfaces:** IC-5, O5. **Produces:** `build_hermes_presets(manifest: dict) -> dict` (aus Manifest-Routen abstrakte Zuordnung Rolle → Routenname/Tier, keine konkreten Modell-IDs; unbekannte Rolle/Tier ⇒ Fehler; deterministische Sortierung); optionale Nutzung durch Hermes-Config-Konsumenten, kein neuer Sync-Flag, keine Modell-Mapping-Datei in agent-meta. **Consumes:** Manifest-`routes` (W0b-T4/W1), Tier-Vokabular `nano|fast|balanced|powerful|max`.
**Depends on:** W1-T5, Gate 2 (O19)
**Parallel:** PG-W2-A (mit W2-T2, W2-T3)

- [ ] Step 1: `tests/test_hermes_plugin_presets.py` rot schreiben: deterministische Preset-Ausgabe; enthält Rolle/Route/Tier/Beschreibung; kein Modell-ID-Muster/kein Secret/keine URL; unbekannter Tier/fehlendes Manifest ⇒ Fehler; kein `sync.py`-Aufruf.
- [ ] Step 2: `scripts/lib/hermes_plugin_presets.py` implementieren (stdlib, nur Manifest-Konsum, keine Dateisystem-/Netzwerkzugriffe).
- [ ] Step 3: `python3 -m pytest tests/test_hermes_plugin_presets.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün; Leak-Grep leer.
- [ ] Step 4: Commit `feat: add optional hermes preset generator`.

**Acceptance:** AC-8 (abstrakte Tiers, keine Modell-IDs, Fehler bei unbekannter Rolle/Tier), optionales W2-Verhalten ohne MVP-Bruch.

### Task W2-T2: `tiers_by_size` und Manifest-Minor `1.2.0` (IC-3, IC-5, R20)

**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/hermes_plugin.py`
- Create: `tests/test_hermes_plugin_tiers_by_size.py`
**Interfaces:** IC-3, IC-5, H7/R20. **Produces:** additive Manifest-Minor `format-version: "1.2.0"` mit `routes[].tiers_by_size` je Route (taskgrößenabhängige Tier-Varianten, jede weiter über `model_range`-Klemme je `size_class`; Default-Ein-Tier `tier` bleibt erhalten); keine Familien-/Projektrollen-Inhalte (#877/#958 nur Versionsraum, keine Implementierung); Plugin-Guard akzeptiert Major 1 mit `1.2.0` und ignoriert unbekannte additive Felder; kein Modell-ID-Wert. **Consumes:** W1-T3 Manifest-Minor `1.1.0`, `scripts/lib/model_resolution.py`-Klemme, `scripts/lib/role-defaults.yaml` `size_class`.
**Depends on:** W1-T5, Gate 2 (O19)
**Parallel:** PG-W2-A (mit W2-T1, W2-T3)

- [ ] Step 1: `tests/test_hermes_plugin_tiers_by_size.py` rot schreiben: `tiers_by_size` je Rolle aus `size_class` erzeugt und `model_range`-geklemmt; Ein-Tier-Feld `tier` bleibt für Altkonsumenten; Alt-Manifest `1.0.0`/`1.1.0` kompatibel; Major ≠ 1 fail-closed; keine Familien-/Projektrolleninhalte (#877/#958); keine Modell-ID-Muster.
- [ ] Step 2: `scripts/lib/hermes_plugin.py` um `tiers_by_size`-Manifest-Erzeugung und Minor-Version `1.2.0` erweitern; Validator-Kompatibilität beibehalten.
- [ ] Step 3: `python3 -m pytest tests/test_hermes_plugin_tiers_by_size.py tests/test_hermes_plugin_manifest_v1_1.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 4: Commit `feat: add hermes tiers_by_size manifest extension`.

**Acceptance:** AC-8 (geklemmte Tiers, keine Modell-IDs, unbekannte Rolle fehlerhaft), AC-18 (Manifest-Kompatibilität/Determinismus), R20-Minderung belegt.

### Task W2-T3: Optionale Fleet-Statusbrücke C3 (IC-8, O15)

**Agent:** senior-developer
**Files:**
- Create: `scripts/lib/hermes_plugin_status.py`
- Modify: `scripts/admin-server.py`
- Create: `tests/test_hermes_plugin_status_bridge.py`
**Interfaces:** IC-8, O15/C3; Vorbedingung: eigenes freigegebenes C3-Concept/Threat-Model (O15) — ohne diese Freigabe bleibt der Task unausgeführt und C3 out of scope. **Produces:** `scripts/lib/hermes_plugin_status.py` für eine read-only Statusdatei (Pfad-Allowlist, Formatversion, keine Secrets/Modell-IDs, keine Tokens/URLs) und deren read-only Einlesen im `scripts/admin-server.py`-Fleet-Status; kein neuer Netzwerk-Client, kein neuer Fleet-Endpunkt, `providers`-String-Liste und `put-config`-Never-Writable bleiben unverändert. **Consumes:** Fleet-Status-/Protokollfelder `scripts/lib/fleet_protocol.py:194-200`, `scripts/lib/fleet_client.py:67,74-82`, W0b-T7-Fleet-Grenze, W2-T1/T2-Build.
**Depends on:** W1-T5, Gate 2 (O19), freigegebenes C3-Concept (O15)
**Parallel:** PG-W2-A (mit W2-T1, W2-T2)

- [ ] Step 1: `tests/test_hermes_plugin_status_bridge.py` rot schreiben: fehlende Statusdatei ⇒ Fleet-Payload unverändert; gültige Statusdatei ⇒ nur Allowlist-Felder im Status, keine Secrets/Modell-IDs/URLs; Pfad-Escape/Symlink abgelehnt; kein neuer HTTP-Client/Endpunkt; `put-config`-Reject für `plugins`/`hermes`/`hermes-plugin` bleibt; Redaction-Fälle.
- [ ] Step 2: `scripts/lib/hermes_plugin_status.py` implementieren (stdlib, Pfad-Containment, Formatversion, Secret-Redaction über `scripts/lib/redaction.py`-Muster).
- [ ] Step 3: `scripts/admin-server.py` read-only Einbindung in den Fleet-Status ergänzen, nur wenn Statusdatei vorhanden und Schema gültig; keine Schreibzugriffe auf Hermes-Profil.
- [ ] Step 4: `python3 -m pytest tests/test_hermes_plugin_status_bridge.py tests/test_fleet_write_gate.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 5: Commit `feat: add optional hermes fleet status bridge`.

**Acceptance:** AC-17 (Fleet-Grenze bleibt, keine Secrets, never-writable), AC-10 (Redaction/Secret-Freiheit), AC-15 (Pfad-Containment).

### Task W2-T4: W2-Doku/Vertrag und #877/#958-Schnittstelle (IC-5, IC-8)

**Agent:** developer
**Files:**
- Modify: `docs/api/fleet-api-reference.md`
- Modify: `docs/howto/hermes-plugin.md`
- Create: `tests/test_hermes_plugin_w2_contracts.py`
**Interfaces:** IC-5, IC-8; AC-8, AC-17, AC-18. **Produces:** Doku/Vertrag für Preset-Generator, `tiers_by_size`, C3-Opt-in (nur nach Concept-Freigabe), `providers`-String-Liste (R17: keine Installations-/Versionsaussage), never-writable Hermes-Sektion, Manifest-Versionsraum für #877/#958 ohne Inhalte; Contract-Tests über Doku-Strings, keine Modell-IDs/Secrets, keine neuen Fleet-Endpunkte, Determinismus-Nachweis. **Consumes:** W2-T1, W2-T2, W2-T3.
**Depends on:** W2-T3 (und implizit W2-T1, W2-T2)
**Parallel:** -

- [ ] Step 1: `tests/test_hermes_plugin_w2_contracts.py` rot schreiben: Doku-Dateien nennen `tiers_by_size`, Preset-Generator, C3-Opt-in-Grenze, `providers`-String-Liste, never-writable; kein neuer Fleet-Endpunkt, keine Modell-ID/Secret-Muster in Doku-Beispielen; Manifest-Minor `1.2.0` deterministisch/kompatibel; #877/#958 nur Versionsraum.
- [ ] Step 2: `docs/api/fleet-api-reference.md` und `docs/howto/hermes-plugin.md` um W2-Abschnitte ergänzen; keine Aussage, die ein Task nicht deckt.
- [ ] Step 3: `python3 -m pytest tests/test_hermes_plugin_w2_contracts.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/doc-index-check.py --index docs/INDEX.md` nach Orchestrator-INDEX-Nachtrag ohne Finding.
- [ ] Step 4: Commit `docs: document hermes w2 contracts and fleet boundary`.

**Acceptance:** AC-8 (Preset-/`tiers_by_size`-Vertrag dokumentiert und getestet), AC-17 (Fleet-Grenze/R17 dokumentiert), AC-18 (Manifest-Determinismus), #877/#958 nur Versionsraum.

## Verifikations-Kommandos je Welle

Grundlauf (jede Welle, sofern die Welle Code/Doku berührt):
`python3 -m pytest tests/ -q -k "hermes or provider or topology or capability" --basetemp=/var/tmp/agent-meta-pytest` · `python3 scripts/sync.py --validate` · `python3 scripts/sync.py --check` · `python3 scripts/consistency-check.py` · `python3 scripts/doc-index-check.py --index docs/INDEX.md` · `git diff --stat -- tests/fixtures/ agents/ standalone/` (Ausführung durch Orchestrator/`git`-Rolle; `git diff --stat` muss für `tests/fixtures/`, `agents/`, `standalone/` leer sein).

- **W0a:** `grep -c '^## ' docs/adr/0016-hermes-provider-target.md docs/adr/0017-hermes-thin-plugin.md docs/adr/0018-hermes-fleet-speaker.md docs/adr/0019-hermes-model-range-routing.md docs/adr/0020-hermes-plugin-install-contract.md` (je ≥ 4) · `grep -n "P1\|P8\|ABGESCHLOSSEN\|2026-12-15-hermes-runtime-probe.md" docs/analysis/runbooks/hermes-o19-runtime-probe.md` · `python3 scripts/doc-index-check.py --index docs/INDEX.md` (nach Orchestrator-INDEX-Nachtrag: keine Findings für ADRs/Evidenz) · `python3 scripts/consistency-check.py`.
- **W0b:** `python3 -m pytest tests/test_hermes_provider_pal.py tests/test_capability_keys_ic09.py tests/test_provider_three_file_invariant.py tests/test_provider_agnostic_dispatch.py tests/test_provider_config_contracts.py tests/test_subagent_controls.py tests/test_subagent_lifecycle_hooks.py tests/test_claude_hook_mechanics.py tests/test_topology_capability_invariant.py tests/test_topology_probe_evidence.py tests/test_ask_user_capability.py -q --basetemp=/var/tmp/agent-meta-pytest` · `python3 -m pytest tests/test_hermes_plugin_export.py tests/test_hermes_plugin_shell.py tests/test_hermes_plugin_install.py tests/test_hermes_plugin_features.py tests/test_hermes_plugin_fleet_and_legacy.py tests/test_hermes_plugin_determinism.py tests/test_hermes_export.py tests/test_antigravity_plugin_export.py tests/test_ac01_render_identity.py -q --basetemp=/var/tmp/agent-meta-pytest` · `python3 scripts/sync.py --validate` · `python3 scripts/sync.py --check` · `python3 scripts/consistency-check.py` · `python3 scripts/doc-index-check.py --index docs/INDEX.md` (nach INDEX-Nachtrag: keine Findings für `docs/howto/hermes-plugin.md`) · `git diff --stat -- tests/fixtures/ agents/ standalone/` (leer).
- **W1:** `python3 -m pytest tests/test_hermes_plugin_commands.py tests/test_hermes_plugin_dashboard.py tests/test_hermes_plugin_dod_status.py tests/test_hermes_plugin_manifest_v1_1.py tests/test_hermes_plugin_w1_features.py tests/test_hermes_plugin_w1_security.py tests/test_hermes_plugin_export.py tests/test_hermes_plugin_shell.py tests/test_hermes_plugin_install.py -q --basetemp=/var/tmp/agent-meta-pytest` · `python3 scripts/sync.py --validate` · `python3 scripts/sync.py --check` · `python3 scripts/consistency-check.py` · `python3 scripts/doc-index-check.py --index docs/INDEX.md` (nach INDEX-Nachtrag: keine Findings für `docs/api/hermes-plugin-api.md`) · `git diff --stat -- tests/fixtures/ agents/ standalone/` (leer).
- **W2:** `python3 -m pytest tests/test_hermes_plugin_presets.py tests/test_hermes_plugin_tiers_by_size.py tests/test_hermes_plugin_status_bridge.py tests/test_hermes_plugin_w2_contracts.py tests/test_fleet_write_gate.py -q --basetemp=/var/tmp/agent-meta-pytest` · `python3 -m pytest tests/ -q -k "hermes" --basetemp=/var/tmp/agent-meta-pytest` · `python3 scripts/sync.py --validate` · `python3 scripts/sync.py --check` · `python3 scripts/consistency-check.py` · `python3 scripts/doc-index-check.py --index docs/INDEX.md` (nach INDEX-Nachtrag: keine Findings) · `git diff --stat -- tests/fixtures/ agents/ standalone/` (leer).

## Risiko- und Blast-Radius

Referenz aus Concept §9/Spec §7 (R1–R22, nicht neu erfunden); Schwerpunkt-Minderungen für diesen Plan:

| ID | Risiko (Kurzfassung) | Minderung in diesem Plan | Tasks |
|---|---|---|---|
| R1 | `standalone.py`-Neutralisierung geht verloren | `scripts/lib/standalone.py` wird nicht geändert; getrennter Plugin-Render-Kontext; Golden-/Dual-Render-Test | W0b-T3, W0b-T4, W1-T3 |
| R2 | Golden-Drift | Opt-out byte-identisch; `git diff --stat -- tests/fixtures/ agents/ standalone/` leer; Golden-Tests unverändert | W0b-T3, W0b-T8 |
| R3 | Hermes-API-/Versionsdrift | Gate 2 (O19) vor W0b; nur quelltext-belegte Seams; `requires_hermes >=0.23.6` plus Fail-loud | W0a-T1/T2, W0b-T4 |
| R4 | Per-Profil-Installation driftet | Manifest `version`/`content-hash` + Install-Marker + Staleness-Anzeige; separater Install-Schritt | W0b-T3, W0b-T5 |
| R5 | Fail-closed Registry/Drei-Datei-Invariant | alle vier Dateien in W0b-T1; Pin-Rebaseline als eigener Slice; Schema-Enum regeneriert | W0b-T1, W0b-T2 |
| R6 | Secrets in Fleet/Plugin | keine Secrets/Modell-IDs in Manifest/Skills/Referenzen/Fleet; MCP-/Projekt-Config-Allowlist; Leckmuster-Tests | W0b-T6, W0b-T7, W1-T5, W2-T3 |
| R7 | `hermes_export.py`-Kompatibilität | Legacy-CLI/Layout/`manifest.yaml` `0.1.0` additiv-only unverändert; eigener Test | W0b-T7, W0b-T8 |
| R8 | #877/#958-Abhängigkeit | nur Manifest-/Versionsraum in W2, keine Inhalte; keine Umsetzung der Concepts | W2-T2, W2-T4 |
| R9 | Managed-Index vs. Hermes-State | Writer nur Projekt-`plugin_dir`; `<HERMES_HOME>/plugin-data` Hermes-eigen; `safe_path`-Containment | W0b-T3, W0b-T5 |
| R10 | Dashboard-Auth/CSRF | nur W1 read-only, authentifiziert, profile-scoped, Origin-/CSRF-Schutz; Negativtests | W1-T2, W1-T5 |
| R11 | inaktive Rollen im Export | ausschließlich `ActiveSet`; Legacy-Abweichung dokumentiert und gepinnt | W0b-T3, W0b-T7 |
| R12 | Doppelwirkung Rules/Hooks | W0b nur Datenexport, keine Runtime-Registrierung; Single Source; eigene Flags | W0b-T6 |
| R13 | Manifest-/YAML-Parsing | Plugin-Manifest JSON (stdlib), Legacy `manifest.yaml` nur Sync-seitig | W0b-T3, W0b-T4 |
| R14 | malformed Manifest/Plugin-Exception | Guards vor jeder Registrierung; `try/except` je Registrierung; keine Teilregistrierung; O19 prüft Startup-Fehlerverhalten | W0b-T4, W0a-T2 |
| R15 | false-verified PAL | nur vorhandene Enums (`UNVERIFIED`), explizit `false`/`[]`/`null`; Tests verbieten spekulative `true`+`UNVERIFIED` | W0b-T1, W0b-T2 |
| R16 | Dual-Render-Drift | gemeinsamer `render_standalone_agent`-Kern; byte-gleicher Diff-Test ohne Plugin-Flags; Zusatzblöcke nur hinter Flags | W0b-T3, W1-T3 |
| R17 | Fleet-`providers` ist String-Liste | Doku/Test kennzeichnen nur Provider-Auswahl, keine Installation/Version | W0b-T7, W2-T4 |
| R18 | Plugin-Trust/Code-Execution/Path-Traversal | Trust explizit; Manifest-Pfadvalidierung (`realpath`-Containment, keine `..`/Symlink/Backslash/NUL); Install-Symlink-Ablehnung auch `--force`; W1 nur nach Probe | W0b-T3, W0b-T4, W0b-T5, W1-T5 |
| R19 | Manifest-Staleness Projekt↔Profil | Manifest `version`/`content-hash`; Install-Marker; sichtbare Staleness; fail-closed bei fehlendem/veraltetem Manifest | W0b-T3, W0b-T4, W0b-T5 |
| R20 | `model_range` vs. Ein-Tier-pro-Rolle | geklemmter Tier der Rollen-`size_class` + dokumentierte Grenze; Test für Klemme/Overrides; `tiers_by_size` W2 | W0b-T4, W2-T2 |
| R21 | Commands 1:1-Mapping | generierte Mapping-Tabelle/Manifest als Single Source; Diff-/Vollständigkeitstest; Semantik-/Kontextabweichung sichtbar (Fehler statt stilles Mapping); W1-Flag + O19 | W1-T1, W1-T5 |
| R22 | `requires_hermes` ist fail-open | eigener Version-/Seam-Guard in `register(ctx)` vor jeder Registrierung; `"unknown"`/unparsebar/zu alt ⇒ `HermesPluginGuardError` | W0b-T4, W0a-T1/T2 |

- **O19-Block:** W0a-T0/T1 waren unabhängig startfähig, W0a-T2 hat O19 ausgeführt (`TEILWEISE`, W0b-Freigabe ja). W0b ist umgesetzt; W1/W2 bleiben bis zu den O19-Restpunkten (Gateway-Load, echter Dashboard-Port/Cookie-Origin, `isolation: host`, Katalog-Install) gesperrt.
- **PAL-Pin-Rebaseline:** W0b-T1 macht bestehende Provider-Pin-Tests rot; W0b-T2 ist bewusst ein eigener Slice mit elf realen Testdateien + Grep-Nachlauf; `test_roster_in_harness_spec_values` wird explizit um `Hermes: False` erweitert, Topologie-Snapshots auf 10 Provider/44 Zellen/40 Baseline-Einträge re-baselined.
- **`standalone.py`/Golden-Drift:** kein Edit an `scripts/lib/standalone.py`; W0b-T8 belegt leeren `git diff --stat` für `tests/fixtures/`, `agents/`, `standalone/`.
- **Pfad-Traversal/Secrets:** Writer (`safe_path`), Plugin-Validator (Manifest-Pfade/`realpath`), Install (Symlink/Fremdschutz) und MCP-/Projekt-Config-Allowlist sind getrennte Testflächen; `--force` hebt Symlink-Ablehnung nicht auf; Fleet-Payloads bleiben redigiert.

## Offene Punkte

1. **O19 — AUSGEFÜHRT (2026-12-21), `Status: TEILWEISE`, W0b-Freigabe `ja`:** Runtime-Verhalten der Seams, Install-/Trust-/Copy-Verhalten, `plugin.yaml`-Pflichtfelder und Fail-open-Nachweis in Hermes 1.0.6 gemessen; Korrekturen K1–K10 in Spec/AC/Code eingearbeitet. **Offen und W1-blockierend:** Laden im laufenden Gateway-Prozess, echter Dashboard-HTTP-Server/Port inkl. Cookie-/OAuth-Origin-Pfad, `plugins.isolation: host`, Katalog-/Netzwerk-Install, weitere Seams (`register_tool`, `register_hook`, `register_middleware`, `register_context_engine`, `register_platform`), Mehrprofil-Pfad. Weitere offene OQs im Scope: keine — O1–O18 sind entschieden oder vorbelegt (O18 `plugin_dir: .hermes/plugins` mit O19 final fixiert; O14 PAL-Werte übernommen; O2/O3/O12 gemäß User-Entscheidungen 2026-12-15 übernommen).
2. **Gate 1 (Spec + Plan `APPROVED`) — GESCHLOSSEN (2026-12-20):** Spec und Plan tragen `Status: APPROVED (2026-12-20)` nach User-Entscheidung vom 2026-12-20 (Freigabe wie vorgelegt); `spec_plan_approval_marker` ist damit nicht mehr zu erwarten.
3. **Gate 3 (Task 0 ADRs) — GESCHLOSSEN (committed 2026-12-21):** `W0a-T0` (ADR 0016–0020) ist commitet; keine offene Vorbedingung.
4. **Governance/Nicht-Task:** `docs/INDEX.md`-Einträge und Knowledge-Wiki-Einträge (`knowledge/wiki/index.md`, `knowledge/wiki/log.md`) werden vom Orchestrator nach Plan-Erstellung nachgeführt; sie sind nicht Teil der Task-Ownership dieses Plans.
5. **W2-Vorbedingungen:** `W2-T3` (C3-Statusbrücke) setzt ein eigenes freigegebenes C3-Concept/Threat-Model voraus (O15); `W2-T2`/`W2-T4` halten nur Manifest-Versionsraum für #877/#958 offen, keine Inhalte.

## Nicht-Ziele

- Kein Sync-Schreiben ins Hermes-Profil (`$HERMES_HOME`/`~/.hermes`): nur der separate Install-Befehl `scripts/hermes_plugin_install.py` kopiert ins Profil (O2).
- Kein Generator im Plugin: kein Template-Rendering, keine Config-Auswertung, kein `sync.py`-Aufruf zur Laufzeit, kein YAML-Parser in der Hermes-Runtime.
- Keine Secrets, keine Modell-IDs in Manifest, Skills, Referenzdateien, Fleet-Payloads oder Logs; Fleet-Token bleibt env/token-file.
- Keine Laufzeit-Probe auf dem agent-meta-Host; O19 wurde auf dem Hermes-Host (1.0.6) ausgeführt und bleibt mit seinen „Nicht geprüft"-Punkten Voraussetzung vor W1.
- Keine erfundenen Hermes-APIs; nur belegte Seams/Keys aus der Quelltext-Probe; alles Nicht-Belegte ist `[R-O19]` oder nicht Vertrag.
- Kein Hermes-only-Fleet, kein zweiter Netzwerk-Client; C2 und C3 sind out of MVP (C3 optional W2 mit eigenem Concept, O15).
- Keine Umsetzung von #877/#958; keine Familien-/Projektrollen-Inhalte; nur versionierter Manifest-Raum.
- Kein neuer Top-Level-Key in `.meta-config/project.yaml`; Opt-in über `ai-providers` und bestehende Framework-Flags.
- Keine Snippets, External Skills, Runtime-Gate-/Capability-abgeleitete Render-Features, Auto-Commit- oder Memory-Exporte für Hermes.
- Kein Bruch von `scripts/hermes_export.py`: Legacy-CLI, Layout und `manifest.yaml` (`hermes-skillpack` `0.1.0`) bleiben unverändert (O4).
- Keine Änderung der `standalone.py`-Neutralisierung; getrennter Plugin-Render-Kontext; Standalone-Goldens byte-identisch (R1).
- Keine Hermes-Config-Schreibzugriffe durch agent-meta (Writer `atomic_config_write`/`save_config`/`ConfigStore.set_key` bleiben Konsumentenseite).
- Keine Implementierung durch diesen Plan: nur diese Plan-Datei; kein Commit, kein `gh`.

## Self-Review (Spec ↔ Task ↔ Acceptance)

| AC | IC | Task(s) | Nachweis |
|---|---|---|---|
| AC-1 | IC-1, IC-2 | W0b-T3, W0b-T8 | `tests/test_hermes_plugin_export.py` (Default-Flag schreibt nichts, kein `.hermes/plugins`), `tests/test_hermes_plugin_determinism.py` (Golden-Diff leer, `sync.py --check`) |
| AC-2 | IC-1 | W0b-T1, W0b-T2 | `tests/test_hermes_provider_pal.py`; `tests/test_capability_keys_ic09.py` (`test_roster_in_harness_spec_values` plus `Hermes: False`); `tests/conftest.py` `ALL_PROVIDERS` 10; Topologie 10 Provider/44 Zellen/25 derived/19 UNVERIFIED; `PRE_P0_BASELINE` 40 Einträge |
| AC-3 | IC-1 | W0b-T1, W0b-T2 | Schema-Enum in drei Knoten; `tests/test_hermes_provider_pal.py`; `tests/test_provider_three_file_invariant.py`; fail-closed Registry `--validate` |
| AC-4 | IC-2 | W0b-T3 | `tests/test_hermes_plugin_export.py` (Idempotenz, `.agent-meta-managed`, Prune, Projektdateischutz, Dry-Run, Rollback, zweiter Aus-Lauf No-op) |
| AC-5 | IC-3, IC-4 | W0b-T3, W0b-T5 | Manifest-`content-hash`/`files[]` in `tests/test_hermes_plugin_export.py`; `tests/test_hermes_plugin_install.py` (install/unchanged/update, Hash, Marker, `--dry-run`, Staleness) |
| AC-6 | IC-4, IC-13 | W0b-T5 | `tests/test_hermes_plugin_install.py`: fehlendes Manifest, Master aus, fehlendes Home, Ziel-Symlink, fremder Ordner, Pfad-Escape je rc 1; Symlink auch mit `--force` rc 1; Trust-Hinweis stderr |
| AC-7 | IC-11, IC-14 | W0b-T4 | `tests/test_hermes_plugin_shell.py`: Version `"unknown"`/`0.23.5`/unparsebar, fehlende Seams ⇒ `HermesPluginGuardError` vor jeder Registrierung; `0.23.6` plus Seams registriert; Manifest-/Hash-Fehler fail-closed |
| AC-8 | IC-5 | W0b-T1, W0b-T4, W2-T1, W2-T2, W2-T4 | `model_range`-Klemme/Overrides/`ignore-tiers` in `tests/test_hermes_plugin_shell.py`; keine Modell-ID-Muster in PAL/Manifest/Skills/Routen; `DelegationRouteError`; `tiers_by_size`-Tests |
| AC-9 | IC-12 | W0b-T3, W0b-T7 | Inaktive Rolle fehlt in Skills/Routen (`test_hermes_plugin_export.py`); Legacy mit Projektkontext nutzt `ActiveSet`; ohne Projektkontext dokumentierte Abweichung + Testpin (`test_hermes_plugin_fleet_and_legacy.py`) |
| AC-10 | IC-3, IC-7, IC-8 | W0b-T6, W0b-T7, W1-T5, W2-T3 | Secret-/Leckmuster-Tests über generierte Dateien/Fleet-Payloads; MCP-Export lässt Secret-Felder weg; Projekt-Config-Allowlist; `get-config` redigiert |
| AC-11 | IC-10 | W1-T1 | `tests/test_hermes_plugin_commands.py`: 1:1-Mengengleichheit Name+Quelle, keine Duplikate/Auslassungen, Handler ohne `sync.py`-Aufruf, Seam-Signaturen, Flag ohne Master inert |
| AC-12 | IC-9 | W1-T2, W1-T5 | `tests/test_hermes_plugin_dashboard.py`: GET `status`/`routes` redigiert, 401 ohne Auth, 404 unbekanntes Profil, 404/405 für Mutationen, Origin nur Cookie/OAuth, 503 bei ungültigem Manifest, Projekt-Plugin ohne Mount |
| AC-13 | IC-2, IC-4 | W0b-T5, W0b-T8 | Sentinel-Test unter `$HERMES_HOME` (`sync.py`, `--check`, Test-Repo-Pfad) unverändert; Import-Guard `hermes_plugin_install` nicht in `sync_pipeline.py`/`hermes_plugin.py` |
| AC-14 | IC-7 | W0b-T6, W1-T4 | `tests/test_hermes_plugin_features.py` (Default byte-identisch, Komponenten-Flag ohne Master Warnt, Referenzen + `sha256` + Index, Prune/Rollback je Feature, keine erfundenen Seams) |
| AC-15 | IC-13 | W0b-T3, W0b-T4, W0b-T5, W0b-T6, W1-T5 | Manifest-Pfade mit `../x`/absolut/Backslash/Symlink-Escape abgelehnt; Writer skippt/warnt; Install-Symlink rc 1 auch mit `--force`; Projekt-Plugin untrusted |
| AC-16 | IC-6 | W0b-T3, W0b-T4, W1-T3 | `roles/agent-meta-<role>/SKILL.md` mit `name: agent-meta-<role>`; Persona byte-gleich zu `render_standalone_agent` ohne Plugin-Flags; `standalone/agents/**` unverändert; `ctx.register_skill` gültige Namen/Pfade, ungültige sichtbar gemeldet |
| AC-17 | IC-8 | W0b-T7, W2-T3, W2-T4 | `fleet-status-v1.providers` enthält `"Hermes"` nur bei aktivem Provider; `put-config` auf `plugins`/`hermes`/`hermes-plugin` abgelehnt; `get-config`/Logs redigiert; kein neuer Netzwerk-Client |
| AC-18 | IC-1, IC-2, IC-4, IC-5, IC-7 | W0b-T8, W0b-T5, W0b-T6, W1-T1, W2-T2 | Doppel-Sync + Doppel-Install byte-identisch, stabiler `content-hash`, Index/Marker unverändert, `--check` driftfrei; Rücknahme Flag/Rolle rollt managed Dateien konsistent zurück; Manifest-Minor-Kompatibilität |

**Datei-Abdeckung (53/53 einzigartige Repo-Dateien, 59 Berührungen).**
W0a (7): `docs/adr/0016-hermes-provider-target.md`, `docs/adr/0017-hermes-thin-plugin.md`, `docs/adr/0018-hermes-fleet-speaker.md`, `docs/adr/0019-hermes-model-range-routing.md`, `docs/adr/0020-hermes-plugin-install-contract.md` (W0a-T0); `docs/analysis/runbooks/hermes-o19-runtime-probe.md` (W0a-T1); `docs/analysis/evidence/2026-12-15-hermes-runtime-probe.md` (W0a-T2).
W0b (32): `config/ai-providers.yaml`, `config/provider-capabilities.yaml`, `config/provider-bootstrap.yaml`, `config/delegation-syntax.yaml`, `config/project-config.schema.json`, `tests/test_hermes_provider_pal.py` (W0b-T1); `tests/test_capability_keys_ic09.py`, `tests/conftest.py`, `tests/test_provider_three_file_invariant.py`, `tests/test_provider_agnostic_dispatch.py`, `tests/test_provider_config_contracts.py`, `tests/test_subagent_controls.py`, `tests/test_subagent_lifecycle_hooks.py`, `tests/test_claude_hook_mechanics.py`, `tests/test_topology_capability_invariant.py`, `tests/test_topology_probe_evidence.py`, `tests/test_ask_user_capability.py` (W0b-T2); `scripts/lib/hermes_plugin.py` (W0b-T3, W0b-T4, W0b-T6), `scripts/lib/sync_pipeline.py`, `scripts/lib/cli_commands.py`, `tests/test_hermes_plugin_export.py` (W0b-T3); `tests/test_hermes_plugin_shell.py` (W0b-T4); `scripts/hermes_plugin_install.py`, `scripts/lib/hermes_plugin_install.py`, `tests/test_hermes_plugin_install.py` (W0b-T5); `tests/test_hermes_plugin_features.py` (W0b-T6); `scripts/hermes_export.py`, `docs/howto/hermes-skill-pack.md`, `docs/howto/hermes-plugin.md`, `docs/api/fleet-api-reference.md`, `tests/test_hermes_plugin_fleet_and_legacy.py` (W0b-T7); `tests/test_hermes_plugin_determinism.py` (W0b-T8).
W1 (7 neue + 3 Wiederverwendungen): `scripts/lib/hermes_plugin.py` (W1-T1..T4), `config/provider-capabilities.yaml` (W1-T4), `docs/howto/hermes-plugin.md` (W1-T5), `tests/test_hermes_plugin_commands.py` (W1-T1), `tests/test_hermes_plugin_dashboard.py`, `docs/api/hermes-plugin-api.md` (W1-T2), `tests/test_hermes_plugin_dod_status.py`, `tests/test_hermes_plugin_manifest_v1_1.py` (W1-T3), `tests/test_hermes_plugin_w1_features.py` (W1-T4), `tests/test_hermes_plugin_w1_security.py` (W1-T5).
W2 (7 neue Repo-Pfade + 3 Wiederverwendungen): `scripts/lib/hermes_plugin_presets.py`, `tests/test_hermes_plugin_presets.py` (W2-T1); `scripts/lib/hermes_plugin.py`, `tests/test_hermes_plugin_tiers_by_size.py` (W2-T2); `scripts/lib/hermes_plugin_status.py`, `scripts/admin-server.py`, `tests/test_hermes_plugin_status_bridge.py` (W2-T3); `docs/api/fleet-api-reference.md`, `docs/howto/hermes-plugin.md`, `tests/test_hermes_plugin_w2_contracts.py` (W2-T4).

**Ownership- und Parallel-Disziplin.** Parallelgruppen nur bei disjunkter Dateiliste: **PG-W0a-A** {W0a-T0, W0a-T1}; **PG-W0b-A** {W0b-T2, W0b-T3}; **PG-W0b-B** {W0b-T5, W0b-T6}; **PG-W2-A** {W2-T1, W2-T2, W2-T3}. Alle anderen Tasks sind sequenziell (`Depends on:`). `scripts/lib/hermes_plugin.py` wird bewusst sequenziell über W0b-T3 → W0b-T4 → W0b-T6 → W1-T1 → W1-T2 → W1-T3 → W1-T4 → W2-T2 geführt; keine Parallelgruppe enthält diesen Pfad doppelt. `config/provider-capabilities.yaml` wird sequenziell in W0b-T1 und W1-T4 berührt; `docs/howto/hermes-plugin.md` sequenziell in W0b-T7, W1-T5 und W2-T4; `docs/api/fleet-api-reference.md` sequenziell in W0b-T7 und W2-T4.

**Verbleibende Vorbehalte.** Gate 1 (Spec + Plan `APPROVED`) ist am 2026-12-20 geschlossen, Gate 3 (ADR-Serie 0016–0020) committet, Gate 2 (O19) am 2026-12-21 ausgeführt (`TEILWEISE`, W0b-Freigabe ja). W0b ist umgesetzt; **W1/W2 starten nicht**, bevor die O19-Restpunkte nachgezogen sind. Runtime-abhängige Aussagen bleiben `[R-O19]`, auch wenn O19 sie für 1.0.6 gemessen hat. Alle 18 ACs sind mindestens einem Task mit messbarem Nachweis zugeordnet; jede Repo-Datei aus File Structure steht in einem `Files:`-Block; keine Platzhalter-Token im Plantext; `standalone/agents/**` und Golden-Fixtures bleiben unverändert.
