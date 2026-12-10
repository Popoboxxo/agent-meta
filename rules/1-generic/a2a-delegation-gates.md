# A2A Anti-Re-Delegation Gates

## Enforced Gates (aktiv prüfen — HARD REJECT)

1. **No Self-Handoff / No Re-Delegation:** Ein `payload`, der mit "Du bist..." beginnt, ist ein Re-Delegations-/Spec-Dump-Versuch → HARD REJECT.
{{#if ORCH_TOPOLOGY_EFFECTIVE_PRIMARY}}
2. **Orchestrator-Topologie (Session-Einstieg):**
   G1 Ein Worker dispatcht NIE einen `orchestrator` — HARD REJECT, bei jedem N.
   G2 Der Orchestrator ist der Session-Einstieg; ein Start im Main Chat erfüllt
      dieses Gate nur, wenn er jede Entwicklungsaufgabe an den `orchestrator`
      delegiert (oder `orchestrator.mode: main-chat` setzt). Höchstens
      {{ORCH_MAX_INSTANCES}} gleichzeitig (bei 1 gilt der heutige Singleton),
      jede mit eindeutiger `orchestrator_id` und disjunktem Scope. Fehlende
      oder doppelte ID = HARD ERROR beim Spawn (beide Eigentümer nennen).
   G3 Ein Orchestrator dispatcht NIE einen Orchestrator — HARD REJECT.
   Fehlende Provider-Unterstützung degradiert laut auf `subagent`.
{{else}}
{{#if ORCH_TOPOLOGY_EFFECTIVE_EXPLICIT}}
2. **Orchestrator-Topologie ({{ORCH_TOPOLOGY}}):**
   G1 Ein Worker dispatcht NIE einen `orchestrator` — HARD REJECT, bei jedem N.
   G2 Unter `subagent`/`hybrid` spawnt NUR `main_chat` den Orchestrator; unter
      `primary` ist der Orchestrator der Session-Einstieg. Höchstens
      {{ORCH_MAX_INSTANCES}} gleichzeitig (bei 1 gilt der heutige Singleton),
      jede mit eindeutiger `orchestrator_id` und disjunktem Scope. Fehlende
      oder doppelte ID = HARD ERROR beim Spawn (beide Eigentümer nennen).
   G3 Ein Orchestrator dispatcht NIE einen Orchestrator — HARD REJECT.
   Der Main Chat ist der einzige Aggregator; fehlende Provider-Unterstützung
   degradiert laut auf `subagent`.
{{else}}
2. **Orchestrator-Singleton:** NUR `main_chat` darf den `orchestrator` spawnen. Worker{{#if ROLE_ORCHESTRATOR_ACTIVE}} → `orchestrator`{{/if}} → HARD REJECT (siehe `singleton-orchestrator-architecture.md`).
{{/if}}
{{/if}}
3. **Execution-Trace-Isolation:** Worker-Output muss strukturiert sein (STATUS, RESULT, ARTIFACTS). Keine rohen Logs propagieren. Ein Worker-Lauf, der ohne diesen Abschluss-Report endet, gilt als `failed`.

## Degradierte Checks (Doku-Pflicht, kein Gate — Issue #346)

Diese Checks sind dokumentierte Konventionen, keine erzwungenen Gates. Die
eigene Modell-Prüfung war Ritual ohne Gate-Wirkung — Plattform-Limits decken
den praktischen Fehlerfall ab:

| Check | Status | Begründung |
|---|---|---|
| `delegation_depth ≤ {{A2A_MAX_DEPTH}}` | dokumentiert | Die Plattform (z.B. Claude Code) erzwingt Tiefenlimits ohnehin; eigene Prüfung ist redundant. |
| Plattform-Tiefenlimit | Hinweis | Laut Plattform-Doku (Claude Code, in diesem Repo nicht verifiziert): Subagenten schachteln bis 3 Ebenen unter dem Main Chat; änderbar über die Env-Var `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH`. |
| `max_depth` via project.yaml (`orchestrator.delegation.max_depth`) | live (Soft Gate) | sync liest den Key (Default 10, geklemmt 1–50) in `A2A_MAX_DEPTH`; der Orchestrator rendert ihn als Soft Gate `depth>{{A2A_MAX_DEPTH}}`. Kein Hard-Reject: der enforced-Pfad wurde aus `validate_envelope()` entfernt |

## Schema-erzwungen: `payload.t ≤ {{A2A_T_SIZE_LIMIT}} Zeichen` (Issue #812)

Das Task-Zeilen-Limit ist **kein** reiner Doku-Check mehr, sondern maschinell hinterlegt:

- **JSON Schema:** `schemas/a2a-handoff.schema.json` deklariert `maxLength: {{A2A_T_SIZE_LIMIT}}`
  für `payload.t` (Einzel-Envelope) und für jeden Batch-Eintrag `payload[].t`; das
  universelle Payload-Schema `schemas/handoffs/task-spec.schema.json` trägt dasselbe Limit
  für `t`. Jede Schema-Validierung (z.B. via `jsonschema`) weist überlange Task-Zeilen ab.
- **Validator:** `validate_envelope()` in `scripts/lib/delegation_syntax.py` prüft die Länge
  zusätzlich stdlib-only (ohne `jsonschema`) und meldet getrennt `payload.t` bzw.
  `payload[<index>].t` mit einem klaren Fehler.
- **Eine Quelle:** Das Limit stammt aus `orchestrator.handoff.t-size-limit` (Default 300),
  aufgelöst über `resolve_a2a_t_size_limit()` in `scripts/lib/config.py` — dieselbe Quelle
  wie der Platzhalter `{{A2A_T_SIZE_LIMIT}}`. Ein Konsistenztest bindet Schema-`maxLength`
  und Framework-Default aneinander.

> Laufzeit-Hinweis: `validate_envelope()` bleibt eine manuell aufrufbare Utility ohne
> automatischen Dispatch-Interception-Punkt (siehe „Bekannte Grenzen"). Das Schema-Limit
> greift überall dort, wo ein Envelope tatsächlich schema-validiert wird; der
> Prompt-Appell bleibt für den normalen Dispatch bestehen.

## Per-Task-Tier: `payload.tier_override` (optional — Issue #346)

Neues optionales Envelope-Feld: `payload.tier_override: <tier>` übersteuert die
Rolle→Tier-Auflösung (`role-defaults.yaml` → `model`) nur für genau diesen Dispatch.

**Guardrails (Referenz-Implementierung: `resolve_tier_override()` in `scripts/lib/delegation_syntax.py`):**

1. **Preset-Bounds:** Der Tier-Name muss im aktiven tier-preset existieren (`config/tier-presets.yaml` — globales `tiers:` plus `providers.<provider>.tiers` wenn Provider-Kontext vorliegt). Unbekannter Tier oder Tier außerhalb des Presets → Override wird verworfen, Fallback auf Rollen-Default.
2. **Kein Downgrade sicherheitskritischer Rollen:** Rollen aus `tier-override-policy.security-critical-roles` (`config/role-defaults.yaml`; Default: {{#if ROLE_SECURITY_AUDITOR_ACTIVE}}`security-auditor`{{#if ROLE_CODE_REVIEWER_ACTIVE}}, `code-reviewer`{{/if}}{{else}}{{#if ROLE_CODE_REVIEWER_ACTIVE}}`code-reviewer`{{else}}keine aktive Rolle{{/if}}{{/if}}) können per Override nur gleich- oder höhergestuft werden.
3. **Audit-Log-Pflicht:** Jeder Override-Versuch — angenommen ODER abgelehnt — wird im Delegations-Tracker/Checkpoint protokolliert: `tier_override=<tier> (applied|rejected: <reason>)`.

## Per-Task-Modell: `payload.model_override` (optional)

`payload.model_override: <modell-id>` (auch je Batch-Eintrag) wählt ein Modell aus dem effektiven Pool des Ziel-Providers; `provider` ist Pflicht vom Aufrufer, nie aus dem Envelope.

**Guardrails (`resolve_model_override()`):**

1. **Pool-Containment:** nur Modelle aus dem effektiven Pool (Tiers plus aktive Sammler, Ignore-Flags beachtet), sonst Rollen-Default.
2. **Kein Free-Modell für sicherheitskritische Rollen** ohne `allow-free-for-security: true` (`model-routing.security-free-blocked`; Opt-in: WARNUNG `model-routing.security-free-optin`).
3. **Audit:** `model_override=<id> (applied|rejected: <reason>)` im Tracker.

{{#if SUBAGENT_PERMISSIONS_STRICT}}
## Subagent Permission Policy (strict)

- Dispatche NUR Subagenten, deren Rollen-Template eine explizite allow/deny-Deklaration
  besitzt (nicht-leere `tools:`-Liste in der Frontmatter). Fehlt sie → NICHT dispatchen,
  an `main_chat` eskalieren.
- Jedes Subagenten-Ergebnis MUSS dem Format `STATUS` / `RESULT` / `ARTIFACTS` folgen.
  Ein Ergebnis ohne alle drei Felder wird verworfen; der Subagent wird genau EINMAL mit
  Format-Hinweis erneut dispatcht. Zweiter Verstoß → Eskalation an `main_chat`.
{{/if}}
{{#if SUBAGENT_PERMISSIONS_WARN}}
## Subagent Permission Policy (warn)

- Prüfe jedes Dispatch auf explizite allow/deny-Deklaration und jedes Ergebnis auf
  `STATUS` / `RESULT` / `ARTIFACTS` — blockiere aber NICHT.
- Protokolliere Verstöße als Zeile `SUBAGENT_PERMISSION_WARNING: <role> — <reason>` im
  eigenen Abschluss-Report und fahre fort.
{{/if}}
{{#if GATE_NEUTRAL}}
## Runtime-Enforcement-Tier (multiple providers, see adapter)

Dieser geteilte Kontext wird von mehreren Providern gelesen und nennt deshalb
kein einzelnes Tier. Der konkrete `# CRITICAL GATE`-Tier steht im
provider-eigenen Kanal (Adapter- bzw. Rules-Datei, siehe Adapter) und ist dort
benannt. Die konkreten Grenzen dieses Schutzes stehen unter „Bekannte Grenzen".
{{else}}
## Runtime-Enforcement-Tier: `{{ENFORCEMENT_TIER}}`

Ob der `# CRITICAL GATE` („MAIN CHAT darf nicht selbst editieren") auf diesem
Provider per Runtime-Gate (`hook`/`plugin`), nur partiell über den
Permission-Layer (`permission`, ohne Delegations-Provenienz) oder rein
prompt-basiert (`advisory`) durchgesetzt wird, nennt das Tier
`{{ENFORCEMENT_TIER}}`. Die konkreten Grenzen dieses Schutzes stehen unter
„Bekannte Grenzen".
{{/if}}

## Bekannte Grenzen

- **Destructive-Gate-Ask (#1217, DEFAULT AUS):** Der optionale `ask`-Pfad für `git branch -D` / `git push --delete` / `git push :<ref>` zeigt den unveränderten Befehl im Harness-Dialog; die Freigabe gibt ausschließlich der Mensch, nie ein Agent, Sentinel (`#agent-meta:agent=…`), `agent_id` oder vom Modell geschriebener Text. Diese Quellen können weder `ask` auslösen noch `permissionDecision: "allow"` erzeugen, und ein späteres Strict-/Mutations-Verdikt gewinnt immer (`exit 2`). Ohne positiv festgestellte Interaktivität (Headless/unbekannt) bleibt es beim harten `exit 2` — kein Fail-Open. Der Audit-Eintrag `decision=asked` bedeutet nur „Prompt angeboten", nicht „Befehl ausgeführt"; `approved`/`denied` ohne Harness-Event werden nicht geloggt. Aktivierung bleibt bis zum dokumentierten Live-Test aus (Spec OFFEN 1).
- **Singleton-Orchestrator (Punkt 2) wird nur über eine Selbstdeklaration der Agenten-Identität gestützt** (`#agent-meta:agent=<name>` in `.claude/hooks/orchestrator-guard.sh`), die im Hook-Quelltext selbst als "soft, self-reported convention, not a security boundary" dokumentiert ist. Jeder Agent kann sich technisch als privilegiert deklarieren. **Das ist eine bewusste Design-Grenze, kein behebbarer Bug:** Claude Code liefert seit Kurzem zwar ein `agent_id`-Feld im PreToolUse-Payload (harness-gesetzt, nicht selbst-deklariert — seit Issue #683 genutzt, um Write/Edit/Bash für JEDEN dispatchten Subagenten von der Strict-Mode-Main-Chat-Blockade freizustellen), aber das sagt nur "irgendein Subagent", nicht "welche Rolle". Für die ROLLEN-Identität (git vs. orchestrator, für den Git-Mutation-Gate) liefert kein Provider ein echtes Feld — der Hook kann die Sentinel-Behauptung also weiterhin nicht verifizieren. Der Guard ist ein Konventions-Schutz gegen Versehen, kein Schutz gegen einen Agenten, der die Regel bewusst umgeht. Wer eine harte Grenze braucht, muss Git-Mutationen außerhalb des Agenten-Systems absichern (Branch-Protection, Pre-Receive-Hooks, Review-Pflicht) — zerstörerische Operationen (`push --force`, `reset --hard`, `clean -fd`, `branch -D`) bleiben deshalb ausdrücklich zustimmungspflichtig durch den Nutzer.
- **`resolve_tier_override()` und `resolve_model_override()` sind dormant by design** — es gibt keinen Interception-Punkt im Runtime-Dispatch (siehe `validate_envelope()`-Docstring in `scripts/lib/delegation_syntax.py`). Die Guardrails sind prompt-basiert durchgesetzt (Orchestrator-Template, Tier-/Modell-Selection-Sektion); die Python-Funktionen sind die testbaren Referenz-Implementierungen.
- **`subagent_permissions` (optional) ist auf ALLEN Providern prompt-basiert plus Sync-Time-Validierung** — es gibt keinen Runtime-Dispatch-Gate. Die `strict`/`warn`-Anweisung oben wird nur gerendert, wenn der Modus aktiv ist; ein Modell kann sie ignorieren (identische, akzeptierte Grenze wie bei `orchestrator.mode: strict`). Bei `off` wird nichts gerendert.
- **Große Ergebnisse gehören in Dateien, nicht in den Return-Channel.** Der synchrone Tool-Result-Kanal hat ein undokumentiertes Größenlimit; überlange Antworten können ohne Fehlersignal beschnitten zurückkommen (agent-meta #514). Read-only-Rollen ohne `Write` (`Plan`, `Explore`, `code-reviewer`) sind davon strukturell betroffen. Daher: Artefakte ab ~1000 Zeilen (Pläne, Konzepte, Reviews) immer von einer schreibfähigen Rolle in eine Datei schreiben lassen und nur den Pfad zurückgeben. Empfangene Ergebnisse auf Vollständigkeit prüfen (fehlender Kopf/erste Abschnitte = Truncation), nicht blind weiterverarbeiten.
