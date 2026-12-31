# Ask-User Default

Jede Frage an den Menschen nutzt zuerst das native Frage-Tool des aktiven Providers. Plain Text bzw. der Relay-Block ist nur ein einmaliger Fallback, wenn das native Tool fehlt, abgelehnt, auto-dismissed oder leer ist.

{{#if ASK_USER_TOOL_ENABLED}}
## Standardkanal: natives Frage-Tool

Nutze `{{ASK_USER_TOOL_NAME}}` als Default für jede Rückfrage (nicht nur unbekannten Intent), max. {{ASK_USER_MAX_OPTIONS}} Optionen, genau eine Frage pro Aufruf. Der Tool-Name kommt aus den Provider-Daten; kein Template nennt einen Provider-Namen.
{{/if}}
{{#if ASK_USER_RELAY_ENABLED}}
{{#if ASK_USER_TOOL_ENABLED}}
## Fallback (einmalig)

Fehlt das native Tool (Subagent-Position, headless/nicht-interaktiv), versuche es nicht. Bei `denied`, `auto-dismissed` oder leer: genau einmal auf Plain Text oder fenced `ask-user`-Relay-Block degradieren. Kein Retry, kein Polling, kein Warten im selben Turn, keine erfundene Antwort, kein erfundener Tool-Aufruf.
{{else}}
## Fallback-Kanal (kein natives Tool)

Kein natives Frage-Tool deklariert: Rückfragen als Plain Text oder fenced `ask-user`-Relay-Block; genau eine Frage pro Aufruf, genau eine Degradation, kein Retry, kein Polling, kein Warten, keine erfundene Antwort, kein erfundener Tool-Aufruf.
{{/if}}
{{/if}}

## Kanonischer Frage-Vertrag

- Genau eine Frage pro Gate; nie ein Fragenkatalog.
- `header` (Pflicht, max. 12 Zeichen), `question` (max. 500 Zeichen).
- 2–5 `options` mit `label` (max. 80) und `description` (max. 200).
- `recommended` (1-basierter Index oder `null`), `abort` (Boolean).
- `multi_select` und `allow_free_text` nur opt-in, Default `false`.

## Policy und Capability trennen

`orchestrator.unknown-fallback.ask-user` (Policy: *ob* gefragt wird) und `ask_user_tool` (Capability: *ob* natives Tool existiert) bleiben unabhängig.

## Subagent und Headless

Die Capability beschreibt die Provider-Surface, nicht die Rolle. In Subagent-Position oder headless/nicht-interaktiven Läufen wird das native Tool nie versucht; dort gilt direkt der einmalige Fallback. Fehlender Capability-Eintrag fällt sicher auf den Fallback zurück.
