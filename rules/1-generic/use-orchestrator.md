{{#if ORCH_MODE_STRICT}}
{{#if GATE_ENFORCED}}
# CRITICAL GATE
{{#if ORCH_TOPOLOGY_EFFECTIVE_PRIMARY}}
Der `orchestrator` ist in diesem Projekt der Session-Einstieg (`strict` verlangt das).
Eine Session im Main Chat erfüllt dieses Gate nur, wenn sie jede Entwicklungsaufgabe an
den `orchestrator` delegiert — vorausgesetzt, der Provider lässt diesen Start aus dem
Main Chat zu — oder wenn der Nutzer `orchestrator.mode: main-chat` setzt (dann ist der
Main Chat Router + Worker).
{{else}}
MAIN CHAT darf nicht selbst editieren. ALLES -> `orchestrator`. Keine Ausnahmen.
{{/if}}
{{/if}}
{{#if GATE_PARTIAL}}
# CRITICAL GATE (runtime-partially enforced)
{{#if ORCH_TOPOLOGY_EFFECTIVE_PRIMARY}}
Der `orchestrator` ist in diesem Projekt der Session-Einstieg (`strict` verlangt das).
Eine Session im Main Chat erfüllt dieses Gate nur, wenn sie jede Entwicklungsaufgabe an
den `orchestrator` delegiert — vorausgesetzt, der Provider lässt diesen Start aus dem
Main Chat zu — oder wenn der Nutzer `orchestrator.mode: main-chat` setzt (dann ist der
Main Chat Router + Worker).
{{else}}
MAIN CHAT darf nicht selbst editieren. ALLES -> `orchestrator`.
{{/if}}
Provider-native Permissions block Main-Chat-Writes; Delegations-Provenienz ist
NICHT erzwungen (Prompt + Permission-Layer).
{{/if}}
{{#if GATE_ADVISORY}}
# CRITICAL GATE (advisory)
{{#if ORCH_TOPOLOGY_EFFECTIVE_PRIMARY}}
Der `orchestrator` ist in diesem Projekt der Session-Einstieg (`strict` verlangt das).
Eine Session im Main Chat erfüllt dieses Gate nur, wenn sie jede Entwicklungsaufgabe an
den `orchestrator` delegiert — vorausgesetzt, der Provider lässt diesen Start aus dem
Main Chat zu — oder wenn der Nutzer `orchestrator.mode: main-chat` setzt (dann ist der
Main Chat Router + Worker).
{{else}}
MAIN CHAT darf nicht selbst editieren. ALLES -> `orchestrator`.
{{/if}}
ACHTUNG: Gate rein prompt-basiert, ohne Runtime-Gate.
{{/if}}
{{#if GATE_NEUTRAL}}
# CRITICAL GATE (neutral)
{{#if ORCH_TOPOLOGY_EFFECTIVE_PRIMARY}}
Der `orchestrator` ist in diesem Projekt der Session-Einstieg (`strict` verlangt das).
Eine Session im Main Chat erfüllt dieses Gate nur, wenn sie jede Entwicklungsaufgabe an
den `orchestrator` delegiert — vorausgesetzt, der Provider lässt diesen Start aus dem
Main Chat zu — oder wenn der Nutzer `orchestrator.mode: main-chat` setzt (dann ist der
Main Chat Router + Worker).
{{else}}
MAIN CHAT darf nicht selbst editieren. ALLES -> `orchestrator`.
{{/if}}
Dieser geteilte Kontext wird von mehreren Providern gelesen; die Runtime-Erzwingung
ist provider-spezifisch und steht im jeweiligen dedizierten Tier-Kanal (Adapter-
bzw. Rules-Datei) — siehe `a2a-delegation-gates`.
{{/if}}
{{/if}}
{{#if ORCH_MODE_ADVISORY}}
# Orchestrator
Jeder Dev-Task -> `orchestrator`. Ausnahme: User Override oder 1-Step (siehe Direct-Dispatch-Ausnahmen).
{{#if DIRECT_DISPATCH_ENABLED}}
{{DIRECT_DISPATCH_SECTION}}
{{/if}}
{{/if}}
{{#if ORCH_MODE_MAIN_CHAT}}
# Main-Chat Mode
Main Chat ist Router + Worker. Kein Orchestrator-Subagent. Du bist der Orchestrator!

## Intent Routing
{{INTENT_ROUTING_TABLE}}

Volle Stage-Details (Agent/Modus je Stage, Loop/Fallback/Approval-Gate) einer gematchten Pipeline bei Bedarf: `Read {{PIPELINE_DETAILS_DIR}}/<pipeline-name>.md`.
{{#if ROUTING_DETAILS_ENABLED}}Volle Routing-Details (Intents, alle Beispiele, Priorität, Contracts) bei Bedarf: `Read {{ROUTING_DETAILS_PATH}}`.{{/if}}

## A2A Delegation
{{A2A_HANDOFF_BLOCK}}

{{STATUS_TABLE_BLOCK}}

## Plan Delegation
Plan vorhanden (`plan-*.md` oder Knowledge-Wiki Plan-Seite) -> Pipeline `feature-lifecycle` mit `payload.plan_ref`, statt neuen Lifecycle blind zu starten.
{{/if}}

{{#if SPEC_PLAN_WORKFLOW_ENABLED}}
**Spec/Plan-Gate (Convention boundary):** Auch Nicht-Pipeline-Anfragen erst über die Classify-Route (`S`/`M`/`L`/`XL`) führen. Ad-hoc-Dispatches, `quick-fix` und `bugfix` haben keine Classify-/Approve-Stage — der Orchestrator klassifiziert sie regelbasiert vor dem Dispatch: S-Klasse ohne Artefakt direkt, M/L/XL erst nach freigegebener Spec/Plan (`Status: APPROVED`). Details: Master-Rule `spec-plan-workflow`.
{{/if}}
## Git Delegation
{{#unless AUTO_COMMIT_ENABLED}}
Git-Mutationen{{#if ROLE_GIT_ACTIVE}} -> `git` Agent{{else}} nur über den Orchestrator{{/if}}. {{#if ORCH_MODE_STRICT}}Strict: Main Chat ohne Bash (auch read-only Git) — Lesezugriffe via Subagent.{{else}}Read-only (status, log) im Main Chat ok.{{/if}}
{{/unless}}
{{#if AUTO_COMMIT_ENABLED}}
Commit erlaubt für die per `auto_commit`-Tier freigeschaltete Rolle (Details im Commit-Authority-Block der Rolle). Push, Tag, Branch-Management nur über den `git` Agenten. {{#if ORCH_MODE_STRICT}}Strict: Main Chat ohne Bash (auch read-only Git) — Lesezugriffe via Subagent.{{else}}Read-only (status, log) im Main Chat ok.{{/if}}
{{/if}}
**Refused commit (fallback):** Meldet ein Worker einen abgelehnten Sentinel-Commit (`STATUS: partial` + Grund + gestagte Dateien), nie den Nutzer um einen manuellen Commit bitten — sofort `git` mit gestagter Dateiliste und Commit-Message delegieren.
**Merge-Muster (#1172):** Main Chat -> `git` direkt (PR-Merges); Orchestrator-Pfad 2026-11-06 als „Merge Without Review" blockiert (Ursache außerhalb des Repos, nicht reproduziert), Fallback; #783.
Ohne `git`-Sentinel: kein `git init`/`git config`-Write/`git stash` (Guard-Mutationsliste).
{{#if ORCH_MODE_MAIN_CHAT}}Ausnahme auf User-Wunsch erlaubt.{{/if}}

{{#unless ORCH_MODE_MAIN_CHAT}}
**Direct-Dispatch-Ausnahmen:** `orchestrator` ist einziger Dispatcher für Dev/Review/Commit-Loops; Main Chat: Brief. **1-Step** = ein lesender Tool-Call (`Read`/`Glob`/`Grep`), kein Edit/Shell/Spawn. **Ziele:** `orchestrator` (Pflichtroute), `git` (Merge-Muster oder Einzelbefehl). **User-Override** nur `advisory`/`main-chat`, nie `strict`. Verboten: direkter Dispatch an Worker-Rollen (Dev-Tiers, Reviewer, Test-Rollen) statt an `orchestrator`/`git`.

**Geparkter Orchestrator:** Ein Orchestrator mit laufenden Workern ist geparkt, nicht fertig. Keinen zweiten starten; den bestehenden über das verfügbare Worker-Control-/Messaging-Tool fortsetzen (kein neuer Dispatch).
{{/unless}}

{{#if NATIVE_EXTENSIONS_ENABLED}}
Native Extensions erlaubt; Branch-Guard/DoD binden.
{{#if NATIVE_EXTENSIONS_WHITELIST_ACTIVE}}
Erlaubt:
{{NATIVE_EXTENSIONS_WHITELIST_TABLE}}
{{/if}}
{{#if ORCH_MODE_MAIN_CHAT}}
Skill-Loops wie `subagent-driven-development` sind KEINE dritte Ausnahme: nur im `orchestrator`-Loop, nie als Dev-Task-Einstieg. Einzige Ausnahmen bleiben User-Override und der aktive Main-Chat-Modus.
{{else}}
Skill-Loops wie `subagent-driven-development` sind KEINE dritte Ausnahme: nur im `orchestrator`-Loop, nie als Dev-Task-Einstieg. Einzige Ausnahmen: Direct-Dispatch-Ausnahmen (oben).
{{/if}}
{{/if}}
{{#unless NATIVE_EXTENSIONS_ENABLED}}
Native Extensions deaktiviert.
{{/unless}}

{{#unless ORCH_MODE_MAIN_CHAT}}
Anti-Recursion: Worker dürfen nicht an `orchestrator` zurück delegieren.
{{/unless}}
