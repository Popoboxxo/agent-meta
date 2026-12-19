"""Git command classification for the kernel shell gate.

Grounded in the fail-closed classifier of
``hooks/1-generic/orchestrator-guard-impl.sh`` (the same MUTATING set, wrapper
grammar, global-option walk, RCE config keys and destructive spellings). This
module is a first extraction: it classifies a single command string and is
importable/testable without a subprocess. The shell guards are not rewired to
it yet -- that is migration step 1/3 and stays outside this bundle.
``command_start`` mirrors the deployed ``hook_shell_resolver.command_start``
(issue #1593): case arms, inline function heads, a transparent ``--`` and
option values glued with ``=`` resolve the same way, so the kernel cannot fall
behind the guards it is meant to replace.

Issue #783 (IC-3) mirrors the deployed ``merge-intent`` primitive here
(``classify_merge_intent``) so the non-deployed kernel reports the same merge
class as ``hook_guard_policy.py`` and does not fall behind.
"""
from __future__ import annotations

import os
import re
import shlex
from dataclasses import dataclass
from typing import List, Optional, Tuple

MUTATING = {
    "commit", "push", "add", "rm", "merge", "rebase", "reset", "restore",
    "tag", "pull", "switch", "cherry-pick", "revert", "am", "update-ref",
    "mv", "apply", "notes", "replace", "update-index", "fast-import", "init",
    "gc",
}
NARROW_SUBCMDS = {"add", "commit"}
STASH_READ_ONLY = {"list", "show"}
SUBMODULE_READ_ONLY = {None, "status", "summary"}
CONFIG_WRITE_OPTS = {
    "--unset", "--unset-all", "--add", "--replace-all", "--rename-section",
    "--remove-section", "-e", "--edit",
}
CONFIG_WRITE_SUBCMDS = {"set", "unset", "rename-section", "remove-section", "edit"}
CONFIG_OPTS_WITH_VALUE = {
    "-f", "--file", "--blob", "--type", "--default", "--comment", "--value",
}
STASH_OPTS_WITH_VALUE = {"-m", "--message", "--pathspec-from-file"}
GLOBAL_OPTS_WITH_VALUE = {
    "-C", "--git-dir", "--work-tree", "--namespace", "--exec-path",
    "--super-prefix", "--config-env", "--attr-source",
}
RCE_CONFIG_KEYS = {
    "core.pager", "core.editor", "core.sshcommand", "core.fsmonitor",
    "core.hookspath", "sequence.editor", "credential.helper",
}
GC_EXPIRY_KEYS = {"gc.reflogexpire", "gc.reflogexpiredrop", "gc.pruneexpire"}
REFLOG_DESTRUCTIVE = {"expire", "delete"}
WHOLE_TREE_PATHSPECS = {".", "./", "*", ":/"}
LEADING_KEYWORDS = {
    "!", "(", ")", "{", "}", "if", "then", "else", "elif", "while", "until",
    "do", "done", "fi", "esac", "in",
}
WRAPPERS = {
    "sudo": ({"-u", "-g", "-p", "-C", "-T", "-r", "-t", "--user", "--group",
              "--prompt", "--chdir"}, 0),
    "doas": ({"-u", "-C"}, 0),
    "env": ({"-u", "--unset", "-C", "--chdir", "-S", "--split-string"}, 0),
    "command": (set(), 0),
    "builtin": (set(), 0),
    "nohup": (set(), 0),
    "exec": ({"-a"}, 0),
    "time": ({"-f", "-o", "--format", "--output"}, 0),
    "nice": ({"-n", "--adjustment"}, 0),
    "ionice": ({"-c", "-n", "-p", "-P", "-u", "--class", "--classdata",
                "--pid", "--pgid", "--uid"}, 0),
    "stdbuf": ({"-i", "-o", "-e", "--input", "--output", "--error"}, 0),
    "xargs": ({"-I", "-n", "-P", "-d", "-L", "-s", "-a", "-E", "-e"}, 0),
    "timeout": ({"-s", "--signal", "-k", "--kill-after"}, 1),
    "flock": ({"-w", "--timeout", "-E", "--conflict-exit-code"}, 1),
    "setsid": (set(), 0),
    "watch": ({"-n", "--interval", "-q", "--equexit"}, 0),
    "strace": ({"-o", "--output", "-p", "--attach", "-e", "--trace",
                "-s", "--string-limit", "-u", "--user", "-a", "--columns",
                "-b", "-I", "-O", "-S", "-X", "-E", "-P"}, 0),
    "chroot": ({"-u", "--userspec", "-g", "--groups"}, 1),
    "busybox": (set(), 0),
}
BRANCH_LIST_FLAGS = {
    "--list", "-l", "--contains", "--no-contains", "--merged", "--no-merged",
    "--points-at", "-a", "--all", "-r", "--remotes", "--show-current",
}
MERGE_INTENT_RANK = {
    "none": 0,
    "git-merge": 1,
    "pr-merge": 2,
    "api-merge": 3,
}
_MAX_SUBST_DEPTH = 8


@dataclass(frozen=True)
class GitClass:
    """Classification result: ``category`` and ``scope`` mirror the guard."""

    category: str  # none | mutation | destructive
    scope: str     # narrow | broad
    subcommand: Optional[str] = None


_NONE = GitClass("none", "narrow")


def tokens_of(stmt: str) -> List[str]:
    """Punctuation-aware shell tokens; fall back to a plain split."""
    try:
        lex = shlex.shlex(stmt, posix=True, punctuation_chars="()")
        lex.whitespace_split = True
        lex.commenters = ""
        return list(lex)
    except Exception:
        return stmt.split()


def _empty_parens(toks: List[str], i: int) -> int:
    """Token count of an empty ``()`` pair at ``i`` (0 when there is none).

    ``shlex`` with ``punctuation_chars="()"`` groups adjacent punctuation, so
    ``f()`` yields one ``()`` token while ``( git`` yields a lone ``(``.
    """
    if i < len(toks) and toks[i] == "()":
        return 1
    if i + 1 < len(toks) and toks[i] == "(" and toks[i + 1] == ")":
        return 2
    return 0


def _close_paren_run(tok: str) -> bool:
    """True for a case-pattern terminator (``)``, or ``))`` after extglob)."""
    return bool(tok) and tok.strip(")") == ""


def command_start(toks: List[str]) -> int:
    """Index of the real command word, skipping keywords and wrappers.

    Mirrors ``hook_shell_resolver.command_start`` (the deployed resolver,
    issue #1593): a case arm (``case x in a) git push``), a function head
    (``f() { git push; }``, ``function f { … }``), a ``--`` separator and an
    option carrying its value glued (``--output=/x``) must not leave the
    pattern / name / option as the "command word" -- that hid the git
    mutation behind a classifier that then reported ``none``.
    """
    i, n = 0, len(toks)
    while i < n:
        t = toks[i]
        if t == "--":
            i += 1
            continue
        if t in LEADING_KEYWORDS:
            i += 1
            continue
        if t and t.strip("()") == "":
            i += 1
            continue
        if "=" in t and not t.startswith("-") and t.split("=", 1)[0].isidentifier():
            i += 1
            continue
        if t == "case":
            i += 1
            if i < n:                      # the case subject word
                i += 1
            if i < n and toks[i] == "in":
                i += 1
            while i < n and not _close_paren_run(toks[i]):
                i += 1
            if i < n:
                i += 1                     # the pattern's closing ')' run
            continue
        # A later case arm arrives as its own statement ('PATTERN) command');
        # a bare word directly followed by a ')' run is no command word.
        if i + 1 < n and _close_paren_run(toks[i + 1]):
            i += 2
            continue
        parens = _empty_parens(toks, i + 1)
        if parens and re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", t):
            i += 1 + parens
            if i < n and toks[i] == "{":
                i += 1
            continue
        if t == "function":
            i += 1
            if i < n:                      # the function name
                i += 1
            i += _empty_parens(toks, i)
            if i < n and toks[i] == "{":
                i += 1
            continue
        base = os.path.basename(t)
        if base in WRAPPERS:
            value_opts, skip_args = WRAPPERS[base]
            i += 1
            while i < n:
                opt = toks[i]
                if opt == "--":
                    i += 1
                    break
                if opt.startswith("--"):
                    name = opt.split("=", 1)[0]
                    has_value = "=" in opt
                    i += 1
                    if not has_value and name in value_opts and i < n:
                        i += 1
                    continue
                if opt.startswith("-") and opt != "-":
                    i += 1
                    if opt in value_opts and i < n:
                        i += 1
                    continue
                break
            while skip_args > 0 and i < n:
                i += 1
                skip_args -= 1
            continue
        return i
    return n


def config_pair(raw: str) -> Tuple[str, Optional[str]]:
    if "=" in raw:
        key, value = raw.split("=", 1)
        return key, value
    return raw, None


def parse_git(rest: List[str]):
    """Consume leading global options; return (subcmd, args, config_values)."""
    config_values = []
    j, n = 0, len(rest)
    while j < n:
        t = rest[j]
        if t in ("-c", "--config"):
            if j + 1 < n:
                config_values.append(config_pair(rest[j + 1]))
                j += 2
            else:
                j += 1
            continue
        if t.startswith("--config="):
            config_values.append(config_pair(t[len("--config="):]))
            j += 1
            continue
        if t == "--config-env":
            if j + 1 < n:
                config_values.append((rest[j + 1].split("=", 1)[0], None))
                j += 2
            else:
                j += 1
            continue
        if t.startswith("--config-env="):
            config_values.append(
                (t[len("--config-env="):].split("=", 1)[0], None)
            )
            j += 1
            continue
        if t in GLOBAL_OPTS_WITH_VALUE:
            # A truncated option list (`git --git-dir` with no value) must not
            # step past the end: consume the pair only when both halves exist.
            j += 2 if j + 1 < n else 1
            continue
        if t.startswith("-"):
            j += 1
            continue
        break
    if j >= n:
        return None, [], config_values
    return rest[j], rest[j + 1:], config_values


def first_word(args: List[str], opts_with_value=()) -> Optional[str]:
    skip = False
    for a in args:
        if skip:
            skip = False
            continue
        if a == "--":
            return None
        if a in opts_with_value:
            skip = True
            continue
        if a.startswith("-"):
            continue
        return a
    return None


def has_short_flag(args: List[str], ch: str, value_opts=()) -> bool:
    for a in args:
        if not (a.startswith("-") and not a.startswith("--") and a != "-"):
            continue
        for c in a[1:]:
            if c == ch:
                return True
            if c in value_opts:
                break
    return False


def is_whole_tree_pathspec(path: str) -> bool:
    return path in WHOLE_TREE_PATHSPECS or path.startswith(":/")


def is_destructive(subcmd, args, config_values) -> bool:
    for key, value in config_values:
        lower = key.lower()
        if lower in RCE_CONFIG_KEYS or lower.startswith("alias."):
            return True
        if lower in GC_EXPIRY_KEYS and (
            value is None or value.strip().lower() == "now"
        ):
            return True
    if subcmd is None:
        return False
    positionals = [a for a in args if not a.startswith("-")]
    if subcmd == "push":
        if any(a in ("-f", "--force") or a.startswith("--force-with-lease")
               for a in args):
            return True
        if has_short_flag(args, "f", {"o"}):
            return True
        if ("--mirror" in args or "--delete" in args or "--prune" in args
                or has_short_flag(args, "d", {"o"})):
            return True
        if any(p.startswith(":") and len(p) > 1 for p in positionals):
            return True
        return any(p.startswith("+") for p in positionals)
    if subcmd == "reset":
        return "--hard" in args
    if subcmd == "clean":
        return "--force" in args or has_short_flag(args, "f")
    if subcmd == "stash":
        return first_word(args, STASH_OPTS_WITH_VALUE) in ("drop", "clear")
    if subcmd in ("filter-branch", "filter-repo"):
        return True
    if subcmd == "branch":
        value_opts = {"u", "c", "C", "m", "M"}
        return ("--force" in args or has_short_flag(args, "f", value_opts)
                or has_short_flag(args, "D", value_opts))
    if subcmd in ("checkout", "switch"):
        k = args.index("--") if "--" in args else len(args)
        opts, paths = args[:k], args[k + 1:]
        value_opts = {"b", "B"} if subcmd == "checkout" else {"c", "C"}
        if "--force" in opts or "--discard-changes" in opts:
            return True
        if has_short_flag(opts, "f", value_opts):
            return True
        create_flag = "B" if subcmd == "checkout" else "C"
        if has_short_flag(opts, create_flag, value_opts):
            return True
        return any(is_whole_tree_pathspec(p) for p in paths)
    if subcmd == "reflog":
        return first_word(args) in REFLOG_DESTRUCTIVE
    return False


def is_mutation(subcmd, args) -> bool:
    if subcmd in MUTATING:
        return True
    if subcmd == "stash":
        return first_word(args, STASH_OPTS_WITH_VALUE) not in STASH_READ_ONLY
    if subcmd == "submodule":
        return first_word(args) not in SUBMODULE_READ_ONLY
    if subcmd == "config":
        if any(a in CONFIG_WRITE_OPTS or a.startswith("--unset=")
               or a.startswith("--add=") for a in args):
            return True
        return first_word(args, CONFIG_OPTS_WITH_VALUE) in {
            "set", "unset", "rename-section", "remove-section", "edit",
        }
    if subcmd == "branch":
        if any(a in BRANCH_LIST_FLAGS or a.startswith("--contains=")
               or a.startswith("--points-at=") for a in args):
            return False
        return bool([a for a in args if not a.startswith("-")])
    return False


_CATEGORY_RANK = {"none": 0, "mutation": 1, "destructive": 2}
_SCOPE_RANK = {"narrow": 0, "broad": 1}


def _classify_statement(statement: str) -> GitClass:
    toks = tokens_of(statement)
    start = command_start(toks)
    if start >= len(toks) or os.path.basename(toks[start]) != "git":
        return _NONE
    subcmd, args, config_values = parse_git(toks[start + 1:])
    if is_destructive(subcmd, args, config_values):
        return GitClass("destructive", "broad", subcmd)
    if subcmd is None:
        return _NONE
    if is_mutation(subcmd, args):
        narrow = subcmd in NARROW_SUBCMDS and not (
            subcmd == "commit" and "--amend" in args
        )
        return GitClass("mutation", "narrow" if narrow else "broad", subcmd)
    return GitClass("none", "narrow", subcmd)


def classify_git(command: Optional[str]) -> GitClass:
    """Classify every git command in a shell string (fail-closed max)."""
    if not command or not isinstance(command, str):
        return _NONE
    best = _NONE
    for statement in _split_merge_statements(command):
        result = _classify_statement(statement)
        if ((_CATEGORY_RANK[result.category], _SCOPE_RANK[result.scope])
                > (_CATEGORY_RANK[best.category], _SCOPE_RANK[best.scope])):
            best = result
    return best


def _skip_quoted(text: str, index: int, quote: str) -> int:
    """Return the index after the closing quote (or len(text))."""
    n = len(text)
    while index < n:
        c = text[index]
        if c == "\\" and quote == '"' and index + 1 < n:
            index += 2
            continue
        if c == quote:
            return index + 1
        index += 1
    return n


def _command_substitutions(text: str) -> List[str]:
    """Extract ``$(...)`` and backtick command substitution bodies."""
    out = []
    i, n = 0, len(text)
    quote = None
    while i < n:
        c = text[i]
        if quote == "'":
            if c == "'":
                quote = None
            i += 1
            continue
        if c == "\\" and i + 1 < n:
            i += 2
            continue
        if quote == '"':
            if c == '"':
                quote = None
                i += 1
                continue
        elif c in ("'", '"'):
            quote = c
            i += 1
            continue
        if c == "`":
            j = i + 1
            while j < n and text[j] != "`":
                j += 2 if text[j] == "\\" else 1
            out.append(text[i + 1:j])
            i = j + 1
            continue
        if c == "$" and text[i + 1:i + 2] == "(":
            depth = 1
            j = i + 2
            while j < n:
                ch = text[j]
                if ch == "\\":
                    j += 2
                    continue
                if ch in ("'", '"'):
                    j = _skip_quoted(text, j + 1, ch)
                    continue
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            out.append(text[i + 2:j])
            i = j + 1
            continue
        i += 1
    return out


def _split_merge_statements(text: str, depth: int = 0) -> List[str]:
    """Split into simple statements at unquoted shell operators/newlines."""
    statements = []
    buf: List[str] = []
    quote = None
    i, n = 0, len(text)
    word_start = True

    def flush():
        stmt = "".join(buf).strip()
        del buf[:]
        if not stmt:
            return
        statements.append(stmt)
        if depth < _MAX_SUBST_DEPTH:
            for inner in _command_substitutions(stmt):
                statements.extend(_split_merge_statements(inner, depth + 1))

    while i < n:
        c = text[i]
        if quote is not None:
            buf.append(c)
            if c == "\\" and quote == '"' and i + 1 < n:
                buf.append(text[i + 1])
                i += 2
                continue
            if c == quote:
                quote = None
            i += 1
            continue
        if c in ("'", '"'):
            quote = c
            buf.append(c)
            word_start = False
            i += 1
            continue
        if c == "\\" and i + 1 < n:
            buf.append(text[i:i + 2])
            word_start = False
            i += 2
            continue
        if c == "#" and word_start:
            newline = text.find("\n", i)
            if newline < 0:
                break
            i = newline
            continue
        if c in ";&|\n":
            flush()
            if c in "&|" and i + 1 < n and text[i + 1] == c:
                i += 2
            else:
                i += 1
            word_start = True
            continue
        buf.append(c)
        word_start = c.isspace() or c == "("
        i += 1
    flush()
    return statements


def _merge_tokens(statement: str):
    """Tokens for one statement; None when quotes are unbalanced."""
    try:
        lex = shlex.shlex(statement, posix=True, punctuation_chars="()")
        lex.whitespace_split = True
        lex.commenters = ""
        return list(lex)
    except ValueError:
        return None


def _is_pr_merge(args: List[str]) -> bool:
    # Same adjacency rule as the deployed merge-intent primitive and
    # hook_lifecycle_event.is_pr_merge: `pr` and `merge` adjacent after `gh`.
    return any(
        token == "pr" and args[index + 1] == "merge"
        for index, token in enumerate(args[:-1])
    )


def _is_pull_merge_path(token: str) -> bool:
    path = token.split("?", 1)[0].rstrip("/")
    return re.search(r"/pulls/[^/]+/merge$", path) is not None


def _is_api_merge(args: List[str]) -> bool:
    if "api" not in args:
        return False
    has_put = False
    for token in args:
        upper = token.upper()
        if upper == "PUT":
            has_put = True
        elif upper.startswith("--METHOD=") and upper.split("=", 1)[1] == "PUT":
            has_put = True
        elif upper.startswith("-X") and upper[2:] == "PUT":
            has_put = True
    return has_put and any(_is_pull_merge_path(token) for token in args)


def _stronger_intent(current: str, candidate: str) -> str:
    if MERGE_INTENT_RANK[candidate] > MERGE_INTENT_RANK[current]:
        return candidate
    return current


def classify_merge_intent(command: Optional[str]) -> str:
    """Classify a shell command as none/git-merge/pr-merge/api-merge.

    Mirrors ``hook_guard_policy.py`` ``merge-intent`` (issue #783, IC-3).
    """
    if not command or not isinstance(command, str):
        return "none"
    intent = "none"
    for statement in _split_merge_statements(command):
        toks = _merge_tokens(statement)
        if toks is None:
            continue
        start = command_start(toks)
        if start >= len(toks):
            continue
        cmd = os.path.basename(toks[start])
        args = toks[start + 1:]
        if cmd == "git":
            subcmd, _args, _config = parse_git(args)
            if subcmd == "merge":
                intent = _stronger_intent(intent, "git-merge")
        elif cmd == "gh":
            if _is_pr_merge(args):
                intent = _stronger_intent(intent, "pr-merge")
            elif _is_api_merge(args):
                intent = _stronger_intent(intent, "api-merge")
    return intent
