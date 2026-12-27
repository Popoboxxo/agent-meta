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

{{#if ORCH_LOCAL_DELEGATION_CONFIGURED}}
## Lokale Modelle: Pool, Policy und Guardrails

- **Pool und Quelle:** Der effektive Modell-Pool für `payload.model_override` enthält aktive, nicht ignorierte `local-models` des Ziel-Providers (Quelle `local`, `ignore-local` beachtet); ein lokales Modell außerhalb des effektiven Pools wird verworfen (Rollen-Default).
- **Default-Deny-Policy:** Dynamische lokale Delegation ist standardmäßig aus (`local-delegation.mode: off`); ein lokales Modell ist nur zulässig bei `mode: allowlist` mit Rolle in `allowed-roles` oder `mode: all-workers`.
- **Security-Opt-in:** Sicherheitskritische Rollen erhalten kein lokales Modell ohne `allow-local-for-security: true` (`model-routing.security-local-blocked`); ohne Opt-in bleibt der Rollen-Default.
- **Kein `tier_override`:** `payload.tier_override: local` ist ungültig (`local` ist kein Tier).
- **Audit:** `model_override=<id> (source=local, applied|rejected: <reason>)` im Tracker.
- **D9-Lokal-Guardrails:** Für lokale Dispatches gelten Write-Proof und die lokale Mini-Task-Hülle; die Zero-Write-Reaktion (`local-delegation.on-zero-write: block|escalate`, kein weiterer lokaler Retry, Eskalation nur nicht-lokal, nie Schleife) richtet sich nach dem provider-effektiven Wert; verbindlich ist `orchestrator.md` §10.
- **D10-Ausrichtung:** Eine explizite Runtime-Nutzerinstruktion (z. B. „delegiere X lokal", „alle Worker lokal") kann die `local-delegation`-Policy für diese Session öffnen, wenn effektiv `local-delegation.runtime-instructions` true ist (Default true); Security-Rollen bleiben fail-closed, D9-Caps/Write-Proof sind unverändert; `resolve_model_override` bleibt zustandslos/config-getrieben und ein Session-Override wird nicht im A2A-Envelope transportiert; verbindlich sind `orchestrator.md` §4b/§10.
{{/if}}
{{#if ORCH_SPAWN_LIMITS_CONFIGURED}}
## Spawn-Limits pro Modellklasse (advisory)

`orchestrator.delegation.spawn-limits` begrenzt pro Modellklasse `max-parallel` (gleichzeitige Worker) und `max-total` (Spawns pro Assignment). Der effektive Parallel-Cap ist `min(max-parallel-agents, class cap)`; die globale `max-parallel-agents` bleibt die absolute Obergrenze. Bei Überschreitung gilt standardmäßig: stop + tell user (stoppen und den User mit Optionen informieren). D3-, D8- und D10-Lokal-Dispatches zählen unter der Klasse `local`. Spawn-Limits bleiben Orchestrator-/Tracker-Zustand: kein neues A2A-Envelope-/Schema-Feld und kein Zähler im `payload`. Verbindlich sind `orchestrator.md` §6/§10.
{{/if}}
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
- **Singleton-Orchestrator (Punkt 2) stützt sich nur auf die selbstdeklarierte Agenten-Identität** (`#agent-meta:agent=<name>` in `.claude/hooks/orchestrator-guard.sh`), im Hook dokumentiert als "soft, self-reported convention, not a security boundary". Jeder Agent kann sich als privilegiert deklarieren; das Harness-`agent_id` nennt nur "irgendein Subagent", nicht die Rolle. **Bewusste Design-Grenze, kein behebbarer Bug.** Harte Grenzen brauchen Kontrollen außerhalb des Agenten-Systems (Branch-Protection, Pre-Receive-Hooks, Review-Pflicht); destruktive Operationen bleiben nutzergenehmigt.
- **`resolve_tier_override()` und `resolve_model_override()` sind dormant by design** — es gibt keinen Interception-Punkt im Runtime-Dispatch (siehe `validate_envelope()`-Docstring in `scripts/lib/delegation_syntax.py`). Die Guardrails sind prompt-basiert durchgesetzt (Orchestrator-Template, Tier-/Modell-Selection-Sektion); die Python-Funktionen sind die testbaren Referenz-Implementierungen.
- **`subagent_permissions` (optional) ist auf ALLEN Providern prompt-basiert plus Sync-Time-Validierung** — es gibt keinen Runtime-Dispatch-Gate. Die `strict`/`warn`-Anweisung oben wird nur gerendert, wenn der Modus aktiv ist; ein Modell kann sie ignorieren (identische, akzeptierte Grenze wie bei `orchestrator.mode: strict`). Bei `off` wird nichts gerendert.
- **Große Ergebnisse gehören in Dateien, nicht in den Return-Channel.** Der synchrone Tool-Result-Kanal hat ein undokumentiertes Größenlimit; überlange Antworten können ohne Fehlersignal beschnitten zurückkommen (agent-meta #514). Read-only-Rollen ohne `Write` (`Plan`, `Explore`, `code-reviewer`) sind davon strukturell betroffen. Daher: Artefakte ab ~1000 Zeilen (Pläne, Konzepte, Reviews) immer von einer schreibfähigen Rolle in eine Datei schreiben lassen und nur den Pfad zurückgeben. Empfangene Ergebnisse auf Vollständigkeit prüfen (fehlender Kopf/erste Abschnitte = Truncation), nicht blind weiterverarbeiten.
