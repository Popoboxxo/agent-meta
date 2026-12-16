# OpenCode Runtime-Gate: Deny über `effect`/`message` statt Throw — Spec

> Status: APPROVED (2026-12-07)
> **Rev. 1.1 (2026-12-07):** User-Freigabe (2026-12-07) nach zweitem, mit APPROVED
> abgeschlossenem Concept-Review; Implementierung freigegeben. Sechs Minors der zweiten
> Review-Runde sind in den Plan eingearbeitet (JS-Snippet innerhalb `async setup(ctx)`,
> injizierbarer Entscheider statt nicht-monkeypatchbarem ESM-Export, Frozen-Event-Guard,
> klammerbilanzierte Assertion für AC-1423.3, Fail-open als Entscheidung Q7, Ort der
> `AGENT_ALLOWLIST`-Konsultation).
> **Issue:** #1423 (`improvement(opencode): deny runtime-gate violations via permission hook effect/message instead of throw`).
> **spec-id:** `SPEC-opencode-gate-deny-2026-12-07`
> **Basis:** `main` @ `bbc62ff8` (Zeilenangaben in diesem Checkout re-verifiziert am 2026-12-07).
> **Ablage (Publikationsziel):** `docs/specs/2026-12-07-opencode-gate-deny-spec.md` (matcht `_SPEC_RE`, `scripts/lib/consistency/spec_plan.py:60`).
> **Klassifikation:** M / **Bounded** für den Deny-*Mechanismus* (Template + Test + Doku). Die *Verdict-Quelle* (welche Regel blockt) ist #1256 und hier ausdrücklich Nicht-Ziel; wenn sie in den Scope gezogen wird, ist die Änderung Architectural.
> **Verwandt:** #1256 (offen, Hook-Kernel), #1257 (Epic), #1428 (geschlossen, Surface-Tier), S-O4-Spike (`docs/spikes/2026-10-22-issue-1007-opencode-v2-plugin-api-spike.md`).

## Problem

Der v2-Runtime-Gate-Plugin-Artefakt ist observe-only und besitzt **keinen** Deny-Pfad:

- Template: `templates/plugins/runtime-gate.opencode-v2-plugin.js.tmpl:8-12` („the deny path
  is deliberately absent here"), `:19-21` (gebackene Konstanten), `:32-43`
  (`execute.before`; `:36-39` Observe-Return; `:40-42` „Enforce is intentionally absent").
- Generiertes Artefakt: `.opencode/plugins/agent-meta-runtime-gate.js:19`
  (`MODE = "observe"`), `:32-43`.
- Baked Mode: `scripts/lib/runtime_gate.py:111-114` (`PLUGIN_MODE_OBSERVE`),
  `:133-141` (`_baked_plugin_mode` gibt immer `observe`), `:163-173` (Render),
  `:257-262` (Deployment).
- Tests pinnen den Observe-Zustand: `tests/test_opencode_v2_surface.py:3199-3201`
  (Kommentar), `:3259-3260` (`MODE = "observe"` vorhanden, `"enforce"` nicht),
  `:3272-3274` (`await ctx.permission.hook(` darf nicht vorkommen).

Der einzige dokumentierte Blockier-Mechanismus in v2 ist der Permission-Hook:
`ctx.permission.hook("evaluate", cb)` läuft nach den konfigurierten Regeln und vor der
Ausführung, darf `effect` auf `allow`/`ask`/`deny` setzen, und `message` wird zum
Denial-Grund (Spike Q2, `docs/spikes/2026-10-22-issue-1007-opencode-v2-plugin-api-spike.md:75`).
Ein explizit konfiguriertes `deny` ist abschließend und ruft den Hook **nicht** auf
(`:75`, `:81`, Lauf 15). Lauf 16 belegt zur Laufzeit, dass ein Plugin per
`effect="deny"` blockt (`:80`).

Spike S-O4 (#1423, Harness-Compat-Welle) hat zusätzlich gezeigt: **Throw/Reject** im Hook
führt zu HTTP 500 `UnknownError`; der Call ist zwar blockiert, aber die beabsichtigte
Deny-Nachricht geht verloren (Issue-Body #1423). Der gewünschte Weg ist deshalb das
Setzen von `effect`/`message` statt einer Exception.

**Zusatzbefund (2026-12-07; geschlossen durch #1256, siehe Nachtrag unten):**
`runtime-gate.plugin-mode` in der Projekt-Config wird zwar validiert und in das
`GATE_*`-Bundle gelegt (`scripts/lib/providers.py:1267-1269`, `:1277-1285`), steuerte
damals aber **nicht** das Plugin-Artefakt (`_baked_plugin_mode()`,
`runtime_gate.py:133-141`). Seit P6 grün (2026-12-16, #1256) ist der Schema-/Bundle-Default
`enforce`, das Artefakt backt `MODE=enforce`/`STRICT=true`; der Key bleibt deklarativ.

## Nachtrag 2026-12-16 — P6-Live-Verifikation grün, Flip umgesetzt (#1256)

- **Ergebnis:** opencode v2.5.1, node v22.22.1; P1-P7 alle **PASS** (jeder Deny
  verhinderte die Aktion; Datei-Hashes unverändert). P5b: Throw im Hook blockt in v2.5.1,
  kein HTTP 500 beobachtet; der shipped Decider fängt Fehler und ist fail-open (Q7).
  P6b: statisches `permissions[]`-deny = genau 1 Fehler, Hook nicht aufgerufen, kein
  Doppelblock.
- **Read-Vertrag:** Mutation; reines Rückgabeobjekt wird ignoriert (Q3 geschlossen).
- **Quelle:** `_baked_plugin_mode()` → `enforce`, `_render_plugin_template` STRICT-Default
  `true`; Template-Kommentare angepasst; `runtime-gate.plugin-mode` Schema-/Bundle-Default
  `enforce`; statischer `permissions[]`-Fallback bleibt (`permission_deny_required`).
- **Supersedes:** AC-1423.6 (Gap-Pin „MODE bleibt observe") ist mit dem Flip gegenstandslos;
  der Nachfolger-Test pinnt `_baked_plugin_mode() == "enforce"` und `MODE=enforce` +
  `STRICT=true` im Artefakt. `[LIVE-OFFEN]`-Marker zu Q3/Q4/Q5 sind geschlossen.

## Ziel

1. Der Deny-Pfad wird als **Datenänderung** ausgedrückt: `effect = "deny"` und ein
   menschenlesbarer `message`-Text; niemals `throw`/`Promise.reject` im Evaluate-Callback.
2. Der Permission-Hook wird **nur** bei `MODE === "enforce"` registriert; der
   Observe-Pfad bleibt verhaltensgleich (das Artefakt wächst um den inerten enforce-Block,
   nicht um eine Observe-Änderung).
3. Die **Verdict-Quelle** ist ein injizierter Seam (`decidePermission`), der heute
   `null` liefert. Die Kernel-Anbindung ist #1256.
4. Der Wechsel `observe → enforce` bleibt ein separater Change (Issue-AC 4).

## Nicht-Ziele

- Keine Gate-Policy, keine Kernel-Extraktion, kein Umzug der Entscheidungslogik
  (#1256). Der Seam liefert heute immer „keine Meinung".
- Kein Flip des gebackenen `MODE` auf `enforce`; keine Änderung von
  `_baked_plugin_mode()` (`runtime_gate.py:133-141`) außer dem Doku-Kommentar.
- Keine Änderung der `permissions[]`-Deny-Tripel (`scripts/lib/isolation.py`) oder des
  v1-Plugins (`templates/plugins/runtime-gate.opencode-plugin.js.tmpl`).
- Kein Live-OpenCode-Lauf als Teil dieses PRs; der Spike-Lauf wird als manuelle Probe
  dokumentiert.
- Keine Änderung an #1428-Consumern (`scripts/lib/surface_view.py`,
  `scripts/lib/providers.py:1215-1250`) oder an #1479.

## Interface Contracts

### `templates/plugins/runtime-gate.opencode-v2-plugin.js.tmpl`

```js
// Existing constants stay sync-time-baked (:19-21).
export const MODE = "{{RUNTIME_GATE_PLUGIN_MODE}}";     // still "observe" (runtime_gate.py:133-141)
export const STRICT = {{RUNTIME_GATE_PLUGIN_STRICT}};
export const AGENT_ALLOWLIST = {{RUNTIME_GATE_PLUGIN_AGENT_ALLOWLIST}};


/**
 * The #1256 kernel seam. Return a reason string to block, null to abstain.
 * Today: always null (no policy in this artifact). Exported so the node
 * test can import it without text injection.
 */
export function decidePermission(event) {
  return null;
}


/**
 * Deny as data, never as an exception (#1423).
 * Mutates the permission event in place; returns it so a runtime that
 * expects a return value sees the same object.
 * Error paths: a non-object event is returned unchanged (no throw).
 */
export function denyPermission(event, reason) {
  if (!event || typeof event !== "object") return event;
  event.effect = "deny";
  event.message = `${MARKER} ${reason}`;
  return event;
}


await ctx.tool.hook("execute.before", async (event) => { /* unchanged observe path */ });

if (MODE === "enforce") {
  await ctx.permission.hook("evaluate", async (event) => {
    let verdict = null;
    try {
      verdict = decidePermission(event);
    } catch {
      return;                            // fail-open: a broken decision never blocks
    }
    if (!verdict) return;                 // permitted / no opinion: never mutate
    return denyPermission(event, verdict);
  });
}
```

- **Registrierungsform:** `await ctx.permission.hook("evaluate", …)` ist die einzige
  dokumentierte Form (Spike Q4-Empfehlung `:116`); sie steht ausschließlich innerhalb
  des `MODE === "enforce"`-Zweigs, damit der Observe-Lauf den Hook nicht registriert.
  `tests/test_opencode_v2_surface.py:3274` wird von „String fehlt" auf „String nur im
  enforce-Block" umgestellt (AC-1423.1/AC-1423.3).
- **Laufzeit-Vertrag [LIVE-OFFEN]:** ob der Runtime mutierte `effect`/`message` liest, ein
  Rückgabeobjekt braucht oder beides unterstützt, ist nur über den P6-Probe belegbar.
  Diese Spec verlangt In-Place-Mutation **und** Rückgabe des Objekts (beide Formen
  bedient) und ein Probe-Protokoll, das die tatsächlich gelesene Form festhält.
- **Fehlerpfad:** `denyPermission` wirft nie; ein Nicht-Objekt-Event wird unverändert
  zurückgegeben. `decidePermission` darf ebenfalls nicht werfen; ein Fehler innerhalb der
  Entscheidung wird gefangen und als „keine Meinung" behandelt (fail-open wie
  `execute.before` heute).

### `scripts/lib/runtime_gate.py`

- `_baked_plugin_mode()` (`:133-141`) bleibt `observe`; Docstring wird um den Befund
  ergänzt, dass `runtime-gate.plugin-mode` (`providers.py:1277-1285`) nur das GATE-Bundle
  speist, nicht das Artefakt.
- Keine neue Konstante, kein neuer Template-Key. Der Seam lebt im JS-Template.

### `tests/test_opencode_v2_surface.py` (bzw. neue Datei `tests/test_opencode_v2_gate_deny.py`)

- Statisch: `MODE = "observe"` weiter vorhanden; `await ctx.permission.hook(` nur innerhalb
  des `MODE === "enforce"`-Blocks (Reihenfolge-/Kontext-Assertion statt bloßer Anwesenheit);
  im Evaluate-Callback kommt kein `throw` und kein `Promise.reject` vor.
- Optional zur Laufzeit: `shutil.which("node")` vorhanden ⇒ Template nach `.tmp/` rendern,
  `decidePermission` per Test-Doppel auf einen Grund setzen, fake `ctx` mit
  `permission.hook`-Capture aufrufen und prüfen: `effect === "deny"`,
  `message` enthält Marker und Grund, kein Throw. Ohne `node`: `pytest.skip`.
- Der Seam wird als `export function decidePermission`/`export function denyPermission`
  ausgeliefert, damit der Node-Test ihn importieren kann (keine Text-Injection).

## Datenfluss

```
Main-Chat-Tool-Call
   |
   v
statische Regeln: permissions[]  (last match wins; Agent-Regeln zuletzt)
   |  explizites deny -> final, Plugin-Hook wird NICHT aufgerufen (Spike :75, :81)
   v
ctx.permission.hook("evaluate")  -- nur wenn MODE === "enforce"
   |
   +-- decidePermission(event) -> null  -> keine Mutation (heutiges Verhalten)
   +-- decidePermission(event) -> "..." -> denyPermission: effect="deny", message=<Grund>
   |
   v
Runtime führt aus oder blockt; der Grund erscheint beim Modell
```

## Acceptance Criteria

1. **AC-1423.1 (Observe verhaltensgleich):** Mit Default-Config backt das generierte
   `.opencode/plugins/agent-meta-runtime-gate.js` weiterhin `MODE = "observe"`; im
   Observe-Lauf wird kein Permission-Hook **registriert** (der
   `if (MODE === "enforce")`-Block wird nicht betreten). Der Text
   `await ctx.permission.hook(` steht künftig im Template; deshalb wird
   `tests/test_opencode_v2_surface.py:3274` von einer Anwesenheits- auf eine
   Struktur-Assertion umgestellt (Hook ausschließlich im enforce-Block).
   „Byte-identisches Artefakt" ist damit ausdrücklich nicht mehr das Kriterium, sondern
   Verhaltensgleichheit.
2. **AC-1423.2 (Deny als Daten):** Im Evaluate-Callback des Templates kommt weder
   `throw` noch `Promise.reject` vor; bei einem Blocking-Verdict wird `event.effect` auf
   `"deny"` gesetzt und `event.message` enthält `MARKER` und den Grund.
3. **AC-1423.3 (Bedingte Registrierung):** Die Registrierung steht ausschließlich im
   `MODE === "enforce"`-Zweig; eine statische Assertion prüft Zeilenreihenfolge
   (`if (MODE === "enforce")` vor `ctx.permission.hook`) und dass außerhalb dieses Blocks
   keine Registrierung existiert.
4. **AC-1423.4 (Permitted Call unberührt):** `decidePermission` liefert `null` ⇒ das
   Event wird nicht mutiert (`effect` und `message` vor/nach dem Hook-Aufruf gleich; kein
   neuer Key) und es wird nichts geworfen. Der Hook gibt in diesem Fall `undefined` zurück.
5. **AC-1423.5 (Kein Throw im Fehlerfall):** Ein Nicht-Objekt-Event und ein werfender
   Entscheider führen zu keiner Exception aus dem Hook (Node-Test mit Fake-`ctx`, sonst
   dokumentierte manuelle Probe).
6. **AC-1423.6 (Gap-Pin, MODE bleibt observe):** `_baked_plugin_mode()` liefert
   `observe`; ein Sync mit `runtime-gate.plugin-mode: enforce` in der Config ändert das
   gerenderte Artefakt nicht. Das ist eine bewusste Charakterisierung der bestehenden
   Lücke (`runtime_gate.py:133-141` vs. `providers.py:1277-1285`), die #1256 später
   auflösen muss; der Test-Kommentar nennt #1256.
7. **AC-1423.7 (permissions[]-Fallback unangetastet):** Der PR enthält keinen Diff in
   `scripts/lib/isolation.py` oder an den Deny-Tripeln; bestehende Permission-Tests sind
   grün.
8. **AC-1423.8 (Doku + Probe):** `docs/providers/opencode.md` (Plugin-Abschnitt
   `:333`) und der Template-Kopf beschreiben: Observe registriert nicht; Enforce nutzt
   `effect`/`message`; die genaue Hook-Form ist [LIVE-OFFEN] bis zur P6-Probe. Ein
   Probe-Protokoll (Schritte aus S-O4, gepinnte OpenCode-Version, erwartete Ausgabe
   „deny + Grund") liegt dem Plan bei.
9. **AC-1423.9 (provider-agnostisch):** Kein Provider-Name als Verzweigung in den
   berührten Dateien; die Entscheidung nutzt nur Event-Felder und die gebackenen
   Konstanten.

## Offene Fragen + Risiken

**Q1 (Scope) — Woher kommt das Verdict?** Default: Seam `decidePermission` liefert
`null`; die echte Policy ist #1256. Optionen: (A) nur Mechanismus (diese Spec),
(B) Mechanismus + minimale Main-Chat-Mutationsregel aus `STRICT`/`AGENT_ALLOWLIST`
(würde Tool-/Action-Vokabular in das Template ziehen, Architectural), (C) warten auf den
Kernel. Empfehlung: A.

**Q2 (Registrierung) — bedingt oder immer?** Default: bedingt im Setup
(`if (MODE === "enforce")`). Immer-Registrieren mit Early-Return wäre einfacher zu testen,
würde aber den bestehenden Observe-Pin bewusst brechen.

**Q3 (Laufzeit-Vertrag) [GESCHLOSSEN 2026-12-16, P6-Live-Probe]:** Die Runtime liest die
**In-Place-Mutation** des Events; ein reines Rückgabeobjekt ohne Mutation wird ignoriert.
`applyDecision`/`denyPermission` mutieren in place **und** geben das Event zurück (beide
Formen bedient); wirksam ist die Mutation. Belegt mit opencode v2.5.1: `variant-mutate`
blockt (`permission.rejected`), `variant-return` blockt nicht (Datei geändert),
`variant-throw` blockt mit sichtbarer Nachricht und ohne HTTP 500.

**Q4 (Config-Lücke) [GESCHLOSSEN 2026-12-16, #1256]:** `_baked_plugin_mode()` liefert
seit P6 grün `enforce`, `STRICT` ist `true`; der Schema-/Bundle-Default von
`runtime-gate.plugin-mode` ist `enforce`. Der Key bleibt deklarativ und überschreibt das
Artefakt nicht (ein explizites `observe` degradiert es nicht); die statischen
`permissions[]`-Tripel bleiben als Fallback erhalten (P6b: final, kein Doppelblock).

**Q5 (Toter Pfad) [GESCHLOSSEN 2026-12-16, #1256]:** Der Deny-Zweig ist mit
`MODE=enforce`/`STRICT=true` der produktive Pfad; P1-P7 sind grün. Die Node- und
Static-Pins testen weiterhin beide Render-Varianten.

**Q6 (Autorität) — Darf der Plugin-Hook einen statisch erlaubten Call übersteuern?**
Default: Ja, aber ausschließlich mit einem Verdict aus dem #1256-Kernel. Die P6-Probe
bestätigte die Reihenfolge: ein statisch konfiguriertes `permissions[]`-`deny` ist final
und ruft den Hook **nicht** auf (genau ein Deny, kein Doppelblock); der Evaluate-Hook
blockt nicht-delegierte Agenten per Kernel-Verdict (`effect`/`message`). Die Autorität
bleibt auf den Kernel-Verdict begrenzt, nicht auf den Surface-Tier.

**R1.** Ein falscher Hook-Vertrag reproduziert den HTTP-500-Fehler. Minderung:
AC-1423.2/-5, Probe vor dem MODE-Flip.

**R2.** Der Permission-Hook sieht bereits durch statische Regeln erlaubte Calls; ein
`deny` kann `permissions[]`-Semantik übersteuern (last match wins gilt nur innerhalb der
Liste, der Hook läuft danach). Minderung: Deny nur aus dem Kernel-Verdict, nicht aus dem
Surface-Tier (#1428 regelt nur, welcher Tier gelesen wird).

**R3.** Main Chat vs. Subagent: `AGENT_ALLOWLIST` ist die einzige Provenienz-Quelle
(`event.agent`), verifiziert im Spike Q3 (`:95-97`). Ein Fehler dort würde Subagenten
blocken. Minderung: Allowlist-Test mit einer Delegationsrolle.

**R4.** #1256 kann den Seam umbenennen oder in den Kernel verlegen. Minderung: Der Seam
ist eine Funktionsgrenze ohne Policy, der Umzug ist dann mechanisch.

**R5.** Ohne `node` in CI ist der Laufzeit-Test nur optional. Minderung: statische
Assertions sind Pflicht, die Probe ist dokumentiert.

## Trace-Anker

- `spec-id: SPEC-opencode-gate-deny-2026-12-07`
- Issue **#1423**; **#1256** (offen) ist der Eigentümer der Verdict-Policy und des
  Hook-Kernels; **#1257** ist das Epic; **#1428** (geschlossen 2026-12-04) hat zuletzt
  die Surface-Tier-Auflösung der Konsumenten korrigiert
  (`docs/specs/2026-12-04-bugfix-wave-2-spec.md:127-186`, AC-1428 `:286-329`) und wird
  von dieser Spec nur konsumiert, nicht verändert.
- Harness-Compat-Welle: OF-2 = B (`docs/specs/2026-11-30-harness-compat-wave-spec.md:338`),
  S-O4-Kriterium `:356` (Throw blockt → Enforce-Task als Folgeticket).
- Spike: `docs/spikes/2026-10-22-issue-1007-opencode-v2-plugin-api-spike.md:75`, `:79-83`,
  `:95-97`, `:116`.
- Der Plan MUSS `**Spec:** docs/specs/2026-12-07-opencode-gate-deny-spec.md` und diesen
  `spec-id` referenzieren.
