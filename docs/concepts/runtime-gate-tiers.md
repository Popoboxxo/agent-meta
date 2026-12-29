# Konzept — Runtime-Gate-Tiers des CRITICAL GATE

- **Status:** Accepted (Phase 0 implementiert und abgenommen; **Phase 1 / Plugin-Tier für die Opencode-v2-Surface geliefert (C3); seit P6 grün (2026-12-16) `MODE=enforce`/`STRICT=true`**; v1 bleibt `permission`)
- **Spec:** [`../specs/2026-09-13-opencode-runtime-gate-design.md`](../specs/2026-09-13-opencode-runtime-gate-design.md)
  (`spec-id: SPEC-OPENCODE-RUNTIME-GATE-2026-09-13`, Status APPROVED)
- **Plan:** [`../plans/archive/2026-09-13-opencode-runtime-gate.md`](../plans/archive/2026-09-13-opencode-runtime-gate.md)
- **Gap-Kontext:** [`../process-capability-gaps.md`](../process-capability-gaps.md)
- **Betroffener Bereich:** Rules-/Context-Rendering, Consistency-Check, Permission-Merge
- **Nicht in diesem Dokument:** Implementierung, Provider-Logik (`if provider == …`), Rollen-Routen, Modellnamen
- **Terminologie:** „Convention boundary" / „security boundary" wird exakt wie in
  [`../../.claude/rules/branch-guard.md`](../../.claude/rules/branch-guard.md#guard-terminologie-convention-boundary-vs-security-boundary)
  definiert verwendet; die zentrale Definition wird hier nicht wiederholt.

---

## 1. Warum Tier-Semantik?

Der `# CRITICAL GATE` („MAIN CHAT darf nicht selbst editieren. ALLES -> `orchestrator`.")
ist nur so stark wie das Runtime, das ihn auf dem aktiven Provider stützt. Früher war
der Satz unbedingt — auch auf Providern ohne Runtime-Gate. Diese Doku beschreibt die
ehrliche, gestufte Zusage: Jeder Provider trägt genau das Tier, das seine
**deklarierte** Capability stützt.

Der Gate bleibt insgesamt eine **Convention boundary**, ausdrücklich **keine
security boundary**: Ein Modell kann das Plugin deaktivieren, `opencode.json`
editieren oder Delegation nur behaupten. Das ist eine bewusste, dokumentierte Grenze
(analog `orchestrator-guard.sh`), kein behebbarer Bug.

## 2. Die vier Tiers

Kanonische Vokabel: `scripts/lib/runtime_gate.py::RUNTIME_GATE_TIERS =
("hook", "plugin", "permission", "advisory")`.

| Tier | Runtime-Zusage | Stand |
|---|---|---|
| `hook` | Verifizierter PreToolUse-Hook-Vertrag: das Runtime blockiert den Tool-Call (`GATE_ENFORCED`). | Phase 0 aktiv, wo `hooks: true` + verifiziertes `hook_protocol` deklariert ist. |
| `plugin` | Native Plugin-Tier; das Artefakt blockt im Modus `enforce` per `ctx.permission.hook("evaluate")` + `effect`/`message`, `observe` bleibt renderbare Test-/Legacy-Variante. | **Seit C3 geliefert für Opencode v2:** aufgelöst über die Daten `surface-has-plugins.v2: true` und `surface-plugin-protocols.v2: opencode-plugin-v2-js`; v1 behält das statische `has_plugins: false` und bleibt `permission`. Seit P6 grün (2026-12-16, #1256) backt der Generator `MODE=enforce` + `STRICT=true`; der statische `permissions[]`-Deny bleibt als Fallback. |
| `permission` | Native Permission-Schicht blockiert Main-Chat-Writes (A2-Root-Deny). **PARTIAL**: keine Delegations-Provenienz. | Phase 0 (aktueller Status des permission-fähigen Providers), **best-effort — nicht garantiert**. |
| `advisory` | Rein prompt-basiert, ohne Runtime-Gate. | Fail-safe-Default für unbekannte/fehlende Konfiguration. |

- `advisory` schreibt **nie** einen Permission-Eintrag und deployt **nie** ein Plugin.
- `plugin` ist nur über aufgelöste Daten erreichbar: truthy `has_plugins` **und** ein
  `plugin_protocol` aus `SUPPORTED_PLUGIN_PROTOCOLS`. Das statische `has_plugins: false` bleibt,
  damit v1 nie `plugin` wird; Opencode v2 löst über `surface-has-plugins.v2` und
  `surface-plugin-protocols.v2` nach `plugin` auf. `MODE=enforce`/`STRICT=true` sind seit
  bestandenem P6-Test gebacken (siehe §7).

**Fixierte, ehrliche Garantie.** Auf OpenCode v1 gilt die Zusage `permission` —
**best-effort, nicht garantiert** (PARTIAL: keine Delegations-Provenienz, Child-Session-
Propagation unverifiziert). Auf OpenCode v2 löst die Oberfläche nach `plugin` auf; das
Artefakt läuft seit P6 (2026-12-16, opencode v2.5.1) mit `MODE=enforce`/`STRICT=true` und
blockt nicht-delegierte Agenten per `effect`/`message`. Die `permissions[]`-Deny-Tripel
bleiben als statischer Fallback aktiv (`permission_deny_required`: Tier `permission` **oder**
`plugin`; P6b belegte, dass ein statisches Deny final ist und der Hook nicht doppelt
blockt). Auf Providern ohne Hook gilt `advisory` (rein prompt-basiert). Die Zusage bleibt
eine Convention boundary; die Tier `permission` darf **niemals als vollständig erzwungen**
beschrieben werden.

## 3. Resolver-Präzedenz & Fail-safe

Einzige Wahrheitsquelle:
`scripts/lib/providers.py::provider_runtime_gate_tier(pc, capabilities)`.
Zwei Registry-Split (D-C1): Maschinen-Flags kommen aus `config/ai-providers.yaml`
(`pc`), die deklarierte Tier aus `config/provider-capabilities.yaml` (`capabilities`).

Präzedenz (first match wins):

1. `provider_hooks_supported(pc)` → `hook`
2. `provider_runtime_gate_supported(pc)` (`has_plugins` + `plugin_protocol`) → `plugin`
3. `capabilities.runtime_gate == "permission"` → `permission`
4. sonst → `advisory`

Der Resolver **wirft nie**, ruft nie `sys.exit` und fällt nie auf eine
Hook-/Provider-Wahrheit zurück. Unbekannter/fehlender Provider, `None`/Nicht-Mapping
`pc`, absentes `runtime_gate` oder eine unlesbare Registry → `advisory`.

`config/provider-capabilities.yaml` deklariert `runtime_gate` explizit je Provider
(Pflicht wie bei `commands`); die Sync-Time-Invariante macht ein fehlendes Key zum
Testfehler, das Runtime-Verhalten bleibt trotzdem fail-safe `advisory`.

## 4. Die PARTIAL-Grenze der Tier `permission` (Phase 0)

A2 schreibt unter effektivem `strict` einen Main-Chat-Deny in der **Mapping-Form**
innerhalb der bestehenden Permission-Familien:

```json
{"edit": {"**": "deny"}, "bash": {"**": "deny"}}
```

- Der Deny blockiert Main-Chat-Writes/Bash in der **Main-Session**.
- **Nicht erzwungen ist die Delegations-Provenienz**: Eine delegierte Child-Session ist
  von der Main-Session nicht unterscheidbar.
- Die Child-Session-Propagation (`deriveSubagentSessionPermission`, Issue **#765**) ist
  **unverifiziert**. Die Tier `permission` darf deshalb **niemals als vollständig
  erzwungen** beschrieben werden — sie ist und bleibt PARTIAL.

Auf v2 schreibt dieselbe Gate-Ebene stattdessen `permissions[]`-Tripel
(`{action, resource: "**", effect: "deny"}`, ans Listenende); die PARTIAL-Grenze (keine
Delegations-Provenienz) gilt dort unverändert. Seit D1a(iii) (`f1030e12`) gilt auch dort die
Invariante „Deny und funktionierender Einstiegspunkt sind eins": ohne gültigen `default_agent` in
derselben Datei werden die Tripel nicht geschrieben bzw. zurückgenommen — genau eine laute Warnung
nennt den Zustand.

Offene Phase-0-Risiken (dokumentiert, nicht versteckt):

- **AN-6 / OQ-3:** Ob Agent-Frontmatter-Permissions den Root-Deny für
  `orchestrator`/`git` übersteuern, ist eine Hypothese. Zeigt die Real-Repo-Prüfung,
  dass der Root-Deny diese Rollen blockiert, wird A2 auf feinere `bash`/`edit`-Globs
  verengt — niemals auf einen gröberen Block.
- Solange diese Risiken offen sind, trägt der benachbarte Tier-Hinweis in
  `rules/1-generic/a2a-delegation-gates.md` die Grenze, nicht eine Abschwächung des
  Gate-Satzes.

## 5. Rendering: gestufte Zusage

`providers.runtime_gate_vars(pc, capabilities, config)` liefert das String-Bundle
`ENFORCEMENT_TIER`, `GATE_ENFORCED`, `GATE_PARTIAL`, `GATE_ADVISORY`,
`RUNTIME_GATE_PLUGIN_MODE`. Es wird an beiden Renderer-Seams in die
`provider_variables` injiziert (Context und Rules).

- `GATE_ENFORCED` = `true` für `hook` **und** `plugin` (so liefert es das Bundle). Auf Opencode
  v2 blockt das Plugin seit P6 (`MODE=enforce`/`STRICT=true`); der `permissions[]`-Deny bleibt
  als Fallback erhalten.
- `GATE_PARTIAL` = `true` nur für `permission`.
- `GATE_ADVISORY` = `true` nur für `advisory`.

`rules/1-generic/use-orchestrator.md` rendert innerhalb `{{#if ORCH_MODE_STRICT}}`
genau einen der drei zueinander exklusiven Blöcke. Die `GATE_ENFORCED`-Variante
reproduziert den bisherigen Strict-Wortlaut **verbatim** (`# CRITICAL GATE` +
`… ALLES -> \`orchestrator\`. Keine Ausnahmen.`), sodass die Ausgabe
Hook-fähiger Provider byte-identisch bleibt (F-05). Opencode v2 rendert wegen des
aufgelösten Tiers `plugin` ebenfalls diesen Block; durchgesetzt wird die Zusage dort seit
P6 vom `enforce`-Plugin, mit dem `permissions[]`-Deny als Fallback. Die Provenienz trägt der
Tier-Hinweis in `rules/1-generic/a2a-delegation-gates.md` (mit `{{ENFORCEMENT_TIER}}`
und Verweis auf „Bekannte Grenzen").

## 6. Consistency-Severity (A4)

`scripts/lib/consistency/orchestrator_strict.py::check_orchestrator_strict_hook_support`
leitet die Severity aus derselben Tier ab (Check-ID unverändert
`orchestrator-strict.no-hook-support`):

| Tier | Finding |
|---|---|
| `hook` / `plugin` | kein Finding |
| `permission` | INFO („partial enforcement, no provenance") |
| `advisory` | WARNING (Default); ERROR nur bei `orchestrator.require-runtime-gate: true` |

Derselbe `--validate`-Kanal meldet zusätzlich den INFO `orchestrator-strict.direct-dispatch-inert`,
wenn `orchestrator.mode: main-chat` gesetzt ist **und** `direct-dispatch-enabled` vorhanden ist —
dort hat der Key keinen Konsumenten (die Orchestrator-Rolle wird nicht emittiert); unter `strict`
oder `advisory` ist er wirksam und es entsteht kein Finding.

`orchestrator.require-runtime-gate` ist ein Boolean-Sibling-Key (Default `false`,
D-C2). `runtime-gate.plugin-mode` (`enum: [observe, enforce]`, Default `enforce` seit P6)
ist der Phase-1-Schema-Key (IC-16), speist das `GATE_*`-Bundle und beeinflusst die
Erzeugung des Artefakts nicht: `runtime_gate._baked_plugin_mode()` liefert immer
`enforce`. Ein explizites `observe` degradiert das Artefakt nicht; der Key bleibt
deklarativ.

## 7. Phase-1-Grenze (P6) — `MODE=enforce` seit 2026-12-16 freigeschaltet

Die native OpenCode-Plugin-Tier ist für die v2-Surface geliefert. Die P6-Live-Verifikation
wurde am **2026-12-16** mit opencode **v2.5.1** (node v22.22.1) durchgeführt; alle Punkte
P1-P7 sind **grün** (Main-Edit/-Shell deny mit unveränderter Datei, Allowlist-Kind allow,
Rogue-Kind deny, malformed deny, Throw blockt ohne HTTP 500, statisches Deny final ohne
Doppelblock, Kind-Session-Provenienz korrekt). Der Flip ist in #1256 umgesetzt:

- Das Plugin-Artefakt wird mit `MODE=enforce` und `STRICT=true` erzeugt
  (`runtime_gate._baked_plugin_mode()`); die `permissions[]`-Tripel bleiben als statischer
  Fallback aktiv (`permission_deny_required` für Tier `permission` **oder** `plugin`). Ein
  statisches `permissions[]`-deny ist final und ruft den Hook nicht auf (P6b) — es gibt
  keinen Doppelblock.
- Geklärter Laufzeitvertrag (ersetzt `[LIVE-OFFEN]`): die Runtime liest die **Mutation** des
  Events in place; ein reines Rückgabeobjekt wird ignoriert. `applyDecision` mutiert in
  place **und** gibt das Event zurück.
- `runtime_gate: plugin` bleibt in `config/provider-capabilities.yaml` uneingesetzt; die
  Tier `plugin` entsteht für v2 aus den aufgelösten Daten `surface-has-plugins.v2: true` und
  `surface-plugin-protocols.v2: opencode-plugin-v2-js`. Das statische `has_plugins: false`
  bleibt, damit v1 `permission` behält. Die provider-weite Deklaration bleibt `permission`.
- Der Modus `observe` bleibt als renderbare Test-/Legacy-Variante des Templates erhalten
  (registriert keinen Permission-Hook); das Legacy-v1-Template bleibt unverändert in seiner
  Semantik (kein Provider deployt es).
- Es wird weiterhin kein „vollständig erzwungen" behauptet: die Zusage bleibt eine
  Convention boundary, die `permission`-Tier laut §4 PARTIAL und Child-Session-Propagation
  (#765) unverifiziert.

**P6-Befunde (historisch eingeordnet):** Die früheren read-only Befunde (2026-10) galten dem
v1-Hook `tool.execute.before` (nur `throw`, keine Agent-Identität). Für die v2-Surface ist
der Permission-Hook `ctx.permission.hook("evaluate")` mit `agent`/`action`/`effect`/`message`
durch die P6-Live-Probe belegt; die Matrix P1-P7 ist geschlossen.

## 7a. Orchestrator-Route-Guard im v2-Plugin (#1713)

Das v2-Plugin blockiert im `enforce`-Modus nicht nur `edit`/`shell` für
nicht-delegierte Agenten, sondern im effektiven `orchestrator.mode: strict` auch
direkte Worker-Subagent-Spawns aus dem Main Chat. Datenquelle sind die
sync-zeit-gebackenen Konstanten `DISPATCHER_ROLES` (Rollen mit
`routing.addressability: excluded`, also `orchestrator`), `ENFORCE_ORCHESTRATOR_ROUTING`
(nur `strict`; `advisory`/`main-chat` = `false`) und `DIRECT_DISPATCH_TARGETS`
(`["git"]` für das #1172-Merge-Muster und den einzelnen expliziten Git-Befehl).
Der Permission-Event-Vertrag ist durch Spike Q3 belegt (`action: "subagent"`,
`agent` = Aufrufer, `resources: [Ziel-Agent-ID]`): `main chat -> orchestrator` und
`main chat -> git` bleiben erlaubt, jeder andere Worker-Spawn aus dem Main Chat wird
mit `effect: "deny"` + Grund abgelehnt; der Orchestrator darf Worker spawnen (nicht
sich selbst), Worker dürfen nicht an den Orchestrator zurück delegieren. Der Grund nennt
die tatsächliche Ursache: `orchestrator bypass` (Main Chat → Worker), `orchestrator
singleton` (Dispatcher → Dispatcher) bzw. `anti-recursion` (Worker → Dispatcher). Ohne
Ziel-Beleg in `resources` bleibt das Altverhalten `allow` (fail-open, dokumentierte
Grenze). Zweite, dokumentierte fail-open-Bedingung: ist `DISPATCHER_ROLES` leer (fehlende
oder malformed `config/role-defaults.yaml`), kann der Guard einen Dispatcher nicht
erkennen und erlaubt jeden Subagent-Spawn — laut warnend beim Sync (`runtime_gate.py`)
und beim Plugin-`setup` (`console.warn`), nie still. Jeder Subagent-Event wird als
Parent→Child-Kante geloggt. Die Zusage bleibt eine Convention boundary; die erlaubte
`git`-Ausnahme ist nur prompt-seitig auf Merge bzw. einen einzelnen Git-Befehl verengt.

## 8. #747-Avoidance

A2 liest und schreibt `opencode.json` ausschließlich über den bestehenden
Merge-Pfad in `scripts/lib/isolation.py` (`_read_json_safe` / `write_checked`) —
**nie** über den create-only Settings-Initializer
`context._init_provider_settings_json` (#747). Es wird kein neuer Root-Key erzwungen.

Der geteilte Managed-State `.opencode/agent-meta-state.json` ist namespaced
(`isolation-deny` und `runtime-gate-deny`); der A2-Writer ersetzt per
Read-Modify-Write nur seinen Namespace, zeichnet einen vorbestehenden User-Wert am
Glob `"**"` auf und stellt ihn bei einer `strict` → non-`strict`-Transition exakt
wieder her. Wiederholte Strict-Syncs sind idempotent (byte-identisch). Der
A2-Dispatch keyt auf `provider_runtime_gate_tier(...) == "permission"` und läuft
auch für Single-Provider-Projekte (nicht am ≥2-Provider-Guard der Isolation
gekoppelt). Auf v2 läuft zusätzlich der tierunabhängige
`reconcile_opencode_surface_gate` (siehe §4).

## 9. Referenzen

- `scripts/lib/runtime_gate.py::RUNTIME_GATE_TIERS` — Tier-Vokabel (Seam).
- `scripts/lib/providers.py::provider_runtime_gate_tier` / `::runtime_gate_vars` — Resolver + Bundle.
- `config/provider-capabilities.yaml:capabilities.<provider>.runtime_gate` — deklarierte Tier.
- `scripts/lib/isolation.py::_sync_opencode_runtime_gate` — A2-Root-Deny/Merge.
- `scripts/lib/isolation.py::permission_deny_required` / `::reconcile_opencode_surface_gate` — v2-Gate-Ebene.
- `config/ai-providers.yaml:Opencode.surface-has-plugins` / `:surface-plugin-protocols` — Daten, die die Tier `plugin` für v2 auflösen.
- `templates/plugins/runtime-gate.opencode-v2-plugin.js.tmpl` — v2-Artefakt (`enforce` seit P6; `observe` renderbar).
- `scripts/lib/consistency/orchestrator_strict.py` — tier-abgeleitete Severity.
- `rules/1-generic/use-orchestrator.md`, `rules/1-generic/a2a-delegation-gates.md` — gestufte Zusage.
