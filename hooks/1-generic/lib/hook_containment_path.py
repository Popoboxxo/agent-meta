#!/usr/bin/env python3
"""Path-containment verdict for the deployed repo-containment shell hook.

Issue #1238b1: importable replacement for the inline Python verdict.  Issue
#1275a adds protected submodule paths; #1275b routes the configured effective
list from the config module as JSON.  Issue #1415 adds harness extra roots
(payload ``scratchpad_dir`` and ``additionalDirectories`` from configured
non-repo-local settings files), accepted only strictly below a system temp
root.  Issue #1637 gates the ``AM_ALLOW_PROTECTED_WRITE=1`` protected-path
override on the explicit ``repo_containment.allow-protected-write`` opt-in
(forwarded as the optional ninth argv) and reports every bypass on stdout as
one ``AM_CONTAINMENT_BYPASS`` **JSON object on a single physical line**
(``override``, ``tool``, ``agent``, ``session``, ``verdict``, ``target``,
``protected`` and, for Bash, ``command``) so the shell can append it verbatim
without an embedded newline in a write target forging a second record.  The
identity fields arrive through ``AM_CONTAINMENT_AUDIT_*`` environment
variables (argv stays at five to nine positional arguments) and fall back to
``unknown``.  Any error produces no ALLOW verdict, so the shell caller blocks
(fail closed).  This is a convention boundary, not a security boundary.
"""
import json
import os
import posixpath
import re
import shlex
import sys


_DEFAULT_PROTECTED_PATHS = ("external", ".agent-meta")
_GITMODULES_PATH_RE = re.compile(r"^\s*path\s*=\s*(.*?)\s*$", re.IGNORECASE)
_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:")


def normalize_protected_path(path):
    """Mirror the syncer/config-module canonicalization and safety rules."""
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


def within(base, target):
    """Return whether *target* is *base* or one of its descendants."""
    try:
        normalized_base = os.path.normcase(base)
        return os.path.commonpath(
            [normalized_base, os.path.normcase(target)]
        ) == normalized_base
    except ValueError:
        return False


def gitmodules_paths(root):
    """Read every ``path =`` value from an existing root ``.gitmodules``.

    Git-config quoting and comments are decoded with the stdlib lexer.  Missing,
    unreadable or malformed values contribute no extra paths; the defaults
    remain active.  Unsafe paths are filtered by :func:`protected_roots`.
    """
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
        if len(values) == 1 and values[0].strip():
            paths.append(values[0].strip())
    return paths


def protected_roots(root, configured=None):
    """Resolve protected directory roots from config plus ``.gitmodules``.

    ``configured=None`` preserves the legacy defaults-plus-gitmodules call
    contract. A supplied list has already replaced the defaults in the config
    module; gitmodules paths are appended again here as defense in depth.
    Malformed supplied data raises so the CLI emits no ALLOW verdict.
    """
    root_real = os.path.realpath(root)
    if configured is None:
        configured = list(_DEFAULT_PROTECTED_PATHS)
    if not isinstance(configured, list):
        raise ValueError("protected paths must be a list")

    roots = []
    seen = set()
    configured_paths = []
    for raw in configured:
        normalized = normalize_protected_path(raw)
        if normalized is None:
            raise ValueError("invalid protected path")
        configured_paths.append(normalized)
    for raw in (*configured_paths, *gitmodules_paths(root_real)):
        normalized = normalize_protected_path(raw)
        if normalized is None:
            continue
        candidate = os.path.realpath(os.path.join(root_real, normalized))
        if candidate == root_real or not within(root_real, candidate):
            continue
        key = os.path.normcase(candidate)
        if key not in seen:
            seen.add(key)
            roots.append(candidate)
    return roots


def system_temp_roots(environ=None):
    """Return the realpath set of system temp roots (issue #1415, IC-1415).

    System temp = {/tmp, /var/tmp, $TMPDIR}. A ``$TMPDIR`` that is relative,
    ``/``, ``$HOME`` or an ancestor of ``$HOME`` is ignored so an odd
    environment can never turn the whole home or filesystem into "temp".
    """
    environ = os.environ if environ is None else environ
    home = _home_real(environ)
    roots = set()
    for candidate in ("/tmp", "/var/tmp", environ.get("TMPDIR") or ""):
        if not candidate or not os.path.isabs(candidate):
            continue
        real = os.path.realpath(candidate)
        if real == os.path.realpath(os.sep):
            continue
        if home and within(real, home):
            continue
        roots.add(real)
    return roots


def _home_real(environ=None):
    environ = os.environ if environ is None else environ
    home = environ.get("HOME") or ""
    return os.path.realpath(home) if os.path.isabs(home) else ""


def extra_root_error(candidate, temp_roots, home):
    """Return why *candidate* may not be an extra write root, else None.

    Rules (component-wise via :func:`within`, after ``realpath`` so a symlink
    cannot escape): absolute only; never ``/``; never ``$HOME`` or one of its
    ancestors; never a system temp root itself; strictly below one of
    *temp_roots*.
    """
    if not isinstance(candidate, str) or not candidate:
        return "empty or not a string"
    if any(ord(ch) < 32 for ch in candidate):
        return "control character"
    if not os.path.isabs(candidate):
        return "not an absolute path"
    real = os.path.realpath(candidate)
    if real == os.path.realpath(os.sep):
        return "filesystem root"
    if home and within(real, home):
        return "home directory or one of its ancestors"
    if any(os.path.normcase(real) == os.path.normcase(t) for t in temp_roots):
        return "a system temp root itself"
    if not any(within(t, real) for t in temp_roots):
        return "not below a system temp root (/tmp, /var/tmp, $TMPDIR)"
    return None


def accepted_extra_roots(scratchpad, additional, environ=None):
    """Return the realpaths of the extra roots that pass the contract.

    *scratchpad* is the payload ``scratchpad_dir`` (``""`` = none or opted
    out). *additional* is the config module's list of
    ``{"source": <realpath of settings file>, "root": <entry>}`` objects.
    An additional entry is dropped when its source file lies inside ANY
    candidate extra root: a settings file the agent can reach with a
    contained write must never widen the jail (self-extension guard), and when
    its source lies inside system temp (scratchpad/additionalDirectories
    range; amended 2026-12-18, audit #1593). Rejections are reported on
    stderr; they never block by themselves.
    """
    temp_roots = system_temp_roots(environ)
    home = _home_real(environ)
    accepted = []
    candidates = []
    if scratchpad:
        error = extra_root_error(scratchpad, temp_roots, home)
        if error is None:
            accepted.append(os.path.realpath(scratchpad))
        else:
            print(
                "REPO_CONTAINMENT: warning: payload scratchpad_dir %r ignored (%s)."
                % (scratchpad, error),
                file=sys.stderr,
            )
        if os.path.isabs(scratchpad):
            candidates.append(os.path.realpath(scratchpad))
    entries = []
    for item in additional or []:
        if not isinstance(item, dict):
            raise ValueError("extra root entries must be objects")
        source, root = item.get("source"), item.get("root")
        if not isinstance(source, str) or not isinstance(root, str):
            raise ValueError("extra root entries need string source/root")
        entries.append((source, root))
        if os.path.isabs(root):
            candidates.append(os.path.realpath(root))
    for source, root in entries:
        if any(within(c, os.path.realpath(source)) for c in candidates):
            print(
                "REPO_CONTAINMENT: warning: additionalDirectories from %r ignored "
                "(the source lies inside an extra write root)." % source,
                file=sys.stderr,
            )
            continue
        if any(within(t, os.path.realpath(source)) for t in temp_roots):
            print(
                "REPO_CONTAINMENT: warning: additionalDirectories from %r ignored "
                "(the source lies inside system temp, which is agent-writable "
                "through containment)." % source,
                file=sys.stderr,
            )
            continue
        error = extra_root_error(root, temp_roots, home)
        if error is None:
            accepted.append(os.path.realpath(root))
        else:
            print(
                "REPO_CONTAINMENT: warning: additionalDirectories entry %r from %r "
                "ignored (%s)." % (root, source, error),
                file=sys.stderr,
            )
    return accepted


BYPASS_PREFIX = "AM_CONTAINMENT_BYPASS"

# --- credential masking for the audit record (issue #1637 review F4) -------
# The shared audit sink (lib/hook_common.sh::hook_redact_secrets) is
# line-oriented: its "Authorization: ..." rule consumes the rest of the
# physical line and its flag/key=value rules capture up to the next space. On a
# JSON line that would swallow the closing quote/brace and leave an
# unparseable record. The same shapes are therefore masked HERE, on the raw
# value before it is JSON-encoded, into sink-stable forms
# ("authorization=***", "--token=***", "password=***"). The sink's second pass
# is then a no-op for them (its key=value rule skips values starting with
# "***"), while it still masks URL credentials, well-known token prefixes and
# bare Bearer tokens on the finished line. The two masks target the same
# credential shapes; tests/test_protected_paths.py pins the combined result on
# the real hardening path.
_REDACT_AUTHORIZATION_RE = re.compile(
    r'(?i)\bauthorization\b\s*[:=]\s*(?:"[^"]*"|\S+)?(?:\s+(?:"[^"]*"|\S+))?'
)
_REDACT_KEY_RE = re.compile(
    r'(?i)\b(token|api[_-]?key|apikey|secret|password|passwd|pwd|auth)\b'
    r'(\s*[:=]\s*)("[^"]*"|\S+)?'
)
_REDACT_FLAG_RE = re.compile(
    r'(?i)(--?(?:token|password|passwd|secret|api-key|apikey))'
    r'(?![A-Za-z0-9=\-])(?:\s+("[^"]*"|\S+))?'
)


def redact_for_audit(text):
    """Mask credential shapes into a form the line-oriented sink keeps intact."""
    masked = _REDACT_AUTHORIZATION_RE.sub("authorization=***", text)
    masked = _REDACT_KEY_RE.sub(r"\1\2***", masked)
    masked = _REDACT_FLAG_RE.sub(r"\1=***", masked)
    return masked


# Identity transport for the audit record (issue #1637 security review F2).
# The argv contract stays at five to nine positional values; the shell forwards
# what its scope actually knows through the environment instead. An empty or
# missing value becomes "unknown" -- the record never claims an identity the
# hook did not have.
AUDIT_ENV_TOOL = "AM_CONTAINMENT_AUDIT_TOOL"
AUDIT_ENV_AGENT = "AM_CONTAINMENT_AUDIT_AGENT"
AUDIT_ENV_SESSION = "AM_CONTAINMENT_AUDIT_SESSION"
AUDIT_ENV_COMMAND = "AM_CONTAINMENT_AUDIT_COMMAND"


def audit_identity(environ=None):
    """Return the tool/agent/session (+command) fields of the audit record.

    The shell sets ``AM_CONTAINMENT_AUDIT_*`` for the module process only, so
    no global mutation happens. ``tool``, ``agent`` and ``session`` always
    appear; ``command`` appears only when the hook had one (Bash), keeping the
    record small for Write/Edit.
    """
    environ = os.environ if environ is None else environ

    def value(name):
        return environ.get(name) or ""

    identity = {
        "tool": value(AUDIT_ENV_TOOL) or "unknown",
        "agent": value(AUDIT_ENV_AGENT) or "unknown",
        "session": value(AUDIT_ENV_SESSION) or "unknown",
    }
    command = value(AUDIT_ENV_COMMAND)
    if command:
        identity["command"] = command
    return identity


def bypass_record(audit, verdict, environ=None):
    """Return the audit record for one actual bypass as one JSON line.

    ``json.dumps`` escapes every control character (newline, carriage return,
    tab, ...) inside a value, so a write target that contains a newline plus a
    forged ``AM_CONTAINMENT_BYPASS`` string can never become a second physical
    line. Every free-form value is credential-masked first
    (:func:`redact_for_audit`) so the line-oriented audit sink cannot eat the
    JSON terminator. Field order is fixed for readable diffs.
    """
    identity = audit_identity(environ)
    record = {
        "override": audit.get("override", "unknown"),
        "tool": identity["tool"],
        "agent": identity["agent"],
        "session": identity["session"],
        "verdict": verdict,
        "target": audit.get("target", ""),
        "protected": audit.get("protected_root", ""),
    }
    if "command" in identity:
        record["command"] = identity["command"]
    return json.dumps(
        {
            key: redact_for_audit(value) if isinstance(value, str) else value
            for key, value in record.items()
        },
        ensure_ascii=True,
    )


def override_active(allow_protected_write, environ=None):
    """Return whether the protected-path override is genuinely enabled.

    Issue #1637: BOTH conditions are required -- the explicit config opt-in
    (``repo_containment.allow-protected-write``, forwarded by the caller) AND
    ``AM_ALLOW_PROTECTED_WRITE=1`` in the hook environment. Neither alone
    opens the gate.
    """
    environ = os.environ if environ is None else environ
    return allow_protected_write is True and environ.get(
        "AM_ALLOW_PROTECTED_WRITE"
    ) == "1"


def path_verdict(
    root,
    workdir,
    sink_enabled,
    sink_path,
    raw,
    protected_paths=None,
    extra_roots=(),
    allow_protected_write=False,
    audit=None,
):
    """Return ALLOW, BLOCK_SINK, BLOCK_PROTECTED or BLOCK for one target.

    *extra_roots* are already-accepted realpaths (see
    :func:`accepted_extra_roots`); they are consulted only after the
    protected-path and tmp-sink gates, so they never reopen either.
    *allow_protected_write* is the resolved ``repo_containment.
    allow-protected-write`` opt-in (issue #1637). When the override actually
    fires, the matched protected root and target are written into *audit* (a
    caller-owned dict) so the CLI can emit an audit record; the verdict itself
    never widens the jail root or the tmp-sink rule.
    """
    if not raw:
        return "BLOCK"

    root_real = os.path.realpath(root)
    target = os.path.realpath(raw if os.path.isabs(raw) else os.path.join(workdir, raw))
    sink_root = os.path.realpath(os.path.join(root_real, sink_path))

    # The override deliberately bypasses only this protected-path gate.  Root
    # containment and the tmp-sink rule below remain unchanged.
    bypass = override_active(allow_protected_write)
    for protected_root in protected_roots(root, protected_paths):
        if within(protected_root, target):
            if not bypass:
                return "BLOCK_PROTECTED"
            if isinstance(audit, dict):
                audit["override"] = "allow-protected-write"
                audit["target"] = target
                audit["protected_root"] = protected_root
            # Only the first matching root matters; the remaining gates below
            # still apply unchanged.
            break

    # Issue #1591 finding 2: a symlink at the sink root (e.g. <root>/.tmp ->
    # outside) must never turn the sink gate into an escape from the root.
    # The resolved sink root has to be a strict descendant of the root; an
    # escaping/absolute sink path is ignored and falls through to the normal
    # root containment check (fail closed as BLOCK).
    sink_in_root = sink_root != root_real and within(root_real, sink_root)
    if sink_in_root and within(sink_root, target):
        return "ALLOW" if sink_enabled else "BLOCK_SINK"

    if within(root_real, target):
        return "ALLOW"

    for extra_root in extra_roots:
        if within(extra_root, target):
            return "ALLOW"

    return "BLOCK"


def main(argv: list[str], stdin: str) -> int:
    """Print ALLOW, BLOCK_SINK, BLOCK_PROTECTED or BLOCK for one write target.

    argv: root workdir sink_enabled sink_path target [protected_json
    [scratchpad_dir extra_roots_json [allow_protected_write]]] -- the last two
    of the six-argument form (issue #1415) are optional together; an empty
    scratchpad means "none / opted out". The ninth argument (issue #1637)
    carries the resolved ``repo_containment.allow-protected-write`` opt-in
    ("0"/"1"); the legacy 5/6/8-argument forms stay valid and never enable the
    override. Every actual bypass adds one ``AM_CONTAINMENT_BYPASS <json>``
    line after the verdict line so the shell audits it; the identity fields
    come from ``AM_CONTAINMENT_AUDIT_*`` (see :func:`audit_identity`).
    """
    del stdin
    if len(argv) not in (5, 6, 8, 9):
        return 1
    root = os.path.realpath(argv[0])
    workdir = os.path.realpath(argv[1])
    sink_enabled = argv[2] == "1"
    sink_path = argv[3]
    raw = argv[4]
    protected_paths = None
    extra_roots = []
    allow_protected_write = False
    audit = {}
    try:
        if len(argv) >= 6:
            protected_paths = json.loads(argv[5])
            if protected_paths is not None and not isinstance(protected_paths, list):
                return 1
        if len(argv) == 8 or len(argv) == 9:
            additional = json.loads(argv[7])
            if not isinstance(additional, list):
                return 1
            extra_roots = accepted_extra_roots(argv[6], additional)
        if len(argv) == 9:
            # Anything but an exact "0"/"1" is a caller error: fail closed by
            # emitting no verdict (the shell then blocks).
            if argv[8] not in ("0", "1"):
                return 1
            allow_protected_write = argv[8] == "1"
        verdict = path_verdict(
            root, workdir, sink_enabled, sink_path, raw, protected_paths,
            extra_roots, allow_protected_write, audit,
        )
    except Exception:
        return 1
    print(verdict)
    if audit:
        # One machine-readable JSON object per actual bypass; the shell forwards
        # it verbatim to hook_audit_log_append (best effort, never part of the
        # verdict). The final verdict is part of the record: the protected gate
        # can be bypassed while a later gate (e.g. a disabled tmp-sink) still
        # blocks. json.dumps escapes control characters, so no value can turn
        # into a second record (security review F1).
        print("%s %s" % (BYPASS_PREFIX, bypass_record(audit, verdict)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], ""))
