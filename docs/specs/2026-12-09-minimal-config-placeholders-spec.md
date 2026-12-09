# Minimal-Config-Platzhalter im Root-Kontext (#1517) — Spec

> Status: APPROVED (2026-12-09)
> **Issue:** #1517
> **spec-id:** SPEC-1517-minimal-config-placeholders
> **Basis:** `origin/main` @ `4d7d20c8` (Branch `fix/minimal-config-placeholders-2026-12-09`)
> **Klassifikation:** M (3–5 Dateien) / **Bounded** — ein Fallback-Block + Tests + Spec/Index/CHANGELOG.
> **Freigabe:** weitergegebene Nutzeranweisung (autonome Freigabe für entscheidungsfreie Issues,
> 2026-12-09). Kein `concept-reviewer`-Review: bei M nicht verbindlich (erst L/XL).

## Problem

Minimales, gültiges `project.yaml` (ein Provider, zwei Rollen, keine optionalen Variablen):

```yaml
ai-providers: [Opencode]
roles: [orchestrator, developer]
project: {name: min, prefix: min, short: min}
variables: {PROJECT_NAME: min, GIT_PLATFORM: GitHub, GIT_REMOTE_URL: "https://github.com/x/y", GIT_MAIN_BRANCH: main}
```

`sync.py` endet mit Exit 0, aber `AGENTS.md` enthält je 1x literal:

```
{{PLATFORM}}  {{BUILD_COMMAND}}  {{DEV_STACK_RELOAD}}
{{ENTRY_POINT_PATTERN}}  {{KEY_PATTERNS}}
```

Ursache (Kette):

| Stelle | Befund |
|---|---|
| `templates/context/partials/project-metadata.md:9,21,24,30,36,45` | konsumiert alle fünf im immer generierten Root-Kontext (`AGENTS.project-template.md:3` → `{{> project-metadata }}`) |
| `scripts/lib/config.py:262-273` (`_VARIABLE_FALLBACKS`) | enthält die fünf **nicht**; nur die #733-Menge |
| `scripts/lib/config.py:2778-2779` (`_build_core_variables`) | setzt nur vorhandene Fallbacks per `setdefault` |
| `scripts/lib/platform.py:329-334` (`_CASCADED_VARIABLE_FIELDS`) | versorgt `PLATFORM`/`BUILD_COMMAND`/`ENTRY_POINT_PATTERN` nur, wenn `platform-configs/<name>.defaults.yaml` sie definiert (nur hacs/homeassistant/sharkord) |
| `scripts/lib/variables.py:262-266` (`_placeholder_keep`) | D3(a)-Grace bis 2.1.0 (`variables.py:175`): unbekannte Keys bleiben literal stehen |

Der bestehende `--validate`-Warn `active-set.unresolved-placeholder`
(`scripts/lib/consistency/active_set_refs.py:453-470`) meldet im Repro nur `PLATFORM` und
`KEY_PATTERNS` aus `AGENTS.md`; `BUILD_COMMAND`/`DEV_STACK_RELOAD` stehen in einem Code-Fence
und `ENTRY_POINT_PATTERN` in einem Inline-Code-Span, die `_non_code_lines` (`:176-196`, #1082)
bewusst überspringt. Vier von fünf Tokens sind dort also unsichtbar.

## Ziel

Für ein minimales `project.yaml` enthält keine immer generierte Datei mehr eines der fünf
literalen `{{VAR}}`-Token. Explizite `variables:`-Werte und die Platform-Cascade bleiben
vorrangig; das gerenderte Feld wird höchstens leer („blank field statt geleaktem Platzhalter",
dieselbe Politik wie #733).

## Nicht-Ziele

- **Kein harter Fehler** für die fünf: die D3(a)-Grace-Politik (`variables.py:169-175`) sieht
  den harten `SyncError` erst ab 2.1.0 vor; ein vorgezogener Fehler bräche jedes Bestandsprojekt.
- **Kein Schema-Default / kein `--fill-defaults`** (Optionen a/b des Issues): Schema-Defaults
  fließen nicht in `build_variables()` ein, und `fill_defaults()` schreibt bewusst keine
  `variables.*` (`config.py:2390-2391, 2517-2526`) — beide lösen das Render-Problem nicht.
- `TEST_COMMAND`, `PROJECT_DESCRIPTION` und `PIPELINE_DETAIL_BLOCKS` bleiben unverändert
  (dokumentierte Reste im Repro; nicht Teil von #1517).

## Interface Contracts

| Datei:Symbol | Form | Fehlerpfade |
|---|---|---|
| `scripts/lib/config.py:_VARIABLE_FALLBACKS` | `dict[str, str]`, fünf neue Keys → `""` | keine (reines `setdefault`) |
| `scripts/lib/config.py:_build_core_variables` | Fallback vor `apply_platform_variable_cascade` (`config.py:4298`) | expliziter Projektwert gewinnt (`config.py:2766`), Cascade gewinnt danach (`platform.py:369-380`) |
| `templates/context/partials/project-metadata.md` | unverändert (Konsument) | fehlender Key → D3(a)-WARN + Literal (unverändert) |
| `tests/test_config_variable_fallbacks.py` | neue #1517-Regressionstests | — |

## Datenfluss

`project.yaml variables:` → `_build_core_variables` (User-Loop `config.py:2766` →
`_VARIABLE_FALLBACKS`-`setdefault` `:2778`) → `apply_platform_variable_cascade`
(`config.py:4298`; überschreibt `PLATFORM`/`BUILD_COMMAND`/`ENTRY_POINT_PATTERN` nur bei
passendem Platform-Default) → `TemplateBuilder` (`AGENTS.project-template.md` →
`project-metadata`-Partial) → `AGENTS.md`.

## Acceptance Criteria

1. `build_variables()` mit minimaler Config (ein Provider, zwei Rollen, keine optionalen
   Variablen) enthält `PLATFORM`, `BUILD_COMMAND`, `DEV_STACK_RELOAD`,
   `ENTRY_POINT_PATTERN`, `KEY_PATTERNS`.
2. Das gerenderte `project-metadata`-Partial enthält in `compact`- und `full`-Mode keines der
   fünf `{{VAR}}`-Token mehr.
3. Positive Control: explizite `variables:`-Werte gewinnen und erscheinen im Render.
4. Platform-Cascade bleibt vorrangig (bestehender `test_build_variables_platform_cascade`
   bleibt grün: hacs-`PLATFORM`).
5. `sync.py --validate` Exit 0, `sync.py --render-standalone --check` Exit 0,
   `sync.py --check` 0 Actions.

## Offene Fragen + Risiken

- **Keine offenen Fragen.**
- **R1:** Die AC-01-Baseline (`tests/fixtures/ac01-baseline/hashes.json`) ändert sich, weil die
  Matrix-Fixture eine Minimal-Config ist: gemessen 17 Hash-Keys. Rebaseline über
  `scripts/rebaseline.py` mit begründeten `--expect-key`-Globs, kein stilles Absorbieren.
- **R2:** Der `_FIXTURE_TREES`-Digest von `ac01-baseline` in `tests/test_opencode_v2_surface.py`
  folgt der rebaselineten Fixture (Schritt `digests` der Pipeline).
- **R3:** Ein leerer Default macht Felder leer statt zu warnen — bewusste Entscheidung im
  Sinne des #733-Präzedenzfalls; `PROJECT_DESCRIPTION` bleibt weiterhin Warn-behaftet.

## Trace-Anker

spec-id: SPEC-1517-minimal-config-placeholders
