"""Per-role x provider measurement for the agent improvement loop (Task 1.1).

Implements SPEC-AGENT-LOOP-BATCH0-2026-11-20 IC-1/IC-1b:

* :func:`measure_agents` returns exactly
  ``{provider: {role: {bytes, lines, tokens_approx}}}``. ``tokens_approx`` is
  the bytes/4 proxy from :func:`lib.context_report.count_text_stats` (no
  tiktoken, ADR-1). Providers are data (arguments / mappings), never literal
  branches (AC-12).
* :func:`session_sum` aggregates only the always-on components
  (``entry-file`` + ``rules`` + ``descriptions``, OQ-3); role bodies present in
  the same view are deliberately ignored.
* :func:`build_agent_report` attaches the result under the reserved
  top-level key ``session-sum`` next to the provider keys (OQ-2, no wrapper).
* :func:`render_agent_table` renders an ASCII table with ``TOTAL`` and
  ``SESSION-SUM`` rows.

#1244 (session-total ceiling) adds a second, wider always-on view next to the
OQ-3 sum -- deliberately without changing it: :data:`SESSION_COMPONENTS` is
``rules`` + roster ``descriptions`` + ``context``/``entry-file`` + the
``skill-index`` (the name+description index of every discovered ``SKILL.md``,
the only always-on part of a skill). :func:`measure_session_budget` measures it
per provider, :func:`description_budget` ranks the description offenders for the
warn-only ``context.agent-description-budget`` check (no hard cap).

Measurement reads rendered agent ``*.md`` files (OQ-4); the directory is
always passed in by the caller, so source-template measurements stay possible.
Stdlib only (tokens are the documented bytes/4 proxy, ADR-1). No ``print()`` --
this module is pure.
"""
from __future__ import annotations

from pathlib import Path
from typing import Mapping, Sequence

import yaml

from lib.agent_description_lint import extract_frontmatter
from lib.context_report import BYTES_PER_TOKEN, count_text_stats, measure_artifacts
from lib.io import yaml_safe_load

AGENT_EXT = ".md"
SESSION_SUM_KEY = "session-sum"
ALWAYS_ON_COMPONENTS = ("entry-file", "rules", "descriptions")
#: #1244 session-total view: OQ-3's always-on set plus the always-on skill
#: index. Kept separate so the approved OQ-3 CLI contract stays unchanged.
SESSION_COMPONENTS = ("entry-file", "rules", "descriptions", "skill-index")
SKILL_FILE = "SKILL.md"
SKILL_INDEX_KEYS = ("name", "description")
DESCRIPTION_KEY = "description"
DESCRIPTION_TOP_N = 5
_NO_ROLES = "no agent roles found"


def _role_stats(path: Path) -> dict:
    """Return the stat triple for one rendered agent file."""
    stats = count_text_stats(path.read_bytes())
    return {
        "bytes": stats["bytes"],
        "lines": stats["lines"],
        "tokens_approx": stats["tokens_est"],
    }


def _measure_provider_dir(provider_dir: Path, ext: str = AGENT_EXT) -> dict:
    """Measure all ``*<ext>`` files directly inside *provider_dir*."""
    roles: dict = {}
    for path in sorted(provider_dir.glob("*" + ext)):
        if path.is_file():
            roles[path.stem] = _role_stats(path)
    return roles


def measure_agents(
    agents_dir,
    providers: Sequence[str],
    mappings: Mapping[str, Mapping] | None = None,
) -> dict:
    """Measure every provider's roles under *agents_dir*.

    Two call shapes are supported:

    * ``measure_agents(agents_dir, providers)`` — the per-agent CLI shape.
      Roles live in ``agents_dir/<provider>/*.md``. A missing base or provider
      directory raises :class:`FileNotFoundError`; no providers raises
      :class:`ValueError`.
    * ``measure_agents(project_root, providers, mappings)`` — the IC-1 shape
      used by the budget-ratchet integration test. Each provider's
      ``mappings[provider]["agents_dir"]`` / ``"agent_ext"`` selects its
      directory relative to *project_root*. A missing directory yields an
      empty mapping for that provider (no crash); no roles at all raises
      :class:`ValueError`.

    Returns the pure ``{provider: {role: {bytes, lines, tokens_approx}}}``
    mapping (AC-1). No provider names are hardcoded.
    """
    if not providers:
        raise ValueError(_NO_ROLES)
    root = Path(agents_dir)
    if mappings is not None:
        return _measure_with_mappings(root, providers, mappings)
    return _measure_single_dir(root, providers)


def _measure_single_dir(root: Path, providers: Sequence[str]) -> dict:
    if not root.is_dir():
        raise FileNotFoundError(f"agents dir not found: {root}")
    report: dict = {}
    for provider in providers:
        provider_dir = root / str(provider)
        if not provider_dir.is_dir():
            raise FileNotFoundError(f"agents dir not found: {provider_dir}")
        report[provider] = _measure_provider_dir(provider_dir)
    if not any(report.values()):
        raise ValueError(_NO_ROLES)
    return report


def _measure_with_mappings(
    root: Path,
    providers: Sequence[str],
    mappings: Mapping[str, Mapping],
) -> dict:
    report: dict = {}
    for provider in providers:
        caps = mappings.get(provider) or {}
        rel = caps.get("agents_dir")
        ext = caps.get("agent_ext") or AGENT_EXT
        provider_dir = (root / rel) if rel else (root / str(provider))
        roles = _measure_provider_dir(provider_dir, ext) if provider_dir.is_dir() else {}
        if roles:
            report[provider] = roles
    if not report:
        raise ValueError(_NO_ROLES)
    return report


def session_sum(
    report: Mapping,
    always_on: Sequence[str] = ALWAYS_ON_COMPONENTS,
) -> dict:
    """Sum only the named always-on components of *report*.

    *report* typically contains both always-on component stats
    (``entry-file``, ``rules``, ``descriptions``) and provider-to-role
    mappings. Only the keys listed in *always_on* contribute; role bodies are
    excluded by construction (OQ-3). A stat missing ``tokens_approx`` falls
    back to ``bytes // 4`` so stats from ``count_text_stats`` (``tokens_est``)
    work unchanged.

    Returns ``{"bytes": int, "lines": int, "tokens_approx": int}``.
    """
    total = {"bytes": 0, "lines": 0, "tokens_approx": 0}
    for key in always_on:
        stat = report.get(key)
        if stat is None:
            continue
        total["bytes"] += int(stat["bytes"])
        total["lines"] += int(stat["lines"])
        total["tokens_approx"] += int(
            stat.get("tokens_approx", int(stat["bytes"]) // BYTES_PER_TOKEN))
    return total


def build_agent_report(agents: Mapping, always_on: Mapping) -> dict:
    """Attach the always-on sum as a top-level reserved sibling (OQ-2).

    Returns ``{provider: {role: {...}}, "session-sum": {...}}`` — no
    ``"providers"`` wrapper. Provider role entries are present in the view
    passed to :func:`session_sum` but are not part of the sum.
    """
    view = dict(always_on)
    view.update(agents)
    report = dict(agents)
    report[SESSION_SUM_KEY] = session_sum(view, ALWAYS_ON_COMPONENTS)
    return report


def render_agent_table(report: Mapping) -> str:
    """Render the report as an ASCII table with TOTAL and SESSION-SUM rows."""
    headers = ("Provider", "Role", "Bytes", "Lines", "Tokens (~)")
    rows: list = []
    total = {"bytes": 0, "lines": 0, "tokens_approx": 0}
    for provider, roles in report.items():
        if provider == SESSION_SUM_KEY:
            continue
        for role, stat in roles.items():
            rows.append((provider, role, str(stat["bytes"]), str(stat["lines"]),
                         str(stat["tokens_approx"])))
            total["bytes"] += stat["bytes"]
            total["lines"] += stat["lines"]
            total["tokens_approx"] += stat["tokens_approx"]
    rows.append(("TOTAL", "-", str(total["bytes"]), str(total["lines"]),
                 str(total["tokens_approx"])))
    summary = report.get(SESSION_SUM_KEY) or {}
    rows.append(("SESSION-SUM", "-", str(summary.get("bytes", 0)),
                 str(summary.get("lines", 0)),
                 str(summary.get("tokens_approx", 0))))
    widths = [max([len(h)] + [len(r[i]) for r in rows]) for i, h in enumerate(headers)]
    lines = [" | ".join(h.ljust(w) for h, w in zip(headers, widths)),
             "-+-".join("-" * w for w in widths)]
    lines += [" | ".join(c.ljust(w) for c, w in zip(row, widths)) for row in rows]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# #1244 session-total budget and the advisory description measurement
# ---------------------------------------------------------------------------

def _raw_index_bytes(lines: Sequence[str], keys: Sequence[str]) -> int:
    """Fallback: bytes of frontmatter *lines* whose key is in *keys* (+ newline)."""
    return sum(len(line.encode("utf-8")) + 1 for line in lines
               if any(line.startswith(key + ":") for key in keys))


def _parsed_index_bytes(text: str, keys: Sequence[str]) -> int:
    """Injected-index bytes of the *parsed* frontmatter scalars named in *keys*.

    The harness injects the resolved scalar value, not the YAML source lines, so
    a block scalar (``>``/``|``) is measured by its full parsed text. Counting
    only the key line would undercount multi-line descriptions badly (measured
    37 % on a 72-role render). Malformed or absent frontmatter falls back to the
    raw key lines (or 0 when there is no frontmatter block at all, e.g. a
    provider whose agent files are TOML).
    """
    block = extract_frontmatter(text)
    if not block:
        return 0
    try:
        data = yaml_safe_load(block)
    except yaml.YAMLError:
        return _raw_index_bytes(block.splitlines(), keys)
    if not isinstance(data, Mapping):
        return _raw_index_bytes(block.splitlines(), keys)
    total = 0
    for key in keys:
        value = data.get(key)
        if value is not None:
            total += len(str(value).encode("utf-8"))
    return total


def _bytes_stat(total: int) -> dict:
    """``{bytes, tokens_est}`` -- tokens via the bytes/4 proxy (ADR-1, no tiktoken)."""
    return {"bytes": total, "tokens_est": total // BYTES_PER_TOKEN}


def _stat_total(stats: Mapping[str, Mapping]) -> dict:
    """Sum the session components and derive the token proxy from the TOTAL bytes.

    Never sum the per-component floored token counts: the floors can lose a
    token against ``total_bytes // 4``.
    """
    total = sum(int(stats[name]["bytes"])
                for name in SESSION_COMPONENTS if name in stats)
    return _bytes_stat(total)


def _skill_dirs(caps: Mapping) -> list:
    """``skills_dir`` + discovery dirs, deduped -- same resolution as the checks."""
    own = caps.get("skills_dir")
    dirs = [own] if isinstance(own, str) and own else []
    for extra in caps.get("skills_discovery_dirs") or []:
        if isinstance(extra, str) and extra and extra not in dirs:
            dirs.append(extra)
    return dirs


def measure_description_index(agents_dir: Path, ext: str = AGENT_EXT) -> dict:
    """``{role: description bytes}`` of the parsed frontmatter descriptions.

    The description is the always-on part of a role (role bodies are lazy).
    Files starting with ``_`` are helpers, not roles, and are skipped (same rule
    as the template lint); files without a YAML frontmatter (e.g. a provider
    rendering TOML agents) or without a description contribute no entry, so the
    caller can suppress its report when nothing is measurable.
    """
    index: dict = {}
    directory = Path(agents_dir)
    if not directory.is_dir():
        return index
    for path in sorted(directory.glob("*" + ext)):
        if not path.is_file() or path.name.startswith("_"):
            continue
        size = _parsed_index_bytes(
            path.read_text(encoding="utf-8", errors="replace"), (DESCRIPTION_KEY,))
        if size:
            index[path.stem] = size
    return index


def measure_skill_index(skill_dirs: Sequence[Path]) -> dict:
    """``{resolved SKILL.md path: index bytes}`` for every discovered skill.

    The index is the always-on part of a skill: its parsed frontmatter ``name``
    and ``description`` values. Skill bodies are lazy and never counted. The
    key is the resolved path, so same-named skills in different discovery
    directories stay distinct (a provider may discover several directories).
    """
    index: dict = {}
    for directory in skill_dirs:
        base = Path(directory)
        if not base.is_dir():
            continue
        for path in sorted(base.glob("*/" + SKILL_FILE)):
            key = path.resolve().as_posix()
            if key in index:
                continue
            size = _parsed_index_bytes(
                path.read_text(encoding="utf-8", errors="replace"), SKILL_INDEX_KEYS)
            if size:
                index[key] = size
    return index


def measure_session_components(project_root: Path, provider: str,
                               capabilities: Mapping[str, Mapping]) -> dict:
    """Measure the always-on session components of one provider (#1244).

    Components (:data:`SESSION_COMPONENTS`): ``entry-file`` (context file),
    ``rules`` (rules artifact), ``descriptions`` (parsed frontmatter
    description index of every rendered agent) and ``skill-index`` (parsed
    name + description index of every discovered ``SKILL.md``). Missing
    artifacts are omitted. Each component is ``{bytes, tokens_est}`` with the
    bytes/4 token proxy (ADR-1 -- tiktoken is not a dependency of this repo).

    ``entry-file``/``rules`` are taken from :func:`measure_artifacts` (the one
    shared artifact measurement) instead of a second traversal. A provider
    whose entry file sits inside its rules directory (e.g. Continue:
    ``.continue/rules/project-context.md`` below ``.continue/rules``) counts
    the entry file once: it is subtracted from the rules component.
    """
    root = Path(project_root)
    caps = capabilities.get(provider) or {}
    components: dict = {}

    artifacts = measure_artifacts(root, [provider], capabilities).get(provider) or {}
    entry = artifacts.get("entry-file")
    if entry:
        components["entry-file"] = _bytes_stat(entry["bytes"])
    rules = artifacts.get("rules")
    if rules:
        rules_bytes = rules["bytes"]
        rules_dir = caps.get("rules_dir")
        context_file = caps.get("context_file")
        if entry and rules_dir and context_file:
            # measure_artifacts counts direct children of rules_dir; subtract
            # the entry file only when it is one of them.
            if (root / context_file).resolve().parent == (root / rules_dir).resolve():
                rules_bytes = max(0, rules_bytes - entry["bytes"])
        if rules_bytes:
            components["rules"] = _bytes_stat(rules_bytes)

    agents_dir = caps.get("agents_dir")
    if agents_dir:
        index = measure_description_index(
            root / agents_dir, caps.get("agent_ext") or AGENT_EXT)
        if index:
            components["descriptions"] = _bytes_stat(sum(index.values()))

    skill_index = measure_skill_index([root / d for d in _skill_dirs(caps)])
    if skill_index:
        components["skill-index"] = _bytes_stat(sum(skill_index.values()))
    return components


def measure_session_budget(project_root: Path, active_providers: Sequence[str],
                           capabilities: Mapping[str, Mapping]) -> dict:
    """``{provider: {component: {bytes, tokens_est}, "total": {...}}}`` (#1244).

    Providers without any measured component are omitted, so the result only
    names providers that actually have always-on artifacts.
    """
    report: dict = {}
    for provider in active_providers:
        components = measure_session_components(project_root, provider, capabilities)
        if components:
            view = dict(components)
            view["total"] = _stat_total(components)
            report[provider] = view
    return report


def description_budget(index: Mapping[str, int],
                       top_n: int = DESCRIPTION_TOP_N) -> dict:
    """Rank a description index: ``{bytes, roles, top: [(role, bytes), ...]}``.

    Advisory input for the warn-only ``context.agent-description-budget``
    check (#1244): it reports the total and the largest offenders, it never
    defines a cap.
    """
    ranked = sorted(index.items(), key=lambda item: (-item[1], item[0]))
    return {
        "bytes": sum(index.values()),
        "roles": len(index),
        "top": ranked[:top_n],
    }
