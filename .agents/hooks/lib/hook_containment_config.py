#!/usr/bin/env python3
"""Effective repo-containment config reader for the deployed shell hook.

Issue #1238b1: importable, fail-closed replacement for the inline Python
reader.  PyYAML remains the documented optional runtime exception; without it
the guard stays enabled and never honours an opt-out. Issue #1275b adds the
structured effective protected-path list used by the deployed shell hook.
Issue #1637 adds the ``repo_containment.allow-protected-write`` opt-in that
gates the ``AM_ALLOW_PROTECTED_WRITE=1`` protected-path override.
"""
import json
import os
import posixpath
import re
import shlex
import sys


# Mirrors scripts/lib/repo_containment.py::tmp_sink_path_error (lexical rules).
_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:")
_RESERVED = frozenset(
    ["CON", "PRN", "AUX", "NUL"]
    + ["COM%d" % i for i in range(1, 10)]
    + ["LPT%d" % i for i in range(1, 10)]
)
_FORBIDDEN_CHARS = frozenset('<>"|?*')
_DEFAULT_PROTECTED_PATHS = ("external/", ".agent-meta/")
_GITMODULES_PATH_RE = re.compile(r"^\s*path\s*=\s*(.*?)\s*$", re.IGNORECASE)
# Lower-cased protected segment prefixes (framework dirs + provider_root_dirs).
_PROTECTED = (
    (".git",), (".claude",), (".meta-config",), (".agents",), (".codex",),
    (".continue",), (".gemini",), (".github", "copilot"), (".kimi-code",),
    (".mammouth",), (".opencode",), (".zcode",),
)


def canonical_path(path):
    """Backslash -> slash BEFORE normpath, always POSIX-style."""
    return posixpath.normpath(path.replace("\\", "/"))


def normalize_protected_path(path):
    """Mirror scripts/lib/repo_containment.py::normalize_protected_path."""
    if not isinstance(path, str) or not path:
        return None
    if any(ord(ch) < 32 for ch in path):
        return None
    canonical = path.replace("\\", "/")
    if canonical.startswith("/") or _WINDOWS_DRIVE_RE.match(canonical):
        return None
    if ".." in canonical.split("/"):
        return None
    normalized = posixpath.normpath(canonical)
    if normalized in ("", ".", "..") or normalized.startswith("../"):
        return None
    return normalized


def _default_protected_paths():
    """Framework defaults, normalized (the raw tuple carries a trailing '/')."""
    return [p for p in (normalize_protected_path(v) for v in _DEFAULT_PROTECTED_PATHS) if p]


def _dedupe_protected_paths(paths):
    seen = set()
    result = []
    for path in paths:
        key = path.casefold()
        if key not in seen:
            seen.add(key)
            result.append(path)
    return result


def _gitmodules_paths(root):
    try:
        with open(os.path.join(root, ".gitmodules"), encoding="utf-8") as handle:
            lines = handle.readlines()
    except (OSError, UnicodeError):
        return []
    paths = []
    for line in lines:
        match = _GITMODULES_PATH_RE.match(line)
        if match is None:
            continue
        lexer = shlex.shlex(match.group(1), posix=True)
        lexer.whitespace = "\t\r\n"
        lexer.whitespace_split = True
        lexer.commenters = "#;"
        try:
            values = list(lexer)
        except ValueError:
            continue
        if len(values) != 1:
            continue
        normalized = normalize_protected_path(values[0])
        if normalized is not None:
            paths.append(normalized)
    return _dedupe_protected_paths(paths)


_UNSET = object()


def effective_protected_paths(config_file, config):
    """Resolve the same protected-path merge contract as the syncer.

    A present list replaces the defaults; existing ``.gitmodules`` paths are
    appended. Invalid configuration fails safe to defaults + ``.gitmodules``
    and is reported on stderr rather than silently widening the allow-list.
    """
    root = os.path.dirname(os.path.dirname(os.path.abspath(config_file)))
    raw = config.get("repo_containment") if isinstance(config, dict) else None
    rc = raw if isinstance(raw, dict) else {}
    configured = rc.get("protected_paths", _UNSET)
    if configured is _UNSET:
        base = _default_protected_paths()
    elif not isinstance(configured, list):
        print(
            "REPO_CONTAINMENT: warning: repo_containment.protected_paths must be "
            "a list of strings; using defaults (fail-closed).",
            file=sys.stderr,
        )
        base = _default_protected_paths()
    else:
        normalized = [normalize_protected_path(value) for value in configured]
        if any(value is None for value in normalized):
            print(
                "REPO_CONTAINMENT: warning: repo_containment.protected_paths "
                "contains an invalid path; using defaults (fail-closed).",
                file=sys.stderr,
            )
            base = _default_protected_paths()
        else:
            base = normalized
    # base is already normalized (defaults by the helper, a configured list
    # in the branch above) -- no second pass (issue #1593).
    paths = list(base)
    paths.extend(_gitmodules_paths(root))
    return _dedupe_protected_paths(paths)


def path_error(path):
    """Return an error string for an unsafe sink path, else None."""
    if not isinstance(path, str) or not path.strip():
        return "empty or not a string"
    if _WINDOWS_DRIVE_RE.match(path):
        return "drive-letter path"
    if path[:1] in ("/", "\\"):
        return "absolute or UNC path"
    if any(ord(ch) < 32 for ch in path):
        return "control character"
    if path in (".", ".."):
        return "root or parent"
    segments = path.replace("\\", "/").split("/")
    if any(segment == ".." for segment in segments):
        return "'..' segment"
    for segment in segments:
        if segment in ("", "."):
            continue
        if ":" in segment:
            return "':' in segment"
        if any(ch in _FORBIDDEN_CHARS for ch in segment):
            return "forbidden character"
        if segment[-1] in (".", " "):
            return "trailing dot or space"
        if segment.split(".", 1)[0].rstrip(" ").upper() in _RESERVED:
            return "reserved Windows name"
    normalized = canonical_path(path)
    if normalized in ("", ".", "..") or normalized.startswith("../"):
        return "escapes the root"
    lowered = tuple(seg.lower() for seg in normalized.split("/"))
    for prefix in _PROTECTED:
        if lowered[: len(prefix)] == prefix:
            return "protected directory"
    return None


# The label below is the real source variable (the caller passes the resolved
# repo_containment.tmp-sink.path); the tuple label and every fallback warning
# read from this one placeholder so they cannot drift apart (issue #1594).
_TMP_SINK_SOURCE = "repo_containment.tmp-sink.path"


def resolved_scratch_path(tmp_sink_path, config_file):
    """Resolve the single scratch source without widening the jail.

    Precedence: ARTIFACT_SCRATCH_DIR env -> classes[scratch].path in the
    resolved matrix data file -> repo_containment.tmp-sink.path -> '.tmp'.
    Every candidate is checked with the SAME unchanged path_error() above; an
    unsafe value is ignored with a warning and the next source is tried. A
    missing or broken data file falls back to the legacy key (fail closed) --
    it never opens the prison. tmp_sink_path is the already
    validated/canonical repo_containment.tmp-sink.path from the caller.
    """
    sources = []
    env_path = os.environ.get("ARTIFACT_SCRATCH_DIR")
    if env_path:
        sources.append(("environment ARTIFACT_SCRATCH_DIR", env_path))

    data_file = os.path.join(
        os.path.dirname(config_file), "artifact-locations.resolved.json"
    )
    if os.path.isfile(data_file):
        try:
            with open(data_file, encoding="utf-8") as handle:
                data = json.load(handle)
            # T15 emits classes as a name-keyed mapping; the path-guard
            # contract also documents a name-tagged list. Accept both.
            classes = data.get("classes") if isinstance(data, dict) else None
            scratch = classes.get("scratch") if isinstance(classes, dict) else None
            if scratch is None and isinstance(classes, list):
                scratch = next(
                    (c for c in classes
                     if isinstance(c, dict) and c.get("name") == "scratch"),
                    None,
                )
            data_path = scratch.get("path") if isinstance(scratch, dict) else None
            if isinstance(data_path, str) and data_path.strip():
                sources.append(("artifact-locations.classes.scratch.path", data_path))
            else:
                print(
                    "REPO_CONTAINMENT: warning: " + data_file
                    + " has no artifact-locations.classes.scratch.path; falling back"
                    + " to " + _TMP_SINK_SOURCE + " (fail-closed).",
                    file=sys.stderr,
                )
        except (OSError, ValueError) as exc:
            # open/json errors only; an unexpected error propagates to the
            # caller, which keeps containment enabled (fail-closed).
            print(
                "REPO_CONTAINMENT: warning: could not read " + data_file
                + " (" + type(exc).__name__ + "); falling back to"
                + " " + _TMP_SINK_SOURCE + " (fail-closed).",
                file=sys.stderr,
            )
    else:
        print(
            "REPO_CONTAINMENT: warning: " + data_file
            + " not found; falling back to " + _TMP_SINK_SOURCE
            + " for the scratch sink (fail-closed).",
            file=sys.stderr,
        )

    sources.append((_TMP_SINK_SOURCE, tmp_sink_path))
    for label, candidate in sources:
        if path_error(candidate) is None:
            return canonical_path(candidate)
        print(
            "REPO_CONTAINMENT: warning: unsafe scratch path from " + label
            + " (" + repr(candidate) + "); ignored (fail-closed).",
            file=sys.stderr,
        )
    return ".tmp"


def _within(base, target):
    try:
        base = os.path.normcase(base)
        return os.path.commonpath([base, os.path.normcase(target)]) == base
    except ValueError:
        return False


def _warn(message):
    print("REPO_CONTAINMENT: warning: " + message, file=sys.stderr)


def _home_real(environ=None):
    environ = os.environ if environ is None else environ
    home = environ.get("HOME") or ""
    return os.path.realpath(home) if os.path.isabs(home) else ""


def _system_temp_roots(environ=None):
    """Mirror hook_containment_path.system_temp_roots (issue #1415)."""
    environ = os.environ if environ is None else environ
    home = _home_real(environ)
    roots = set()
    for candidate in ("/tmp", "/var/tmp", environ.get("TMPDIR") or ""):
        if not candidate or not os.path.isabs(candidate):
            continue
        real = os.path.realpath(candidate)
        if real == os.path.realpath(os.sep):
            continue
        if home and _within(real, home):
            continue
        roots.add(real)
    return roots


def _expand_user(raw, environ):
    """Expand ``~`` against *environ* (tests pass synthetic HOME/TMPDIR)."""
    if raw == "~" or raw.startswith("~/"):
        home = environ.get("HOME") or ""
        if os.path.isabs(home):
            return home + raw[1:]
    return os.path.expanduser(raw)


def harness_scratchpad_allowed(rc):
    """repo_containment.allow-harness-scratchpad (issue #1415, default True).

    A present-but-non-boolean value resolves to False: this switch WIDENS the
    jail, so the safe side is "no scratchpad root" (the sync-time validator
    rejects such a value hard).
    """
    value = rc.get("allow-harness-scratchpad", True)
    if not isinstance(value, bool):
        _warn(
            "repo_containment.allow-harness-scratchpad must be true/false; "
            "harness scratchpad root disabled (fail-closed)."
        )
        return False
    return value


def protected_write_override_allowed(rc):
    """repo_containment.allow-protected-write (issue #1637, default False).

    This switch WIDENS the jail by re-enabling the AM_ALLOW_PROTECTED_WRITE=1
    protected-path override, so the safe side is False: a present-but-non-
    boolean value (or a missing/unreadable config) never enables the
    override. The sync-time validator rejects such a value hard; the hook
    only ever sees the safe-side resolution.
    """
    value = rc.get("allow-protected-write", False)
    if not isinstance(value, bool):
        _warn(
            "repo_containment.allow-protected-write must be true/false; "
            "the protected-path write override stays disabled (fail-closed)."
        )
        return False
    return value


def extra_root_entries(config_file, rc, environ=None):
    """Read additionalDirectories from repo_containment.extra-roots-sources.

    Issue #1415 security contract (amended 2026-12-18, audit #1593): only
    settings files the agent cannot reach with a contained write are sources.
    A relative or repo-local source (e.g. .claude/settings.local.json), a
    source resolving inside system temp (scratchpad/additionalDirectories
    range) or a source inside a candidate extra write root (self-extension) is
    ignored with a stderr warning; it never contributes a root and never
    blocks other writes. A missing source contributes nothing silently
    (managed settings are usually absent); an unreadable one warns.
    *environ* defaults to ``os.environ`` so tests can pass synthetic HOME/TMPDIR.
    Returns ``[{"source": <realpath>, "root": <absolute entry>}]``; the path
    module applies the system-temp range check.
    """
    environ = os.environ if environ is None else environ
    root_real = os.path.realpath(
        os.path.dirname(os.path.dirname(os.path.abspath(config_file)))
    )
    temp_roots = _system_temp_roots(environ)
    sources = rc.get("extra-roots-sources", [])
    if not isinstance(sources, list):
        _warn("repo_containment.extra-roots-sources must be a list; ignored.")
        return []
    entries = []
    candidate_roots = []
    for raw in sources:
        if not isinstance(raw, str) or not raw.strip():
            _warn("repo_containment.extra-roots-sources has an empty/non-string entry; ignored.")
            continue
        expanded = _expand_user(raw, environ)
        if not os.path.isabs(expanded):
            _warn(
                "repo_containment.extra-roots-sources entry %r is relative "
                "(repo-local); ignored -- repo-local settings are never a source." % raw
            )
            continue
        source = os.path.realpath(expanded)
        if _within(root_real, source):
            _warn(
                "repo_containment.extra-roots-sources entry %r is inside the "
                "project root; ignored -- repo-local settings are never a source." % raw
            )
            continue
        if not os.path.exists(source):
            continue
        try:
            with open(source, encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, UnicodeError, ValueError) as exc:
            _warn("could not read extra-roots source %r (%s); ignored." % (raw, type(exc).__name__))
            continue
        permissions = data.get("permissions") if isinstance(data, dict) else None
        dirs = (
            permissions.get("additionalDirectories")
            if isinstance(permissions, dict) else None
        )
        if dirs is None:
            continue
        if not isinstance(dirs, list):
            _warn("permissions.additionalDirectories in %r is not a list; ignored." % raw)
            continue
        for entry in dirs:
            if not isinstance(entry, str) or not entry:
                continue
            expanded_entry = _expand_user(entry, environ)
            if not os.path.isabs(expanded_entry):
                _warn(
                    "relative additionalDirectories entry %r in %r ignored." % (entry, raw)
                )
                continue
            candidate_roots.append(os.path.realpath(expanded_entry))
            entries.append({"source": source, "root": expanded_entry})

    # Self-extension guard (same rule as hook_containment_path.accepted_extra_roots):
    # a source inside ANY candidate extra root must not contribute roots.
    filtered = []
    warned_self = set()
    for item in entries:
        if any(_within(c, item["source"]) for c in candidate_roots):
            if item["source"] not in warned_self:
                warned_self.add(item["source"])
                _warn(
                    "additionalDirectories from %r ignored (the source lies "
                    "inside an extra write root)." % item["source"]
                )
            continue
        filtered.append(item)

    # Sources inside system temp are agent-writable via the scratchpad or an
    # accepted additionalDirectories root; ignore them even when
    # allow-harness-scratchpad is false (conservative, matches sync validator).
    kept = []
    warned_temp = set()
    for item in filtered:
        if any(_within(t, item["source"]) for t in temp_roots):
            if item["source"] not in warned_temp:
                warned_temp.add(item["source"])
                _warn(
                    "additionalDirectories from %r ignored (the source lies "
                    "inside system temp, which is agent-writable through "
                    "containment)." % item["source"]
                )
            continue
        kept.append(item)
    return kept


def emit_extra_roots(scratchpad_allowed, entries):
    print("HARNESS_SCRATCHPAD=%d" % (1 if scratchpad_allowed else 0))
    print("EXTRA_ROOTS_JSON=%s" % json.dumps(
        entries, ensure_ascii=True, separators=(",", ":")
    ))


def emit(
    enabled,
    sink_enabled,
    sink_path,
    rejected=False,
    protected_paths=None,
    allow_protected_write=None,
):
    # SINK_REJECTED is observed only by tests/test_tmp_sink_path_parity.py
    # (AC-97); the shell consumer deliberately ignores it (silent fallback).
    print("ENABLED=%d" % (1 if enabled else 0))
    print("SINK_ENABLED=%d" % (1 if sink_enabled else 0))
    print("SINK_PATH=%s" % sink_path)
    print("SINK_REJECTED=%d" % (1 if rejected else 0))
    if protected_paths is not None:
        print("PROTECTED_PATHS_JSON=%s" % json.dumps(
            protected_paths, ensure_ascii=True, separators=(",", ":")
        ))
    # Issue #1637: emitted only with the protected-path request so the
    # two-argument reader contract stays byte-identical.
    if allow_protected_write is not None:
        print("ALLOW_PROTECTED_WRITE=%d" % (1 if allow_protected_write else 0))


def main(argv: list[str], stdin: str) -> int:
    """Print containment values and optionally structured protected paths.

    The two-argument form preserves the existing reader contract. The shell
    passes ``--include-protected-paths`` to receive one JSON-encoded line that
    can be forwarded as a single quoted argv value without eval or splitting,
    plus the resolved ``ALLOW_PROTECTED_WRITE`` opt-in (issue #1637).
    """
    del stdin
    if len(argv) < 2:
        return 1
    flags = argv[2:]
    known_flags = ("--include-protected-paths", "--include-extra-roots")
    if len(flags) != len(set(flags)) or any(flag not in known_flags for flag in flags):
        return 1
    config_file, provider = argv[:2]
    include_protected = "--include-protected-paths" in flags
    # Issue #1415: HARNESS_SCRATCHPAD / EXTRA_ROOTS_JSON are emitted only on
    # request so the two-argument reader contract stays byte-identical.
    include_extra = "--include-extra-roots" in flags

    try:
        import yaml

        with open(config_file, encoding="utf-8") as handle:
            config = yaml.safe_load(handle) or {}
        if not isinstance(config, dict):
            raise ValueError("config root must be a mapping")

        raw = config.get("repo_containment")  # runtime-reader:repo_containment
        if raw is not None and not isinstance(raw, dict):
            print(
                "REPO_CONTAINMENT: warning: repo_containment must be a mapping; "
                "using framework defaults (fail-closed).",
                file=sys.stderr,
            )
        rc = raw if isinstance(raw, dict) else {}
        protected = (
            effective_protected_paths(config_file, config) if include_protected else None
        )
        # Issue #1637: the protected-path override needs this explicit opt-in.
        override_allowed = (
            protected_write_override_allowed(rc) if include_protected else None
        )

        # Master switch: provider-override > project value > default True.
        # A present-but-non-boolean value resolves safe-side to True (F4).
        enabled = True
        handled = False
        overrides = rc.get("provider-overrides")
        if isinstance(overrides, dict) and isinstance(provider, str) and provider:
            entry = overrides.get(provider)
            if isinstance(entry, dict) and "enabled" in entry:
                value = entry["enabled"]
                enabled = value if isinstance(value, bool) else True
                handled = True
        if not handled and "enabled" in rc:
            value = rc["enabled"]
            enabled = value if isinstance(value, bool) else True

        # tmp-sink settings (independent of the master switch; framework defaults).
        sink_raw = rc.get("tmp-sink")
        sink = sink_raw if isinstance(sink_raw, dict) else {}
        sink_enabled = sink.get("enabled", True)
        if not isinstance(sink_enabled, bool):
            print(
                "REPO_CONTAINMENT: warning: repo_containment.tmp-sink.enabled "
                "must be true/false; using true (fail-closed).",
                file=sys.stderr,
            )
            sink_enabled = True

        path = sink.get("path", ".tmp")
        # Same decision and canonical form as Python; invalid => safe fallback.
        rejected = path_error(path) is not None
        path = ".tmp" if rejected else canonical_path(path)

        emit(enabled, sink_enabled, path, rejected, protected, override_allowed)
        # T24 (D1): SCRATCH_PATH is the effective path after precedence; SINK_PATH
        # above is the canonical tmp-sink.path (invalid values already fell back
        # to .tmp) so the parity suite keeps its pin.
        print("SCRATCH_PATH=%s" % resolved_scratch_path(path, config_file))
        if include_extra:
            emit_extra_roots(
                harness_scratchpad_allowed(rc), extra_root_entries(config_file, rc)
            )
    except Exception as exc:
        # F4 safe-side: missing/unreadable/unparseable config never opens silently.
        # SR-B-20: honouring an opt-out here would need the shared stdlib YAML
        # subset reader; a misparse must never open the jail. The ignored opt-out
        # stays visible on stderr instead of being silently discarded.
        print(
            "REPO_CONTAINMENT: warning: could not read " + config_file
            + " with PyYAML (" + type(exc).__name__ + "); containment stays ENABLED."
            + " A configured repo_containment.enabled: false is NOT honoured in"
            + " this state (fail-closed). Install PyYAML for the hook interpreter"
            + " or run the project sync.",
            file=sys.stderr,
        )
        protected = (
            effective_protected_paths(config_file, None) if include_protected else None
        )
        emit(
            True,
            True,
            ".tmp",
            protected_paths=protected,
            # Issue #1637: an unreadable config never enables the override.
            allow_protected_write=False if include_protected else None,
        )
        # Fail-closed: an unreadable config must not let the env/matrix widen the jail.
        print("SCRATCH_PATH=.tmp")
        if include_extra:
            # Issue #1415: an unreadable config never widens the jail either.
            emit_extra_roots(False, [])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], ""))
