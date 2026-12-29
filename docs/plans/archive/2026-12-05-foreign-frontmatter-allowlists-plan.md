---
pipeline_stages:
  implement: 2   # Stage `implement` (plan-driven) -> Schritt 2 = Task 2 (Testpin-Umstellung, Agent: developer);
                 # Task 3 (Config-Blöcke) ist der serielle Nachfolger im selben PR.
status: umgesetzt (2026-12-05)
date: 2026-12-05
rev: "3 (Spec Rev. 1.4 + Review-Fix: 3 Dateien, 1–2 `# Source:`-Zeilen je Block, Folge-Issue #1464)"
spec-id: SPEC-foreign-frontmatter-allowlists-2026-12-05
klasse: "S (3 Dateien)"
base-commit: 3fa4b7e8
branch: fix/hygiene-1429-allowlists-2026-12-05
closes:
  - "#1429"
---

# Fremd-Frontmatter-Allowlists für Claude/OpenCode (#1429) — Implementation Plan

> Status: **umgesetzt** (2026-12-05). Spec `APPROVED` Rev. 1.4, Plan-Rev. 3 (Review-Fix).
> **Ein PR, drei Dateien**:
> `config/ai-providers.yaml` (drei `validate-allowed-keys`-Blöcke: Claude neu, Opencode neu,
> Gemini korrigiert; nur Daten), `tests/test_foreign_frontmatter_key_check.py` (zwei Pins
> umgeschrieben + neue Assertions) und `tests/test_gemini_frontmatter_strip.py` (Gemini-Pin
> `ALLOWED_KEYS` auf die 14er-Union). Kein Code in `scripts/`, kein Schema, kein Render, kein
> Hash, **kein Rebaseline**. Folge-Issue für die dokumentierte Grenze: **#1464**.
>
> **Quellenbindung:** die drei Key-Mengen (Claude 24, OpenCode 23, Gemini 14) sind der
> **dokumentierte Provider-Vertrag** laut Spec-Abschnitt `## Sources` (S1–S4, abgerufen
> 2026-12-05), nicht die Render-Union.

**Goal:** `--validate` prüft `foreign-frontmatter-key` auch für Claude und Opencode, weil beide
Provider je eine explizite, mit Quelle dokumentierte `agent-transform.validate-allowed-keys`-Liste
in der Registry deklarieren (Claude 24 Keys, Opencode 23 Keys); die bestehende Gemini-Liste wird
auf die dokumentierte Union beider Gemini-Surfaces korrigiert (10 → 14 Keys, `display_name` und
`mcp_servers` entfallen, `mcpServers` kommt hinzu). Die bisherige strukturelle Ausnahme
(„Provider ohne Liste wird nicht gescannt") bleibt als Kontrakt erhalten, wird aber an einem
Provider ohne Liste (`Continue`) gepinnt. Default-Output bleibt byte-identisch.

**Architecture:** Rein additiv in den **Check-Daten** (ADR-1/ADR-4). Die Prüf-Semantik
(`resolve_validate_allowed_keys`, `foreign_frontmatter_keys`, `_file_findings`,
`check_foreign_frontmatter_keys`) bleibt byte-gleich (IC-3, AC-11). Opencode erhält einen
**separaten** Schlüssel, der ein **Superset** der 16 `allowed-fields` ist (23 Keys), statt
`allowed-fields` zu reusen (ADR-2/Q2) — dessen Contract bleibt unberührt (AC-10). Keine
Schema-Erweiterung; der Projekt-Override bleibt Gemini-only (ADR-3/R5).

**Tech Stack:** Python 3.9 (Stdlib + PyYAML), pytest, YAML-Registry (`config/ai-providers.yaml`),
`scripts/sync.py` (`--check`, `--validate`), `scripts/consistency-check.py`.

**Spec:** docs/specs/2026-12-05-foreign-frontmatter-allowlists-spec.md

**Spec-ID (Trace-Anker):** `SPEC-foreign-frontmatter-allowlists-2026-12-05`

**Estimated effort:** `effort-estimator` (Textverweis, keine eigene Schätzung) — S-Klasse,
drei Dateien, ein Commit. Der Aufwand liegt in der Vorab-Messung (V0: Key-Union, Doc-URLs) und
im Testumbau, nicht in der Config-Änderung.

**Assumptions:**
1. Die 24 Claude-, 23 OpenCode- und 14 Gemini-Keys der Spec sind der dokumentierte
   Provider-Vertrag (Spec `## Sources`, S1–S4, abgerufen 2026-12-05); V0 prüft die
   Doku-Erreichbarkeit und die Render-Enthaltensein-Relation neu (kein Key wird entfernt).
2. `schemas/provider-entry.schema.json` deklariert `validate-allowed-keys` unter
   `agentTransform` bereits mit `additionalProperties: false` — sonst bräuchte die Änderung
   einen Schema-Schritt, der **nicht** Teil von #1429 ist (V0-Schritt 7, R5).
3. `Continue` (und jeder andere Provider außer Claude/Gemini/Opencode) deklariert **keine**
   Liste; `test_ac1418_5_provider_without_key_has_no_finding` bleibt damit semantisch
   erfüllbar (V0-Schritt 5, AC-13-Scope).
4. `_FOREIGN` (`version`, `prompt_mode`) ist für den neuen Claude-Block **kein** Fremd-Key
   (beide sind erlaubt) — der AC-6-Test braucht deshalb `future_key`, nicht `_FOREIGN`.
5. Kein Test außerhalb von `tests/test_foreign_frontmatter_key_check.py` pinnt
   `declared == ["Gemini"]`; V0 prüft das per Grep.

**Re-planning:** Nach V0 prüfen: (a) stimmen 24/23/14 Keys und die Doku-URLs noch? (b) ist die
`--check`-Summary wirklich unverändert? (c) liefert `--validate` weiterhin 3
`hooks.unknown-tool-name`? Weicht etwas ab ⇒ PR-Body dokumentiert den Drift, Liste an die
Doku/Messung anpassen — nicht die Spec.

## Global Constraints

- **Scope geschlossen:** genau drei Dateien (`config/ai-providers.yaml`,
  `tests/test_foreign_frontmatter_key_check.py`, `tests/test_gemini_frontmatter_strip.py`).
  **Nicht** ändern:
  `scripts/lib/consistency/foreign_frontmatter_keys.py` (AC-11),
  `config/project-config.schema.json`, `schemas/provider-entry.schema.json`,
  `tests/test_orchestrator_topology_docs.py` (AC-13), `agent-transform.allowed-fields`,
  `reject-fields`, `surface-version`, `frontmatter_strip_fields` (AC-10).
- **Nur Daten:** die drei Listen sind **check-only** und beeinflussen die Emission nicht.
  Kein `rebase`/`--write`, kein Hash-/Fixture-Update, kein Rebaseline-Schritt.
- **Quellenbindung:** jeder der drei Blöcke trägt den kanonischen Quellenblock; die Mengen
  stammen aus dem Spec-Abschnitt `## Sources` (S1 Claude, S2 OpenCode, S3+S4 Gemini,
  abgerufen 2026-12-05). Keine Key-Aufnahme ohne Doku-Beleg.
- **Byte-Identität:** `sync.py --check` muss die **in V0 wörtlich notierte** Summary-Zeile
  reproduzieren; kein Diff in `.claude/`, `.opencode/`, `.gemini/`,
  `generated-file-hashes.json`, `ac01-baseline/hashes.json`, `_FIXTURE_TREES`,
  `_GOLDEN_CORPUS_SHA256` (AC-8).
- **Kommentar-Template wörtlich (F7):** je Block die Kopfzeile
  `      # #1429 check-only allow-list; never used for emission.` unmittelbar vor
  `validate-allowed-keys:`, gefolgt von **einer oder zwei** `# Source:`-Zeilen (eine URL,
  Komma, `retrieved `, ISO-Datum, Punkt):
  Claude `      # Source: https://docs.claude.com/en/docs/claude-code/sub-agents, retrieved 2026-12-05.`,
  Opencode `      # Source: https://opencode.ai/docs/agents/, retrieved 2026-12-05.`,
  Gemini **zwei** Zeilen —
  `      # Source: https://geminicli.com/docs/core/subagents/, retrieved 2026-12-05.` und
  `      # Source: https://antigravity.google/docs/subagents/, retrieved 2026-12-05.`.
  Der **bestehende** Gemini-Kommentar (`:370-373`) wird durch diesen Block ersetzt (AC-3).
- **TDD-Reihenfolge:** Testpin-Umstellung + neue Assertions **zuerst rot**, dann Config-Blöcke,
  dann grün. Rot-Beleg im Task protokollieren.
- **Review:** ein `code-reviewer`-Lauf (Reihenfolge: `review-req` → Konventionen) und
  `validator`-DoD. Kein Loop-Zwang (Spec: Bounded), aber Findings blockieren den Merge.
- **Secret-Scan vor dem Commit:** `scripts/lib/secrets.py::scan_for_secrets` gegen den staged
  Diff; ein Finding blockiert.
- **Commit:** ein Commit, Conventional Commits, Englisch, Imperativ, ≤ 72 Zeichen, kein BOM:
  `fix(providers): align allow-lists with provider docs`.
- **Merge:** echter Merge-Commit (`gh pr merge --merge`), nur bei grüner CI; kein Squash/Rebase/
  Force. Push/Branch = `git`-Rolle. Kein `isolation: "worktree"`.

## File Structure

```
config/
  ai-providers.yaml                     Modify  Claude (24) + Opencode (23) neu, Gemini (14) korrigiert (T3)
tests/
  test_foreign_frontmatter_key_check.py Modify  Pins umschreiben + AC-1/2/3/4/6 (T2)
  test_gemini_frontmatter_strip.py      Modify  Gemini-Pin ALLOWED_KEYS = 14er-Union (T3)
```

Zeilenanker (V0-prüfpflichtig, am Arbeitsbaum gegengeprüft):

| Datei | Anker | Inhalt |
|---|---|---|
| `config/ai-providers.yaml` | `:149` | `Claude.agent-transform` endet mit `reject-fields: []` — Claude-Block wird **danach** eingefügt (vor `Gemini:` `:150`) |
| `config/ai-providers.yaml` | `:534-566` | `Opencode.agent-transform.allowed-fields`, 16 Einträge, letzter `- system` (`:566`) |
| `config/ai-providers.yaml` | `:567` | `Opencode.agent-transform.reject-fields: []` — Opencode-Block wird **davor** eingefügt |
| `config/ai-providers.yaml` | `:370-373`, `:374` | `Gemini`-Kommentar wird ersetzt, `validate-allowed-keys` (10 → **14 Keys**) behält seine Position |
| `tests/test_foreign_frontmatter_key_check.py` | `:1-10` | Modul-Docstring (behauptet heute, nur Gemini deklariere eine Liste) — mit umschreiben |
| `tests/test_foreign_frontmatter_key_check.py` | `:47-52` | `test_only_gemini_declares_validate_allowed_keys` |
| `tests/test_foreign_frontmatter_key_check.py` | `:78-81` | `test_ac1418_5_provider_without_key_has_no_finding` |
| `tests/test_foreign_frontmatter_key_check.py` | `:32-33` | `_FOREIGN` = `version` + `prompt_mode` (für Claude **erlaubt**) |
| `tests/test_gemini_frontmatter_strip.py` | `:45-50` | `ALLOWED_KEYS` = 14er-Union (S3∪S4); `test_validate_allowed_keys_declared` (`:75-79`) pinnt die Reihenfolge |

## Übersicht

| # | Step | Agent | Depends on | Acceptance criteria |
|---|---|---|---|---|
| 1 | V0: Baseline, Key-Sets/Doc-URLs, Schema-Blessing | developer | — | V0-Protokoll (7 Schritte) |
| 2 | Tests umschreiben + neue Assertions (rot) | developer | 1 | AC-1/.2/.3/.4/.6/.12 (rot vor T3) |
| 3 | Config-Blöcke Claude (24) + Opencode (23) + Gemini (14) + Gemini-Pin | developer | 2 | AC-1/.2/.3/.4/.5/.10/.11/.12 |
| 4 | Gates, Review, Secret-Scan, PR, Merge | tester | 3 | AC-5/.7/.8/.9/.12/.13/.14 |

---

### Task 1: V0 — Baseline, Key-Union, Doc-URLs, Schema-Blessing

**Files:** Read-only; Protokoll im PR-Body.
**Agent:** developer
**Depends on:** —

**Interfaces:** Produces: V0-Protokoll mit (a) `HEAD`-Vergleich, (b) wörtlicher
`--check`-Summary, (c) gemessener Key-Union je Provider, (d) Doc-URLs + Abrufdatum,
(e) Schema-Blessing. Consumes: `sync.py --check/--validate`, `load_providers_config`,
`resolve_validate_allowed_keys`, `grep`.

- [ ] Step 1: `git rev-parse HEAD` → gegen `3fa4b7e8` (Task-Basis) und `a2cd5ed1`
      (Spec-Basis) vergleichen; Abweichung als Drift notieren.
- [ ] Step 2: `python3 scripts/sync.py --validate` → Exit 0, `foreign-frontmatter-key` = 0,
      `hooks.unknown-tool-name` = 3. `python3 scripts/consistency-check.py --changed` → Exit 0.
- [ ] Step 3: `python3 scripts/sync.py --check` ausführen und die **vollständige Summary-Zeile**
      wörtlich kopieren (vier Zähler: `action(s)`, `unchanged`, `skipped`, `warning(s)`) —
      das ist die AC-8-Baseline.
- [ ] Step 4: Render-Keys je Provider messen (Enthaltensein, **nicht** Gleichheit): Frontmatter
      aller `.claude/agents/*.md`, `.opencode/agents/*.md` und `.gemini/agents/*.md` einlesen,
      Keys vereinigen (`parse_frontmatter_text`) und prüfen, dass **jeder** gerenderte Key in der
      dokumentierten Menge aus AC-1/AC-2/AC-4 enthalten ist (24/23/14, Spec `## Sources`).
      Zusätzlich `set(entry["agent-transform"]["allowed-fields"])` lesen und gegen die
      23er-Opencode-Menge auf Teilmengen-Beziehung prüfen (AC-10). Abweichung ⇒ im PR-Body
      dokumentieren; die Doku-Menge ist die Autorität, nicht die Render-Union.
- [ ] Step 5: `resolve_validate_allowed_keys(entry, {})` je Provider → bestätigt
      `Claude=None`, `Opencode=None`, `Gemini=10` (vor der Änderung); plus Grep, dass kein Test
      außerhalb von `tests/test_foreign_frontmatter_key_check.py` `["Gemini"]` als deklarierte
      Menge pinnt. Bestätigen, dass `Continue` keine Liste deklariert (AC-6-Zielprovider).
- [ ] Step 6: Die vier Doc-URLs prüfen und festschreiben (S1 `https://docs.claude.com/en/docs/claude-code/sub-agents`,
      S2 `https://opencode.ai/docs/agents/`, S3 `https://geminicli.com/docs/core/subagents/`,
      S4 `https://antigravity.google/docs/subagents/`). Bei abweichender Ziel-URL den
      Kommentar entsprechend anpassen; Abrufdatum = 2026-12-05.
- [ ] Step 7: `schemas/provider-entry.schema.json` lesen: `validate-allowed-keys` unter
      `agentTransform` deklariert, `additionalProperties: false` ⇒ **kein** Schema-Change nötig (F8).

**Akzeptanz:** V0-Protokoll enthält alle sieben Punkte; `--check`-Summary wörtlich; jeder
gerenderte Key ist in der jeweiligen Doku-Menge enthalten (24/23/14); keine Dateiänderung,
kein Commit.

---

### Task 2: Testpins umschreiben + neue Assertions (zuerst rot)

**Files:** Modify `tests/test_foreign_frontmatter_key_check.py`.
**Agent:** developer
**Depends on:** 1

**Interfaces:** Produces:
`test_declared_validate_allowed_keys_match_provider_contract` (ersetzt
`test_only_gemini_declares_validate_allowed_keys`: `declared == ["Claude", "Gemini", "Opencode"]`
und je Provider `set(resolve_validate_allowed_keys(entry, {})) ⊇ _rendered_keys(provider, tmp_path)`);
`test_ac1418_5_provider_without_key_has_no_finding` auf `Continue` umgestellt (weiterhin 0
Findings); neue Tests für AC-1 (Claude 24er-Set), AC-2 (Opencode 23er-Set), AC-4 (Gemini 14er-Set,
`display_name`/`mcp_servers` fehlen, `mcpServers` enthalten), AC-3 (kanonisches
`# Source:`-Template vor **allen drei** Blöcken, URL je Block aus `## Sources`), AC-6
(`future_key: 1` in `.claude/agents/dev.md`, `.opencode/agents/dev.md` **und**
`.gemini/agents/dev.md` ⇒ je ein ERROR). Consumes: `load_providers_config` (`lib.providers`),
`resolve_validate_allowed_keys`, `check_foreign_frontmatter_keys`, `parse_frontmatter_text`
(`lib.frontmatter`), `_agents_dir(entry)` (`lib.consistency.foreign_frontmatter_keys`),
`matrix._make_project` / `matrix._run_sync` (`tests/test_ac01_render_identity.py:1285,1292`).

- [ ] Step 1: `_rendered_keys(provider, root)`-Helfer (modul-lokal) schreiben: ein
      `matrix._make_project(root, provider)` + `matrix._run_sync(project)` je Provider
      (module-scoped Fixture, damit jeder Provider genau einmal rendert), dann Frontmatter aller
      Dateien im `agents_dir` des Providers einlesen und die Key-Menge vereinigen.
- [ ] Step 2: `test_only_gemini_declares_validate_allowed_keys` (`:47-52`) ersetzen durch
      `test_declared_validate_allowed_keys_match_provider_contract`:
      `declared == ["Claude", "Gemini", "Opencode"]` (sortiert) und je Provider
      `set(resolve_validate_allowed_keys(entry, {})) ⊇ _rendered_keys(provider, tmp_path)`
      (Teilmenge; die exakten Mengen prüfen AC-1/AC-2/AC-4).
- [ ] Step 3: `test_ac1418_5_provider_without_key_has_no_finding` (`:78-81`) auf `Continue`
      umstellen: `_agent(tmp_path, continue_agents_dir, "dev.md", _FOREIGN)`,
      `_check(tmp_path, {"ai-providers": ["Continue"]})` ⇒ `[]`. `continue_agents_dir` aus der
      Registry lesen (`_agents_dir(load_providers_config(_REPO_ROOT)["Continue"])`).
- [ ] Step 4: AC-1-Test `test_claude_validate_allowed_keys_exact_set` (24 Strings, Set-Gleichheit
      zu IC-1: 19 dokumentierte + 5 Metadaten). AC-2-Test
      `test_opencode_validate_allowed_keys_exact_set` (23 Strings, Set-Gleichheit zu IC-2:
      11 dokumentierte + 10 Legacy + 2 Metadaten; Superset der 16 `allowed-fields`).
      AC-4-Test `test_gemini_validate_allowed_keys_union_set` (14 Strings; `display_name` und
      `mcp_servers` **nicht** enthalten, `mcpServers` enthalten).
- [ ] Step 5: AC-3-Test `test_allow_lists_document_their_source`: Rohtext von
      `config/ai-providers.yaml` lesen; für **jeden** der drei Blöcke (Index von
      `validate-allowed-keys:` innerhalb des jeweiligen Provider-Blocks, nicht global) prüfen:
      die Kopfzeile `      # #1429 check-only allow-list; never used for emission.` steht
      unmittelbar davor, gefolgt von **einer oder zwei** `# Source:`-Zeilen, die
      `^      # Source: https?://\S+, retrieved \d{4}-\d{2}-\d{2}\.$` matchen; Claude und
      Opencode haben **genau eine**, Gemini **genau zwei** (S3 und S4, beide URLs aus
      `## Sources`).
- [ ] Step 6: AC-6-Test `test_foreign_key_is_error_for_claude_opencode_gemini`: je Provider eine
      Fixture-Datei mit `future_key: 1` im Frontmatter, `_check` ⇒ genau ein ERROR
      `foreign_frontmatter-key` je Provider, `'future_key'` und der Provider-Name im Text.
- [ ] Step 7: Modul-Docstring (`:1-10`) auf den neuen Stand ziehen (Claude/Gemini/Opencode
      deklarieren Listen; Provider ohne Liste werden nicht gescannt).
- [ ] Step 8: Rot-Beleg: `python -m pytest -q tests/test_foreign_frontmatter_key_check.py`
      — erwartete Fehlschläge: `test_declared_validate_allowed_keys_match_provider_contract`
      und `test_ac1418_5_provider_without_key_has_no_finding` (Claude/Opencode werden jetzt
      gescannt bzw. `declared` ist noch `["Gemini"]`) sowie die neuen Set-Tests (AC-1/AC-2/AC-4).

**Akzeptanz:** alle neuen Tests benennen die AC exakt; Rot-Beleg beobachtet; **keine** Änderung
an Produktionscode oder Config in diesem Task.

---

### Task 3: Config-Blöcke Claude (24), Opencode (23), Gemini (14) + Gemini-Pin

**Files:** Modify `config/ai-providers.yaml`, Modify `tests/test_gemini_frontmatter_strip.py`.
**Agent:** developer
**Depends on:** 2

**Interfaces:** Produces: `Claude.agent-transform.validate-allowed-keys` (24 Strings, exakt
IC-1), `Opencode.agent-transform.validate-allowed-keys` (23 Strings, exakt IC-2) und die
korrigierte `Gemini.agent-transform.validate-allowed-keys` (14 Strings, exakt IC-Gemini), je mit
dem kanonischen Kommentarblock (Kopfzeile + 1–2 `# Source:`-Zeilen) unmittelbar davor; dazu der
Gemini-Pin `ALLOWED_KEYS` (14) in `tests/test_gemini_frontmatter_strip.py`. Consumes:
`resolve_validate_allowed_keys` (Registry-Zweig), `check_foreign_frontmatter_keys` (unverändert),
`test_validate_allowed_keys_declared` (`test_gemini_frontmatter_strip.py:75-79`).

- [ ] Step 1: **Claude:** direkt nach `reject-fields: []` (`:149`), vor `Gemini:` (`:150`)
      einfügen: Kopfzeile + **eine** `# Source:`-Zeile (S1), dann `      validate-allowed-keys:`
      mit den **24 Keys** in der Reihenfolge aus IC-1 — Gruppe 1 „provider-documented (S1, 19)":
      `name`, `description`, `tools`, `disallowedTools`, `model`, `permissionMode`, `maxTurns`,
      `autoCompactWindow`, `skills`, `mcpServers`, `hooks`, `memory`, `background`,
      `omitClaudeMd`, `effort`, `isolation`, `color`, `initialPrompt`, `experimental`;
      Gruppe 2 „agent-meta metadata": `version`, `based-on`, `hint`, `prompt_mode`,
      `generated-from`. Die zwei Gruppen sind Kommentarzeilen, die Liste bleibt flach.
- [ ] Step 2: **Opencode:** direkt nach `- system` (`:566`) und **vor** `reject-fields: []`
      (`:567`) einfügen: Kopfzeile + **eine** `# Source:`-Zeile (S2), dann
      `      validate-allowed-keys:` mit den **23 Keys** aus IC-2 — Gruppe 1
      „provider-documented (S2, V2, 11)": `name`, `description`, `mode`, `model`, `system`,
      `permissions`, `steps`, `hidden`, `color`, `disabled`, `request`; Gruppe 2 „legacy V1
      fields (deprecated, still read)": `permission`, `tools`, `temperature`, `top_p`, `prompt`,
      `disable`, `maxSteps`, `subagent`, `prompt_mode`, `max_tokens`; Gruppe 3 „agent-meta
      metadata": `version`, `generated-from`.
- [ ] Step 3: **Gemini:** bestehenden Kommentar `:370-373` ersetzen: Kopfzeile + **zwei**
      `# Source:`-Zeilen (S3 `https://geminicli.com/docs/core/subagents/` und
      S4 `https://antigravity.google/docs/subagents/`, beide `retrieved 2026-12-05`), dann die
      Liste an `:374` auf die **14 Keys** aus IC-Gemini korrigieren: `name`, `description`,
      `kind`, `tools`, `mcpServers`, `model`, `temperature`, `max_turns`, `timeout_mins`,
      `mainAgent`, `subagent`, `commandExecutionPolicy`, `skills`, `plugins`. `display_name` und
      `mcp_servers` **entfernen** (undokumentiert bzw. falsche Schreibweise); Position des Keys
      bleibt.
- [ ] Step 4: `tests/test_gemini_frontmatter_strip.py`: `ALLOWED_KEYS` (`:45-50`) auf die
      14er-Union setzen und `test_validate_allowed_keys_declared` (`:75-79`) grün halten;
      `frontmatter_strip_fields`/`STRIP_KEYS` unverändert (kein Key wird gestrippt).
- [ ] Step 5: Kommentarblock vereinheitlichen (AC-3): für alle drei Blöcke steht die Kopfzeile
      `      # #1429 check-only allow-list; never used for emission.` unmittelbar vor
      `validate-allowed-keys:`, gefolgt von genau einer (Claude, Opencode) bzw. genau zwei
      (Gemini, S3+S4) `# Source:`-Zeilen im Format
      `      # Source: <URL>, retrieved 2026-12-05.`
- [ ] Step 6: `allowed-fields` (`:534-566`), `reject-fields` (`:567`), `surface-version` und
      `frontmatter_strip_fields` **nicht** anfassen (AC-10); Gemini-Key-Position unverändert.
- [ ] Step 7: `python -m pytest -q tests/test_foreign_frontmatter_key_check.py
      tests/test_gemini_frontmatter_strip.py` — grün.
- [ ] Step 8: `python3 scripts/sync.py --validate` → Exit 0, 0 `foreign-frontmatter-key`,
      3 `hooks.unknown-tool-name` (AC-5).

**Akzeptanz:** AC-1/.2/.3/.4/.5/.10/.11/.12 grün; `git diff` enthält ausschließlich die drei
Blöcke (Claude/Opencode neu, Gemini korrigiert) plus je Kopfzeile und 1–2 `# Source:`-Zeilen
sowie den Gemini-Pin; kein Render-/Hash-Diff.

---

### Task 4: Gates, Review, Secret-Scan, Commit, PR, Merge

**Files:** Read-only; PR-Anlage.
**Agent:** tester (Gates), `code-reviewer`, `validator`, `git` (Push/Merge)
**Depends on:** 3

**Interfaces:** Produces: grüner PR gegen `main`, gemergt als Merge-Commit. Consumes: Branch
`fix/hygiene-1429-allowlists-2026-12-05`.

- [ ] Step 1: AC-8: `python3 scripts/sync.py --check` → Exit 0 und Summary-Zeile
      **zeichengleich** zu V0; `rtk git status --porcelain` → genau die drei Dateien; kein
      `.claude/`-, `.opencode/`-, `.gemini/`-, Hash- oder Fixture-Diff.
- [ ] Step 2: AC-7: `check_foreign_frontmatter_keys(REPO_ROOT, {"ai-providers":
      ["Claude", "Opencode", "Gemini"]}, REPO_ROOT)` → `[]` (per
      `python -c`-Aufruf gegen die echten Renders, Ausgabe im PR-Body).
- [ ] Step 3: AC-10/AC-11/AC-13: `git diff --name-only origin/main` → genau
      `config/ai-providers.yaml`, `tests/test_foreign_frontmatter_key_check.py` und
      `tests/test_gemini_frontmatter_strip.py` (drei Dateien);
      `git diff --quiet -- scripts/lib/consistency/foreign_frontmatter_keys.py` ⇒ keine Änderung.
- [ ] Step 4: AC-12: `python -m pytest -q tests/test_foreign_frontmatter_key_check.py
      tests/test_gemini_frontmatter_strip.py tests/test_gemini_keep_lists.py` — grün (AC-9).
- [ ] Step 5: `python3 scripts/consistency-check.py --changed` → Exit 0, 0 Findings.
- [ ] Step 6: AC-14: Spec-Abschnitt `## Sources` gegen die drei gepinnten Mengen prüfen
      (vier URLs S1–S4, Abrufdatum 2026-12-05, Summen 24/23/14) — Ergebnis im PR-Body.
- [ ] Step 7: `code-reviewer`-Lauf + `validator`-DoD; Findings beheben oder als Blocker melden.
- [ ] Step 8: Secret-Scan (`scripts/lib/secrets.py::scan_for_secrets`) gegen den staged Diff.
- [ ] Step 9: Commit `fix(providers): align allow-lists with provider docs`.
- [ ] Step 10: Push `git push -u origin fix/hygiene-1429-allowlists-2026-12-05`; PR
      `gh pr create --base main --head fix/hygiene-1429-allowlists-2026-12-05`; Body:
      Zusammenfassung, `**Spec:** docs/specs/2026-12-05-foreign-frontmatter-allowlists-spec.md`,
      Plan-Pfad, `Closes #1429`, Delta 3 Dateien, V0-Summary-Zeile, Quellenverweis
      (`## Sources`, S1–S4), Hinweis auf Folge-Issue **#1464** und R5-Hinweis
      (Projekt-Override bleibt Gemini-only).
- [ ] Step 11: CI abwarten; **rot ⇒ genau ein Fix-Versuch**, danach STOP + Meldung.
- [ ] Step 12: `gh pr merge --merge`; `main` grün verifizieren
      (`gh run list --branch main --limit 1`).

**Akzeptanz:** AC-5/.7/.8/.9/.12/.13/.14 grün; PR gemergt als echter Merge-Commit; #1429
geschlossen.

---

## Risiken / Abbruch-Trigger

| Trigger | Aktion |
|---|---|
| V0-Render-Key ist nicht in der Doku-Menge | Liste an die Doku anpassen bzw. Drift melden (Doku ist Autorität, nicht der Render) |
| `--check`-Summary weicht von V0 ab | STOP — die Änderung wäre nicht rein additiv |
| Diff enthält eine vierte Datei | STOP (AC-13); Scope-Verletzung |
| `--validate` zeigt ein neues `foreign-frontmatter-key` | Liste korrigieren (fehlender gerenderter Key, R1/R4) |
| Doc-URL liefert 404 | Kommentar mit belegter Ersatz-URL korrigieren, Abrufdatum notieren (R2/AC-3) |
| CI nach einem Fix-Versuch rot | STOP, Logs melden |
| Secret-Scan-Finding | Commit blockiert, manuelle Klärung |

Akzeptierte Grenzen: R1 (neue Renderer-Keys werden blockiert — gewollt), R2 (Listen sind
Doku-Momentaufnahmen), R5 (kein Projekt-Override für Claude/OpenCode), R7 (Gemini-Konsumenten
mit `display_name`/`mcp_servers` sehen künftig ein Finding). Beide Grenzen sind in Folge-Issue
**#1464** adressiert.

## Self-Review

- **AC-Abdeckung:** AC-1→T2 (Test) + T3; AC-2→T2/T3; AC-3→T2/T3; AC-4→T2/T3; AC-5→T3/T4;
  AC-6→T2; AC-7→T4; AC-8→T4; AC-9→T3/T4; AC-10→T3/T4; AC-11→T4; AC-12→T2/T3/T4;
  AC-13→T4; AC-14→T4. Jedes AC hat einen Task und einen benannten Test bzw. ein benanntes
  Kommando.
- **Rollen:** T1–T3 `developer` (in `allowed_agents` der `implement`-Stage), T4 `tester`
  (Gate) + `code-reviewer`/`validator` (Review). Kein Task ohne Agent.
- **Ownership:** genau drei Dateien; keine Mehrfachberührung, keine Parallelgruppe.
- **Interfaces:** jeder Task nennt Produces/Consumes mit Datei, Symbol, Signatur.
- **Rot-Belege:** T2 Step 8 beobachtet die erwarteten Fehlschläge vor T3.
- **Keine Platzhalter:** jede Datei, jeder Key, jede Commit-Message ausgeschrieben.
- **`pipeline_stages`:** `implement: 2` ist **int** (`pipelines.parse_plan_ref` castet `int(v)`)
  und verweist auf Task 2 (`developer`).
- **Traceability:** `**Spec:**`-Pfad (Validator prüft `(project_root / ref).exists()`,
  `consistency/spec_plan.py:409-431`) + `spec-id` im Frontmatter und im Kopf.

## Umsetzungsstand

- [x] **PR #1465** — `fix/hygiene-1429-allowlists-2026-12-05`, 3 Dateien (T1–T4), gemergt als `9e22697b`
  - [x] T1 V0-Protokoll (Doku-Mengen 24/23/14, Doc-URLs, Schema-Blessing)
  - [x] T2 Testpins + AC-1/2/3/4/6 (rot)
  - [x] T3 Claude 24 + Opencode 23 + Gemini 14 Config-Blöcke + Gemini-Pin
  - [x] T4 Gates + Review + Secret-Scan + PR + Merge (`Closes #1429`; Folge-Issue #1464)

## Trace

| Feld | Wert |
|---|---|
| Spec | docs/specs/2026-12-05-foreign-frontmatter-allowlists-spec.md (Rev. 1.4, APPROVED; `## Sources` S1–S4) |
| Spec-ID | `SPEC-foreign-frontmatter-allowlists-2026-12-05` |
| Plan | docs/plans/2026-12-05-foreign-frontmatter-allowlists-plan.md |
| Basis | `3fa4b7e8` (`origin/main`); Spec-Basis `a2cd5ed1` |
| Issue → PR | #1429 → PR #1465 (Merge `9e22697b`); Folge-Issue #1464 |
| Key-Mengen | Claude 24, OpenCode 23, Gemini 14 (Doku-Vertrag, nicht Render-Union) |
| Dateien | 3 (`config/ai-providers.yaml`, `tests/test_foreign_frontmatter_key_check.py`, `tests/test_gemini_frontmatter_strip.py`) |
| Kein Diff | `foreign_frontmatter_keys.py`, beide Schemas, Renders, Hashes, Fixtures |
