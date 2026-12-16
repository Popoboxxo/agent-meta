"""Save-time round-trip guard: refuse to silently drop YAML comments / reorder keys.

PyYAML has no round-trip support: any :func:`yaml.dump` re-serialisation of a
hand-authored file discards every ``#`` comment, and a caller that supplies a
freshly-built mapping can also reorder mapping keys. agent-meta is stdlib-only
(``ruamel.yaml`` is not allowed), so a full comment-preserving writer is out of
scope; instead this module provides a **diff guard** that inspects the existing
on-disk text and the text about to be written and reports the loss.

Both Admin-UI write paths for ``config/ai-providers.yaml`` (issue #847) call
:func:`assert_roundtrip_preserved` before the atomic write:

* ``ConfigManager.write`` (``PUT /api/config/ai-providers``)
* ``_handle_post_ai_providers_update`` (``POST /api/ai-providers/update``)

The default is to **abort** (raise :class:`YamlRoundTripLoss`, mapped to HTTP
400) so nothing is silently destroyed. A caller that deliberately wants a lossy
write can opt in with ``allow_lossy=True``; the loss is then logged as a warning
(``warn + abort`` by default, ``warn + proceed`` on explicit opt-in).

Design constraints:
* stdlib only (no external dependency);
* provider-agnostic — no provider-name branch here;
* generic over any YAML document, not coupled to ``ai-providers.yaml``.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

import yaml
from yaml.tokens import ScalarToken

logger = logging.getLogger("agent_meta.yaml_roundtrip")

#: Body/query flag understood by the Admin-UI write handlers to explicitly
#: accept a lossy (comment/order dropping) save. Kept as a dunder so it can
#: never collide with a real config key.
ALLOW_LOSSY_KEY = "__allow_lossy__"


class YamlRoundTripLoss(ValueError):
    """A write would drop YAML comments or reorder mapping keys.

    Subclasses :class:`ValueError` so the Admin-UI dispatcher maps it to HTTP
    400 (``do_PUT`` / ``do_POST``) without any extra handling.
    """


@dataclass(frozen=True)
class RoundTripReport:
    """Comparison of the on-disk YAML text with the would-be-written text."""

    comments_before: int
    comments_after: int
    order_changed: bool
    order_before: tuple[str, ...]
    order_after: tuple[str, ...]

    @property
    def lost_comments(self) -> int:
        """Number of comment lines present before but absent after."""
        return max(0, self.comments_before - self.comments_after)

    @property
    def lossy(self) -> bool:
        """True when the write would lose comments or reorder common keys."""
        return self.lost_comments > 0 or self.order_changed

    def describe(self, context: str = "") -> str:
        prefix = f"{context}: " if context else ""
        parts = [
            (
                f"{self.lost_comments} YAML comment line(s) would be dropped "
                f"({self.comments_before} -> {self.comments_after})"
            )
        ]
        if self.order_changed:
            parts.append(
                "mapping key order would change "
                f"({list(self.order_before)} -> {list(self.order_after)})"
            )
        return prefix + "; ".join(parts)


def _yaml_scalar_spans(text: str) -> Optional[list[tuple[int, int, int, int]]]:
    """Return the span of every YAML scalar in *text*, or ``None`` if unparsable.

    Each span is ``(start_line, start_col, end_line, end_col)``, 0-based and
    **end-exclusive**: a ``(line, col)`` pair belongs to the span when
    ``start <= pair < end`` (lexicographic pair comparison).

    PyYAML emits no comment token — the scanner skips comments while it builds
    the tokens — so the only way to tell a comment from a ``#`` inside a scalar
    is to mask the scalar ranges. Three details are load-bearing:

    * ``start_mark`` of a block scalar sits on the ``|``/``>`` indicator, so
      the mask starts on the line **after** the heading. A comment next to the
      heading (``dev: |  # why``) is a real comment and must keep counting.
    * ``end_mark`` of a block scalar sits one line behind the last content
      line at column 0. Such an end collapses onto the end of the previous
      line; otherwise the mask would swallow a following ``# real`` comment.
    * ``yaml.scan`` is a generator, so a ``ScannerError`` surfaces while
      iterating: the ``try`` has to wrap the whole loop. ``None`` means "not
      YAML" and lets the caller use the historical line scanner.
    """
    lines = text.splitlines()
    spans: list[tuple[int, int, int, int]] = []
    try:
        for token in yaml.scan(text, Loader=yaml.SafeLoader):
            if not isinstance(token, ScalarToken):
                continue
            start_line, start_col = token.start_mark.line, token.start_mark.column
            end_line, end_col = token.end_mark.line, token.end_mark.column
            if token.style in ("|", ">"):
                start_line, start_col = start_line + 1, 0
            if end_col == 0 and end_line > start_line and end_line - 1 < len(lines):
                end_line -= 1
                end_col = len(lines[end_line])
            spans.append((start_line, start_col, end_line, end_col))
    except yaml.YAMLError:  # fragments handed in by meta_optimizer may be invalid
        return None
    return spans


def _inside_span(spans: list[tuple[int, int, int, int]], line: int, col: int) -> bool:
    """True when ``(line, col)`` lies inside one of the end-exclusive *spans*."""
    position = (line, col)
    return any((start_line, start_col) <= position < (end_line, end_col)
               for start_line, start_col, end_line, end_col in spans)


def _count_comments_lines(
    text: str, spans: Optional[list[tuple[int, int, int, int]]] = None,
) -> int:
    """Line scanner: count comment lines, ignoring ``#`` inside *spans*.

    A ``#`` only starts a comment when it is at the start of a line or preceded
    by whitespace, so fragments like ``https://x#y`` do not count. Quoted
    strings are skipped so a literal ``"# not a comment"`` value does not count
    either. This per-line scan has no cross-line state; *spans* corrects it for
    multi-line scalars, whose continuation lines would otherwise look like
    comment lines.
    """
    count = 0
    for line_no, line in enumerate(text.splitlines()):
        in_single = in_double = False
        i = 0
        length = len(line)
        while i < length:
            ch = line[i]
            if ch == "'" and not in_double:
                # A doubled single quote is an escaped quote inside a scalar.
                if in_single and i + 1 < length and line[i + 1] == "'":
                    i += 2
                    continue
                in_single = not in_single
            elif ch == '"' and not in_single:
                if not (in_double and i > 0 and line[i - 1] == "\\"):
                    in_double = not in_double
            elif ch == "#" and not in_single and not in_double:
                if i == 0 or line[i - 1] in " \t":
                    if not (spans and _inside_span(spans, line_no, i)):
                        count += 1
                        break
            i += 1
    return count


def _count_comments(text: str) -> int:
    """Count lines carrying a real YAML comment.

    A ``#`` counts only outside every scalar span: quoted and block-scalar
    content is data, not a comment (a block-scalar *heading* comment still
    counts). When the text is not valid YAML — ``meta_optimizer`` counts the
    removed-line fragment, which may be a partial document — the historical
    context-free line scanner runs unchanged, so the counter never raises and
    both sides of the optimizer invariant use the same path.
    """
    spans = _yaml_scalar_spans(text)
    if spans is None:
        return _count_comments_lines(text)
    return _count_comments_lines(text, spans)


def _flatten_keys(node, prefix: str = "") -> list[str]:
    """Return every mapping key path of *node* in document order.

    List items are traversed but do not contribute an index path: sequence
    order is a legitimate, semantic edit (``yaml.dump`` does not reorder
    sequences), so only **mapping** key order is tracked here.
    """
    out: list[str] = []
    if isinstance(node, dict):
        for key, value in node.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            out.append(path)
            out.extend(_flatten_keys(value, path))
    elif isinstance(node, list):
        for value in node:
            out.extend(_flatten_keys(value, prefix))
    return out


def _first_seen_order(keys: list[str]) -> list[str]:
    """Deduplicate *keys* keeping only the first occurrence, order-preserving."""
    seen: set[str] = set()
    out: list[str] = []
    for key in keys:
        if key not in seen:
            seen.add(key)
            out.append(key)
    return out


def _ordered_common_keys(before: list[str], after: list[str]) -> tuple[list[str], list[str]]:
    """Filter both key sequences down to the keys they share, preserving order.

    Only *relative* order of keys that exist on both sides is compared: a key
    legitimately added or removed is a semantic edit, not a serialisation
    artefact, and must not trip the order check. First-occurrence dedup keeps a
    key that appears under several list items from producing spurious diffs.
    """
    common = set(before) & set(after)
    return (
        _first_seen_order([key for key in before if key in common]),
        _first_seen_order([key for key in after if key in common]),
    )


#: Sentinel for "this side of the comparison is not valid YAML" -- distinct
#: from a valid document that parses to ``None`` (empty text, ``null``).
_PARSE_ERROR = object()


def _load_document(text: str):
    """Parsed YAML document, or :data:`_PARSE_ERROR` when *text* is not YAML."""
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError:
        return _PARSE_ERROR


def analyze_roundtrip(original_text: str, new_text: str) -> RoundTripReport:
    """Compare *original_text* (on disk) with *new_text* (about to be written)."""
    comments_before = _count_comments(original_text)
    comments_after = _count_comments(new_text)
    before_doc = _load_document(original_text)
    after_doc = _load_document(new_text)
    if before_doc is _PARSE_ERROR or after_doc is _PARSE_ERROR:
        # One unparseable side must not switch the order check off for BOTH
        # sides: the parsable side keeps its key order, and an unparseable
        # *replacement* can never be proven to preserve order (the original
        # may legitimately be a fragment).
        order_before = (
            tuple(_first_seen_order(_flatten_keys(before_doc)))
            if before_doc is not _PARSE_ERROR else ())
        order_after = (
            tuple(_first_seen_order(_flatten_keys(after_doc)))
            if after_doc is not _PARSE_ERROR else ())
        order_changed = after_doc is _PARSE_ERROR and bool(order_before)
    else:
        order_before, order_after = _ordered_common_keys(
            _flatten_keys(before_doc), _flatten_keys(after_doc))
        order_changed = order_before != order_after
    return RoundTripReport(
        comments_before=comments_before,
        comments_after=comments_after,
        order_changed=order_changed,
        order_before=tuple(order_before),
        order_after=tuple(order_after),
    )


def assert_roundtrip_preserved(
    original_text: str,
    new_text: str,
    *,
    context: str = "",
    allow_lossy: bool = False,
) -> RoundTripReport:
    """Abort unless the write preserves comments and key order.

    Args:
        original_text: The current file contents.
        new_text: The serialised contents about to replace it.
        context: Optional path/label used in the error/warning text.
        allow_lossy: When ``True``, log a warning and return instead of raising.
            This is the explicit escape hatch (``__allow_lossy__``) for callers
            that knowingly accept the loss.

    Returns:
        The :class:`RoundTripReport` (so callers can inspect/log the outcome).

    Raises:
        YamlRoundTripLoss: If the write would lose comments/order and
            *allow_lossy* is ``False``.
    """
    report = analyze_roundtrip(original_text, new_text)
    if not report.lossy:
        return report
    message = report.describe(context)
    if allow_lossy:
        logger.warning(
            "%s — proceeding because allow_lossy was explicitly requested "
            "(set %s to false to abort).", message, ALLOW_LOSSY_KEY)
        return report
    raise YamlRoundTripLoss(
        f"refusing lossy YAML save ({message}). Resend with "
        f"\"{ALLOW_LOSSY_KEY}\": true to accept comment/order loss, or edit the "
        f"file directly to keep comments."
    )
