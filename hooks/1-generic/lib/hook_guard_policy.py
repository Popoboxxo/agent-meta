#!/usr/bin/env python3
"""Identity and policy readers for the deployed orchestrator guard.

Issue #1238b2: importable replacements for the former inline Python readers.
Each subcommand is an independent, side-effect-free policy primitive; grant and
strict-mode readers retain their original fail-closed defaults.

Issue #783 adds two primitives: ``merge-intent`` classifies a shell command as
``none``/``git-merge``/``pr-merge``/``api-merge`` (stdin reader) and
``merge-policy`` resolves the effective policy from ``project.yaml`` (argv
reader, IC-2 contract mirrored locally because the flat deployment bundle
forbids importing ``scripts/lib``).
"""
from __future__ import annotations

import json
import os
import re
import shlex
import sys

from hook_shell_scan import split_shell_statements

# Shell keywords / grouping tokens that may precede the real command word.
# Mirrors the shared resolver so a merge intent is read from the command word and
# not from an argument named 'git' or 'gh'.
_LEADING_KEYWORDS = {
    '!', '(', ')', '{', '}', 'if', 'then', 'else', 'elif', 'while', 'until',
    'do', 'done', 'fi', 'esac', 'in',
}
# Wrapper prefixes: (options that consume a value token, positional prefix
# count before the wrapped command word). The policy primitive cannot import
# hook_shell_resolver (flat deployment contract for the guard modules), so the
# grammar is carried locally and exercised by the classification tests.
_WRAPPERS = {
    'sudo': ({'-u', '-g', '-p', '-C', '-T', '-r', '-t', '--user', '--group',
              '--prompt', '--chdir'}, 0),
    'doas': ({'-u', '-C'}, 0),
    'env': ({'-u', '--unset', '-C', '--chdir', '-S', '--split-string'}, 0),
    'command': (set(), 0),
    'builtin': (set(), 0),
    'nohup': (set(), 0),
    'exec': ({'-a'}, 0),
    'time': ({'-f', '-o', '--format', '--output'}, 0),
    'nice': ({'-n', '--adjustment'}, 0),
    'ionice': ({'-c', '-n', '-p', '-P', '-u', '--class', '--classdata',
                '--pid', '--pgid', '--uid'}, 0),
    'stdbuf': ({'-i', '-o', '-e', '--input', '--output', '--error'}, 0),
    'xargs': ({'-I', '-n', '-P', '-d', '-L', '-s', '-a', '-E', '-e'}, 0),
    'timeout': ({'-s', '--signal', '-k', '--kill-after'}, 1),
    'flock': ({'-w', '--timeout', '-E', '--conflict-exit-code'}, 1),
    'setsid': (set(), 0),
    'watch': ({'-n', '--interval', '-q', '--equexit'}, 0),
    'strace': ({'-o', '--output', '-p', '--attach', '-e', '--trace',
                '-s', '--string-limit', '-u', '--user', '-a', '--columns',
                '-b', '-I', '-O', '-S', '-X', '-E', '-P'}, 0),
    'chroot': ({'-u', '--userspec', '-g', '--groups'}, 1),
    'busybox': (set(), 0),
}
# Global git options before the subcommand that consume a following value;
# `-C` is what keeps `git -C repo merge` a merge intent.
_GIT_GLOBAL_OPTS_WITH_VALUE = {
    '-C', '--git-dir', '--work-tree', '--namespace', '--exec-path',
    '--super-prefix', '--config-env', '--attr-source',
}
_MERGE_INTENT_RANK = {
    'none': 0,
    'git-merge': 1,
    'pr-merge': 2,
    'api-merge': 3,
}
# IC-2 contract, mirrored without importing scripts/lib/merge_policy.py.
_MERGE_POLICIES = ('manual', 'agent-allowed')
_MERGE_ENFORCEMENTS = ('off', 'warn', 'deny')
_INCOMPATIBLE_MERGE = frozenset({
    ('agent-allowed', 'warn'),
    ('agent-allowed', 'deny'),
})
_MERGE_INTENT_PARSE_WARNING = (
    'ORCHESTRATOR_GUARD: warning: merge-intent could not parse the command; '
    'merge classification skipped.\n'
)
_SECRET_PATTERN = re.compile(
    r'(?i)\b(token|password|passwd|secret|api[_-]?key|apikey|authorization)'
    r'([=:]\s*)(?!(?:bearer\b|<redacted>|\*\*\*))(\S+)'
)
# Authorization headers are handled header-aware per line (issue #1594,
# mirroring hook_common.sh::hook_redact_secrets): a Bearer value keeps its
# scheme ("Authorization: Bearer <redacted>"), any other non-empty value
# consumes scheme and credential ("Authorization: <redacted>"). An empty or
# already masked value stays byte-identical, so redaction is idempotent.
_AUTH_HEADER_PATTERN = re.compile(r'(?i)(\bauthorization\s*:\s*)(.*)\Z')
_BEARER_VALUE_PATTERN = re.compile(r'(?i)^bearer(\s|\Z)')
# Bare "Bearer <token>" without a header prefix; values shorter than six
# characters are left alone to avoid masking ordinary prose ("bearer token").
_BARE_BEARER_PATTERN = re.compile(
    r'(?i)\bbearer\s+(?!(?:<redacted>|\*\*\*))([A-Za-z0-9._~+/=-]{6,})'
)


def _mask_authorization_line(line: str) -> str:
    """Mask one line's ``Authorization:`` value without leaking the credential."""
    match = _AUTH_HEADER_PATTERN.search(line)
    if match is None:
        return line
    prefix, value = match.group(1), match.group(2).strip()
    if not value or value in ('***', '<redacted>'):
        return line
    if _BEARER_VALUE_PATTERN.match(value):
        return prefix + 'Bearer <redacted>'
    return prefix + '<redacted>'


def _redact(text: str) -> str:
    masked = []
    for line in text.splitlines(keepends=True):
        body, ending = line, ''
        for suffix in ('\r\n', '\n', '\r'):
            if body.endswith(suffix):
                ending = suffix
                body = body[:-len(suffix)]
                break
        masked.append(_mask_authorization_line(body) + ending)
    text = _BARE_BEARER_PATTERN.sub('Bearer <redacted>', ''.join(masked))
    return _SECRET_PATTERN.sub(r'\1\2<redacted>', text)


def _sentinel(stdin: str) -> int:
    # Bytes-in (surrogateescape), like hook_json_get: invalid UTF-8 must not
    # crash this read and silently drop a legitimate sentinel.
    content = stdin.lstrip()
    line = content.split('\n', 1)[0].strip()
    match = re.match(
        r'^#agent-meta:agent=([A-Za-z0-9_-]+)(?:\s+id=([A-Za-z0-9._-]+))?$',
        line,
    )
    if not match:
        print('')
        return 0
    role, instance_id = match.group(1), match.group(2) or ''
    if instance_id and not (
        re.fullmatch(r'[a-z0-9][a-z0-9._-]{0,39}', instance_id)
        and '..' not in instance_id
    ):
        print('')
        return 0
    print(role + '|' + instance_id)
    return 0


def _allowlist_mode(argv: list[str]) -> int:
    if len(argv) != 1:
        return 1
    try:
        with open(argv[0], encoding='utf-8') as handle:
            data = json.load(handle)
        print(data.get('mode', 'off'))
    except Exception:
        print('off')
    return 0


def _allowlist_eligible(argv: list[str]) -> int:
    if len(argv) != 2:
        return 1
    try:
        with open(argv[0], encoding='utf-8') as handle:
            data = json.load(handle)
        print('1' if argv[1] in data.get('eligible_roles', []) else '0')
    except Exception:
        print('0')
    return 0


def _allowlist_grant(argv: list[str]) -> int:
    if len(argv) != 2:
        return 1
    try:
        with open(argv[0], encoding='utf-8') as handle:
            data = json.load(handle)
        print('1' if argv[1] in data.get('authority_overrides', {}) else '0')
    except Exception:
        print('0')
    return 0


def _resolve_mode(orchestrator: dict, provider: str):
    override = orchestrator.get('provider-overrides', {}).get(provider, {})
    mode = override.get('mode')
    if mode is not None:
        return mode
    return orchestrator.get('mode')


def _fallback_strict_scan(config_file: str) -> bool:
    # A line scan, not a YAML parser: anything it cannot judge resolves strict.
    try:
        with open(config_file, encoding='utf-8-sig') as handle:
            lines = handle.read().splitlines()
    except Exception:
        return True
    in_block = False
    for raw in lines:
        if raw.lstrip().startswith('#') or not raw.strip():
            continue
        line = raw.split(' #', 1)[0].rstrip()
        stripped = line.lstrip()
        key, _, value = stripped.partition(':')
        key = key.strip().strip(chr(34) + chr(39))
        value = value.strip().strip(chr(34) + chr(39))
        if len(line) == len(stripped):  # top-level key
            in_block = key == 'orchestrator'
            if in_block and value:
                return True  # inline/flow/anchored value: ambiguous
            continue
        if not in_block:
            continue
        if key == '<<' or value[:1] in ('{', '[', '&', '*', '!'):
            return True  # merge key, flow style, anchor/alias, tag: ambiguous
        if key == 'mode' and value.lower() == 'strict':
            return True
        if key == 'strict' and value.lower() not in (
            'false', 'no', 'off', '0', '~', 'null', ''
        ):
            return True
    return False


def _strict(argv: list[str]) -> int:
    if len(argv) != 2:
        return 1
    config_file, provider = argv
    try:
        import yaml

        with open(config_file, encoding='utf-8-sig') as handle:
            config = yaml.safe_load(handle) or {}
        orchestrator = config.get('orchestrator', {})  # runtime-reader:orchestrator
        mode = _resolve_mode(orchestrator, provider)
        if mode is not None:
            mode = str(mode).strip().lower()
            print('true' if mode == 'strict' else 'false')
        else:
            strict = orchestrator.get('strict', False)
            enabled = orchestrator.get('enabled', True)
            print('true' if strict and enabled else 'false')
    except Exception as exc:
        strict = _fallback_strict_scan(config_file)
        verdict = (
            'strict indicator found or scan inconclusive, failing closed (STRICT=true)'
            if strict else 'no strict indicator found (STRICT=false)'
        )
        sys.stderr.write(
            'ORCHESTRATOR_GUARD: warning: could not read project.yaml with PyYAML ('
            + type(exc).__name__ + '); conservative stdlib line scan: '
            + verdict + '.\n'
        )
        print('true' if strict else 'false')
    return 0


def _ask_enabled(argv: list[str]) -> int:
    if len(argv) != 1:
        return 1
    try:
        import yaml

        with open(argv[0], encoding='utf-8-sig') as handle:
            config = yaml.safe_load(handle) or {}
        value = (config.get('orchestrator') or {}).get('destructive-ask', False)
        if isinstance(value, dict):
            value = value.get('enabled', False)
        print(
            '1'
            if str(value).strip().lower() in ('true', '1', 'yes', 'on')
            else '0'
        )
    except Exception as exc:
        sys.stderr.write(
            'ORCHESTRATOR_GUARD: warning: could not read project.yaml for '
            'destructive-ask ('
            + type(exc).__name__
            + '); treating ask as disabled (ASK=false).\n'
        )
        print('0')
    return 0


def _ask_json(argv: list[str]) -> int:
    if len(argv) != 1:
        return 1
    command = _redact(argv[0])
    print(
        json.dumps(
            {
                'hookSpecificOutput': {
                    'hookEventName': 'PreToolUse',
                    'permissionDecision': 'ask',
                    'permissionDecisionReason': command
                    + ' (class=ask, issue #1217)',
                }
            },
            ensure_ascii=False,
        )
    )
    return 0


def _empty_parens(toks: list[str], index: int) -> int:
    if index < len(toks) and toks[index] == '()':
        return 1
    if index + 1 < len(toks) and toks[index] == '(' and toks[index + 1] == ')':
        return 2
    return 0


def _close_paren_run(token: str) -> bool:
    return bool(token) and token.strip(')') == ''


def _command_start(toks: list[str]) -> int:
    # Mirrors the shared shell resolver: skip keywords, grouping tokens,
    # assignments, case arms, function headers and wrapper prefixes so a merge
    # intent is never read from an argument or a quoted string.
    index, count = 0, len(toks)
    while index < count:
        token = toks[index]
        base = os.path.basename(token)
        if token == '--':
            index += 1
            continue
        if token in _LEADING_KEYWORDS:
            index += 1
            continue
        if token and token.strip('()') == '':
            index += 1
            continue
        if re.match(r'^[A-Za-z_][A-Za-z0-9_]*=', token):
            index += 1
            continue
        if token == 'case':
            index += 1
            if index < count:
                index += 1
            if index < count and toks[index] == 'in':
                index += 1
            while index < count and not _close_paren_run(toks[index]):
                index += 1
            if index < count:
                index += 1
            continue
        if index + 1 < count and _close_paren_run(toks[index + 1]):
            index += 2
            continue
        parens = _empty_parens(toks, index + 1)
        if parens and re.match(r'^[A-Za-z_][A-Za-z0-9_]*$', token):
            index += 1 + parens
            if index < count and toks[index] == '{':
                index += 1
            continue
        if token == 'function':
            index += 1
            if index < count:
                index += 1
            index += _empty_parens(toks, index)
            if index < count and toks[index] == '{':
                index += 1
            continue
        if base in _WRAPPERS:
            value_opts, skip_args = _WRAPPERS[base]
            index += 1
            while index < count:
                option = toks[index]
                if option == '--':
                    index += 1
                    break
                if option.startswith('--'):
                    name = option.split('=', 1)[0]
                    has_value = '=' in option
                    index += 1
                    if not has_value and name in value_opts and index < count:
                        index += 1
                    continue
                if option.startswith('-') and option != '-':
                    index += 1
                    if option in value_opts and index < count:
                        index += 1
                    continue
                break
            while skip_args > 0 and index < count:
                index += 1
                skip_args -= 1
            continue
        break
    return index


def _tokens_of(statement: str) -> list[str]:
    # ValueError on an unbalanced quote: the caller reports 'none' plus one
    # warning instead of silently passing the command through.
    lex = shlex.shlex(statement, posix=True, punctuation_chars='()')
    lex.whitespace_split = True
    lex.commenters = ''
    return list(lex)


def _git_subcommand(args: list[str]):
    index, count = 0, len(args)
    while index < count:
        token = args[index]
        if token in ('-c', '--config'):
            index += 2 if index + 1 < count else 1
            continue
        if token.startswith('--config='):
            index += 1
            continue
        if token == '--config-env':
            index += 2 if index + 1 < count else 1
            continue
        if token.startswith('--config-env='):
            index += 1
            continue
        if token in _GIT_GLOBAL_OPTS_WITH_VALUE:
            index += 2 if index + 1 < count else 1
            continue
        if token.startswith('-'):
            index += 1
            continue
        return token
    return None


def _is_pr_merge(args: list[str]) -> bool:
    # Same adjacency rule as hook_lifecycle_event.is_pr_merge: `pr` and `merge`
    # are adjacent tokens after the command word `gh`.
    return any(
        token == 'pr' and args[index + 1] == 'merge'
        for index, token in enumerate(args[:-1])
    )


def _is_pull_merge_path(token: str) -> bool:
    path = token.split('?', 1)[0].rstrip('/')
    return re.search(r'/pulls/[^/]+/merge$', path) is not None


def _is_api_merge(args: list[str]) -> bool:
    if 'api' not in args:
        return False
    has_put = False
    for token in args:
        upper = token.upper()
        if upper == 'PUT':
            has_put = True
        elif upper.startswith('--METHOD=') and upper.split('=', 1)[1] == 'PUT':
            has_put = True
        elif upper.startswith('-X') and upper[2:] == 'PUT':
            has_put = True
    return has_put and any(_is_pull_merge_path(token) for token in args)


def _stronger_intent(current: str, candidate: str) -> str:
    return (
        candidate
        if _MERGE_INTENT_RANK[candidate] > _MERGE_INTENT_RANK[current]
        else current
    )


def _merge_intent(argv: list[str], stdin: str) -> int:
    if len(argv) != 1:
        return 1
    del argv  # <cwd> is part of the call contract; classification needs no I/O
    try:
        statements = split_shell_statements(stdin)
    except Exception:
        sys.stderr.write(_MERGE_INTENT_PARSE_WARNING)
        print('none')
        return 0
    intent = 'none'
    parse_failed = False
    for statement, _heredoc_bodies in statements:
        try:
            tokens = _tokens_of(statement)
        except ValueError:
            parse_failed = True
            continue
        index = _command_start(tokens)
        if index >= len(tokens):
            continue
        command = os.path.basename(tokens[index])
        args = tokens[index + 1:]
        if command == 'git':
            if _git_subcommand(args) == 'merge':
                intent = _stronger_intent(intent, 'git-merge')
        elif command == 'gh':
            if _is_pr_merge(args):
                intent = _stronger_intent(intent, 'pr-merge')
            elif _is_api_merge(args):
                intent = _stronger_intent(intent, 'api-merge')
    if parse_failed:
        sys.stderr.write(_MERGE_INTENT_PARSE_WARNING)
    print(intent)
    return 0


def _policy_field(
    git_block: dict,
    override_entry: dict,
    provider: str,
    field: str,
    allowed: tuple[str, ...],
    default: str,
) -> tuple[str, str, bool]:
    if field in override_entry:
        value = override_entry[field]
        if value not in allowed:
            return default, 'invalid', True
        return value, 'provider-override:' + provider, False
    if field in git_block:
        value = git_block[field]
        if value not in allowed:
            return default, 'invalid', True
        return value, 'project', False
    return default, 'default', False


def _merge_policy(argv: list[str]) -> int:
    if len(argv) != 2:
        return 1
    config_path, provider = argv
    if not config_path.strip():
        print('error missing-config')
        return 0
    try:
        import yaml

        with open(config_path, encoding='utf-8-sig') as handle:
            config = yaml.safe_load(handle)
    except Exception:
        print('error unreadable')
        return 0
    if config is None:
        config = {}
    if not isinstance(config, dict):
        print('error unreadable')
        return 0
    git_block = config.get('git')
    if git_block is None:
        print('ok manual off default default')
        return 0
    if not isinstance(git_block, dict):
        print('error unreadable')
        return 0
    overrides = git_block.get('provider-overrides')
    if overrides is None:
        overrides = {}
    if not isinstance(overrides, dict):
        print('error unreadable')
        return 0
    override_entry = overrides.get(provider)
    if override_entry is None:
        override_entry = {}
    if not isinstance(override_entry, dict):
        print('error unreadable')
        return 0

    policy, policy_source, policy_error = _policy_field(
        git_block,
        override_entry,
        provider,
        'merge-policy',
        _MERGE_POLICIES,
        'manual',
    )
    enforcement, enforcement_source, enforcement_error = _policy_field(
        git_block,
        override_entry,
        provider,
        'merge-enforcement',
        _MERGE_ENFORCEMENTS,
        'off',
    )
    if policy_error or enforcement_error:
        print('error invalid')
        return 0
    if (policy, enforcement) in _INCOMPATIBLE_MERGE:
        print('error incompatible')
        return 0
    print(
        _redact(
            'ok '
            + policy + ' ' + enforcement + ' '
            + policy_source + ' ' + enforcement_source
        )
    )
    return 0


def main(argv: list[str], stdin: str) -> int:
    """Run one named guard policy primitive and return its exit code."""
    if not argv:
        return 1
    command, args = argv[0], argv[1:]
    readers = {
        'sentinel': _sentinel,
        'allowlist-mode': _allowlist_mode,
        'allowlist-eligible': _allowlist_eligible,
        'allowlist-grant': _allowlist_grant,
        'ask-enabled': _ask_enabled,
        'strict': _strict,
        'ask-json': _ask_json,
        'merge-intent': _merge_intent,
        'merge-policy': _merge_policy,
    }
    reader = readers.get(command)
    if reader is None:
        return 1
    if command in ("sentinel", "merge-intent"):
        if command == 'merge-intent':
            return reader(args, stdin)
        return reader(stdin)
    return reader(args)


if __name__ == "__main__":
    sys.exit(
        main(
            sys.argv[1:],
            sys.stdin.buffer.read().decode('utf-8', 'surrogateescape'),
        )
    )
