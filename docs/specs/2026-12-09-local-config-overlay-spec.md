# Local Config Overlay (`project.yaml.local`) — Spec

> Status: APPROVED (2026-12-09)
> **Issue:** #832
> **spec-id:** SPEC-local-config-overlay-2026-12-09
> **Revision:** 3 (2026-12-09) — Review-Runden 1 und 2 eingearbeitet, siehe Revision-Log
> **Basis:** Soll-Basis `origin/main` @ `9e3d41b6`. Verifiziert am Arbeitsbaum 2026-12-09
> (Branch `feat/orchestrator-model-routing` @ `f124ccdd`, nicht `main`) — Zeilennummern
> können auf `origin/main` abweichen; jede Abweichung ist als „Arbeitsbaum" markiert.
> **Klassifikation:** L (~14 Dateien) / **Architectural** (öffentlicher Config-Contract,
> Schema betroffen, mehr als eine Subsystemgrenze: Sync, Gitignore, Admin, Fleet, Optimizer, Hooks).
> **Batch:** Config & Prozess 2026-12-09.

## Problem / Ziel / Nicht-Ziele

### Problem (verifiziert)

`load_config()` liest genau **eine** Datei; es gibt kein Overlay, keine Merge-Ebene.

- `scripts/lib/config.py:584-641` (`load_config`): ein `yaml_safe_load` bzw. `json.load`,
  danach `_normalize_*` und `_validate_config`. Kein Zweitfile, keine Merge-Funktion.
  Zwei Details sind für das Overlay entscheidend und in Rev. 2 explizit Vertrag:
  die `.json`→`.yaml`-Schwesterauflösung (`:590-601`, nur wenn der `.json`-Pfad **fehlt**)
  und `normalize_release_checklist_mode` (`:635-636`).
- Der Issue-Body nennt `config.py:221` und `:425`; beide Zeilen sind gedriftet (#1379):
  aktuell `load_config` `:584`, `_validate_providers` `:995`.
- `_validate_providers` (`scripts/lib/config.py:995-1044`) ist fail-closed und läuft
  **nach** dem Parse (aufgerufen aus `_validate_config` `:932`) — ein Overlay würde also
  mitvalidiert, wenn es im selben Dict landet.
- Es gibt bereits ein `.local`-Muster, aber nur für Provider-Dateien:
  `.gitignore:31` (`.meta-config/secrets.local.yaml`), `.gitignore:3`
  (`.claude/settings.local.json`), `.gitignore:33` (`.opencode/mcp.local.json`).
- `secrets.local.yaml` wird als Gitignore-Eintrag über `scripts/lib/mcp.py:511-518`
  (`SECRETS_LOCAL_FILE`) in den Managed Block geschrieben; `load_config` selbst kennt sie
  nicht.

### Ziel

Eine optionale, gitignorierte zweite Ebene `.meta-config/project.yaml.local`, die über
`project.yaml` gemergt wird, **ohne** Sicherheits-/Autoritäts-Keys zu öffnen, **ohne** in
geteilte Dateien zurückgeschrieben zu werden und **ohne** Verhalten für Projekte ohne
`.local` zu ändern.

`load_config()` selbst bleibt der Basis-Loader (Write-back-Schutz). Das Overlay wird über
die neue Funktion `load_effective_config()` in den Lesepfad des Syncs eingebunden
(Abweichung von der wörtlichen FR-1-Formulierung, die `load_config` als Merge-Ort nennt;
Grund: `fill_defaults` und `update_deactivation_config` schreiben das geladene Dict zurück).
FR-1 ist über `load_effective_config` erfüllt.

### Nicht-Ziele

1. Kein Ersatz für `project.yaml` (geteilte Datei bleibt Quelle der Wahrheit).
2. Keine Provider-Erweiterung (#800): unbekannte Provider bleiben ein harter Fehler
   (`config.py:1017-1044`).
3. Keine Credential-Ablage in `project.yaml` oder `project.yaml.local` (S-1..S-4, Issue
   #832: Credentials gehören in keinen YAML-Config-Pfad, auch nicht in eine gitignorierte
   Datei); der einzige Credential-Pfad bleibt `.meta-config/secrets.local.yaml`.
4. Kein Multi-Level-Overlay (base/team/user), kein JSON-Overlay.
5. Keine Änderung an Hook-Lesern: Hooks lesen `project.yaml` direkt (siehe Datenfluss) und
   sehen das Overlay **nicht**; deshalb sind Runtime-Reader-Keys im Overlay gesperrt
   (IC-3 Regel 2 und 6).
6. Keine Admin-UI-Bearbeitung des Overlays (die Admin-UI liest/schreibt die Basisdatei roh,
   `scripts/admin-server.py:1527-1535` lesen, Schreiben ab `:1537`).

### Referenzierte IDs aus Issue #832

| ID | Bedeutung (Issue #832) |
|---|---|
| FR-6 | `sync.py` protokolliert im Log, ob und welche `.local` geladen wurde — inkl. Schlüsselnamen, nie Werte |
| NFR-2 | Keine Werte aus der `.local` in Logs, `sync.log`, generierten Agent-Dateien oder `generated-file-hashes.json` |
| S-1..S-4 | Sicherheitsanforderungen: Credentials nie in `project.yaml` (S-1) und nie in `project.yaml.local` (S-2); `.local` ist Konfiguration, kein Secret-Store (S-3); NFR-2 gilt besonders für `.local` (S-4) |

## Interface Contracts

Alle Signaturen sind Ziel-Contracts; bestehende Namen bleiben unverändert, wo nichts
gefordert ist.

### IC-1 `scripts/lib/config.py` (neu)

`load_config()` wird in drei wiederverwendbare Schritte zerlegt, damit das Overlay exakt
dieselbe Semantik erbt (Review M4):

```python
LOCAL_OVERLAY_SUFFIX = ".local"

def _resolve_config_path(config_path: Path) -> Path:
    """Resolve the base path exactly like load_config() today.

    A missing .json path falls back to its existing .yaml sibling
    (config.py:590-601); a path that still does not exist exits 1 with
    'ERROR: config not found: <path>'.
    """

def _parse_config_file(config_path: Path, *, force_yaml: bool = False) -> dict:
    """Parse one YAML/JSON config file with load_config()'s exact error contract.

    YAML (.yaml/.yml, or force_yaml=True): 'ERROR: YAML parse error in <path>
    (line L, col C): ...' (config.py:609-620); without PyYAML: 'ERROR: PyYAML
    not installed but <name> requires it. Run: pip install pyyaml'
    (config.py:604-608, also applies to a forced-YAML overlay). JSON
    otherwise: 'ERROR: JSON parse error in <path> (line L, col C): ...'.
    force_yaml=True is required for overlays: '<config>.local' has suffix
    '.local', not '.yaml'.
    """

def _finalize_config(config: dict, config_path: Path) -> dict:
    """Shared tail of load_config() (config.py:632-640), in this order:
    _normalize_null_blocks, _normalize_auto_commit_mode,
    _normalize_subagent_permissions_mode,
    release_checklist.normalize_release_checklist_mode, _validate_config,
    _normalize_non_mapping_blocks. Mutates and returns config.
    """

def local_overlay_path(config_path: Path) -> Path | None:
    """Return Path(str(config_path) + '.local') for .yaml/.yml configs, else None.

    project.yaml -> project.yaml.local; agent-meta.config.yaml ->
    agent-meta.config.yaml.local. Built by string concatenation, never
    with_suffix() (which would replace '.yaml' with '.local'). JSON configs
    have no overlay.
    """

def merge_local_overlay(base: dict, overlay: dict) -> dict:
    """Pure merge, returns a new dict, never mutates its inputs:
    dict -> recursive, list -> replace, scalar -> replace,
    None in overlay -> delete the key from the result.
    An empty overlay mapping is a no-op for that key."""

def load_effective_config(
    config_path: Path,
    *,
    local: bool = True,
    log: SyncLog | None = None,
) -> dict:
    """Base config + optional local overlay, normalized and validated.

    Exactly load_config() semantics on the MERGED mapping:
    1. base = _resolve_config_path(config_path)
    2. base_cfg = _parse_config_file(base)
    3. overlay_path = local_overlay_path(base)   # after resolution
    4. no overlay (JSON, absent, or local=False) -> _finalize_config(base_cfg, base)
       side effects of this branch: JSON + existing Path(str(base) + '.local')
       -> the ignored-overlay WARNING; local=False + existing overlay ->
       log.note('local-config', 'ignored <overlay> due to --no-local-config')
    5. overlay_cfg = _parse_config_file(overlay_path, force_yaml=True)
    6. _validate_local_overlay(...)              # path gate, IC-3 Regel 1-5
    7. merged = merge_local_overlay(base_cfg, overlay_cfg)
    8. _enforce_protected_equality(...)          # effect gate, IC-3 Regel 6
    9. log the local-config line (only key names)
    10. return _finalize_config(merged, base)
    """
```

`load_config` bleibt verhaltensgleich:

```python
def load_config(config_path: Path) -> dict:
    resolved = _resolve_config_path(config_path)
    return _finalize_config(_parse_config_file(resolved), resolved)
```

### IC-2 `scripts/lib/config.py` (unverändert als Vertrag)

```python
def load_config(config_path: Path) -> dict:
    """Load exactly ONE file (base). Unchanged semantics: no overlay.

    The loader for write-back paths that persist the whole mapping through
    config-aware writers (fill_defaults, update_deactivation_config). It is
    NOT the only writer path in the codebase: the Admin-UI ConfigManager
    reads/writes raw YAML (admin-server.py:1527-1535 read, write from :1537)
    and the optimizer applies hunks to raw config text
    (meta_optimizer.py:2067). Those bypass it deliberately and keep doing so.
    """
```

Ein Test pinnt, dass `fill_defaults` und `update_deactivation_config`
`load_config` (Basis) statt `load_effective_config` verwenden (AC-12c).

### IC-3 Admissible-Keys-Policy (`scripts/lib/config.py`)

```python
_LOCAL_OVERLAY_ANNOTATION = "x-local-overlay"

def _local_overlay_allowed_paths(schema_path: Path | None = None) -> frozenset[str]:
    """Top-level schema properties annotated x-local-overlay: true.

    schema_path defaults to <framework root>/config/project-config.schema.json
    (same resolution as config.py:953). A missing, unreadable or invalid
    schema is fail-closed: ERROR + sys.exit(1), never a silent empty set.
    An empty annotation set is valid: every overlay key is then rejected.
    """

def _validate_local_overlay(
    overlay: dict, config_path: Path, overlay_path: Path,
) -> None:
    """Hard-reject any overlay path that is not admissible. sys.exit(1)."""

def _enforce_protected_equality(
    base: dict, merged: dict, overlay_path: Path,
) -> None:
    """Hard-reject any merge result that changes a protected key's value.
    A dotted-path lookup through a non-mapping yields MISSING.
    sys.exit(1)."""
```

Regeln (jede Verletzung = `sys.exit(1)` mit Datei und, wo einschlägig, Key-Pfad + erlaubter Liste):

1. **Schema-Annotation:** Nur Top-Level-Properties mit `"x-local-overlay": true` in
   `config/project-config.schema.json` sind zulässig. Default = nicht zulässig
   (fail-closed). Das Schema erlaubt unbekannte Keywords (`additionalProperties: true`,
   `:3458`), `x-local-overlay` ist also ein reines Metadatum ohne Validator-Wirkung.
2. **Runtime-Reader-Gate (Pfad):** Zusätzlich gesperrt ist jeder Pfad, der in
   `config/runtime-config-readers.yaml` als `readers[].key` registriert ist
   (`:24-56`: `repo_containment`, `orchestrator`, `variables.TEST_COMMAND`,
   `variables.TEST_TIMEOUT`, `variables.GIT_MAIN_BRANCH`, `admin-ui`, `viz`,
   `lifecycle-triggers`) oder darunter liegt. Grund: der Hook liest die Basisdatei,
   nicht das Overlay (`hooks/1-generic/dod-push-check.sh:246-251`, `:307-337`,
   `hooks/1-generic/lib/hook_containment_config.py`).
3. **Credential-Gate:** Pfade, deren Segmente `config/runtime-config-readers.yaml:64-70`
   (`credentials.name_patterns`, `credentials.keys`) treffen, sind gesperrt.
4. **Explizit gesperrte Autoritätsblöcke** (`_EXPLICITLY_BLOCKED`, auch wenn später
   versehentlich annotiert): `orchestrator`, `repo_containment`, `auto_commit`,
   `subagent_permissions`, `provider-isolation`, `runtime-gate`, `hooks`,
   `provider-overrides`, `permission-mode-overrides`, `admin-ui`, `fleet`,
   `allow-committed-secrets`, `spec-plan-workflow.approval`.
5. **Overlay-Form:** Das Overlay als Ganzes muss ein Mapping sein, sonst
   `ERROR: <overlay>: local config must be a mapping, got <type>.` Ein `null` als
   Top-Level-Overlay-Wert ist nicht zulässig (es gibt keinen Schlüssel zu löschen);
   `null` innerhalb eines zulässigen Blocks löscht den Key (IC-1).
6. **Effekt-Gleichheit nach Merge (Review M2):** Nach dem Merge muss für jeden
   geschützten Pfad der effektive Wert **deep-equal** zum Basiswert sein. Geschützt sind
   alle Pfade aus Regel 2 und 3 sowie jeder Pfad in der Basis, dessen Segment ein
   Credential-Muster trifft. Das fängt Parent-Ersetzungen ab, die der Pfad-Gate nicht
   sieht (Merge ersetzt Skalar/Liste komplett):
   - `variables: "x"` oder `variables: []` ersetzt den ganzen Block,
   - `variables: {TEST_COMMAND: null}` löscht den Reader-Key,
   - `variables: null` wird bereits von Regel 5 abgewiesen.
   Zusätzlich wird für jeden Top-Level-Block, der selbst geschützt ist oder unter dem ein
   geschützter Pfad liegt, der **Typ nach Merge** mit dem Typ in der Basis verglichen
   (`type(base.get(block)) == type(merged.get(block))`, nur wenn der Block in der Basis
   existiert). Damit wird eine Parent-Ersetzung auch dann abgefangen, wenn der geschützte
   Leaf in der Basis fehlt: Basis `variables: {PROJECT_NAME: demo}` + Overlay
   `variables: "x"` → Exit 1, obwohl `variables.TEST_COMMAND` vorher wie nachher MISSING
   wäre (der Pfad-Gate allein sähe hier nichts).
   Meldung (Pfad- und Typ-Verletzungen): `ERROR: <overlay>: protected key '<path>' differs
   from project.yaml after merge (read at runtime). Keep it unchanged or remove it from
   the overlay.`
   Die Registry (`config/runtime-config-readers.yaml`) wird für Regel 2/3/6 einmal
   gelesen; ist sie nicht lesbar, bricht das Overlay-Laden mit `ERROR: cannot read
   runtime-reader registry <path>: <reason>` ab (fail-closed). Projekte ohne Overlay
   sind davon nicht betroffen.

**Initiale Annotationen** (kleinster nutzbringender Satz): `model-overrides`,
`model-override-all`, `max-tokens-overrides`, `temperature-overrides`, `tier-preset`,
`dod-preset`, `conventions-preset`, `variables`, `max-parallel-agents`.

Bewusst **nicht** in diesem Slice:

- `roles`, `provider-options`, `speech-mode` — unverändert (eigener Schema-Edit nach Review).
- `rules-preset` — ist kein Property in `config/project-config.schema.json` (Top-Level
  `additionalProperties: true`, `:3458`; gelesen in `sync_pipeline.py:207`). Eine
  Allowlist-Annotation ist ohne Schema-Property nicht möglich (Review M3).
- `ai-provider`, `ai-providers`, `default-provider` — sie bestimmen die aktive
  Provider-Menge und damit den Hook-Satz; `AGENT_META_PROVIDER` wird in den Hook gebacken
  (`hooks/1-generic/orchestrator-guard-impl.sh:759`) und fließt in
  `orchestrator.provider-overrides.<Provider>` (`hooks/1-generic/lib/hook_guard_policy.py:74-79`,
  Aufruf `orchestrator-guard-impl.sh:778`). Eine spätere Annotation erfordert ein
  Threat-Model und eine P0-Warnung bei Basis/Overlay-Abweichung (Review M6).

Erweiterung der Allowlist ist ein reiner Schema-Edit plus Test.

### IC-4 CLI (`scripts/sync.py`)

```python
parser.add_argument(
    "--no-local-config", action="store_true",
    help="Ignore the local config overlay (<config>.local) for this run (CI determinism).",
)
```

Ablage direkt neben `--config` (`scripts/sync.py:321-323`). Threading:
`scripts/lib/cli_commands.py:727` und `scripts/lib/sync_pipeline.py:195` rufen
`load_effective_config(config_path, local=not args.no_local_config, log=log)`.
`scripts/lib/cli_commands.py:1297` (`_regenerate_active_providers`) ebenso
(`ctx.args.no_local_config`, `ctx.log`). `fill_defaults` (`sync_pipeline.py:192`) und
`update_deactivation_config` bleiben bei `load_config` (IC-6). `--validate` nutzt
denselben Load in `cli_commands.py:727` (`_handle_validate` liest `ctx.config`,
`cli_commands.py:1850`).

### IC-5 Gitignore (`scripts/lib/gitignore.py`)

```python
FRAMEWORK_LOCAL_ENTRIES: tuple[str, ...] = (
    ".meta-config/project.yaml.local",
    "agent-meta.config.yaml.local",
)

def framework_baseline_entries() -> list[str]:
    """... now includes FRAMEWORK_LOCAL_ENTRIES ..."""
```

Standard-Config-Pfade sind `.meta-config/project.yaml`, `agent-meta.config.yaml` und
`agent-meta.config.json` (`cli_commands.py:115-119`); JSON hat kein Overlay, deshalb genau
diese zwei Einträge. Ein explizit übergebener `.yml`-Pfad (`foo.yml.local`) wird nicht
automatisch ignoriert und ist dokumentiert.

Zusätzlich muss `compute_base_gitignore_entries()` (`gitignore.py:240-397`) dieselben
Einträge unbedingt anhängen (analog `FRAMEWORK_GENERATED_ENTRIES` `:379-383`), weil der
Claude-Pfad `framework_baseline_entries()` **nicht** nutzt (`sync_pipeline.py:2104-2126`).

### IC-6 Schreibpfade (Pflicht-Änderungen)

| Stelle | Heute | Contract |
|---|---|---|
| `scripts/lib/config.py:1967` in `fill_defaults` | `load_config` + Write-back `:2052-2057` | bleibt `load_config` (Basis); Kommentar + Test pinnen es (AC-12c) |
| `scripts/lib/deactivation.py:163-207` | schreibt das übergebene (ggf. gemergte) `config` zurück (`:205`), Signatur nimmt `config` als 4. Positional (`:167`) | Signatur wird `update_deactivation_config(config_path, provider_config, deactivated_providers, log, *, dry_run=False, replace=False)`; die Funktion lädt die Basis selbst (`load_config`) und mutiert nur `provider-deactivation`. Call-Sites werden mitgezogen: `cli_commands.py:1324`, `:1357`, `tests/test_persistence_atomicity.py:330` (Review m9) |
| `scripts/admin-server.py:1527-1535` (read) / ab `:1537` (write) | roher YAML-Read/Write der Basis | unverändert; Overlay wird nie über die Admin-UI geschrieben |
| `scripts/lib/fleet_client.py:637` / `:646-648` (get-config), `:122` (fleet settings), `:849` (`_config`) | `load_config` + SHA-256 der Rohbytes | bleibt Basis: Fleet-`get-config` exponiert das lokale Overlay nicht; Docstring-Änderung |

### IC-7 Optimizer-Interaktion (`scripts/lib/meta_optimizer.py`)

Der Optimizer liest den Config-Text roh (`:1677`, `:2067`) und bindet Proposals an dessen
Hash (`OptimizerProposal.project_yaml_sha256`, `:267`, gesetzt `:1351`, geprüft
`:2077-2084` und in der Preview `:1986`). Mit Overlay wäre das unvollständig gebunden.
Vertrag (Review M7):

```python
def local_overlay_sha256(config_path: Path) -> str | None:
    """SHA-256 of the raw overlay bytes (local_overlay_path(config_path)),
    or None when the overlay is absent or the base is JSON."""

@dataclass(frozen=True)
class OptimizerProposal:
    ...
    local_overlay_sha256: Optional[str] = None
    dropped: Tuple[Tuple[str, str], ...] = ()   # (candidate id, reason)
```

- **Proposal:** `proposal.json` trägt `local_overlay_sha256`. Kandidaten, deren
  `yaml_path` vom Overlay überschrieben wird, entfallen aus `candidates` und erscheinen in
  `dropped` mit Grund `overlay-shadowed`. „Überschrieben" heißt nach Merge-Semantik: ein
  Ancestor ist im Overlay kein Mapping (Skalar/Liste/`null` ersetzt oder löscht den
  Teilbaum) oder der exakte Pfad ist im Overlay vorhanden (auch mit `null`).
- **Apply:** `apply_config_patch` prüft zusätzlich den aktuellen Overlay-Hash; Abweichung →
  Exit 1 mit `meta-optimizer.stale-proposal` und Meldung „local overlay changed since the
  proposal was written". Akzeptierte Kandidaten-IDs, die im Overlay liegen, werden als
  `(id, "overlay-shadowed")` abgelehnt (Exit 1, nichts geschrieben).
- **Preview-Bindung:** `_check_preview_binding` (`:1975-1990`) vergleicht auch
  `local_overlay_sha256`.
- **Threading:** `local: bool = True` durch `run_optimize_config` (`:1625`) und
  `apply_config_patch` (`:2014`); `_handle_optimize_config` (`cli_commands.py:1615`) und
  `_handle_apply_config_patch` (`:1644`) übergeben `local=not args.no_local_config`.
  `local=False` ⇒ Hash `None`, keine `overlay-shadowed`-Drops.
- Die Lossless-Proof-Ebene bleibt auf dem Basis-Text: Kandidaten sind nur nicht
  geshadowte Keys, das Overlay wird vom Optimizer nie geschrieben, und der Merge ist
  deterministisch — die Basis-Proof-Aussage überträgt sich damit auf die effektive Config.

### IC-8 Watcher-Hook (`hooks/1-generic/sync-on-config-change.sh`)

Der Hook reagiert heute nur auf `*.meta-config/project.yaml` (`:88-91`). Contract:
das Case-Muster wird um `*.meta-config/project.yaml.local` erweitert (JSON bleibt aus;
die Legacy-Root-Pfade `agent-meta.config.yaml[.local]` werden — wie schon ihr Basis-Pfad
heute — nicht beobachtet, das ist vorbestehend und nicht Teil dieses Slices).
Hook-Version `1.4.0` (`:3`) → `1.5.0` mit Changelog-Zeile. Der Hook ist
`enabled_by_default: false`; er liest keine Config-Werte, er beobachtet nur den
Dateipfad (Review m12).

### Fehlerpfade (alle `sys.exit(1)` mit `stderr`, Datei genannt)

| Fall | Meldung (Muster) |
|---|---|
| Overlay-YAML-Syntaxfehler | `ERROR: YAML parse error in <overlay> (line L, col C): ...` (Spiegel von `config.py:609-620`) |
| Overlay ist kein Mapping | `ERROR: <overlay>: local config must be a mapping, got <type>.` |
| Nicht zulässiger Key | `ERROR: <overlay>: key '<path>' is not allowed in a local overlay. Allowed: <sorted list>.` |
| Runtime-Reader-Key | `ERROR: <overlay>: key '<path>' is read at runtime from project.yaml (config/runtime-config-readers.yaml) and cannot be overridden locally.` |
| Geschützter Key nach Merge verändert | `ERROR: <overlay>: protected key '<path>' differs from project.yaml after merge (read at runtime). Keep it unchanged or remove it from the overlay.` |
| Registry nicht lesbar | `ERROR: cannot read runtime-reader registry <path>: <reason>` |
| Schema für Allowlist nicht lesbar | `ERROR: cannot read local-overlay allowlist from <schema>: <reason>` |
| Overlay bei JSON-Config vorhanden | WARNING, ignoriert: `WARNING: <overlay> ignored: only YAML configs support a local overlay.` |
| `--no-local-config` + Overlay vorhanden | `log.note("local-config", "ignored <overlay> due to --no-local-config")`, kein Abbruch |

### Logging (FR-6)

`load_effective_config(..., log=...)` emittiert genau einen `log.note`-Eintrag, wenn ein
Overlay geladen wurde:

```
log.note("local-config", "loaded <overlay path> (keys: model-overrides, variables)")
```

Logformat, exakt: `target="local-config"`, Reason `loaded <overlay path>` gefolgt von
`(keys: <k1>, <k2>)`; `keys` sind die **Top-Level-Keys** der Overlay-Datei,
lexikographisch sortiert, `", "`-getrennt. Keine Leaf-Pfade. Nur Schlüsselnamen, **nie**
Werte (NFR-2). Pfade werden so ausgegeben, wie sie übergeben wurden (kein Relative-Pfad-Raten).
Ohne Overlay: keine Zeile. Bei JSON-Overlay: die WARNING oben statt einer Notiz.

Ein Lauf ruft `load_effective_config` mehrfach auf (`_build_context` `cli_commands.py:727`,
Reload nach `fill_defaults` in `_sync_stage_config_and_presets` `sync_pipeline.py:195`,
ggf. `_regenerate_active_providers` `cli_commands.py:1297`). `SyncLog.note` appendet daher
einen Eintrag nur, wenn die formatierte Zeile noch nicht in `self.infos` steht (erste
Position bleibt, `scripts/lib/log.py:93-106`) — die `local-config`-Zeile erscheint so genau
einmal pro Lauf (Test `test_note_deduplicates_identical_entries` in `tests/test_log.py`).

### Overlay-Permissions (Review m17, info)

Das Overlay wird nie geschrieben, also auch nie `chmod`-t. Auf POSIX-Systemen gilt: wenn
`overlay_path.stat().st_mode & 0o077` gesetzt ist, gibt `load_effective_config` einmal pro
Laden `WARNING: <overlay> is group/world-readable; run: chmod 600 <overlay>` aus (stderr).
`project.yaml` selbst wird weiterhin über `harden_admin_config_files`
(`config.py:2064-2066`, `permissions.py:49`) gehärtet.

## Datenfluss

```
--config <path> ──► _resolve_config_path ──► Basis-Pfad
                      (.json fehlt + .yaml existiert ⇒ .yaml, config.py:590-601)
                                │
 .meta-config/project.yaml ──parse──► base dict
                                │
 .meta-config/project.yaml.local ──parse (force YAML)──► overlay dict
                                │  IC-3 Regel 1-5 (Allowlist / Runtime-Reader / Credential)
                                ▼
                merge_local_overlay(base, overlay)
                (dict rekursiv, list/scalar replace, null löscht)
                                │
                IC-3 Regel 6: Effekt-Gleichheit der geschützten Keys
                                ▼
   _finalize_config: _normalize_null_blocks / _normalize_auto_commit_mode /
   _normalize_subagent_permissions_mode / normalize_release_checklist_mode
                                ▼
   _validate_config  (inkl. _validate_providers, Schema-Warnungen)
                                ▼
   _normalize_non_mapping_blocks ──► effective config
                                ▼
     sync/render (sync_pipeline.py:195, cli_commands.py:727)

Schreibpfade (nie Overlay):
  fill_defaults (config.py:1967) ──► project.yaml
  update_deactivation_config (deactivation.py:205) ──► project.yaml
  Admin-UI ConfigManager (admin-server.py:1527-1535 / :1537) ──► project.yaml
  Optimizer-Applier (meta_optimizer.py:2067) ──► project.yaml (Hunks)
Fleet get-config (fleet_client.py:637) ──► liest Basis, hashed Rohbytes
Hooks (bash/python) ──► lesen project.yaml direkt, sehen Overlay nicht
```

Invariante **INV-1:** Jeder Key außerhalb der IC-3-Allowlist ist base-identisch. Darum
bleiben Bypass-Leser korrekt, die nur nicht-zulässige Blöcke lesen:
`scripts/lifecycle_check.py:46-61` (`lifecycle-triggers`),
`scripts/lib/auto_github_release.py:204-213` (`release`),
`scripts/lib/consistency/project_context_injection.py:43-48`,
`scripts/lib/consistency/issue_labels.py:104-109`,
`scripts/lib/consistency/spec_plan.py:293-304` (`spec-plan-workflow` ohne `approval`).
Wird ein Block künftig annotiert, MUSS jeder Bypass-Leser dieses Blocks migriert oder
der Block wieder aus der Allowlist genommen werden.

## Wer liest Basis, wer effektiv (Review M7)

Verifiziertes Inventar am Arbeitsbaum. Regel: **effektiv** = `load_effective_config`;
**Basis** = `load_config` oder Rohdatei-Zugriff. Ein Basis-Leser bleibt nur korrekt, weil
INV-1 gilt (nicht-zulässige Keys sind base-identisch) oder weil er bewusst die lokale
Sicht ausblendet.

| Leser | Quelle | Begründung |
|---|---|---|
| Sync-Render-Pfad `cli_commands.py:727` → `sync_pipeline.py:195` | effektiv | Sync rendert aus der effektiven Config |
| `_regenerate_active_providers` `cli_commands.py:1297` | effektiv (nach IC-6) | Re-Render nach Deactivate/Activate |
| `fill_defaults` `config.py:1967` | Basis | schreibt `project.yaml` zurück (IC-6) |
| `update_deactivation_config` `deactivation.py:163` | Basis (nach IC-6) | schreibt `project.yaml` zurück (IC-6) |
| Admin-UI `ConfigManager` `admin-server.py:1527-1535` / `:1537` | Basis (roh) | Editor der Basisdatei, Nicht-Ziel 6 |
| Fleet `get-config` `fleet_client.py:637` + `:646-648`; `load_fleet_settings` `:122`; `_config` `:849` | Basis | exponiert das lokale Overlay nicht; Hash der Rohbytes |
| Optimizer Proposal/Apply `meta_optimizer.py:1351`, `:1677`, `:2067` | Basis-Hash + effektive Kandidaten | IC-7: Hash bindet beide Dateien, Kandidaten sehen die effektive Config |
| `measure_context.py:254`, `run_role_routing_eval.py:587` | Basis | Mess-/Eval-Werkzeuge: Basis ist die reproduzierbare Baseline (CI nutzt `--no-local-config`) |
| `lifecycle_check.py:37-43` / `:46-61` | Basis (roh) | Lifecycle-Hook liest `lifecycle-triggers` (Runtime-Reader) |
| `auto_github_release.py:204-213` | Basis | `release` ist nicht überlagerbar |
| `consistency/project_context_injection.py:43-48`, `issue_labels.py:104-109`, `spec_plan.py:293-304` | Basis | Validatoren; `spec-plan-workflow.approval` ist gesperrt |
| `context.py:1889-1908` (`_project_config_for_init`), `rebaseline.py:434` (tmp-sink), `cli_commands.py:228` (tmp-sink) | Basis | Settings-Init liest `orchestrator` (gesperrt); tmp-sink ist nicht überlagerbar |
| Doctor-Detektoren `doctor_detectors.py:39-40` (liest `project.yaml` + Registry roh) | Basis | Registry-Keys sind im Overlay gesperrt ⇒ kein Split Brain |
| Hooks `dod-push-check.sh:246-251`, `:307-337`, `hook_guard_policy.py`, `hook_containment_config.py` | Basis | Runtime-Reader; IC-3 Regel 2/6 |
| `sync-on-config-change.sh:88-91` | Dateipfad-Watcher | liest keine Werte; Trigger wird um Overlay-Pfade erweitert (IC-8) |

## Acceptance Criteria

1. **AC-1 (Overlay-Merge, nicht gesperrte Keys):** Given `project.yaml` mit `variables: {BUILD_COMMAND: make, PROJECT_NAME: demo}` und `project.yaml.local` mit `variables: {BUILD_COMMAND: "make -j4"}`, When `load_effective_config`, Then `variables == {BUILD_COMMAND: "make -j4", PROJECT_NAME: demo}`.
2. **AC-2 (List-Replace):** Given Basis `variables: {FLAGS: [a, b]}` und Overlay `variables: {FLAGS: [c]}`, When Merge, Then `variables.FLAGS == [c]` (kein Append).
3. **AC-3 (Null-Delete):** Given Basis `variables: {X: 1, Y: 2}` und Overlay `variables: {X: null}`, When Merge, Then ist `X` im Ergebnis nicht enthalten und `Y == 2`.
4. **AC-4 (Keine `.local` ⇒ identisch zu `load_config`):** Für jede Fixture-Config `project.yaml`, `project.yml`, `project.json` und `foo.json` (während `foo.yaml` existiert): `load_effective_config(path) == load_config(path)` (Deep-Equality) und keine `local-config`-Zeile.
5. **AC-5 (Determinismus):** Zwei Overlay-Dateien mit identischem Inhalt, aber unterschiedlicher Key-Reihenfolge, ergeben dieselbe `local-config`-Logzeile mit lexikographisch sortierter Key-Liste (`keys: a, b`, nicht Dateireihenfolge) und dasselbe Merge-Ergebnis. Die Logzeilen-Assertion ist der fehlschlagbare Teil (Dict-Gleichheit allein ignoriert Einfüge-Reihenfolge).
6. **AC-6 (Nicht zulässiger Key):** Given Overlay `orchestrator: {mode: strict}`, When Laden, Then `SystemExit` mit Code 1 und stderr nennt `orchestrator` sowie die erlaubte Liste.
7. **AC-7 (Runtime-Reader-Key):** Given Overlay `variables: {TEST_COMMAND: "false"}`, Then Exit 1 mit Verweis auf `config/runtime-config-readers.yaml`; `variables: {BUILD_COMMAND: make}` bleibt erlaubt.
8. **AC-8 (Provider fail-closed bleibt):** Given Overlay `ai-providers: [Opencode]`, Then Exit 1 aus dem Overlay-Gate (Key nicht erlaubt, `ai-providers` fehlt in der erlaubten Liste); Given Basis `ai-providers: [Claud]` ohne Overlay, Then Exit 1 aus `_validate_providers` mit „unknown provider".
9. **AC-9 (Kaputtes YAML):** Given Overlay mit `a: [`, Then Exit 1 und stderr enthält den Overlay-Dateinamen und `line`.
10. **AC-10 (JSON-Config):** Given `--config foo.json` (existiert) und vorhandener `foo.json.local`, Then WARNING und unverändertes Verhalten (kein Merge). Given `--config foo.json`, aber nur `foo.yaml` existiert, Then ist die Basis `foo.yaml` und `foo.yaml.local` wird gemergt.
11. **AC-11 (`--no-local-config`):** Given Overlay vorhanden, When `sync.py --no-local-config`, Then wird das Overlay nicht angewandt und genau ein `log.note` mit Target `local-config` und Reason `ignored <overlay> due to --no-local-config` geloggt. „Genau ein" gilt trotz mehrfachem Laden im selben Lauf (`_build_context` `cli_commands.py:727`, Reload in `_sync_stage_config_and_presets` `sync_pipeline.py:195`, ggf. `_regenerate_active_providers` `cli_commands.py:1297`): `SyncLog.note` appendet einen identischen `(target, reason)`-Eintrag nur einmal (Test `test_note_deduplicates_identical_entries` in `tests/test_log.py`).
12. **AC-12 (Kein Write-back-Leak):** (a) Given Overlay `variables: {X: local}` und eine vollständige Basis, When `fill_defaults` läuft, Then sind die `project.yaml`-Bytes vorher/nachher identisch und `local` erscheint nicht. (b) When `update_deactivation_config` läuft, Then liegen alle geänderten Pfade der Basis unter `provider-deactivation` und kein Overlay-Wert erscheint. (c) Ein Pin-Test monkeypatcht `load_effective_config` auf `raise` und belegt, dass beide Funktionen weiterhin erfolgreich sind.
13. **AC-13 (Gitignore):** Nach einem Sync in einem frischen Projekt enthält der Managed Block `.meta-config/project.yaml.local` und `agent-meta.config.yaml.local` sowohl auf dem dedizierten Context-Pfad als auch auf dem additiven Pfad (`framework_baseline_entries()` enthält beide).
14. **AC-14 (Log-Redaktion):** Given Overlay `variables: {BUILD_COMMAND: "make token=abc"}`, Then enthält die `local-config`-Logzeile `variables`, aber weder den Leaf-Namen `BUILD_COMMAND` noch `abc` oder `token=` (Top-Level-Logformat, NFR-2).
15. **AC-15 (`--validate`):** `sync.py --validate` mit gültigem Overlay durchläuft den normalen Validate-Pfad; mit unzulässigem Overlay-Key bricht es mit Exit 1 vor jedem Render ab (derselbe Load wie Plain-Sync, `cli_commands.py:727`).
16. **AC-16 (Rückwärtskompatibilität + absichtliche Golden-Updates):** Die bestehende Testsuite läuft ohne `.local`; die **einzigen** erwarteten Pin-/Golden-Änderungen sind: `tests/test_gitignore_platform_defaults.py:48` (erwartete Baseline-Liste, `:96` bleibt gültig), `tests/fixtures/ac01-baseline/hashes.json` für `sync-on-config-change.sh` (`:139`, `:628`) inkl. der betroffenen `generated-file-hashes.json`-Einträge, sowie der Managed Block der Repo-eigenen `.gitignore`. Keine weiteren Golden-Änderungen.
17. **AC-17 (Effekt-Gleichheit, Review M2):** Given Basis `variables: {TEST_COMMAND: pytest}` und je einem Overlay `variables: "x"` (Parent-Skalar), `variables: []` (Parent-Liste) oder `variables: {TEST_COMMAND: null}` (Leaf-null), Then Exit 1 und die Meldung enthält `variables` (`variables.TEST_COMMAND` beim Leaf-null); `variables: null` bricht bereits über IC-3 Regel 5 ab. Zusätzlich: Given Basis `variables: {PROJECT_NAME: demo}` (kein geschützter Leaf) und Overlay `variables: "x"`, Then Exit 1 mit `variables` in der Meldung (Typ-Gleichheit der Blöcke, IC-3 Regel 6).
18. **AC-18 (Schema-Allowlist-Fehlerpfad, Review m14):** `_local_overlay_allowed_paths(schema_path=<nicht existierend>)` → `SystemExit(1)` mit `ERROR:` und dem Schema-Pfad; ein Schema ohne Annotationen ergibt eine leere Allowlist, gegen die jeder Overlay-Key abgelehnt wird.
19. **AC-19 (Explizit gesperrt schlägt Annotation, Review m16):** Given `_local_overlay_allowed_paths` liefert `{"orchestrator", "hooks"}`, Then werden Overlays `orchestrator: {mode: strict}` und `hooks: {x: {}}` weiterhin abgelehnt (IC-3 Regel 4).
20. **AC-20 (Optimizer-Hashbindung, Review M7):** Mit vorhandenem Overlay enthält `proposal.json` `local_overlay_sha256` = SHA-256 der Rohbytes; wird das Overlay danach geändert, Then Exit 1 mit `meta-optimizer.stale-proposal` und nichts wird geschrieben.
21. **AC-21 (`overlay-shadowed`):** Given Overlay `variables: {X: local}` und ein Kandidat für `variables.X`, Then fehlt der Kandidat in `proposal.candidates`, steht in `dropped` mit Grund `overlay-shadowed`, und seine ID wird beim Apply als `(id, "overlay-shadowed")` abgelehnt.
22. **AC-22 (Optimizer `--no-local-config`):** Mit `--no-local-config` ist `local_overlay_sha256` `null` und es gibt keine `overlay-shadowed`-Drops.
23. **AC-23 (Watcher, Review m12):** Ein erfolgreicher PostToolUse-Write auf `<root>/.meta-config/project.yaml.local` startet den Sync-Stub (`tests/test_hook_sync_on_config_change.py`, neuer Fall neben `test_successful_config_write_runs_sync_py:138-158`); ein Write auf `<root>/other.yaml` startet ihn nicht.
24. **AC-24 (Permissions-Warnung, Review m17):** Auf POSIX erzeugt ein Overlay mit Modus `0644` genau eine `group/world-readable`-Warnung, mit `0600` keine (Windows: Test skipped).

## Offene Fragen + Risiken

| # | Frage | Default bis zur Entscheidung |
|---|---|---|
| OQ-1 | Allowlist (Schema-Annotation) vs. Denylist? | **Entschieden (Nutzer): Allowlist** (fail-closed); Erweiterung ist ein bewusster Schema-Edit. |
| OQ-2 | `null` löscht Keys? | **Entschieden (Nutzer): Ja** (IC-1), außer bei geschützten Keys (IC-3 Regel 6). |
| OQ-3 | Soll das Overlay auch in Hooks wirken? | **Entschieden (Nutzer): Nein** in diesem Slice; Runtime-Reader-Keys sind gesperrt (IC-3 Regel 2/6). Ein Hook-Overlay wäre ein eigener Slice (deployed hooks, Versionsbump). |
| OQ-4 | Soll `project.yaml.local` in Backups? | **Entschieden (Nutzer): Nein**; `scripts/lib/backup.py:355` sichert weiter nur `project.yaml` und `secrets.local.yaml` (das Overlay ist per Definition lokal wegwerfbar). |
| OQ-5 | Darf das Overlay `roles` ändern? | **Nicht in diesem Slice**; eigener Schema-Edit nach Review. |
| OQ-6 | `rules-preset` überlagerbar? | **Nein in diesem Slice**: kein Schema-Property; eine Aufnahme ist erst ein Schema-Edit, dann eine Annotation (Review M3). |
| OQ-7 | Provider-Identitäts-Keys (`ai-provider`, `ai-providers`, `default-provider`) überlagerbar? | **Nein in diesem Slice**: sie kippen die Hook-Gate-Kette; eine spätere Annotation braucht Threat-Model + P0-Warnung (Review M6). |

| # | Risiko | Gegenmaßnahme |
|---|---|---|
| R-1 | **Versteckte Präzedenz kippt Provider-Gates**: würde `ai-providers` überlagert, änderte sich der Hook-Satz (`AGENT_META_PROVIDER`, `orchestrator.provider-overrides`). | Provider-Identitäts-Keys sind in diesem Slice nicht annotiert (IC-3); eine spätere Annotation braucht Threat-Model + P0-Warnung. `--no-local-config` für CI. |
| R-2 | **Write-back-Leak**: `fill_defaults:2054` und `deactivation.py:205` schreiben das geladene Dict zurück. | IC-6: Basis-Loader in Schreibpfaden + AC-12-Pin. |
| R-3 | **Hook vs. Sync divergieren**: Hook liest Basis, Sync liest Overlay. | IC-3 Regel 2 (Pfad) **und** Regel 6 (Effekt-Gleichheit) sperren alle `runtime-config-readers.yaml`- und Credential-Keys; INV-1. |
| R-4 | Secrets landen im Overlay und via `variables` in generierten Dateien. | S-2/NFR-2, Secret-Gate `scripts/lib/io.py:665-669`, Log-Redaktion AC-14, Permissions-Warnung AC-24. |
| R-5 | Admin-UI zeigt abweichende Werte (sie liest roh). | Dokumentiert als Nicht-Ziel 6; Admin-UI bleibt Basis-Editor. |
| R-6 | Schema-Annotation wird übersehen → Key still nicht überlagerbar. | `_local_overlay_allowed_paths()` wird per Test gegen die erwartete initiale Liste gepinnt; die Sperrliste wird per AC-19 gepinnt. |
| R-7 | **Optimizer bezieht sich auf eine veraltete lokale Sicht**: Proposal basiert auf effektiver Config, Hash band nur die Basis. | IC-7: `local_overlay_sha256` bindet beide Dateien; geshadowte Kandidaten werden gedroppt. |

## Revision-Log

| Rev | Datum | Änderung |
|---|---|---|
| 1 | 2026-12-09 | Erste Fassung; Review-Runde 1: CHANGES_REQUESTED (7 major / 9 minor / 1 info). |
| 2 | 2026-12-09 | Review-Runde 1 eingearbeitet: AC-1/AC-7-Widerspruch aufgelöst und AC-2/AC-4/AC-5/AC-8/AC-10/AC-12/AC-16 präzisiert; Runtime-Reader-Gate um Effekt-Gleichheit nach Merge erweitert (Regel 6, AC-17); `rules-preset` und Provider-Identitäts-Keys aus der Initial-Allowlist entfernt; IC-1 über `_resolve_config_path`/`_parse_config_file`/`_finalize_config` exakt an `load_config` angeglichen (inkl. Release-Checklist und `.json`→`.yaml`); `agent-meta.config.yaml.local` in die Gitignore-Einträge; Basis-/Effektiv-Leser-Inventar plus Optimizer-Hashbindung und `overlay-shadowed` (IC-7); Watcher-Muster plus Hook-Versionsbump (IC-8); Requirement-IDs gegen Issue #832 aufgelöst; Vertrags-Unterbestimmungen (Schema-Fehlerpfad, JSON-Warnung, Logformat) festgelegt; IC-2-Formulierung geschärft; `_EXPLICITLY_BLOCKED`-Pin (AC-19); Permissions-Warnung (AC-24). |
| 3 | 2026-12-09 | Review-Runde 2 eingearbeitet: AC-11/IC-4-Duplikat (mehrfaches `load_effective_config` pro Lauf) über Dedupe identischer Notizen in `SyncLog.note` aufgelöst, Test benannt; `_parse_config_file`-Contract um den PyYAML-Fehlerpfad ergänzt (config.py:604-608); IC-3 Regel 6 um Typ-Gleichheit der geschützten Top-Level-Blöcke erweitert (AC-17). |

## Trace-Anker

spec-id: SPEC-local-config-overlay-2026-12-09
