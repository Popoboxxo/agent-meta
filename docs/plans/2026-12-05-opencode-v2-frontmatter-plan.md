---
pipeline_stages:
  implement: 2   # Stage `implement` (plan-driven) -> Task 2 = erster Implementierungs-Task (PR-1:
                 # IC-1-Map + IC-3-Schema + Test). Task 3-5 sind die seriellen PR-1-Nachfolger,
                 # Task 6-13 laufen erst nach dem Merge von PR-1 (zweite Phase, eigener PR).
status: offen (2026-12-05)
date: 2026-12-05
rev: "1 (Spec Rev. 1.4 APPROVED; PR-1 + PR-2 split)"
spec-id: SPEC-opencode-v2-frontmatter-2026-12-05
klasse: "M (PR-1, 5 Dateien) + L (PR-2, 14 Dateien)"
base-commit: ea1fb9c5a6adf32fd2e6f5ec80a3fcaa7b5255ae
branch: fix/opencode-v2-frontmatter-2026-12-05
closes:
  - "#1464"
---

# OpenCode-V2-Frontmatter-Shape + Metadaten im Provenance-Kommentar (#1464) — Implementation Plan

> Status: **offen** (2026-12-05). Spec `APPROVED` Rev. 1.4, Plan-Rev. 1.
> **Zwei PRs, strikt sequenziell:**
> **PR-1 (M, 5 Dateien, render-neutral)** führt den Kanal ein, **ohne** ihn zu aktivieren
> (`surface-provenance-strip-fields: {v2: []}`, Union-Auflösung, Dedup-Guard, Pflicht-Deklaration
> im Schema, Tests). Gate: `sync.py --check` byte-identisch.
> **PR-2 (L, 14 Dateien)** aktiviert die fünf Keys, rebaselined die getrackten Render-Zeugen,
> pinnt die V2-Shape, zieht die Topology-Goldens nach, liefert ADR/Doku/CHANGELOG.
> **Kein** Eingriff in `scripts/lib/frontmatter.py` (AC-7), **keine** Allowlist-Änderung (23/16
> bleiben byte-gleich, AC-9), **kein** `config/project-config.schema.json`-Change (E23),
> **Claude bleibt unverändert** (Q2/ADR-5).

**Goal:** `version`, `generated-from`, `prompt_mode` verlassen das OpenCode-v2-Frontmatter und
landen — zusammen mit den heute still verworfenen `hint`/`based-on` — in **genau einer**
`<!-- agent-meta-provenance: … -->`-Zeile; der Strip ist **surface-scoped** über eine
Registry-Map, damit die v1-Surface byte-frozen bleibt und kein Writer einen Provider-Namen oder
eine `surface-version`-Vergleich liest. Die V2-Shape wird **gepinnt, nicht gebaut**.

**Architecture:** Rein additiv auf dem bestehenden **Zwei-Konsumenten-Kanal** (F1/N1): die Map
wird in das Laufzeit-`frontmatter_strip_fields` unioniert, das `build_frontmatter` **und** den
v2-Builder erreicht; die Doppelzeile verhindert ein **Guard** im v2-Builder (kein neues
`quiet_fields`-Argument, keine Signaturänderung an `_apply_agent_transform`). Auflösung liegt in
`providers._apply_surface_aux_selection` **vor** dem `model-patterns`-Block (R4).

**Tech Stack:** Python 3.9 (Stdlib + PyYAML), pytest, YAML-Registry (`config/ai-providers.yaml`),
JSON-Schema (`schemas/provider-entry.schema.json`), `scripts/sync.py` (`--check`, `--validate`),
`scripts/rebaseline.py`, `scripts/consistency-check.py`.

**Spec:** docs/specs/2026-12-05-opencode-v2-frontmatter-spec.md

**Spec-ID (Trace-Anker):** `SPEC-opencode-v2-frontmatter-2026-12-05`

**Estimated effort:** `effort-estimator` (Textverweis, keine eigene Schätzung) — zwei PRs mit
Review-Schleife: PR-1 ist ein kleiner, render-neutraler Kanal-Diff (5 Dateien, ~20 Zeilen
Produktionscode), PR-2 ist mechanisch (Rebaseline + Hand-Pins an zwei Goldens und drei
Testdateien). Der Aufwand liegt in V0-Messung und Goldens, nicht im Writer.

**Assumptions:**
1. `agentTransform` trägt `additionalProperties: false` (`schemas/provider-entry.schema.json:88`,
   E24) ⇒ die IC-3-Deklaration ist Pflicht, nicht Doku. Fällt das bei V0, ist AC-17 anders zu
   formulieren (Abbruch, nicht Umdeutung).
2. `--check` liefert nach PR-1 **exakt** die in V0 wörtlich notierte Summary-Zeile; eine leere
   Map-Liste ist ein No-op (IC-1-„Fehlerpfad").
3. `.opencode/agents/*.md` ist gitignored (E26) ⇒ nur `generated-file-hashes.json` und die zwei
   Topology-Goldens sind getrackte Render-Zeugen.
4. Die ac01-Matrix rendert **v1** (E27) ⇒ `tests/fixtures/ac01-baseline/hashes.json` und
   `.meta-config/context-hashes.json` dürfen sich in PR-2 **nicht** ändern (AC-10/AC-11).
5. Der R8-Zusammenfall (mehrzeiliger `hint`) wird **innerhalb** der Guard-Funktion in
   `provider_transform.py` umgesetzt, nicht in `frontmatter.py` — sonst verletzt die Mitigation
   AC-7. Weicht der Review diese Einordnung ab, bleibt R8 ein dokumentierter Blocker (Abbruch
   statt stiller `xfail`).

**Re-planning:** Nach V0 (T1), nach dem PR-1-Merge (T5) und vor T7: (a) hält die
Render-Union-Messung noch (58/58/45)? (b) ist `--check` nach PR-1 wirklich zeichengleich? (c)
liegen die zwei Goldens noch auf 8.11.1/8.12.6 (E28)? (d) ist `.meta-config/rebaseline-log.jsonl`
getrackt? Abweichung ⇒ PR-Body dokumentiert den Drift, Plan-Anker (Zeilen, Dateizahl) wird
nachgeführt, **nicht** die Spec.

## Global Constraints

- **Zwei Phasen, harte Barriere:** PR-2 beginnt **erst** nach dem Merge von PR-1. Kein
  Zwischenstand mit aktivierten Keys auf demselben Branch (die Rebaseline würde sonst den
  render-neutralen PR-1-Nachweis zerstören).
- **Render-Neutralität PR-1:** `--check` Exit 0 und Summary-Zeile zeichengleich zu V0; kein
  Diff in `.opencode/`, `.claude/`, `.gemini/`, `.mammouth/`, `generated-file-hashes.json`,
  `tests/fixtures/**`.
- **AC-7 (Kanalumfang):** in `scripts/lib` sind **nur** `providers._apply_surface_aux_selection`
  und die Kommentar-Anhänge-/Normalisierungs-Stelle in `_transform_frontmatter_for_opencode_v2`
  geändert; `scripts/lib/frontmatter.py` und `resolve_frontmatter_strip_fields` bleiben
  **byte-gleich** (per AST-Vergleich gegen `ea1fb9c5` belegt, T5).
- **Kein Provider-Name, kein `surface-version`-Vergleich im Writer:** der Writer liest den
  aufgelösten Wert (`frontmatter-mechanism`, `frontmatter_strip_fields`), nie den Selektor.
- **v1 ist byte-frozen:** kein v1-Render, kein `Mammouth` (keine `surface-mechanisms`), keine
  Map-Auflösung für `v1`.
- **Keine Allowlist-Änderung:** `validate-allowed-keys` (23) und `allowed-fields` (16) bleiben
  byte-gleich (AC-9); `_VOLATILE_FRONTMATTER_KEYS` bleibt **unverändert** (N3).
- **TDD-Reihenfolge pro Task:** fehlschlagende Assertion **zuerst** schreiben, Rot beobachten,
  dann implementieren, dann grün. Rot-Beleg im Task protokollieren.
- **Review:** ein `code-reviewer`-Lauf pro PR (Reihenfolge `review-req` → `review-quality`),
  `validator`-DoD vor dem Merge. Findings blockieren.
- **Secret-Scan vor jedem Commit:** `scripts/lib/secrets.py::scan_for_secrets` gegen den staged
  Diff; ein Finding blockiert den Commit (Meldung an den Orchestrator, manuelle Klärung).
- **Commit:** Conventional Commits, Englisch, Imperativ, ≤ 72 Zeichen, **kein BOM**; ein Commit
  je Task, PR-Merge als echter Merge-Commit.
- **Git/gh nur in `.tmp/worktrees/1464`:** kein `git`/`gh`-Aufruf im Haupt-Checkout (andere
  Tracks sind dort dirty). Push/Branch = `git`-Rolle, kein `isolation: "worktree"`.
- **Merge-Mechanik:** siehe eigener Abschnitt — **nie** `gh pr merge` aus dem Head-Checkout,
  bevorzugt REST-API-Merge, `--delete-branch=false` falls `gh pr merge` überhaupt genutzt wird.

## File Structure

```
config/
  ai-providers.yaml                                  Modify  IC-1 (PR-1: v2: []; PR-2: 5 Keys) - T2/T7
schemas/
  provider-entry.schema.json                         Modify  IC-3 Pflicht-Deklaration               - T2
scripts/lib/
  providers.py                                       Modify  IC-2a Union in _apply_surface_aux_selection - T3
  provider_transform.py                              Modify  IC-2b Dedup-Guard + R8-Einzeiler-Normalisierung - T4
tests/
  test_surface_version_selection.py                  Modify  AC-1*/2/3/16/17 + Dedup/R8-Unit (T2-T4); AC-1 scharf (T6)
  test_opencode_v2_frontmatter_shape.py              Create  AC-4/5/6/15/19 + R8-Canary                    - T6
  test_opencode_v2_surface.py                        Modify  AC-D1-Liste (`:4011-4015`)                    - T9
  test_opencode_dispatch_form_1344.py                Modify  `_strip_bookkeeping(provider)` (`:298-340`)  - T9
  test_orchestrator_topology_docs.py                 Modify  `_body_diff` maskiert Provenance-Pins        - T8
  test_orchestrator_topology_effective_flags.py      Modify  Pin auf unveränderte _VOLATILE_FRONTMATTER_KEYS - T8
  test_agents_frontmatter.py                         Modify  AC-19 e2e „genau eine Zeile" (`:161-182`)    - T10
tests/fixtures/topology-golden/
  orchestrator.derived-primary.opencode.md           Modify  Rebaseline (Frontmatter ohne 3 Keys, Kommentarzeile) - T7
  orchestrator.unset-derived-subagent.opencode.md    Modify  Rebaseline                                   - T7
.meta-config/
  generated-file-hashes.json                         Modify  Rebaseline (einziger getrackter Render-Zeuge) - T7
  rebaseline-log.jsonl                               Modify  Rebaseline-Protokoll (getrackt? V0 Schritt 9)  - T7
docs/adr/
  0008-opencode-v2-frontmatter-provenance.md         Create  AC-20 (Accepted, Bezug #1464)               - T11
docs/providers/
  multi-provider.md                                  Modify  AC-20 (surface-scoped Kanal)                - T11
CHANGELOG.md                                         Modify  AC-21 (Migrationshinweis)                   - T11
```

Zeilanker (V0-prüfpflichtig, am Arbeitsbaum `ea1fb9c5` gegengeprüft):

| Datei | Anker | Inhalt |
|---|---|---|
| `config/ai-providers.yaml` | `:551-560` | `surface-mechanisms` / `surface-model-patterns` / `surface-v2-fields` — Map wird **davor** (vor `allowed-fields:` `:569`) eingefügt |
| `config/ai-providers.yaml` | `:569-601` | `allowed-fields`, 16 Einträge, letzter `- system` (`:601`) — unverändert |
| `config/ai-providers.yaml` | `:602-630` | `validate-allowed-keys` (23) — unverändert (AC-9) |
| `scripts/lib/providers.py` | `:176-241` | `_apply_surface_aux_selection`; `model-patterns`-Block mit `continue` bei `:235-237` — Einschub **davor** (R4) |
| `scripts/lib/providers.py` | `:1382-1428` | `resolve_frontmatter_strip_fields` — byte-gleich (AC-7) |
| `scripts/lib/provider_transform.py` | `:1465-1469` | `template_fm`/`provenance_comment` im v2-Builder |
| `scripts/lib/provider_transform.py` | `:1511-1515` | Anhänge-Stelle `new_body = f"{provenance_comment}\n{new_body}"` — Guard hier |
| `scripts/lib/provider_transform.py` | `:1332-1363` | `_opencode_provenance_comment` (sekundärer Formatter, R8-Sonderfall) |
| `scripts/lib/frontmatter.py` | `:281-298`, `:315-323` | Primär-Kommentar + Insert — **nicht anfassen** (AC-7) |
| `schemas/provider-entry.schema.json` | `:85-89`, `:165-167` | `agentTransform` `additionalProperties: false` (`:88`); `surface-v2-fields` als Einfüge-Nachbar |
| `tests/test_surface_version_selection.py` | `:47-61`, `:67-105` | `_write_config` / `_opencode_like` Fixture-Helfer |
| `tests/test_opencode_v2_surface.py` | `:3984-4018` | AC-D1, `for legacy in ("permission", "tools", …)` (`:4011-4015`) |
| `tests/test_opencode_dispatch_form_1344.py` | `:298-340` | `_GEMINI_STRIPPED_FM_KEYS`, `_strip_gemini_bookkeeping` |
| `tests/test_orchestrator_topology_docs.py` | `:1196-1241` | `_body_diff`, `len(diff) == 2` (`:1236`) |
| `tests/test_orchestrator_topology_effective_flags.py` | `:497-543` | `_provenance_pins`, `keys == list(_VOLATILE_FRONTMATTER_KEYS)` (`:540`) |
| `tests/test_agents_frontmatter.py` | `:161-182` | Projekt-`frontmatter-strip-fields`-Fall (AC-19) |

## V0 — Preflight (Inhalt von Task 1, vor dem ersten Commit)

Neun Schritte, aus der Spec übernommen und auf den Arbeitsbaum geschnitten. Ergebnis ist ein
Protokoll im PR-1-Body; jede Zahl wird **wörtlich** notiert, nicht paraphrasiert.

1. `git rev-parse HEAD` + `git status --short` — HEAD muss `ea1fb9c5a6adf32fd2e6f5ec80a3fcaa7b5255ae`
   sein; die parallele Welle darf keine der 18 Dateien halten (sonst Branch neu aufsetzen, nicht
   mergen).
2. `python3 scripts/sync.py --validate` → Exit 0; `foreign-frontmatter-key`-Zahl,
   `frontmatter.*`-Zahl und `hooks.unknown-tool-name`-Zahl **wörtlich** (AC-8-Baseline).
   `python3 scripts/consistency-check.py --changed` → Exit 0.
3. `python3 scripts/sync.py --check` → Exit 0; die **vollständige Summary-Zeile** (vier Zähler)
   zeichengleich kopieren (AC-10-Baseline, PR-1-Gate).
4. Render-Union messen über alle `.opencode/agents/*.md` (Erwartung: `name`, `description`,
   `mode`, `permissions`, `version` 58, `generated-from` 58, `prompt_mode` 45). **Ausdrücklich**
   die `surface-version` der ac01-Matrix feststellen (Erwartung `v1`, E27) — sie entscheidet
   AC-10/AC-11.
5. `load_providers_config(REPO_ROOT)` prüfen: `frontmatter-mechanism == "opencode-native-v2"`,
   `frontmatter_strip_fields` **nicht gesetzt**, `surface-provenance-strip-fields` **nicht
   vorhanden** (Pre-Change).
6. S1/S2 (opencode.ai/docs/agents, /migrate-v1) erneut abrufen, die 11 V2-Felder gegen AC-4
   abgleichen; Drift in den PR-Body.
7. `--validate` mit **entfernter** IC-3-Deklaration laufen lassen und den `unknown key`-Fehler
   **wörtlich** notieren (Beleg für AC-17, danach Arbeitsbaum zurücksetzen).
8. `grep -c 'agent-meta-provenance' .opencode/agents/*.md` → heute **0** (Gegenprobe für AC-5).
9. Beide `tests/fixtures/topology-golden/*.opencode.md` lesen: Metadaten im Frontmatter, eines
   pinnt `8.11.1` (E28). Zusätzlich: ist `.meta-config/rebaseline-log.jsonl` getrackt
   (`git ls-files`)? Ergebnis steuert die Dateizahl in AC-10. Und: v1-Fixture-Render des
   Doppelkommentar-Falls (`surface-version: v1` + Projekt-`frontmatter-strip-fields` mit drei
   Keys) als sha256 festhalten — das ist der AC-19-Negativ-Pin für T6.

## Übersicht

| # | Step | Agent | Depends on | Acceptance criteria |
|---|---|---|---|---|
| 1 | V0: Baseline, Render-Union, Schema-Beleg, Goldens | developer | — | V0-Protokoll (9 Schritte) |
| 2 | PR-1: AC-1*/AC-17 rot → IC-1 (`v2: []`) + IC-3-Schema | developer | 1 | AC-1*/.17 |
| 3 | PR-1: AC-2/3/16 rot → IC-2a Union in `providers.py` | developer | 2 | AC-2/.3/.16 |
| 4 | PR-1: IC-2b Dedup-Guard + R8-Einzeiler rot → grün | developer | 3 | AC-7 (Umfang), R8 |
| 5 | PR-1: Gates (`--check` byte-identisch), PR, Merge | tester + git | 4 | AC-7, PR-1-Gate |
| 6 | PR-2: Shape-Test (AC-4/5/6/15/19 + R8) **rot** | developer | 5 | AC-4/.5/.6/.15/.19 |
| 7 | PR-2: fünf Keys aktivieren + AC-1 scharf + Rebaseline | developer | 6 | AC-1, AC-10, AC-14 (Goldens) |
| 8 | PR-2: Topology-Tests (`_body_diff`-Maskierung) | developer | 7 | AC-14 |
| 9 | PR-2: AC-D1-Liste + Byte-Contract `_strip_bookkeeping` | developer | 8 | AC-12/.13 |
| 10 | PR-2: AC-19 e2e in `test_agents_frontmatter.py` | developer | 9 | AC-19 |
| 11 | PR-2: ADR 0008, `multi-provider.md`, CHANGELOG | developer | 10 | AC-20/.21 |
| 12 | PR-2: Gates (`--validate`, `--check`, Testsets, AC-9/11/18) | tester | 11 | AC-8/.9/.10/.11/.18 |
| 13 | PR-2: PR, Merge (REST), HEAD-Verifikation, Issue-Close | git | 12 | AC-21, Merge-Nachweis |

---

## Phase PR-1 — Kanal einführen, nicht aktivieren (M, 5 Dateien)

Gate der Phase: `python3 scripts/sync.py --check` Exit 0 **und** Summary-Zeile zeichengleich zu
V0. Ändert PR-1 auch nur ein Byte Render, ist der PR nicht mergebar (dann Ursache suchen, nicht
Rebaseline).

### Task 1: V0 — Baseline, Render-Union, Schema-Beleg, Goldens

**Files:** Read-only; Protokoll im PR-1-Body (kein Commit).
**Agent:** developer
**Depends on:** —

**Interfaces:** Produces: V0-Protokoll mit (a) HEAD/Status, (b) wörtlicher `--validate`- und
`--check`-Ausgabe, (c) gemessener Render-Union + ac01-Surface, (d) `unknown key`-Beleg ohne
IC-3-Deklaration, (e) Golden-Ankern, (f) `git ls-files`-Status der Rebaseline-Logs, (g)
v1-Doppelkommentar-sha256. Consumes: `scripts/sync.py`, `scripts/consistency-check.py`,
`lib.providers.load_providers_config`, `git`, `grep`.

- [ ] Step 1: Alle neun V0-Schritte aus dem Abschnitt **V0 — Preflight** ausführen und wörtlich
      protokollieren; HEAD-Abweichung von `ea1fb9c5…` ist ein Abbruch-Trigger (nicht umdeuten).
- [ ] Step 2: Schritt 7 des Preflight reversibel ausführen: die IC-3-Deklaration existiert noch
      nicht — `--validate` muss hier bereits ein `unknown key 'agent-transform.surface-provenance-strip-fields'`
      **nicht** liefern (Key fehlt ja); deshalb den Beleg erzeugen, indem die Map **ohne**
      Schema-Deklaration probeweise in eine Kopie von `config/ai-providers.yaml` geschrieben und
      `--validate` gegen diese Kopie gefahren wird (oder: Deklaration nach T2 kurz entfernen,
      Fehler notieren, wieder einsetzen). Ergebnis wörtlich.
- [ ] Step 3: `grep -c 'agent-meta-provenance' .opencode/agents/*.md` über den ganzen Satz —
      Summe muss `0` sein (AC-5-Gegenprobe).
- [ ] Step 4: v1-Doppelkommentar-Referenz erzeugen (AC-19-Negativ-Pin): `transform_agent_content_for_provider`
      mit `surface-version: v1`-Registry und Projekt `frontmatter-strip-fields:
      [version, prompt_mode, generated-from]` rendern, sha256 + beide Kommentarzeilen notieren.
- [ ] Step 5: `git ls-files .meta-config/rebaseline-log.jsonl` und
      `git ls-files .meta-config/generated-file-hashes.json` — Ergebnis entscheidet die
      PR-2-Dateizahl (AC-10).

**Akzeptanz:** Protokoll enthält alle neun Punkte mit wörtlichen Zahlen; keine Dateiänderung,
kein Commit; v1-sha256 und beide Kommentarzeilen sind notiert.

---

### Task 2: AC-1* und AC-17 — IC-1-Map (`v2: []`) plus IC-3-Pflicht-Deklaration

**Files:** Modify `tests/test_surface_version_selection.py`, Modify
`schemas/provider-entry.schema.json`, Modify `config/ai-providers.yaml`.
**Agent:** developer
**Depends on:** 1

**Interfaces:** Produces:
`registry["Opencode"]["agent-transform"]["surface-provenance-strip-fields"] == {"v2": []}`;
`schemas/provider-entry.schema.json` → `definitions.agentTransform.properties["surface-provenance-strip-fields"]`
(`type: object`, `additionalProperties: {$ref: "#/definitions/stringList"}`);
`test_opencode_declares_empty_surface_provenance_strip_map`, `test_no_other_provider_declares_surface_provenance_strip_map`,
`test_schema_declares_surface_provenance_strip_fields`. Consumes:
`load_providers_config(_REPO_ROOT)`, `json.load` des Schemas
(`tests/test_surface_version_selection.py:33-41` Import-Block), `_write_config` (`:47`).

- [ ] Step 1 (**rot zuerst**): In `tests/test_surface_version_selection.py` eine Sektion
      „#1464 Kanal" anhängen. `test_opencode_declares_empty_surface_provenance_strip_map`
      liest `load_providers_config(_REPO_ROOT)["Opencode"]["agent-transform"]["surface-provenance-strip-fields"]`
      und assertet `== {"v2": []}` (AC-1*). `test_no_other_provider_declares_surface_provenance_strip_map`
      iteriert alle Registry-Entries und assertet, dass **nur** `Opencode` den Key trägt (AC-1,
      zweite Hälfte).
- [ ] Step 2 (**rot zuerst**): `test_schema_declares_surface_provenance_strip_fields` lädt
      `schemas/provider-entry.schema.json` und assertet
      `properties.agentTransform.properties["surface-provenance-strip-fields"]["additionalProperties"]["$ref"] == "#/definitions/stringList"`;
      zusätzlich `additionalProperties is False` auf `agentTransform` (Beleg, dass die
      Deklaration Pflicht ist, AC-17).
- [ ] Step 3: `python -m pytest -q tests/test_surface_version_selection.py -k surface_provenance`
      → **rot** (KeyError/None). Rot-Beleg notieren.
- [ ] Step 4: `schemas/provider-entry.schema.json`: direkt nach `surface-v2-fields` (`:165-167`)
      den IC-3-Block einfügen (Wortlaut aus IC-3, `description` unverändert übernehmen).
- [ ] Step 5: `config/ai-providers.yaml`: **vor** `allowed-fields:` (`:569`) und **nach**
      `surface-v2-fields` (`:560`) die IC-1-Map einfügen — inklusive der beiden IC-1-Kommentare
      (`# #1464: …` und `# v2-scoped so the v1 surface keeps its byte-frozen shape …`), Wert
      `v2: []` (PR-1-Form).
- [ ] Step 6: `python -m pytest -q tests/test_surface_version_selection.py` → grün;
      `python3 scripts/sync.py --validate` → Exit 0 (AC-17 mit Deklaration).
- [ ] Step 7: `python3 scripts/sync.py --check` → Exit 0, Summary-Zeile zeichengleich zu V0
      (leere Liste ist ein No-op).
- [ ] Step 8: Commit `feat(schema): declare surface provenance strip map` (Secret-Scan vorher).

**Akzeptanz:** AC-1* und AC-17 belegt (Deklaration vorhanden, `--validate` Exit 0, Fehlerfall
wörtlich aus T1); `--check` unverändert; genau drei Dateien im Diff.

---

### Task 3: AC-2/3/16 — IC-2a Union in `_apply_surface_aux_selection`

**Files:** Modify `tests/test_surface_version_selection.py`, Modify `scripts/lib/providers.py`.
**Agent:** developer
**Depends on:** 2

**Interfaces:** Produces:
`_apply_surface_aux_selection` unioniert
`entry["agent-transform"]["surface-provenance-strip-fields"][<surface-version>]` in
`entry["frontmatter_strip_fields"]` (deklarierte Keys zuerst, keine Duplikate, nur wenn die
Surface ein Key der Map ist); Tests `test_surface_provenance_strip_fields_union_v2`,
`test_surface_provenance_strip_fields_noop_v1`,
`test_surface_provenance_strip_fields_keep_wins`. Consumes: `_write_config` (`:47`),
`_opencode_like`-Muster (`:57-61`), `resolve_frontmatter_strip_fields`
(`scripts/lib/providers.py:1382-1428`, **byte-gleich**).

- [ ] Step 1 (**rot zuerst**): AC-2-Test — modul-lokalen Helfer
      `_provenance_provider(surface: str) -> dict` nach dem Muster von `_surface_provider`
      (`:209-225`) anlegen (Eintrag mit `surface-version`, `frontmatter_strip_fields:
      ["reference_standards"]`, `agent-transform: {"frontmatter-mechanism":
      "opencode-native-v2", "surface-provenance-strip-fields": {"v2": [fünf Keys]}}`), dann
      `_write_config(tmp_path, {"Opencode": _provenance_provider("v2")})`
      mit `surface-version: "v2"`, `frontmatter_strip_fields: ["reference_standards"]`,
      `agent-transform: {"frontmatter-mechanism": "opencode-native-v2",
      "surface-provenance-strip-fields": {"v2": ["version", "hint", "prompt_mode", "generated-from", "based-on"]}}`.
      Assert: `cfg["frontmatter_strip_fields"] == ["reference_standards", "version", "hint",
      "prompt_mode", "generated-from", "based-on"]` — **Reihenfolge** und **keine Duplikate**
      geprüft (Union, deklarierte zuerst).
- [ ] Step 2 (**rot zuerst**): AC-3-Test — dieselbe Fixture mit `surface-version: "v1"`;
      Assert: `cfg["frontmatter_strip_fields"] == ["reference_standards"]` und
      `"surface-provenance-strip-fields"` unverändert vorhanden (Map wird nicht aufgelöst).
- [ ] Step 3 (**rot zuerst**): AC-16-Test — Fixture wie Step 1, aber
      `FRONTMATTER_STRIP_DEFAULTS`-Kanal plus Projekt
      `provider-options.Opencode.frontmatter-keep-fields: ["version"]`; Assert über
      `resolve_frontmatter_strip_fields("Opencode", project_cfg, cfg)`:
      `"version" not in result`, die übrigen vier drin (keep gewinnt, `:1421-1428`).
- [ ] Step 4: `python -m pytest -q tests/test_surface_version_selection.py -k surface_provenance`
      → **rot** (beide ersten Tests), Rot-Beleg notieren.
- [ ] Step 5: `scripts/lib/providers.py`, in `_apply_surface_aux_selection` **vor** dem
      `model_patterns`-Block (`:235`) — wegen des `continue` bei `:236-237` (R4):
      Map lesen (`transform.get("surface-provenance-strip-fields")`), `surface_version`-Key
      nachschlagen, Liste typgeprüft (`list`/`tuple` of `str`), dann
      `entry["frontmatter_strip_fields"]` **unioniert** (bestehende zuerst, neue nur wenn nicht
      enthalten). Fail-safe: fehlende Map/unbekannte Surface/kein Block ⇒ nichts ändern.
      Der IC-2a-Kommentar aus der Spec wird wörtlich übernommen.
- [ ] Step 6: `python -m pytest -q tests/test_surface_version_selection.py` → grün;
      `python3 scripts/sync.py --check` → Exit 0, Summary zeichengleich (Map ist noch `[]`).
- [ ] Step 7: Commit `feat(providers): resolve surface provenance strip map`.

**Akzeptanz:** AC-2/.3/.16 grün; `resolve_frontmatter_strip_fields` byte-gleich (T5 belegt es
per AST); `--check` unverändert.

---

### Task 4: IC-2b Dedup-Guard + R8-Einzeiler-Normalisierung

**Files:** Modify `tests/test_surface_version_selection.py`, Modify
`scripts/lib/provider_transform.py`.
**Agent:** developer
**Depends on:** 3

**Interfaces:** Produces: `_has_provenance_comment(body: str) -> bool` und der Guard
`if provenance_comment and not _has_provenance_comment(new_body)` in
`_transform_frontmatter_for_opencode_v2` (`:1511-1515`); Normalisierung eines bereits
vorhandenen **mehrzeiligen** Provenance-Kommentars auf **eine** Zeile (R8) innerhalb derselben
Stelle; Tests `test_v2_builder_does_not_duplicate_provenance_comment`,
`test_multiline_hint_provenance_stays_single_line`. Consumes: `_opencode_provenance_comment`
(`:1332-1363`), `build_frontmatter` (`frontmatter.py:281-298`, **nicht geändert**),
`transform_agent_content_for_provider` (bestehender Aufrufpfad
`tests/test_agents_frontmatter.py:161-182`).

- [ ] Step 1 (**rot zuerst**): Dedup-Unit-Test — Template-Body, der **bereits** mit
      `<!-- agent-meta-provenance: version=1.2.2 prompt_mode=modern generated-from=… -->`
      beginnt, durch `_transform_frontmatter_for_opencode_v2` (bzw.
      `transform_agent_content_for_provider`) mit nicht-leeren `strip_fields` rendern; Assert:
      `sum(line.startswith("<!-- agent-meta-provenance:") for line in body.splitlines()) == 1`
      und die Zeile enthält `version=` **und** `generated-from=`.
- [ ] Step 2 (**rot zuerst**, R8): Fixture-Template mit Block-Skalar
      `hint: |` plus zwei Folgezeilen; `strip_fields` enthält `hint`; rendern; Assert:
      `lines = body.splitlines()`, `comment_lines = [l for l in lines if l.startswith("<!-- agent-meta-provenance:")]`,
      dann `len(comment_lines) == 1` **und** `comment_lines[0].endswith("-->")` **und**
      `"hint=" in comment_lines[0]`. Der Test **muss** an einem mehrzeiligen Kommentar scheitern
      (kein `xfail`, kein Skip, keine Zeilen-Zähl-Toleranz).
- [ ] Step 3: `python -m pytest -q tests/test_surface_version_selection.py -k "duplicate or multiline"`
      → **rot**, Rot-Beleg notieren (zwei Kommentarzeilen bzw. Zeile endet nicht mit `-->`).
- [ ] Step 4: `_has_provenance_comment(body)` implementieren (Body-Anfang/erste nicht-leere
      Zeile gegen `<!-- agent-meta-provenance:` — dasselbe Präfix, das
      `consistency/active_set_refs.py:77` erkennt; **kein** Provider-Name, **keine**
      Surface-Version).
- [ ] Step 5: Guard an `:1513` einbauen (`if provenance_comment and not _has_provenance_comment(new_body):`)
      mit dem IC-2b-Kommentar wörtlich; **kein** neuer Parameter an `_apply_agent_transform`,
      `build_frontmatter`/`frontmatter.py` unangetastet.
- [ ] Step 6 (R8): In derselben Funktion eine Normalisierung ergänzen, die einen **vorhandenen**
      mehrzeiligen Provenance-Kommentar (Start `<!-- agent-meta-provenance:`, Ende `-->`) auf eine
      Zeile kollabiert (Newline + Einrückung → ein Leerzeichen), bevor der Guard prüft. Nur
      dieser Kommentar wird berührt; einzeilige Kommentare bleiben byte-gleich. Begründung im
      Code: R8 verlangt den Kollaps, AC-7 verbietet ihn in `frontmatter.py`.
- [ ] Step 7: `python -m pytest -q tests/test_surface_version_selection.py` → grün;
      `python3 scripts/sync.py --check` → Exit 0 mit V0-Summary (kein Render trägt heute einen
      mehrzeiligen Kommentar ⇒ neutral).
- [ ] Step 8: Commit `fix(providers): dedup opencode v2 provenance comment`.

**Akzeptanz:** beide Tests grün, Rot beobachtet; `--check` byte-identisch; `frontmatter.py` und
`_apply_agent_transform`-Signatur unverändert (T5 belegt es).

---

### Task 5: PR-1-Gate, Commit-Finalisierung, PR, Merge

**Files:** Read-only; PR-Anlage.
**Agent:** tester (Gates), `code-reviewer` (Review), `validator` (DoD), `git` (Push/Merge)
**Depends on:** 4

**Interfaces:** Produces: gemergter PR-1 mit `--check`-Byte-Nachweis. Consumes: Branch
`fix/opencode-v2-frontmatter-2026-12-05`, Worktree `.tmp/worktrees/1464`.

- [ ] Step 1: AC-10-Vorstufe: `python3 scripts/sync.py --check` → Exit 0, Summary-Zeile
      **zeichengleich** zu V0; `git status --porcelain` → genau die fünf PR-1-Dateien; kein
      Diff in `.opencode/`, `.claude/`, `.gemini/`, `generated-file-hashes.json`,
      `tests/fixtures/**`.
- [ ] Step 2: AC-7 belegen: `git diff --quiet ea1fb9c5 -- scripts/lib/frontmatter.py` ⇒ keine
      Änderung; `git diff -U0 ea1fb9c5 -- scripts/lib/providers.py` enthält **nur** Hunks
      innerhalb `_apply_surface_aux_selection`; `resolve_frontmatter_strip_fields` per
      AST-Quelltextvergleich (`inspect.getsource` gegen `git show ea1fb9c5:scripts/lib/providers.py`)
      byte-gleich. Ausgabe in den PR-Body.
- [ ] Step 3: `python -m pytest -q tests/test_surface_version_selection.py tests/test_agents_frontmatter.py
      tests/test_gemini_frontmatter_strip.py` → grün (Dedup-Guard darf den vorbestehenden
      Gemini-/Projekt-Fall nicht brechen).
- [ ] Step 4: `python3 scripts/sync.py --validate` → Exit 0, Zahlen wie V0 (AC-8-Vorstufe).
- [ ] Step 5: `code-reviewer` (req-Treue → Qualität) + `validator`-DoD; Findings beheben oder
      als Blocker melden.
- [ ] Step 6: Secret-Scan (`scripts/lib/secrets.py::scan_for_secrets`) gegen den staged Diff.
- [ ] Step 7: Push `git push -u origin fix/opencode-v2-frontmatter-2026-12-05`; PR-1 anlegen —
      Body: Zusammenfassung, `**Spec:** docs/specs/2026-12-05-opencode-v2-frontmatter-spec.md`,
      Plan-Pfad, `Refs #1464`, Delta 5 Dateien, V0-`--check`-Summary wörtlich,
      „render-neutral: byte-identical `--check`", AC-7-AST-Beleg, R4-Hinweis.
- [ ] Step 8: CI/Review abwarten; **rot ⇒ genau ein Fix-Versuch**, danach STOP + Meldung.
- [ ] Step 9: Merge nach dem **Merge-Mechanik**-Abschnitt (REST-API, nicht `gh pr merge` aus dem
      Head-Checkout); danach `git fetch` + HEAD/`origin/main` im Worktree verifizieren.

**Akzeptanz:** PR-1 gemergt als echter Merge-Commit; `--check` byte-identisch belegt; AC-7
belegt; kein Render-/Hash-Diff.

---

## Phase PR-2 — Aktivieren, Rebaseline, Shape pinnen (L, 14 Dateien)

Startbedingung: PR-1 gemergt, Worktree auf dem neuen `main`-Stand (oder Branch neu aufgesetzt
und PR-2 als eigener Branch/PR). AC-1 wird jetzt von „Key existiert, Liste leer" auf die
fünf-Elemente-Liste verschärft.

### Task 6: Shape-Test `test_opencode_v2_frontmatter_shape.py` (zuerst rot)

**Files:** Create `tests/test_opencode_v2_frontmatter_shape.py`, Modify
`tests/test_surface_version_selection.py` (AC-1-Verschärfung).
**Agent:** developer
**Depends on:** 5

**Interfaces:** Produces: in-process Renderer-Helfer `_render_all(surface: str) -> dict[str, str]`
(Template-Pfad → gerenderter Text) über
`load_providers_config(_REPO_ROOT, {"provider-options": {"Opencode": {"surface-version": surface}}})`
+ `transform_agent_content_for_provider` (**kein Subprozess**, N8); Tests
`test_v2_frontmatter_carries_no_bookkeeping_keys` (AC-4),
`test_v2_body_has_exactly_one_provenance_line` (AC-5),
`test_v1_render_is_byte_frozen` (AC-6),
`test_provenance_readers_accept_v2_renders` (AC-15),
`test_project_strip_channel_heals_double_comment_on_v2` (AC-19),
`test_v1_double_comment_is_frozen` (AC-19-Negativ-Pin),
`test_multiline_hint_yields_single_line_comment` (R8). Consumes: `transform_agent_content_for_provider`,
`load_providers_config`, `agents/1-generic/*.md`, `agents/2-platform/*.md`,
`lib.agent_sync._agent_has_provenance` / `_agent_provenance_is_external_skill`, V0-Protokoll
(v1-sha256, 45-Rollen-Menge).

- [ ] Step 1: `_render_all(surface)` schreiben: alle Templates aus `agents/1-generic` und
      `agents/2-platform` (gleiche Auswahl wie der echte Sync, Rolle = Dateiname ohne Suffix)
      durch `transform_agent_content_for_provider` rendern; Registry je Surface einmal laden
      (module-scoped Fixture). Kein `sync --init`, kein Rebaseline-Abhängigkeit.
- [ ] Step 2 (**rot zuerst**): AC-4 — für jede Datei Frontmatter parsen; Assert: keiner der
      verbotenen Keys (`version`, `generated-from`, `prompt_mode`, `based-on`, `hint`,
      `permission`, `tools`, `temperature`, `top_p`, `disable`, `maxSteps`, `subagent`, `prompt`,
      `subagent_depth`, `system`) vorhanden; Key-Menge ⊆
      `{name, description, mode, model, permissions, steps, hidden, color, disabled, request}`
      (11 dokumentierte V2-Keys **minus** `system`, plus `name`; `system` zusätzlich explizit als
      absent gepinnt, N5). Hinweis im Testdocstring: `variant` ist bewusst **nicht** in der
      Verbotenen-Liste (nur `#`-Suffix, `provider_transform.py:1483-1487`).
- [ ] Step 3 (**rot zuerst**): AC-5 — je Datei: **genau eine** Zeile beginnt mit
      `<!-- agent-meta-provenance:` (F1/N1-Pin); sie endet mit `-->`, enthält `version=` und
      `generated-from=`; `hint=`/`based-on=` genau dann, wenn das Template den Key trägt;
      `prompt_mode=` genau bei den Rollen, deren Template `prompt_mode` führt (dynamisch aus dem
      Template-Frontmatter abgeleitet, V0 zählt 45/58); die Zeile steht vor der ersten
      Body-Zeile.
- [ ] Step 4 (**rot zuerst**): AC-6 — v1-Render (`surface: "v1"`) des `orchestrator`-Templates
      gegen die in V0 notierte sha256 pinnen (Konstante im Test mit Kommentar
      `base-commit ea1fb9c5`) ⇒ byte-identisch.
- [ ] Step 5 (**rot zuerst**): AC-15 — `_agent_has_provenance` ist `True` für **alle**
      v2-Renders; ein External-Skill-Wrapper-Fixture liefert
      `_agent_provenance_is_external_skill(wrapper_text) is True` (Vorbild
      `tests/test_gemini_provenance_readers.py:87-100`).
- [ ] Step 6 (**rot zuerst**, AC-19 v2-Pin): Fixture mit `surface-version: v2` **und**
      Projekt `provider-options.Opencode.frontmatter-strip-fields:
      [version, prompt_mode, generated-from]`; Assert: **genau eine** Kommentarzeile, alle drei
      Werte enthalten.
- [ ] Step 7 (**rot zuerst**, AC-19-Negativ, **Pflicht**): `test_v1_double_comment_is_frozen`
      rendert dieselbe Fixture mit `surface-version: v1`; Assert: **genau zwei** Zeilen mit dem
      Präfix, in unveränderter Reihenfolge (der v1-Builder `provider_transform.py:1200-1216`
      behält den Doppelkommentar, E13). Der Testname und der Docstring sagen ausdrücklich
      „v1 behaviour is UNCHANGED, including the double comment" — er darf **nicht** über den
      v2-Pfad laufen und darf nicht mit `skipif`/`xfail` entschärft werden.
- [ ] Step 8 (**rot zuerst**, R8 mit Fixture): `test_multiline_hint_yields_single_line_comment`
      rendert ein Fixture-Template mit `hint: |` über **zwei** Folgezeilen (Vorbild der zwei
      echten Block-Skalare `agents/1-generic/se-developer.md:5` und
      `agents/1-generic/se-junior-developer.md:5`); Assert: **eine** Kommentarzeile,
      `endswith("-->")`, `hint=` in derselben Zeile, Anzahl Zeilen mit
      `<!-- agent-meta-provenance:` == 1. Der Test schlägt an einem mehrzeiligen Kommentar fehl —
      das ist der Zweck (kein `xfail`, kein `skip`).
- [ ] Step 9 (**rot zuerst**): AC-1 verschärfen — in `tests/test_surface_version_selection.py`
      den T2-Test auf `== {"v2": ["version", "hint", "prompt_mode", "generated-from", "based-on"]}`
      umstellen (Reihenfolge gepinnt).
- [ ] Step 10: `python -m pytest -q tests/test_opencode_v2_frontmatter_shape.py
      tests/test_surface_version_selection.py -k "provenance or multiline or frozen or strict"`
      → **rot**; Rot-Beleg notieren (Frontmatter trägt noch `version`/`prompt_mode`/
      `generated-from`, null Kommentarzeilen, AC-1-Liste leer).

**Akzeptanz:** sieben Tests (AC-4/5/6/15/19×2, R8) + verschärfter AC-1 geschrieben und **rot**
beobachtet; kein Produktionscode geändert.

---

### Task 7: Fünf Keys aktivieren + Rebaseline der getrackten Render-Zeugen

**Files:** Modify `config/ai-providers.yaml`, Modify `.meta-config/generated-file-hashes.json`,
Modify `.meta-config/rebaseline-log.jsonl` (falls getrackt, V0 Schritt 5), Modify
`tests/fixtures/topology-golden/orchestrator.derived-primary.opencode.md`, Modify
`tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.opencode.md`.
**Agent:** developer
**Depends on:** 6

**Interfaces:** Produces: `surface-provenance-strip-fields: {v2: [version, hint, prompt_mode,
generated-from, based-on]}` (IC-1 final); neu gerenderte `.opencode/agents/*.md` mit genau einer
Provenance-Zeile; rebaselinede Goldens/Hashes. Consumes: `scripts/rebaseline.py`
(`--reason`, `--expect`, `--base`, `--check-only`), `scripts/sync.py --write`.

- [ ] Step 1: `config/ai-providers.yaml`: `v2: []` → `v2: [version, hint, prompt_mode,
      generated-from, based-on]` (Reihenfolge exakt wie IC-1/AC-1).
- [ ] Step 2: `python -m pytest -q tests/test_opencode_v2_frontmatter_shape.py` → grün
      (in-process, ohne Rebaseline); `python3 scripts/sync.py --check` → jetzt **rot**
      (Render-Delta erwartet) — Ausgabe zeigt genau die erwarteten Pfade.
- [ ] Step 3: `python3 scripts/rebaseline.py --base ea1fb9c5a6adf32fd2e6f5ec80a3fcaa7b5255ae
      --reason "#1464 opencode v2 frontmatter provenance strip" --check-only` → Diff-Gate
      prüfen: **nur** `.opencode/agents/*` (gitignored), `generated-file-hashes.json`, die zwei
      Goldens, `rebaseline-log.jsonl`; **nicht** `.claude/`, `.gemini/`, `.mammouth/`,
      `ac01-baseline/hashes.json`, `context-hashes.json` (AC-10, E27).
- [ ] Step 4: Schreibmodus: `python3 scripts/rebaseline.py --base ea1fb9c5… --reason "…"
      --expect .meta-config/generated-file-hashes.json --expect '.meta-config/rebaseline-log.jsonl'
      --expect 'tests/fixtures/topology-golden/*.opencode.md'` (Globs an den gemessenen Diff aus
      Step 3 anpassen, nicht raten).
- [ ] Step 5: Goldens gegenlesen: beide `*.opencode.md` haben `version`/`prompt_mode`/
      `generated-from` **nicht** mehr im Frontmatter, dafür **eine** Kommentarzeile mit allen
      Werten, Body sonst unverändert (das Golden pinnte `8.11.1`, der Render `8.12.6` — die
      Versionsdifferenz wandert in den Kommentar, E28).
- [ ] Step 6: `python3 scripts/sync.py --check` → Exit 0; `python -m pytest -q
      tests/test_surface_version_selection.py` → grün (AC-1 scharf).
- [ ] Step 7: Commit `feat(providers): move opencode v2 bookkeeping into provenance comment`.

**Akzeptanz:** AC-1 (fünf Keys), AC-10 (Rebaseline-Delta nur auf den erwarteten Pfaden),
AC-14-Vorstufe (Goldens neu gepinnt) grün; `--check` Exit 0.

---

### Task 8: Topology-Tests — `_body_diff` maskiert die Provenance-Pins

**Files:** Modify `tests/test_orchestrator_topology_docs.py`, Modify
`tests/test_orchestrator_topology_effective_flags.py`.
**Agent:** developer
**Depends on:** 7

**Interfaces:** Produces: `_body_diff` (`:1196-1209`) ruft eine Maskierung analog
`_provenance_pins` (`effective_flags:502-518`) auf, sodass `len(diff) == 2` (`:1236`) wieder
gilt; `_VOLATILE_FRONTMATTER_KEYS` (`:357`) **unverändert**. Consumes:
`_split_frontmatter`, `_PROVENANCE_LINE_PREFIX` (`:499`),
`_frontmatter_delta` (`:533`).

- [ ] Step 1 (**rot zuerst**): `python -m pytest -q tests/test_orchestrator_topology_docs.py
      tests/test_orchestrator_topology_effective_flags.py` → **rot** mit
      `len(diff) == 4` (Golden 8.11.1 vs. Render 8.12.6, jetzt zusätzlich in der
      Kommentarzeile). Rot-Beleg notieren.
- [ ] Step 2: `_body_diff` erweitert: vor dem `difflib.unified_diff` die Provenance-Zeile
      **beidseitig** maskieren (`version=…`/`generated-from=…` → `<PIN>`), nur auf Zeilen mit
      `<!-- agent-meta-provenance:` — dieselbe Semantik wie `_provenance_pins`; die
      Maskierung wird als kleiner lokaler Helfer dupliziert oder importiert (kein Cross-Test-
      Import, wenn die Datei keinen Export anbietet — dann lokale Kopie mit Verweis im
      Docstring).
- [ ] Step 3: `_VOLATILE_FRONTMATTER_KEYS` (`:357`) **nicht** ändern;
      `keys == list(_VOLATILE_FRONTMATTER_KEYS)` (`:540`) muss weiter greifen, weil `version`/`generated-from` jetzt **nur** noch im Kommentar
      stehen und `_provenance_pins` sie weiterhin maskiert.
- [ ] Step 4: `python -m pytest -q tests/test_orchestrator_topology_docs.py
      tests/test_orchestrator_topology_effective_flags.py` → grün.
- [ ] Step 5: Commit `test(topology): mask provenance pins in body diff`.

**Akzeptanz:** AC-14 grün; `_VOLATILE_FRONTMATTER_KEYS` byte-gleich (N3); Goldens unverändert
gegenüber T7.

---

### Task 9: AC-D1-Liste + Byte-Contract `_strip_bookkeeping(provider)`

**Files:** Modify `tests/test_opencode_v2_surface.py`, Modify
`tests/test_opencode_dispatch_form_1344.py`.
**Agent:** developer
**Depends on:** 8

**Interfaces:** Produces: `test_ac_d1_v2_artifact_has_permissions_list_and_no_legacy_keys`
prüft zusätzlich `version`, `generated-from`, `prompt_mode`, `based-on`, `hint`
(`:4011-4015`); `_strip_gemini_bookkeeping` → `_strip_bookkeeping(provider)` mit
`Opencode` im selben Zweig wie `Gemini` (`:298-340`), alle anderen Provider byte-exakt.
Consumes: `_render_opencode_v2` (`:3976-3981`), `_frontmatter_of`,
`_GEMINI_STRIPPED_FM_KEYS` (`:308`), `_normalize`.

- [ ] Step 1 (**rot zuerst**): `test_opencode_v2_surface.py`: Helfer `_render_opencode_v2`
      (`:3976-3981`) um einen `strip_fields`-Parameter erweitern, der **per Default** aus der
      Registry kommt (`load_providers_config(_REPO_ROOT)["Opencode"]["frontmatter_strip_fields"]`,
      aufgelöst über `resolve_frontmatter_strip_fields`); den `for legacy in` -Tupel
      (`:4011-4014`, heute `permission`, `tools`, `maxSteps`, `subagent_depth`, `system`,
      `temperature`, `max_tokens`, `top_p`) um `version`, `generated-from`, `prompt_mode`,
      `based-on`, `hint` erweitern.
      `python -m pytest -q tests/test_opencode_v2_surface.py -k ac_d1` → **rot** (der heutige
      Registry-Stand liefert keine fünf Strip-Keys ⇒ `version` steht noch im Frontmatter).
      Rot-Beleg wörtlich notieren.
- [ ] Step 2: `test_opencode_dispatch_form_1344.py`: `_GEMINI_STRIPPED_FM_KEYS` in
      `_STRIPPED_FM_KEYS` umbenennen (gleiche fünf Keys), `_strip_gemini_bookkeeping` →
      `_strip_bookkeeping(rendered, provider)`; der Aufrufer normalisiert `Opencode` wie
      `Gemini`, alle anderen bleiben byte-exakt (`:327-340`).
- [ ] Step 3: `python -m pytest -q tests/test_opencode_v2_surface.py
      tests/test_opencode_dispatch_form_1344.py` → grün.
- [ ] Step 4: Commit `test(opencode): pin v2 shape and byte contract`.

**Akzeptanz:** AC-12/.13 grün; kein Provider außer `Gemini`/`Opencode` normalisiert.

---

### Task 10: AC-19 end-to-end in `test_agents_frontmatter.py`

**Files:** Modify `tests/test_agents_frontmatter.py`.
**Agent:** developer
**Depends on:** 9

**Interfaces:** Produces:
`test_transform_agent_content_reads_strip_fields_from_project_provider_options`
(`:161-182`) assertet **genau eine** Kommentarzeile statt nur „enthält einen Kommentar";
zusätzlich v2-Pin (`provider-options.Opencode.surface-version: v2`) im Fixture. Consumes:
`transform_agent_content_for_provider`, `_opencode_sample_content`, `SyncLog`.

- [ ] Step 1 (**rot zuerst**): Fixture um `surface-version: v2` ergänzen und Assertion
      verschärfen: `content.count("<!-- agent-meta-provenance:") == 1` plus
      `version=`/`prompt_mode=`/`generated-from=` in **derselben** Zeile. Rot-Beleg: ohne v2
      (heute) entstehen zwei Zeilen — diesen Zustand einmal beobachten, dann pinnen.
- [ ] Step 2: `python -m pytest -q tests/test_agents_frontmatter.py -k
      project_provider_options` → grün nach T7/T4.
- [ ] Step 3: Sicherstellen, dass `test_existing_strip_channel_provenance_is_byte_identical`
      (`:334`) und `test_existing_strip_channel_provenance_unchanged_by_new_default` (`:416`)
      unverändert grün sind (v1/Default-Pfad byte-frozen).
- [ ] Step 4: Commit `test(frontmatter): pin single provenance line for project strip channel`.

**Akzeptanz:** AC-19 e2e grün mit **einer** Zeile; beide Bestands-Byte-Pins unverändert.

---

### Task 11: Doku — ADR 0008, `multi-provider.md`, CHANGELOG

**Files:** Create `docs/adr/0008-opencode-v2-frontmatter-provenance.md`, Modify
`docs/providers/multi-provider.md`, Modify `CHANGELOG.md`.
**Agent:** developer (Doku-Rolle `technical-writer` zulässig, aber nicht nötig)
**Depends on:** 10

**Interfaces:** Produces: ADR mit Status `Accepted`, Datum `2026-12-05`, Bezug `#1464`, den zwei
Kanälen (Tabelle wie ADR 0004 `:11-17`), der surface-scoped Map, dem Guard und der
`prompt_mode`-Einordnung (ADR-2); `multi-provider.md`-Abschnitt zum neuen surface-scoped Kanal;
CHANGELOG-Eintrag unter `[Unreleased]`. Consumes: ADR 0004 als Formvorbild, IC-1/IC-2,
Risiken R5/R7.

- [ ] Step 1: `docs/adr/0008-opencode-v2-frontmatter-provenance.md` anlegen: Kontext
      (Render-Union, drei Präzisierungen), Optionen (Union-only / Builder-vorbeiführen /
      Union+Guard), Entscheidung (Union+Guard, surface-scoped), Konsequenzen (v1 frozen, neue
      Render-Shape, Dokumentationslücke R5), Bezug `#1464` + Spec-Pfad.
- [ ] Step 2: `docs/providers/multi-provider.md` im Opencode-Abschnitt: neuer surface-scoped
      Kanal `surface-provenance-strip-fields` (Name, Wirkung, v1 bleibt unberührt, Werte leben im
      Provenance-Kommentar).
- [ ] Step 3: `CHANGELOG.md` unter `[Unreleased]` → `### Changed`: fünf Keys verlassen das
      OpenCode-v2-Frontmatter, neuer Fundort ist der `<!-- agent-meta-provenance: … -->`-Kommentar,
      v1-Konsumenten sind **nicht** betroffen (AC-21).
- [ ] Step 4: Commit `docs(adr): document opencode v2 provenance strip channel`.

**Akzeptanz:** AC-20/.21 erfüllt (Datei existiert, ADR Accepted, CHANGELOG nennt Keys, Fundort
und v1-Aussage).

---

### Task 12: PR-2-Gates

**Files:** Read-only.
**Agent:** tester (Gates), `code-reviewer`, `validator`
**Depends on:** 11

**Interfaces:** Produces: Gate-Protokoll für den PR-2-Body. Consumes: alle Testdateien,
`scripts/sync.py`, `scripts/consistency-check.py`.

- [ ] Step 1: AC-8: `python3 scripts/sync.py --validate` → Exit 0, `0`
      `foreign-frontmatter-key`, `0` `frontmatter.*`; `hooks.unknown-tool-name`-Zahl
      **unverändert** gegenüber V0.
- [ ] Step 2: AC-9: `git diff ea1fb9c5 -- config/ai-providers.yaml` zeigt **keine** Änderung an
      `validate-allowed-keys`/`allowed-fields`; Render-Menge ⊆ beide Listen (Kommando-Ausgabe in
      den Body).
- [ ] Step 3: AC-10: `git diff --name-only ea1fb9c5` → ausschließlich die PR-2-Dateien; kein
      `.opencode/**`, kein `ac01-baseline/hashes.json`, kein `context-hashes.json`, kein
      `.claude/**`, `.gemini/**`, `.mammouth/**`.
- [ ] Step 4: AC-11: `python -m pytest -q tests/test_ac01_render_identity.py
      tests/test_opencode_v2_surface.py::test_fixture_tree_digests_consistent` → grün **ohne**
      Rebaseline (ac01 rendert v1, E27).
- [ ] Step 5: AC-12/.13/.14: `python -m pytest -q tests/test_opencode_dispatch_form_1344.py
      tests/test_opencode_v2_surface.py tests/test_opencode_v2_frontmatter_shape.py
      tests/test_surface_version_selection.py tests/test_orchestrator_topology_docs.py
      tests/test_orchestrator_topology_effective_flags.py tests/test_agents_frontmatter.py` → grün.
- [ ] Step 6: AC-18: Fixture-Projekt mit `surface-version: v1` ohne Overrides: `sync --init` +
      `--validate` → Exit 0, `version`/`prompt_mode` stehen unverändert im Frontmatter
      (Kommando-Ausgabe im Body).
- [ ] Step 7: `python3 scripts/consistency-check.py --changed` → Exit 0.
- [ ] Step 8: `code-reviewer` + `validator`-DoD; Findings beheben oder als Blocker melden.
- [ ] Step 9: Secret-Scan gegen den staged Diff.

**Akzeptanz:** AC-8/.9/.10/.11/.12/.13/.14/.18 grün mit wörtlichen Zahlen im Body.

---

### Task 13: PR-2 anlegen, mergen, Issue schließen

**Files:** Read-only; PR-Anlage.
**Agent:** `git`
**Depends on:** 12

**Interfaces:** Produces: gemergter PR-2, `origin/main`-Nachweis, #1464 geschlossen. Consumes:
Branch/Worktree `.tmp/worktrees/1464`.

- [ ] Step 1: Commit-Finalisierung (falls T7–T11 mehrere Commits ergaben: unverändert lassen,
      kein Squash); Push.
- [ ] Step 2: PR-2 anlegen — Body: `**Spec:** …`, Plan-Pfad, `Closes #1464`, Delta-Liste
      (14 Dateien + die zwei mit PR-1 geteilten), `--validate`/`--check`-Zahlen, Hinweis
      „v1 byte-frozen (AC-6/18)", R5-Dokumentationsgrenze, Rebaseline-Reason.
- [ ] Step 3: CI abwarten; **rot ⇒ genau ein Fix-Versuch**, danach STOP + Meldung.
- [ ] Step 4: Merge nach dem **Merge-Mechanik**-Abschnitt; HEAD/`origin/main` sofort
      reverifizieren.
- [ ] Step 5: Issue #1464 mit Merge-Commit-SHA als Kommentar schließen (via `Closes`-Trailer
      oder manuell).

**Akzeptanz:** PR-2 gemergt als echter Merge-Commit; `origin/main` enthält den SHA; #1464
geschlossen.

---

## Merge-Mechanik (verbindlich, nach zwei Cross-Track-Vorfällen)

1. **Nie** `gh pr merge` aus dem Head-Checkout, während der Checkout auf dem PR-Branch steht —
   der Branch-Delete/Checkout-Wechsel läuft sonst gegen den noch aktiven Worktree.
2. Bevorzugt der **REST-API-Merge** (kein lokaler Checkout-Eingriff):
   ```
   gh api -X PUT repos/Popoboxxo/agent-meta/pulls/<N>/merge \
     -f merge_method=merge -f commit_title="<type>: <subject> (#<N>)"
   ```
3. Wird `gh pr merge` doch genutzt, dann **nur** mit `--delete-branch=false`, und **unmittelbar
   danach** `git fetch origin` + `git rev-parse HEAD origin/main` im Worktree reverifizieren.
4. **Alle** `git`/`gh`-Aufrufe laufen in `.tmp/worktrees/1464` — **nie** im Haupt-Checkout
   `/home/hermes/repos/agent-meta` (dort sind andere Tracks dirty).
5. Kein Squash/Rebase/Force; echter Merge-Commit (Konvention aus #1429).
6. Nach dem Merge: Worktree-HEAD gegen `origin/main` prüfen; erst danach PR-2 starten. Bei
   Abweichung (fremder Merge dazwischen) Branch neu aufsetzen, nicht weiterarbeiten.

## Risiken (aus der Spec, mit Plan-Mitigation je Phase)

| Risiko | Wirkung | Mitigation PR-1 | Mitigation PR-2 | Abbruch-Trigger |
|---|---|---|---|---|
| **R1** Shape-Pin blockiert künftige Keys (gewollt) | neuer Key ⇒ roter Test | — | Fix-Hinweis im Testdocstring nennt S1 + `validate-allowed-keys` | Test rot ohne benannten Grund ⇒ Test zu streng, nicht Key lockern |
| **R2** Rebaseline-Drift | Hash-Store + 2 Goldens + 2 Testdateien driften | `--check` byte-identisch als Gegenprobe | ein Store (`rebaseline.py:179-180`), Goldens per Hand nachgeprüft (T7 Step 5) | Diff außerhalb der AC-10-Liste ⇒ STOP |
| **R3** Surface-Leak | Map wird auch für v1 aufgelöst ⇒ Freeze bricht | AC-3-Test (v1-No-op) | AC-6 + AC-18 | v1-Render ändert sich ⇒ Branch neu |
| **R4** Reihenfolge-Falle im Resolver | Einschub nach `model-patterns`-`continue` ⇒ Union läuft nie | AC-2 prüft Wirkung, Einschub vor `:235` | — | AC-2 rot trotz Code ⇒ Anker prüfen |
| **R5** Doku-Lücke (S1/S2 schweigen) | Konsument verliert `version:` still | — | AC-21 + ADR 0008 | — (akzeptierte Grenze) |
| **R6** Reader-Pfade | `foreign-frontmatter-key` könnte neue Findings erzeugen | `--validate` Exit 0 | AC-8: 0 Findings, Template-Checks scannen nur `agents/` | neues Finding ⇒ Allowlist **nicht** ändern, Ursache suchen |
| **R7** `prompt_mode`-Einordnung | Interpretation, nicht Doku | — | ADR 0008 (ADR-2) dokumentiert die Herleitung aus E4 | — |
| **R8** Mehrzeilige Werte (`hint: \|`) | mehrzeiliger Kommentar bricht AC-5(b), Folgezeilen gelten als Body | Einzeiler-Normalisierung in der Guard-Funktion (T4), Unit-Test | Shape-Test `test_multiline_hint_yields_single_line_comment` (T6 Step 8) | Test grün ohne Normalisierung ⇒ Test prüft nicht, was er behauptet |
| **R9** Zwei-Konsumenten-Schnittstelle | jeder neue Strip-Key erzeugt Doppelkommentar | Guard deckt Union **und** Projekt-Kanal (T4) | AC-5(a) + AC-19 (v2) + v1-Negativ-Pin | zwei Kommentarzeilen in irgendeinem Render ⇒ Guard greift nicht |

## Self-Review

- **AC-Abdeckung:** AC-1*→T2, AC-1 scharf→T6/T7; AC-2/3/16→T3; AC-7→T4 (Umfang) + T5 (AST-Beleg);
  AC-4/5/6/15→T6; AC-10→T7 + T12; AC-14→T7 (Goldens) + T8; AC-12/13→T9; AC-19→T6 (v2 + v1-Negativ)
  + T10 (e2e); AC-8/9/11/18→T12; AC-17→T2 + T1 (Fehlerbeleg); AC-20/21→T11. Jedes AC hat einen
  Task, einen benannten Test oder ein benanntes Kommando.
- **Rollen:** T1–T4, T6–T11 `developer` (in `allowed_agents` der `implement`-Stage), T5/T12
  `tester` (Gate) + `code-reviewer`/`validator`, T13 `git`. Kein Task ohne Agent.
- **Ownership:** PR-1 berührt 5 Dateien, PR-2 14 (+2 mit PR-1 geteilt: `config/ai-providers.yaml`,
  `tests/test_surface_version_selection.py` — verschiedene Zeilen, Split-Punkt). Innerhalb jeder
  Phase strikt seriell, **keine** Parallelgruppe ⇒ keine Overlap-Prüfung nötig, aber
  `check_plan_file_overlap` läuft trotzdem.
- **Interfaces:** jeder Task nennt Produces/Consumes mit Datei, Symbol, Signatur.
- **Rot-Belege:** T2 Step 3, T3 Step 4, T4 Step 3, T6 Step 10, T8 Step 1, T9 Step 1, T10 Step 1 —
  jeweils beobachtet, nicht angenommen.
- **Keine Platzhalter:** jede Datei, jeder Key, jeder Testname, jede Commit-Message ausgeschrieben;
  `...` kommt nur in zitierten Spec-Fragmenten (Render-Shape) vor.
- **`pipeline_stages`:** `implement: 2` ist **int** (`pipelines.parse_plan_ref` castet `int(v)`) und
  verweist auf Task 2 (erster Implementierungs-Task, `developer`). T3–T5 sind serielle
  PR-1-Nachfolger, T6–T13 laufen erst nach dem Merge (zweite Phase, eigener PR).
- **Traceability:** `**Spec:**`-Pfad (Validator prüft `(project_root / ref).exists()`,
  `consistency/spec_plan.py:409-431`) + `spec-id` im Frontmatter und im Kopf.
- **Zähl-Abweichung (dokumentiert, nicht still):** die Spec nennt 18 getrackte Dateien und
  „PR-1 5 / PR-2 14". Beide PRs berühren `config/ai-providers.yaml` (Split-Punkt, in der Spec
  ausdrücklich als keine Doppelzählung markiert). Dasselbe gilt für
  `tests/test_surface_version_selection.py`: PR-1 pinnt `{"v2": []}`, PR-2 verschärft auf die
  fünf Keys (AC-1 „in PR-1 zunächst …, in PR-2 verschärft"). Damit berührt PR-2 **15** Dateien,
  **gezählt** bleiben es 14 (Split-Punkt). Wird `.meta-config/rebaseline-log.jsonl` nicht
  getrackt (V0 Schritt 5), sinkt PR-2 auf 14 berührte / 13 gezählte Dateien.

## Trace

| Feld | Wert |
|---|---|
| Spec | docs/specs/2026-12-05-opencode-v2-frontmatter-spec.md (Rev. 1.4, APPROVED; Abschnitte V0, IC-1 bis IC-5, AC-1 bis AC-21, R1 bis R9) |
| Spec-ID | `SPEC-opencode-v2-frontmatter-2026-12-05` |
| Plan | docs/plans/2026-12-05-opencode-v2-frontmatter-plan.md |
| Basis | `ea1fb9c5a6adf32fd2e6f5ec80a3fcaa7b5255ae` (`main`, Worktree `.tmp/worktrees/1464`) |
| Branch | `fix/opencode-v2-frontmatter-2026-12-05` |
| Issue | #1464 |
| PRs | PR-1 (M, 5 Dateien, render-neutral) → PR-2 (L, 14 Dateien) |
| Kanäle | `surface-provenance-strip-fields` → `frontmatter_strip_fields` (Union) + Guard im v2-Builder |
| Kein Diff | `scripts/lib/frontmatter.py`, `resolve_frontmatter_strip_fields`, beide Allowlists, `config/project-config.schema.json`, v1-/Claude-/Gemini-/Mammouth-Renders |
