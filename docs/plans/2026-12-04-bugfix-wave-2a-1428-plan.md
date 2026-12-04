---
pipeline_stages:
  implement: 1   # Stage `implement` (plan-driven) startet bei Task 1 (Helper); Tasks 1-5 sind der PR-A-Umfang
status: umgesetzt (2026-12-04)
date: 2026-12-04
spec-id: SPEC-bugfix-wave-2-2026-12-04
klasse: L
branch: fix/bugfix-wave-2-2026-12-04
base-commit: 1f87db03
closes:
  - "#1428"
---

# Bugfix-Welle 2 / PR-A (#1428) — Implementation Plan

> Status: geplant (2026-12-04). Spec-ID: `SPEC-bugfix-wave-2-2026-12-04`. Branch
> `fix/bugfix-wave-2-2026-12-04`, Basis `1f87db03`. **Nur PR-A (#1428)**: 10 Dateien
> (5 Source, 5 Test). `#1201`/PR-B und `#1430` sind ausdrücklich nicht Teil dieses Plans.
> Alle Datei:Zeilen-Angaben der Spec sind symbolisch; sie wurden für diesen Plan am
> Arbeitsbaum gegen `1f87db03` geprüft (Drift-Liste unter „Spec-Drift (V0-Ergebnis)").

**Goal:** Jeder Render- und Entscheidungs-Seam löst den Runtime-Gate-Tier der **gewählten
Surface** auf, statt den provider-weiten Tier zu lesen; eine `advisory`-Deklaration der
Surface kappt den Flag-Tier und kann ihn nie verstärken. Ohne Profil-Auswahl bleibt der
Default-Output byte-identisch.

**Architecture:** Ein additiver, interner Helper `effective_runtime_gate_tier` in
`scripts/lib/providers.py` (eine Tier-Quelle, ADR-2). Er kapselt
`surface_view.resolve_runtime_gate` (deklarierter Surface-Wert) und
`provider_runtime_gate_tier` (Maschinen-Flags) und kappt ausschließlich
`advisory` (Q2/ADR-1). Die vier Seams konsumieren den Helper bzw. den daraus
abgeleiteten `declared_by_user`-Fold; `provider_runtime_gate_tier` bleibt an seinen
bestehenden Aufrufstellen unverändert (ADR-3, R8). Kein neuer gemeinsamer Layer, kein
Schema, kein Datenmodell, kein Bump.

**Tech Stack:** Python 3.9 (Stdlib + PyYAML), pytest, YAML-Registry
(`config/provider-capabilities.yaml`, `config/ai-providers.yaml`), Markdown-Templates mit
`{{#if GATE_*}}`-Blöcken, `scripts/sync.py` als CLI.

**Spec:** docs/specs/2026-12-04-bugfix-wave-2-spec.md

**Spec-ID (Trace-Anker):** `SPEC-bugfix-wave-2-2026-12-04`

**Estimated effort:** `effort-estimator` (Textverweis, keine eigene Schätzung) — Klasse L
über 10 Dateien, aber ein additiver Helper plus vier mechanische Seam-Umstellungen; der
kritische Pfad ist Task 3 (vier Seams, davon einer mit Shared-Context-Fold), Task 5 ist
reine Verifikation. Kein Rebaseline-Zyklus (Default-Output unverändert).

**Assumptions:** (1) `sync.py --check` ist auf `1f87db03` Exit 0 — wenn nicht, ist das
eine Baseline-Rotstelle und **kein** PR-A-Rebaseline (STOP, Meldung an den Orchestrator).
(2) `load_provider_capabilities` liefert die entpackte Provider-Map (verifiziert:
`providers.py:463-489`), der Helper akzeptiert zusätzlich die gewrappte Dokumentform.
(3) Kein Provider außer Gemini deklariert heute `runtime-gate-by-surface` (verifiziert:
einziger Treffer `provider-capabilities.yaml:310`), daher ist die Kappungsregel für alle
übrigen Provider ein No-op. (4) `resolve_runtime_gate` wirft `UnknownSurfaceProfile`
unverändert weiter — kein Seam fängt sie (F16/R3).

**Re-Planning:** Nach Task 3 (Seams) prüfen, ob die vier Seams den Helper tatsächlich ohne
Fallback aufrufen und ob `--check` noch Exit 0 ist; nach Task 4 prüfen, ob die
Render-Pins die Kappung belegen und nicht nur den Text. Nach jedem Task: Annahmen (1)–(4)
gegen den Baum prüfen, Plan anpassen statt einfrieren.

## Global Constraints

- **Scope geschlossen:** genau die 10 Dateien aus Spec §„Dateiliste PR-A (#1428), 10".
  Keine zusätzliche Testdatei, kein `conftest.py`, kein Fixture, kein Hash-Manifest,
  kein `VERSION`/`CHANGELOG.md`/`agent-meta-version`.
- **Default-Output byte-identisch (R1):** ohne `provider-options.<P>.surface-profile`
  darf sich kein gerendertes Artefakt ändern. Nachweis: `python3 scripts/sync.py --check`
  vor Task 1 und nach Task 4 jeweils Exit 0, plus leerer `git status --porcelain`
  (einzige Ausnahme: diese Plandatei).
- **Kappungsregel nur `advisory` (Q2/ADR-1):** `return "advisory" if declared == "advisory"
  else tier`. Kein generisches Minimum; `plugin`/`permission` werden nie herabgestuft.
- **Provider-agnostisch (AC-1428.12):** kein Provider-/Profilname im geänderten Code;
  `surface_view.py` bleibt literal-frei (bestehender Test), `providers.py` wird **nicht**
  in die AST-Parametrisierung aufgenommen (R2-1).
- **Kein `try/except` um `resolve_runtime_gate`** in den Seams (F16/R3): ein unbekanntes
  Profil ist ein Sync-Fehler, kein stiller Fallback.
- **Allowlist direkter `provider_runtime_gate_tier`-Aufrufe** (AC-1428.9) bleibt
  unverändert: `providers.py` (Definition + Bündel), `consistency/runtime_gate_status.py`,
  `isolation.py:528/1318/2018`, `consistency/topology.py:124`,
  `sync_pipeline.py:1766`, `cli_commands.py:351`. Diese Stellen werden **nicht** editiert.
- **TDD-Reihenfolge:** je Task Test zuerst rot, dann implementieren, dann grün, dann
  Commit. Rot-Beleg ist Pflicht (Task 4 trägt ihn als Mutationsprobe, siehe dort).
- **Datei-Ownership:** Task 1 und 2 berühren `providers.py` nacheinander, Task 2 und 3
  berühren `tests/test_runtime_gate_config.py` nacheinander. Beide Paare sind **strikt
  sequenziell** (explizite `Depends on:`), nie in einer Parallelgruppe.
- **Commits:** Conventional Commits, Englisch, Imperativ, ≤ 72 Zeichen, kein BOM;
  `git add` nur mit expliziten Pfaden. Secret-Scan vor jedem Commit; ein Finding blockiert.
- **Kein `isolation: "worktree"`**; Arbeit direkt im Projektverzeichnis. Push/Tag/Branch
  ausschließlich `git`-Rolle.

## File Structure

```
scripts/lib/
  providers.py                             Modify   Helper + Bündel-Kwargs (T1, T2)
  sync_pipeline.py                         Modify   Seam Stage 6 + Context-Pipeline (T3)
  cli_commands.py                          Modify   Seam Test-Repo-Pfad (T3)
  context.py                               Modify   Seam Shared-Context-Fold (T3)
  consistency/orchestrator_strict.py       Modify   Seam Strict-Check-Entscheidung (T3)
tests/
  test_provider_capabilities_surface.py    Modify   Helper-Unit-Pins (T1)
  test_runtime_gate_config.py              Modify   Bündel-Pins (T2), Seam-Guard (T3)
  test_gemini_profiles.py                  Modify   Render-Pin advisory/enforced (T4)
  test_runtime_gate_rendering.py           Modify   Shared-Context-Fold + Default-Pin (T4)
  test_orchestrator_strict_visibility.py   Modify   Strict-Check ERROR/kein Finding (T4)
```

Zeilenanker am Basis-Commit `1f87db03` (geprüft, siehe Drift-Liste):

| Datei | Anker | Inhalt |
|---|---|---|
| `scripts/lib/providers.py` | `19` | `from .surface_view import apply_surface_profiles` (Import-Erweiterung) |
| `scripts/lib/providers.py` | `1148-1177` | `provider_runtime_gate_tier` (unverändert) |
| `scripts/lib/providers.py` | `1180-1213` | `_runtime_gate_bundle` (Fünf-Key-Vertrag, unverändert) |
| `scripts/lib/providers.py` | `1216-1226` | `runtime_gate_vars` (T2: `tier=`) |
| `scripts/lib/providers.py` | `1229-1263` | `shared_runtime_gate_vars` (T2: `declared_by_user=`) |
| `scripts/lib/sync_pipeline.py` | `834-836`, `1595-1596` | Seams 1+2 |
| `scripts/lib/cli_commands.py` | `301-306` | Seam 3 |
| `scripts/lib/context.py` | `2786-2796` | Seam 4 (Shared-Context-Fold) |
| `scripts/lib/consistency/orchestrator_strict.py` | `256-258` | Seam 5 (Entscheidung) |

## Übersicht

| # | Step | Agent | Depends on | Acceptance criteria |
|---|---|---|---|---|
| 1 | Helper `effective_runtime_gate_tier` + Unit-Pins | developer | — | AC-1428.1/.2/.3/.7/.8/.11 grün; `--check` unverändert Exit 0 |
| 2 | Bündel-Kwargs `tier=` / `declared_by_user=` + Unit-Pins | developer | 1 | AC-1428.4 grün; `shared_runtime_gate_vars` ohne Kwarg dict-gleich zum Vorstand |
| 3 | Vier Seams + Seam-Guard-Pin | developer | 2 | AC-1428.9 grün; alle vier Seam-Dateien nennen den Helper; `--check` Exit 0 |
| 4 | Render-/Shared-Context-Pins | developer | 3 | AC-1428.5/.6/.10 grün; Mutationsprobe rot |
| 5 | Voll-Gates (Suite + Sync) | tester | 1, 2, 3, 4 | AC-1428.13 grün; `--check` und `--validate` Exit 0 |

---

### Task 1: Helper `effective_runtime_gate_tier` + Unit-Pins

**Files:**
- Modify: scripts/lib/providers.py
- Modify: tests/test_provider_capabilities_surface.py

**Agent:** developer
**Depends on:** —

**Interfaces:** Produces:
`providers.effective_runtime_gate_tier(provider: str, config: dict, provider_config: dict, capabilities: object) -> str`
(IC-1428-1). Consumes: `surface_view.resolve_runtime_gate(provider, config,
provider_config, capabilities) -> str` (`surface_view.py:274-297`),
`providers.provider_runtime_gate_tier(pc, capabilities) -> str`
(`providers.py:1148-1177`).

- [x] Step 0: Baseline notieren — `python3 scripts/sync.py --check` (erwartet Exit 0) und
      `rtk git status --porcelain` (erwartet: nur diese Plandatei untracked). Nicht-Null bei
      `--check` ⇒ STOP, Baseline-Rotstelle melden, kein Rebaseline in PR-A.
- [x] Step 1: Tests schreiben (rot) in `tests/test_provider_capabilities_surface.py`
      (Import ergänzen: `from lib.providers import effective_runtime_gate_tier,
      load_provider_capabilities`; `CAPS` bleibt die entpackte Map, `yaml`-Import ist da):
      - `test_effective_tier_follows_selected_surface` — AC-1428.1: `gemini-cli` →
        `"advisory"`, `antigravity` → `"hook"`, ohne Profil → `"hook"`.
      - `test_effective_tier_keeps_permission_without_flags` — AC-1428.2: Opencode,
        gewrappte Registry `{"capabilities": CAPS}`, `pc` ohne Flags → `"permission"`
        (beweist, dass die Registry nicht direkt an `provider_runtime_gate_tier` geht).
      - `test_effective_tier_matches_flags_without_profile` — AC-1428.3: für jeden
        Provider aus `load_providers_config(REPO_ROOT, {})` ohne Profil-Auswahl gilt
        `effective_runtime_gate_tier(...) == provider_runtime_gate_tier(pc, caps)`.
      - `test_surface_maps_only_declare_advisory_or_hook` — AC-1428.7: alle Werte aus
        `runtime-gate-by-surface` liegen in `{"advisory", "hook"}`; kein Provider mit
        `runtime_gate: permission` deklariert eine Surface-Map.
      - `test_effective_tier_is_never_stronger_than_declared` — AC-1428.8: für alle
        Provider × Surface-Maps gilt
        `RUNTIME_GATE_TIER_RANK[effective] <= RUNTIME_GATE_TIER_RANK[resolve_runtime_gate(...)]`.
      - `test_status_line_parity_with_effective_tier` — AC-1428.11: für `gemini-cli`,
        `antigravity`, kein Profil entspricht das Suffix von `runtime_gate_status_lines`
        dem `_STATE_BY_TIER`-Eintrag des Helper-Tiers.
- [x] Step 2: `python -m pytest -q tests/test_provider_capabilities_surface.py` —
      Fehlschlag belegen (ImportError/AttributeError zählt als Rot-Beleg).
- [x] Step 3: Implementieren in `scripts/lib/providers.py`:
      Import in Zeile 19 auf `from .surface_view import apply_surface_profiles,
      resolve_runtime_gate` erweitern (Top-Level, kein funktionslokaler Import, F7).
      Direkt nach `provider_runtime_gate_tier` (nach Zeile 1177) einfügen — Mapping-Guard
      exakt nach IC-1428-1:
      `doc = capabilities if isinstance(capabilities, Mapping) else {}`,
      `table = doc.get("capabilities") if isinstance(doc.get("capabilities"), Mapping) else doc`,
      `per_provider_caps = table.get(provider, {})`,
      `pc = provider_config.get(provider) if isinstance(provider_config, Mapping) else None`,
      `declared = resolve_runtime_gate(provider, config, provider_config, capabilities)`,
      `tier = provider_runtime_gate_tier(pc, per_provider_caps)`,
      `return "advisory" if declared == "advisory" else tier`.
      Kein `try/except`; `Mapping` ist importiert (Zeile 9).
- [x] Step 4: `python -m pytest -q tests/test_provider_capabilities_surface.py` — grün;
      zusätzlich `python -m pytest -q tests/test_runtime_gate_config.py
      tests/test_gemini_profiles.py -k "resolver or tier"` grün (keine Regression im
      unveränderten Flag-Pfad).
- [x] Step 5: `python3 scripts/sync.py --check` — Exit 0 (Default-Identität, Helper wird
      noch von keinem Seam genutzt). Commit:
      `fix(providers): resolve the effective runtime gate per surface`.

**Akzeptanz:** AC-1428.1, .2, .3, .7, .8, .11 grün; `providers.py` enthält keinen
Provider-/Profilnamen; `--check` Exit 0.

---

### Task 2: Bündel-Kwargs `runtime_gate_vars(tier=)` und `shared_runtime_gate_vars(declared_by_user=)`

**Files:**
- Modify: scripts/lib/providers.py
- Modify: tests/test_runtime_gate_config.py

**Agent:** developer
**Depends on:** 1

**Interfaces:** Produces:
`runtime_gate_vars(pc, capabilities, config, *, tier: str | None = None) -> dict` und
`shared_runtime_gate_vars(shared_users, provider_config, capabilities_config, config, *,
declared_by_user: dict[str, str] | None = None) -> dict` (IC-1428-2); der Fünf-Key-Vertrag
aus `_runtime_gate_bundle` (`providers.py:1180-1213`) bleibt unverändert. Consumes:
`effective_runtime_gate_tier` (Task 1), `runtime_gate.weakest_runtime_gate_tier`
(`runtime_gate.py:61-80`).

- [x] Step 1: Tests schreiben (rot) in `tests/test_runtime_gate_config.py`
      (Import ergänzen: `shared_runtime_gate_vars`):
      - `test_runtime_gate_vars_without_tier_matches_historical_bundle` — AC-1428.4:
        exakte Dict-Gleichheit für hook/plugin/permission/advisory mit dem
        Vorstand-Bündel (`ENFORCEMENT_TIER`, `GATE_ENFORCED`, `GATE_PARTIAL`,
        `GATE_ADVISORY`, `RUNTIME_GATE_PLUGIN_MODE`) bei Aufruf ohne `tier`.
      - `test_runtime_gate_vars_bundles_explicit_tier` — `runtime_gate_vars(
        {"has_hooks": True, "hook_protocol": "claude-code-json"}, {}, {}, tier="advisory")`
        ⇒ `ENFORCEMENT_TIER == "advisory"`, `GATE_ADVISORY == "true"`,
        `GATE_ENFORCED == "false"`.
      - `test_shared_runtime_gate_vars_caps_declared_advisory` — zwei Sharer, einer mit
        `declared_by_user={"B": "advisory"}` und Flag-Tier `hook` ⇒ gefalteter Tier
        `"advisory"`, `GATE_ADVISORY == "true"`.
      - `test_shared_runtime_gate_vars_default_fold_unchanged` — ohne `declared_by_user`
        dict-gleich zum bisherigen Flag-Fold (gleiche Sharer, gleiches Ergebnis).
      - `test_shared_runtime_gate_vars_ignores_non_mapping_declared_by_user` —
        `declared_by_user=["B"]` (kein Mapping) ⇒ kein `AttributeError`, Fold wie ohne
        Kwarg; fehlender Eintrag für einen Sharer ⇒ keine Kappung.
- [x] Step 2: `python -m pytest -q tests/test_runtime_gate_config.py` — Fehlschlag belegen
      (`TypeError: unexpected keyword argument 'tier'` zählt).
- [x] Step 3: Implementieren: `runtime_gate_vars(..., *, tier: str | None = None)` —
      `return _runtime_gate_bundle(tier if tier is not None else
      provider_runtime_gate_tier(pc, capabilities), config)`. `shared_runtime_gate_vars`
      um keyword-only `declared_by_user` erweitern: `declared = declared_by_user if
      isinstance(declared_by_user, Mapping) else {}`; pro Sharer
      `user_tier = provider_runtime_gate_tier(pcs.get(user, {}), caps.get(user))` und
      `if declared.get(user) == "advisory": user_tier = "advisory"`; danach unverändert
      `weakest_runtime_gate_tier`. Docstrings um die Kwarg-Semantik ergänzen (Default =
      bisheriges Verhalten).
- [x] Step 4: `python -m pytest -q tests/test_runtime_gate_config.py
      tests/test_context_file_modes.py` — grün (bestehende `shared_runtime_gate_vars`-Pins
      in `test_context_file_modes.py:116-235` bleiben ohne Kwarg grün).
- [x] Step 5: `python3 scripts/sync.py --check` — Exit 0. Commit:
      `fix(providers): bundle a pre-resolved runtime gate tier`.

**Akzeptanz:** AC-1428.4 grün; Aufruf ohne `tier`/`declared_by_user` dict-gleich zum
Vorstand; nicht-Mapping-Argumente degradieren ohne Exception.

---

### Task 3: Vier Seam-Dateien (fünf Aufrufstellen) auf den effektiven Tier umstellen + Seam-Guard

**Files:**
- Modify: scripts/lib/sync_pipeline.py
- Modify: scripts/lib/cli_commands.py
- Modify: scripts/lib/context.py
- Modify: scripts/lib/consistency/orchestrator_strict.py
- Modify: tests/test_runtime_gate_config.py

**Agent:** developer
**Depends on:** 2

**Interfaces:** Produces: Seams rufen
`effective_runtime_gate_tier(provider, config, provider_config, registry)` bzw. übergeben
`declared_by_user` (IC-1428-3). Consumes: Task 1 (Helper), Task 2 (Kwargs),
`providers.load_provider_capabilities` (`providers.py:463-489`),
`surface_view.resolve_runtime_gate` (`surface_view.py:274-297`).

- [x] Step 1: Seam-Guard-Test schreiben (rot) in `tests/test_runtime_gate_config.py`:
      - `test_gate_seams_call_effective_tier_helper` — AC-1428.9: liest
        `scripts/lib/sync_pipeline.py`, `scripts/lib/cli_commands.py`,
        `scripts/lib/context.py`, `scripts/lib/consistency/orchestrator_strict.py` und
        verlangt in jeder Datei `effective_runtime_gate_tier` (in `context.py`
        alternativ `declared_by_user`); `orchestrator_strict.py` enthält **null**
        Vorkommen von `provider_runtime_gate_tier(`.
      - `test_provider_tier_direct_call_allowlist` — jede Zeile mit
        `provider_runtime_gate_tier(` in `sync_pipeline.py`/`cli_commands.py` enthält
        zusätzlich `== "permission"` (Allowlist `:1766`/`:351`); die Menge der Dateien mit
        direktem Aufruf ist Teilmenge von
        {`providers.py`, `consistency/runtime_gate_status.py`, `isolation.py`,
        `consistency/topology.py`, `sync_pipeline.py`, `cli_commands.py`}.
- [x] Step 2: `python -m pytest -q tests/test_runtime_gate_config.py` — Fehlschlag belegen.
- [x] Step 3: `scripts/lib/sync_pipeline.py` — Importliste (Zeilen 125-132) um
      `effective_runtime_gate_tier` erweitern. Seam 1 (`834-836`) und Seam 2
      (`1595-1596`) identisch umstellen:
      `registry = load_provider_capabilities(agent_meta_root)`;
      `caps = registry.get(provider, {})`;
      `tier = effective_runtime_gate_tier(provider, config, provider_config, registry)`;
      `provider_variables.update(runtime_gate_vars(pc, caps, config, tier=tier))`.
- [x] Step 4: `scripts/lib/cli_commands.py` — Importliste (Zeilen 272-278) erweitern.
      Seam 3 (`301-306`): `registry = capabilities`,
      `caps = registry.get(provider, {}) if isinstance(registry, dict) else {}`,
      `tier = effective_runtime_gate_tier(provider, config, provider_config, registry)`,
      `test_variables.update(runtime_gate_vars(pc, caps, config, tier=tier))`.
- [x] Step 5: `scripts/lib/context.py` — Seam 4 (`2789-2796`) innerhalb des
      bestehenden `if len(active_shared_users) > 1:`-Zweigs: Registry einmal laden
      (`capabilities_doc = load_provider_capabilities(agent_meta_root)`, Import steht
      bereits in Zeile 2775), `declared_by_user = {p: resolve_runtime_gate(p, config,
      provider_config, capabilities_doc) for p in active_shared_users}` und
      `shared_runtime_gate_vars(active_shared_users, provider_config, capabilities_doc,
      config, declared_by_user=declared_by_user)`. `resolve_runtime_gate` funktionslokal
      aus `.surface_view` importieren (Stil der Datei, Zeilen 2775/2781; kein Zyklus, da
      `surface_view` nur `copy`/`typing`/`.errors` importiert).
- [x] Step 6: `scripts/lib/consistency/orchestrator_strict.py` — Seam 5 (`256-258`):
      `registry = capabilities` (Zeile 250), `caps = registry.get(provider, {})`,
      `tier = providers_lib.effective_runtime_gate_tier(provider, config, provider_config,
      registry)`. Findings-Text und Severity-Zweige (`259-274`) unverändert.
- [x] Step 7: `python -m pytest -q tests/test_runtime_gate_config.py
      tests/test_orchestrator_strict_visibility.py tests/test_context_file_modes.py` —
      grün. Zusätzlich `python3 scripts/sync.py --check` — Exit 0 (Default-Identität:
      kein Profil ⇒ `declared == runtime_gate` ⇒ Tier wie zuvor).
- [x] Step 8: Commit: `fix(sync): render the selected surface runtime tier`.

**Akzeptanz:** AC-1428.9 grün; kein Seam fängt `UnknownSurfaceProfile`; `--check` Exit 0;
`sync_pipeline.py:1766`/`cli_commands.py:351` unverändert.

---

### Task 4: Render- und Shared-Context-Pins (advisory vs. enforced)

**Files:**
- Modify: tests/test_gemini_profiles.py
- Modify: tests/test_runtime_gate_rendering.py
- Modify: tests/test_orchestrator_strict_visibility.py

**Agent:** developer
**Depends on:** 3

**Interfaces:** Produces: Verhaltens-Pins für die Seams aus Task 3. Consumes:
`test_gemini_profiles._render`/`rendered_profiles` (`:190-213`),
`test_ac01_render_identity._run_sync`, `providers.shared_runtime_gate_vars`,
`consistency.orchestrator_strict.check_orchestrator_strict_hook_support`.

- [x] Step 1: `test_gemini_cli_profile_renders_advisory_gate` — AC-1428.5 in
      `tests/test_gemini_profiles.py`: über das bestehende `rendered_profiles`-Fixture
      enthält `AGENTS.md` des `gemini-cli`-Projekts `# CRITICAL GATE (advisory)` und
      **nicht** `Keine Ausnahmen`; das `antigravity`-Projekt enthält `# CRITICAL GATE`
      und `Keine Ausnahmen`.
- [x] Step 2: `test_gemini_cli_surface_yields_error_with_require_runtime_gate` —
      AC-1428.6 in `tests/test_orchestrator_strict_visibility.py`:
      `config = {"ai-providers": ["Gemini"], "orchestrator": {"mode": "strict",
      "require-runtime-gate": True}, "provider-options": {"Gemini":
      {"surface-profile": "gemini-cli"}}}` ⇒ genau ein Finding der Severity `ERROR`;
      mit Profil `antigravity` ⇒ `_check(config) == []`.
- [x] Step 3: `test_shared_context_fold_uses_declared_surface` — AC-1428.10 in
      `tests/test_runtime_gate_rendering.py` (Import ergänzen:
      `from lib.providers import shared_runtime_gate_vars`): zwei aktive Sharer, einer mit
      `declared_by_user={"Beta": "advisory"}` und Flag-Tier `hook` (synthetische
      Provider-Namen, keine Registry-Namen) ⇒ gefalteter Tier
      `advisory` (`ENFORCEMENT_TIER == "advisory"`); und
      `test_shared_context_fold_default_identity` — ohne `declared_by_user` dict-gleich
      zum Flag-Fold.
- [x] Step 4: `python -m pytest -q tests/test_gemini_profiles.py
      tests/test_runtime_gate_rendering.py tests/test_orchestrator_strict_visibility.py`
      — grün.
- [x] Step 5: Mutationsprobe (Rot-Beleg für die Pins, keine Commit-Änderung): in
      `scripts/lib/sync_pipeline.py` temporär `tier=tier` durch `tier=None` ersetzen,
      `python -m pytest -q tests/test_gemini_profiles.py -k advisory_gate` muss rot
      werden; Änderung sofort zurücknehmen und `rtk git diff --stat
      scripts/lib/sync_pipeline.py` prüfen (erwartet: keine Differenz zum Stand nach
      Task 3).
- [x] Step 6: `python3 scripts/sync.py --check` — Exit 0. Commit:
      `test(gemini): pin advisory gate text for gemini-cli`.

**Akzeptanz:** AC-1428.5, .6, .10 grün; Mutationsprobe nachweislich rot und zurückgenommen;
AC-1428.12 bleibt grün ohne Änderung an `surface_view.py`/`providers.py`-Parametrisierung.

---

### Task 5: Voll-Gates (AC-1428.13 + Sync-Gates + Vollsuite)

**Files:**
- (keine Schreibzugriffe; nur Ausführung)

**Agent:** tester
**Depends on:** 1, 2, 3, 4

**Interfaces:** Consumes: alle vorherigen Tasks. Produces: Prüfbericht (Suite-Ergebnis,
`--check`/`--validate`-Exit-Codes, Default-Identitäts-Nachweis).

- [x] Step 1: `python -m pytest -q tests/test_provider_capabilities_surface.py
      tests/test_runtime_gate_config.py tests/test_runtime_gate_rendering.py
      tests/test_gemini_profiles.py tests/test_orchestrator_strict_visibility.py` —
      AC-1428.13 grün.
- [x] Step 2: `python3 scripts/sync.py --check` — Exit 0 (Default-Output byte-identisch,
      R1). `python3 scripts/sync.py --validate` — Exit 0, keine neuen
      `runtime_gate`-/`surface-profile`-Findings.
- [x] Step 3: `python3 scripts/sync.py --validate-spec-plan` — kein neues ERROR; WARNINGs
      sind dokumentierbar (DoD-Flag `spec-plan-traceability` ist aus).
- [x] Step 4: `rtk git status --porcelain` — keine Änderung an Render-Artefakten
      (`.claude/`, `.gemini/`, `.opencode/`, `.agents/`) und kein geändertes
      Hash-Manifest; sichtbar sind ausschließlich die committeten Quell-/Testdateien
      dieses Plans. Bei Abweichung: STOP, als Drift melden, nicht rebaseline.
- [x] Step 5: `python -m pytest -q` (Vollsuite) — Ergebnis protokollieren; bereits auf
      `1f87db03` rote Tests als Baseline-Rotstellen ausweisen, keine davon in PR-A fixen.
- [x] Step 6: Bericht an den Orchestrator: Gate-Exit-Codes, Suite-Zahlen, offene
      Baseline-Rotstellen, Bestätigung „10 Dateien, kein Bump".

**Akzeptanz:** AC-1428.13 grün; `--check` und `--validate` Exit 0; Default-Identität
belegt; Vollsuite ohne neue Rote.

---

## Spec-Drift (V0-Ergebnis, `1f87db03`)

Alle Zeilenanker der Spec treffen am Arbeitsbaum zu; die folgenden Punkte sind
Konkretisierungen, keine Widersprüche:

1. `context.py:2789-2796` ruft `load_provider_capabilities(agent_meta_root)` **inline**
   (Zeile 2793) auf. Für `declared_by_user` braucht der Seam die Registry zweimal ⇒
   lokale Variable (Task 3, Step 5). Import steht bereits in Zeile 2775.
2. `cli_commands.py:301` berechnet `caps` bereits aus der Registry (Zeile 292 geladen) —
   Task 3, Step 4 nutzt diese Variable statt eines zweiten Loads.
3. `orchestrator_strict.py` lädt die Registry in Zeile 250 (`capabilities`); `caps` in
   Zeile 257 bleibt als Per-Provider-Eintrag erhalten, der Helper bekommt die Registry.
4. `tests/test_provider_capabilities_surface.py:81-90`
   (`test_surface_advisory_never_shows_enforced`) pinnt heute
   `provider_runtime_gate_tier(...) == "hook"` (Flag-Tier) **und** die Statuszeile
   `advisory`. Diese Assertion bleibt korrekt und wird nicht geändert; AC-1428.11 ergänzt
   den Helper-Tier als dritten Vergleich (Task 1, Step 1).
5. `providers.py:1226` (Bündel-Aufruf) und `:1257` (Fold-Aufruf) sind die beiden internen
   Aufrufstellen, die Task 2 hinter den neuen Kwargs belässt — sie zählen in der
   Allowlist als `providers.py`-Einträge.
6. `runtime_gate_status.py:51` fängt `UnknownSurfaceProfile` bewusst (Anzeige darf
   `--validate` nicht abbrechen). Die vier Seams übernehmen dieses Verhalten **nicht**
   (F16) — bewusste Asymmetrie, in AC-1428.9/R3 abgedeckt.

## Self-Review

- **AC-Abdeckung:** AC-1428.1/.2/.3/.7/.8/.11 → Task 1; .4 → Task 2; .9 → Task 3;
  .5/.6/.10 → Task 4; .12 → keine Änderung nötig (bestehender Test
  `test_resolver_has_no_provider_or_profile_literals` bleibt grün, `providers.py` wird
  nicht parametrisiert), Nachweis in Task 5; .13 → Task 5. Jedes AC hat mindestens einen
  Task und einen benannten Test.
- **Rollen:** Task 1–4 `developer` (im `pipeline_stages.implement`-`allowed_agents`-Set),
  Task 5 `tester`. Kein Task ohne Agent.
- **Ownership:** 10 Dateien, jede genau einem Task zugeordnet; die zwei
  Mehrfachberührungen (`providers.py` T1→T2, `tests/test_runtime_gate_config.py` T2→T3)
  sind über `Depends on:` strikt sequenziell, also in keiner Parallelgruppe.
- **Interfaces:** jeder Task nennt Produces/Consumes mit Datei, Symbol und Signatur;
  keine leeren `Interfaces:`-Blöcke.
- **Rot-Belege:** Task 1–3 schreiben den Test vor der Implementierung und belegen den
  Fehlschlag per pytest; Task 4 ist ein Pin-Task (nach Task 3 grün) und belegt die
  Nichttautologie per Mutationsprobe (Step 5, ohne Commit-Änderung).
- **Keine Platzhalter:** keine offenen Marker-Zeilen; jede Datei, jedes Symbol und jede
  Commit-Message ist ausgeschrieben.
- **Traceability:** `**Spec:** docs/specs/2026-12-04-bugfix-wave-2-spec.md` (Pfad, vom
  Validator über `(project_root / ref).exists()` geprüft) und `spec-id:
  SPEC-bugfix-wave-2-2026-12-04` im Frontmatter; Task ↔ AC ↔ Test in der Übersicht und je
  Task.
- **Grenze:** `#1201`/PR-B, `#1430`, `#1418`, `#1374` werden nicht berührt; kein
  Hash-/Golden-Refresh (der Default-Output ändert sich nicht).
