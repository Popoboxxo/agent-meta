#!/bin/bash
# Scenario assert for 112-ask-user-tool (issue #1113,
# SPEC-ask-user-tool-2026-12-11).
#
# Contract (see tests/scenarios/run.sh header): cwd = the scenario's temp
# project dir (the sync output); $1 and env REPO_ROOT both carry the
# agent-meta checkout path. Exit 0 = all assertions hold; non-zero = first
# violated assertion, printed to stdout/stderr.
#
# Four providers, two roles (orchestrator, developer):
#   (a) the NATIVE ask-user paragraph renders only for the three true
#       providers (Claude, Opencode, Gemini) and names their surface tool
#       (AskUserQuestion / question / ask_user);
#   (b) the RELAY/prose paragraph renders for ALL four providers -- the text
#       channel is independent of the native capability;
#   (c) KimiCode (ask_user_tool: false, tools: keep) loses the
#       AskUserQuestion token silently: no token in the frontmatter and no
#       "not supported" WARNING in the sync log;
#   (d) the capable providers keep their native surface: Claude the token,
#       Gemini CLI the mapped `ask_user`, Opencode the `question` permission;
#   (e) the shared ask-user default (#1767) reaches the developer role too:
#       capable providers render the native directive with their surface tool,
#       incapable providers render fallback-only (plain text, no native tool).
set -u

REPO_ROOT="${1:-${REPO_ROOT:-}}"
if [ -z "$REPO_ROOT" ]; then
    echo "ASSERT ERROR (112-ask-user-tool): REPO_ROOT missing (pass as \$1 or env var)" >&2
    exit 2
fi

fail() {
    echo "ASSERT FAIL (112-ask-user-tool): $*"
    exit 1
}

# Frontmatter-only view so tool-list checks cannot collide with prose.
frontmatter_of() {
    awk 'NR==1 && $0=="---" {fm=1; next} fm && $0=="---" {exit} fm {print}' "$1"
}

ORCH_CLAUDE=".claude/agents/orchestrator.md"
ORCH_OPENCODE=".opencode/agents/orchestrator.md"
ORCH_GEMINI=".gemini/agents/orchestrator.md"
ORCH_KIMI=".kimi-code/agents/orchestrator.md"
ORCHESTRATORS="$ORCH_CLAUDE $ORCH_OPENCODE $ORCH_GEMINI $ORCH_KIMI"

for f in $ORCHESTRATORS; do
    [ -f "$f" ] || fail "missing $f"
done
[ -f ".claude/agents/developer.md" ] || fail "missing .claude/agents/developer.md"
[ -f ".scenario-logs/sync.log" ] || fail "missing .scenario-logs/sync.log"

# --- (a) native paragraph: capability-gated ---------------------------------
for f in "$ORCH_CLAUDE" "$ORCH_OPENCODE" "$ORCH_GEMINI"; do
    grep -qF '**Frage-Tool:**' "$f" \
        || fail "$f missing the native ask-user paragraph (ask_user_tool: true)"
done
if grep -qF '**Frage-Tool:**' "$ORCH_KIMI"; then
    fail "$ORCH_KIMI must NOT render the native ask-user paragraph (ask_user_tool: false)"
fi

# The native paragraph names the surface tool from provider-tools.yaml.
grep -qF 'native Tool `AskUserQuestion`' "$ORCH_CLAUDE" \
    || fail "$ORCH_CLAUDE native paragraph does not name AskUserQuestion"
grep -qF 'native Tool `question`' "$ORCH_OPENCODE" \
    || fail "$ORCH_OPENCODE native paragraph does not name question"
grep -qF 'native Tool `ask_user`' "$ORCH_GEMINI" \
    || fail "$ORCH_GEMINI native paragraph does not name ask_user"

# --- (b) relay guide: always on, capability-independent ----------------------
for f in $ORCHESTRATORS; do
    grep -qF '**Frage-Guide (Relay/Prosa)' "$f" \
        || fail "$f missing the relay/prose guide (relay must stay enabled)"
    grep -qF '```ask-user' "$f" \
        || fail "$f missing the fenced ask-user relay block"
    grep -qF 'beendet den Turn' "$f" \
        || fail "$f relay block does not end the turn"
    grep -qF 'LAST RESORT' "$f" \
        || fail "$f prose fallback is not labelled LAST RESORT"
done
# The HANDOFF_STATE waiting/final protocol belongs to the #1176/#1723
# background-dispatch contract: it renders only where the provider uses the
# always-background protocol (Opencode here). Single-shot/default providers
# (Claude) may mention HANDOFF_STATE only in negation ("no ... HANDOFF_STATE").
grep -qF 'HANDOFF_STATE: waiting' "$ORCH_OPENCODE" \
    || fail "$ORCH_OPENCODE relay block lacks the waiting hand-back state"
for f in "$ORCH_CLAUDE" "$ORCH_GEMINI" "$ORCH_KIMI"; do
    if grep -qE '^HANDOFF_STATE: (waiting|final)$' "$f"; then
        fail "$f renders HANDOFF_STATE protocol without the always-background capability"
    fi
done

# --- (c) KimiCode: silent capability strip -----------------------------------
if frontmatter_of "$ORCH_KIMI" | grep -qF 'AskUserQuestion'; then
    fail "$ORCH_KIMI frontmatter still carries AskUserQuestion (keep mode + strip expected)"
fi
if grep -qE "tool 'AskUserQuestion' not supported" ".scenario-logs/sync.log"; then
    fail "sync.log warns about AskUserQuestion -- the capability strip must be silent"
fi

# --- (d) capable providers keep their native surface ------------------------
frontmatter_of "$ORCH_CLAUDE" | grep -qE '^[[:space:]]*-[[:space:]]*AskUserQuestion[[:space:]]*$' \
    || fail "$ORCH_CLAUDE frontmatter lost AskUserQuestion"
frontmatter_of "$ORCH_GEMINI" | grep -qE '^[[:space:]]*-[[:space:]]*ask_user[[:space:]]*$' \
    || fail "$ORCH_GEMINI frontmatter lacks the mapped ask_user tool"
# v1 maps AskUserQuestion to `question: allow`; the v2 closed-world
# `permissions[]` list carries only edit/shell/subagent (question uses the
# runtime default), so accept either the v1 map or a v2 permissions list.
if ! grep -qE '^[[:space:]]*question:[[:space:]]*allow' "$ORCH_OPENCODE"; then
    grep -qE '^permissions:' "$ORCH_OPENCODE" \
        || fail "$ORCH_OPENCODE lacks the AskUserQuestion question permission/list surface"
fi

# --- (e) shared ask-user default reaches the developer role (#1767) ---------
DEV_CLAUDE=".claude/agents/developer.md"
DEV_OPENCODE=".opencode/agents/developer.md"
DEV_GEMINI=".gemini/agents/developer.md"
DEV_KIMI=".kimi-code/agents/developer.md"
for f in "$DEV_CLAUDE" "$DEV_OPENCODE" "$DEV_GEMINI" "$DEV_KIMI"; do
    [ -f "$f" ] || fail "missing $f"
done

# Capable providers: native tool first, named from provider-tools.yaml.
grep -qF '**User questions — native tool first' "$DEV_CLAUDE" \
    || fail "$DEV_CLAUDE missing the shared native ask-user directive"
grep -qF 'native ask-user tool `AskUserQuestion`' "$DEV_CLAUDE" \
    || fail "$DEV_CLAUDE native directive does not name AskUserQuestion"
grep -qF 'native ask-user tool `question`' "$DEV_OPENCODE" \
    || fail "$DEV_OPENCODE native directive does not name question"
grep -qF 'native ask-user tool `ask_user`' "$DEV_GEMINI" \
    || fail "$DEV_GEMINI native directive does not name ask_user"
grep -qF 'Plain text is fallback only' "$DEV_CLAUDE" \
    || fail "$DEV_CLAUDE does not mark plain text as fallback only"

# Incapable provider: fallback-only directive, no native tool name.
grep -qF '**User questions — plain-text fallback' "$DEV_KIMI" \
    || fail "$DEV_KIMI missing the fallback-only ask-user directive"
if grep -qF '**User questions — native tool first' "$DEV_KIMI"; then
    fail "$DEV_KIMI must not render the native ask-user directive (ask_user_tool: false)"
fi
if grep -qF 'native ask-user tool `' "$DEV_KIMI"; then
    fail "$DEV_KIMI leaked a native ask-user tool name"
fi

echo "ASSERT OK (112-ask-user-tool): capability gates, relay everywhere, silent KimiCode strip, shared default"
