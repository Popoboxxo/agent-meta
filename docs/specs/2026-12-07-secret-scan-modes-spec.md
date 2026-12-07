# Configurable Secret-Scan Modes — Spec

> Status: APPROVED (2026-12-07)
> User decision (2026-12-07, issue #1482): the secret scan becomes configurable in three
> modes — wired into the commit path (`commit`), manual only (`manual`), or off (`off`).
> The `auto_commit.secret_scan` boolean is kept as a backwards-compatible alias.
> Datum: 2026-12-07 | Issue: #1482 | spec-id: secret-scan-modes-2026-12-07
> Klasse: M (ca. 10 Dateien, ein neues lib-Modul, ein Schema-Key, ein Sync-Stage)

## Problem

- `auto_commit.secret_scan` ist deklariert (`.meta-config/project.yaml`, Schema-Default
  `true`), aber **nichts ruft den Scanner auf**: kein `.pre-commit-config.yaml`, kein
  `.githooks/`, `core.hooksPath` leer, kein CI-Schritt, `auto_commit.custom_script` unset.
- Der Scanner existiert und funktioniert (`scripts/lib/cli_commands.py::handle_scan_staged`,
  `scripts/lib/secrets.py::scan_for_secrets`), ist aber nur als manuelles CLI-Flag
  `sync.py --scan-staged` erreichbar.
- `scripts/lib/auto_commit.py` rendert in ~40 generierte Rollen-Dateien den Satz
  "run the project's secret scan ...; a finding blocks the commit" — ein Versprechen, das
  keine Laufzeit durchsetzt (False-Green, gleiche Klasse wie #1474/#1475).
- `CHANGELOG.md` behauptet, der Scan gate "every auto/custom commit"; `--validate` prüft
  nur den booleschen Typ.
- Ein Agent, der der gerenderten Anweisung folgen will, bekommt den ausführbaren Befehl
  nicht genannt.

## Ziel

- Drei explizite Modi unter `auto_commit.secret_scan_mode`:
  - `commit`: Ein von sync verwalteter Git-`pre-commit`-Hook führt den Scanner auf dem
    gestagten Diff aus und bricht den Commit bei einem Fund ab (rc != 0 ⇒ kein Commit).
  - `manual`: nichts Automatisches; die gerenderte Prosa und die Doku nennen
    `python3 scripts/sync.py --scan-staged`.
  - `off`: weder Hook noch Aufruf; die gerenderte Prosa behauptet **keinen** Scan.
- Rückwärtskompatibilität: `secret_scan: true` → `commit`, `secret_scan: false` → `off`;
  ein gesetztes `secret_scan_mode` gewinnt, `--validate` warnt bei Legacy-Nutzung.
- `--validate` macht Fehlkonfigurationen sichtbar (ungültiger Modus, nicht erreichbarer
  Scanner) und warnt, wenn `commit` konfiguriert ist, aber kein verwalteter Hook im
  Checkout liegt.
- Die gerenderte Agenten-Prosa beschreibt exakt den konfigurierten Modus.

## Nicht-Ziele

- Kein Ersatz externer Scanner (gitleaks o. ä.); keine neue Dependency.
- Kein CI-Schritt in diesem PR (der Hook deckt lokale Commits; CI-Härtung bleibt Folgearbeit).
- Kein Eingriff in fremde `pre-commit`-Hooks: ein vorhandener, nicht von agent-meta
  verwalteter Hook wird nie überschrieben, sondern als Warnung gemeldet.
- Kein `git commit -a`-Sonderpfad: der Hook scannt den Index (`--cached`); mit `-a`
  erst zum Commit-Zeitpunkt gestagte Änderungen sind ein dokumentierter Randfall.
- Keine Änderung an `hooks/1-generic/` (Harness-Hooks) oder am Orchestrator-Guard.

## Interface Contracts

### Config (`.meta-config/project.yaml`)

```yaml
auto_commit:
  secret_scan_mode: commit   # commit | manual | off, Default: manual
  secret_scan: true          # Legacy-Alias, abgekündigt: true -> commit, false -> off
```

- `auto_commit.secret_scan_mode`: String-Enum, Default `manual`.
- `auto_commit.secret_scan`: Boolean, abgekündigt; wird nur gelesen, wenn
  `secret_scan_mode` fehlt. Beide Keys gleichzeitig ⇒ `secret_scan_mode` gewinnt,
  `--validate` warnt.

### `scripts/lib/secret_scan.py` (neues Modul, Stdlib only)

- `SECRET_SCAN_MODES = ("commit", "manual", "off")`
- `DEFAULT_SECRET_SCAN_MODE = "manual"`
- `resolve_secret_scan_mode(config: dict) -> tuple[str, str]` → `(mode, source)` mit
  `source ∈ {"explicit", "legacy", "default"}`; nie eine Exception.
- `resolve_resolved_mode(resolved: Mapping) -> str` → Modus aus dem bereits aufgelösten
  Dict (unterstützt `secret_scan_mode`, Legacy-`secret_scan` und Default).
- `secret_scan_violations(config: dict, agent_meta_root: Path | None = None) -> list[str]`
  → Fehlertexte mit Präfix `auto_commit.` (ungültiger Modus; `commit` mit nicht
  erreichbarem Scanner).
- `secret_scan_warnings(config: dict, project_root: Path | None = None) -> list[str]`
  → Legacy-Nutzung, beide Keys, `commit` ohne installierten/wegen fremdem Hook nicht
  verdrahteten Hook.
- `scanner_reachable(agent_meta_root: Path) -> tuple[bool, str]` → Import von
  `lib.secrets` plus nicht-leere Pattern-Liste.
- `hook_target(project_root: Path) -> Path | None` → `git rev-parse --git-path hooks`
  aufgelöst; `None` außerhalb eines Git-Repos.
- `hook_state(project_root: Path) -> str` → `"ours" | "foreign" | "missing" | "no-repo"`.
- `install_commit_hook(project_root, agent_meta_root, mode, python_executable, log=None, dry_run=False) -> str`
  → `"installed" | "unchanged" | "removed" | "foreign-kept" | "skipped"`.
- `render_scan_instruction(mode: str, authority: str) -> str` → genau eine Prosa-Zeile
  (oder `""`).

### Hook-Vertrag (generierte, untracked Datei `<git-path hooks>/pre-commit`)

- Erste Kommentarzeile enthält den Marker `# agent-meta:secret-scan` (Erkennung als
  "unser" Hook; nur solche Dateien werden überschrieben/entfernt).
- Ruft `"<python>" "<candidate>" --scan-staged` auf. Kandidatenreihenfolge:
  `$ROOT/scripts/sync.py` (self-hosted Framework-Repo), `$ROOT/.agent-meta/scripts/sync.py`
  (vendored), `$ROOT/external/agent-meta/scripts/sync.py` (Submodule) und zuletzt der
  absolute `<agent_meta_root>/scripts/sync.py` — dieser nur, wenn die Framework-Installation
  außerhalb von `$ROOT` liegt. Ein absoluter Pfad innerhalb des Repos wird bewusst
  weggelassen: Linked Worktrees teilen `.git/hooks`, ein eingebetteter Worktree-Pfad
  ließe Commits in allen anderen Checkouts fremden Code ausführen (#1482 Follow-up).
- Scanner nicht auffindbar ⇒ Exit 1 mit Hinweis (fail-closed, weil `commit` einen Gate
  verspricht); `AGENT_META_SECRET_SCAN_SKIP=1` und `git commit --no-verify` bleiben die
  dokumentierten Auswege (Convention boundary, keine Security boundary).

### Allowlist-Sidecar (`.meta-config/auto-commit-allowlist.json`)

- Neue Felder `secret_scan_mode` (String) und `secret_scan` (Boolean, abgeleitet:
  `mode == "commit"`), `version` bleibt 2 (additiv).

## Datenfluss

`project.yaml` → `resolve_secret_scan_mode` → (a) `_AUTO_COMMIT_RESOLVED` →
`render_auto_commit_block`/`render_scan_instruction` → gerenderte Agenten-Prosa;
(b) `_sync_stage_auto_commit_allowlist` → Sidecar; (c) neuer Sync-Stage
`_sync_stage_secret_scan_hook` → `install_commit_hook` → `<git-path hooks>/pre-commit`.
Zur Commit-Zeit: Git ruft den Hook → `sync.py --scan-staged` → `scan_for_secrets` auf
den added lines des Index → rc 0/1. `--validate` liest dieselbe Auflösung und meldet
Fehler/Warnungen.

## Acceptance Criteria

1. AC1: `auto_commit.secret_scan_mode` ist im JSON-Schema als Enum
   `commit|manual|off` mit Default `manual` deklariert; `secret_scan` bleibt als
   abgekündigter Boolean gültig.
2. AC2: `resolve_secret_scan_mode` liefert für alle drei expliziten Werte den Wert,
   für Legacy `true` → `commit`, `false` → `off`, für einen fehlenden Key `manual`;
   ein explizites `secret_scan_mode` gewinnt gegen den Legacy-Key.
3. AC3: Im Modus `commit` installiert ein Sync einen verwalteten `pre-commit`-Hook; ein
   gestagter synthetischer AWS-Key lässt `git commit` scheitern (kein Commit entsteht),
   ein sauberer Index committet.
4. AC4: In den Modi `manual` und `off` installiert ein Sync keinen Hook; ein zuvor von
   agent-meta installierter Hook wird beim Wechsel auf `manual`/`off` entfernt.
5. AC5: Ein fremder `pre-commit`-Hook wird nie überschrieben; `--validate` warnt, dass
   der Scan-Gate nicht verdrahtet ist.
6. AC6: `--validate` meldet einen **ERROR** für einen ungültigen Moduswert und für
   `mode: commit` mit nicht erreichbarem Scanner (Import/Patterns) und rc != 0.
7. AC7: `--validate` meldet eine **WARNUNG** bei Legacy-`secret_scan` ohne
   `secret_scan_mode` und bei `mode: commit` ohne installierten Hook im Checkout.
8. AC8: Die gerenderte Agenten-Prosa nennt für `commit` den Hook, für `manual`
   `python3 scripts/sync.py --scan-staged`, für `off` ausdrücklich "no secret scan" —
   in keinem Modus wird ein automatischer Scan behauptet, der nicht läuft.
9. AC9: `--scan-staged` bleibt unverändert der dokumentierte manuelle Weg; die
   CLI-Referenz beschreibt die drei Modi und den Legacy-Mapping.
10. AC10: `sync.py --check` = 0, `sync.py --validate` = 0,
    `sync.py --render-standalone --check` = 0 nach Rebaseline.

## Offene Fragen

- Keine (User-Entscheidung vom 2026-12-07: drei Modi, Legacy-Alias beibehalten).

## Trace-Anker

- Issue: #1482 (`bug(config): secret_scan is declared but no invocation of the scanner exists`)
- Verwiesen: #694 (Flag-Einführung), #831 (Scan-Verhalten), #1474/#1475 (False-Green-Klasse)
- Spec-ID: `secret-scan-modes-2026-12-07`
- Plan: `docs/plans/2026-12-07-secret-scan-modes-plan.md`
- Betroffene Quellen: `scripts/lib/secret_scan.py` (neu), `scripts/lib/auto_commit.py`,
  `scripts/lib/config.py`, `scripts/lib/sync_pipeline.py`, `scripts/lib/cli_commands.py`,
  `config/project-config.schema.json`, `templates/configs/project.yaml.example`,
  `.meta-config/project.yaml`, `docs/api/cli-reference.md`, `docs/guides/framework-reference.md`,
  `CHANGELOG.md`.

## Risiken

- **Gemeinsamer Hook-Pfad in Worktrees:** `git rev-parse --git-path hooks` zeigt auf das
  Common-Dir; ein im Worktree installierter Hook gilt für alle Worktrees desselben Repos.
  Bewusst akzeptiert (das Repo hat eine Modus-Wahrheit in `project.yaml`).
- **Umgehbarkeit:** Jeder Git-Hook ist per `--no-verify` umgehbar. Der Hook ist eine
  Convention boundary; die Prosa verbietet die Umgehung.
- **Interpreter-Pfad:** Der Hook bettet `sys.executable` ein; fehlt er später, fällt der
  Hook auf `python3` zurück, sonst fail-closed mit Hinweis auf einen neuen Sync.
- **`git commit -a`:** zum Commit-Zeitpunkt nachgestagte Änderungen sieht `--scan-staged`
  nicht. Dokumentierter Randfall; Empfehlung bleibt explizites `git add`.
- **Fremde Hooks:** Wer einen eigenen `pre-commit` nutzt, bekommt keinen Gate; `--validate`
  warnt statt zu überschreiben.
- **Rebaseline:** Die geänderte Prosa bewegt Hashes von ~40 generierten Dateien; der
  Rebaseline läuft separat und wird über den WRITE-`--json`-Report belegt (#1475).
