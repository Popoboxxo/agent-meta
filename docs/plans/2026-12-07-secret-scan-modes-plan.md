---
pipeline_stages:
  implement: 1
status: ready
date: 2026-12-07
spec: docs/specs/2026-12-07-secret-scan-modes-spec.md
spec-status: APPROVED
klasse: M
branch: feat/secret-scan-modes-2026-12-07
---

# Secret-Scan-Modi — Implementation Plan

**Goal:** `auto_commit.secret_scan` wird zu drei expliziten Modi (`commit`, `manual`,
`off`) unter dem neuen Key `auto_commit.secret_scan_mode` (Default `manual`), mit
Legacy-Mapping (`true` → `commit`, `false` → `off`). Im Modus `commit` installiert ein
Sync einen verwalteten Git-`pre-commit`-Hook, der `sync.py --scan-staged` ausführt und
den Commit bei einem Fund abbricht; `--validate` prüft Modus, Scanner-Erreichbarkeit und
Hook-Zustand; die gerenderte Agenten-Prosa beschreibt exakt den konfigurierten Modus.

**Architecture:** Neues Stdlib-Modul `scripts/lib/secret_scan.py` kapselt Modusauflösung,
Hook-Verwaltung und Prosa. `config.py` und `auto_commit.py` tragen `secret_scan_mode`
durch `_AUTO_COMMIT_RESOLVED` und die Allowlist; `render_auto_commit_block` rendert nur
noch die Modus-Zeile. `sync_pipeline.py` erhält einen Stage nach der Allowlist, der den
Hook installiert/entfernt. `cli_commands._handle_validate` hängt Fehler/Warnungen ein.

**Spec:** docs/specs/2026-12-07-secret-scan-modes-spec.md

**Tech Stack:** Python 3.9 (Stdlib only), JSON-Schema, Markdown-Templates, POSIX-sh Git-Hook, pytest

## Global Constraints

- Python 3.9-kompatibel, nur Stdlib; keine neuen Dependencies.
- Neue Tests verwenden ausschließlich synthetische Muster; kein echtes Credential, kein
  literaler Key im Quelltext (Konkatenation zur Laufzeit), damit der eigene Commit-Gate
  nicht auf die Testdatei anspringt.
- `.claude/agents/` und andere generierte Provider-Bäume werden nie manuell editiert.
- Hook-Datei ist untracked (im Git-Dir); `--check`/Hashes bleiben unberührt.
- Fremde `pre-commit`-Hooks werden nie überschrieben.
- Alle Tasks sequenziell; Task-Nummern numerisch.

## File Structure

- Create: `scripts/lib/secret_scan.py` — Modusauflösung, Validierung, Hook-Verwaltung, Prosa (Task 1)
- Create: `tests/test_secret_scan_modes.py` — Einheiten + Temp-Repo-Integration (Task 1, 3)
- Modify: `config/project-config.schema.json` — Property `secret_scan_mode`, Deprecation an `secret_scan` (Task 2)
- Modify: `scripts/lib/auto_commit.py` — resolved Keys, `_STATIC_KEYS`, Prosa (Task 2)
- Modify: `scripts/lib/config.py` — `_AUTO_COMMIT_RESOLVED` trägt `secret_scan_mode` (Task 2)
- Modify: `scripts/lib/sync_pipeline.py` — Stage `_sync_stage_secret_scan_hook` (Task 3)
- Modify: `scripts/lib/cli_commands.py` — `_handle_validate` Meldungen (Task 4)
- Modify: `.meta-config/project.yaml` — Migration auf `secret_scan_mode: commit` (Task 4)
- Modify: `templates/configs/project.yaml.example` — neuer Key dokumentiert (Task 4)
- Modify: `docs/api/cli-reference.md`, `docs/guides/framework-reference.md`, `CHANGELOG.md` (Task 4)
- Modify: `tests/test_auto_commit_block_render.py` — Byte-Fixtures auf Modus-Prosa (Task 2)
- Modify: `tests/test_auto_commit_schema.py` — Enum/Default-Abdeckung (Task 2)

### Task 1: secret_scan module and mode resolution tests

**Files:**
- Create: `scripts/lib/secret_scan.py`
- Create: `tests/test_secret_scan_modes.py`

**Interfaces:** `resolve_secret_scan_mode(config) -> tuple[str, str]`
- `resolve_resolved_mode(resolved) -> str`
- `secret_scan_violations(config, agent_meta_root=None) -> list[str]`
- `secret_scan_warnings(config, project_root=None) -> list[str]`
- `scanner_reachable(agent_meta_root) -> tuple[bool, str]`
- `hook_state(project_root) -> str`
- `install_commit_hook(project_root, agent_meta_root, mode, python_executable, log=None, dry_run=False) -> str`
- `render_scan_instruction(mode, authority) -> str`

**Steps:**
- Modusauflösung inkl. Legacy-Mapping und Default implementieren.
- Validierung: ungültiger Wert (ERROR-Text), `commit` mit nicht erreichbarem Scanner.
- Warnungen: Legacy-Key, beide Keys, `commit` ohne Hook/fremden Hook.
- Hook-Installation/-Entfernung mit Marker `# agent-meta:secret-scan`, chmod 0755.
- Tests: drei Werte, Legacy true/false, Default, explizit gewinnt; ungültiger Modus;
  Scanner-Erreichbarkeit gegen leeres Temp-Root; kein Hook in manual/off.

**Depends on:** none

### Task 2: schema, resolution plumbing, rendered prose

**Files:**
- Modify: `config/project-config.schema.json`
- Modify: `scripts/lib/auto_commit.py`
- Modify: `scripts/lib/config.py`
- Modify: `tests/test_auto_commit_block_render.py`
- Modify: `tests/test_auto_commit_schema.py`

**Interfaces:** Schema: `auto_commit.secret_scan_mode` enum `[commit, manual, off]`, default `manual`.
- `resolved["secret_scan_mode"]: str`, `resolved["secret_scan"]: bool` (abgeleitet).
- `render_auto_commit_block` nutzt `render_scan_instruction` je Authority.

**Steps:**
- Schema-Property + Beschreibung der Legacy-Abkündigung.
- `_STATIC_KEYS`, `resolve_auto_commit_config`, `config._build_core_variables`
  (inkl. Fail-safe-Zweig) um `secret_scan_mode` erweitern.
- Prosa ersetzen: `commit` nennt den Hook, `manual` den Befehl, `off` keinen Scan.
- Byte-Fixtures und Schema-Tests (ungültiger `secret_scan_mode` abgelehnt) anpassen.

**Depends on:** task-1

### Task 3: sync stage installs/removes the commit hook

**Files:**
- Modify: `scripts/lib/sync_pipeline.py`
- Modify: `tests/test_secret_scan_modes.py`

**Interfaces:** `_sync_stage_secret_scan_hook(agent_meta_root, project_root, config, args, log) -> None`
  aufgerufen in `_handle_sync` direkt nach Stage 14 (Allowlist).
- Dry-run: keine Schreibzugriffe; SyncLog-Action-Zeile bei Write/Remove.

**Steps:**
- Stage implementieren (Mode → `install_commit_hook`, `sys.executable`).
- Integrationstest: Temp-Repo, `secret_scan_mode: commit`, Hook installieren, synthetischen
  AWS-Key (Laufzeit-Konkatenation) stagen → `git commit` rc != 0, kein Commit; cleanup →
  Commit gelingt; `off` entfernt den Hook.

**Depends on:** task-2

### Task 4: validate wiring, repo config, docs

**Files:**
- Modify: `scripts/lib/cli_commands.py`
- Modify: `.meta-config/project.yaml`
- Modify: `templates/configs/project.yaml.example`
- Modify: `docs/api/cli-reference.md`
- Modify: `docs/guides/framework-reference.md`
- Modify: `CHANGELOG.md`
- Modify: `tests/test_secret_scan_modes.py`

**Interfaces:** `_handle_validate`: `secret_scan_violations` → `_audit_error` (ERROR, rc != 0);
  `secret_scan_warnings` → `log.warning("config-audit [WARN] ...")`.
- Projekt-Config migriert auf `secret_scan_mode: commit` (Legacy-Key entfernt).

**Steps:**
- Validate-Wiring; Subprozess-Test mit ungültigem Modus gegen Fixture-Projekt → rc 1.
- Repo-eigene Config und Beispiel-Template migrieren.
- CLI-Referenz (drei Modi, Legacy-Mapping, `--scan-staged`), Framework-Reference,
  CHANGELOG-Eintrag korrigieren (keine unbelegte Gate-Behauptung mehr).

**Depends on:** task-3

### Task 5: full verification and rebaseline evidence

**Files:**
- Modify: `.meta-config/generated-file-hashes.json`
- Modify: `.meta-config/context-hashes.json`

**Interfaces:** WRITE-`--json`-Report liefert die Key-Delta-Evidenz (#1475: `--check-only` ist blind).

**Steps:**
- `python3 scripts/sync.py`, `--validate`, `--render-standalone --check`, `--check` = 0.
- Rebaseline separat mit `--json`; Key-Delta und 0 fehlende/doppelte Keys belegen.

**Depends on:** task-4

## Trace-Anker

- Spec-ID: `secret-scan-modes-2026-12-07`
- Spec: `docs/specs/2026-12-07-secret-scan-modes-spec.md`
- Issue: #1482
- Tests: `tests/test_secret_scan_modes.py`, `tests/test_auto_commit_block_render.py`,
  `tests/test_auto_commit_schema.py`
