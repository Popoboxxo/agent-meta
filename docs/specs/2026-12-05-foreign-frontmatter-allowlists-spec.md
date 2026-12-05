# Fremd-Frontmatter-Allowlists für Claude/OpenCode (#1429) — Spec

> Status: Entwurf

> **Revision:** 1.1 (2026-12-05) — Review-Runde 1 eingearbeitet (F1–F4, F5–F9); korrigierte
> Key-Mengen (Opencode = 16, aus `allowed-fields`), Einfügeanker, AC-3-Scope.
> **Betroffener Bereich:** Provider-Registry `config/ai-providers.yaml` (nur Daten) und ein
> Testpin in `tests/test_foreign_frontmatter_key_check.py`.
> **Umfang:** **2 Dateien**. Kein Code in `scripts/`, kein Schema, kein Render, kein Rebaseline.
> **Belege:** Am HEAD `a2cd5ed1` read-only gemessen; jede Datei:Zeilen-Angabe ist vor dem ersten
> Commit neu zu verifizieren (V0).
> **Nicht in diesem Dokument:** Implementierung, Testcode, Plan (`docs/plans/…`),
> Issue-Änderungen, Commits, Freigabe.

## Änderungslog

| Rev. | Datum | Änderung | Grund |
|---|---|---|---|
| 1.0 | 2026-12-05 | Erstfassung: Allowlists für Claude (11 Keys) und Opencode (12 Keys), 12 ACs, 3 offene Fragen mit Default, 4 ADRs. | Messung am HEAD `a2cd5ed1` + Issue #1429. |
| 1.1 | 2026-12-05 | **F1:** `allowed-fields` ist 16 Elemente (`:534-566`); die Opencode-`validate-allowed-keys`-Liste ist **exakt diese 16er-Menge** (kein Union, kein weggelassenes `subagent`/`hidden`/`color`/`system`). **F2:** AC-9 erwartet die unveränderte 16er-Menge. **F3:** Einfügeanker nach `:566` (`- system`), vor `reject-fields: []` (`:567`). **F4:** AC-3 gilt nur für die zwei neuen Blöcke; Gemini bleibt unverändert. **F5–F9:** V0 erhebt die `--check`-Summary, AC-12 sagt „ohne diese Spec-Datei", kanonisches `# Source:`-Template, Schema-Blessing ersetzt den Fallback-Schritt, Gemini-Zeilen auf `:374` korrigiert. AC-Zahl bleibt 12. | Spec-Review Runde 1 (CHANGES_REQUESTED, 4 Major + 5 Minor/Info). |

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
| `Gemini` | 10 Keys (`kind`, `name`, `description`, `display_name`, `tools`, `mcp_servers`, `model`, `temperature`, `max_turns`, `timeout_mins`) | aktiv |

`python3 scripts/sync.py --validate` → Exit 0, **0** `foreign-frontmatter-key`-Findings (die 3
Findings sind `hooks.unknown-tool-name`, unabhängig).

### Warum das ein Defekt ist

Claude und OpenCode sind die beiden Provider mit den **meisten** gerenderten Agenten in diesem
Repo; für sie ist die einzige Prüfung, die „der Loader akzeptiert diesen Key" belegt, durch
Abwesenheit eines Datenfeldes deaktiviert. Ein künftiger Renderer-Key, den der Claude- oder
OpenCode-Loader still ignoriert, bliebe unbemerkt — genau der Fehler, den #1418 für Gemini
geschlossen hat.

Die gerenderten Key-Mengen sind gemessen (Frontmatter der Renders, Union über alle Rollen):

| Provider | Keys im Render |
|---|---|
| `Claude` | `name`, `version`, `based-on`, `description`, `hint`, `prompt_mode`, `tools`, `generated-from`, `model`, **`memory`**, **`permissionMode`** |
| `Opencode` (v2) | `name`, `version`, `description`, `prompt_mode`, `generated-from`, `mode`, `permissions` |
| `Gemini` | 4 Plattform-Keys + `<!-- agent-meta-provenance: … -->`-Kommentar (kein Frontmatter-Key) |

Die Opencode-Renders tragen heute 7 Keys; die 16er-Liste aus `allowed-fields` ist der bewusst
breitere **Superset der v1- und v2-Surface** (Registry-Kommentar `:532-533`, `:562-565`) und
damit die richtige Basis für eine check-only Allowlist, die beide Surfaces abdeckt.

Zwei Befunde, die die naheliegende 9-Key-Annahme widerlegen: `memory` steht in den meisten
Claude-Renders (z. B. `.claude/agents/frontend-component-engineer.md:20`,
`validator.md:17`), `permissionMode` in mindestens zwei
(`.claude/agents/validator.md:18`, `code-reviewer.md:18`). Beide entstehen über
`inject-memory`/`inject-permission-mode` (`config/ai-providers.yaml:140-141`,
`scripts/lib/provider_transform.py:746-760`).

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
werden durch diesen Fix rot und müssen im selben Change umgeschrieben werden (AC-11).

## Ziel

1. Claude und OpenCode erhalten je eine explizite, dokumentierte
   `agent-transform.validate-allowed-keys`-Liste in `config/ai-providers.yaml`, die **genau die
   Keys aufzählt, die der Renderer für diesen Provider erzeugt**. Damit prüft `--validate`
   beide Provider und die strukturelle Ausnahme ist geschlossen.
2. **Byte-identischer Default-Output:** die Allowlists ändern keinen Render, keinen Hash und
   keine Fixture. Es gibt keinen Rebaseline-Schritt.
3. Die Prüf-Semantik bleibt unverändert: `resolve_validate_allowed_keys`, `_keep_findings`,
   `_file_findings` und `check_foreign_frontmatter_keys` werden nicht angefasst; OpenCodes
   `allowed-fields` und `reject-fields` bleiben unverändert (Issue-AC4).

## Nicht-Ziele

- **Kein Schema-Change:** `config/project-config.schema.json` bleibt unberührt. Der
  Projekt-Override `provider-options.<P>.validate-allowed-keys` ist dort nur für Gemini
  definiert (`:1021-1033`, `additionalProperties: false`); ihn für Claude/OpenCode zu öffnen
  ist ein eigener Change und nicht Teil von #1429 (R5).
- **Keine Render-/Hash-Änderung:** `.claude/agents/**`, `.opencode/agents/**`,
  `.meta-config/generated-file-hashes.json`, `tests/fixtures/ac01-baseline/hashes.json`,
  `_FIXTURE_TREES` und `_GOLDEN_CORPUS_SHA256` bleiben byte-gleich.
- **OpenCode `allowed-fields`/`reject-fields`/`surface-version`:** unverändert (Issue-AC4).
  Die neue Liste ist **separat**, auch wenn sie dieselben Keys enthält (Q2).
- **Gemini:** Liste und Verhalten unverändert.
- **`test_orchestrator_topology_docs.py::_AC26_ALLOWED_NEW_PROPERTY_PREFIXES`:** unberührt —
  die Änderung fügt keine *Schema*-Property hinzu, nur Registry-Daten.
- **Kein neuer Finding-Typ, keine neue Severity, kein neuer Config-Key im Projekt-Config.**

## Interface Contracts (Datei:Symbol, Signatur, Fehlerpfade)

Es entsteht **kein neuer Code-Contract**. Zwei Datenkontrakte werden ergänzt, ein Testkontrakt
wird umgeschrieben.

### IC-1 — `config/ai-providers.yaml` → `Claude.agent-transform.validate-allowed-keys`

Neuer Schlüssel im bestehenden `agent-transform`-Block von `Claude` (der Block endet heute mit
`reject-fields: []` auf `:149`). Vorschlag, exakt (Set-Gleichheit, Reihenfolge irrelevant):

```yaml
    agent-transform:
      # ... bestehende Keys (model/tools/tool-name-map/...) unverändert ...
      reject-fields: []
      # #1429 check-only allow-list; never used for emission.
      # Source: https://docs.claude.com/en/docs/claude-code/sub-agents, retrieved 2026-12-05.
      validate-allowed-keys:
      - name
      - version
      - based-on
      - description
      - hint
      - prompt_mode
      - tools
      - generated-from
      - model
      - memory
      - permissionMode
```

- **11 Keys**, begründet als Vereinigung der tatsächlich gerenderten Claude-Frontmatter-Keys
  (Abschnitt Problem). `memory` und `permissionMode` sind enthalten, weil sie heute gerendert
  werden — nicht, weil der Loader sie *optional* akzeptiert.
- Die Liste ist **check-only**; sie beeinflusst die Emission nicht.

**Kanonisches Kommentar-Template (F7)** — wörtlich in IC-1 und IC-2, damit AC-3 maschinell
prüfbar ist:

```
      # #1429 check-only allow-list; never used for emission.
      # Source: <URL>, retrieved <YYYY-MM-DD>.
```

Die `# Source:`-Zeile beginnt mit genau einem `# Source: `, enthält **eine** `http`-URL, ein
Komma, `retrieved ` und ein ISO-Datum, und endet mit einem Punkt. Sie steht unmittelbar
(innerhalb der zwei Zeilen) vor `validate-allowed-keys:`.
- **Fehlerpfad:** fehlt der Key, ist der Check für Claude wieder aus (fail-open wie heute);
  ein unbekannter Key in der Liste ist kein Fehler (nur ein unnötig erlaubter Key, den AC-1
  per Set-Gleichheit ausschließt).

### IC-2 — `config/ai-providers.yaml` → `Opencode.agent-transform.validate-allowed-keys`

Neuer Schlüssel im `Opencode`-`agent-transform`-Block. **Einfügeanker:** nach dem letzten
Listen-Eintrag `- system` (`:566`), also **vor** `reject-fields: []` (`:567`). Der Anker liegt
damit hinter der vollständigen 16-elementigen `allowed-fields`-Liste; ein Einfügen nach `:545`
würde die Liste zerschneiden (`prompt_mode`/`subagent`/`hidden`/`color` `:558-561` und `system`
`:566` würden unter den neuen Schlüssel rutschen).

```yaml
      allowed-fields:
      # ... 16 bestehende Einträge :535-566 unverändert, zuletzt `- system` ...
      # #1429 check-only allow-list; never used for emission.
      # Source: https://opencode.ai/docs/agents/, retrieved 2026-12-05.
      validate-allowed-keys:
      - name
      - description
      - mode
      - model
      - steps
      - permission
      - permissions
      - temperature
      - max_tokens
      - version
      - generated-from
      - prompt_mode
      - subagent
      - hidden
      - color
      - system
      reject-fields: []
```

- **16 Keys**, **exakt** die Menge von `allowed-fields` (`:534-566`): `name`, `description`,
  `mode`, `model`, `steps`, `permission`, `permissions`, `temperature`, `max_tokens`, `version`,
  `generated-from`, `prompt_mode`, `subagent`, `hidden`, `color`, `system`.
  Die Opencode-Renders tragen heute 7 dieser Keys; `system` ist laut Registry-Kommentar
  (`:562-565`) ein legitimer v1-Key, `subagent`/`hidden`/`color` sind harness-seitig
  durchgereichte Keys. Eine Teilmenge würde v1-Konsumenten falsch-positiv melden (R3).
- `allowed-fields` und `reject-fields` selbst bleiben **byte-gleich** (Issue-AC4).
- **Fehlerpfad:** wie IC-1 (fail-open bei Abwesenheit).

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

- Signaturen, Reihenfolge der Auflösung (`project` → `registry` → `None`), Skip bei `None`
  (`:174-176`), Finding-Text (`:124-127`) und Severity (`ERROR`) bleiben **identisch**.
- Der Check wird **nicht** auf `reject-fields`/`allowed-fields` ausgeweitet.
- **Bewusste Invariante:** durch IC-1/IC-2 ändert sich nur die *Datenlage*, nicht der
  Algorithmus — `scripts/lib/consistency/foreign_frontmatter_keys.py` bleibt byte-gleich
  (AC-10).

### IC-4 — `tests/test_foreign_frontmatter_key_check.py` (Testkontrakt)

- `test_only_gemini_declares_validate_allowed_keys` (`:47-52`) wird zu
  `test_declared_validate_allowed_keys_match_rendered_frontmatter`:
  `declared == ["Claude", "Gemini", "Opencode"]` **und** je Provider
  `set(resolve_validate_allowed_keys(entry, {})) ⊇ keys_rendered_for(provider)`
  (Teilmenge genügt hier; die exakte Gleichheit prüft AC-1/AC-2).
- `test_ac1418_5_provider_without_key_has_no_finding` (`:78-81`) wird auf einen Provider
  umgestellt, der **weiterhin** keine Liste deklariert (z. B. `Continue`): dieselbe
  Fremd-Key-Fixture, weiterhin 0 Findings. Die Aussage „Provider ohne Key wird nicht gescannt"
  bleibt damit als Kontrakt erhalten, nur mit einem anderen Provider als Beispiel.
- **Fehlerpfad:** der Test schlägt fehl, wenn ein Provider ohne Liste gescannt wird (kein
  stilles Grün) und wenn ein gerenderter Key nicht in der Liste steht.

## Datenfluss

```
config/ai-providers.yaml
  Claude.agent-transform.validate-allowed-keys   [11 Keys]   ─┐
  Opencode.agent-transform.validate-allowed-keys [16 Keys]   ─┤
  Gemini.agent-transform.validate-allowed-keys   [10 Keys]   ─┤ (unverändert)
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
  agents/1-generic/<role>.md → provider_transform → .claude/agents/*.md, .opencode/agents/*.md
  → Hashes/Fixtures  [byte-identisch, weil nur die Check-Daten sich ändern]
```

## Acceptance Criteria (nummeriert, testbar)

Alle ACs laufen auf dem PR-Branch gegen den Basis-Commit. `pytest -q <datei>` ist das minimale
Gate.

- **AC-1** Given `config/ai-providers.yaml`, When ein Test
  `load_providers_config(REPO_ROOT)["Claude"]["agent-transform"]["validate-allowed-keys"]`
  liest, Then ist es eine Liste von 11 Strings und die Menge ist exakt
  `{name, version, based-on, description, hint, prompt_mode, tools, generated-from, model,
  memory, permissionMode}`.
- **AC-2** Given dieselbe Registry, When derselbe Test den `Opencode`-Block liest, Then sind es
  exakt 16 Strings und die Menge ist **identisch** zu
  `set(entry["agent-transform"]["allowed-fields"])` — namentlich
  `{name, description, mode, model, steps, permission, permissions, temperature, max_tokens,
  version, generated-from, prompt_mode, subagent, hidden, color, system}`.
- **AC-3** *(Dokumentation mit Quelle — nur neue Blöcke, F4)* Given **ausschließlich** die zwei
  **neuen** Blöcke `Claude` und `Opencode`, When ein Test den Rohtext von
  `config/ai-providers.yaml` liest und die zwei Zeilen unmittelbar vor `validate-allowed-keys:`
  prüft, Then matcht dort das kanonische Template aus IC-1 (eine Zeile
  `# Source: <http-URL>, retrieved <YYYY-MM-DD>.`) — genau einmal pro Block, nicht pro Key.
  Der **bestehende** Gemini-Block (Kommentar `:370-373`, Key `:374`) ist ausgenommen und wird
  **nicht** umgeschrieben (kein neuer Kommentar, keine URL dort); AC-4/AC-8 sichern sein
  Verhalten.
- **AC-4** Given der Branch, When `python3 scripts/sync.py --validate` läuft, Then Exit 0 mit
  **0** `foreign-frontmatter-key`-Findings; die 3 `hooks.unknown-tool-name`-Findings bleiben
  unverändert.
- **AC-5** *(synthetischer Fremd-Key, beide Provider)* Given ein Fixture-Projekt mit
  `.claude/agents/dev.md` bzw. `.opencode/agents/dev.md`, das zusätzlich `future_key: 1` im
  Frontmatter trägt, When `check_foreign_frontmatter_keys(...)` für `["Claude", "Opencode"]`
  läuft, Then liefert es **je einen** `ERROR` `foreign-frontmatter-key` mit `'future_key'` und
  dem jeweiligen Provider-Namen im Text.
- **AC-6** Given die echten Renders, When
  `check_foreign_frontmatter_keys(REPO_ROOT, {"ai-providers": ["Claude", "Opencode", "Gemini"]},
  REPO_ROOT)` läuft, Then ist das Ergebnis `[]`.
- **AC-7** *(byte-identischer Output)* Given der Branch, When `python3 scripts/sync.py --check`
  läuft, Then Exit 0 und die Summary-Zeile (`action(s) | unchanged | skipped | warning(s)`) ist
  **zeichengleich** zur in V0 notierten Baseline (harte Zahlen nur aus V0, nicht aus dieser
  Spec);
  `git diff --name-only` enthält weder `generated-file-hashes.json` noch
  `ac01-baseline/hashes.json` noch eine Datei unter `.claude/`/`.opencode/`; `_FIXTURE_TREES`
  und `_GOLDEN_CORPUS_SHA256` sind unverändert.
- **AC-8** *(Provenance bleibt intakt)* Given ein Gemini-Render mit
  `<!-- agent-meta-provenance: … -->`-Kommentar und ein Claude-Render mit `based-on:` im
  Frontmatter, When `--validate` läuft, Then kein `foreign-frontmatter-key`-Finding für
  `based-on`/`generated-from`/`hint`/`prompt_mode` (Claude) und
  `tests/test_gemini_frontmatter_strip.py` bleibt grün.
- **AC-9** *(OpenCode-Semantik unverändert, Issue-AC4)* Given die Registry, When ein Test
  `agent-transform.allowed-fields`, `agent-transform.reject-fields`, `surface-version` und
  `frontmatter_strip_fields` gegen den Basis-Commit vergleicht, Then sind sie byte-gleich;
  `resolve_artifact_contract(entry).allowed_fields` ist für `surface-version: v1` `None` und
  für `v2` die **unveränderte 16-Element-Menge** (dieselbe, die AC-2 pinnt) — die neue
  `validate-allowed-keys`-Liste ändert diesen Contract nicht.
- **AC-10** *(kein Code-Diff)* Given der Branch, When ein Test die Datei
  `scripts/lib/consistency/foreign_frontmatter_keys.py` liest, Then entspricht sie dem
  Basis-Commit (kein Diff) — die Signaturen aus IC-3 sind unverändert.
- **AC-11** Given der Branch, When
  `python -m pytest -q tests/test_foreign_frontmatter_key_check.py
  tests/test_gemini_frontmatter_strip.py tests/test_gemini_keep_lists.py` läuft, Then grün; die
  beiden umgeschriebenen Pins (`:47-52`, `:78-81`) sind in ihrer neuen Form enthalten.
- **AC-12** *(kein Schema-/Doku-Drift)* Given der Branch, When `git diff --name-only` gegen den
  Basis-Commit geprüft wird, Then enthält die Änderung **ohne diese Spec-Datei** genau zwei
  Dateien (`config/ai-providers.yaml`, `tests/test_foreign_frontmatter_key_check.py`) —
  insbesondere **nicht** `config/project-config.schema.json`, **nicht**
  `schemas/provider-entry.schema.json` und **nicht**
  `tests/test_orchestrator_topology_docs.py`.

## Dateiliste

1. `config/ai-providers.yaml` — zwei neue `validate-allowed-keys`-Blöcke mit
   `# Source:`-Kommentar (IC-1, IC-2); keine anderen Keys geändert.
2. `tests/test_foreign_frontmatter_key_check.py` — zwei Pins umgeschrieben (IC-4) plus
   AC-1/AC-2/AC-3/AC-5-Assertions.

**Klassifikation:** **Bounded** — zwei Dateien, keine Schnittstelle, kein Schema, kein Render.
Die Dateizahl liegt in der S-Klasse; die Spec existiert trotzdem, weil es ein Issue mit
struktureller Entscheidung (Allowlist-Inhalt, Testpin-Umstellung) ist. Kein Review-Loop
zwingend, ein Reviewer-Lauf ist unschädlich.

## V0 — Preflight (vor dem ersten Commit)

1. `git rev-parse HEAD` gegen `a2cd5ed1` prüfen; Abweichung als Drift in den PR-Body.
2. `python3 scripts/sync.py --validate` → Exit 0, `grep -c "foreign-frontmatter-key"` = 0.
3. `python3 scripts/sync.py --check` ausführen und die **Summary-Zeile wörtlich notieren**
   (`… action(s) | … unchanged | … skipped | … warning(s)`) — das ist die Baseline für AC-7.
4. Key-Union je Provider neu messen (die 11/16 Keys dieser Spec sind eine Momentaufnahme):
   Frontmatter aller `.claude/agents/*.md` und `.opencode/agents/*.md` einlesen, Keys vereinigen,
   mit AC-1/AC-2 vergleichen. Zusätzlich `set(allowed-fields)` aus der Registry lesen und gegen
   AC-2 prüfen. Abweichung = Drift, Liste im PR-Body korrigieren.
5. `python3 -c "…load_providers_config…resolve_validate_allowed_keys…"` → bestätigt
   `Claude=None`, `Opencode=None`, `Gemini=10 Keys`.
6. Die Doc-URLs (Claude/Opencode) gegen die offizielle Doku prüfen und das Abrufdatum
   festschreiben; bei abweichender URL den `# Source:`-Kommentar korrigieren.
7. Bestätigen, dass `validate-allowed-keys` unter `agentTransform` bereits im
   `schemas/provider-entry.schema.json:171-178` deklariert ist (`additionalProperties: false`) —
   dann ist **kein** Schema-Change und kein Fallback nötig (F8).

## Risiken

- **R1 — Künftige Keys werden blockiert (gewollt).** Ein neuer Renderer-Key für Claude/OpenCode
  lässt `--validate` rot werden, bis er in die Liste aufgenommen ist. Das ist der Zweck; der
  Fix-Hinweis im Finding (`:126-127`) nennt den Weg.
- **R2 — Doc-Drift der Allowlist.** Die Liste ist eine Momentaufnahme der Loader-Doku; ändert
  der Provider seine akzeptierten Keys, ist die Liste zu aktualisieren. Mitigation: `# Source:`
  mit URL + Abrufdatum (AC-3), V0-Schritt 5.
- **R3 — v1/v2-Surface-Differenz (Opencode).** Eine Liste, die nur die lokale v2-Surface deckt
  (7 Keys), würde v1-Konsumenten mit `permission`/`model`/`system` falsch-positiv melden.
  Mitigation: die **16er-Menge** aus IC-2 (identisch zu `allowed-fields`, dem dokumentierten
  Superset beider Surfaces); AC-9 pinnt die Unverändertheit von `allowed-fields`.
- **R4 — Kein Verhaltensunterschied im Default-Output.** Die Änderung ist rein additiv in den
  Check-Daten; AC-7 prüft Byte-Gleichheit von Renders und Hashes. Restrisiko: ein Tippfehler in
  einem Key-Namen macht den Check still unwirksam — AC-1/AC-2 prüfen Set-Gleichheit, nicht nur
  Enthaltensein.
- **R5 — Kein Projekt-Override für Claude/OpenCode.** `project-config.schema.json` kennt
  `validate-allowed-keys` nur unter Gemini (`:1021-1033`, `additionalProperties: false`). Ein
  Konsument, dessen Claude-Render einen zusätzlichen Key erzeugt, kann die Liste derzeit nur
  über einen Framework-Change erweitern, nicht pro Projekt. Bewusst außerhalb von #1429; als
  Folge-Issue-Kandidat notiert.
- **R6 — Testpin-Umstellung.** Die beiden Pins (`:47-52`, `:78-81`) sind die einzige
  Testabsicherung der bisherigen Ausnahme; sie werden im selben Change ersetzt, sodass kein
  Zwischenstand mit „Check an, Test grün" entsteht (AC-11).

## Offene Fragen (je genau ein Default)

- **Q1 — Claude-Key-Set: `memory`/`permissionMode` aufnehmen?**
  *Default:* ja — aber nur, weil sie **heute tatsächlich gerendert** werden
  (`validator.md:17-18`, `frontend-component-engineer.md:20`), verifiziert in V0. Nicht
  aufgenommen werden Keys, die der Transform theoretisch injizieren könnte, aber in keinem
  Render auftauchen. Trade-off: eine rein „potenzielle" Key-Aufnahme würde den Check für
  künftige Renders still aufweichen; das Weglassen tatsächlich gerenderter Keys würde
  `--validate` sofort rot machen.
- **Q2 — Soll OpenCode `validate-allowed-keys` `allowed-fields` wiederverwenden?**
  *Default:* nein, **separater Schlüssel mit identischem Inhalt** (beide exakt 16 Keys).
  `allowed-fields` ist der v2-Silent-Drop-Guard des Artefakt-Contracts
  (`artifact_validate.py:111-138`); eine Kopplung (ein Schlüssel für beide Zwecke) würde dessen
  Semantik ändern (Issue-AC4). Trade-off: zwei Listen mit gleichem Inhalt müssen synchron
  gehalten werden — dafür bleiben beide Mechanismen unabhängig prüfbar und AC-2/AC-9 pinnen die
  Gleichheit.
- **Q3 — Abrufdatum je Key oder je Provider-Block?**
  *Default:* je Provider-Block (eine `# Source:`-Zeile mit URL + Datum). Alle Keys eines
  Providers stammen aus derselben Loader-Doku; 27 Einzelzeilen wären Rauschen. Trade-off: bei
  späterer Nachverifikation einzelner Keys ist die Zuordnung gröber — dafür bleibt der Block
  lesbar und AC-3 ist einfach prüfbar.

## ADRs (Entscheidungen dieses Specs)

| ADR | Kontext | Entscheidung | Konsequenzen |
|---|---|---|---|
| **ADR-1** | #1429 | Claude: exakt die heute gerenderten 11 Keys (kein „potenziell injizierbar"); Opencode: exakt die 16 `allowed-fields`-Keys (Superset beider Surfaces) | Check ist sofort wirksam, kein Render-Effekt; neue Keys werden bewusst blockiert (R1) |
| **ADR-2** | #1429 | Opencode erhält einen **separaten** `validate-allowed-keys`-Schlüssel mit **identischem Inhalt** (16) statt `allowed-fields` zu reusen | Issue-AC4 gewahrt, v1+v2 abgedeckt, zwei Listen mit gleichem Inhalt zu pflegen (Q2, AC-2/AC-9) |
| **ADR-3** | #1429 | Keine Schema-Erweiterung; Projekt-Override bleibt Gemini-only | Kleiner Diff; R5 als dokumentierte Grenze |
| **ADR-4** | #1429 | Byte-identischer Output ist das Abnahmekriterium, nicht ein Rebaseline | AC-7; keine Hash-/Fixture-Änderung, kein Rebaseline-Schritt |

## Trace-Anker

`spec-id: SPEC-foreign-frontmatter-allowlists-2026-12-05`

Der Plan trägt als Trace-Verweis einen reinen Pfad:
`**Spec:** docs/specs/2026-12-05-foreign-frontmatter-allowlists-spec.md` (der Validator prüft
`(project_root / ref).exists()`, `spec_plan.py:409-431`); die `spec-id` steht zusätzlich als
Text/Trace-Anker im Plan. Kein `**Spec:** SPEC-…`-Kurzform-Eintrag.
