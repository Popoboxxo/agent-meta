#!/usr/bin/env python3
"""Reader for the ``# agent-meta:emit-start/end`` source fragments.

Issue #1594: ``hook_shell_scan.py``, ``hook_shell_resolver.py`` and
``hook_push_arg_parser.py`` are executed as standalone scripts whose stdout is
the marker-delimited fragment inside their own file. Each one used to carry its
own copy of that read-and-slice code and re-read the file on every call; this
flat module next to them owns the read and caches it per process.

Behaviour-neutral: the emitted bytes are unchanged (the emitter hash pins in
``tests/test_hook_mod_common.py`` prove it). The module is stdlib-only and, like
its callers, is deployed flat into every provider's ``hooks/lib/``.
"""
import functools
from pathlib import Path

EMIT_START = "# agent-meta:emit-start\n"
EMIT_END = "# agent-meta:emit-end\n"


@functools.lru_cache(maxsize=None)
def emitted_source(path: str) -> str:
    """Return the fragment of ``path`` between the two emit markers.

    ``path`` is the caller's ``__file__``; the result is cached, so repeated
    calls in one process read the file once.
    """
    source = Path(path).read_text(encoding="utf-8")
    start = source.index(EMIT_START) + len(EMIT_START)
    end = source.index(EMIT_END, start)
    return source[start:end]
