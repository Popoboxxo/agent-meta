---
pipeline_stages:
  implement: 2   # Stage-ID: Schritt-Nummer (globale Task-Nummer; Task 2 = erster Code-Task)
---
# OpenCode Runtime-Gate: Deny über `effect`/`message` — Implementation Plan

> Status: APPROVED (2026-12-07) — Spec rev 1.1 APPROVED (zweites Concept-Review, User-Freigabe
> 2026-12-07). Ablage: `docs/plans/2026-12-07-opencode-gate-deny-plan.md`.
> **Änderungsvermerk rev 1:** Erstfassung nach User-Freigabe. Sechs Minors der zweiten
> Review-Runde sind verbindlich eingearbeitet — (1) JS-Snippet liegt innerhalb
> `async setup(ctx)` (Top-Level-`await` ist im v2-Objekt-Export nicht erlaubt), (2) der
> Entscheider ist injizierbar, weil ein ESM-Export nicht monkeypatchbar ist,
> (3) `denyPermission` ist gegen eingefrorene Events gehärtet, (4) AC-1423.3 wird
> klammerbilanziert geprüft (nicht per Zeilenreihenfolge), (5) Fail-open ist Entscheidung
> Q7 mit beiden Optionen, (6) der Ort der `AGENT_ALLOWLIST`-Konsultation ist benannt.

**Goal:** Den Blockierpfad des v2-Runtime-Gate-Plugins als Datenänderung (`effect="deny"` +
`message`) ausdrücken statt als Throw, ohne den Observe-Lauf zu verändern und ohne die
Verdict-Policy aus #1256 vorwegzunehmen.
**Architecture:** Das JS-Template (`templates/plugins/runtime-gate.opencode-v2-plugin.js.tmpl`)
bekommt einen inerten Seam (`decidePermission` → `null`) und einen Mutator
(`denyPermission`) innerhalb von `async setup(ctx)`. Der Permission-Hook wird nur bei
`MODE === "enforce"` registriert; `_baked_plugin_mode()` in `scripts/lib/runtime_gate.py`
bleibt `observe`, sodass der Mechanismus bis #1256 unerreichbar (inert) ist.
**Tech Stack:** JavaScript (ESM, keine Dependencies), Python Stdlib (pytest, `shutil.which`),
Markdown/YAML-Templates.
**Spec:** docs/specs/2026-12-07-opencode-gate-deny-spec.md

## Global Constraints

- Scope ist bindend: die Verdict-Quelle bleibt der `null`-Seam aus #1256. Keine
  Gate-Policy, kein Kernel, kein Tool-/Action-Vokabular im Template.
- Der Mechanismus ist **inert**, bis der Kernel ein Verdict liefert. Registrierung ist
  bedingt (`if (MODE === "enforce")` im Setup). Kein `observe → enforce`-Flip.
- Laufzeitvertrag = mutieren **und** zurückgeben, dokumentiert als `[LIVE-OFFEN]` bis zur
  P6-Probe. Fail-open (Q7) ist entschieden: ein werfender Entscheider blockt nie.
- `permissions[]`-Fallback (`scripts/lib/isolation.py`) und das v1-Plugin bleiben
  unangetastet; #1428-Tier-Dateien (`scripts/lib/surface_view.py`, `providers.py`
  Surface-Auflösung) werden nicht berührt.
- Config-Lücke (`runtime-gate.plugin-mode` erreicht das Artefakt nicht) wird nur
  dokumentiert, nicht verdrahtet (gehört zu #1256).
- Provider-agnostisch: keine `if provider == …`-Verzweigung; nur Event-Felder und
  gebackene Konstanten.
- Keine neue Dependency; kein `node`-Zwang (Laufzeittest ist `pytest.skip`, wenn `node`
  fehlt). Keine Vollsuite lokal.

## File Structure

- `docs/specs/2026-12-07-opencode-gate-deny-spec.md` (Create, Task 1) — publizierte Spec.
- `docs/plans/2026-12-07-opencode-gate-deny-plan.md` (Create, Task 1) — dieser Plan.
- `templates/plugins/runtime-gate.opencode-v2-plugin.js.tmpl` (Modify, Task 2) — Seam,
  Mutator, bedingte Registrierung, Kopf-Kommentar.
- `scripts/lib/runtime_gate.py` (Modify, Task 2) — nur Docstring von
  `_baked_plugin_mode()` (Config-Lücke).
- `tests/test_opencode_v2_gate_deny.py` (Create, Task 3) — statische Struktur-Assertions +
  optionaler Node-Laufzeittest.
- `tests/test_opencode_v2_surface.py` (Modify, Task 3) — `:3272-3274`-Assertion von
  „String fehlt" auf „Hook nur im enforce-Block".
- `docs/providers/opencode.md` (Modify, Task 4) — Plugin-Abschnitt + Probe-Protokoll.

---

### Task 1: Spec + Plan publizieren (S, junior)
**Files:** Create `docs/specs/2026-12-07-opencode-gate-deny-spec.md`, Create `docs/plans/2026-12-07-opencode-gate-deny-plan.md`.
**Interfaces:** Produces: `spec-id: SPEC-opencode-gate-deny-2026-12-07`, Spec `Status: APPROVED (2026-12-07)` mit Revisionszeile zur User-Freigabe; Plan mit `pipeline_stages`, reinem `**Spec:**`-Pfad und `## Trace-Anker`. Consumes: freigegebener Draft `.tmp/2026-12-07-opencode-gate-deny-spec.md`.
**Agent:** developer
- [ ] Step 1: Draft verbatim nach `docs/specs/` kopieren, nur Statuszeile + Rev.-Zeile ändern.
- [ ] Step 2: Plan schreiben; `python3 scripts/sync.py --validate-spec-plan` bis Exit 0.
- [ ] Step 3: [COMMIT] `docs: add opencode gate deny spec and plan`
**Akzeptanz:** `--validate-spec-plan` Exit 0; Spec-Inhalt bis auf Status/Rev. verbatim; `spec-id` im Plan referenziert.
**Depends on:** freigegebene Spec (§ User-Freigabe im Revisionsvermerk).

### Task 2: Template-Deny-Pfad + Docstring der Config-Lücke (M, developer)
**Files:** Modify `templates/plugins/runtime-gate.opencode-v2-plugin.js.tmpl`, Modify `scripts/lib/runtime_gate.py`.
**Interfaces:** Produces: `decidePermission(event)` (Seam, `null`), `denyPermission(event, reason)` (mutiert `effect`/`message`, nie werfend, frozen-safe), `denyPermission` im `MODE === "enforce"`-Zweig registriert, `permission.hook("evaluate")` ausschließlich dort; Setup-Fabrik `createSetup(ctx, decide)` bzw. injizierbarer Entscheider-Parameter. Consumes: gebackene Konstanten `MODE`/`STRICT`/`AGENT_ALLOWLIST` (`runtime_gate.py:163-173`).
**Agent:** developer
- [ ] Step 1: Kopf-Kommentar auf beabsichtigten Deny-Pfad umschreiben (observe registriert nicht; enforce nutzt `effect`/`message`; Hook-Form `[LIVE-OFFEN]` bis P6-Probe; `AGENT_ALLOWLIST` wird im #1256-Entscheider konsultiert, nicht im Wrapper).
- [ ] Step 2: Seam + Mutator innerhalb `async setup(ctx)` umsetzen; Entscheider injizierbar (Setup-Fabrik `createSetup(ctx, decide = decidePermission)`, Default-Export nutzt `createSetup`), Registrierung bedingt; kein `throw`/`Promise.reject` im Callback.
- [ ] Step 3: `denyPermission` gegen eingefrorene Events härten (`Object.isFrozen(event)` → try/catch-Rückgabe, nie werfen); Fail-open-Kommentar mit Q7-Entscheidung.
- [ ] Step 4: `_baked_plugin_mode()`-Docstring um die Config-Lücke ergänzen (nur Kommentar, kein Code).
- [ ] Step 5: [COMMIT] `feat: add opencode gate deny via permission effect`
**Akzeptanz (AC-1423.1/-2/-3/-9):** `MODE = "observe"` weiterhin gebacken; `await ctx.permission.hook(` nur im enforce-Zweig; kein `throw`/`Promise.reject` im Evaluate-Callback; `denyPermission` setzt `effect="deny"` und `message` mit `MARKER`-Präfix.
**Depends on:** 1.

### Task 3: Statische + optionale Laufzeit-Tests (M, developer)
**Files:** Create `tests/test_opencode_v2_gate_deny.py`, Modify `tests/test_opencode_v2_surface.py`.
**Interfaces:** Produces: statische Assertions (Hook nur im enforce-Block per Klammerbilanz, kein Throw im Callback, Observe-Pin bleibt, `denyPermission` frozen-safe per Quelltext-Guard) und einen `node`-gated Laufzeittest (Fake-`ctx` mit `permission.hook`-Capture, injizierter Entscheider). Consumes: Template-Render über `runtime_gate`-Pfad, `shutil.which("node")`.
**Agent:** developer
- [ ] Step 1: Statische Assertions in `tests/test_opencode_v2_gate_deny.py`; `test_ac_c12`-Assertion in `test_opencode_v2_surface.py` (`:3272-3274`) auf Struktur umstellen.
- [ ] Step 2: Node-Test: Template nach `.tmp/` rendern, `decidePermission` durch Test-Doppel ersetzen (injezierter Entscheider), Event-Handler aus dem Fake-`ctx` aufrufen, `effect === "deny"`/`message` prüfen; ohne `node` `pytest.skip`.
- [ ] Step 3: Gezielte Tests grün (`tests/test_opencode_v2_gate_deny.py`, `tests/test_opencode_v2_surface.py`).
- [ ] Step 4: [COMMIT] `test: cover opencode gate deny path`
**Akzeptanz (AC-1423.3/-4/-5):** Struktur-Assertion klammerbilanziert; permitted Call mutiert nichts; Nicht-Objekt/werfender Entscheider erzeugt keine Exception.
**Depends on:** 2.

### Task 4: Provider-Doku + Probe-Protokoll (S, developer)
**Files:** Modify `docs/providers/opencode.md`.
**Interfaces:** Produces: Plugin-Abschnitt mit Observe-/Enforce-Verhalten, `[LIVE-OFFEN]`-Kennzeichnung der Hook-Form, P6-Probe-Protokoll (S-O4-Schritte, gepinnte OpenCode-Version, erwartete Ausgabe „deny + Grund", Festhalten der gelesenen Form Mutate vs. Return). Consumes: S-O4-Spike, AC-1423.8.
**Agent:** developer
- [ ] Step 1: Plugin-Abschnitt aktualisieren (observe registriert nicht; enforce nutzt `effect`/`message`; Config-Lücke = #1256).
- [ ] Step 2: Probe-Protokoll als nummerierte Schritte ergänzen.
- [ ] Step 3: [COMMIT] `docs: document opencode gate deny path and probe`
**Akzeptanz (AC-1423.8):** Doku nennt `[LIVE-OFFEN]`, Probe-Schritte und erwartete Ausgabe; keine Aussage, dass enforce bereits aktiv ist.
**Depends on:** 2.

### Task 5: Verifikation + PR (S, developer)
**Files:** Read-only; Ergebnis im PR-Body/Report.
**Interfaces:** Produces: Nachweise `sync.py --check` (nach einem Sync im frischen Worktree), `--validate`, `--render-standalone --check`, gezielte pytest-Läufe; PR mit `Closes #1423`, Merge auf grün. Consumes: Tasks 1-4.
**Agent:** developer
- [ ] Step 1: `python3 scripts/sync.py` einmal im Worktree, dann `--check`, `--validate`, `--render-standalone --check`.
- [ ] Step 2: Gezielte pytest-Läufe; kein Rebaseline (Template-Output ändert sich nur um den inerten enforce-Block — Delta separat ausweisen).
- [ ] Step 3: Push, PR (`Closes #1423`), CI grün, Merge.
**Akzeptanz:** alle Prüfungen Exit 0 oder Delta dokumentiert; PR gemerged.
**Depends on:** 3, 4.

## Trace-Anker

- `spec-id: SPEC-opencode-gate-deny-2026-12-07` (`docs/specs/2026-12-07-opencode-gate-deny-spec.md`)
- Issue **#1423**; Verdict-Policy + Hook-Kernel: **#1256** (offen, Mechanismus bleibt inert);
  Epic **#1257**; Surface-Tier **#1428** (geschlossen, nur konsumiert).
- Spike S-O4: `docs/spikes/2026-10-22-issue-1007-opencode-v2-plugin-api-spike.md`.
- Spec-ACs: AC-1423.1 … AC-1423.9; Entscheidungen Q1-Q7 (Q7 = Fail-open).
