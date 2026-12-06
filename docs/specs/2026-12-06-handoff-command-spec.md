# `/handoff` — resumable Session-Prompt erzeugen — Spec

> Status: APPROVED (2026-12-06)
> **Rev. 1.2 (2026-12-06):** Review-Runde 2 — 1 verbleibender Blocker behoben
> (die `--expect-key`-Globs deckten Copilots und Continues Managed-Index-Namen
> nicht ab, was Exit 3 + Rollback ergeben hätte). Ergänzt: R6
> (`--check-only` ist für die `generated-file-hashes.json`-Keys blind, #1475).
> **Rev. 1.1 (2026-12-06):** Review-Runde 1 eingearbeitet — 2 Blocker
> (Rebaseline-Diff-Gate lehnt `commands/**` ab; Provider-Zahl 7 statt 8, 14
> Keys werden *modifiziert* nicht hinzugefügt), 3 Major (`CHANGELOG`-Pflicht,
> Pfad-Literale statt Klassen-Variablen, Delegations-Widerspruch), 3 Minor,
> 2 Info, 4 Faktenfehler.
> **Issue:** #1405 (feat(commands): handoff command).
> **Batch:** 2026-12-06, PR-4 von 4 (einziger PR mit Rebaseline).
> **spec-id:** `SPEC-handoff-command-2026-12-06`
> **Basis:** `main` @ `2c595183d0675e47ad09d8c0e88be3207a055163`.
> **Ablage:** Entwurf vorerst unter `.tmp/specs/`; vor der Plan-Erstellung nach
> `docs/specs/2026-12-06-handoff-command-spec.md` (matcht `_SPEC_RE`,
> `scripts/lib/consistency/spec_plan.py:51`).

## Problem

In langen Sessions wird der Übergabekontext ad hoc zusammengeschrieben: offene
Branches, pendente PRs, laufende Issues, bindende Plan-/Spec-Revision,
verbleibende Tasks und die Framework-Pflichten des nächsten Agenten.

Am HEAD gibt es zwei benachbarte, aber unpassende Werkzeuge:

| Werkzeug | Beleg | Warum nicht ausreichend |
|---|---|---|
| `/checkpoint` | `commands/1-generic/checkpoint.md:1-13` | verwaltet **Orchestrator**-Checkpoints in `.meta-viz/`; kein lesbarer Prompt für einen frischen Agenten |
| `session-conclusion` | `rules/1-generic/session-conclusion.md` | fasst **abgeschlossene** Arbeit zusammen, nicht offenen Zustand |

## Ziel

Ein neuer generischer Slash-Command `/handoff`, der read-only den echten
Arbeitszustand serialisiert und **einen** kopierbaren Markdown-Block liefert,
der `AGENTS.md`, `rules/` und Skills **referenziert** statt sie zu duplizieren.

## Nicht-Ziele

- Kein automatisches Posten (PR-Kommentar, Issue) — Issue-Out-of-Scope.
- Keine Persistenz außerhalb der `scratch`-Klasse (siehe Q1).
- **Kein Agenten-Aufruf.** Der Command ist prompt-only: `allowed-tools` ohne
  `Agent`, kein `requires_roles`. Begründung: der Handoff ist eine
  Zustands-Serialisierung, keine redaktionelle Aufgabe; `documenter` würde eine
  zweite Deutungsebene einführen und den Block nicht deterministisch machen.
  (Damit ist der Widerspruch aus Review MAJOR-3 aufgelöst.)
- Kein Ersatz von `/checkpoint`.
- Keine neue Rolle, kein neuer Agent.
- Keine Änderung an `rules/1-generic/session-conclusion.md`.
- Kein Schreiben in `.meta-viz/` (dort liegt Checkpoint-State; `.meta-viz/handoffs/**`
  ist zudem `legacy[]`, `config/artifact-locations-presets.yaml:163`).

## Interface Contracts

### Neu: `commands/1-generic/handoff.md`

Frontmatter, konform zu `scripts/lib/consistency/commands.py:11-73`:

```yaml
---
description: Serialize the current working state into one resumable handoff prompt
allowed-tools: ["Bash", "Read", "Glob", "Grep", "Write"]
argument-hint: "[focus area or empty for full state]"
---
```

- `description` Pflicht (`:28-33`), `allowed-tools` **Liste** (String = ERROR,
  `:43-49`), `argument-hint` empfohlen (`:56-61`) und weil er `[` enthält,
  **muss** der Body `$ARGUMENTS` nennen (`:64-71`).
- Kein `requires_roles` — der Command startet keinen Agenten (Nicht-Ziel).

Body-Vertrag:

1. **Read-only.** Erlaubte Wirkung ist genau eine Datei in der `scratch`-Klasse,
   adressiert über die Klassen-Variable — **kein Pfad-Literal**
   (Review MAJOR-2; `rules/1-generic/artifact-locations.md:66-67`):
   `{{ARTIFACT_SCRATCH_DIR}}/handoff-<YYYY-MM-DD>.md`.
   Commands werden template-substituiert (`scripts/lib/commands.py:384-386`),
   die Variable ist verfügbar (`scripts/lib/standalone.py:337-348`). Das hält
   bei abweichendem `classes.scratch.path` und beim `docs-only`-Preset, wo
   `scratch` **keinen** Pfad hat (`config/artifact-locations-presets.yaml:239-244`).
   Keine Branches, keine Commits, kein `git push`.
2. **Sechs Sektionen in fester Reihenfolge:** `## Repo state`,
   `## Work state`, `## Plan state`, `## Framework obligations`,
   `## Next steps`, `## Gaps`.
3. **Referenzieren statt duplizieren:** `## Framework obligations` nennt Pfade
   (`AGENTS.md`, `rules/1-generic/*.md`, Skills) und **Trailer wörtlich**
   (`commit.trailers` müssen verbatim im Footer stehen).
   Plan-/Spec-Pfade ebenfalls als Klassen-Variablen
   (`{{ARTIFACT_PLANS_DIR}}`, `{{ARTIFACT_SPECS_DIR}}`), nicht als Literale.
4. **Gaps sind Pflicht:** fehlende Daten (kein `gh`, kein Netz, kein offener PR)
   werden benannt, nie geschätzt.
5. **Keine Secrets, keine absoluten Host-Pfade, keine fremden Repo-Slugs.**

### Neu: `tests/test_handoff_command.py`

Struktur-/Snapshot-Test über die **Command-Datei** (nicht über einen
Laufzeit-Output, der `gh`/Netz bräuchte):

- Frontmatter: `description` nicht leer, `allowed-tools` ist eine Liste,
  `argument-hint` vorhanden, Body enthält `$ARGUMENTS`, **kein** `Agent` in
  `allowed-tools` und **kein** `requires_roles`.
- Alle sechs Sektionsüberschriften in Soll-Reihenfolge.
- Body nutzt `{{ARTIFACT_SCRATCH_DIR}}`, enthält **kein** Literal `.tmp/`,
  `docs/plans/`, `docs/specs/`; verbietet `git push`/`commit`/`branch`.
- Body referenziert `AGENTS.md` und `rules/`.
- Kein absoluter Host-Pfad (`/home/`, `C:\\`, `/Users/`), kein `***`-Marker,
  kein fremder Repo-Slug.
- Listing in `docs/api/slash-commands.md`, `docs/guides/features/commands.md`,
  `README.md`.

### Geändert: Doku (fünf Stellen)

| Datei | Änderung | Erzwungen durch |
|---|---|---|
| `docs/api/slash-commands.md` | Zeile für `/handoff`, alphabetisch zwischen `/feedback` (`:18`) und `/merge` (`:19`) | Konvention (kein Set-Gate auf dieser Datei; `tests/test_release_checklist_texts.py:31-34` prüft nur zwei Namen) |
| `docs/guides/features/commands.md` | Zeile `\| \`/project:handoff\` \| … \|` im Block `## Verfügbare Framework-Commands` (`:183-210`), **vor** dem schließenden `---` | `tests/test_commands_docs_consistency.py:55-66` vergleicht die Menge exakt |
| `README.md:682` | „24 commands" → „25" | **kein** Test (verifiziert: `24 commands` genau 1 Treffer, kein `*.py`-Assert) — nur Konvention, aber AC-1405.6 pinnt sie |
| `README.md:684-688` | `/handoff` in die Aufzählung | dito |
| `CHANGELOG.md` `[Unreleased]` | Eintrag | **Pflicht:** `crossrefs.changelog-missing-entry` (`scripts/lib/consistency/crossrefs.py:151-190`, aufgerufen aus `scripts/consistency-check.py:310-313`); Change Checklist `rules/2-platform/agent-meta-conventions.md:86` (Review MAJOR-1) |
| `docs/howto/handoff.md` (neu) | Kurzanleitung | Konvention; `docs/howto/**` ist `unmanaged` (`config/artifact-locations-presets.yaml:167-175`) |

### Rebaseline — und warum der naive Aufruf scheitert

Ein neuer Command rendert in **sieben** Provider-Ablagen; `commands_dir`
existiert für sieben Provider (`config/ai-providers.yaml:41,322,454,671,770,861,1057`).
Codex und KimiCode schreiben `has_commands: false` mit dokumentierter
Begründung (`:975-981` Codex, `:1131-1137` KimiCode) und bekommen keinen
Command.

Wirkung auf `tests/fixtures/ac01-baseline/hashes.json` (1232 → 1239 Keys):

- **7 neue** Renders: `<P>/{.claude/commands|.continue/prompts|.github/prompts|.gemini/commands|.mammouth/commands|.opencode/commands|.zcode/commands}/handoff.<ext>`
- **7 modifizierte** Managed-Indizes — drei Namensformen: fünf Provider
  `<commands_dir>/.agent-meta-managed`, Copilot
  `.github/prompts/.agent-meta-managed` (`hashes.json:541`), Continue
  `.continue/prompts/.agent-meta-commands-managed`
  (`config/ai-providers.yaml:674`, `hashes.json:372`)
- **7 modifizierte** `<P>/.meta-config/generated-file-hashes.json`
  (Key-Set-Änderung; `_hash_file` reduziert auf sortierte Keys,
  `tests/test_ac01_render_identity.py:1366-1369`)
- **AC-T4-Digest ändert sich zwingend** (`tests/fixtures/ac01-baseline/`
  enthält nur `hashes.json`; `_fixture_tree_sha256` hasht Pfade + Bytes,
  `tests/test_opencode_v2_surface.py:5631-5643`).

**Der naive Aufruf `rebaseline.py --reason "#1405 …"` endet mit Exit 3 und
Rollback** (Review BLOCKER-1): `derive_expected_stems`
(`scripts/lib/rebaseline.py:191-208`) mappt nur `agents/`, `rules/`, `hooks/`,
`templates/` — `commands/` liefert keinen Stem, und `commands/` steht auch
nicht in `CLASS_ALLOWLIST` (`:178-189`). Jeder geänderte Key und jede neue
Pfad-Zeile wäre damit `unexpected file`/`unexpected key`
(`check_gate` `:230-244`, Aufruf `scripts/lib/rebaseline_pipeline.py:502-518`).

Zwei getrennte Filter greifen (`check_gate`, `scripts/lib/rebaseline.py:230-244`):

- **`--expect`** prüft **Datei-Pfade** aus `_changed_files`
  (`scripts/lib/rebaseline_pipeline.py:420-423`, Porcelain-Differenz gegen den
  Preflight-Baseline). `CLASS_ALLOWLIST` (`scripts/lib/rebaseline.py:178-189`)
  deckt `tests/fixtures/ac01-baseline/hashes.json`,
  `tests/test_opencode_v2_surface.py` und
  `.meta-config/generated-file-hashes.json` bereits ab — **nicht** aber die
  neue Command-Datei und **nicht** die Doku.
- **`--expect-key`** prüft **Hash-Keys** (`_changed_keys`, `:426-438`); diese
  sind die Render-Pfade wie `.claude/commands/handoff.md`.

Deshalb **zwei Läufe in fester Reihenfolge**:

**Lauf 1 — nur der Command + Rebaseline.** Arbeitsbaum enthält ausschließlich
`commands/1-generic/handoff.md` (keine Doku, kein CHANGELOG), damit der
Datei-Filter eng bleibt:

```
python3 scripts/rebaseline.py --dry-run \
  --expect 'commands/1-generic/handoff.md' \
  --expect-key '*commands/handoff.*' \
  --expect-key '*prompts/handoff.*' \
  --expect-key '*/commands/.agent-meta-managed' \
  --expect-key '*/prompts/.agent-meta-managed' \
  --expect-key '*/prompts/.agent-meta-commands-managed' \
  --expect-key '*/.meta-config/generated-file-hashes.json'
```

Dann derselbe Aufruf ohne `--dry-run`, plus `--reason "#1405 add /handoff command"`.

**Warum drei Index-Globs** (Review Runde 2, `check_gate`
`scripts/lib/rebaseline.py:235-244` — ein nicht abgedeckter Key ist
`unexpected key` ⇒ Exit 3 + Rollback): der Managed-Index-Name ist **nicht**
einheitlich. Fünf Provider nutzen `<commands_dir>/.agent-meta-managed`
(Claude, Gemini, Mammouth, Opencode, ZCode), **Copilot** nutzt
`.github/prompts/.agent-meta-managed` (`tests/fixtures/ac01-baseline/hashes.json:541`),
**Continue** nutzt `.continue/prompts/.agent-meta-commands-managed`
(`config/ai-providers.yaml:674` `commands_managed_index`,
`tests/fixtures/ac01-baseline/hashes.json:372`). Die sieben Index-Keys fallen
damit in genau drei Globs.

**Lauf 2 — Doku und CHANGELOG** danach als eigener Commit im selben PR. Sie
werden **nicht** über `--expect` freigeschaltet: Doku ist kein Rebaseline-
Artefakt, und ein `--expect 'docs/**'` würde das Gate dauerhaft entwerten.

(`--expect`/`--expect-key`: `scripts/rebaseline.py:33`, `:36`, verdrahtet
`:127`.)

**Zwei Reihenfolge-Fallen:**

1. Der erklärende Kommentarblock über `_FIXTURE_TREES` (Repo-Muster,
   `tests/test_opencode_v2_surface.py:5580-5623`) ist **keine** erlaubte
   Dirty-Zeile — der Preflight prüft diese Datei zeilenweise gegen
   `_TREES_ENTRY_RE` (`scripts/lib/rebaseline_pipeline.py:99-116`, `:133-135`).
   Also: Schreiblauf zuerst, Kommentarblock danach.
2. `CHANGELOG.md` und `README.md` sind **nicht** in `CLASS_ALLOWLIST`. Lägen sie
   schon im Baum, bräuchte es ein `--expect`, das die Gate-Semantik aufweicht.
   Deshalb Lauf 2 erst nach dem Schreiblauf.

## Datenfluss

```
/handoff [focus]
  └─ liest:  git status/log (read-only), offene PRs/Issues (gh),
             Plan-Ledger aus {{ARTIFACT_PLANS_DIR}}, Specs aus {{ARTIFACT_SPECS_DIR}}
  └─ schreibt: {{ARTIFACT_SCRATCH_DIR}}/handoff-<date>.md    (einzige Wirkung)
  └─ rendert:  einen kopierbaren Block mit 6 Sektionen
               ├─ Repo state           (branch, HEAD, tracked/untracked, "do not touch")
               ├─ Work state           (PRs, Issues, letzte Merges)
               ├─ Plan state           (aktiver Plan + Revision + offene Tasks)
               ├─ Framework obligations (Pfade + Trailer verbatim)
               ├─ Next steps           (3–5, mit Stop-Bedingungen/Approvals)
               └─ Gaps                 (fehlende Daten, explizit)
```

## Acceptance Criteria

1. **AC-1405.1:** `commands/1-generic/handoff.md` existiert und besteht
   `check_command_frontmatter` ohne Finding (`scripts/lib/consistency/commands.py:11-73`).
2. **AC-1405.2:** Body ist prompt-only: kein `Agent` in `allowed-tools`, kein
   `requires_roles`; einzige Schreibwirkung ist
   `{{ARTIFACT_SCRATCH_DIR}}/handoff-<date>.md`; `git commit`, `git push`,
   `git branch` und Schreiben nach `.meta-viz/` sind explizit verboten.
3. **AC-1405.3:** Body enthält alle sechs Sektionsüberschriften in der
   Soll-Reihenfolge und `$ARGUMENTS`.
4. **AC-1405.4:** `## Framework obligations` referenziert `AGENTS.md` und
   `rules/`, nennt `commit.trailers` **wörtlich** und wiederholt keine
   Regel-Prosa. Plan-/Spec-Pfade erscheinen als
   `{{ARTIFACT_PLANS_DIR}}`/`{{ARTIFACT_SPECS_DIR}}`.
5. **AC-1405.5:** Body enthält **kein** Pfad-Literal `.tmp/`, `docs/plans/`,
   `docs/specs/`, keinen absoluten Host-Pfad (`/home/`, `C:\\`, `/Users/`),
   keinen `***`-Marker und keinen fremden Repo-Slug.
6. **AC-1405.6:** `/handoff` ist gelistet in `docs/api/slash-commands.md`
   (alphabetisch), in `docs/guides/features/commands.md` (im
   `## Verfügbare Framework-Commands`-Block, **vor** dem schließenden `---`),
   in `README.md:682` (Zähler „25") und `:684-688` (Aufzählung); `CHANGELOG.md`
   hat einen `[Unreleased]`-Eintrag.
7. **AC-1405.7:** `tests/test_commands_docs_consistency.py` bleibt grün
   (Guide-Tabelle == Menge der Command-Dateien).
8. **AC-1405.8:** `docs/howto/handoff.md` existiert und ist im README-Doku-Index
   (`:692-702`) verlinkt. `check_readme_docs_index`
   (`scripts/lib/consistency/docs.py:100-122`) deckt nur `docs/api/*.md` ab
   (`:111`) — die Verlinkung ist Konvention und wird von
   `tests/test_handoff_command.py` geprüft.
9. **AC-1405.9:** `tests/test_handoff_command.py` deckt AC-1405.1-6 als
   Datei-Struktur-Test ab und ist grün.
10. **AC-1405.10:** Der Rebaseline lief in der Reihenfolge aus dem Interface
    Contract und ist verifiziert: Lauf 1 mit den `--expect`/`--expect-key`-Globs
    (nur Command-Datei im Baum), Lauf 2 (Doku/CHANGELOG) erst danach.
    `python3 scripts/rebaseline.py --check-only` ⇒ Exit 0; **zusätzlich**
    (weil `--check-only` die `generated-file-hashes.json`-Keys strukturell
    nicht messen kann, R6/#1475) belegt die `--json`-Ausgabe des
    **Write**-Laufs genau 21 geänderte Keys: 7 neue Renders, 7 Index-Keys
    (drei Namensformen), 7 `generated-file-hashes.json`-Keys.
    `pytest tests/test_ac01_render_identity.py tests/test_opencode_v2_surface.py
    tests/test_rebaseline_helper.py` grün; der Diff auf
    `tests/fixtures/ac01-baseline/hashes.json` enthält **ausschließlich**:
    (a) 7 neue `*/commands/handoff.*`- bzw. `*/prompts/handoff.*`-Keys,
    (b) 7 modifizierte Managed-Index-Keys in drei Namensformen
    (`*/commands/.agent-meta-managed` fünfmal,
    `Copilot/.github/prompts/.agent-meta-managed`,
    `Continue/.continue/prompts/.agent-meta-commands-managed`),
    (c) 7 modifizierte `*/.meta-config/generated-file-hashes.json`-Keys,
    (d) den geänderten `ac01-baseline`-Digest in
    `tests/test_opencode_v2_surface.py`. **Keine** Agenten-Renders, **keine**
    `slimming-golden`/`compact-golden`-Änderung. `--expect` enthält in Lauf 1
    genau **einen** Pfad (`commands/1-generic/handoff.md`) — kein `docs/**`,
    kein `**`-Sammelglob.
11. **AC-1405.11:** `.meta-config/rebaseline-log.jsonl` erhält genau eine neue
    Zeile mit `"reason"` = `#1405 …`.
12. **AC-1405.12:** `pytest tests/test_template_line_duplication.py` bleibt
    grün (Review m3 — der Test scannt `commands/**/*.md` gegen ein hartes
    Ratchet; wiederholte ≥40-Zeichen-Zeilen im neuen Body können die Decke
    sprengen).

## Offene Fragen + Risiken

**Q1 — Ablageort: `scratch`-Klasse oder `.meta-viz/handoffs`?**
Default: **`scratch`** über `{{ARTIFACT_SCRATCH_DIR}}` (Review MAJOR-2).
Der Issue-Wortlaut sagt `.tmp/`, was der Default-Pfad der `scratch`-Klasse ist
(`config/artifact-locations-presets.yaml:82-89`); die Variable löst auf den
konfigurierten Pfad auf und bleibt beim `docs-only`-Preset ehrlich (dort hat
`scratch` keinen Pfad, `:239-244` — der Command muss dann als Gap melden statt
zu schreiben). `.meta-viz/handoffs/` ist `legacy[]` (`:163`) und für
Checkpoint-State reserviert.

**Q2 — Braucht der Command `Write`?**
Ja, für die eine Datei. Ohne `Write` könnte er den Block nur auf dem Bildschirm
zeigen; der Issue verlangt beides.

**Q3 — Snapshot-Test gegen den generierten Block?**
Nein: gegen die **Command-Datei** (Struktur). Repo-Präzedenz:
`tests/test_release_checklist_texts.py:18-34` behandelt den Text eines
prompt-only Commands als vollen Vertrag. Ein echter Block bräuchte `gh`, git
und ein Repo-Layout — nicht CI-deterministisch.

**R1 — Rebaseline-Kopplung.** Jede spätere Textänderung an
`commands/1-generic/*.md` bewegt das Manifest. Minderung: dieser PR fügt genau
**eine** Datei hinzu und ändert keine bestehende Command-Datei; die Globs
sind eng (`*commands/handoff.*`), nicht `*commands/*`.

**R2 — `README.md:682` Zähler.** Kein Test prüft ihn. Minderung: AC-1405.6
nennt ihn explizit.

**R3 — Erwartete `spec_plan_traceability`-WARNUNG (Review m1).** Sobald diese
Spec unter `docs/specs/` liegt, ist sie `role == "spec"`
(`scripts/lib/consistency/spec_plan.py:51`, `:321-332`), und ihr `spec-id`
referenziert kein Plan (`:434-448`) — das erzeugt eine WARNING, bis der Plan
existiert. Das ist **erwartet**, kein Regressionssignal; der Plan schließt sie.
`Status: Entwurf` selbst ist unproblematisch (`:488-520` prüft nur Pläne mit
Tasks; `--validate-spec-plan` läuft nicht in `.github/workflows/`).

**R4 — Kollision mit PR-2.** PR-2 entfernt `test_fixture_tree_digests_consistent`
und schreibt `test_ac_t4_fixtures_unchanged` um; dieser PR rebaselinet die
Digest-Literale. **PR-4s Rebaseline muss auf einem Branch laufen, der auf
post-PR-2 `main` rebased ist** — nicht bloß „nach PR-2 gemergt". Grund: der
Preflight ist zeilenweise (`scripts/lib/rebaseline_pipeline.py:99-116`,
`:133-135`), PR-2s umgeschriebene Bodies sind für ihn Dirty-Zeilen.

**R6 — `--check-only` ist für die `generated-file-hashes.json`-Keys blind
(Querschnitt zu #1475).** `scripts/lib/rebaseline_pipeline.py:218` setzt
`before = None`, `_wrote_after` (`:190-194`) gibt bei `check_only` 0 zurück —
`changed_keys` bleibt leer. `--check-only` endet damit **auch dann mit Exit 0,
wenn die sieben `generated-file-hashes.json`-Keys falsch sind**. AC-1405.10
darf sich deshalb **nicht** allein auf Exit 0 verlassen: der Beweis ist
`git diff -- .meta-config/generated-file-hashes.json` bzw. je Provider
`<P>/.meta-config/generated-file-hashes.json` im Schreiblauf — sichtbar in der
`--json`-Ausgabe des **Write**-Laufs, nicht des Check-Laufs (#1475 nennt genau
diesen Fall: „changed_keys: [] ist nicht von ‚nichts geändert' unterscheidbar").
Bis #1475 behoben ist, ist das ein dokumentierter blinder Fleck dieses PRs.

**R7 — Sieben vs. acht Provider.** Verifiziert in Review-Runde 1: sieben
`commands_dir`-Einträge, Codex und KimiCode ohne. Eine frühere Fassung nannte
acht; AC-1405.10 ist entsprechend korrigiert.

## Trace-Anker

- `spec-id: SPEC-handoff-command-2026-12-06`
- Issue #1405. Verwandt: `commands/1-generic/checkpoint.md`,
  `rules/1-generic/session-conclusion.md`,
  `rules/1-generic/artifact-locations.md`, `scripts/lib/rebaseline.py` (#1237).
- Plan muss `**Spec:** docs/specs/2026-12-06-handoff-command-spec.md` und diesen
  `spec-id` referenzieren.

## Quellen (am HEAD `2c595183` gelesen)

- `commands/1-generic/checkpoint.md:1-13`; `commands/1-generic/doc-now.md:1-10`
  (`requires_roles`, `$ARGUMENTS`); `commands/1-generic/merge.md:1-13`.
- `scripts/lib/consistency/commands.py:11-73` (`:28-33`, `:43-49`, `:56-61`,
  `:64-71`).
- `scripts/lib/commands.py:384-386` (Template-Substitution);
  `scripts/lib/standalone.py:337-348` (`ARTIFACT_*`-Variablen).
- `rules/1-generic/artifact-locations.md:66-67` (Pfad-Literal-Verbot).
- `rules/2-platform/agent-meta-conventions.md:86` (Change Checklist).
- `scripts/lib/consistency/crossrefs.py:151-190`;
  `scripts/consistency-check.py:310-313`.
- `docs/api/slash-commands.md:1-30`; `docs/guides/features/commands.md:183-210`;
  `README.md:680-689`, `:692-702`.
- `tests/test_commands_docs_consistency.py:55-66`;
  `tests/test_release_checklist_texts.py:18-34`, `:31-34`;
  `tests/test_template_line_duplication.py:26-31`, `:38`, `:50`, `:124-135`.
- `tests/fixtures/ac01-baseline/hashes.json:372`
  (`Continue/.continue/prompts/.agent-meta-commands-managed`), `:541`
  (`Copilot/.github/prompts/.agent-meta-managed`), `:75-99`, `:379`, `:548`,
  `:707`, `:934`, `:1071`, `:1199` (Command-Renders), `:176`, `:278`, `:427`,
  `:574`, `:739`, `:964`, `:987`, `:1115` (`generated-file-hashes.json`).
- `tests/test_ac01_render_identity.py:1297-1320`, `:1366-1369`,
  `:1407-1433`.
- `scripts/lib/rebaseline.py:33`, `:36`, `:127`, `:178-189`
  (`CLASS_ALLOWLIST`), `:191-208` (`derive_expected_stems`), `:211-244`
  (`check_gate`), `:260-290` (`PINS`), `:449-479`.
- `scripts/lib/rebaseline_pipeline.py:96-116`, `:126-138` (Preflight),
  `:426`, `:489`, `:502-518` (Gate-Auswertung).
- `scripts/rebaseline.py:33`, `:36`, `:127`.
- `tests/test_opencode_v2_surface.py:5580-5623`, `:5624-5628`, `:5631-5643`.
- `scripts/lib/consistency/spec_plan.py:51`, `:321-332`, `:434-448`, `:488-520`.
- `config/artifact-locations-presets.yaml:82-98`, `:154-175`, `:239-244`.
- `config/ai-providers.yaml:41,322,454,671,770,861,1057` (commands_dir),
  `:674` (`commands_managed_index` Continue), `:975-981` (Codex
  `has_commands: false`), `:1131-1137` (KimiCode `has_commands: false`).
- `config/provider-capabilities.yaml:153,225,313,412,477,550,714` (`commands: true`).
- `CHANGELOG.md:118` (Rebaseline-Konvention).
