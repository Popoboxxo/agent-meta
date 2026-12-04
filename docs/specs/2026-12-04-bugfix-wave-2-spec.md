# Bugfix-Welle 2 (2026-12-04) — Spec

> Status: APPROVED (2026-12-04); Rev. 1.3 = Ausführungskorrektur ohne AC-Scope-Änderung.

> **Revision:** 1.3 (2026-12-04) — Review-Runden 1–2 plus Ausführungskorrektur (Golden-Corpus-Pin, PR-B 12 Dateien).
> **Betroffener Bereich:** Runtime-Gate-Auflösung und Render-Seams
> (`scripts/lib/providers.py`, `scripts/lib/sync_pipeline.py`, `scripts/lib/cli_commands.py`,
> `scripts/lib/context.py`, `scripts/lib/consistency/orchestrator_strict.py`), Issue-Konventionen
> (`config/conventions-presets.yaml`, `scripts/lib/conventions.py`,
> `scripts/lib/issue_conventions.py`, `scripts/lib/config.py`) sowie Test-/Golden-/Hash-Artefakte.
> **Umfang:** 2 Issues (`#1428`, `#1201`) in **zwei sequenziellen PRs** auf Basis von
> `fix/bugfix-wave-2-2026-12-04` (ab `origin/main`); PR-B zweigt nach dem Merge von PR-A erneut
> von `main` ab. PR-A: 10 Dateien (L), PR-B: 12 Dateien (L). Nichts anderes.
> **Kein Versions-Bump:** `VERSION`, `.meta-config/project.yaml` (`agent-meta-version`) und
> `CHANGELOG.md` bleiben unberührt (Präzedenz Bugfix-Bundle 2026-12-03, ADR-8).
> **Belege:** Alle Datei:Zeilen-Angaben sind symbolisch und wurden am lokalen Arbeitsbaum geprüft
> (Session-Briefing: `main = fe69828f`; ein `git rev-parse` war in dieser Session nicht ausführbar).
> Vor dem ersten Commit ist auf dem Branch-Basis-Commit jede Zeilenangabe und jeder Repro-Befund
> neu zu verifizieren (V0).
> **Nicht in diesem Dokument:** Implementierung, Testcode, Plan (`docs/plans/…`),
> Issue-Änderungen, Commits, PR-Body, Freigabe, der Versions-Bump (Folge-PR). Ebenfalls nicht
> enthalten: `#1418` (am HEAD bereits behoben), `#1374` (Multi-Finding, 20+ Dateien),
> `#1430` (neues Hook-Protokoll, eigenes Spec).

## Änderungslog

| Rev. | Datum | Änderung | Grund |
|---|---|---|---|
| 1.0 | 2026-12-04 | Erstfassung: 2 Issues, 15 ACs, 2-PR-Split, 4 verworfene Kandidaten mit Beleg (`#1418` zusätzlich als bereits behoben). | Verifikationsrunde 2026-12-04 (Code-Evidenz, keine Testläufe). |
| 1.1 | 2026-12-04 | F1–F16 (19 ACs); Korrektur der 1.0-Zählung: 16 ACs am Ende von Rev. 1.0, 4 verworfene Kandidaten inkl. `#1418`. AC-1201.1 auf die Labels-Zeile begrenzt; Golden-/Hash-Delta um `git-payload-attribution/git.md` + AC-T4-Tree-Digests erweitert; AC-1428.7-Allowlist korrigiert; PR-A = 10 Dateien, PR-B = 11, beide **L**; Capability-Extraktion im Helper + Opencode-Permission-AC; `**Spec:**`-Pfadformat; Top-Level-Import statt funktionslokal; Identity-/Monotonie-/Warnungs-ACs präzisiert; Fehlerpfade ergänzt. | concept-reviewer Runde 1 (append-only korrigiert). |
| 1.2 | 2026-12-04 | R2-1…R2-6 (21 ACs): AC-1428.12-13 (AST-Guard nur `surface_view.py`, kein `providers.py`); Mapping-Guard in der Capability-Extraktion; Shortlist-Referenz `.6/.7/.8`; AC-1201.6 führt `test_ac_t4_fixtures_unchanged` aus; neuer AC-1428.10 für den Shared-Context-Fold; `isolation.py`-Wording präzisiert. | concept-reviewer Runde 2. |
| 1.3 | 2026-12-04 | Ausführungskorrektur: der Golden-Corpus-Pin `tests/test_project_context_injection_render.py::_GOLDEN_CORPUS_SHA256` muss mit `tests/fixtures/slimming-golden/git.md` wandern; PR-B-Artefaktzahl 11 → 12; AC-1201.6 ergänzt `test_opencode_v2_surface.py::test_fixture_tree_digests_consistent` und `test_project_context_injection_render.py::test_golden_gate_file_untouched_by_this_issue`; AC-1201.7 nennt den Golden-Corpus-Pin. | Review-/Ausführungsbefund Task 4 (`_GOLDEN_CORPUS_SHA256` pinnt den `slimming-golden`-Corpus). |

## Problem

Zwei unabhängige Defekte bleiben nach dem Bugfix-Bundle #1440 reproduzierbar. Beide sind
konsumentensichtbar: der eine rendert eine falsche Enforcement-Aussage in Prompts, der andere
schreibt ein falsches Label-Literal in den `git`-Agenten.

### #1428 — Gate-Konsumenten lesen den provider-weiten statt den Surface-Tier

`config/provider-capabilities.yaml:310-312` deklariert pro Gemini-Surface
`runtime-gate-by-surface: {antigravity: hook, gemini-cli: advisory}`.
`scripts/lib/surface_view.py:274-297` (`resolve_runtime_gate`) löst diesen Wert bereits auf;
`scripts/lib/consistency/runtime_gate_status.py:50-58` kappt für `--validate` die Anzeige auf
`advisory`, wenn die Surface `advisory` deklariert.

Die Render- und Entscheidungs-Seams tun das nicht:

- `scripts/lib/providers.py:1216-1226` (`runtime_gate_vars`) delegiert unverändert an
  `provider_runtime_gate_tier` (`:1148-1177`), das nur die Maschinen-Flags und den
  provider-weiten `runtime_gate`-Wert liest.
- `scripts/lib/sync_pipeline.py:836` und `:1596` injizieren dieses Bundle pro Provider.
- `scripts/lib/cli_commands.py:306` spiegelt es im Test-Repo-Pfad.
- `scripts/lib/context.py:2789-2796` nutzt `shared_runtime_gate_vars`
  (`scripts/lib/providers.py:1229-1263`), das ebenfalls nur die Flags faltet.
- `scripts/lib/consistency/orchestrator_strict.py:256-274` entscheidet über
  `provider_runtime_gate_tier(pc, caps)`.

Folge: Mit `provider-options.Gemini.surface-profile: gemini-cli` rendert der Gate-Text weiter
`GATE_ENFORCED` („CRITICAL GATE … Keine Ausnahmen“,
`rules/1-generic/use-orchestrator.md:2-13`) statt des Advisory-Blocks (`:28-40`), und
`orchestrator.require-runtime-gate: true` meldet unter `gemini-cli` keinen Fehler. Der Test
`tests/test_provider_capabilities_surface.py:81-90` pinnt diese Divergenz heute ausdrücklich
(`provider_runtime_gate_tier(...) == "hook"`, Statuszeile `advisory`).

### #1201 — Legacy-Label `type: {type}` bleibt im gerenderten `git`-Block

`config/conventions-presets.yaml:59` (`default`), `:96` (`calver`) und `:128`
(`conventional-strict`) deklarieren `labels.namespace: "type: {type}"`.
`scripts/lib/conventions.py:277-292` (`_render_git_issue_naming`) setzt den Wert in
`GIT_ISSUE_NAMING_BLOCK` (`:285` liest, `:290` emittiert).

Der Block ist heute **kein** toter Kanal: `scripts/lib/agent_sync.py:230-260`
(`_apply_role_issue_convention_overrides`) splittet ihn im Disabled-Modus über
`_split_git_issue_naming_block` (`:204-227`) in `ISSUE_TITLE_FORMAT`, `ISSUE_LABEL_MAP` und
`ISSUE_CLOSING_KEYWORDS`; das Template `agents/1-generic/git.md:182-186` konsumiert
`{{ISSUE_LABEL_MAP}}`. Der zweite Fallback ist die Overlay-Konstante: liefert der Splitter
`None`, setzt `agent_sync.py:251-258` `LEGACY_ROLE_BLOCKS["git"]` ein; deren
`_LEGACY_GIT_LABEL_MAP` (`scripts/lib/issue_conventions.py:822`) enthält denselben Legacy-Text.
`render_issue_variables` selbst liefert im Disabled-Modus nur den neutralen
`__default__`-Block (`issue_conventions.py:1416-1417`) — die `git`-Map kommt ausschließlich
über das Overlay, nicht über `render_issue_variables`. Das Label
`type: bug` ist weder GitHub/Gitea-konform (flach bzw. `/`) noch GitLab-konform (`type::bug`;
`config/issue-adapters.yaml:27-29` bzw. `:70-73`).

Die Projektion selbst ist bereits implementiert und gepinnt:
`scripts/lib/issue_conventions.py:670-689` (`project_label`),
`tests/test_issue_conventions_resolver.py:334` (`type::bug`) und `:351` (`type/bug`). Der Defekt
liegt ausschließlich im Legacy-Fallback des Disabled-Modus und im Preset-Default.

## Ziel

1. **#1428:** Jeder Render- und Entscheidungs-Seam liest den effektiven Tier der **gewählten
   Surface**; eine `advisory`-Deklaration kappt `hook`/`plugin`/`permission` und kann nie
   hochgestuft werden. Ohne Profil-Auswahl bleibt der Output byte-identisch.
2. **#1201:** Kein Emissionspfad des Frameworks erzeugt ein Label-Literal mit `": "`.
   Der `git`-Block bleibt dreizeilig und konsumierbar; die plattformprojektierte Taxonomie
   (`ISSUE_TAXONOMY_TABLE`) bleibt die einzige Quelle echter Label-Namen.

Beide Fixes sind lokal begründet, einzeln revertierbar, ohne neuen gemeinsamen
Abstraktionslayer, ohne Schema-/Datenmodell-Änderung und ohne Bump.

## Nicht-Ziele

- **#1418:** Am HEAD behoben. `config/ai-providers.yaml:350-358` führt die Gemini-Strip-Liste,
  `:370-384` die `validate-allowed-keys`-Allowlist; `.gemini/agents/orchestrator.md:1-14` enthält
  nur noch `name`, `description`, `tools`, `model` plus den Provenance-Kommentar. Der
  Claude/OpenCode-Rest ist das Enhancement **#1429**.
- **#1374:** Fünf unabhängige Befundgruppen (dangling roles; 8 Keyword-Overlaps, u. a.
  `config/role-defaults.yaml:359` vs. `:1615-1616`, `:742` vs. `:1465`; laut Issue-Messung
  19 unreferenced Variablen, 11 unverified surfaces, 26 Consistency-Warnings) über 20+ Dateien.
  Kein kleiner sicherer Fix; wird in Teil-Issues zerlegt (Q5), nicht in dieser Welle umgesetzt.
- **#1430:** Der `gemini-cli`-Profil-Hook-Target ist ein neues Protokoll, kein Config-Tweak:
  `hooks.py:495-509` kennt nur `claude-code-json` und `antigravity-hooks-json`; die Gemini CLI
  erwartet laut Doku (abgerufen 2026-12-04, `https://geminicli.com/docs/hooks/`) einen
  `hooks`-Block in `.gemini/settings.json` mit eigener Event-Vokabel
  (`SessionStart`, `BeforeAgent`, `BeforeTool`, `AfterTool`, …) und einem
  Payload-Adapter. Zusätzlich kollidiert der Fix mit #1428 auf `providers.py`/`hooks.py`.
  Eigene Spec, nach #1428.
- **#1429:** Enhancement (Claude/OpenCode-Allowlists), eigener PR mit Rebaseline aller
  Agent-Renders.
- Refactorings/Formatierung außerhalb der Shortlist; alles `blocked`.

## Interface Contracts (Datei:Symbol, Signatur, Fehlerpfade)

### IC-1428-1 — `scripts/lib/providers.py::effective_runtime_gate_tier`

```python
def effective_runtime_gate_tier(
    provider: str,
    config: dict,
    provider_config: dict,
    capabilities: object,
) -> str
```

- Auflösung: `declared = surface_view.resolve_runtime_gate(provider, config,
  provider_config, capabilities)`; `tier = provider_runtime_gate_tier(pc,
  per_provider_caps)` mit `pc = provider_config.get(provider)`.
- **Capability-Extraktion (F5/R2-2):** `capabilities` ist die vollständige Registry
  (`load_provider_capabilities`), optional in der gewrappten Dokumentform
  (`{"capabilities": {...}}`, Präzedenz `surface_view._capability_value:174-183`).
  `per_provider_caps` wird mit einem Mapping-Guard extrahiert:
  `doc = capabilities if isinstance(capabilities, Mapping) else {}`,
  `table = doc.get("capabilities") if isinstance(doc.get("capabilities"), Mapping) else doc`,
  `per_provider_caps = table.get(provider, {})` (nicht-Mapping → `{}`, kein `AttributeError`).
  Die Registry darf **nicht** direkt an `provider_runtime_gate_tier` weitergereicht werden
  (sonst fiele ein Provider mit `runtime_gate: permission` und ohne Flags still auf
  `advisory`, z. B. Opencode: `ai-providers.yaml:417` `has_hooks: false`, `:453`
  `has_plugins: false`, `provider-capabilities.yaml:222` `runtime_gate: permission`).
- **Kappungsregel (Q2):** `return "advisory" if declared == "advisory" else tier`.
  Eine Surface-Deklaration darf nur schwächen, nie verstärken; `hook`/`plugin`/`permission`
  bleiben der Flag-Auflösung überlassen. Damit ist die bestehende
  `runtime_gate_status`-Semantik (`runtime_gate_status.py:57-58`) die eine Quelle.
- Import: `providers.py:19` importiert bereits `apply_surface_profiles` aus `surface_view`;
  die Importzeile wird um `resolve_runtime_gate` erweitert. Es gibt **keinen** Zyklus
  (`surface_view.py:35-40` importiert nur `copy`, `typing`, `.errors`), daher kein
  funktionslokaler Import (F7).
- **Fehlerpfad:** `UnknownSurfaceProfile` propagiert unverändert (ein unbekanntes Profil ist
  bereits beim Registry-Load ein Sync-Fehler, `surface_view.apply_surface_profiles`). Kein
  stiller Fallback auf den provider-weiten Tier. Eine leere/nicht lesbare Registry ist kein
  Fehler: `declared` fällt dann auf `advisory` zurück (fail-safe), `tier` auf die Flags.
- Provider-agnostisch: keine Provider-/Profilnamen im Code (AC-1428.12).

### IC-1428-2 — `providers.runtime_gate_vars` / `shared_runtime_gate_vars`

```python
def runtime_gate_vars(pc, capabilities, config, *, tier: str | None = None) -> dict
def shared_runtime_gate_vars(
    shared_users, provider_config, capabilities_config, config,
    *, declared_by_user: dict[str, str] | None = None,
) -> dict
```

- `tier is None` → bisheriges Verhalten (`provider_runtime_gate_tier(pc, capabilities)`);
  andernfalls wird der übergebene effektive Tier gebündelt. Der Fünf-Key-Vertrag von
  `_runtime_gate_bundle` (`providers.py:1180-1213`) ist unverändert.
- `shared_runtime_gate_vars` faltet weiterhin selbst: pro Sharer wird
  `effective_runtime_gate_tier`-äquivalent gekappt (`declared_by_user.get(user)`), dann
  `weakest_runtime_gate_tier` (`runtime_gate.py:61-70`). Fehlt `declared_by_user`, bleibt das
  bisherige Verhalten.
- **Fehlerpfad:** nicht-Mapping-Argumente degradieren wie bisher zu `{}`/`advisory`. Ein
  nicht-Mapping `declared_by_user` wird als `{}` behandelt (kein `AttributeError`); ein
  fehlender Eintrag für einen Sharer bedeutet „keine Kappung“ (Flags-Tier), kein stilles
  `advisory`.

### IC-1428-3 — Render-Seams

- `sync_pipeline.py:834-836` und `:1595-1596`: vollständige Capability-Registry laden
  (`load_provider_capabilities(agent_meta_root)`), `caps = registry.get(provider, {})`,
  `tier = effective_runtime_gate_tier(provider, config, provider_config, registry)`,
  `runtime_gate_vars(pc, caps, config, tier=tier)`.
- `cli_commands.py:301-306`: identisch im Test-Repo-Pfad (Spiegel des Produktions-Seams).
- `context.py:2789-2796`: `declared_by_user = {p: resolve_runtime_gate(p, config,
  provider_config, capabilities) for p in active_shared_users}` und an
  `shared_runtime_gate_vars(..., declared_by_user=…)` übergeben.
- `orchestrator_strict.py:256-258`: `tier = effective_runtime_gate_tier(provider, config,
  provider_config, capabilities)`; Findings-Text und Severity unverändert.
- **Fehlerpfad (F16):** Alle Seams propagieren `UnknownSurfaceProfile` (kein `try/except`);
  die Registry-Ladefehler bleiben beim bestehenden `load_provider_capabilities`-Fail-safe
  (`{}`), der Helper liefert dann `advisory` für die Deklaration und das Flag-Tier für die
  Entscheidung. Kein Seam schreibt bei einem Fehler.
- **Nicht geändert (auditiert):** `sync_pipeline.py:1766` und `cli_commands.py:351`
  (`== "permission"`-Zweig), `isolation.py:528/1318/2018`, `topology.py:124`. Begründung:
  diese Zweige reagieren auf `permission`/`plugin` bzw. auf `tier != "permission"`
  (`isolation.py:2051/2075/2099`); laut AC-1428.7 deklariert heute keine Surface
  `permission` oder `plugin`, und `advisory` kann `permission` nicht vortäuschen. Die
  Kopplung ist als R8 dokumentiert.
  `hooks.py`/`hook_plugins.py`/`auto_commit.py`/`subagent_permissions.py`/`repo_containment.py`
  nutzen `provider_hooks_supported` („kann dieser Provider Hook-Skripte ausführen“), nicht den
  Gate-Tier; eine Änderung würde Hooks deaktivieren statt den Tier zu korrigieren.

### IC-1201-1 — `scripts/lib/conventions.py::_render_git_issue_naming`

- Signatur unverändert (`spec: dict` → `str`), Ausgabe bleibt **genau drei Zeilen** (der
  Splitter `agent_sync.py:204-227` verlangt drei `\n`-getrennte Zeilen mit den Präfixen
  `**Issue-Titel-Format:** `, `**Labels:** `, `**Closing-Keywords:** `).
- Namespace-Verarbeitung (`spec.get("labels") or {}`; explizites YAML-`null` darf keinen
  `AttributeError` auslösen, F11):
  - nicht-leer und ohne `": "` → unverändert emittieren
    (``**Labels:** `<namespace>` (Namespace-Label je Issue-Type).``). Damit bleibt der
    Admin-UI-Consumer-Pin `labels.namespace → GIT_ISSUE_NAMING_BLOCK`
    (`tests/test_admin_ui_conventions_overrides_section.py:13,16`) gültig.
  - leer oder enthält `": "` → neutrale Zeile
    `**Labels:** exactly one label per issue type from the project's label taxonomy.`
    Kein `": "`-Literal, kein Rohwert.
- **Fehlerpfad:** kein Crash (`labels: null` → leere Map), keine Ausgabe des Legacy-Strings.
- **Bewusste Invarianten-Abweichung:** `tests/test_conventions_migration_invariant.py:1-6`
  erklärt den Default-Preset für byte-identisch zu `git.md`; der Test pinnt jedoch nur die
  **Abwesenheit** des Blocks bei inaktiver `git`-Rolle (`:81-87`) und keine Label-Zeile. Die
  Änderung der Labels-Zeile ist damit testseitig erlaubt, muss aber im Commit-Body als
  bewusste Abweichung benannt werden (Präzedenz: `docs/plans/2026-11-11-phase-f-label-taxonomy.md:186`).

### IC-1201-2 — `scripts/lib/issue_conventions.py::_LEGACY_GIT_LABEL_MAP`

- Konstante (`:822`) wird auf dieselbe neutrale Zeile gesetzt. Sie ist der Fallback, wenn
  `_split_git_issue_naming_block` `None` liefert.

### IC-1201-3 — `scripts/lib/config.py` Migrations-Warnung

- In `_build_convention_variables` (Render-Loop `:3683-3689`) wird nach
  `resolve_conventions` der effektive `conventions.issues.labels.namespace` geprüft.
- Enthält er `": "` → genau eine `_conv_log.warning` **pro `build_variables()`-Aufruf** mit
  Domäne, altem Wert und Verweis auf `issue-conventions`/`#1201`. Read-only; kein
  Config-Schreibzugriff. (Nicht „pro Sync-Lauf“: `build_variables` läuft auch im
  Test-Repo-Pfad, `cli_commands.py:285-286`, F10.)
- Da die Presets den Key nicht mehr deklarieren (IC-1201-4), warnt nur ein Projekt-Override.
- **Fehlerpfad:** mehrfaches Vorkommen in mehreren Domänen → eine Warnung je Domäne.

### IC-1201-4 — `config/conventions-presets.yaml`

- Die drei `labels:`-Blöcke (`:58-59`, `:95-96`, `:127-128`) werden entfernt. Die Presets
  deklarieren damit keinen Label-Namespace mehr; die Taxonomie ist die Quelle.
- `title_format`, `types`, `closing_keywords`, `language` bleiben unverändert.

## Datenfluss

```
#1428
provider-options.<P>.surface-profile
  → surface_view.selected_surface_profile → ai-providers surface-profiles
  → surface_view.resolve_runtime_gate (declared: hook|advisory)
  → providers.effective_runtime_gate_tier (declared advisory kappt Flags-Tier)
  → providers.runtime_gate_vars(tier=…) → GATE_* → rules/context/agents
  → orchestrator_strict-Finding
  (--validate: runtime_gate_status bleibt Referenz für dieselbe Kappung)

#1201
conventions-presets.yaml (kein labels.namespace mehr)
  → conventions._render_git_issue_naming → GIT_ISSUE_NAMING_BLOCK (3 Zeilen, neutraler Fallback)
  → agent_sync._apply_role_issue_convention_overrides (Disabled-Modus)
  → ISSUE_LABEL_MAP → Template `agents/1-generic/git.md`
  (Enabled-Modus unverändert: ISSUE_TAXONOMY_TABLE mit project_label, GitHub type/bug,
   GitLab type::bug)
```

Sync-Nebeneffekt (nur #1201): `.meta-config/generated-file-hashes.json` und
`tests/fixtures/ac01-baseline/hashes.json` ändern sich für die `git`-Agent-Renders.

## Acceptance Criteria (nummeriert, testbar)

Alle ACs laufen auf dem jeweiligen PR-Branch gegen den Basis-Commit. Das genannte
`pytest -q <datei>` ist das minimale Gate.

### #1428 (PR-A)

- **AC-1428.1** Given `provider-options.Gemini.surface-profile: gemini-cli`, When
  `effective_runtime_gate_tier("Gemini", config, pcfg, CAPS)` läuft, Then `advisory`;
  mit `antigravity` → `hook`; ohne Profil → `hook`
  (`tests/test_provider_capabilities_surface.py`, erweitert).
- **AC-1428.2** Given Opencode (`runtime_gate: permission`, keine Flags) und die
  gewrappte Registry-Form (`{"capabilities": …}`), When
  `effective_runtime_gate_tier("Opencode", …)` läuft, Then `permission` — der Helper darf die
  Registry nicht direkt an `provider_runtime_gate_tier` durchreichen (F5).
- **AC-1428.3** Given **alle** registrierten Provider ohne Profil-Auswahl, When
  `effective_runtime_gate_tier(...)` und `provider_runtime_gate_tier(...)` je Provider
  verglichen werden, Then sind sie identisch (F8-Non-Regression des neuen Pfads).
- **AC-1428.4** Given ein Provider ohne Profil-Auswahl, When `runtime_gate_vars(pc, caps, {})`
  ohne `tier` läuft, Then ist das Ergebnis dict-gleich zum Stand vor der Änderung
  (Hook→`GATE_ENFORCED=true`, Permission→`GATE_PARTIAL=true`, Advisory→`GATE_ADVISORY=true`;
  Pin in `tests/test_runtime_gate_config.py`).
- **AC-1428.5** Given ein Scratch-Projekt mit nur Gemini und Profil `gemini-cli`, When
  `sync.py --init` läuft, Then enthält `AGENTS.md` `# CRITICAL GATE (advisory)` und **nicht**
  `Keine Ausnahmen`; mit `antigravity` enthält es `# CRITICAL GATE` und `Keine Ausnahmen`
  (`tests/test_gemini_profiles.py`, bestehendes `_render`-Fixture `:190-213`).
- **AC-1428.6** Given dasselbe Scratch-Projekt mit `orchestrator.mode: strict` und
  `require-runtime-gate: true`, When der `orchestrator-strict`-Check läuft, Then erzeugt
  `gemini-cli` ein Finding der Severity `ERROR` (Tier `advisory`), `antigravity` keines
  (`tests/test_orchestrator_strict_visibility.py`, erweitert).
- **AC-1428.7** Given `config/provider-capabilities.yaml`, When ein Test alle
  `runtime-gate-by-surface`-Werte sammelt, Then ist jeder Wert in `{advisory, hook}`; kein
  Provider mit `runtime_gate: permission` deklariert eine Surface-Map. Damit sind die
  unveränderten `permission`/`plugin`-Zweige nachweislich unbeeinflusst (Kopplung siehe R8).
- **AC-1428.8** Given alle Provider × Surface-Maps, When
  `RANK(effective_runtime_gate_tier(...)) <= RANK(resolve_runtime_gate(...))` geprüft wird,
  Then gilt die Monotonie für jede Kombination (`runtime_gate.RUNTIME_GATE_TIER_RANK`; F9).
- **AC-1428.9** Given die vier Seam-Dateien, When der Test sie liest, Then rufen
  `sync_pipeline.py`, `cli_commands.py`, `context.py` und `orchestrator_strict.py`
  `effective_runtime_gate_tier` (bzw. `declared_by_user`) auf. Die Allowlist direkter
  `provider_runtime_gate_tier`-Aufrufe ist exakt: `providers.py` (Definition/Bündel),
  `runtime_gate_status.py` (Anzeige), `isolation.py` (`:528/1318/2018`),
  `topology.py` (`:124`), `sync_pipeline.py:1766`, `cli_commands.py:351` (Allowlist;
  Begründung siehe IC-1428-3/R8) sowie Tests (F3).
- **AC-1428.10** Given ein gemeinsamer Context-File mit zwei aktiven Sharern, von denen einer
  `gemini-cli`/`advisory` rendert, When `shared_runtime_gate_vars(..., declared_by_user=…)`
  läuft, Then ist der gefaltete Tier `advisory`; ohne `declared_by_user` ist das Ergebnis
  identisch zum Stand vor der Änderung (`tests/test_runtime_gate_rendering.py`, R2-6).
- **AC-1428.11** Given `gemini-cli`, `antigravity` und kein Profil, When
  `runtime_gate_status_lines(...)` und `effective_runtime_gate_tier(...)` laufen, Then stimmt
  das State-Suffix (`enforced`/`partial`/`advisory`) mit dem Helper-Tier überein (Parität der
  beiden Kappungspfade; `tests/test_provider_capabilities_surface.py:70-90`).
- **AC-1428.12** Given `scripts/lib/surface_view.py`, When
  `test_resolver_has_no_provider_or_profile_literals` (`tests/test_gemini_profiles.py:416-432`)
  läuft, Then ist das Modul literal-frei. `providers.py` wird **nicht** in die
  Modul-Parametrisierung aufgenommen: es enthält Bestands-Literale (`"Claude"` als
  Fallback-Registry-Key `:395` und als Default `:969`), die nicht in diesem Scope liegen
  (R2-1). Ein funktionsbezogener AST-Check ist optional, nicht Pflicht.
- **AC-1428.13** Given der Branch, When
  `python -m pytest -q tests/test_provider_capabilities_surface.py
  tests/test_runtime_gate_config.py tests/test_runtime_gate_rendering.py
  tests/test_gemini_profiles.py tests/test_orchestrator_strict_visibility.py` läuft, Then grün.

### #1201 (PR-B)

- **AC-1201.1** Given `issue-conventions` disabled (Self-Host-Default), When
  `build_variables({}, REPO_ROOT)` und der `git`-Render laufen, Then enthält die
  `**Labels:**`-Zeile des `GIT_ISSUE_NAMING_BLOCK` kein Backtick-Token der Form
  `<axis>: <value>` und keinen `type: `-Substring; die unveränderte Titel-Zeile
  (`` `<type>: <description>` ``) ist ausdrücklich ausgenommen (F1).
- **AC-1201.2** Given ein Projekt-Override `conventions.issues.labels.namespace:
  "type: {type}"`, When **ein** `build_variables(...)`-Aufruf mit `capsys` läuft, Then enthält
  der Block die neutrale Zeile, der Legacy-String erscheint nirgends, und `stderr` enthält
  genau eine Warnung mit `issue-conventions` und `#1201`
  (`tests/test_issue_label_namespace.py`, neu; F10).
- **AC-1201.3** Given ein Projekt-Override `labels.namespace: "kind/{type}"`, When gerendert
  wird, Then enthält der Block ``**Labels:** `kind/<type>` …`` (Consumer bleibt erhalten,
  Admin-UI-Pin `tests/test_admin_ui_conventions_overrides_section.py` grün).
- **AC-1201.4** Given `config/conventions-presets.yaml`, When ein Test die Presets lädt, Then
  deklariert keines der drei Presets `issues.labels.namespace`.
- **AC-1201.5** Given die aktivierte Taxonomie mit GitHub-Adapter, When
  `project_label(type_axis, "bug", projection)` läuft, Then `type/bug`; mit GitLab-Adapter
  (`scoped-labels`) → `type::bug` (bestehende Pins
  `tests/test_issue_conventions_resolver.py:334,351` bleiben grün).
- **AC-1201.6** Given der Branch, When
  `python -m pytest -q tests/test_issue_conventions_golden.py
  tests/test_issue_label_namespace.py tests/test_issue_conventions_role_blocks.py
  tests/test_admin_ui_conventions_overrides_section.py tests/test_git_sentinel_gh_scope.py
  tests/test_opencode_v2_surface.py::test_ac_t4_fixtures_unchanged
  tests/test_opencode_v2_surface.py::test_fixture_tree_digests_consistent
  tests/test_project_context_injection_render.py::test_golden_gate_file_untouched_by_this_issue`
  läuft, Then grün; `tests/fixtures/slimming-golden/git.md:158` und
  `tests/fixtures/git-payload-attribution/git.md:152` tragen die neutrale Zeile (F2/R2-5).
- **AC-1201.7** Given der Branch nach dem Sync, When `python3 scripts/sync.py --check` läuft,
  Then Exit 0; die einzigen geänderten versionierten Render-/Fixture-Artefakte sind:
  `tests/fixtures/slimming-golden/git.md`,
  `tests/fixtures/git-payload-attribution/git.md`,
  die neun git-Einträge in `tests/fixtures/ac01-baseline/hashes.json`
  (7 `git.md`: Claude/Continue/Gemini/KimiCode/Mammouth/Opencode/ZCode, plus
  `Codex/.codex/agents/git.toml` und `Copilot/.github/agents/git.agent.md`),
  die drei `git.md`-Einträge in `.meta-config/generated-file-hashes.json`
  (`.claude`, `.gemini`, `.opencode`) sowie die beiden Tree-Digest-Literale für
  `ac01-baseline` und `slimming-golden` in `tests/test_opencode_v2_surface.py:5613-5617`
  (`test_ac_t4_fixtures_unchanged`, F2) und das Golden-Corpus-Digest-Literal
  `_GOLDEN_CORPUS_SHA256` in `tests/test_project_context_injection_render.py:950`
  (`test_golden_gate_file_untouched_by_this_issue`).
- **AC-1201.8** Given der Branch, When `python3 scripts/sync.py --validate` läuft, Then Exit 0
  ohne `placeholder`-Findings; die Spec-/Plan-Traceability wird separat mit
  `python3 scripts/sync.py --validate-spec-plan` geprüft (F13). (Hinweis:
  `--validate-spec-plan` ist auf diesem Branch vakuum — nur Exit-Code, kein
  Traceability-Beleg.)

## Fix-Topologie / Unabhängigkeit

- **PR-A (#1428)** und **PR-B (#1201)** sind dateidisjunkt; keine gemeinsame Datei.
- Innerhalb PR-A sind die vier Seams unabhängig, teilen aber den neuen Helper. Reihenfolge:
  Helper + Tests → Seams → Render-Tests.
- Innerhalb PR-B: Preset + beide Legacy-Konstanten + Renderer zuerst (ein Commit), dann
  Warnung, dann Golden/Hash-Refresh (ein Commit). Der Hash-Commit ist der einzige
  Rebaseline-Zyklus.
- Keine öffentliche Schnittstelle, kein Schema, kein Datenmodell. Klassen: PR-A **L**
  (10 Dateien), PR-B **L** (12 Dateien) → Review-Loop für **beide** verbindlich. Die
  qualitativen XL-Kriterien (öffentlicher Contract, Schema, >1 Subsystemgrenze mit Design)
  greifen nicht: der Helper ist intern und additiv, der Default-Output bleibt identisch. Die
  Summe (22) entsteht aus zwei unabhängigen, disjunkten Bounded-Sets und wird nicht als ein
  XL-Task zugeschnitten.

## Shortlist

| Issue | Root Cause (verifiziert) | Dateien | Risiko | Test / Gate |
|---|---|---|---|---|
| **#1428** | Render-/Entscheidungs-Seams nutzen `provider_runtime_gate_tier` statt der Surface-Deklaration (`providers.py:1226`, `:1257`; `orchestrator_strict.py:258`); `runtime_gate_status.py:50-58` kappt nur die Anzeige | **10** | mittel | 5 Testdateien (AC-1428.13) |
| **#1201** | Disabled-Fallback `_LEGACY_GIT_LABEL_MAP` (`issue_conventions.py:822`) + Preset-Default (`conventions-presets.yaml:59/96/128`) → `conventions.py:290` emittiert `type: <type>` | **12** | niedrig | 7 Dateien + 3 Node-IDs + `--check`/`--validate` (AC-1201.6/.7/.8) |

### Dateiliste PR-A (#1428), 10

1. `scripts/lib/providers.py`
2. `scripts/lib/sync_pipeline.py`
3. `scripts/lib/cli_commands.py`
4. `scripts/lib/context.py`
5. `scripts/lib/consistency/orchestrator_strict.py`
6. `tests/test_provider_capabilities_surface.py`
7. `tests/test_runtime_gate_config.py`
8. `tests/test_gemini_profiles.py`
9. `tests/test_runtime_gate_rendering.py` (Shared-Context-/Default-Pin, R2)
10. `tests/test_orchestrator_strict_visibility.py` (AC-1428.6)

### Dateiliste PR-B (#1201), 12

1. `config/conventions-presets.yaml`
2. `scripts/lib/conventions.py`
3. `scripts/lib/issue_conventions.py`
4. `scripts/lib/config.py`
5. `tests/test_issue_conventions_golden.py`
6. `tests/test_issue_label_namespace.py` (neu)
7. `tests/fixtures/slimming-golden/git.md`
8. `tests/fixtures/git-payload-attribution/git.md`
9. `.meta-config/generated-file-hashes.json`
10. `tests/fixtures/ac01-baseline/hashes.json`
11. `tests/test_opencode_v2_surface.py` (nur `_FIXTURE_TREES`-Digests `:5613-5617`, F2)
12. `tests/test_project_context_injection_render.py` (nur `_GOLDEN_CORPUS_SHA256:950`)

## PR-/Commit-Struktur

- **PR-A:** Branch `fix/bugfix-wave-2-2026-12-04` ab `origin/main`.
  Commits:
  1. `fix(providers): resolve the effective runtime gate per surface` (#1428 Helper + Tests)
  2. `fix(sync): render the selected surface runtime tier` (#1428 Seams)
  3. `test(gemini): pin advisory gate text for gemini-cli` (#1428 Render-Pin + Strict-Check)
  PR-Body: `Closes #1428`.
- **PR-B:** Branch `fix/bugfix-wave-2b-2026-12-04`, nach dem Merge von PR-A erneut von
  `main`. Commits:
  1. `fix(conventions): stop emitting legacy label namespaces` (#1201)
  2. `fix(config): warn on legacy issue label namespaces` (#1201)
  3. `chore: refresh git render hashes, fixtures and ac01 baseline` (Dateien 7–12)
  PR-Body: `Closes #1201`.
- **Kein Bump-Commit.** Conventional Commits, Englisch, Imperativ, ≤72 Zeichen, kein BOM.
- **Split-Begründung:** Zusammen wären es 22 Datei-Berührungen und zwei unabhängige
  Rebaseline-/Test-Oberflächen. Zwei PRs halten jeden Fix einzeln revertierbar und den
  #1201-Hash-/Fixture-Refresh isoliert; jeder PR bleibt ≤ 20 Dateien (kein XL).

## Verifikationsplan

**V0 — Preflight (pro PR, vor dem ersten Commit).** Branch vom aktuellen `origin/main`
abzweigen; jede Zeilenangabe dieser Spec prüfen, insbesondere
`grep -n "runtime-gate-by-surface" config/provider-capabilities.yaml`,
`grep -n "provider_runtime_gate_tier" scripts/lib/providers.py scripts/lib/consistency/orchestrator_strict.py`,
`grep -n "namespace:" config/conventions-presets.yaml`,
`grep -n "_LEGACY_GIT_LABEL_MAP" scripts/lib/issue_conventions.py`,
`grep -rn "GIT_ISSUE_NAMING_BLOCK" agents/ scripts/lib/agent_sync.py`.
Abweichungen als Drift-Liste in den PR-Body.

**V1 — Modul-Tests.** PR-A: AC-1428.13. PR-B: AC-1201.6.
**V2 — Render/Validierung.** PR-A: `python3 scripts/sync.py --check` muss vor und nach dem
Fix Exit 0 sein (kein Profil ⇒ keine Output-Änderung); zusätzlich ein Scratch-Render mit
`gemini-cli`/`antigravity` (AC-1428.5). PR-B: `--check` vor dem Fix als Baseline notieren,
nach Sync + Rebaseline Exit 0; `--dry-run`-Allowlist = die sechs in AC-1201.7 genannten
Render-/Fixture-/Hash-Ziele, keine weiteren versionierten Pfade.
**V3 — Secret-Scan** über die im jeweiligen Commit enthaltenen Dateien; Finding blockiert.
**V4 — Vollsuite** `python -m pytest -q` je PR; Baseline-Rotstellen dokumentieren.

## Risiken

- **R1 — #1428 Default-Identität.** Ein versehentlich provider-weit gekappter Tier würde alle
  Renders ändern. Mitigation: AC-1428.3 (Provider-Identity) und AC-1428.4 (Bundle-Pin) plus
  `--check` vor/nach in V2; die Kappungsregel greift nur bei `declared == "advisory"`.
- **R2 — #1428 Shared-Context.** `AGENTS.md` kann von mehreren Providern geteilt werden; die
  Weakest-Fold-Logik muss erhalten bleiben. Mitigation: `shared_runtime_gate_vars` faltet
  weiterhin selbst (IC-1428-2), Test AC-1428.10 in `test_runtime_gate_rendering.py`.
- **R3 — #1428 unknown profile.** `resolve_runtime_gate` wirft `UnknownSurfaceProfile`; die
  Seams dürfen den Fehler nicht schlucken. Mitigation: kein `try/except` in IC-1428-1; der
  bestehende `apply_surface_profiles`-Fehler bleibt der erste.
- **R4 — #1201 Golden-/Hash-Drift.** Neun `git`-Renders ändern sich (7 `git.md` plus Codex `git.toml` und Copilot `git.agent.md`). Mitigation:
  AC-1201.7 listet die exakten Ziele; kein pauschales `--write`, Rebaseline nur für `git`.
- **R5 — #1201 Splitter.** Eine zweizeilige Ausgabe würde `_split_git_issue_naming_block`
  brechen und den Custom-Override-Pfad still auf die Konstante zurückfallen lassen.
  Mitigation: neutrale Zeile statt Weglassen; AC-1201.6.
- **R6 — Kein Bump ⇒ verzögerte Auslieferung.** Beide Fixes erreichen Konsumenten erst beim
  nächsten Sync (bzw. Release-Pin für Standalone). Bewusst akzeptiert.
- **R7 — Evidenz-Drift.** Zeilen wurden ohne ausführbares Git geprüft. Mitigation: V0.
- **R8 — #1428 Kopplung an eine Config-Invariante (F15).** Die unveränderten
  `permission`/`plugin`-Zweige sind nur sicher, solange keine Surface-Map auf einem
  `permission`-Provider liegt (AC-1428.7). Wird diese Invariante je verletzt, divergieren
  Render (gekappt) und `isolation.py`/`topology.py` (schreiben weiter); dann müssen beide
  Module im selben Change mitgeführt werden. Der Test aus AC-1428.7 verhindert das stille
  Eintreten.

## Offene Fragen

- **Q1 — Ein PR oder zwei?** *Empfehlung/Default:* zwei sequenzielle PRs (A #1428, B #1201),
  da der #1201-Hash-Refresh sonst den #1428-Review verwässert.
- **Q2 — #1428 Kappungsregel: nur `advisory` oder generisches Weakest-of?**
  *Default:* nur `advisory` kappt. Begründung: heute existieren ausschließlich
  `advisory`/`hook`-Surface-Werte; ein generisches Minimum könnte künftig `plugin` auf
  `permission` herabstufen und damit OpenCode-Verhalten ändern.
- **Q3 — #1201: `GIT_ISSUE_NAMING_BLOCK` ganz pensionieren oder Feld behalten?**
  *Default:* Feld behalten und sanieren (IC-1201-1), damit der Admin-UI-Consumer-Pin und
  Custom-Namespaces ohne `": "` weiter funktionieren; keine Taxonomie-Projektion in den Block
  (die lebt in `ISSUE_TAXONOMY_TABLE`).
- **Q4 — #1430 jetzt mitnehmen?** *Default:* nein, eigene Spec nach #1428/#860.
- **Q5 — #1374 splitten?** *Default:* ja, fünf Teil-Issues entlang der Befundgruppen
  (dangling roles / routing overlaps / unreferenced variables / surface verification /
  consistency warnings).

## ADRs (Entscheidungen dieses Specs)

| ADR | Kontext | Entscheidung | Konsequenzen |
|---|---|---|---|
| **ADR-1** | #1428 | Ein Surface-Tier darf nur schwächen (`advisory` kappt), nie verstärken | Default-Output byte-identisch; OpenCode-`permission`/`plugin` unberührt |
| **ADR-2** | #1428 | Helper in `providers.py`; der bestehende Top-Level-Import `providers.py:19` wird um `resolve_runtime_gate` erweitert | Kein Zyklus (`surface_view.py:35-40` importiert keine providers-Symbole), eine Tier-Quelle |
| **ADR-3** | #1428 | `permission`/`plugin`-Zweige und `provider_hooks_supported`-Konsumenten bleiben unverändert | Kleiner Diff; AC-1428.7 + R8 belegen die Unbeeinflussbarkeit |
| **ADR-4** | #1201 | Legacy-Namespace wird saniert, nicht projiziert; Taxonomie bleibt die Label-Quelle | Dreizeiliger Block, Custom-Namespaces ohne `": "`, Admin-UI-Pin bleibt |
| **ADR-5** | #1201 | Presets deklarieren keinen Namespace mehr; Projekt-Overrides warnen | Einmalige Warnung, kein stilles Umbenennen |
| **ADR-6** | Welle | Kein Versions-Bump; zwei PRs; ein Rebaseline-Zyklus in PR-B | Auslieferung beim nächsten Sync/Release |

## Trace-Anker

`spec-id: SPEC-bugfix-wave-2-2026-12-04`

Der Plan trägt als Trace-Verweis **einen reinen Pfad**:
`**Spec:** docs/specs/2026-12-04-bugfix-wave-2-spec.md` (der Validator prüft
`(project_root / ref).exists()`, `spec_plan.py:409-431`); die `spec-id` steht zusätzlich als
Text/Trace-Anker im Plan. Kein `**Spec:** SPEC-…`-Kurzform-Eintrag (F6; Präzedenz
`docs/plans/2026-12-03-bugfix-bundle-plan.md:432`).
