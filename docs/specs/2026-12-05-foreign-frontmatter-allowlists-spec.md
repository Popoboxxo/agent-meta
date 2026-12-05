# Fremd-Frontmatter-Allowlists für Claude/OpenCode (#1429) — Spec

> Status: APPROVED (2026-12-05; Rev. 1.4 reviewed and approved 2026-12-05)

> **Revision:** 1.4 (2026-12-05) — Review-Runde 2 eingearbeitet (B1–B4): kanonischer
> Kommentarblock (eine Kennzeile + ein bis zwei `# Source:`-Zeilen), zwei Quellen für Gemini,
> **drei** Implementierungsdateien, Follow-up #1464. Kein Code, kein Render-Effekt.
> **Betroffener Bereich:** Provider-Registry `config/ai-providers.yaml` (nur Daten) und zwei
> Testdateien (`tests/test_foreign_frontmatter_key_check.py`,
> `tests/test_gemini_frontmatter_strip.py`).
> **Umfang:** **3 Implementierungsdateien**. Kein Code in `scripts/`, kein Schema, kein Render,
> kein Rebaseline. Spec- und Plan-Dokumente (`docs/specs/…`, `docs/plans/…`) zählen **nicht**
> als Implementierungsdateien.
> **Belege:** Repo-Messung am HEAD `a2cd5ed1`; Doku-Evidenz aus den vier Quellen in
> `## Sources` (retrieved 2026-12-05). Jede Datei:Zeilen-Angabe vor dem ersten Commit neu
> verifizieren (V0).
> **Nicht in diesem Dokument:** Implementierung, Testcode, Plan (`docs/plans/…`),
> Issue-Änderungen, Commits, Freigabe.

## Änderungslog

| Rev. | Datum | Änderung | Grund |
|---|---|---|---|
| 1.0 | 2026-12-05 | Erstfassung: Claude 11, Opencode 12, 12 ACs, 3 offene Fragen, 4 ADRs. | Messung am HEAD `a2cd5ed1` + Issue #1429. |
| 1.1 | 2026-12-05 | F1–F4: `allowed-fields` = 16; Opencode-Liste = diese 16er-Menge; Anker `:566`/`:567`; AC-3 nur neue Blöcke. F5–F9 eingearbeitet. | Spec-Review Runde 1 (4 Major). |
| 1.2 | 2026-12-05 | Approval: Status APPROVED; Q1–Q3 mit Defaults angenommen; no content change. | Approval-Gate. |
| 1.3 | 2026-12-05 | Offizielle Doku-Evidenz: `## Sources` (4 URLs) + Key-Status-Tabelle. **Claude 11 → 24** (19 dokumentierte + 5 Metadaten), **OpenCode 12 → 23** (11 dokumentiert + 10 Legacy + 2 Metadaten), **Gemini 10 → 14** (Union Gemini CLI ∪ Antigravity; `display_name`/`mcp_servers` entfernt). Neue IC-Gemini; ACs 12 → 14; Abschnitt „Separate findings" (a–c). Kein Render-/Hash-Effekt. | Faktenkorrektur gegen die offizielle Provider-Doku (retrieved 2026-12-05). |
| 1.4 | 2026-12-05 | **B1:** kanonischer Kommentarblock explizit (genau eine Zeile `# #1429 check-only allow-list; never used for emission.`, unmittelbar gefolgt von ein bis zwei `# Source:`-Zeilen); AC-3 prüft den Block für alle drei Provider. **B2:** Gemini hat zwei Quellen (S3, S4) → zwei aufeinanderfolgende `# Source:`-Zeilen, jede mit genau einer URL; kein Multi-URL-Single-Liner. **B3:** Umfang = **3** Dateien (`+ tests/test_gemini_frontmatter_strip.py`), AC-13 entsprechend; AC-Zahl unverändert 14. **B4:** Follow-up **#1464** in „Separate findings" (a)/(b). | Spec-Review Runde 2 (B1–B4). |

## Problem

### Ausgangslage — die Prüfung existiert, ist aber für zwei Provider abgeschaltet

`--validate` führt den Check `foreign-frontmatter-key` über
`scripts/lib/consistency/foreign_frontmatter_keys.py` aus (Aufruf:
`scripts/lib/cli_commands.py:1934-1937`). Der Check ist datengetrieben:

- `resolve_validate_allowed_keys()` (`:55-68`) liefert die Projekt-Override-Liste
  (`provider-options.<P>.validate-allowed-keys`), sonst die Registry-Liste
  (`agent-transform.validate-allowed-keys`), sonst `None`.
- `check_foreign_frontmatter_keys()` (`:150-179`) überspringt einen Provider, dessen Allowlist
  `None` ist (`:174-176`).

Gemessen am HEAD (`a2cd5ed1`, in-process aufgelöst):

| Provider | `resolve_validate_allowed_keys(...)` | Wirkung |
|---|---|---|
| `Claude` | `None` | Check **strukturell abgeschaltet** |
| `Opencode` | `None` | Check **strukturell abgeschaltet** |
| `Gemini` | 10 Keys (`kind`, `name`, `description`, `display_name`, `tools`, `mcp_servers`, `model`, `temperature`, `max_turns`, `timeout_mins`) | aktiv, aber **teilweise auf undocumented Keys gestützt** |

`python3 scripts/sync.py --validate` → Exit 0, **0** `foreign-frontmatter-key`-Findings (die 3
Findings sind `hooks.unknown-tool-name`, unabhängig).

### Warum das ein Defekt ist

Claude und OpenCode sind die beiden Provider mit den **meisten** gerenderten Agenten in diesem
Repo; für sie ist die einzige Prüfung, die „der Loader akzeptiert diesen Key" belegt, durch
Abwesenheit eines Datenfeldes deaktiviert. Ein künftiger Renderer-Key, den der Claude- oder
OpenCode-Loader still ignoriert, bliebe unbemerkt — genau der Fehler, den #1418 für Gemini
geschlossen hat.

Zusätzlich enthält die bestehende Gemini-Liste zwei Keys, die in der offiziellen
Konfigurationsschema-Doku **nicht** vorkommen (`display_name`, `mcp_servers` in Snake-Case);
der dokumentierte Name ist `mcpServers`. Die Liste erlaubte damit Keys, deren Existenz nicht
belegt ist, und verdeckte gleichzeitig die Antigravity-Felder — siehe F3 in `## Sources`.

### Die gerenderten Key-Mengen (Repo-Messung, unverändert)

| Provider | Keys im Render (Union über alle Rollen) |
|---|---|
| `Claude` | `name`, `version`, `based-on`, `description`, `hint`, `prompt_mode`, `tools`, `generated-from`, `model`, `memory`, `permissionMode` |
| `Opencode` (v2) | `name`, `version`, `description`, `prompt_mode`, `generated-from`, `mode`, `permissions` |
| `Gemini` | `name`, `description`, `tools`, `model` + `<!-- agent-meta-provenance: … -->`-Kommentar |

Alle drei Render-Mengen sind Teilmengen der neuen Allowlists (siehe IC-1/IC-2/IC-Gemini) —
deshalb bleibt der Output byte-identisch.

### Die bestehende OpenCode-Absicherung deckt den Fall nicht ab

`agent-transform.allowed-fields` (`config/ai-providers.yaml:534-566`, **16 Einträge**) ist eine
andere Prüfung: `resolve_artifact_contract()` (`scripts/lib/artifact_validate.py:111-138`) wertet
sie **nur auf der v2-Surface** aus (`artifact_v2_surface`, `:100-108`). Die Registry deklariert
`surface-version: "v1"` als Default (`ai-providers.yaml:403`); erst
`.meta-config/project.yaml:171` schaltet für dieses Repo `Opencode: surface-version: v2`.
`consistency-check.py` prüft sie folglich auf der v1-Surface gar nicht. `allowed-fields` ist
damit kein Ersatz für die `--validate`-Absicherung.

### Die strukturelle Ausnahme ist testseitig festgeschrieben

`tests/test_foreign_frontmatter_key_check.py:78-81`
(`test_ac1418_5_provider_without_key_has_no_finding`) legt Claude und Opencode mit einem
fremden Key an und erwartet **keine** Findings; `:47-52`
(`test_only_gemini_declares_validate_allowed_keys`) pinnt `declared == ["Gemini"]`. Beide Pins
werden durch diesen Fix rot und müssen im selben Change umgeschrieben werden (IC-4/AC-12).

## Ziel

1. Claude, OpenCode und Gemini erhalten je eine explizite, dokumentierte
   `agent-transform.validate-allowed-keys`-Liste in `config/ai-providers.yaml`, die den
   **dokumentierten Provider-Vertrag** aufzählt (nicht nur die heute gerenderten Keys) plus die
   agent-meta-eigenen Metadaten-Keys, die der Provider nachweislich ignoriert.
2. **Byte-identischer Default-Output:** die Allowlists ändern keinen Render, keinen Hash und
   keine Fixture. Es gibt keinen Rebaseline-Schritt.
3. Die Prüf-Semantik bleibt unverändert: `resolve_validate_allowed_keys`, `_keep_findings`,
   `_file_findings` und `check_foreign_frontmatter_keys` werden nicht angefasst; OpenCodes
   `allowed-fields` und `reject-fields` bleiben unverändert (Issue-AC4).
4. Jede Allowlist trägt ihre Quelle (URL + Abrufdatum) und unterscheidet im Kommentar
   **provider-dokumentiert**, **legacy/deprecated** und **agent-meta-Metadaten**.

## Nicht-Ziele

- **Kein Schema-Change:** `config/project-config.schema.json` bleibt unberührt. Der
  Projekt-Override `provider-options.<P>.validate-allowed-keys` ist dort nur für Gemini
  definiert (`:1021-1033`, `additionalProperties: false`); ihn für Claude/OpenCode zu öffnen
  ist ein eigener Change (R5).
- **Keine Render-/Hash-Änderung:** `.claude/agents/**`, `.opencode/agents/**`,
  `.gemini/agents/**`, `.meta-config/generated-file-hashes.json`,
  `tests/fixtures/ac01-baseline/hashes.json`, `_FIXTURE_TREES` und `_GOLDEN_CORPUS_SHA256`
  bleiben byte-gleich.
- **Kein Renderer-Umbau** (Metadaten → Provenance-Kommentar, V1→V2-Migration): siehe
  „Separate findings (not fixed here)".
- **OpenCode `allowed-fields`/`reject-fields`/`surface-version`:** unverändert (Issue-AC4).
- **Kein neuer Finding-Typ, keine neue Severity, kein neuer Config-Key im Projekt-Config.**

## Sources

Alle Quellen abgerufen am **2026-12-05** (Doku-Stand, nicht Runtime-Verifikation).

| # | Provider | URL | Abschnitt | Doku-Stand |
|---|---|---|---|---|
| S1 | Claude Code | https://docs.claude.com/en/docs/claude-code/sub-agents | „Frontmatter reference" (Sub-agents) | abgerufen 2026-12-05 |
| S2 | OpenCode | https://opencode.ai/docs/agents/ | „Agents" → Frontmatter (V2) | abgerufen 2026-12-05 |
| S3 | Gemini CLI | https://geminicli.com/docs/core/subagents/ | „Configuration schema" (Subagents) | last updated 2026-06-08, abgerufen 2026-12-05 |
| S4 | Antigravity | https://antigravity.google/docs/subagents/ | „Frontmatter configuration" (Subagents) | abgerufen 2026-12-05 |

Schlüsselsatz S1: **unbekannte Felder werden ignoriert, ohne Fehler** — deshalb sind die
agent-meta-Metadaten im Claude-Render harmlos (Finding (a)).

Schlüsselsatz S2: **„V1 frontmatter fields are deprecated"** und **„Do not use legacy top-level
fields such as `temperature`, `top_p`, `prompt`, `permission`, `tools`, `disable`, or
`maxSteps`"** — die Legacy-Keys werden noch gelesen, sind aber Migrationsschuld (Finding (b)).

### Key-Status je Provider

| Status | Claude (S1) | OpenCode (S2) | Gemini (S3 ∪ S4) |
|---|---|---|---|
| **provider-dokumentiert** | 19 | 11 | 14 (9 + 10 − 5 Overlap) |
| **legacy/deprecated (noch gelesen)** | — | 10 | — |
| **agent-meta-Metadaten (Provider ignoriert)** | 5 | 2 | — |
| **entfernt (undokumentiert)** | — | — | 2 (`display_name`, `mcp_servers`) |
| **Summe Allowlist** | **24** | **23** | **14** |

**Claude — 19 dokumentierte Felder (S1):** `name`, `description`, `tools`, `disallowedTools`,
`model`, `permissionMode`, `maxTurns`, `autoCompactWindow`, `skills`, `mcpServers`, `hooks`,
`memory`, `background`, `omitClaudeMd`, `effort`, `isolation`, `color`, `initialPrompt`,
`experimental`.
**Claude — 5 agent-meta-Metadaten:** `version`, `based-on`, `hint`, `prompt_mode`,
`generated-from`.

**OpenCode — 11 dokumentierte Felder (S2, V2):** `name`, `description`, `mode`, `model`,
`system`, `permissions`, `steps`, `hidden`, `color`, `disabled`, `request`.
**OpenCode — 10 Legacy-Felder (S2, deprecated, noch gelesen):** `permission`, `tools`,
`temperature`, `top_p`, `prompt`, `disable`, `maxSteps`, `subagent`, `prompt_mode`,
`max_tokens`.
**OpenCode — 2 agent-meta-Metadaten:** `version`, `generated-from`.

**Gemini — 9 dokumentierte Felder (S3, Gemini CLI):** `name`, `description`, `kind`, `tools`,
`mcpServers`, `model`, `temperature`, `max_turns`, `timeout_mins`.
**Gemini — 10 dokumentierte Felder (S4, Antigravity):** `name`, `description`, `tools`,
`mainAgent`, `subagent`, `model`, `commandExecutionPolicy`, `mcpServers`, `skills`, `plugins`.
**Gemini — Union (14):** `name`, `description`, `kind`, `tools`, `mcpServers`, `model`,
`temperature`, `max_turns`, `timeout_mins`, `mainAgent`, `subagent`, `commandExecutionPolicy`,
`skills`, `plugins`.
**Entfernt (F3):** `display_name` und `mcp_servers` — in keiner der beiden Quellen dokumentiert;
`mcp_servers` ist die falsche Schreibweise von `mcpServers`.

## Interface Contracts (Datei:Symbol, Signatur, Fehlerpfade)

Es entsteht **kein neuer Code-Contract**. Drei Datenkontrakte werden ergänzt, zwei Testkontrakte
werden angepasst.

**Kanonisches Kommentar-Template (B1)** — wörtlich in IC-1, IC-2 und IC-Gemini, damit AC-3
maschinell prüfbar ist. Der Block besteht aus **genau einer** Kennzeile, unmittelbar gefolgt von
**ein bis zwei** `# Source:`-Zeilen:

```
      # #1429 check-only allow-list; never used for emission.
      # Source: <EINE URL>, retrieved <YYYY-MM-DD>.
```

**Variante B — zwei Quellen (nur Gemini):** dieselbe Kennzeile, danach **zwei**
aufeinanderfolgende `# Source:`-Zeilen mit je genau einer URL:

```
      # #1429 check-only allow-list; never used for emission.
      # Source: https://geminicli.com/docs/core/subagents/, retrieved 2026-12-05.
      # Source: https://antigravity.google/docs/subagents/, retrieved 2026-12-05.
```

Verbindliche Regeln (AC-3):

- Die Kennzeile lautet zeichengleich
  `# #1429 check-only allow-list; never used for emission.` und steht **einmal** pro Block.
- Jede `# Source:`-Zeile beginnt mit genau einem `# Source: ` und enthält **genau eine** URL
  (`https?://\S+`), ein Komma, `retrieved ` und ein ISO-Datum, und endet mit einem Punkt.
- **Kein Multi-URL-Liner** (B2): zwei Quellen stehen in **zwei aufeinanderfolgenden**
  `# Source:`-Zeilen, nicht in einer Zeile mit „and".
- Der Block steht unmittelbar vor `validate-allowed-keys:` (keine Leerzeile, keine
  Gruppen-Überschrift dazwischen); die Gruppen-Kommentare folgen **nach** dem Key.

### IC-1 — `config/ai-providers.yaml` → `Claude.agent-transform.validate-allowed-keys`

Neuer Schlüssel im bestehenden `agent-transform`-Block von `Claude` (der Block endet heute mit
`reject-fields: []` auf `:149`). **24 Keys**, in drei Kommentargruppen (die Gruppen sind
Kommentar, nicht YAML-Struktur — die Liste bleibt flach):

```yaml
    agent-transform:
      # ... bestehende Keys (model/tools/tool-name-map/...) unverändert ...
      reject-fields: []
      # #1429 check-only allow-list; never used for emission.
      # Source: https://docs.claude.com/en/docs/claude-code/sub-agents, retrieved 2026-12-05.
      validate-allowed-keys:
      # provider-documented (S1, 19)
      - name
      - description
      - tools
      - disallowedTools
      - model
      - permissionMode
      - maxTurns
      - autoCompactWindow
      - skills
      - mcpServers
      - hooks
      - memory
      - background
      - omitClaudeMd
      - effort
      - isolation
      - color
      - initialPrompt
      - experimental
      # agent-meta metadata (S1: unknown fields are ignored without error)
      - version
      - based-on
      - hint
      - prompt_mode
      - generated-from
```

- **24 Keys** = 19 dokumentierte (S1) **+** 5 agent-meta-Metadaten.
- `memory`/`permissionMode` sind doppelt begründet: dokumentiert **und** heute gerendert
  (`.claude/agents/validator.md:17-18`, `frontend-component-engineer.md:20`).
- Die Metadaten-Keys sind bewusst erlaubt, weil S1 sagt, unbekannte Felder würden ignoriert;
  sie aus der Liste zu nehmen würde `--validate` sofort rot machen (der Render trägt sie).
- **Fehlerpfad:** fehlt der Key, ist der Check für Claude wieder aus (fail-open wie heute).

### IC-2 — `config/ai-providers.yaml` → `Opencode.agent-transform.validate-allowed-keys`

Neuer Schlüssel im `Opencode`-`agent-transform`-Block. **Einfügeanker:** nach dem letzten
Listen-Eintrag `- system` (`:566`), also **vor** `reject-fields: []` (`:567`). Ein Einfügen nach
`:545` würde die 16-elementige `allowed-fields`-Liste zerschneiden (`prompt_mode`/`subagent`/
`hidden`/`color` `:558-561`, `system` `:566`).

```yaml
      allowed-fields:
      # ... 16 bestehende Einträge :535-566 unverändert, zuletzt `- system` ...
      # #1429 check-only allow-list; never used for emission.
      # Source: https://opencode.ai/docs/agents/, retrieved 2026-12-05.
      validate-allowed-keys:
      # provider-documented (S2, V2, 11)
      - name
      - description
      - mode
      - model
      - system
      - permissions
      - steps
      - hidden
      - color
      - disabled
      - request
      # legacy V1 fields (S2: deprecated, still read; do not emit — Finding (b))
      - permission
      - tools
      - temperature
      - top_p
      - prompt
      - disable
      - maxSteps
      - subagent
      - prompt_mode
      - max_tokens
      # agent-meta metadata
      - version
      - generated-from
      reject-fields: []
```

- **23 Keys** = 11 dokumentiert (S2/V2) **+** 10 Legacy (S2, deprecated) **+** 2 Metadaten.
- `validate-allowed-keys` ist ein **Superset** von `allowed-fields` (16): jedes der 16 ist in
  den 23 enthalten (`permission`, `tools`, `temperature`, `prompt_mode`, `subagent`,
  `max_tokens`, `version`, `generated-from`, …). AC-10 pinnt diese Teilmengen-Beziehung.
- Die Legacy-Keys sind erlaubt, weil der V1-Render sie heute emittiert (`prompt_mode`) und
  Konsumenten mit V1-Surface sie weiter erzeugen; ein Verbot wäre ein Render-Bruch. Die
  Migration ist Finding (b), nicht dieser Change.
- `allowed-fields` und `reject-fields` selbst bleiben **byte-gleich** (Issue-AC4).
- **Fehlerpfad:** wie IC-1 (fail-open bei Abwesenheit).

### IC-Gemini — `config/ai-providers.yaml` → `Gemini.agent-transform.validate-allowed-keys`

Bestehender Schlüssel, **korrigiert** auf die Union beider Gemini-Surfaces (Gemini CLI +
Antigravity). Der bestehende Kommentar wird durch den kanonischen Block ersetzt; der Key behält
seine Position. **Zwei Quellen (B2):** zwei aufeinanderfolgende `# Source:`-Zeilen, je genau
eine URL — kein Multi-URL-Liner.

```yaml
      # #1429 check-only allow-list; never used for emission.
      # Source: https://geminicli.com/docs/core/subagents/, retrieved 2026-12-05.
      # Source: https://antigravity.google/docs/subagents/, retrieved 2026-12-05.
      validate-allowed-keys:
      # provider-documented (S3 Gemini CLI ∪ S4 Antigravity, 14)
      - name
      - description
      - kind
      - tools
      - mcpServers
      - model
      - temperature
      - max_turns
      - timeout_mins
      - mainAgent
      - subagent
      - commandExecutionPolicy
      - skills
      - plugins
```

- **14 Keys**; entfernt werden `display_name` (undokumentiert) und `mcp_servers` (Snake-Case,
  korrekt ist `mcpServers`).
- Der aktuelle Gemini-Render trägt nur `name`, `description`, `tools`, `model` —
  alle vier sind enthalten, also **kein Render-Effekt**. `--validate` bleibt auf 0.
- **Fehlerpfad:** ein Konsument, dessen Gemini-Render `display_name` oder `mcp_servers`
  emittiert, würde nach dieser Korrektur ein Finding sehen — das ist gewollt (der Key ist
  undokumentiert) und in R7 dokumentiert.

### IC-3 — Unveränderte Scan-/Resolve-Semantik (bindend)

```python
def resolve_validate_allowed_keys(entry: dict, project_options: dict) -> frozenset[str] | None
def foreign_frontmatter_keys(text: str, allowed: Iterable[str]) -> list[str]
def _file_findings(provider: str, entry: dict, allowed: frozenset[str],
                   project_root: Path) -> list[Finding]
def check_foreign_frontmatter_keys(project_root: Path, config: dict,
                                   agent_meta_root: Path,
                                   config_label: str = "project.yaml") -> list[Finding]
```

- Signaturen, Auflösungsreihenfolge (`project` → `registry` → `None`), Skip bei `None`
  (`:174-176`), Finding-Text (`:124-127`) und Severity (`ERROR`) bleiben **identisch**.
- Der Check wird **nicht** auf `reject-fields`/`allowed-fields` ausgeweitet.
- `scripts/lib/consistency/foreign_frontmatter_keys.py` bleibt byte-gleich (AC-11).

### IC-4 — Testkontrakte (zwei Dateien)

`tests/test_foreign_frontmatter_key_check.py`:

- `test_only_gemini_declares_validate_allowed_keys` (`:47-52`) wird zu
  `test_declared_validate_allowed_keys_match_provider_contract`:
  `declared == ["Claude", "Gemini", "Opencode"]` **und** je Provider
  `set(resolve_validate_allowed_keys(entry, {})) ⊇ rendered_keys(provider)`.
- `test_ac1418_5_provider_without_key_has_no_finding` (`:78-81`) wird auf einen Provider
  umgestellt, der **weiterhin** keine Liste deklariert (z. B. `Continue`): dieselbe
  Fremd-Key-Fixture, weiterhin 0 Findings.

`tests/test_gemini_frontmatter_strip.py`:

- `ALLOWED_KEYS` (`:46-50`) bleibt die 14er-Menge und muss **positionsgenau** zur
  Registry-Reihenfolge passen (`test_validate_allowed_keys_declared:75-79`); nach der
  `display_name`/`mcp_servers`-Korrektur ist die Reihenfolge aus IC-Gemini maßgeblich.
- Neu: AC-3-Assertion für den **zweizeiligen** `# Source:`-Block (S3, S4) des Gemini-Blocks.

- **Fehlerpfad:** die Tests schlagen fehl, wenn ein Provider ohne Liste gescannt wird, wenn ein
  gerenderter Key nicht in der Liste steht, oder wenn der Kommentarblock nicht dem kanonischen
  Template entspricht.

## Datenfluss

```
config/ai-providers.yaml                              ## Sources: S1..S4 (retrieved 2026-12-05)
  Claude.agent-transform.validate-allowed-keys   [24]  ─┐ 19 documented + 5 metadata
  Opencode.agent-transform.validate-allowed-keys [23]  ─┤ 11 documented + 10 legacy + 2 meta
  Gemini.agent-transform.validate-allowed-keys   [14]  ─┤ 9 Gemini CLI ∪ 10 Antigravity
                                                        │
provider-options.<P>.validate-allowed-keys (Projekt-Override, heute nur Gemini im Schema)
                                                        │
  → resolve_validate_allowed_keys(entry, project_options)  [unverändert]
      project-Liste ? → sonst registry-Liste ? → sonst None (Skip)
  → check_foreign_frontmatter_keys(project_root, config, agent_meta_root)
      → _keep_findings  (frontmatter-keep-fields ⊆ allowed?)
      → _file_findings  → parse_frontmatter_text(render).keys − allowed
  → Finding(ERROR, "foreign-frontmatter-key")  → sync.py --validate (Exit ≠ 0)

Render-Pfad (unberührt):
  agents/1-generic/<role>.md → provider_transform → .claude/agents/*.md, .opencode/agents/*.md,
  .gemini/agents/*.md → Hashes/Fixtures  [byte-identisch; kein Key wird entfernt]
```

## Acceptance Criteria (nummeriert, testbar)

Alle ACs laufen auf dem PR-Branch gegen den Basis-Commit. `pytest -q <datei>` ist das minimale
Gate.

- **AC-1** Given `config/ai-providers.yaml`, When ein Test
  `load_providers_config(REPO_ROOT)["Claude"]["agent-transform"]["validate-allowed-keys"]`
  liest, Then sind es **24** Strings und die Menge ist exakt
  `{name, description, tools, disallowedTools, model, permissionMode, maxTurns,
  autoCompactWindow, skills, mcpServers, hooks, memory, background, omitClaudeMd, effort,
  isolation, color, initialPrompt, experimental, version, based-on, hint, prompt_mode,
  generated-from}`.
- **AC-2** Given dieselbe Registry, When derselbe Test den `Opencode`-Block liest, Then sind es
  **23** Strings mit der Menge
  `{name, description, mode, model, system, permissions, steps, hidden, color, disabled,
  request, permission, tools, temperature, top_p, prompt, disable, maxSteps, subagent,
  prompt_mode, max_tokens, version, generated-from}`.
- **AC-3** *(Kanonischer Quell-Block, B1/B2)* Given **alle drei** geänderten Blöcke (`Claude`,
  `Opencode`, `Gemini`), When ein Test den Rohtext von `config/ai-providers.yaml` liest, Then
  gilt für jeden Block:
  (a) die Zeile unmittelbar vor dem ersten `# Source:` lautet zeichengleich
  `# #1429 check-only allow-list; never used for emission.` und kommt genau einmal vor;
  (b) darauf folgen **ein bis zwei** `# Source:`-Zeilen, jede matcht
  `^# Source: https?://\S+, retrieved \d{4}-\d{2}-\d{2}\.$` (genau **eine** URL pro Zeile,
  kein „and", kein Multi-URL-Liner);
  (c) die letzte `# Source:`-Zeile steht unmittelbar vor `validate-allowed-keys:`;
  (d) die URLs sind die aus `## Sources`: Claude = S1 (eine Zeile), Opencode = S2 (eine Zeile),
  Gemini = S3 **und** S4 (zwei Zeilen).
- **AC-4** *(Gemini-Korrektur)* Given denselben Test, When er den `Gemini`-Block liest, Then
  sind es **14** Strings, `display_name` und `mcp_servers` fehlen, `mcpServers` ist enthalten.
- **AC-5** Given der Branch, When `python3 scripts/sync.py --validate` läuft, Then Exit 0 mit
  **0** `foreign-frontmatter-key`-Findings; die 3 `hooks.unknown-tool-name`-Findings bleiben
  unverändert.
- **AC-6** *(synthetischer Fremd-Key)* Given ein Fixture-Projekt mit
  `.claude/agents/dev.md`, `.opencode/agents/dev.md` und `.gemini/agents/dev.md`, die zusätzlich
  `future_key: 1` im Frontmatter tragen, When `check_foreign_frontmatter_keys(...)` für
  `["Claude", "Opencode", "Gemini"]` läuft, Then liefert es **je einen** `ERROR`
  `foreign-frontmatter-key` mit `'future_key'` und dem jeweiligen Provider-Namen.
- **AC-7** Given die echten Renders, When
  `check_foreign_frontmatter_keys(REPO_ROOT, {"ai-providers": ["Claude", "Opencode", "Gemini"]},
  REPO_ROOT)` läuft, Then ist das Ergebnis `[]`.
- **AC-8** *(byte-identischer Output)* Given der Branch, When `python3 scripts/sync.py --check`
  läuft, Then Exit 0 und die Summary-Zeile (`action(s) | unchanged | skipped | warning(s)`) ist
  **zeichengleich** zur in V0 notierten Baseline; `git diff --name-only` enthält weder
  `generated-file-hashes.json` noch `ac01-baseline/hashes.json` noch eine Datei unter
  `.claude/`/`.opencode/`/`.gemini/`; `_FIXTURE_TREES` und `_GOLDEN_CORPUS_SHA256` sind
  unverändert.
- **AC-9** *(Provenance bleibt intakt)* Given ein Gemini-Render mit
  `<!-- agent-meta-provenance: … -->`-Kommentar und ein Claude-Render mit `based-on:` im
  Frontmatter, When `--validate` läuft, Then kein `foreign-frontmatter-key`-Finding für
  `based-on`/`generated-from`/`hint`/`prompt_mode` (Claude) und
  `tests/test_gemini_frontmatter_strip.py` bleibt grün.
- **AC-10** *(OpenCode-Semantik unverändert, Issue-AC4)* Given die Registry, When ein Test
  `agent-transform.allowed-fields`, `agent-transform.reject-fields`, `surface-version` und
  `frontmatter_strip_fields` gegen den Basis-Commit vergleicht, Then sind sie byte-gleich;
  `resolve_artifact_contract(entry).allowed_fields` ist für `surface-version: v1` `None` und für
  `v2` die **unveränderte 16-Element-Menge**; die neue 23er-`validate-allowed-keys`-Liste ist
  ein **Superset** dieser 16.
- **AC-11** *(kein Code-Diff)* Given der Branch, When ein Test die Datei
  `scripts/lib/consistency/foreign_frontmatter_keys.py` liest, Then entspricht sie dem
  Basis-Commit — die Signaturen aus IC-3 sind unverändert.
- **AC-12** Given der Branch, When
  `python -m pytest -q tests/test_foreign_frontmatter_key_check.py
  tests/test_gemini_frontmatter_strip.py tests/test_gemini_keep_lists.py` läuft, Then grün; die
  beiden umgeschriebenen Pins (`:47-52`, `:78-81`) sind in ihrer neuen Form enthalten.

  > *Zeilen-Anker-Hinweis:* die Angaben `:47-52` und `:78-81` sind **Pre-Fix**-Anker aus der
  > Planungszeit. Nach dem Umbau liegen die entsprechenden Tests bei `:99`
  > (`test_allow_lists_document_their_source`) und `:144`
  > (`test_ac1418_5_provider_without_key_has_no_finding`).
- **AC-13** *(kein Schema-/Doku-Drift, B3)* Given der Branch, When `git diff --name-only` gegen
  den Basis-Commit geprüft wird, Then enthält die Änderung **ohne** die Dokumente
  (`docs/specs/…`, `docs/plans/…`) genau **drei** Implementierungsdateien:
  `config/ai-providers.yaml`, `tests/test_foreign_frontmatter_key_check.py`,
  `tests/test_gemini_frontmatter_strip.py` — insbesondere **nicht**
  `config/project-config.schema.json`, **nicht** `schemas/provider-entry.schema.json` und
  **nicht** `tests/test_orchestrator_topology_docs.py`.
- **AC-14** *(Sources-Nachweis)* Given diese Spec, When ein Test/Reviewer den Abschnitt
  `## Sources` prüft, Then enthält er die vier URLs (S1–S4), je ein Abrufdatum `2026-12-05`
  (S3 zusätzlich `last updated 2026-06-08`), den jeweiligen Abschnitts-Anker und die
  Key-Status-Tabelle mit den Summen 24/23/14; die in AC-1/AC-2/AC-4 gepinnten Mengen stimmen
  mit der Tabelle überein.

## Dateiliste

1. `config/ai-providers.yaml` — `validate-allowed-keys` für `Claude` (neu, 24) und `Opencode`
   (neu, 23), `Gemini` korrigiert (10 → 14); je kanonischer Kommentarblock (eine Kennzeile +
   ein bzw. zwei `# Source:`-Zeilen); keine anderen Keys geändert.
2. `tests/test_foreign_frontmatter_key_check.py` — zwei Pins umgeschrieben (IC-4) plus
   AC-1/AC-2/AC-3/AC-4/AC-6-Assertions.
3. `tests/test_gemini_frontmatter_strip.py` — `ALLOWED_KEYS` (`:46-50`) enthält die 14
   Gemini-Keys und `test_validate_allowed_keys_declared` (`:75-79`) vergleicht sie
   **positionsgenau** (`list(allowed) == list(ALLOWED_KEYS)`) mit der Registry; nach der
   Korrektur von `display_name`/`mcp_servers` muss diese Erwartung weiterhin exakt zur
   Registry-Reihenfolge passen. Zusätzlich bekommt die Datei die AC-3-Assertion für den
   **zweizeiligen** Gemini-`# Source:`-Block (B1/B2) — ohne sie wäre die neue Kommentarform nur
   im Schwestertest gepinnt, obwohl dieser Test der Gemini-Frontmatter-Vertrag ist.

**Klassifikation:** **Bounded** — drei Dateien, keine Schnittstelle, kein Schema, kein Render.
Kein Review-Loop zwingend, ein Reviewer-Lauf ist unschädlich.

## Separate findings (not fixed here)

- **(a) agent-meta-Metadaten im Render (Claude/OpenCode).** `.claude/agents/*.md` tragen
  `version`/`based-on`/`hint`/`prompt_mode`/`generated-from`, `.opencode/agents/*.md` tragen
  `version`/`generated-from`. Laut S1 ignoriert Claude unbekannte Felder ohne Fehler — benign.
  Sauberer wäre, sie wie bei Gemini in den `<!-- agent-meta-provenance: … -->`-Kommentar zu
  verschieben; das ist ein Render-Rebaseline und **nicht** Teil von #1429. Bis dahin stehen sie
  in der Allowlist (IC-1/IC-2), damit `--validate` korrekt 0 meldet. Nachverfolgt in **#1464**
  (Metadaten-Umzug + Rebaseline).
- **(b) OpenCode-Renders nutzen die Legacy-V1-Form.** `prompt_mode` (deprecated), `permission`
  statt `permissions`, `tools` statt `permissions`, `subagent` statt `mode: subagent`,
  `disable` statt `disabled`, `maxSteps` statt `steps`. S2 nennt diese Felder ausdrücklich
  deprecated. Die Migration läuft als **#1464** (Render-Änderung + Rebaseline); hier werden die
  Legacy-Keys nur *erlaubt*, damit die Prüfung nicht sofort rot wird. Der Gemini-Render ist
  nicht betroffen.
- **(c) Gemini-Allowlist enthielt undokumentierte Keys.** `display_name` und `mcp_servers`
  (Snake-Case) standen in der Liste, sind aber in S3/S4 nicht dokumentiert; korrekt ist
  `mcpServers`. In dieser Revision entfernt. **Kein Render-Effekt** im Repo (der Gemini-Render
  trägt nur `name`, `description`, `tools`, `model`); das Risiko für Konsumenten-Renders steht
  in R7.

## V0 — Preflight (vor dem ersten Commit)

1. `git rev-parse HEAD` gegen `a2cd5ed1` prüfen; Abweichung als Drift in den PR-Body.
2. `python3 scripts/sync.py --validate` → Exit 0, `grep -c "foreign-frontmatter-key"` = 0.
3. `python3 scripts/sync.py --check` ausführen und die **Summary-Zeile wörtlich notieren**
   (Baseline für AC-8).
4. Render-Key-Union je Provider neu messen (`.claude/agents/*.md`, `.opencode/agents/*.md`,
   `.gemini/agents/*.md`) und je Provider prüfen: `rendered ⊆ allowlist` (AC-7). Zusätzlich
   `set(allowed-fields)` lesen und die Teilmengen-Beziehung zu AC-2 prüfen.
5. `python3 -c "…load_providers_config…resolve_validate_allowed_keys…"` → bestätigt
   `Claude=None`, `Opencode=None`, `Gemini=10 Keys` (Pre-Change).
6. Die vier URLs (S1–S4) erneut abrufen und die Key-Listen gegen `## Sources` abgleichen;
   Abweichung = Doku-Drift, im PR-Body nennen und die betroffene Liste anpassen.
7. Bestätigen, dass `validate-allowed-keys` unter `agentTransform` bereits in
   `schemas/provider-entry.schema.json:171-178` deklariert ist (`additionalProperties: false`) —
   kein Schema-Change nötig.
8. Prüfen, ob irgendein Render `display_name` oder `mcp_servers` emittiert
   (`grep -rl "display_name:\|mcp_servers:" .gemini/agents`); ein Treffer würde AC-5/AC-8
   brechen und muss vor dem Commit geklärt werden.

## Risiken

- **R1 — Künftige Keys werden blockiert (gewollt).** Ein neuer Renderer-Key lässt `--validate`
  rot werden, bis er in der Liste steht. Der Fix-Hinweis im Finding (`:126-127`) nennt den Weg.
- **R2 — Doku-Drift der Allowlist.** Die Listen sind eine Momentaufnahme von S1–S4; ändert ein
  Provider seinen Vertrag, ist die Liste zu aktualisieren. Mitigation: `## Sources` mit URL +
  Abrufdatum, AC-3/AC-14, V0-Schritt 6.
- **R3 — v1/v2-Surface-Differenz (Opencode).** Eine Liste, die nur die v2-Surface deckt, würde
  v1-Konsumenten falsch-positiv melden. Mitigation: die 10 Legacy-Keys in IC-2; AC-10 pinnt die
  Superset-Beziehung zu `allowed-fields`.
- **R4 — Kein Verhaltensunterschied im Default-Output.** Die Änderung ist rein additiv in den
  Check-Daten; AC-8 prüft Byte-Gleichheit. Restrisiko: ein Tippfehler in einem Key-Namen macht
  den Check still unwirksam — AC-1/AC-2/AC-4 prüfen Set-Gleichheit.
- **R5 — Kein Projekt-Override für Claude/OpenCode.** `project-config.schema.json` kennt
  `validate-allowed-keys` nur unter Gemini (`:1021-1033`, `additionalProperties: false`). Ein
  Konsument, dessen Claude-Render einen zusätzlichen Key erzeugt, kann die Liste derzeit nur
  über einen Framework-Change erweitern. Bewusst außerhalb von #1429 (Folge-Issue-Kandidat).
- **R6 — Testpin-Umstellung.** Die beiden Pins (`:47-52`, `:78-81`) sind die einzige
  Testabsicherung der bisherigen Ausnahme; sie werden im selben Change ersetzt (AC-12). Die
  Anker sind **Pre-Fix**; nach dem Umbau liegen die Tests bei `:99` und `:144` (siehe
  AC-12-Hinweis).
- **R7 — Gemini-Korrektur kann Konsumenten treffen.** Ein Konsument, dessen Gemini-Render
  `display_name` oder `mcp_servers` emittiert, sieht nach dieser Revision ein Finding. Im Repo
  tritt das nicht auf (V0-Schritt 8); für Konsumenten ist es die gewollte Konsequenz eines
  undokumentierten Keys — Fix im Renderer, nicht durch Rücknahme der Liste.
- **R8 — Doku ≠ Runtime.** Die Listen folgen der Doku, nicht einer Live-Verifikation. Wo Doku
  und Runtime auseinanderfallen, ist die Doku die Autorität für „akzeptierter Key"; das ist die
  bewusste Grenze dieses Changes (ADR-1).

## Offene Fragen (je genau ein Default)

- **Q1 — Claude-Set: nur gerenderte Keys oder der dokumentierte Vertrag?**
  *Default:* der **dokumentierte Vertrag** (19 aus S1) plus die 5 Metadaten — nicht nur die 11
  heute gerenderten Keys. Trade-off: die Liste ist größer und muss bei Doku-Änderungen gepflegt
  werden; dafür blockiert sie keine legitimen künftigen Render-Keys (z. B. `maxTurns`) und
  erlaubt die heute gerenderten Keys.
- **Q2 — Soll OpenCode `validate-allowed-keys` `allowed-fields` wiederverwenden?**
  *Default:* nein, **separater Schlüssel** (23 Keys, Superset der 16 `allowed-fields`).
  `allowed-fields` ist der v2-Silent-Drop-Guard des Artefakt-Contracts
  (`artifact_validate.py:111-138`); eine Kopplung würde dessen Semantik ändern (Issue-AC4).
  Trade-off: zwei Listen mit überlappendem Inhalt — dafür bleiben beide Mechanismen unabhängig
  prüfbar (AC-10).
- **Q3 — Abrufdatum je Key oder je Provider-Block?**
  *Default:* je Provider-Block (eine `# Source:`-Zeile mit URL + Datum). Alle Keys eines
  Providers stammen aus derselben Doku; 23 bzw. 24 Einzelzeilen wären Rauschen. Trade-off: bei
  späterer Nachverifikation einzelner Keys ist die Zuordnung gröber — dafür bleibt der Block
  lesbar und AC-3/AC-14 sind einfach prüfbar.

## ADRs (Entscheidungen dieses Specs)

| ADR | Kontext | Entscheidung | Konsequenzen |
|---|---|---|---|
| **ADR-1** | #1429 | Die Allowlist ist der **dokumentierte Provider-Vertrag** (plus Metadaten), nicht die Render-Union; Doku ist die Autorität, nicht Runtime | Zukunftsrobust; Pflegeaufwand bei Doku-Änderungen (R2, R8) |
| **ADR-2** | #1429 | Opencode erhält einen **separaten** `validate-allowed-keys`-Schlüssel (23, Superset der 16 `allowed-fields`) | Issue-AC4 gewahrt, v1+v2 abgedeckt, zwei Listen zu pflegen (Q2, AC-10) |
| **ADR-3** | #1429 | Gemini-Liste wird auf die **Union beider Surfaces** korrigiert (14); `display_name`/`mcp_servers` entfernt | Doku-konform; R7 als dokumentierte Konsumenten-Grenze |
| **ADR-4** | #1429 | Keine Schema-Erweiterung; Projekt-Override bleibt Gemini-only | Kleiner Diff; R5 als dokumentierte Grenze |
| **ADR-5** | #1429 | Byte-identischer Output ist das Abnahmekriterium, nicht ein Rebaseline | AC-8; keine Hash-/Fixture-Änderung, kein Rebaseline-Schritt |

## Trace-Anker

`spec-id: SPEC-foreign-frontmatter-allowlists-2026-12-05`

Der Plan trägt als Trace-Verweis einen reinen Pfad:
`**Spec:** docs/specs/2026-12-05-foreign-frontmatter-allowlists-spec.md` (der Validator prüft
`(project_root / ref).exists()`, `spec_plan.py:409-431`); die `spec-id` steht zusätzlich als
Text/Trace-Anker im Plan. Kein `**Spec:** SPEC-…`-Kurzform-Eintrag.
