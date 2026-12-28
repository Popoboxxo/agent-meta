"""Lightweight secrets detection for sync.py generated files.

Built-in patterns cover common cases (API keys, tokens, passwords).
Projects can extend detection via security.secret-patterns in project.yaml:

    security:
      secret-patterns:
        - name: "my-service-token"
          regex: "my_[a-zA-Z0-9]{32}"
"""
from __future__ import annotations

import re
from typing import NamedTuple, Optional

_SECRET_PATTERNS = [
    (r'sk-[a-zA-Z0-9]{48}', "OpenAI-style API key"),
    (r'ghp_[a-zA-Z0-9]{36}', "GitHub personal access token"),
    (r'ghs_[a-zA-Z0-9]{36}', "GitHub server-to-server token"),
    (r'AKIA[0-9A-Z]{16}', "AWS access key ID"),
    (r'anthropic-[a-zA-Z0-9\-_]{40,}', "Anthropic API key"),
    (r'(?i)api[_-]?key\s*[:=]\s*["\']?[a-zA-Z0-9_\-]{16,}', "Generic API key assignment"),
    (r'(?i)secret\s*[:=]\s*["\']?[a-zA-Z0-9_\-]{16,}', "Generic secret assignment"),
    (r'(?i)token\s*[:=]\s*["\']?[a-zA-Z0-9_\-]{16,}', "Generic token assignment"),
    (r'(?i)password\s*[:=]\s*["\']?[a-zA-Z0-9_\-!@#$%^&*()+]{8,}', "Generic password assignment"),
    # Bearer tokens: JWT format (eyJ...) used by Home Assistant, Keycloak, etc.
    (r'eyJ[a-zA-Z0-9_-]{10,}\.[a-zA-Z0-9_-]{10,}\.[a-zA-Z0-9_-]{10,}', "JWT / Bearer token"),
    # Literal `Bearer <token>` credential (Authorization headers). Placeholder
    # forms (`Bearer ${VAR}` / `Bearer {{VAR}}`) are filtered by _is_safe, so
    # only a hard-coded token trips this.
    (r'Bearer\s+[^\s"\']{12,}', "Literal Bearer token"),
    # Deliberately NOT detected (#586): broad base64 blobs and InfluxDB-style
    # long tokens (`[a-zA-Z0-9_\-]{80,}`) also match long hashes, minified code
    # and random blobs with a very high false-positive rate. Re-add only with a
    # narrower pattern (fixed length + mandatory padding + assignment context).
]

# Patterns that are clearly safe (variables, examples, placeholders)
_SAFE_PATTERNS = [
    r'\{\{[A-Z0-9_]+\}\}',       # {{PLACEHOLDER}}
    r'\$\{[A-Z0-9_]+\}',         # ${ENV_VAR}
    r'\{env:[A-Za-z0-9_]+\}',    # {env:VAR} (opencode) / ${env:VAR} (VS Code) provider syntax
    r'<[A-Z_]+>',                 # <PLACEHOLDER>
    r'your[_-]',                  # your_api_key
    r'example',
    r'placeholder',
    r'changeme',
    r'<your',
]

# Bearer credential reference: the whole matched value is "Bearer <ref>" where
# <ref> is a variable/placeholder reference (no literal secret), optionally
# followed by trailing punctuation that the Bearer regex may have consumed.
# Fullmatch (not re.search) so "$x" followed by a literal token is still reported.
_BEARER_SAFE_REF_RE = re.compile(
    r"Bearer\s+"
    r"(?:"
    r"\$[A-Z_][A-Z0-9_]*"                                                # $NAME (env-var style)
    r"|\$\{[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*(?:\(\))?\}"  # ${ident(.member)*()} / ${ident()}
    r"|<[A-Z_][A-Z0-9_]*>"                                               # <PLACEHOLDER>
    r"|\{\{[A-Z0-9_]+\}\}"                                               # {{PLACEHOLDER}}
    r")"
    r"""["'`),;\\]*"""  # optional trailing punctuation
)

def _is_safe_bearer_reference(value: str) -> bool:
    return _BEARER_SAFE_REF_RE.fullmatch(value) is not None


def _is_safe(value: str, label: str = "") -> bool:
    if label == "Literal Bearer token" and _is_safe_bearer_reference(value):
        return True
    for pat in _SAFE_PATTERNS:
        if re.search(pat, value, re.IGNORECASE):
            return True
    return False


def _load_project_patterns(config: dict) -> list[tuple[str, str]]:
    """Load custom secret patterns from project.yaml security.secret-patterns.

    Malformed input never crashes the scan: a non-mapping ``security`` block,
    a non-list pattern list, a non-mapping entry, a missing/non-string regex or
    a regex that does not compile is skipped (issue #1593).
    """
    security = config.get("security") if isinstance(config, dict) else None
    entries = security.get("secret-patterns") if isinstance(security, dict) else None
    patterns = []
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict):
            continue
        regex = entry.get("regex")
        if not isinstance(regex, str) or not regex:
            continue
        try:
            re.compile(regex)
        except re.error:
            continue
        patterns.append((regex, str(entry.get("name", "Custom pattern"))))
    return patterns


class SecretMatch(NamedTuple):
    """One unsafe pattern hit with its offsets in the scanned text.

    ``value`` is ``match.group(0)``; ``start``/``end`` are the offsets of that
    value inside the scanned ``content`` (``end`` exclusive). Consumers that
    need the surrounding line (e.g. the allowlist pragma check) derive it from
    the same ``content``, never from a re-scan.
    """

    label: str
    value: str
    start: int
    end: int


def _pattern_list(config: Optional[dict] = None) -> list[tuple[str, str]]:
    """Return ``(regex, label)`` pairs: built-ins first, project extras last."""
    all_patterns = list(_SECRET_PATTERNS)
    if config:
        all_patterns.extend(_load_project_patterns(config))
    return all_patterns


def _iter_pattern_matches(content: str, config: Optional[dict] = None):
    """Yield ``(label, matches)`` once per pattern, in configured order.

    The single implementation of the pattern iteration: ``find_secret_matches``
    flattens it, ``scan_for_secrets`` takes the first hit per pattern. Order is
    pattern-major, so the deduplicated label order stays byte-identical to the
    historical ``scan_for_secrets`` output.
    """
    for pattern, label in _pattern_list(config):
        matches = [
            SecretMatch(label, match.group(0), match.start(), match.end())
            for match in re.finditer(pattern, content)
            if not _is_safe(match.group(0), label)
        ]
        yield label, matches


def find_secret_matches(
    content: str, config: Optional[dict] = None,
) -> list[SecretMatch]:
    """Return *all* unsafe hits in ``content`` with their offsets.

    Filtering is identical to :func:`scan_for_secrets` (``_is_safe`` drops
    placeholders and documentation examples); unlike it, repeated hits of the
    same pattern are returned individually instead of being collapsed to one
    label.
    """
    findings: list[SecretMatch] = []
    for _label, matches in _iter_pattern_matches(content, config):
        findings.extend(matches)
    return findings


def scan_for_secrets(content: str, config: Optional[dict] = None) -> list[str]:
    """Return list of human-readable warnings for potential secrets found in content.

    Only flags high-confidence patterns to avoid false positives.
    Skips lines that look like placeholders or documentation examples.

    config: optional project config dict — extends detection with
            security.secret-patterns entries from project.yaml.
    """
    findings: list[str] = []
    for label, matches in _iter_pattern_matches(content, config):
        if matches:
            findings.append(label)  # one warning per pattern type is enough
    return findings
