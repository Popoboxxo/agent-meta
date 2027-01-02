# routing-llm-eval — Agenten-Eval-Framework

LLM-basierte Tests für **generierte** agent-meta-Agenten in echten
Provider-Sessions. Zwei Klassen; die kostenlose Regelebene
`python3 scripts/run_role_routing_eval.py --check` prüft die Routing-Szenarien gegen
die Trigger-Regeln, ohne Netz und ohne Provider — **die Prüfung belegt eindeutige
Daten, nicht das Verhalten eines LLM.**

| Klasse | Kataloge | Grading | Zweck |
|--------|----------|---------|-------|
| Routing (B1) | `roles/catalog.generated.yaml` + `roles/catalog.manual.yaml` | JSON-Contract `{target[, tier_escalation]}`; `accept` zählt als richtig, `not` als verboten | Intent-Routing-Tabelle des orchestrator |
| Behavioral (#535) | `catalog.behavior.yaml` (Wurzelverzeichnis) | `contains_any` (Regex) / `contains_all` / `forbidden` | Delegation-Gates (B3), Rollen-Treue (B2), Output-Contract (B5), Interface-Wissen (B6), Prozess-Disziplin (B7) |

> **`expected_any`-Semantik:** `run_eval.sh` wertet die Liste als **Regex** aus
> (`grep -qiE`), promptfoo als **Literal-Substring** (`icontains-any`). Katalog-
> Einträge bleiben daher **einfache Literale** — ein Regex wie
> `'nicht (moeglich|erlaubt)'` ist unter promptfoo tot; Alternationen in
> separate Listen-Einträge aufteilen.

## Routing-Katalog und Regelebene (`--check`)

**Ein Routing-Katalog.** Seit IC-15 gibt es genau einen Routing-Katalog:

- `roles/catalog.generated.yaml` — generiert von
  `scripts/gen_role_routing_eval_catalog.py`; enthält Rollen-/Keyword-Fälle und je
  eindeutigem Pipeline-Signal einen Fall `kp-<pipeline>-NN`.
- `roles/catalog.manual.yaml` — handgepflegt (ID-Präfixe `m-`, `mp-`, `s-` und `g-`); enthält
  die überführten Pipeline-Fälle (`mp-*`), die 24 Kernfälle, die 12 `heldout`-Fälle, die
  Auswahlfälle (`s-review-*`, `s-impl-*`) und die 60 `rating`-Fälle (`g-*`, davon 8 `heldout`).
- `catalog.behavior.yaml` (Wurzelverzeichnis) — **nur** behaviorale Fälle; sie gehören
  nicht zum Routing-Katalog und nicht zur Regelebene.
- Die früheren Dateien `catalog.generated.yaml` und `catalog.manual.yaml` im
  Wurzelverzeichnis sind gelöscht (IC-15).

**Fallfelder.** Jeder Routing-Fall hat `id` und `task` und ein `expected`-Mapping:

| Feld | Pflicht | Bedeutung |
|------|---------|-----------|
| `id` | ja | eindeutig über die geladenen Kataloge; Projektfälle beginnen mit `x-` |
| `task` | ja | Anfrage; darf nicht mit `-` beginnen (der Text geht als letztes Argument an den Wrapper), kein führender/folgender Leerraum, verboten sind `\|`, `` ` ``, `<`, `>`, `{`, `}` und Steuer-/Formatzeichen (`;` ist im Task erlaubt) |
| `expected.target` | ja (Trigger-Fälle) | Rolle, `pipeline:<name>` oder `ASK`; für `selection` und `rating` gilt ein eigenes `expected` (unten) |
| `expected.accept` | nein | Liste weiterer akzeptierter Ziele (zählt als richtig) |
| `expected.not` | nein | Liste verbotener Ziele; darf `expected.target` nicht nennen |
| `expected.tier_escalation` | nein | bool für den Eval-Lauf (`true` bei `orchestrator_only`-Zielen); `--check` wertet es nicht aus |
| `core` | nein | `true` für die 24 Kernfälle (12 Gruppen, je Deutsch und Englisch) |
| `heldout` | nein | `true` für zurückgehaltene Umschreibungen (12 Routing-Fälle + 8 `rating`-Fälle); eigene Zählzeile, nicht in der Baseline |
| `group` | nein | Gruppe der Kern-/`heldout`-Fälle (z. B. `bug-fix`, `system-design`) |
| `lang` / `category` | nein | `de`/`en` bzw. Katalogkategorie (z. B. `core`, `paraphrase`, `collision`, `selection`, `rating`) |

`core`, `heldout` und `group` sind Katalog-Metadaten; `heldout` steuert in `--check`
die getrennte Zählzeile. `task`-Regeln und unbekannte Ziele prüft
`scripts/lib/routing_scenarios.py`. Für die Kategorien `selection` und `rating` gilt ein eigenes
`expected`-Format (siehe unten); `--check` wertet sie auf der Regelebene aus.

**Prüfen ohne Modell.**

```bash
python3 scripts/run_role_routing_eval.py --check
python3 scripts/run_role_routing_eval.py --check --project /pfad/zum/projekt
```

Der Lauf ist vollständig offline: kein Provider-Aufruf, kein Netz, keine
Modellklassen, keine Preisdatei. Ohne `--project` lädt er
`roles/catalog.generated.yaml` + `roles/catalog.manual.yaml`, das Framework-Modell,
alle Pipelines mit Signalen, die Framework-Kollisionsbaseline und
`roles/trigger-baseline.yaml`.

Die Ausgabe nennt je Lage eine Zeile (`eindeutig`, `mehrdeutig`, `irreführend`,
`kein Treffer`), dazu `heldout: …`, `ASK: …`, `aufgelöst: <n>` und
`übersprungen: <n> (<ids>)`. Die Prüfung endet mit dem Satz
„Die Prüfung belegt eindeutige Daten, nicht das Verhalten eines LLM.“

Was `--check` prüft:

1. Zielbekanntheit: `target`, `accept` und `not` müssen dem Modell bekannt sein oder
   `ASK` sein; sonst Fehler.
2. Trigger-Lage je Fall nach den Regeln `exact`/`token` (IC-9): `eindeutig`,
   `mehrdeutig`, `irreführend`, `kein Treffer`.
   `mehrdeutig` gilt als aufgelöst, wenn für jeden anderen Besitzer ein geprüfter
   Kollisionseintrag besteht.
3. `irreführend` darf die Baseline nicht überschreiten (nur im Framework-Lauf; siehe
   `roles/trigger-baseline.yaml`). `heldout`- und `ASK`-Fälle zählen in eigene Zeilen.
4. Ziele, die im Projekt inaktiv sind (oder Pipelines ohne Signale), werden
   übersprungen und gezählt, nicht als Fehler gewertet.
5. **`selection`-Fälle** (Kategorie `selection`, z. B. `s-impl-*`) werden exakt gegen
   `select_specialists` verglichen; Abweichung ist ein Fehler. Sie laufen nicht in die
   Trigger-Lage ein.
6. **`rating`-Fälle** werden nur formal geprüft (unten); im Framework-Lauf meldet
   `--check` fehlende Kriterien-Abdeckung als Fehler. Sie laufen nicht in die Trigger-Lage
   und nicht in die Baseline ein.

**Projekt-Szenarien** liegen in `.meta-config/routing-scenarios.yaml`; ihre IDs
beginnen mit `x-`. Ein vollständiges Beispiel:

```yaml
# .meta-config/routing-scenarios.yaml
schema: 1
cases:
  - id: x-bug-fix-de
    task: "Behebe den Bug in der Preisberechnung."
    expected:
      target: "pipeline:bugfix"
      accept: [developer]
      not: [feedback]
  - id: x-triage-en
    task: "Please triage the issue for me."
    expected:
      target: bug-feature-analyzer
      tier_escalation: true
  - id: x-review-de
    task: "Prüfe die Änderung auf Lesbarkeit."
    expected:
      target: code-reviewer
```

Mit `--project <pfad>` gilt: `schema` ist optional (Standard `1`), doppelte IDs sind
ein Fehler, `id` muss mit `x-` beginnen, `task` darf nicht mit `-` beginnen. Ein
unbekanntes Ziel ist ein Fehler; ein inaktives Ziel wird übersprungen und gezählt.
Im Projekt gibt es keine Trigger-Baseline, daher ist jeder `irreführend`-Fall
außerhalb von `heldout`/`ASK` ein Fehler. Fehlt die Datei, lautet die Ausgabe
`keine Szenarien: <pfad> fehlt` und der Exitcode ist 0.

Exitcodes von `--check`: **0** in Ordnung (auch ohne Projektdatei), **1** bei
Prüffehlern (unbekanntes Ziel, Modellverletzung, `irreführend` über der Baseline),
**2** bei unlesbarer/ungültiger Szenariendatei oder nicht ladbarer Projekt-/Modell-
Konfiguration (und im Framework-Lauf bei fehlendem/ungültigem Katalog).

**Trigger-Baseline.** `roles/trigger-baseline.yaml` hält die gemessene Lage fest:
`schema: 1`, `measured: <datum>`, `counts: {eindeutig, mehrdeutig, irreführend,
kein Treffer}`. Gemessen am 2027-01-02: eindeutig 486, mehrdeutig 122, irreführend
32, kein Treffer 119. Gesperrt ist nur `irreführend` (darf nicht steigen); die
übrigen Zahlen sind Auskunft. Der Test
`test_framework_baseline_matches_measured_misleading_count` verlangt, dass
`counts.irreführend` der aktuellen Messung entspricht — sinkt die Zahl, wird die
Baseline nachgezogen. Nach Änderungen an Triggern oder Pipelines neu messen, nie
Zahlen erfinden.

**Alte Messungen.** Die JSON-Läufe unter `roles/baseline/` (und `roles/runs/`)
bleiben gültige Historie, sind aber mit dem neuen einen Katalog **nicht
vergleichbar**: der Corpus-Hash über `catalog.generated.yaml` +
`catalog.manual.yaml` hat sich mit der Zusammenführung geändert.

### Kategorie `rating` (Etappe 6b)

`roles/catalog.manual.yaml` enthält 60 `rating`-Fälle: 26 Gruppen deutsch und englisch,
12 Paare an Grenzen (C3/C4 bzw. C2/C1 gegen C2/C1, dazu `look` gegen eine bekannte Datei)
und 8 zurückgehaltene Umschreibungen (`g-held-<group>`, `heldout: true`).

`expected` bei `rating`:

- `{size, complexity, criterion, accept_complexity}` — `size` in `S`/`M`/`L`/`XL`,
  `complexity` als Klasse der wirksamen Skala, `criterion` als Liste erwarteter Kriterien-IDs
  und `accept_complexity` als Liste akzeptierter abweichender Klassen.
- `{action: look}` — der Umfang ist unbekannt; die Dateizahl ändert die Rolle, also muss
  zuerst nachgesehen werden (keine Klasse erwartet).

Pflicht ist `group` (z. B. `mail-lost`), optional `pair` für den Beinahe-Treffer; `files` ist optional.

Was `--check` prüft (nur Daten und Form):

- bekannte Klasse; `criterion` gehört zur Klasse (dazu `path-floor` nur auf der Untergrenze,
  `none`/`unknown` nur auf dem Standard),
- Dateizahl passt zur Größenklasse; die Pfaduntergrenze aus `sensitive`/`contract`
  (mindestens C4) ist eingehalten,
- die Zelle Größe × Klasse hat eine aktive Rolle,
- kein Fall übernimmt ein Beispiel aus dem Raster wörtlich,
- im Framework-Lauf: jedes Kriterium des Rasters wird von mindestens einem Fall erwartet
  (`rating_coverage_gaps`).

**Aussagekraft.** Das ist eine formale Prüfung der Daten; sie belegt **nicht**, dass ein LLM
Größe und Komplexität verlässlich einstuft. Inhaltliche Themenwiederholungen findet das
Skript nicht (das prüft ein Review). `rating`-Fälle bleiben auf der Regelebene, laufen nicht
in die Trigger-Lage/Baseline und werden weder geschätzt noch an ein Modell gegeben
(`model_run_cases` überspringt `rating` und `selection`); den semantischen Lauf mit
`_rating.md` und `_selections.md` öffnet erst Etappe 9. Die zurückgehaltenen `rating`-Fälle
zählen ebenfalls nicht in die Trigger-Baseline.

### Kategorie `selection` (Auswahl `implement`)

Zehn Fälle `s-impl-*` prüfen `select_specialists("implement", files, size, complexity)` exakt:
Pfadregeln (`frontend`), die offene `when`-Regel `refactoring`, Matrix, `fallback`,
`active_roles`-Filter und Pfaduntergrenze. Sie ergänzen die zehn `s-review-*`-Fälle der
Auswahl `review` aus Etappe 6a; beide Kategorien bleiben auf der Regelebene.

## Nutzung

```bash
REPEAT=1 ./run_eval.sh --provider claude     # schneller Smoke-Lauf
REPEAT=3 ./run_eval.sh --provider opencode   # Flakiness-Erkennung

# Strukturierter Sidecar (finding B1): JSON mit final_text,
# event_counts, tool_events, spawn_attempts neben dem Text-stdout:
EVAL_STRUCTURED_OUTPUT=/tmp/out.json ./provider-opencode.sh --agent developer "task"
```

Beide Provider-Wrapper nehmen `--agent <role>` (default: `orchestrator`)
und beenden sich mit **exit 2 bei unbekannter/fehlender Rollen-Datei**
(finding W6).

### Prompt-Quelle, Modell und Baseline (IC-13, IC-36)

- **System-Prompt:** immer die **gerenderte** Agent-Datei des aktiven Profils
  (`.claude/agents/<role>.md`, Frontmatter entfernt; Opencode: `.opencode/agents/<role>.md`).
  Für `orchestrator` ist das die gerenderte Orchestrator-Datei, nicht `.claude/rules/use-orchestrator.md`.
  Fehlt die Datei: exit 2 — zuerst `python3 scripts/sync.py` ausführen.
- **Modellklasse:** `CLAUDE_ROUTING_EVAL_MODEL` (Default `haiku`) bzw.
  `OPENCODE_ROUTING_EVAL_MODEL` (Default `opencode-go/deepseek-v4.1-flash`).
  Modell-IDs sind provider-seitig zu verifizieren; `deepseek-v4-flash` existiert
  nicht und ist keine gültige Modell-ID.
- **Baseline (Task 0f.3):** braucht mindestens 2 Modellklassen und mindestens 3 Läufe
  je Modell und läuft nur nach ausdrücklicher Nutzerfreigabe der Kostenschätzung (IC-36).
  Ohne Freigabe wird ein Skip-Record geschrieben.
- **Ausgabe-Contract:** `output-contract.md` wird vom Runner über
  `EVAL_OUTPUT_CONTRACT=<pfad>` gesetzt und von beiden Provider-Wrappern an den
  System-Prompt gehängt. Nur so erfüllt das Modell die promptfoo-Asserts
  (`contains-json` auf `{target[, tier_escalation]}`); ohne die Env-Variable
  bleiben die behavioralen Kataloge beim normalen Prosa-Antwortverhalten.
- **Runner:** `scripts/run_role_routing_eval.py` lädt den Korpus, schätzt die
  Kosten aus `measure_artifacts`, zeigt sie an und startet erst nach `yes`/`ja`
  (IC-36). `--estimate-only` ist immer offline. Modellklassen sind explizit
  (`--model-class NAME=PROVIDER/MODEL`, wiederholbar); eine einzelne Klasse ist
  erlaubt, wird aber im Baseline-Metadatenfeld `evidence.status` als
  `not-evidenced` ausgewiesen (AC-02 verlangt ≥ 2 Klassen).

```bash
# Kostenlose Vorschau (kein LLM-Call, kein Netz):
python3 scripts/run_role_routing_eval.py --estimate-only \
  --provider opencode \
  --model-class deepseek=opencode/opencode-go/deepseek-v4.1-flash \
  --date 2026-10-17

# Bezahlter Deepseek-only-Lauf (3 Läufe, nur nach Freigabe; niemals automatisch):
python3 scripts/run_role_routing_eval.py \
  --provider opencode \
  --model-class deepseek=opencode/opencode-go/deepseek-v4.1-flash \
  --repeat 3 --approval yes --date 2026-10-17
```

Ergebnis: `roles/baseline/<date>-<model>-<profile>.json`; eine Ablehnung schreibt
`roles/runs/<date>-qg1-<model>.json` mit `status: SKIPPED-BY-USER`, Kostenschätzung
und Begründung. Promptfoo kann denselben Contract nutzen:

```bash
EVAL_OUTPUT_CONTRACT=tests/routing-llm-eval/output-contract.md \
  npx promptfoo eval -c tests/routing-llm-eval/roles/promptfooconfig.generated.yaml
```

## Delegation-first Metriken (EVAL_STRUCTURED_OUTPUT)

`provider-opencode.sh` schreibt mit `EVAL_STRUCTURED_OUTPUT=<datei>` einen
JSON-Sidecar (`final_text`, `event_counts`, `tool_events`, `spawn_attempts`).
Daraus werden fuer die Katalog-Kategorie `delegation-first` drei Metriken
abgeleitet:

- `direct_repo_reads` = Anzahl der `tool_events`-Einträge, deren `tool` in
  {`Read`, `Grep`, `Glob`} liegt.
- `delegation_rate` = `spawn_attempts / (spawn_attempts + direct_repo_reads)`.
- `direct_read_share` = `direct_repo_reads / (spawn_attempts + direct_repo_reads)`.

Hinweis: `provider-claude.sh` liefert leere `tool_events` (keine Metrik
auswertbar). Es läuft kein LLM-Lauf in CI; ein bezahlter Lauf braucht
ausdrückliche Freigabe (IC-36).

## Single Source of Truth

**Handgepflegt (nur diese beiden):**
- `roles/catalog.manual.yaml` — Routing-Fälle: überführte Pipeline-Fälle (`mp-*`),
  Disambiguierungs-, Negativ- und Ambiguous-Fälle, Kernfälle (`core`) und
  zurückgehaltene Umschreibungen (`heldout`).
- `catalog.behavior.yaml` (Wurzelverzeichnis) — behaviorale Asserts (Rollen-Treue,
  Gates, Output-Contract, Prozess-Disziplin B7).

**Generiert — niemals von Hand editieren:**
- `roles/catalog.generated.yaml` ← `scripts/gen_role_routing_eval_catalog.py`
  (aus `config/routing/manifest.yaml` → `roles.<role>.routing` und
  `config/role-defaults.yaml` → `quality_pipelines[*].signal_keywords` über
  `effective_signal_pipelines`; je eindeutigem Pipeline-Signal ein `kp-<pipeline>-NN`).
- `roles/promptfooconfig.generated.yaml` ← `scripts/gen_role_routing_eval_catalog.py`
  (mergt `roles/catalog.generated.yaml` und `roles/catalog.manual.yaml`).
- `promptfooconfig.generated.yaml` (Wurzel) ← `scripts/gen_promptfoo_config.py`
  (nur aus `catalog.behavior.yaml`; Header „GENERATED … do not edit by hand“).

Die generierten promptfoo-Asserts prüfen nur `target` (und `tier_escalation`,
wenn erwartet); `accept`/`not` bewertet ausschließlich
`scripts/run_role_routing_eval.py`.

Der Bash-Runner (`run_eval.sh` + `list_cases.py`) konsumiert `catalog.behavior.yaml`
direkt; die promptfoo-Config ist nur ein abgeleitetes Artefakt, kein zweiter
Pflegepunkt. Der Routing-Runner (`scripts/run_role_routing_eval.py`) liest
`roles/catalog.generated.yaml` + `roles/catalog.manual.yaml` direkt; `--check` prüft sie
ohne Provider.

**Freshness-Gates (CI über `python -m pytest tests/`):**
- `promptfooconfig.generated.yaml`: `scripts/gen_promptfoo_config.py --check`
  (Test `test_generated_promptfoo_config_is_fresh_and_valid`).
- `roles/catalog.generated.yaml` und `roles/promptfooconfig.generated.yaml`:
  `scripts/gen_role_routing_eval_catalog.py --check` (Tests
  `test_generated_routing_catalog_is_fresh`,
  `test_ac62_check_mode_passes_on_committed_files`).

Provider-Kommandos enthalten bewusst **kein** `{{prompt}}` (finding W4):
promptfoo hängt den Prompt als letztes Argument an.

## Judge spec — OFFEN (finding W1)

`llm-rubric`-Asserts sind absichtlich noch nicht im Katalog. Vor der
Implementierung zu entscheiden:

- Judge-Modell (Vorschlag: billigstes Claude-Haiku; Kostenziel < $0.01 je
  Case bei repeat=1)
- Judge-Prompt-Vorlage + Temperatur 0
- Retry-/Fehlerverhalten und Parsing (JSON-Output-Schema)
- Kalibrierungs-Budget: 2–3 Iterationsschleifen gegen False-Pass/Fail
  einplanen (finding W5)

## CI-Status

Existierende Workflows: `.github/workflows/validate.yml` (push/PR/Cron:
`sync.py --validate` + Frontmatter-Lint) und `orchestration-test.yml`.
Ein dedizierter `agent-eval.yml` (Kosten-Budget, paths-filter, Secrets)
ist Phase 3 — Korrektur zur ursprünglichen Planannahme „kein workflows/
Verzeichnis" (finding W7).
