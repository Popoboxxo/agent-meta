# Ask-User Default

Jede Frage an den Menschen nutzt zuerst das native Frage-Tool des aktiven
Providers. Plain Text bzw. der Relay-Block ist ausschließlich ein einmaliger
Fallback, wenn das native Tool nicht verfügbar oder der Aufruf abgelehnt,
auto-dismissed oder leer ist.

{{#if ASK_USER_TOOL_ENABLED}}
## Standardkanal: natives Frage-Tool

Nutze `{{ASK_USER_TOOL_NAME}}` als Default für jede Rückfrage an den Nutzer
(nicht nur für unbekannten Intent), mit höchstens {{ASK_USER_MAX_OPTIONS}}
Optionen und genau einer Frage pro Aufruf. Der Tool-Name kommt aus den
Provider-Daten; kein generisches Template nennt einen Provider-Namen.
{{/if}}
{{#if ASK_USER_RELAY_ENABLED}}
{{#if ASK_USER_TOOL_ENABLED}}
## Fallback (einmalig)

Ist das native Tool in dieser Session nicht angeboten (Subagent-Position,
headless/nicht-interaktiv), versuche es nicht. Antwortet es `denied`,
`auto-dismissed` oder leer, degradiere genau einmal auf Plain Text oder den
fenced `ask-user`-Relay-Block. Kein Retry, kein Polling, kein Warten auf eine
Antwort im selben Turn, keine erfundene Antwort, kein erfundener Tool-Aufruf.
{{else}}
## Fallback-Kanal (kein natives Tool)

Für diesen Provider/diese Session ist kein natives Frage-Tool deklariert.
Stelle Rückfragen daher als Plain Text oder als fenced `ask-user`-Relay-Block
— genau eine Frage pro Aufruf, genau eine Degradation, kein Retry, kein
Polling, kein Warten, keine erfundene Antwort, kein erfundener Tool-Aufruf.
{{/if}}
{{/if}}

## Kanonischer Frage-Vertrag

- Genau eine Frage pro Gate; nie ein Fragenkatalog.
- `header` (Pflicht, max. 12 Zeichen), `question` (max. 500 Zeichen).
- 2–5 `options` mit `label` (max. 80) und `description` (max. 200).
- `recommended` (1-basierter Index oder `null`), `abort` (Boolean).
- `multi_select` und `allow_free_text` nur opt-in, Default `false`.

## Policy und Capability trennen

`orchestrator.unknown-fallback.ask-user` ist die Policy, *ob* bei unbekanntem
Intent gefragt wird. `ask_user_tool` ist die Capability, *ob* ein natives
Tool existiert. Beide Werte bleiben unabhängig und werden nicht zusammengelegt.

## Subagent und Headless

Die Capability beschreibt die Provider-Surface, nicht die Rolle. In
Subagent-Position oder headless/nicht-interaktiven Läufen wird das native Tool
nie versucht; dort gilt direkt der einmalige Fallback. Ein fehlender
Capability-Eintrag fällt sicher auf den Fallback zurück.
