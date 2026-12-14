---
pipeline_stages:
  implement: 1   # Stage `implement` (plan-driven) -> Task PE-01; alle Tasks sind Implementierungs-Tasks
status: umgesetzt
date: 2026-12-13
rev: 1
issue: "#1535"
part: "2 (component bundling)"
klasse: M (5 Kerndateien + Docs/Version)
branch: feat/1535-plugin-component-bundling
source: "Issue #1535 (Scope-Entscheidung 2026-12-13 durch Parent-Auftrag)"
---

# Antigravity Plugin Components (#1535, Teil 2) Implementation Plan

> Status: umgesetzt · Rev. 1 (2026-12-13)
> **Spec:** `docs/specs/2026-12-14-antigravity-plugin-components-1535-spec.md` — `spec-id: SPEC-antigravity-plugin-components-1535` (Retro-Spec, `Status: APPROVED (2026-12-14)`)
>
> **Scope-Basis:** Issue #1535 und der am 2026-12-13 vom Parent-Auftrag entschiedene Scope. Es gibt
> (noch) keine separate freigegebene Spec-Datei; die dokumentierten Harness-Fakten sind unten mit
> URL + Abrufdatum belegt.

**Goal:** Den bisher manifest-only Antigravity-Plugin-Export um **Skills** und **MCP-Server** erweitern
— jede Komponente hinter ihrem eigenen Opt-in-Capability-Flag (Default `false` überall), abhängig vom
bestehenden `antigravity-plugin-export`. Rules, Hooks und Agents werden **nicht** gebündelt.

**Architecture:** Der Writer `scripts/lib/plugin_export.py` wird von „schreibe genau `plugin.json`"
zu einem **Reconcile** über eine gewünschte Dateimenge: gewünschte Dateien werden geschrieben, nicht
mehr gewünschte verwaltete Dateien entfernt, leere Verzeichnisse bottom-up gepruned, der
`.agent-meta-managed`-Index wird auf die gewünschte Menge zurückgeschrieben. Jede Komponente wird
durch `provider_capability_flag_enabled` (strict bool) gate-gehalten; kein Provider-Name im Code.
Quellen sind die bereits in diesem Sync-Lauf geschriebenen Workspace-Artefakte (`skills_dir`,
committed MCP-Datei aus `mcp-config.committed-file`).

**Tech Stack:** Python 3.9+ (stdlib), PyYAML, pytest; Markdown/YAML/JSON.

## Warum nur Skills und MCP

Antigravity-Doku (abgerufen 2026-12-13):

- https://antigravity.google/docs/build-plugins
- https://antigravity.google/docs/plugins
- https://antigravity.google/docs/hooks
- https://antigravity.google/docs/customization-discovery

| Komponente | Dokumentierte Semantik | Entscheidung |
|---|---|---|
| Skills (`skills/<name>/SKILL.md`) | additiv, namensraumt `<plugin>:<skill>` | **bündeln** (opt-in) |
| MCP (`mcp_config.json` → `mcpServers`) | additiv, Server-Keys namensraumt `<plugin-name>_<server-key>` | **bündeln** (opt-in) |
| Rules (`rules/AGENTS.md`, `rules/<name>.md`) | „loads every rule it finds" → doppelte Injektion | **nicht bündeln** (deferred) |
| Hooks (`hooks.json`) | Plugin-Hooks laufen zusätzlich zu Workspace-Hooks → doppelte Ausführung | **nicht bündeln** (deferred) |
| Agents (`agents/<name>.md`) | Priorität bei Namenskonflikt nicht dokumentiert | **nicht bündeln** (deferred) |

## Global Constraints

- **Byte-identischer Default:** beide neuen Flags `false` überall ⇒ `python3 scripts/sync.py --check`
  meldet 0 Actions; das gerenderte Output ändert sich nicht.
- **Capability-driven:** Verhalten hängt ausschließlich an `provider_capability_flag_enabled(...)`.
  Kein `if provider == ...` in `plugin_export.py`/`sync_pipeline.py`; der Doc-Invariantentest
  (`tests/test_antigravity_capability_flags.py`) muss grün bleiben.
- **Strict bool:** nur ein echtes `true` aktiviert; `None`, `0`, `1`, `"true"`, `[]`, `{}` nie.
- **Abhängigkeit:** Komponenten-Flags sind inert ohne `antigravity-plugin-export`. Ist ein
  Komponenten-Flag `true`, aber das Export-Flag `false`, wird **gewarnt** und nur Rollback gemacht.
- **Managed only:** `.agent-meta-managed` listet **jede** vom Writer erzeugte Datei
  (plugin-relativ, POSIX). Projekt-eigene Dateien/Ziele ohne Index-Eintrag werden nie überschrieben
  (Warnung, Ziel wird in diesem Lauf ausgelassen).
- **Rollback:** Flag aus ⇒ die zugehörigen verwalteten Dateien werden entfernt; projekt-eigene
  Dateien im selben Verzeichnis bleiben; leere Verzeichnisse, die nur durch Entfernen verwalteter
  Dateien leer wurden, werden gepruned.
- **Idempotenz:** zweiter Lauf ohne Änderung ⇒ keine Actions.
- **Dry-Run:** loggt Actions, schreibt/löscht/pruned nichts.
- **Sicherheit:** `plugin_dir` läuft durch `safe_path`; Index-Einträge sind Daten und dürfen nie
  außerhalb von `plugin_dir` löschen (Traversal/absolute Pfade: Warnung + Skip).
- **Atomar:** jede Datei über `write_atomic` (Text) bzw. `write_atomic(..., mode="wb")` (Binär).
- **TDD pro Task:** Test (fail) → Implementierung → Test (pass) → Commit.
- **pytest:** `--basetemp=/var/tmp/agent-meta-pytest` (außerhalb des Arbeitsbaums).
- Conventional Commits, Englisch, erste Zeile ≤ 72 Zeichen.
- Keine Worktree-Isolation.

## File Structure

**Modify (Ownership):**

- `scripts/lib/plugin_export.py` — neue Capability-Konstanten, Desired-Set-Planner, Reconcile,
  Directory-Pruning, Skills-/MCP-Quellen.
- `scripts/lib/sync_pipeline.py` — `sync_plugin_export`-Aufruf ans Ende des Per-Provider-Blocks
  (nach `sync_external_skills_for_provider`), damit die Skill-Quelle vollständig ist.
- `scripts/lib/cli_commands.py` — Test-Repo-Pfad: gleiche Reihenfolge (Mirror), sonst No-op.
- `config/provider-capabilities.yaml` — zwei neue Flags im Plugins-Kommentar (echte Doc-Gruppe
  getrennt von der bestehenden) und in **allen neun** Provider-Records (Default `false`).
- `tests/test_antigravity_plugin_export.py` — neue Testfälle.
- `tests/test_antigravity_capability_flags.py` — neue Flags in `FLAG_DOC_URLS` (+ Datum).
- `docs/providers/gemini-cli.md` — Abschnitt „Antigravity-Mechaniken (opt-in, #1535)" aktualisieren.
- `docs/INDEX.md` — Plan-Eintrag.
- `CHANGELOG.md` — Eintrag unter `[Unreleased] → Added`.
- `VERSION` (+ versionstragende Managed Blocks in `AGENTS.md`/`CLAUDE.md` via Sync) — Bump.

**Bewusst unverändert:**

- `plugin.json`-Manifest-Keys (`$schema`, `name`, `displayName`, `version`, `description`) — keine
  erfundenen Felder.
- `antigravity-json-adapter.sh` (v1.4.0, Teil 1).
- Rules-/Hooks-/Agents-Bündelung (deferred, siehe Tabelle).
- `tests/test_antigravity_plugin_export.py`-Bestehtests: sie müssen unverändert grün bleiben.

---

### Task PE-01: Capability-Flags `antigravity-plugin-skills` und `antigravity-plugin-mcp`

**Files:** Modify `config/provider-capabilities.yaml`; Modify `tests/test_antigravity_capability_flags.py`
**Interfaces:**
- Produces: `capabilities.<Provider>.antigravity-plugin-skills` (bool), `capabilities.<Provider>.antigravity-plugin-mcp` (bool) — alle neun Provider, alle `false`.
- Consumes: bestehende Plugins-Doc-Gruppe (`config/provider-capabilities.yaml:306-314`), Wiederholungsmuster der #1535-Flags (`:419` usw.), Invariantentest-Muster (`tests/test_antigravity_capability_flags.py:44-84`).
**Depends on:** keine

- [x] Step 1: In `tests/test_antigravity_capability_flags.py` `FLAG_DOC_URLS` um `antigravity-plugin-skills` und `antigravity-plugin-mcp` (URLs: `/docs/plugins`, `/docs/build-plugins`) erweitern; Datumserwartung pro Flag einführen (`FLAG_RETRIEVED`, Default `2026-11-30`, neue Flags `2026-12-13`) und `assert_flag_documented(..., retrieved=...)` aufrufen.
- [x] Step 2: `python3 -m pytest tests/test_antigravity_capability_flags.py -q --basetemp=/var/tmp/agent-meta-pytest` → fail (Flags fehlen).
- [x] Step 3: In `config/provider-capabilities.yaml` eine **eigene** Kommentar-Gruppe „plugin components (2 flags)" mit Beschreibung und `# Doc: https://antigravity.google/docs/plugins and https://antigravity.google/docs/build-plugins (retrieved 2026-12-13).` anlegen; beide Flags in allen neun Provider-Records als `false` mit kurzem Issue-Kommentar ergänzen (Gemini: echte Bedeutung; andere: `no Antigravity surface`).
- [x] Step 4: `python3 -m pytest tests/test_antigravity_capability_flags.py -q --basetemp=/var/tmp/agent-meta-pytest` → pass.
- [x] Step 5: `python3 scripts/sync.py --check` → exit 0, keine Actions (Default unverändert).
- [x] Step 6: Commit `feat: add opt-in plugin component capability flags (#1535)`.

**Akzeptanz:** Alle neun Provider tragen beide Keys als bool `false`; Header-Gruppe nennt beide URLs + `retrieved 2026-12-13`; `sync.py --check` unverändert.

---

### Task PE-02: Reconcile-Kern im Plugin-Writer (ohne neue Komponenten)

**Files:** Modify `scripts/lib/plugin_export.py`; Modify `tests/test_antigravity_plugin_export.py`
**Interfaces:**
- Produces: `_desired_plugin_files(config, agent_meta_root, provider_config, capabilities) -> dict[str, bytes]` (plugin-relative POSIX-Pfade → Bytes); `_reconcile_plugin_dir(plugin_dir, index_path, desired, project_root, log, dry_run)`; `_prune_empty_parents(path, stop, dry_run)`.
- Consumes: `_read_index` (`plugin_export.py:87-94`), `_remove_managed`-Sicherheitslogik (`:105-141`), `is_unchanged`/`safe_path`/`write_atomic` (`scripts/lib/io.py`), `provider_capability_flag_enabled`.
- Öffentliche Signatur `sync_plugin_export(...)` bleibt **unverändert**.

**Depends on:** PE-01

- [x] Step 1: Tests für den Reconcile-Kern schreiben, die das heutige Verhalten festnageln: manifest-only Index-Inhalt exakt `plugin.json\n`; Projekt-eigenes `plugin.json` unverändert + 1 Warnung; Rollback entfernt `plugin.json` + Index und das leere Verzeichnis; Index-Traversal löscht nichts; `nested-dir` (Nicht-Datei-Indexeintrag) bleibt Verzeichnis.
- [x] Step 2: `python3 -m pytest tests/test_antigravity_plugin_export.py -q --basetemp=/var/tmp/agent-meta-pytest` → fail.
- [x] Step 3: `plugin_export.py` umbauen: `_desired_plugin_files` liefert bei aktivem Export `{MANIFEST_NAME: manifest_bytes}`, sonst `{}`. `_reconcile_plugin_dir`:
      1. Index lesen; für jeden Index-Eintrag **nicht** in `desired`: `safe_path` prüfen (Warnung+Skip bei Escape), nur `is_file()` löschen (Log `DELETE`), danach `_prune_empty_parents(target.parent, stop=plugin_dir)`.
      2. Für jedes `desired`-Ziel: existiert und nicht im Index ⇒ Warnung „not managed", Ziel auslassen; sonst `is_unchanged` ⇒ `note_unchanged`; sonst `CREATE`/`UPDATE` loggen und (nicht dry-run) `write_atomic`.
      3. Index auf sortierte `desired`-Keys schreiben; leer ⇒ Index löschen und `plugin_dir` prunen.
- [x] Step 4: `_remove_managed` durch `_reconcile_plugin_dir` ersetzen; `sync_plugin_export` ruft nur noch Resolve + Desired + Reconcile. Abhängigkeits-Warnung (Komponenten-Flag ohne Export-Flag) hier einbauen, aber in diesem Task ohne Komponenten.
- [x] Step 5: Tests erneut → pass; alle 12 Bestehtests unverändert grün.
- [x] Step 6: `python3 scripts/sync.py --check` → exit 0, keine Actions.
- [x] Step 7: Commit `refactor: reconcile managed plugin files instead of manifest-only write (#1535)`.

**Akzeptanz:** Bestehende 12 Tests grün ohne Änderung; Index-Inhalt manifest-only byte-identisch zu heute; Rollback pruned nur Elternketten gelöschter verwalteter Dateien (kein fremdes leeres Verzeichnis).

---

### Task PE-03: Skills-Bündelung hinter `antigravity-plugin-skills`

**Files:** Modify `scripts/lib/plugin_export.py`; Modify `tests/test_antigravity_plugin_export.py`
**Interfaces:**
- Produces: `CAPABILITY_PLUGIN_SKILLS = "antigravity-plugin-skills"`; `PLUGIN_SKILLS_DIR = "skills"`; `_skill_component(project_root, provider_config) -> dict[str, bytes]` (z. B. `skills/<name>/SKILL.md`, `skills/<name>/scripts/x.sh`).
- Consumes: `provider_config["skills_dir"]` (die im selben Lauf beschriebene Workspace-Skill-Wurzel), `_desired_plugin_files` aus PE-02, `safe_path`.

**Depends on:** PE-02

- [x] Step 1: Tests: (a) Flag aus ⇒ kein `skills/` (Default); (b) Export+Skills an ⇒ jede Skill-Datei kopiert, inkl. Multi-File-Skill (`SKILL.md`, `scripts/run.sh`, `references/x.md`), `.agent-meta-managed` **nicht** kopiert; (c) Index listet alle `skills/...`-Pfade; (d) zweiter Lauf idempotent; (e) Skills-Flag aus bei Export an ⇒ `skills/` entfernt, `plugin.json` bleibt, Index = `plugin.json`; (f) Export aus bei Skills an ⇒ Rollback komplett + Warnung; (g) fehlendes/leeres `skills_dir` ⇒ kein `skills/`, keine Warnung; (h) Binärdatei wird byte-exakt kopiert; (i) ausführbare Datei behält ihr Exec-Bit; (j) Symlink wird übersprungen + gewarnt.
- [x] Step 2: `python3 -m pytest tests/test_antigravity_plugin_export.py -q --basetemp=/var/tmp/agent-meta-pytest` → fail.
- [x] Step 3: `_skill_component` implementieren: `skills_dir = provider_config.get("skills_dir")`; fehlt/leer ⇒ `{}`. `safe_path(project_root, skills_dir)`; jede direkte Unterverzeichnis-Kinddatei rekursiv via `rglob("*")`, nur reguläre Dateien, Symlinks (`is_symlink`) überspringen + Warnung, Root-Indexdatei `MANAGED_INDEX_NAME` überspringen. Rel-Pfad `skills/<skill-rel>`. Inhalt binär lesen; Schreibmodus per Ziel-Endung/Quelle: Bytes über `write_atomic(..., mode="wb")`; nach dem Schreiben `os.chmod` auf `stat.S_IMODE(src.stat().st_mode)` für neue Dateien (Exec-Bit).
- [x] Step 4: In `_desired_plugin_files`: wenn Export an **und** `provider_capability_flag_enabled(capabilities, CAPABILITY_PLUGIN_SKILLS)` ⇒ `_skill_component` einmischen. Index-Vergleich für Binärdateien über `read_bytes()` (lokaler `_unchanged_bytes`).
- [x] Step 5: Tests erneut → pass; `python3 scripts/sync.py --check` → exit 0.
- [x] Step 6: Commit `feat: bundle workspace skills into the opt-in Antigravity plugin (#1535)`.

**Akzeptanz:** Bei Flag `false` kein Byte Unterschied; bei `true` ist der Skill-Baum vollständig (mehrere Dateien, Binär, Exec-Bit) und der Rollback entfernt nur verwaltete Dateien.

---

### Task PE-04: MCP-Bündelung hinter `antigravity-plugin-mcp`

**Files:** Modify `scripts/lib/plugin_export.py`; Modify `tests/test_antigravity_plugin_export.py`
**Interfaces:**
- Produces: `CAPABILITY_PLUGIN_MCP = "antigravity-plugin-mcp"`; `PLUGIN_MCP_NAME = "mcp_config.json"`; `_mcp_component(project_root, provider_config) -> dict[str, bytes]`.
- Consumes: `provider_config["mcp-config"]["committed-file"]` (die im selben Lauf geschriebene MCP-Datei), deren Top-Level-Key `mcpServers` (`scripts/lib/mcp_provider_config.py:1306-1309`), `_desired_plugin_files` aus PE-02.

**Depends on:** PE-03

- [x] Step 1: Tests: (a) Flag aus ⇒ kein `mcp_config.json`; (b) an ⇒ Datei enthält exakt `{"mcpServers": <original>}` (indent 2, `ensure_ascii=False`), Index enthält `mcp_config.json`; (c) idempotent; (d) Rollback entfernt nur `mcp_config.json`; (e) committed-Datei fehlt ⇒ keine Datei + Warnung; (f) Datei ohne `mcpServers` oder ungültiges JSON ⇒ keine Datei + Warnung; (g) projekt-eigenes `mcp_config.json` ohne Index bleibt unverändert + Warnung; (h) `mcpServers: {}` ⇒ leeres Objekt wird geschrieben (dokumentierte Form) oder bewusst weggelassen — entscheide: leeres `mcpServers` schreibt **nichts** (kein leeres Plugin-Artefakt) und wird getestet.
- [x] Step 2: `python3 -m pytest tests/test_antigravity_plugin_export.py -q --basetemp=/var/tmp/agent-meta-pytest` → fail.
- [x] Step 3: `_mcp_component` implementieren: committed-file auflösen (`safe_path`), JSON lesen; `mcpServers` als dict nicht-leer ⇒ `json.dumps({"mcpServers": servers}, indent=2, ensure_ascii=False, sort_keys=True) + "\n"` als `mcp_config.json`. Fehlerfälle warnen, nie crashen.
- [x] Step 4: In `_desired_plugin_files` analog zu PE-03 einmischen (Export an + MCP-Flag).
- [x] Step 5: Tests erneut → pass; `python3 scripts/sync.py --check` → exit 0.
- [x] Step 6: Commit `feat: bundle workspace MCP servers into the opt-in Antigravity plugin (#1535)`.

**Akzeptanz:** Nur `mcpServers` wird exportiert (keine Settings-Keys), namensraum-sicher durch Plugin-Namespacing; Fehlerfälle sind Warnungen ohne Traceback.

---

### Task PE-05: Aufruf-Reihenfolge der Quellen

**Files:** Modify `scripts/lib/sync_pipeline.py`; Modify `scripts/lib/cli_commands.py`
**Interfaces:**
- Produces: Garantie, dass `sync_plugin_export` nach allen `skills_dir`- und MCP-Writern des Providers läuft.
- Consumes: aktueller Aufruf (`sync_pipeline.py:1890-1896`), MCP-Writer (`:1786`), External-Skills-Writer (`:1976`), Test-Repo-Mirror (`cli_commands.py:399-404`).

**Depends on:** PE-04

- [x] Step 1: Prüfen, ob im Test-Repo-Pfad (`cli_commands.py`) External Skills geschrieben werden; wenn ja, dort ebenfalls nachordnen. Wenn nicht: Kommentar, dass der Mirror keine External Skills schreibt, und unverändert lassen.
- [x] Step 2: `sync_plugin_export(...)` in `sync_pipeline.py` vom heutigen Ort an das Ende des Per-Provider-Blocks (nach `sync_external_skills_for_provider`, vor dem Block-Ende) verschieben; Kommentar: „runs last so bundled skills see every skills_dir writer of this run".
- [x] Step 3: `python3 scripts/sync.py --check` → exit 0, keine Actions (Reihenfolge ohne Flags irrelevant).
- [x] Step 4: `python3 -m pytest tests/test_antigravity_plugin_export.py tests/test_sync_order*.py -q --basetemp=/var/tmp/agent-meta-pytest` (falls Order-Test existiert; sonst nur die Plugin-Tests).
- [x] Step 5: Commit `refactor: run the plugin export after all skills writers (#1535)`.

**Akzeptanz:** Ein frischer Sync mit beiden Flags `true` bündelt externe Skills; Default unverändert.

---

### Task PE-06: Docs, CHANGELOG, Version, Rebaseline, DoD-Gate

**Files:** Modify `docs/providers/gemini-cli.md`, `docs/INDEX.md`, `CHANGELOG.md`, `VERSION`, `AGENTS.md`, `CLAUDE.md`; ggf. Pins/Fixtures via `scripts/rebaseline.py`
**Interfaces:**
- Produces: dokumentierte Flag-Tabelle, Changelog-Eintrag, konsistente Version.

**Depends on:** PE-05

- [x] Step 1: `docs/providers/gemini-cli.md` Abschnitt (#1535): zwei neue Tabellenzeilen; den Absatz „Der Plugin-Export ist bewusst manifest-only …" ersetzen durch: Skills und MCP sind opt-in bündelbar (additiv/namensraumt), Rules/Hooks/Agents bleiben bewusst ausgeschlossen mit Begründung (doppelte Injektion/Ausführung bzw. undokumentierte Konfliktpriorität) + Doc-URLs + Abrufdatum 2026-12-13.
- [x] Step 2: `docs/INDEX.md` Plan-Zeile ergänzen.
- [x] Step 3: `CHANGELOG.md` unter `[Unreleased] → Added`: ein Absatz mit Flags, Default, Scope-Abgrenzung, Tests.
- [x] Step 4: `VERSION` gemäß `conventions`-Skill bumpen (neue Capability-Keys; Beta-Inkrement). Danach `python3 scripts/sync.py` (versionstragende Managed Blocks in `AGENTS.md`/`CLAUDE.md`).
- [x] Step 5: `python3 scripts/rebaseline.py --check-only` → Drift messen. Erwartet: nur Versions-bedingte Keys/Files. Falls Drift: `python3 scripts/rebaseline.py --reason "version bump for #1535 plugin components"` (bei Gate-Verstoß `--expect`/`--expect-key` **begründet** ergänzen). Keine Capability-bedingte Rebaseline (Flags default false).
- [x] Step 6: Finales DoD-Gate:
      - `python3 -m pytest tests/test_antigravity_plugin_export.py tests/test_antigravity_capability_flags.py -q --basetemp=/var/tmp/agent-meta-pytest`
      - `python3 scripts/sync.py --check` → exit 0
      - `python3 scripts/sync.py --validate` → exit 0
      - `python3 scripts/rebaseline.py --check-only` → exit 0
      - `git grep -n "provider ==\|== \"Gemini\"" scripts/lib/plugin_export.py` → keine Treffer
- [x] Step 7: Commit `docs: document opt-in Antigravity plugin component bundling (#1535)`.

**Akzeptanz:** Alle Gate-Kommandos grün; kein Capability-bedingter Rebaseline-Eintrag; Docs nennen URL + Datum.

---

## Interfaces / Contracts

```python
# scripts/lib/plugin_export.py (neu)
CAPABILITY_PLUGIN_EXPORT = "antigravity-plugin-export"   # bestehend
CAPABILITY_PLUGIN_SKILLS = "antigravity-plugin-skills"   # neu
CAPABILITY_PLUGIN_MCP    = "antigravity-plugin-mcp"      # neu
MANIFEST_NAME    = "plugin.json"        # bestehend
PLUGIN_MCP_NAME  = "mcp_config.json"    # neu
PLUGIN_SKILLS_DIR = "skills"            # neu
MANAGED_INDEX_NAME = ".agent-meta-managed"  # bestehend, jetzt Mehrzeilen-Menge

def _desired_plugin_files(config, agent_meta_root, provider_config, capabilities) -> dict[str, bytes]: ...
def _reconcile_plugin_dir(plugin_dir, index_path, desired, project_root, log, dry_run) -> None: ...
def _mcp_component(project_root, provider_config) -> dict[str, bytes]: ...
def _skill_component(project_root, provider_config) -> dict[str, bytes]: ...

def sync_plugin_export(project_root, config, provider_config, capabilities,
                       log, dry_run, agent_meta_root=None) -> None: ...  # Signatur unverändert
```

Index-Format: eine Zeile pro Datei, plugin-relativ, POSIX, sortiert, UTF-8, LF.

## Edge Cases (verbindlich)

- **Flag-Abhängigkeit:** Komponenten-Flag `true` + Export-Flag `false` ⇒ Warnung, kein Schreiben, vollständiger Rollback (Export aus dominiert).
- **Teil-Rollback:** Skills aus, MCP an ⇒ nur `skills/**` entfernt; Manifest + `mcp_config.json` bleiben; Index neu geschrieben.
- **Projekt-eigene Ziele:** existierende Datei ohne Index-Eintrag ⇒ nie überschreiben (Warnung, Ziel auslassen). Gilt für `plugin.json`, `mcp_config.json` und jede Skill-Datei.
- **Index als Daten:** Traversal/absolute Pfade ⇒ Warnung + Skip; Verzeichnis-Eintrag ⇒ Skip (kein `unlink` auf Dir).
- **Leere Verzeichnisse:** nur Elternketten gelöschter verwalteter Dateien werden gepruned, nie fremde leere Verzeichnisse.
- **Dry-Run:** identische Action-Logs, aber kein `write_atomic`, kein `unlink`, kein `chmod`, kein Prune.
- **Idempotenz:** zweiter Lauf ⇒ `log.actions == []`.
- **Skills mit mehreren Dateien:** rekursiver Kopie inkl. `scripts/`, `references/`, `assets/`; Binärdateien byte-exakt; Exec-Bit aus der Quelle; Symlinks übersprungen.
- **MCP-Datei:** nur `mcpServers` wird kopiert, keine übrigen Settings; fehlend/leer/kaputt ⇒ Warnung, keine Datei; leeres `mcpServers` ⇒ keine Datei.
- **Quelle fehlt:** `skills_dir` oder committed MCP-Datei fehlt ⇒ No-op (keine Warnung bei fehlender Verzeichnis-Option; Warnung bei konfiguriertem, aber unlesbarem Pfad).
- **Unsichere `plugin_dir`:** `safe_path`-Fehler ⇒ Warnung, nichts geschrieben/gelöscht.

## Test-Liste

`tests/test_antigravity_plugin_export.py` (bestehend, erweitert):

1. `test_default_writes_nothing` (bestehend)
2. `test_non_bool_flag_never_enables` (bestehend; um die zwei neuen Flags parametrisieren)
3. `test_opt_in_writes_the_documented_manifest` (bestehend)
4. `test_export_is_idempotent` (bestehend)
5. `test_rollback_removes_managed_files_and_keeps_project_owned` (bestehend)
6. `test_rollback_removes_an_otherwise_empty_directory` (bestehend)
7. `test_rollback_never_deletes_outside_the_plugin_dir` (bestehend)
8. `test_rollback_skips_non_file_index_entries` (bestehend)
9. `test_project_owned_manifest_is_never_overwritten` (bestehend)
10. `test_unsafe_plugin_dir_is_refused` (bestehend)
11. `test_rollback_is_idempotent` (bestehend)
12. `test_no_plugin_dir_is_a_no_op` (bestehend)
13. `test_skills_flag_off_bundles_nothing` (PE-03)
14. `test_skills_bundle_copies_multi_file_skill` (PE-03)
15. `test_skills_bundle_skips_managed_index` (PE-03)
16. `test_skills_bundle_is_idempotent` (PE-03)
17. `test_skills_partial_rollback_keeps_mcp_and_manifest` (PE-03/PE-04)
18. `test_skills_flag_without_export_warns_and_writes_nothing` (PE-03)
19. `test_skills_bundle_copies_binary_and_exec_bit` (PE-03)
20. `test_skills_bundle_skips_symlink` (PE-03)
21. `test_mcp_flag_off_bundles_nothing` (PE-04)
22. `test_mcp_bundle_writes_only_mcp_servers` (PE-04)
23. `test_mcp_bundle_is_idempotent` (PE-04)
24. `test_mcp_bundle_missing_source_warns` (PE-04)
25. `test_mcp_bundle_invalid_json_warns` (PE-04)
26. `test_mcp_bundle_empty_servers_writes_nothing` (PE-04)
27. `test_project_owned_mcp_file_is_never_overwritten` (PE-04)
28. `test_dry_run_logs_actions_but_writes_nothing` (PE-02)
29. `test_index_lists_every_managed_file` (PE-02)
30. `test_rollback_prunes_only_managed_parent_chains` (PE-02)

`tests/test_antigravity_capability_flags.py` (erweitert): Dateninvariante für beide neuen Flags, Doc-URL + Datum.

## Validierungs-Kommandos (pro Task)

```bash
python3 -m pytest tests/test_antigravity_plugin_export.py -q --basetemp=/var/tmp/agent-meta-pytest
python3 -m pytest tests/test_antigravity_capability_flags.py -q --basetemp=/var/tmp/agent-meta-pytest
python3 scripts/sync.py --check
python3 scripts/sync.py --validate
python3 scripts/rebaseline.py --check-only
```

## Self-Review

- Jeder Task mappt auf genau eine Rolle (`developer`; PE-06 Docs/Version ebenfalls `developer`, DoD via `validator`).
- `Files:`/`Interfaces:` pro Task vollständig; `plugin_export.py` und die Testdatei werden nur sequenziell (PE-02 → PE-03 → PE-04) berührt ⇒ keine Parallel-Gruppe mit Dateiüberlappung.
- Jede Akzeptanz ist messbar (Test grün, `sync.py --check` exit 0, Index-Inhalt, Datei-Menge).
- `pipeline_stages.implement` deckt die plan-driven Stage ab.
- Kein Provider-Literal, kein erfundenes Manifest-Feld, kein Rules/Hooks/Agents-Bündel.
