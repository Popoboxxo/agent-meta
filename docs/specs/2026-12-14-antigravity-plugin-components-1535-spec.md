# Antigravity Plugin Component Bundling (#1535, Teil 2) — Spec

> Status: PROPOSED — **Retro-Spec: beschreibt den bereits implementierten Stand; die Freigabe fehlt und wird hiermit nachgeholt.**
> Rev. 1 (2026-12-14): aus dem implementierten Code abgeleitet, nicht vorab freigegeben.
> **Issue:** #1535 (offen), Teil 2 „component bundling"; Parent #1419 (Split 2026-12-09)
> **Basis:** Branch `feat/1535-plugin-component-bundling`, Commit `f551524b` — alle Zeilenanker in dieser Spec wurden gegen diesen Commit geprüft (Anhang A)
> **Klassifikation:** **M** (5 Kerndateien + Tests/Docs/Version)
> **Plan:** `docs/plans/2026-12-13-antigravity-plugin-components-1535-plan.md` (PE-01…PE-06, Status `umgesetzt`)
> **Trace-Anker:** `spec-id: SPEC-antigravity-plugin-components-1535`

## Problem

Der Antigravity-Plugin-Export in `scripts/lib/plugin_export.py` war **manifest-only**: er schrieb
genau `plugin.json` und sonst nichts. Damit war zwar ein Plugin-Verzeichnis vorhanden
(`.agents/plugins/<project-slug>/`), aber die beiden additiven Komponenten, die die Antigravity-Doku
für Plugins nennt, konnten nicht gebündelt werden:

- **Skills** (`skills/<name>/SKILL.md`, harness-namensraumt als `<plugin>:<skill>`),
- **MCP-Server** (`mcp_config.json`, Top-Level-`mcpServers`, Server-Keys namensraumt als
  `<plugin-name>_<server-key>`).

Der Writer kannte nur einen einzigen Zielpfad und konnte deshalb weder eine Dateimenge verwalten
noch eine zurückgenommene Komponente wieder entfernen. Ein nachträgliches Löschen war manuell.

## Ziel

Erweiterung des bestehenden Writers von „schreibe eine Manifest-Datei" zu einem **Reconcile über eine
gewünschte Dateimenge**, wobei jede Komponente hinter ihrem eigenen Opt-in-Capability-Flag liegt und
der Default-Output byte-identisch bleibt:

1. `_desired_plugin_files` berechnet die Sollmenge (`dict[str, bytes]`, plugin-relativ) aus Manifest,
   optional Skills-Baum und optional MCP-Config.
2. `_reconcile_plugin_dir` schreibt die Sollmenge, entfernt nicht mehr gewünschte **verwaltete**
   Dateien, pruned leere Verzeichnisse bottom-up und schreibt den `.agent-meta-managed`-Index auf die
   Sollmenge zurück.
3. Projekt-eigene Dateien im Plugin-Verzeichnis bleiben unberührt (Warnung statt Überschreiben).
4. Zwei neue Flags `antigravity-plugin-skills` und `antigravity-plugin-mcp` (Default `false` in allen
   neun Provider-Records), beide inert ohne `antigravity-plugin-export`.
5. `sync_plugin_export` läuft im Sync als **letzter** Per-Provider-Writer, damit der gebündelte
   Skills-Baum alle `skills_dir`-Schreiber des Laufs sieht.

## Nicht-Ziele

- **Mechanik-Gruppe 1 (events)** aus #1535 — `hook-stop`, `hook-pre-invocation`,
  `hook-post-invocation`, `hook-session-start`: separater Scope, nicht Teil von Teil 2.
- **Mechanik-Gruppe 3 (subagent fields)** aus #1535 — `antigravity-agent-main-agent`,
  `antigravity-agent-subagent`, `antigravity-agent-command-execution-policy`: separater Scope.
- **Rules-, Hooks- und Agents-Bündelung** in das Plugin: bewusst ausgeschlossen. Begründung ist im
  Code und in der Flag-Doku hinterlegt (`config/provider-capabilities.yaml:322-326`): der Harness
  lädt jede gefundene Rule und führt Plugin-Hooks zusätzlich zu Workspace-Hooks aus (doppelte
  Injektion/Ausführung); die Priorität bei Agent-Namenskonflikt ist nicht dokumentiert.
- **OS-/Provider-spezifische Sonderlogik:** kein `if provider == ...`. Verhalten hängt ausschließlich
  an Capability-Flags (`provider_capability_flag_enabled`).
- **Neue Manifest-Felder:** `plugin.json` behält `$schema`, `name`, `displayName`, `version`,
  `description`; `logo`/`suggestedPrompts` werden nicht erfunden.
- **Änderung der öffentlichen Signatur** von `sync_plugin_export`.

## Interface Contracts (Datei:Symbol, Signatur, Fehlerpfade)

Alle ICs liegen in `scripts/lib/plugin_export.py`, sofern nicht anders benannt. Konstanten
(`:37-65`): `CAPABILITY_PLUGIN_EXPORT = "antigravity-plugin-export"` (`:37`),
`CAPABILITY_PLUGIN_SKILLS = "antigravity-plugin-skills"` (`:40`),
`CAPABILITY_PLUGIN_MCP = "antigravity-plugin-mcp"` (`:43`),
`COMPONENT_CAPABILITIES: tuple[str, ...] = (CAPABILITY_PLUGIN_SKILLS, CAPABILITY_PLUGIN_MCP)` (`:47-50`),
`MANAGED_INDEX_NAME = ".agent-meta-managed"` (`:53`), `MANIFEST_NAME = "plugin.json"` (`:56`),
`PLUGIN_SKILLS_DIR = "skills"` (`:59`), `PLUGIN_MCP_NAME = "mcp_config.json"` (`:62`).

### IC-1: `scripts/lib/plugin_export.py:sync_plugin_export` — Einstiegspunkt (`:514-559`)

```python
def sync_plugin_export(
    project_root: Path,
    config: dict,
    provider_config: dict,
    capabilities: dict | None,
    log: SyncLog,
    dry_run: bool,
    agent_meta_root: Path | None = None,
) -> None
```

- **Rückgabe:** `None`; Wirkung ausschließlich über Dateisystem und `SyncLog`.
- **Ablauf:** `provider_config["plugin_dir"]` fehlt ⇒ sofortiger No-op (`:531-533`) · `safe_path`
  gegen `project_root` (`:535-536`) · Zielverzeichnis `plugin_dir / plugin_name(config)` (`:540`) ·
  `export_enabled` + `_warn_inert_component_flags` (`:543-546`) · `export_enabled and
  agent_meta_root is None` ⇒ Warnung + `return` (`:547-549`) · `_desired_plugin_files` (`:551-558`) ·
  `_reconcile_plugin_dir` (`:559`).
- **Fehlerpfade:** `ValueError` aus `safe_path` (unsafe `plugin_dir`) ⇒ Warnung
  `"plugin-export: unsafe plugin_dir ..."`, kein Schreiben/Löschen (`:537-539`). Kein `raise` nach
  außen; alle Fehler des Reconcile sind Warnungen.
- **Grenze:** Bei aktivem Export und `agent_meta_root is None` wird **nicht** reconciliert — ein
  früher verwalteter Export bleibt in diesem Lauf stehen (siehe F-10).

### IC-2: `scripts/lib/plugin_export.py:_desired_plugin_files` — Sollmengen-Planer (`:356-386`)

```python
def _desired_plugin_files(
    config: dict,
    agent_meta_root: Path | None,
    provider_config: dict,
    capabilities: dict | None,
    *,
    project_root: Path | None = None,
    log: SyncLog | None = None,
) -> dict[str, bytes]
```

- **Rückgabe:** `dict[str, bytes]`, Keys plugin-relativ und POSIX (`plugin.json`, `skills/<...>`,
  `mcp_config.json`). `agent_meta_root is None` ⇒ `{}` (`:372-373`); Export-Flag nicht strikt `true`
  ⇒ `{}` (`:374-375`) — die leere Sollmenge ist die Rollback-Anweisung.
- **Sollmenge:** Basis ist `{MANIFEST_NAME: <manifest json utf-8>}` (`:376-378`);
  `project_root is not None` ⇒ Skills (`:380-383`) und MCP (`:384-385`) nur bei aktivem jeweiligem
  Flag einmischen (`desired.update(...)`, Kollision würde überschreiben — praktisch ausgeschlossen,
  da nur `skills/`- und `mcp_config.json`-Keys dazukommen).
- **Fehlerpfade:** keine eigenen; Komponenten-Funktionen warnen und liefern `{}`-Teilmengen.
- **Grenze:** `project_root is None` ⇒ stillschweigend nur das Manifest.

### IC-3: `scripts/lib/plugin_export.py:_reconcile_plugin_dir` — Reconcile (`:403-511`)

```python
def _reconcile_plugin_dir(
    plugin_dir: Path,
    index_path: Path,
    desired: dict[str, bytes],
    project_root: Path,
    log: SyncLog,
    dry_run: bool,
) -> None
```

- **Schritt 1 — Entfernen (`:422-441`):** `managed = _read_index(index_path)` (`:422`);
  `managed - set(desired)` sortiert (`:425`), je Eintrag `_resolve_plugin_path(..., "managed index
  entry")` (`:426-428`); nur `is_file()` wird gelöscht (`:429-435`, Log `DELETE` "managed plugin
  export removed"). Danach `_prune_empty_parents(target.parent, plugin_dir, dry_run, set(stale))`
  (`:436-441`), Logging über `_log_pruned` (`DELETE` "empty plugin directory pruned", `:139-143`).
- **Schritt 2 — Schreiben (`:443-493`):** `to_manage = dict(desired)` (`:443`); je Eintrag
  `_resolve_plugin_path(..., "desired file")` (`:446`), `None` ⇒ `del to_manage[name]` (`:447-450`);
  `target.exists() and name not in managed` ⇒ projekt-eigen, Warnung "exists but is not managed by
  agent-meta", `del to_manage[name]` (`:452-460`); byte-gleich (`_unchanged_bytes`, `:146-148`) und
  Modus gleich ⇒ `note_unchanged` (`:475`); byte-gleich, Modus verschieden ⇒ `UPDATE` "plugin export
  (mode)" + `os.chmod` (`:461-474`); sonst `CREATE`/`UPDATE` + `write_atomic(target, content,
  mode="wb")` + `os.chmod` wenn `mode` gesetzt (`:477-487`).
- **Schritt 3 — Index (`:495-511`):** `keys = sorted(to_manage)`; nicht leer ⇒ Index-Inhalt
  `"".join(f"{key}\n")`, Schreiben nur bei Änderung (`:496-499`); leer und Index existiert ⇒ `DELETE`
  "managed plugin index removed", `unlink`, dann `_prune_empty_parents(plugin_dir,
  plugin_dir.parent, dry_run, planned)` (`:500-511`).
- **Fehlerpfade:** Index-Eintrag escaped `plugin_dir` ⇒ Warnung `"... escapes ... -- skipped"`,
  Skip (`:190-205`, genutzt in `:426-428` und `:446`); Nicht-Datei-Indexeintrag ⇒ Skip (`:429`);
  projekt-eigenes Ziel ⇒ Warnung + Auslassen (nicht indexiert); `OSError` bei `chmod` ⇒ Warnung
  "cannot chmod" (`:470-473`); `OSError` bei `write_atomic` (Verzeichnis am Zielpfad, Datei wo ein
  Elternverzeichnis erwartet wird) ⇒ Warnung "cannot write ... -- skipped" (`:488-493`), Sync läuft
  weiter — der Pfad bleibt dabei in `to_manage`, d. h. im Index.
- **Helfer-Kontrakte:** `_prune_empty_parents(path, stop, dry_run, planned_removals=frozenset()) ->
  list[Path]` (`:151-187`, `stop` ist die Containment-Grenze, `stop` selbst wird nie entfernt;
  Dry-Run entfernt nichts und behandelt `planned_removals` als bereits weg, `:172-178`);
  `_resolve_plugin_path(plugin_dir, name, log, label) -> Path | None` (`:190-205`);
  `_mode_differs(path, mode) -> bool` (`:208-213`, `OSError` ⇒ `False`);
  `_read_index(path) -> set[str]` (`:121-128`); `_project_relative(path, project_root) -> str`
  (`:131-136`, `ValueError` ⇒ voller Pfad);
  `class _PluginFile(bytes)` mit `mode: int | None = None` (`:68-77`) trägt die Quell-Bits als
  Attribut am Bytes-Wert.

### IC-4: `scripts/lib/plugin_export.py:_skill_component` — Skills-Bündelung (`:216-285`)

```python
def _skill_component(
    project_root: Path,
    provider_config: dict,
    log: SyncLog | None = None,
) -> dict[str, bytes]
```

- **Rückgabe:** `{"skills/<skill-name>/<pfad>": <bytes>}`; Quelle ist
  `provider_config["skills_dir"]` (`:230`).
- **Semantik:** fehlende/leere Option ⇒ `{}` ohne Warnung (`:231-232`); `skill_dir.is_symlink() or
  not skill_dir.is_dir()` ⇒ Skip (`:251-253`, nur direkte Unterverzeichnisse sind Skills);
  `rglob("*")` je Skill (`:254`); `rel = f"{PLUGIN_SKILLS_DIR}/{source.relative_to(skills_root).as_posix()}"`
  (`:255`); Symlink ⇒ Warnung "skipping symlink ... -- only regular skill files are bundled", Skip
  (`:256-262`); Nicht-Datei oder Name `== MANAGED_INDEX_NAME` ⇒ Skip (`:263-264`); Name mit `\n`/`\r`
  oder führenden/abschließenden Whitespace in einem Pfadteil ⇒ Warnung "cannot round-trip through the
  line-based index", Skip (`:265-274`); sonst Bytes lesen und Quell-Bits als `_PluginFile.mode`
  setzen (`:275-277`).
- **Fehlerpfade:** unsafe `skills_dir` (`ValueError` aus `safe_path`) ⇒ Warnung "unsafe skills_dir",
  `{}` (`:234-241`); Pfad existiert, ist aber kein Verzeichnis ⇒ Warnung "is not a directory --
  no skills bundled", `{}` (`:242-248`); `OSError` beim Lesen einer Datei ⇒ Warnung "cannot read
  skill file", diese Datei wird übersprungen (`:278-283`).
- **Grenze:** lose Dateien direkt in `skills_root` (kein Skill-Verzeichnis) werden stillschweigend
  nicht gebündelt.

### IC-5: `scripts/lib/plugin_export.py:_mcp_component` — MCP-Bündelung (`:288-353`)

```python
def _mcp_component(
    project_root: Path,
    provider_config: dict,
    log: SyncLog | None = None,
) -> dict[str, bytes]
```

- **Rückgabe:** `{"mcp_config.json": <bytes>}` mit `json.dumps({"mcpServers": servers}, indent=2,
  ensure_ascii=False, sort_keys=True) + "\n"` (`:350-353`); Quelle ist
  `provider_config["mcp-config"]["committed-file"]` (`:303-306`).
- **Fehlerpfade (jeweils Warnung + `{}`, kein `raise`):** fehlende/leere Option ⇒ stilles `{}`
  (`:307-308`); unsafe Pfad ⇒ "unsafe mcp-config committed-file" (`:310-318`); Datei fehlt ⇒
  "MCP config ... not found -- no MCP servers bundled" (`:319-325`); `OSError`/`UnicodeDecodeError`/
  `JSONDecodeError` ⇒ "cannot read MCP config" (`:326-334`); kein `mcpServers`-Objekt ⇒ "has no
  'mcpServers' object" (`:335-342`); leeres `mcpServers` ⇒ "has an empty 'mcpServers' -- no MCP
  servers bundled" (`:343-349`).
- **Grenze:** nur der Top-Level-Key `mcpServers` wird exportiert; alle übrigen Settings-Keys der
  committed Datei entfallen.

### IC-6: `scripts/lib/plugin_export.py:_warn_inert_component_flags` — Abhängigkeits-Warnung (`:389-400`)

```python
def _warn_inert_component_flags(
    capabilities: dict | None, export_enabled: bool, log: SyncLog,
) -> None
```

- **Rückgabe:** `None`. `export_enabled` ⇒ sofortiger `return` (`:393-394`); sonst je Flag aus
  `COMPONENT_CAPABILITIES`, das strikt `true` ist, eine Warnung (`:395-400`) mit dem Text
  `"plugin-export: <flag> is set but antigravity-plugin-export is off -- bundled component is not
  exported"`.
- **Fehlerpfade:** keine; die Warnung ist der einzige Effekt. Der Aufruf erfolgt **vor** dem
  `agent_meta_root`-Check (`:546`), damit die Warnung auch dann erscheint, wenn der Export gar nicht
  schreiben kann.

### IC-7: `scripts/lib/plugin_export.py:build_plugin_manifest` / `plugin_name` — Manifest (`:95-118`, `:80-92`)

```python
def build_plugin_manifest(config: dict, agent_meta_root: Path) -> dict
def plugin_name(config: dict) -> str
```

- **`plugin_name`:** `project.name` gewinnt über `variables.PROJECT_NAME` (`:86-90`), Slug
  `re.sub(r"[^a-z0-9]+", "-", str(name or "agent-meta").lower()).strip("-")` (`:91`), leerer Slug ⇒
  `"agent-meta"` (`:92`).
- **`build_plugin_manifest`:** genau fünf Keys — `$schema` (`PLUGIN_SCHEMA_URL`), `name`
  (`plugin_name`), `displayName` (`project.name` oder `name`), `version` (`read_version(agent_meta_root)`,
  Deferred Import aus `.config` gegen einen Importzyklus, `:112`), `description`
  (`variables.PROJECT_DESCRIPTION`, sonst `"agent-meta customizations for <name>"`) (`:113-118`).
- **Fehlerpfade:** keine eigenen; Nicht-Dict-`config`/fehlende Sektionen werden über
  `isinstance`-Guards zu Defaults.
- **Grenze:** keine weiteren Schema-Keys; `logo`/`suggestedPrompts` haben keine Datenquelle.

### IC-8: Capability-Flag-Kontrakt (`config/provider-capabilities.yaml`, `scripts/lib/providers.py`)

```python
# scripts/lib/providers.py:908-916
def provider_capability_flag_enabled(caps: dict | None, flag: str) -> bool
    return (caps or {}).get(flag) is True
```

- **Daten:** beide Flags stehen als bool `false` in **allen neun** Provider-Records —
  `antigravity-plugin-export`/`-skills`/`-mcp` auf `:435-437`, `:554-556`, `:689-691`, `:843-845`,
  `:955-957`, `:1075-1077`, `:1209-1211`, `:1333-1335`, `:1453-1455`. Doc-Gruppe mit URL und
  Abrufdatum: `:316-330` („plugin components (2 flags)", `retrieved 2026-12-13`).
- **Semantik:** nur ein echtes bool `true` aktiviert; `None`, `0`, `1`, `"true"`, `"True"`, `"yes"`,
  `[]`, `{}` nie.
- **Fehlerpfade:** kein Fehler — ein fehlender Key verhält sich wie `false` (fail-safe).
- **Invariante:** `tests/test_antigravity_capability_flags.py:45-65` pinnt Doc-URLs
  (`FLAG_DOC_URLS:49-51`) und Abrufdatum (`FLAG_RETRIEVED:60-62`, `"2026-12-13"` für beide neuen
  Flags).

## Datenfluss

```
config/provider-capabilities.yaml  (antigravity-plugin-export | -skills | -mcp, bool)
        │  provider_capability_flag_enabled(caps, flag)        providers.py:908
        ▼
sync_pipeline.py  (Per-Provider-Block, letzter Writer)
   sync_external_skills_for_provider(...)                        :1969
   sync_plugin_export(project_root, config, pc, caps, log, dry_run, agent_meta_root=...)
                                                                 :1977
        ▼
plugin_dir  = safe_path(project_root, provider_config["plugin_dir"]) / plugin_name(config)
index_path  = plugin_dir / ".agent-meta-managed"
        ▼
_desired_plugin_files(...) -> dict[str, bytes]
   plugin.json                                    (immer bei aktivem Export)
   skills/<skill>/<pfad>      <- skills_dir          (nur antigravity-plugin-skills)
   mcp_config.json            <- committed MCP file  (nur antigravity-plugin-mcp)
        ▼
_reconcile_plugin_dir(...)
   1. managed - desired  -> DELETE (nur is_file) -> prune bis plugin_dir
   2. desired            -> CREATE/UPDATE (write_atomic, mode="wb")
                            | note_unchanged
                            | UPDATE (mode) via os.chmod
                            | Warnung + Auslassen (projekt-eigen / unsafe)
   3. Index := sorted(to_manage)   (nur bei Änderung geschrieben)
      Index leer -> Index löschen -> prune plugin_dir bis plugin_dir.parent
        ▼
.plugin-Verzeichnis auf Disk + .agent-meta-managed + SyncLog
   (Warnungen: inert flag, unsafe path, not managed, symlink, round-trip,
    cannot read/write/chmod, empty mcpServers, escapes)
```

## Verhaltensverträge (implementiert)

| # | Vertrag | Implementierung | Beleg |
|---|---|---|---|
| 1 | **Default byte-identisch:** alle Flags `false` ⇒ `{}`-Sollmenge, kein Index, kein Verzeichnis | `_desired_plugin_files:374-375`, `_reconcile_plugin_dir:500-511` | `test_default_writes_nothing:75` |
| 2 | **Flag ohne Export:** Komponenten-Flag `true`, Export `false` ⇒ Warnung, Rollback, kein Komponenten-Schreiben | `_warn_inert_component_flags:389-400`, Aufruf `:546` | `test_skills_flag_without_export_warns_and_rolls_back:394` |
| 3 | **Export aus ⇒ Rollback:** verwaltete Dateien weg, projekt-eigene bleiben, Index weg, leere Ketten gepruned | `:422-441`, `:500-511` | `test_rollback_removes_managed_files_and_keeps_project_owned:121`, `..._an_otherwise_empty_directory:134`, `test_prune_stops_at_a_non_empty_parent:747` |
| 4 | **Idempotenz:** zweiter Lauf ohne Änderung ⇒ `log.actions == []`, Bytes unverändert | `_unchanged_bytes:461`, `note_unchanged:475`, Index-Schreibguard `:498` | `test_export_is_idempotent:110`, `test_skills_bundle_is_idempotent:369`, `test_mcp_bundle_is_idempotent:507` |
| 5 | **Index als Daten:** Traversal/absolute Einträge ⇒ Warnung + Skip; Nicht-Datei ⇒ Skip | `_resolve_plugin_path:190-205`, `:429` | `test_rollback_never_deletes_outside_the_plugin_dir:142`, `test_rollback_skips_non_file_index_entries:162` |
| 6 | **Projekt-eigenes Ziel:** existiert ohne Index-Eintrag ⇒ Warnung "not managed", Ziel ausgelassen und nicht indexiert | `:452-460` | `test_project_owned_manifest_is_never_overwritten:178`, `test_project_owned_mcp_file_is_never_overwritten:589`, `test_project_owned_skill_file_is_never_overwritten:623` |
| 7 | **Dry-Run:** identische Action-Logs (inkl. Index-DELETE und Prune), aber kein write/unlink/chmod/rmdir | `dry_run`-Guards `:434`, `:467`, `:480`, `:498`, `:504`, `_prune_empty_parents:172-178` | `test_dry_run_logs_actions_but_writes_nothing:222`, `test_dry_run_logs_index_removal_and_directory_prune:726` |
| 8 | **Symlink-Skip:** Symlink im Skills-Baum und Symlink am gewünschten Zielpfad ⇒ Warnung, Skip | `:256-262`, `_resolve_plugin_path:190-205` | `test_skills_bundle_skips_symlink:435`, `test_symlinked_desired_path_is_skipped:679` |
| 9 | **Binär/Exec-Bit:** binäre Skill-Datei byte-exakt; Quell-Bits (0o755) nach dem Schreiben via `os.chmod`; Modi-Drift allein ⇒ `UPDATE (mode)` | `_PluginFile:68-77`, `:276-277`, `:482-487`, `:461-474` | `test_skills_bundle_copies_binary_and_exec_bit:418`, `test_skills_bundle_propagates_a_mode_only_change:662` |
| 10 | **Leeres `mcpServers` ⇒ nichts:** leeres Dict, fehlendes Objekt, kaputtes JSON ⇒ Warnung, keine Datei | `:335-349` | `test_mcp_bundle_empty_servers_writes_nothing:578`, `test_mcp_bundle_invalid_json_warns:568` |
| 11 | **Nur `mcpServers`:** kein Settings-Key, deterministische Serialisierung (sort_keys, `ensure_ascii=False`) | `:350-353` | `test_mcp_bundle_writes_only_mcp_servers:479` |
| 12 | **Nicht schreibbares Ziel bricht den Sync nicht:** Verzeichnis am Zielpfad oder Datei an Elternposition ⇒ Warnung "cannot write", Lauf geht weiter | `:488-493` | `test_directory_at_a_desired_path_warns_instead_of_crashing:697`, `test_file_where_a_parent_directory_belongs_warns:711` |
| 13 | **Reihenfolge:** `sync_plugin_export` steht im Source **nach** `sync_external_skills_for_provider` (Produktion und Test-Repo-Mirror) | `sync_pipeline.py:1969` / `:1977`, `cli_commands.py:469` / `:475` | `test_plugin_export_runs_after_every_skills_writer:771` |
| 14 | **Kein Provider-Name im Code:** Gate ausschließlich über Capability-Flags | `plugin_export.py:173/374/380/384/543` (Flags), kein `provider ==` | Issue-AC-4; `tests/test_antigravity_capability_flags.py` |

## Acceptance Criteria (nummeriert, testbar)

Jedes AC nennt den zugehörigen IC und den Beleg (Test am Branch-Tip; Zeilen = Teststart).

1. **AC-1 (Default):** alle Flags `false` ⇒ `.agents/plugins` existiert nach dem Sync nicht und es
   wird keine Datei geschrieben. — IC-1, IC-2 · `test_default_writes_nothing:75`
2. **AC-2 (Strict bool, Export):** `None`/`0`/`1`/`"true"`/`"True"`/`"yes"`/`[]`/`{}` aktivieren den
   Export nie. — IC-8 · `test_non_bool_flag_never_enables:83`
3. **AC-3 (Manifest-Sollmenge):** bei aktivem Export enthält `plugin.json` genau die dokumentierten
   Keys, `name == "demo-project"`, `displayName == "Demo Project"`, `description` aus
   `PROJECT_DESCRIPTION`, `$schema == PLUGIN_SCHEMA_URL`; Index = `["plugin.json"]`. — IC-7, IC-1 ·
   `test_opt_in_writes_the_documented_manifest:89`
4. **AC-4 (Idempotenz Export):** zweiter Lauf ⇒ Bytes unverändert, `log.actions == []`. — IC-3 ·
   `test_export_is_idempotent:110`
5. **AC-5 (Rollback):** Export aus ⇒ `plugin.json` und Index entfernt, projekt-eigene Datei bleibt,
   vollständig leeres Plugin-Verzeichnis wird entfernt. — IC-3 ·
   `test_rollback_removes_managed_files_and_keeps_project_owned:121`,
   `test_rollback_removes_an_otherwise_empty_directory:134`
6. **AC-6 (Index-Traversal):** Index-Einträge `../` und absolut ⇒ je eine Warnung mit "escapes",
   Zieldateien außerhalb bleiben unverändert. — IC-3 ·
   `test_rollback_never_deletes_outside_the_plugin_dir:142`
7. **AC-7 (Nicht-Datei-Indexeintrag):** Index-Eintrag auf ein Verzeichnis ⇒ Verzeichnis bleibt,
   Manifest wird entfernt. — IC-3 · `test_rollback_skips_non_file_index_entries:162`
8. **AC-8 (Projekt-eigenes Manifest):** handgeschriebenes `plugin.json` ohne Index ⇒ unverändert,
   genau 1 Warnung mit "not managed", kein Index geschrieben. — IC-3 ·
   `test_project_owned_manifest_is_never_overwritten:178`
9. **AC-9 (Unsafe `plugin_dir`):** `plugin_dir = "../escape"` ⇒ Warnung "unsafe plugin_dir", nichts
   außerhalb `project_root` erzeugt. — IC-1 · `test_unsafe_plugin_dir_is_refused:193`
10. **AC-10 (Rollback idempotent / kein `plugin_dir`):** zweiter Rollback ⇒ keine Actions; fehlendes
    `plugin_dir` in der Provider-Config ⇒ No-op. — IC-1 · `test_rollback_is_idempotent:206`,
    `test_no_plugin_dir_is_a_no_op:215`
11. **AC-11 (Dry-Run):** Dry-Run loggt `CREATE`/`DELETE`-Actions, schreibt aber kein Verzeichnis;
    Rollback-Dry-Run loggt Index-`DELETE` und Prune-Ziel, Bytes bleiben unverändert. — IC-1, IC-3 ·
    `test_dry_run_logs_actions_but_writes_nothing:222`,
    `test_dry_run_logs_index_removal_and_directory_prune:726`
12. **AC-12 (Index-Inhalt):** der Index listet jede verwaltete Datei, sortiert, eine Zeile je Datei,
    exakt `plugin.json\n`. — IC-2, IC-3 · `test_index_lists_every_managed_file:251`
13. **AC-13 (Prune-Grenze):** nur Elternketten gelöschter verwalteter Dateien werden gepruned; ein
    fremdes leeres Verzeichnis im Plugin-Verzeichnis bleibt. — IC-3 (Helfer
    `_prune_empty_parents`) · `test_rollback_prunes_only_managed_parent_chains:264`
14. **AC-14 (Prune stoppt an projekt-eigenem Inhalt):** bleibt nach dem Löschen eine projekt-eigene
    Datei im Elternverzeichnis, stoppt der Walk und das Verzeichnis bleibt. — IC-3 ·
    `test_prune_stops_at_a_non_empty_parent:747`
15. **AC-15 (Skills-Flag aus):** Export an, Skills-Flag aus ⇒ kein `skills/`, Index nur
    `plugin.json`. — IC-4, IC-2 · `test_skills_flag_off_bundles_nothing:305`
16. **AC-16 (Strict bool, Skills):** `None`/`0`/`1`/`"true"`/`[]`/`{}` bündeln keine Skills. — IC-8 ·
    `test_non_bool_skills_flag_never_bundles:319`
17. **AC-17 (Multi-File-Skill):** jede Skill-Datei wird byte-exakt kopiert (SKILL.md, `scripts/`,
    `references/`), Index listet alle `skills/...`-Pfade. — IC-4 ·
    `test_skills_bundle_copies_multi_file_skill:332`
18. **AC-18 (Index nicht als Payload):** `.agent-meta-managed` im Skills-Baum wird nicht gebündelt
    und erscheint in keiner Index-Zeile. — IC-4 · `test_skills_bundle_skips_managed_index:352`
19. **AC-19 (Skills idempotent):** zweiter Lauf ⇒ keine Actions. — IC-3, IC-4 ·
    `test_skills_bundle_is_idempotent:369`
20. **AC-20 (Teil-Rollback Skills):** Skills-Flag aus bei Export an ⇒ `skills/` entfernt,
    `plugin.json` bleibt, Index = `plugin.json`. — IC-3 · `test_skills_partial_rollback_keeps_manifest:379`
21. **AC-21 (Flag ohne Export):** Skills-Flag an, Export aus ⇒ 1 Warnung, die beide Flag-Namen nennt,
    Plugin-Verzeichnis vollständig zurückgerollt. — IC-6 ·
    `test_skills_flag_without_export_warns_and_rolls_back:394`
22. **AC-22 (Fehlendes `skills_dir`):** Option fehlt oder ist leer ⇒ kein `skills/`, keine Warnung. —
    IC-4 · `test_skills_bundle_without_skills_dir_is_silent:410`
23. **AC-23 (Binär + Exec-Bit):** Binärdatei byte-identisch, `run.sh` hat Modus `0o755` im Ziel. —
    IC-4 · `test_skills_bundle_copies_binary_and_exec_bit:418`
24. **AC-24 (Symlink im Skills-Baum):** Symlink wird nicht kopiert, Warnung enthält "symlink". —
    IC-4 · `test_skills_bundle_skips_symlink:435`
25. **AC-25 (MCP-Flag aus):** Export an, MCP-Flag aus ⇒ kein `mcp_config.json`, Index nur
    `plugin.json`. — IC-5 · `test_mcp_flag_off_bundles_nothing:466`
26. **AC-26 (Nur `mcpServers`):** Datei enthält ausschließlich `mcpServers`, Keys sortiert
    (`alpha` vor `zeta`), Umlaut erhalten (`ensure_ascii=False`), Index enthält beide Dateien. —
    IC-5 · `test_mcp_bundle_writes_only_mcp_servers:479`
27. **AC-27 (MCP idempotent / Teil-Rollback):** zweiter Lauf keine Actions; MCP-Flag aus ⇒
    `mcp_config.json` weg, `plugin.json` bleibt. — IC-3, IC-5 · `test_mcp_bundle_is_idempotent:507`,
    `test_mcp_partial_rollback_keeps_manifest:519`
28. **AC-28 (MCP-Quelle fehlt):** konfigurierte, aber fehlende committed Datei ⇒ Warnung mit dem
    Dateinamen; fehlende Option ⇒ stilles No-op. — IC-5 · `test_mcp_bundle_missing_source_warns:534`,
    `test_mcp_bundle_without_source_option_is_silent:551`
29. **AC-29 (MCP-Fehlerfälle):** kaputtes JSON und leeres `mcpServers` ⇒ je 1 Warnung, keine Datei. —
    IC-5 · `test_mcp_bundle_invalid_json_warns:568`,
    `test_mcp_bundle_empty_servers_writes_nothing:578`
30. **AC-30 (Projekt-eigene MCP-Datei):** `mcp_config.json` ohne Index ⇒ unverändert, 1 Warnung,
    Index = `["plugin.json"]`. — IC-3 · `test_project_owned_mcp_file_is_never_overwritten:589`
31. **AC-31 (Strict bool, MCP):** `None`/`0`/`1`/`"true"`/`"True"`/`"yes"`/`[]`/`{}` bündeln kein
    MCP. — IC-8 · `test_non_bool_mcp_flag_never_bundles:610`
32. **AC-32 (Projekt-eigene Skill-Datei):** vorhandenes `SKILL.md` ohne Index-Eintrag bleibt
    unverändert und fehlt im Index, andere Skill-Dateien werden verwaltet. — IC-3, IC-4 ·
    `test_project_owned_skill_file_is_never_overwritten:623`
33. **AC-33 (Round-Trip-Namen):** Namen mit führendem/abschließendem Whitespace oder Zeilenumbruch
    werden übersprungen, Warnung enthält "round-trip", Index-Zeilen sind getrimmt. — IC-4 ·
    `test_skills_bundle_skips_names_that_cannot_round_trip:642`
34. **AC-34 (Nur-Modus-Änderung):** Bytes gleich, Quell-Bits geändert ⇒ `UPDATE`-Action mit "mode",
    Zielmodus `0o755`. — IC-3 · `test_skills_bundle_propagates_a_mode_only_change:662`
35. **AC-35 (Symlink am Zielpfad):** gewünschter Pfad ist ein Symlink nach außen ⇒ Skip + Warnung
    "escapes", `plugin.json` wird trotzdem geschrieben. — IC-3 ·
    `test_symlinked_desired_path_is_skipped:679`
36. **AC-36 (Nicht schreibbares Ziel):** Verzeichnis am Manifest-Pfad bzw. Datei an Elternposition ⇒
    Warnung "cannot write", kein Traceback. — IC-3 ·
    `test_directory_at_a_desired_path_warns_instead_of_crashing:697`,
    `test_file_where_a_parent_directory_belongs_warns:711`
37. **AC-37 (Reihenfolge):** in `sync_pipeline.py` und `cli_commands.py` steht der
    `sync_plugin_export(`-Aufruf nach `sync_external_skills_for_provider(`. — IC-1 ·
    `test_plugin_export_runs_after_every_skills_writer:771`
38. **AC-38 (kein `if provider ==`):** `scripts/lib/plugin_export.py` und der Aufruf in
    `sync_pipeline.py` enthalten keinen Provider-Namen-Vergleich; jede Wirkung hängt an
    `provider_capability_flag_enabled`. — IC-8, IC-1 · Issue-#1535-AC-4
    (`git grep -n "provider ==\|== \"Gemini\"" scripts/lib/plugin_export.py` ohne Treffer)
39. **AC-39 (Flag-Dateninvariante):** beide neuen Flags stehen in allen neun Provider-Records als
    bool `false` und tragen Doc-URL + Abrufdatum `2026-12-13`. — IC-8 ·
    `tests/test_antigravity_capability_flags.py:45-65`

## Offene Fragen + Risiken

### (a) Fehlerpfad-Coverage — welche `OSError`/Warnpfade brauchen Tests?

Gemeldeter Stand aus dem Parent-Kontext (in diesem Retro-Lauf **nicht** nachgemessen):
`262 passed` in `tests/test_*plugin*.py tests/test_antigravity*.py`, Coverage **76,9 %** mit Lücken
fast ausschließlich auf Fehler-/Warnpfaden; `plugin_export.py` 207 → 559 Zeilen, Testdatei
206 → 785 Zeilen / 12 → 44 Tests. Die folgenden zehn Lücken sind am Branch-Tip zeilengenau geprüft;
je Zeile eine Empfehlung.

| # | Lücke (Datei:Zeile) | Was dort passiert | Empfehlung |
|---|---|---|---|
| F-1 | `plugin_export.py:89-90` (`plugin_name`) | Fallback auf `variables.PROJECT_NAME`, wenn `project.name` fehlt | **Test lohnt:** 5 Zeilen, prüft die dokumentierte Vorrangregel; ohne Test ist der Fallback unbelegt |
| F-2 | `plugin_export.py:135-136` (`_project_relative`) | `ValueError` ⇒ voller Pfad als Log-Label | **Test lohnt nur bedingt:** direkter Unit-Test auf die Funktion; über `sync_plugin_export` kaum erreichbar, weil `safe_path` Ziele innerhalb `project_root` erzwingt |
| F-3 | `plugin_export.py:175-178` (`_prune_empty_parents`, Dry-Run) | Dry-Run: `OSError` beim `iterdir` bzw. „remaining entries" ⇒ Stop | **Test lohnt:** Dry-Run-Rollback mit projekt-eigener Restdatei im Elternpfad; AC-11/AC-14 decken nur den Real-Run bzw. den Real-Prune ab |
| F-4 | `plugin_export.py:212-213` (`_mode_differs`) | `OSError` ⇒ `False` (kein Modus-Drift) | **Akzeptieren:** nur über ein zwischen `stat` und `chmod` verschwindendes Ziel erzwingbar; Test wäre race-anfällig |
| F-5 | `plugin_export.py:236-248` (`_skill_component`) | unsafe `skills_dir` (Warnung) bzw. „ist kein Verzeichnis" (Warnung) | **Test lohnt (2 Fälle):** `skills_dir: "../escape"` und `skills_dir` auf eine Datei; beides ist reine Datenkonfiguration und der Pfad ist heute unbelegt |
| F-6 | `plugin_export.py:278-283` (`_skill_component`) | `OSError` beim Lesen einer Skill-Datei ⇒ Warnung + Skip | **Akzeptieren oder skip-if-root:** nur per `chmod 000` erzwingbar, als root wirkungslos; wenn, dann mit `pytest.mark.skipif(os.geteuid() == 0)` |
| F-7 | `plugin_export.py:312-318` (`_mcp_component`) | unsafe `mcp-config.committed-file` ⇒ Warnung | **Test lohnt:** gleiche Bauart wie F-5, ein Traversal-Fall genügt |
| F-8 | `plugin_export.py:373` (`_desired_plugin_files`) | `agent_meta_root is None` ⇒ `{}` | **Erst Toter-Pfad-Klärung, dann Test:** über `sync_plugin_export` unerreichbar, weil `:547-549` vorher zurückkehrt (siehe R-2) |
| F-9 | `plugin_export.py:470-472` (`_reconcile_plugin_dir`) | `OSError` bei `os.chmod` ⇒ Warnung | **Akzeptieren:** nur mit einem Modus-Wechsel auf einem nicht chmod-baren Ziel erzwingbar; Aufwand/Nutzen unklar |
| F-10 | `plugin_export.py:548-549` (`sync_plugin_export`) | Export an, `agent_meta_root is None` ⇒ Warnung + `return` | **Test lohnt:** direkter Aufruf mit `agent_meta_root=None`; dokumentiert zugleich, dass in diesem Fall **kein** Rollback läuft (IC-1, R-3) |

### (b) Löschsemantik von `_reconcile_plugin_dir` — braucht sie eine eigene Absicherung?

Bewertung gegen die vorhandenen Tests: die Kernfälle sind bereits gepinnt —
`test_rollback_never_deletes_outside_the_plugin_dir:142` (relative und absolute Index-Escapes, je
eine Warnung, Opferdateien unverändert), `test_rollback_skips_non_file_index_entries:162` (kein
`unlink` auf einem Verzeichnis), `test_prune_stops_at_a_non_empty_parent:747` (Prune stoppt an
projekt-eigenem Inhalt), `test_symlinked_desired_path_is_skipped:679` (Symlink am Zielpfad).
Zwei Lücken bleiben:

- **F-11 (Index-Eintrag ist ein Symlink nach außen):** `_resolve_plugin_path` prüft lexikalisch, der
  folgende `target.is_file()` folgt dem Link. `Path.unlink()` entfernt den Link selbst, nicht das
  Ziel — das Ziel bleibt also geschützt. Diese Semantik ist **nicht** durch einen Test gepinnt.
  **Empfehlung:** ein Test „Index-Eintrag ist Symlink auf Datei außerhalb ⇒ Link weg, Opferdatei
  unverändert" schließt die letzte offene Löschfrage; er ist billig (tmp_path + `os.symlink`).
- **F-12 (Prune-Obergrenze `plugin_dir.parent`):** beim vollständigen Rollback pruned der Walk von
  `plugin_dir` bis `plugin_dir.parent` (`:507-509`); `plugin_dir.parent` (`.agents/plugins`) bleibt
  als leeres Verzeichnis zurück, `.agents` ebenfalls. `test_rollback_removes_an_otherwise_empty_directory:134`
  prüft nur die Abwesenheit des Plugin-Verzeichnisses. **Empfehlung:** entweder als gewollt
  dokumentieren (Containment-Grenze) oder einen Test ergänzen, der den Verzeichnis-Rest festschreibt
  — sonst ist unklar, ob ein künftiger Prune bis `.agents` ein Verhaltensbruch wäre.

### Risiken

- **R-1 (Löschfläche):** `_reconcile_plugin_dir` löscht ausschließlich Pfade aus dem Index und nur
  `is_file()`; Fremdpfade sind durch `safe_path` je Eintrag abgefangen. Restrisiko bleibt ein
  manipulierter Index, der auf eine **verwaltete** Datei zeigt, die inzwischen projekt-eigen ist —
  ohne Signatur/Checksumme ist das nicht unterscheidbar (bewusste Designentscheidung: der Index ist
  die Provenance).
- **R-2 (toter Zweig):** `_desired_plugin_files:372-373` ist über den Produktionspfad unerreichbar,
  weil `sync_plugin_export:547-549` vorher zurückkehrt. Entweder ist der Guard eine reine
  Defensiv-Klausel (dann dokumentieren) oder er verdeckt einen geplanten Aufrufpfad.
- **R-3 (kein Rollback ohne `agent_meta_root`):** bei aktivem Export und fehlendem `agent_meta_root`
  bleibt ein früherer Export stehen (kein Reconcile). Das ist heute nur eine Warnung; ein
  „Rollback statt No-op" wäre eine Verhaltensänderung und braucht eine eigene Freigabe.
- **R-4 (Quellzustand):** `_skill_component` liest den Skills-Baum, den frühere Writer desselben
  Laufs geschrieben haben. Die Reihenfolge ist nur per Source-Order-Test (`:771`) gepinnt, nicht zur
  Laufzeit; ein künftiger Umbau des Per-Provider-Blocks kann sie brechen, ohne dass ein Verhaltens-
  test anschlägt.

## Trace-Anker

`spec-id: SPEC-antigravity-plugin-components-1535`

## Anhang A — Belegtabelle (alle Anker gegen `f551524b` geprüft)

| Datei:Zeile | Inhalt |
|---|---|
| `scripts/lib/plugin_export.py:1-22` | Modul-Docstring: manifest-only-Historie, additive Flags, Rules/Hooks/Agents bewusst ausgeschlossen |
| `:32` | Import `is_unchanged, safe_path, write_atomic` |
| `:37`/`:40`/`:43` | `CAPABILITY_PLUGIN_EXPORT` / `CAPABILITY_PLUGIN_SKILLS` / `CAPABILITY_PLUGIN_MCP` |
| `:47-50` | `COMPONENT_CAPABILITIES` (Tupel beider Komponenten-Flags) |
| `:53`/`:56`/`:59`/`:62`/`:65` | `MANAGED_INDEX_NAME` / `MANIFEST_NAME` / `PLUGIN_SKILLS_DIR` / `PLUGIN_MCP_NAME` / `PLUGIN_SCHEMA_URL` |
| `:68-77` | `class _PluginFile(bytes)` mit `mode`-Attribut |
| `:80-92` | `plugin_name` (Slug, `PROJECT_NAME`-Fallback, `agent-meta`-Fallback) |
| `:95-118` | `build_plugin_manifest` (5 Keys, Deferred Import `read_version`) |
| `:121-128` | `_read_index` (Set aus getrimmten Zeilen) |
| `:131-136` | `_project_relative` (`ValueError` ⇒ voller Pfad) |
| `:139-143` | `_log_pruned` (DELETE "empty plugin directory pruned") |
| `:146-148` | `_unchanged_bytes` (byte-exakter Vergleich) |
| `:151-187` | `_prune_empty_parents` (Stop-Grenze, Dry-Run-Semantik, `OSError`-Stops) |
| `:190-205` | `_resolve_plugin_path` (Warnung "escapes" statt `raise`) |
| `:208-213` | `_mode_differs` (`OSError` ⇒ `False`) |
| `:216-285` | `_skill_component` (Skills-Baum, Symlink-/Index-/Round-Trip-Skips, `_PluginFile.mode`) |
| `:288-353` | `_mcp_component` (nur `mcpServers`, sort_keys, alle Fehlerpfade als Warnung) |
| `:356-386` | `_desired_plugin_files` (Sollmenge, Flag-Gates, `project_root`-Guard) |
| `:389-400` | `_warn_inert_component_flags` |
| `:403-511` | `_reconcile_plugin_dir` (DELETE → Write → Index/Prune) |
| `:514-559` | `sync_plugin_export` (Resolve, Flag-Gate, Root-Check, Desired, Reconcile) |
| `scripts/lib/providers.py:908-916` | `provider_capability_flag_enabled` — `is True` (strict bool) |
| `scripts/lib/sync_pipeline.py:1969` / `:1977` | `sync_external_skills_for_provider` … `sync_plugin_export` (letzter Per-Provider-Writer, Kommentar `:1972-1976`) |
| `scripts/lib/cli_commands.py:469` / `:475` | Mirror im Test-Repo-Pfad, gleiche Reihenfolge |
| `config/provider-capabilities.yaml:316-330` | Flag-Gruppe "plugin components (2 flags)" + Doc-URLs + `retrieved 2026-12-13` |
| `config/provider-capabilities.yaml:435-437`, `:554-556`, `:689-691`, `:843-845`, `:955-957`, `:1075-1077`, `:1209-1211`, `:1333-1335`, `:1453-1455` | Export-/Skills-/MCP-Flag in allen neun Provider-Records, jeweils `false` |
| `tests/test_antigravity_plugin_export.py:32-43` | Import der Konstanten + `plugin_name`/`sync_plugin_export` |
| `tests/test_antigravity_plugin_export.py:45-72` | Fixtures (`_PC`, `_SKILLS_PC`, `_MCP_PC`, `_CONFIG`, `_sync`, `_plugin_dir`) |
| `tests/test_antigravity_plugin_export.py:75-785` | 44 Testfunktionen (12 Bestand + 32 neu) |
| `tests/test_antigravity_capability_flags.py:45-65` | `FLAG_DOC_URLS`, `FLAG_RETRIEVED` (`2026-12-13`), `ALL_FLAGS` |
| `docs/plans/2026-12-13-antigravity-plugin-components-1535-plan.md` | PE-01…PE-06, Interfaces/Contracts, Edge Cases, Test-Liste, Self-Review |
| `VERSION:1` | `2.0.0-beta.17` (Version-Bump des Branchs, PE-06) |
| Issue #1535 (GitHub, `state: open`) | Mechanik-Gruppen, AC 1–4 ("jede neue Flag mit Doc-URL + Datum", "byte-identical", "targeted test", "no `if provider ==`"), Out-of-scope |

> Anker-Hinweis: `plugin_export.py`, `test_antigravity_plugin_export.py`, `provider-capabilities.yaml`,
> `sync_pipeline.py`, `test_antigravity_capability_flags.py`, Plan und `VERSION` wurden gegen den
> extrahierten Branch-Stand `f551524b` gelesen. Die zwei `cli_commands.py`-Anker wurden für denselben
> Commit aus der Git-Objektdatenbank gelesen (die Datei liegt nicht im 9-Datei-Auszug).
> Der lokale Arbeitsbaum (`main`, `plugin_export.py` = 207 Zeilen) ist **nicht** die Quelle dieser Spec.

## Anhang B — Trace

- **Spec:** `spec-id: SPEC-antigravity-plugin-components-1535` (diese Datei)
- **Plan:** `docs/plans/2026-12-13-antigravity-plugin-components-1535-plan.md` — Tasks PE-01 (Flags),
  PE-02 (Reconcile-Kern), PE-03 (Skills), PE-04 (MCP), PE-05 (Reihenfolge), PE-06 (Docs/Version/DoD);
  Status `umgesetzt`.
- **Issue:** #1535 (Teil 2 „component bundling"), Parent #1419, Split 2026-12-09.
- **Implementierungsbasis:** Branch `feat/1535-plugin-component-bundling`, Commit
  `f551524b816de72c6bbdced2d4bb61396bf82f14`.
- **Retro-Charakter:** Diese Spec wurde nach der Implementierung aus dem Code abgeleitet. Sie
  begründet keine Vorab-Freigabe; die Freigabe (`Status: APPROVED`) steht aus und wird mit dieser
  Datei nachgeholt. Abweichungen zwischen Spec und Code gelten zugunsten des Codes und sind als
  Korrektur an dieser Datei nachzuziehen.
