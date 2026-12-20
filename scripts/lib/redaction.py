"""Redaction for fleet views: allowlisted config views and secret masking in text.

Two independent jobs, both applied instance-side *before* anything leaves the
process (fleet spec IC-3, D7):

* :func:`redact_text` masks credentials in free text (log lines, audit detail,
  command strings). The first ten patterns are a port of
  ``hooks/1-generic/lib/hook_common.sh::hook_redact_secrets`` in the original
  order -- the specific ``Bearer`` patterns run before the generic
  ``key=value`` pattern so a partial first match cannot leak the token -- plus
  the fleet token prefix (``amf_``) and PEM private-key blocks; a fleet
  write-re-auth header pattern and a quoted-key pattern (``"token": "..."``,
  the JSON form the generic rule cannot reach) close the list. One deliberate
  divergence: the generic ``key=value`` pattern never re-consumes a scheme word
  or a marker it already produced, so ``Authorization: Bearer <token>`` stays
  ``Authorization: Bearer ***`` instead of degrading to
  ``Authorization: *** ***``, and a non-Bearer auth scheme is masked together
  with its credential.
* :func:`redact_config` projects ``project.yaml`` onto an allowlist: anything
  not listed stays out of the view entirely (key visible, value ``REDACTED``),
  and whatever remains visible still passes the secret-key backstop and
  :func:`redact_text`.

Neither function is an exhaustive secret scanner; they close the specific gap
of a config/log view shipping obvious credentials verbatim.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

REDACTED: str = "[REDACTED]"

#: Config paths that may appear in a ``get-config`` view (spec IC-3, 26 entries).
CONFIG_VIEW_ALLOWLIST: tuple[str, ...] = (
    "agent-meta-version", "project.name", "project.prefix", "project.short",
    "ai-providers", "platforms", "roles", "dod-preset", "rules-preset",
    "conventions-preset", "tier-preset", "speech-mode", "provider-isolation",
    "max-parallel-agents", "spec-plan-workflow", "quality-pipelines", "auto_commit",
    "debug-mode", "admin-ui.enabled", "admin-ui.port", "admin-ui.bind-host",
    "fleet.enabled", "fleet.url", "fleet.cert-fingerprint",
    "fleet.allow-remote-write", "fleet.heartbeat-interval",
)

#: Backstop for keys that look like credentials inside an allowlisted subtree.
SECRET_KEY_RE: re.Pattern[str] = re.compile(
    r"(?i)(token|secret|password|passwd|pwd|api[_-]?key|apikey|credential|auth"
    r"|private[_-]?key)"
)

#: Credential key names recognised in the quoted-key form. Includes camelCase
#: compounds (``sessionToken``, ``clientSecret`` — the prefix is matched
#: loosely on purpose), snake_case compounds (``private_key``) and the bare
#: nouns ``credential``/``authorization``. Over-matching is the safe direction
#: for a redactor (review findings F-2…F-4, #1593/#1594).
_QUOTED_KEY_NAMES: str = (
    r"token|api[_-]?key|apikey|secret|password|passwd|pwd|auth|authorization"
    r"|credential|private[_-]?key"
)

#: Ordered ``(pattern, replacement)`` pairs. Order is load-bearing: the specific
#: Bearer patterns precede the generic ``key=value`` one.
TEXT_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # URL-embedded basic-auth credentials: scheme://user:pass@host
    (re.compile(r"([a-zA-Z][a-zA-Z0-9+.\-]*://)([^/\s:@]+):([^/\s@]+)@"),
     r"\1***:***@"),
    # Authorization: Bearer <token>
    (re.compile(r"(?i)\bauthorization\s*:\s*bearer\s+\S+"),
     "Authorization: Bearer ***"),
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9\-_.=]{6,}"), "Bearer ***"),
    # key=value / key: value pairs for common credential key names. The value
    # may be neither the ``Bearer`` scheme word nor an already emitted marker:
    # the specific rule above already produced ``Authorization: Bearer ***``
    # and re-consuming ``Bearer`` as the value would mangle it to
    # ``Authorization: *** ***`` (IC-3: specific before generic, generic never
    # re-processes a finished marker). A non-Bearer auth scheme is consumed
    # together with its credential, because masking only the scheme word would
    # leave ``Authorization: Basic <b64>`` readable. A quoted value is consumed
    # as one literal, escapes included, so an embedded space or ``\"`` cannot
    # leave its tail readable (review findings F-2/F-3).
    (re.compile(r"(?i)\b(token|api[_-]?key|apikey|secret|password|passwd|pwd|auth"
                r"|authorization|credential|private[_-]?key)\b(\s*[:=]\s*)"
                r"(?!(?:bearer\b|\*\*\*))"
                r"(?:(?:basic|digest|negotiate|ntlm)\s+\S+"
                r"|([\"'])(?:\\[^\r\n]|(?!\3)[^\\\r\n])*\3"
                r"|\S+)"), r"\1\2***"),
    # --token <value> / --password <value> style (space-separated)
    (re.compile(r"(?i)(--?(?:token|password|passwd|secret|api-key|apikey)\s+)(\S+)"),
     r"\1***"),
    # Well-known token prefixes (GitHub, Slack, AWS)
    (re.compile(r"\b(ghp_|gho_|ghs_|ghu_|ghr_|github_pat_)[A-Za-z0-9_]+"), r"\1***"),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]+"), "***SLACK_TOKEN***"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "***AWS_KEY***"),
    # Fleet instance tokens
    (re.compile(r"\bamf_[A-Za-z0-9_\-]{20,}"), "amf_***"),
    # PEM private-key blocks (multi-line)
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?"
                r"-----END [A-Z ]*PRIVATE KEY-----"), "[REDACTED PRIVATE KEY]"),
    # Fleet write re-auth header (spec IC-14, AC-55): masks both the
    # ``Header: value`` and the ``key=value`` form, case-insensitively.
    # Appended last on purpose -- every historical pattern and its order above
    # stays unchanged, so existing redaction output is unaffected.
    (re.compile(r"(?i)x-fleet-write-token\s*[:=]\s*\S+"),
     "X-Fleet-Write-Token: [REDACTED]"),
    # Quoted-key form (JSON dumps, YAML flow style):
    # ``{"x-fleet-write-token": "value"}``. The generic ``key=value`` rule above
    # cannot match it because the key's closing quote sits between the key and
    # the separator, so the credential survived verbatim (#1593/#1594: secrets
    # must be masked fully, not only in the unquoted form). Appended last for
    # the same reason as the pattern above: no historical output changes.
    #
    # The value is one quoted literal: a backslash escapes the next character,
    # so an embedded ``\"`` no longer ends the match early and leaks the tail
    # (review finding F-3). The key may carry any camelCase/snake_case prefix
    # and knows ``credential``/``private_key`` (F-4).
    (re.compile(
        r"(?i)([\"'][A-Za-z0-9_.\-]*(?:" + _QUOTED_KEY_NAMES + r")"
        r"[\"']\s*[:=]\s*)([\"'])(?:\\[^\r\n]|(?!\2)[^\\\r\n])*\2"),
     r"\1\2***\2"),
    # Truncated value: the quoted literal never closes (log line cut at a
    # length cap, buffer flush). The pattern above requires its closing quote,
    # so it failed open and the whole fragment stayed readable (review finding
    # F-2). Value characters exclude both quote kinds, so this only fires when
    # no terminator exists on the line; it keeps the opening quote.
    (re.compile(
        r"(?im)([\"'][A-Za-z0-9_.\-]*(?:" + _QUOTED_KEY_NAMES + r")"
        r"[\"']\s*[:=]\s*)([\"'])(?:\\[^\r\n]|[^\\\"'\r\n])*$"),
     r"\1\2***"),
)


def redact_text(text: str) -> str:
    """Apply every pattern in ``TEXT_PATTERNS`` order and return the result."""
    for pattern, replacement in TEXT_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def _is_visible(path: str, allowlist: Sequence[str]) -> bool:
    """True if ``path`` equals, extends or is a parent of an allowlist entry."""
    for entry in allowlist:
        if path == entry or path.startswith(entry + ".") or entry.startswith(path + "."):
            return True
    return False


def _redact_leaf(value: Any) -> Any:
    return redact_text(value) if isinstance(value, str) else value


def _redact_node(node: Any, path: str, allowlist: Sequence[str]) -> Any:
    if isinstance(node, Mapping):
        out: dict[Any, Any] = {}
        for key, value in node.items():
            name = key if isinstance(key, str) else str(key)
            child = name if not path else path + "." + name
            # Rule 3 first: the secret-key backstop wins over any allowlist match.
            if SECRET_KEY_RE.search(name) or not _is_visible(child, allowlist):
                out[key] = REDACTED
            else:
                out[key] = _redact_node(value, child, allowlist)
        return out
    if isinstance(node, (list, tuple)):
        # Rule 4: list elements are treated like the path they sit under.
        return [_redact_node(item, path, allowlist)
                if isinstance(item, (Mapping, list, tuple)) else _redact_leaf(item)
                for item in node]
    return _redact_leaf(node)


def redact_config(
    data: Mapping[str, Any],
    allowlist: Sequence[str] = CONFIG_VIEW_ALLOWLIST,
) -> dict[str, Any]:
    """Return an allowlist-projected deep copy of ``data`` (never mutates it)."""
    if not isinstance(data, Mapping):
        return {}
    result = _redact_node(data, "", allowlist)
    return result if isinstance(result, dict) else {}


def contains_redaction_marker(value: Any) -> bool:
    """True if ``value`` (recursively) carries ``REDACTED`` or a ``***`` marker."""
    if isinstance(value, str):
        return REDACTED in value or "***" in value
    if isinstance(value, Mapping):
        return any(contains_redaction_marker(item) for item in value.values())
    if isinstance(value, (list, tuple, set, frozenset)):
        return any(contains_redaction_marker(item) for item in value)
    return False
