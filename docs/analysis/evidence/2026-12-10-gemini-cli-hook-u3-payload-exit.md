# Gemini CLI hook U3 (payload/exit semantics) + cwd anchor - source pin

> Pin: Tag `v0.72.1` -> Commit `dd310c7b1f60504c2e0776a1775379747937b52d` (same pin as `docs/analysis/evidence/2026-12-08-gemini-cli-hook-source-pin.md`).
> Source research, 2026-12-10: the pinned source was read via the GitHub API (read-only, no live CLI).
> This closes U3 from that file and clarifies the project-dir anchor.

| ID | Status | Fundstelle (at pinned SHA) | Verbatim |
|---|---|---|---|
| U3-a | `pinned-source` | `packages/core/src/hooks/types.ts:141-148`; `packages/core/src/hooks/hookEventHandler.ts:379-382` | `export interface HookInput { session_id: string; transcript_path: string; cwd: string; hook_event_name: string; timestamp: string; }` / `session_id: this.context.config.getSessionId(), transcript_path: transcriptPath, cwd: this.context.config.getWorkingDir(), hook_event_name: eventName,` |
| U3-b | `pinned-source` | `packages/core/src/hooks/types.ts:498-503` | `export interface BeforeToolInput extends HookInput { tool_name: string; tool_input: Record<string, unknown>; mcp_context?: McpToolContext; original_request_name?: string; }` |
| U3-c | `pinned-source` | `packages/core/src/hooks/hookRunner.ts:401-414` | `// Send input to stdin` / `child.stdin.write(JSON.stringify(input)); child.stdin.end();` |
| U3-d | `pinned-source` | `packages/core/src/hooks/hookRunner.ts:539-560` | `if (exitCode === EXIT_CODE_SUCCESS) { ... decision: 'allow' } else if (exitCode === EXIT_CODE_NON_BLOCKING_ERROR) { // Non-blocking error (EXIT_CODE_NON_BLOCKING_ERROR = 1) ... decision: 'allow' } else { // All other non-zero exit codes (including 2) are blocking ... decision: 'deny' }` |
| U3-e | `pinned-source` | `packages/core/src/hooks/hookRunner.ts:455-473` | `const textToParse = stdout.trim() || stderr.trim();` / `let parsed = JSON.parse(textToParse);` / `output = parsed as HookOutput; outputFormat = 'json';` (JSON stdout wins over the exit-code mapping; the exit code only sets `success`) |
| U3-f | `pinned-source` | `packages/core/src/hooks/types.ts:152-159`; `:130-136` | `export interface HookOutput { continue?: boolean; stopReason?: string; suppressOutput?: boolean; systemMessage?: string; decision?: HookDecision; reason?: string; hookSpecificOutput?: Record<string, unknown>; }` / `export type HookDecision = 'ask' | 'block' | 'deny' | 'approve' | 'allow' | undefined;` |
| U4-cwd | `pinned-source` | `hookEventHandler.ts:381`; `hookRunner.ts:345-352`; `:355-358` | `cwd: this.context.config.getWorkingDir()` / `GEMINI_PROJECT_DIR: input.cwd, GEMINI_CWD: input.cwd, GEMINI_SESSION_ID: input.session_id, CLAUDE_PROJECT_DIR: input.cwd, // For compatibility` / `spawn(shellConfig.executable, [...shellConfig.argsPrefix, command])` (no `cwd` option - the child inherits the CLI process cwd) |
| U3-g | `docs-vs-code` | `docs/hooks/reference.md:8-17`; `:48-56`; `:64-73` | Docs: "`stdin` for Input (JSON), `stdout` for Output (JSON)" / "`0`: Success... `2`: System Block. The action is blocked; `stderr` is used as the rejection" / common stdin fields / `decision` "`allow` or `deny` (alias `block`)". The docs do NOT document exit code `1` (code treats it as non-blocking allow) nor that JSON stdout takes precedence over the exit code. |

## Consequences for #1430 PR C

- Payload is stable and JSON on stdin: base fields `session_id, transcript_path, cwd, hook_event_name, timestamp`; `BeforeTool` adds `tool_name, tool_input` (`mcp_context` only for MCP tools).
- Deny contract: exit `2` with the reason on `stderr`, or JSON on `stdout` with `decision: "deny"`/`"block"` + `reason`. Exit `1` is an allow-with-warning, never a deny.
- **Project anchor:** `$GEMINI_PROJECT_DIR` / `$CLAUDE_PROJECT_DIR` are set to `input.cwd`, which is the CLI **working directory** (`getWorkingDir()`), not a detected project root, and the hook child inherits that cwd. The generated hook command must not assume the repository root; resolve paths from the env var or from the cwd, never from a hardcoded relative `../..`.
- Trust identity is `${name}:${command}` (see U4 in the 2026-12-08 evidence): changing the command string re-triggers trust handling, so a command rewrite is a user-visible change.
