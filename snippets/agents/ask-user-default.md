{{#if ASK_USER_TOOL_ENABLED}}
**User questions — native tool first (rule `ask-user-default`):** Ask the human through the session's native ask-user tool `{{ASK_USER_TOOL_NAME}}` by default (max. {{ASK_USER_MAX_OPTIONS}} options; one question per call; canonical limits: `header` ≤ 12, `question` ≤ 500, `label` ≤ 80, `description` ≤ 200). If the session does not offer the tool (subagent position, headless/non-interactive), do not attempt it. Plain text is fallback only.
{{/if}}
{{#if ASK_USER_RELAY_ENABLED}}
{{#if ASK_USER_TOOL_ENABLED}}
**Fallback (one-shot):** If the native tool is unavailable, denied, auto-dismissed or empty, degrade exactly once to plain text or the relay block — no retry, no polling/waiting, no invented answer, no fabricated tool call.
{{else}}
**User questions — plain-text fallback (rule `ask-user-default`):** No native ask-user tool is declared for this provider/session; ask in plain text or the relay block — one question per call, degrade exactly once, no retry, no polling/waiting, no invented answer, no fabricated tool call.
{{/if}}
{{/if}}
