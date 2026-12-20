"""Agent-Visualisierung: Statische Mindmap-Generierung und Event-Log-Management."""
from __future__ import annotations

import base64
import hashlib
import html
import json
import logging
import os
import re
import shutil
import sys
import threading
import time
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path

from .frontmatter import (
    collect_sources,
    extract_frontmatter_field,
    load_provider_tools_config,
)
from .io import SyncError, _load_yaml_or_json, write_checked
from .log import SyncLog
from .providers import load_providers_config, provider_hooks_supported
from .roles import resolve_model

# Module-level logger for best-effort/fail-soft branches below that have no
# SyncLog instance in scope (Issue #568) — DEBUG-level only, never printed by
# default, but available for troubleshooting without silently swallowing the
# error type/message/context.
_logger = logging.getLogger(__name__)

# Delegation graph: role -> roles it may hand off to.
# TODO: Derive dynamically from agent templates (agents/1-generic/*.md).
# NOTE: The edges below are NOT in the frontmatter — 'name' + 'hint' only give a
# node's identity/description, not its delegation targets. Those live in prose
# '## Delegation' sections of each template body, so dynamic derivation requires
# parsing markdown bodies (complex, drift-prone). Currently hardcoded — risk of
# drift when templates change. See scripts/lib/config.py for template loading.
_DELEGATION_MAP: dict[str, list[str]] = {
    "orchestrator": [
        "developer", "git", "documenter", "ideation",
        "release", "security-auditor", "docker", "log-analyzer",
        "feedback", "agent-meta-manager", "agent-meta-scout", "meta-feedback",
        "requirements", "validator", "tester",
    ],
    "developer": ["tester", "git"],
    "release": ["git", "documenter"],
    "log-analyzer": ["feedback", "developer", "security-auditor"],
    "agent-meta-manager": ["agent-meta-scout", "developer", "git"],
}

_TIER_ICONS = {
    "required": "🔴",
    "recommended": "🔵",
    "optional": "⚪",
}

_TIER_COLORS = {
    "required": "#e03131",
    "recommended": "#1971c2",
    "optional": "#868e96",
}

# Mermaid grammar is not HTML: HTML-escaping the generated page does not
# neutralize a role name that carries its own directive (``%%{init: ...}%%``),
# a ``click`` statement or a line break. Role names therefore reach Mermaid
# only through the two reducers below (Issue #1593/#1594, review finding F-1):
# node ids use the safe alphabet, labels become quoted ``id["label"]`` nodes,
# and ``%``, quotes, backslashes and CR/LF are removed from every label.
_MERMAID_ID_UNSAFE_RE = re.compile(r"[^A-Za-z0-9_-]")
_MERMAID_LABEL_UNSAFE_RE = re.compile(r"[%\r\n\"'`\\]")

# Thread-safety lock for concurrent read/write access to event logs
viz_lock = threading.RLock()

# Tail-read heuristic: if log file exceeds this size, read from end when since filter is active
_TAIL_READ_THRESHOLD_BYTES = 1024 * 1024  # 1 MB
_TAIL_READ_MAX_LINES = 10000
_TAIL_READ_MIN_EVENTS = 100


def build_agent_hierarchy(agent_meta_root: Path, project_root: Path, config: dict, provider_config: dict | None = None) -> dict:
    """Baue die Agenten-Hierarchie aus allen verfügbaren Quellen.

    Sammelt 1-generic, 2-platform, 3-project und 0-external Skills.
    Extrahiert Frontmatter: description, model, memory, workflow_tier.
    Löst das Modell pro konfiguriertem Provider über resolve_model() auf.
    """
    platforms = config.get("platforms", [])
    overrides, _ = collect_sources(agent_meta_root, platforms)
    agents: dict[str, dict] = {}
    providers = config.get("ai-providers", [])
    roles_cfg = _load_role_defaults(agent_meta_root)

    for role, path in overrides.items():
        if role.startswith("_"):
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except Exception:  # noqa: BLE001, S112
            continue

        description = extract_frontmatter_field(content, "description") or ""
        tier = _infer_tier(role, roles_cfg)
        memory = extract_frontmatter_field(content, "memory") or ""

        # Resolve model per provider so the viz shows the actual assigned model
        models_by_provider: dict[str, str] = {}
        for provider in providers:
            resolved = resolve_model(role, config, agent_meta_root,
                                     provider=provider, provider_config=provider_config)
            if resolved:
                models_by_provider[provider] = resolved

        # If all providers resolve to the same model, collapse to a single value
        unique_models = set(models_by_provider.values())
        if len(unique_models) == 1:
            model = next(iter(unique_models))
        else:
            model = ""

        agents[role] = {
            "name": role,
            "description": description,
            "tier": tier,
            "model": model,
            "models_by_provider": models_by_provider,
            "memory": memory,
            "source": str(path),
            "children": _DELEGATION_MAP.get(role, []),
        }

    return agents


def _load_role_defaults(agent_meta_root: Path) -> dict:
    """``role-defaults.yaml::roles`` for *agent_meta_root*; ``{}`` when unreadable."""
    defaults_path = Path(agent_meta_root) / "config" / "role-defaults.yaml"
    if not defaults_path.exists():
        return {}
    try:
        data, _ = _load_yaml_or_json(defaults_path)
    except (OSError, SyncError) as e:
        # role-defaults.yaml is a soft hint source for the mindmap only — a
        # missing/unreadable file (OSError) or malformed YAML (SyncError, see
        # io.py::_load_yaml_or_json) just falls back to the generic tier.
        _logger.debug("role-defaults load failed: %s: %s", type(e).__name__, e)
        return {}
    roles = data.get("roles", {}) if isinstance(data, dict) else {}
    return roles if isinstance(roles, dict) else {}


def _infer_tier(role: str, roles_cfg: dict) -> str:
    """Inferiere workflow_tier aus den bereits geladenen role-defaults.

    Ohne geladene Konfiguration (leeres ``roles_cfg``) wird
    ``config/role-defaults.yaml`` nachgeladen; unerwartete Fehler propagieren.
    """
    role_cfg = roles_cfg.get(role) if isinstance(roles_cfg, dict) else None
    if not isinstance(role_cfg, dict) and not roles_cfg:
        agent_meta_root = Path(__file__).resolve().parent.parent.parent
        defaults_path = agent_meta_root / "config" / "role-defaults.yaml"
        try:
            data, _ = _load_yaml_or_json(defaults_path)
        except (OSError, SyncError) as e:
            _logger.debug(
                "workflow_tier inference failed for role=%s: %s: %s",
                role, type(e).__name__, e,
            )
            return "optional"
        roles = data.get("roles", {}) if isinstance(data, dict) else {}
        role_cfg = roles.get(role) if isinstance(roles, dict) else None
    if isinstance(role_cfg, dict):
        return role_cfg.get("workflow_tier", "optional")
    return "optional"


def _mermaid_id(value: object) -> str:
    """Reduce *value* to a Mermaid-safe node id (``[A-Za-z0-9_-]`` only).

    Every character outside that alphabet is replaced one-for-one, so a role
    name with a line break, ``%%``, ``[``/``]`` or a quote can never terminate
    the id or start a second statement (Issue #1593/#1594, review F-1).
    """
    text = _MERMAID_ID_UNSAFE_RE.sub("_", str(value))
    return text or "node"


def _mermaid_ids(roles: Sequence[str]) -> dict[str, str]:
    """Map every role to a **unique** Mermaid id (sanitizing can collide).

    ``"a b"`` and ``"a_b"`` both reduce to ``a_b``; the second gets a numeric
    suffix so two distinct nodes never merge into one.
    """
    ids: dict[str, str] = {}
    used: set[str] = set()
    for role in roles:
        base = _mermaid_id(role)
        candidate = base
        suffix = 2
        while candidate in used:
            candidate = f"{base}_{suffix}"
            suffix += 1
        used.add(candidate)
        ids[role] = candidate
    return ids


def _mermaid_label(value: object) -> str:
    """Reduce *value* to a single-line, quoted-label-safe Mermaid label.

    ``%`` starts a Mermaid directive/comment, ``"`` closes the quoted label,
    ``\\`` escapes the closing quote and CR/LF end the line — all removed.
    The remainder is emitted only inside ``id["..."]``.
    """
    return _MERMAID_LABEL_UNSAFE_RE.sub(" ", str(value)).strip()


def _one_line(value: object) -> str:
    """Collapse CR/LF so a value cannot start a new Markdown line/heading."""
    return str(value).replace("\r", " ").replace("\n", " ").strip()


def render_mermaid_mindmap(agents: dict) -> str:
    """Rendere Mermaid mindmap-Diagramm als Markdown."""
    lines = [
        "# Agenten-Übersicht",
        "",
        "> Automatisch generiert von agent-meta. Nicht manuell bearbeiten.",
        "",
        "```mermaid",
        "mindmap",
    ]

    root = agents.get("orchestrator")
    if root:
        lines.append('  root((orchestrator))')
        for child_role in root.get("children", []):
            child = agents.get(child_role)
            if child:
                tier = child.get("tier", "optional")
                icon = _TIER_ICONS.get(tier, "⚪")
                # Mindmap lines are indentation-based: a line break or a `%%`
                # in the role name would restructure/instruct the diagram.
                lines.append(f'    {icon} {_mermaid_label(child_role) or "agent"}')
                for grandchild_role in child.get("children", []):
                    if grandchild_role in agents:
                        lines.append(
                            f'      {_mermaid_label(grandchild_role) or "agent"}'
                        )

    lines.extend([
        "```",
        "",
        "## Legende",
        "",
        "| Symbol | Bedeutung |",
        "|--------|-----------|",
        "| 🔴 | required — Kern-Workflow |",
        "| 🔵 | recommended — Standard-Qualität |",
        "| ⚪ | optional — Bei Bedarf |",
        "",
        "## Agenten-Details",
        "",
    ])

    for role, agent in sorted(agents.items()):
        lines.append(f"### {_one_line(role) or 'agent'}")
        # Every detail value is one-lined: a role/tier/model string is read from
        # the template frontmatter and may carry a newline that would start a
        # Markdown line (heading, list item) in the generated file (N-2).
        lines.append(f"- **Tier:** {_one_line(agent.get('tier', '-'))}")
        desc = agent.get('description', '-')
        lines.append(f"- **Beschreibung:** {_one_line(desc)}")
        models_by_provider = agent.get("models_by_provider", {})
        if models_by_provider:
            unique = set(models_by_provider.values())
            if len(unique) == 1:
                lines.append(f"- **Model:** {_one_line(next(iter(unique)))}")
            else:
                parts = [
                    f"{_one_line(p)}: {_one_line(m)}"
                    for p, m in models_by_provider.items()
                ]
                lines.append(f"- **Model:** {', '.join(parts)}")
        else:
            model = _one_line(agent.get('model', ''))
            lines.append(f"- **Model:** {model if model else 'inherited'}")
        if agent.get("children"):
            lines.append(
                f"- **Delegiert an:** {', '.join(_one_line(c) for c in agent['children'])}"
            )
        lines.append("")

    return "\n".join(lines)


def render_mermaid_graph_td(agents: dict) -> str:
    """Rendere Mermaid graph TD als Fallback (Werte nur über die Reducer).

    Node ids and labels are built by :func:`_mermaid_id` / :func:`_mermaid_label`
    and node text is emitted only as ``id["label"]``. ``classDef``/``class``
    lines use ids, never raw role text (Issue #1593/#1594, review F-1).
    """
    ids = _mermaid_ids(list(agents))
    lines = [
        "```mermaid",
        "graph TD",
    ]

    # Nodes (sanitized id + quoted label) — declared once, before any edge.
    for role in agents:
        label = _mermaid_label(role) or ids[role]
        lines.append(f'    {ids[role]}["{label}"]')

    # Edges
    lines.append("")
    for role, agent in agents.items():
        for child_role in agent.get("children", []):
            if child_role in agents:
                lines.append(f"    {ids[role]} --> {ids[child_role]}")

    # Class definitions
    lines.append("")
    for tier, color in _TIER_COLORS.items():
        lines.append(
            f'    classDef {tier} fill:{color},stroke:#fff,stroke-width:2px,color:#fff'
        )

    # Assign classes
    class_lines = []
    for tier in _TIER_COLORS:
        roles_in_tier = [ids[r] for r, a in agents.items() if a.get("tier") == tier]
        if roles_in_tier:
            class_lines.append(f"    class {','.join(roles_in_tier)} {tier}")
    lines.extend(class_lines)

    lines.append("```")
    return "\n".join(lines)


def _esc(value: object) -> str:
    """HTML-escape *value* for element text and quoted-attribute context.

    Every value that reaches the generated page goes through here (Issue #1593:
    ``render_interactive_html`` interpolated role names, descriptions, models
    and delegation targets unescaped, so a template holding markup rendered as
    live HTML in ``docs/agent-graph.html``). ``quote=True`` also escapes
    ``"``/``'`` so the same helper is safe inside ``id``/``href``/``data-*``
    attributes.
    """
    return html.escape(str(value), quote=True)


# ---------------------------------------------------------------------------
# Self-hosted front-end assets (no CDN for generated viz pages)
# ---------------------------------------------------------------------------
#: Repository-relative directory holding the pinned, vendored builds.
#: It is the single source of truth: the generators only know the file names
#: from ``manifest.json``, so re-pinning never means editing a URL.
VIZ_ASSET_REL_DIR = Path("docs") / "ui" / "vendor"
VIZ_ASSET_MANIFEST = "manifest.json"
#: Human-readable provenance and licence notice that ships with the builds.
VIZ_ASSET_NOTICE = "NOTICE.txt"
#: Metadata copied beside every generated page in addition to the builds. The
#: manifest keeps the re-pinning facts with the shipped bytes; the notice is
#: the licence attribution the upstream projects require. Shipping the bytes
#: without them would be a compliance defect, so both are mandatory.
VIZ_ASSET_METADATA = (VIZ_ASSET_MANIFEST, VIZ_ASSET_NOTICE)
#: URL prefix used by the generated pages. The assets are written *beside* the
#: generated page, so the same relative URL works for a file opened from disk
#: and for the page served by ``viz-report.py`` (which aliases ``/vendor/``).
VIZ_ASSET_URL_PREFIX = "vendor"


def viz_asset_source(agent_meta_root: Path | None = None) -> Path:
    """Return the directory that holds the vendored builds.

    ``agent_meta_root`` wins when it carries a manifest (submodule layout),
    otherwise the checkout holding this module is used (self-hosting).
    """
    if agent_meta_root is not None:
        candidate = Path(agent_meta_root) / VIZ_ASSET_REL_DIR
        if (candidate / VIZ_ASSET_MANIFEST).is_file():
            return candidate
    return Path(__file__).resolve().parents[2] / VIZ_ASSET_REL_DIR


def load_viz_assets(source_dir: Path | None = None) -> list[dict]:
    """Load the vendored-asset manifest; raise :class:`SyncError` if absent.

    Failing loud is deliberate: a page without its scripts renders an empty
    graph, which looks like a styling bug instead of a missing asset.
    """
    root = Path(source_dir) if source_dir is not None else viz_asset_source()
    manifest_path = root / VIZ_ASSET_MANIFEST
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise SyncError(f"vendored viz assets missing: {manifest_path} ({exc})") from exc
    except json.JSONDecodeError as exc:
        raise SyncError(f"invalid viz asset manifest {manifest_path}: {exc}") from exc
    entries = data.get("assets") if isinstance(data, dict) else None
    assets = [
        entry for entry in entries or []
        if isinstance(entry, dict) and entry.get("name") and entry.get("file")
    ]
    if not assets:
        raise SyncError(f"{manifest_path} lists no assets")
    return assets


def viz_asset(assets: Sequence[dict], name: str) -> dict:
    """Return the manifest entry called *name* (KeyError-free, loud on drift)."""
    for entry in assets:
        if entry.get("name") == name:
            return entry
    raise SyncError(f"viz asset {name!r} is not listed in {VIZ_ASSET_MANIFEST}")


def viz_asset_url(asset: dict) -> str:
    """Relative URL of a vendored asset, e.g. ``vendor/d3-7.9.0.min.js``."""
    return f"{VIZ_ASSET_URL_PREFIX}/{asset['file']}"


def copy_viz_assets(
    target_dir: Path,
    source_dir: Path | None = None,
    log: SyncLog | None = None,
) -> list[Path]:
    """Copy the vendored builds and their metadata into *target_dir*.

    The generated pages reference ``vendor/<file>`` relatively, so the assets
    have to live next to the page. ``manifest.json`` (re-pinning facts) and
    ``NOTICE.txt`` (licence attribution) are copied too: the shipped bytes are
    only auditable and compliant together with them. A source file that is
    already the target (generating into the vendored directory itself) is left
    untouched. Returns the written paths.
    """
    root = Path(source_dir) if source_dir is not None else viz_asset_source()
    target = Path(target_dir)
    names = [asset["file"] for asset in load_viz_assets(root)]
    names.extend(VIZ_ASSET_METADATA)
    # Check everything before copying anything: a page whose vendor directory
    # is half-filled is the failure mode this helper exists to prevent.
    missing = [name for name in names if not (root / name).is_file()]
    if missing:
        raise SyncError(
            f"vendored viz file(s) missing in {root}: {', '.join(missing)} "
            f"(builds and {VIZ_ASSET_NOTICE} must ship together)"
        )
    target.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name in names:
        src = root / name
        dst = target / name
        if dst.resolve() != src.resolve():
            shutil.copy2(src, dst)
        written.append(dst)
    if log is not None:
        log.note("viz", f"{len(written)} vendored asset file(s) -> {target}")
    return written


def inline_script_hash(body: str) -> str:
    """Return the CSP source expression for an inline ``<script>`` body."""
    digest = hashlib.sha256(body.encode("utf-8")).digest()
    return "'sha256-" + base64.b64encode(digest).decode("ascii") + "'"


def csp_for_inline_scripts(bodies: Sequence[str]) -> str:
    """Build a self-only CSP that allow-lists *bodies* by hash.

    ``script-src`` keeps ``'self'`` (the vendored files) plus the hashes of the
    inline blocks, so neither ``'unsafe-inline'`` nor an external origin is
    needed. The directive order is the reviewed one the UI tests pin.
    """
    script_src = " ".join(["'self'", *(inline_script_hash(body) for body in bodies)])
    directives = [
        "default-src 'none'",
        f"script-src {script_src}",
        "style-src 'self' 'unsafe-inline'",  # inline <style> block + style attributes
        "img-src 'self' data:",
        "font-src 'self'",
        "connect-src 'self'",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'none'",
    ]
    return "; ".join(directives)


#: Inline bootstrap of the generated interactive page: Mermaid initialisation
#: plus one delegated click listener. It is a module constant rather than a
#: local so the checked-in ``docs/ui/agent-graph.html`` — which embeds this text
#: verbatim — is pinned to the generator by a test instead of drifting from it.
INTERACTIVE_PAGE_SCRIPT = """
        mermaid.initialize({
            startOnLoad: true,
            theme: 'dark',
            securityLevel: 'strict',
            flowchart: { useMaxWidth: true, htmlLabels: false, curve: 'basis' }
        });

        function scrollToAgent(id) {
            const el = document.getElementById(id);
            if (el) {
                el.scrollIntoView({ behavior: 'smooth', block: 'center' });
                el.style.boxShadow = '0 0 20px rgba(77, 171, 247, 0.5)';
                setTimeout(() => el.style.boxShadow = '', 1500);
            }
        }

        // One delegated listener instead of generated inline onclick
        // handlers: the target name is read from the data attribute (already
        // attribute-escaped) and never becomes JavaScript source (#1593).
        document.addEventListener('click', (event) => {
            const link = event.target.closest('[data-agent-target]');
            if (!link) return;
            event.preventDefault();
            const target = link.dataset.agentTarget;
            scrollToAgent(target);
            history.replaceState(null, '', '#' + encodeURIComponent(target));
        });
    """


def render_interactive_html(
    agents: dict, config: dict, assets: Sequence[dict] | None = None
) -> str:
    """Rendere interaktives HTML mit eingebettetem Mermaid.

    Mermaid is loaded from the vendored build next to the page (no CDN), and the
    page carries a CSP whose ``script-src`` is ``'self'`` plus the hash of its
    single inline block.
    """
    assets = list(assets) if assets is not None else load_viz_assets()
    mermaid_url = viz_asset_url(viz_asset(assets, "mermaid"))
    mermaid_src = render_mermaid_graph_td(agents)
    # Strip markdown code fences
    mermaid_code = mermaid_src.replace("```mermaid\n", "").replace("\n```", "")

    agent_cards = []
    for role, agent in sorted(agents.items()):
        tier = agent.get("tier", "optional")
        card_class = f"tier-{tier}"
        icon = _TIER_ICONS.get(tier, "⚪")
        desc = agent.get("description", "")
        model = agent.get("model", "")
        models_by_provider = agent.get("models_by_provider", {})
        memory = agent.get("memory", "")
        children = agent.get("children", [])

        children_html = ""
        if children:
            children_links = ", ".join(
                f'<a href="#{_esc(c)}" data-agent-target="{_esc(c)}">{_esc(c)}</a>'
                for c in children if c in agents
            )
            children_html = f'<div class="children"><strong>Delegiert an:</strong> {children_links}</div>'

        if models_by_provider:
            unique = set(models_by_provider.values())
            if len(unique) == 1:
                model_display = _esc(next(iter(unique)))
            else:
                model_display = "<br>".join(
                    f"<span>{_esc(p)}: {_esc(m)}</span>"
                    for p, m in models_by_provider.items()
                )
        else:
            model_display = _esc(model) if model else 'inherited'

        agent_cards.append(f"""
        <div class="agent-card {_esc(card_class)}" id="{_esc(role)}">
            <div class="agent-header">
                <span class="tier-icon">{icon}</span>
                <h3>{_esc(role)}</h3>
                <span class="tier-badge">{_esc(tier)}</span>
            </div>
            <p class="description">{_esc(desc)}</p>
            <div class="meta">
                <span><strong>Model:</strong> {model_display}</span>
                <span><strong>Memory:</strong> {_esc(memory) if memory else '-'}</span>
            </div>
            {children_html}
        </div>
        """)

    # The Mermaid source is HTML text content: escaping it keeps a template
    # value from closing the <div> early and starting a new element/script
    # (Issue #1593). Mermaid's own strict securityLevel is the second layer.
    mermaid_html = _esc(mermaid_code)

    # One inline block: Mermaid bootstrap plus the delegated click listener.
    # It is hashed into the CSP instead of allowing 'unsafe-inline' (#1593).
    page_script = INTERACTIVE_PAGE_SCRIPT
    csp = csp_for_inline_scripts([page_script])

    return f"""<!DOCTYPE html>
<html lang="de">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta http-equiv="Content-Security-Policy" content="{csp}">
    <title>🤖 agent-meta — Agenten-Visualisierung</title>
    <script src="{mermaid_url}"></script>
    <style>
        :root {{
            --bg: #0f0f23;
            --surface: #1a1a2e;
            --surface-hover: #16213e;
            --text: #eaeaea;
            --text-muted: #a0a0a0;
            --border: #2a2a4a;
            --required: #e03131;
            --recommended: #1971c2;
            --optional: #868e96;
        }}
        * {{ box-sizing: border-box; margin: 0; padding: 0; }}
        body {{
            background: var(--bg);
            color: var(--text);
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            line-height: 1.6;
        }}
        .container {{ max-width: 1400px; margin: 0 auto; padding: 20px; }}
        header {{
            text-align: center;
            padding: 30px 0;
            border-bottom: 2px solid var(--border);
            margin-bottom: 30px;
        }}
        header h1 {{ font-size: 2rem; margin-bottom: 10px; }}
        header p {{ color: var(--text-muted); }}
        .main-grid {{
            display: grid;
            grid-template-columns: 1fr 400px;
            gap: 30px;
        }}
        @media (max-width: 1000px) {{
            .main-grid {{ grid-template-columns: 1fr; }}
        }}
        .graph-container {{
            background: var(--surface);
            border-radius: 12px;
            padding: 20px;
            border: 1px solid var(--border);
        }}
        .graph-container h2 {{ margin-bottom: 15px; font-size: 1.3rem; }}
        .mermaid {{
            background: var(--bg);
            border-radius: 8px;
            padding: 15px;
            overflow: auto;
        }}
        .legend {{
            margin-top: 20px;
            padding: 15px;
            background: var(--surface-hover);
            border-radius: 8px;
            display: flex;
            gap: 20px;
            flex-wrap: wrap;
        }}
        .legend-item {{ display: flex; align-items: center; gap: 8px; }}
        .dot {{
            width: 14px; height: 14px; border-radius: 50%;
            display: inline-block;
        }}
        .dot.required {{ background: var(--required); }}
        .dot.recommended {{ background: var(--recommended); }}
        .dot.optional {{ background: var(--optional); }}
        .sidebar {{ display: flex; flex-direction: column; gap: 20px; }}
        .agent-card {{
            background: var(--surface);
            border-radius: 12px;
            padding: 20px;
            border-left: 4px solid var(--optional);
            transition: transform 0.2s, box-shadow 0.2s;
        }}
        .agent-card:hover {{
            transform: translateY(-2px);
            box-shadow: 0 4px 20px rgba(0,0,0,0.3);
        }}
        .agent-card.tier-required {{ border-left-color: var(--required); }}
        .agent-card.tier-recommended {{ border-left-color: var(--recommended); }}
        .agent-card.tier-optional {{ border-left-color: var(--optional); }}
        .agent-header {{
            display: flex;
            align-items: center;
            gap: 10px;
            margin-bottom: 10px;
        }}
        .agent-header h3 {{ flex: 1; }}
        .tier-icon {{ font-size: 1.2rem; }}
        .tier-badge {{
            font-size: 0.75rem;
            text-transform: uppercase;
            padding: 3px 8px;
            border-radius: 4px;
            background: rgba(255,255,255,0.1);
        }}
        .description {{ color: var(--text-muted); margin-bottom: 10px; font-size: 0.95rem; }}
        .meta {{
            display: flex;
            gap: 15px;
            font-size: 0.85rem;
            color: var(--text-muted);
            margin-bottom: 10px;
        }}
        .children {{ font-size: 0.85rem; }}
        .children a {{
            color: var(--recommended);
            text-decoration: none;
        }}
        .children a:hover {{ text-decoration: underline; }}
        footer {{
            text-align: center;
            padding: 30px;
            color: var(--text-muted);
            font-size: 0.85rem;
            border-top: 1px solid var(--border);
            margin-top: 30px;
        }}
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>🤖 agent-meta — Agenten-Visualisierung</h1>
            <p>Interaktive Übersicht aller Agenten und ihrer Beziehungen</p>
        </header>
        <div class="main-grid">
            <div class="graph-container">
                <h2>🕸️ Delegations-Graph</h2>
                <div class="mermaid">
{mermaid_html}
                </div>
                <div class="legend">
                    <div class="legend-item">
                        <span class="dot required"></span>
                        <span>required — Kern-Workflow</span>
                    </div>
                    <div class="legend-item">
                        <span class="dot recommended"></span>
                        <span>recommended — Standard-Qualität</span>
                    </div>
                    <div class="legend-item">
                        <span class="dot optional"></span>
                        <span>optional — Bei Bedarf</span>
                    </div>
                </div>
            </div>
            <div class="sidebar">
                <h2>📋 Agenten-Details</h2>
{''.join(agent_cards)}
            </div>
        </div>
        <footer>
            Generiert von agent-meta — <a href="agent-mindmap.md">Markdown-Version</a>
        </footer>
    </div>
    <script>{page_script}</script>
</body>
</html>
"""


def generate_viz(agent_meta_root: Path, project_root: Path, config: dict, log: SyncLog, dry_run: bool):
    """Generiere alle Visualisierungs-Artefakte."""
    viz_cfg = config.get("viz", {})
    if not viz_cfg.get("enabled", False):
        return

    log.note("viz", "generiere Agenten-Visualisierung...")

    # 1. Hierarchie aufbauen (mit Provider-Config für korrekte Model-Auflösung)
    provider_config = load_providers_config(agent_meta_root)
    agents = build_agent_hierarchy(agent_meta_root, project_root, config, provider_config)
    log.note("viz", f"{len(agents)} Agenten gefunden")

    # 2. Output-Pfade bestimmen
    output_dir = project_root / viz_cfg.get("output_dir", "docs")
    output_dir.mkdir(parents=True, exist_ok=True)

    # 3. Mermaid-Markdown
    md_path = output_dir / "agent-mindmap.md"
    mermaid_md = render_mermaid_mindmap(agents)
    if not dry_run:
        write_checked(md_path, mermaid_md, log=log, rel_label="agent-mindmap.md")
    else:
        log.note("viz", f"would write: {md_path}")

    # 4. Interaktives HTML (Mermaid self-hosted, no CDN)
    asset_source = viz_asset_source(agent_meta_root)
    assets = load_viz_assets(asset_source)
    html_path = output_dir / "agent-graph.html"
    html = render_interactive_html(agents, config, assets)
    if not dry_run:
        # The page references ``vendor/<file>`` relative to itself.
        copy_viz_assets(output_dir / VIZ_ASSET_URL_PREFIX, asset_source, log=log)
        write_checked(html_path, html, log=log, rel_label="agent-graph.html")
    else:
        log.note("viz", f"would copy: {len(assets) + len(VIZ_ASSET_METADATA)} "
                        f"vendored file(s) -> {output_dir / VIZ_ASSET_URL_PREFIX}")
        log.note("viz", f"would write: {html_path}")

    log.note("viz", f"generiert: {md_path.name}, {html_path.name}")


# ---------------------------------------------------------------------------
# Dynamischer Modus: Event-Log-Management
# ---------------------------------------------------------------------------

VIZ_DIR = ".meta-viz"
EVENT_LOG = "events.jsonl"
SESSION_TIMEOUT_MIN = 5  # Konfigurierbar über project.yaml
#: A lockfile older than this is considered abandoned by a crashed writer (D4).
LOCK_STALE_SECONDS = 30
#: Size cap for the legacy event log; above it the file is archived (D5).
#: Constants instead of config keys on purpose (R1/Q5).
LEGACY_MAX_BYTES = 10 * 1024 * 1024
#: Sub-directory of the viz dir that holds rotated event logs (D5). Kept out
#: of the main directory so ``list_sessions``' ``events-*.jsonl`` glob never
#: mistakes an archive for a session.
ARCHIVE_DIRNAME = "archive"

#: Allowed values for ``viz.event_source`` (spec #1479, D1).
EVENT_SOURCES = ("hook", "mcp", "none")
#: Documented default; keeps today's behaviour byte-identical (spec D4).
DEFAULT_EVENT_SOURCE = "hook"


def parse_event_source(value: object, log: SyncLog | None = None) -> str:
    """Return a valid event source; absent -> DEFAULT_EVENT_SOURCE.

    Lenient by design (mirrors the schema-warn path in config.py): a non-str
    or unknown value warns once (when ``log`` is given) and yields the
    default. Never raises. The hard rejection lives in
    :func:`validate_event_source` (#1479).
    """
    if isinstance(value, str) and value in EVENT_SOURCES:
        return value
    if value is not None and log is not None:
        log.warning(
            f"viz.event_source: invalid value {value!r} — allowed values are "
            f"{', '.join(EVENT_SOURCES)}; using default {DEFAULT_EVENT_SOURCE!r}"
        )
    return DEFAULT_EVENT_SOURCE


def viz_log_required(config: dict) -> bool:
    """Whether the ``viz-log`` hook is supposed to be registered at all.

    Single source of truth shared by ``hooks.sync_hooks`` and the
    ``hooks.enabled-but-not-registered`` consistency check
    (``lib/consistency/hook_drift.py``) — spec #1479, Rev. 1.5, AC-1479.6(b).
    True only when viz is enabled, ``mode`` is dynamic/full and
    ``event_source`` is ``hook``; no provider name is involved.
    """
    viz_cfg = config.get("viz")
    if not isinstance(viz_cfg, dict):
        viz_cfg = {}
    return (viz_cfg.get("enabled") is True
            and viz_cfg.get("mode") in ("dynamic", "full")
            and parse_event_source(viz_cfg.get("event_source")) == "hook")


def validate_event_source(config: dict) -> list[tuple[str, str]]:
    """Return ``[("ERROR"|"WARNING", message)]`` for ``--validate``/``--check``.

    ERROR: value not in EVENT_SOURCES (message names the key and all allowed
    values). WARNING: ``event_source == "none"`` while viz is enabled and
    ``mode in ("dynamic", "full")`` — a valid but contradictory config
    (AC-1479.13). Empty list when the config is fine.
    """
    viz_cfg = config.get("viz")
    if not isinstance(viz_cfg, dict):
        return []
    findings: list[tuple[str, str]] = []
    if "event_source" in viz_cfg and viz_cfg.get("event_source") not in EVENT_SOURCES:
        findings.append((
            "ERROR",
            (
                f"viz.event_source: invalid value {viz_cfg.get('event_source')!r} — "
                f"allowed values are {', '.join(EVENT_SOURCES)}"
            ),
        ))
    mode = viz_cfg.get("mode")
    if (viz_cfg.get("event_source") == "none"
            and viz_cfg.get("enabled") is True
            and mode in ("dynamic", "full")):
        findings.append((
            "WARNING",
            (
                "viz.event_source: 'none' disables event capture, but viz.enabled is "
                f"true and viz.mode is {mode!r} — nothing will feed the dashboard"
            ),
        ))
    return findings


def resolve_event_source(
    config: dict,
    *,
    providers_with_hooks: Sequence[str],
    all_providers: Sequence[str],
    mcp_server_active: bool,
) -> dict:
    """Pure: build the resolved-source payload (no I/O, no clock).

    Hook availability comes exclusively from the passed provider sets (the
    caller uses ``provider_hooks_supported``) — no provider names here
    (AC-1479.15). ``mcp_server_active`` is informational only and never flips
    ``degraded`` (D2).
    """
    viz_cfg = config.get("viz")
    if not isinstance(viz_cfg, dict):
        viz_cfg = {}
    configured = parse_event_source(viz_cfg.get("event_source"))
    viz_enabled = viz_cfg.get("enabled") is True
    viz_mode = viz_cfg.get("mode", "off")
    mode_active = viz_mode in ("dynamic", "full")

    ordered_all = list(dict.fromkeys(all_providers))
    with_hooks = set(providers_with_hooks)
    hook_providers = [p for p in ordered_all if p in with_hooks]
    hook_missing_providers = [p for p in ordered_all if p not in with_hooks]

    # Capability truth (spec Rev 1.5): the hook is only "deployed" when the
    # viz mode is active and a hook-capable provider is present.
    hook_deployed = (configured == "hook" and viz_enabled and mode_active
                     and bool(hook_providers))
    degraded = (viz_enabled and mode_active and configured == "hook"
                and not hook_providers)

    if not viz_enabled:
        effective, reason = "none", "viz-disabled"
    elif not mode_active:
        # `viz.mode` is a real column of the derivation (spec Rev 1.4): without
        # dynamic/full neither the hook nor the prompt block is active, so a
        # "hook" capability claim would be false — and nothing is degraded.
        effective, reason = "none", "viz-mode-inactive"
    elif configured == "hook":
        if hook_providers:
            effective, reason = "hook", None
        else:
            effective, reason = "mcp", "provider-without-hook-protocol"
    elif configured == "mcp":
        effective = "mcp"
        reason = None if mcp_server_active else "mcp-server-inactive"
    else:  # configured == "none"
        effective, reason = "none", None

    return {
        "schema_version": 1,
        "configured": configured,
        "effective": effective,
        "degraded": degraded,
        "hook_deployed": hook_deployed,
        "reason": reason,
        "viz_enabled": viz_enabled,
        "viz_mode": viz_mode,
        "hook_providers": hook_providers,
        "hook_missing_providers": hook_missing_providers,
        "mcp_server_active": bool(mcp_server_active),
    }


VIZ_SOURCE_FILENAME = "viz-source.json"


def write_event_source(
    project_root: Path,
    agent_meta_root: Path,
    config: dict,
    *,
    log: SyncLog,
    dry_run: bool,
    provider_config: dict,
    active_providers: Sequence[str],
) -> dict | None:
    """Resolve and persist ``<viz-dir>/viz-source.json``; returns the payload.

    Returns None (and writes nothing) when ``viz.enabled is not True`` and the
    file does not exist yet (D7). Writes through ``io.write_checked`` so the
    dry-run overlay, the #752 rule and atomic writes apply unchanged. Emits
    the visible status note for ``none`` and degraded states (AC-1479.5).
    """
    viz_cfg = config.get("viz")
    if not isinstance(viz_cfg, dict):
        viz_cfg = {}
    # Same directory as every event-log writer: they all resolve through
    # get_viz_dir() (a custom `viz.event_log` is not honoured today).
    target = get_viz_dir(project_root) / VIZ_SOURCE_FILENAME
    if viz_cfg.get("enabled") is not True and not target.exists():
        return None

    with_hooks = [
        p for p in active_providers
        if provider_hooks_supported((provider_config or {}).get(p, {}))
    ]
    try:
        from .registry_query import resolve_active_mcp_servers

        mcp_server_active = "viz-logger" in resolve_active_mcp_servers(
            config, agent_meta_root, project_root)
    except Exception:  # noqa: BLE001 - informational only, never gates (D2)
        mcp_server_active = False

    payload = resolve_event_source(
        config,
        providers_with_hooks=with_hooks,
        all_providers=list(active_providers),
        mcp_server_active=mcp_server_active,
    )

    try:
        rel_label = str(target.relative_to(project_root))
    except ValueError:
        rel_label = str(target)

    if payload["configured"] == "none":
        log.note("viz.event_source", "event_source: none — viz event capture disabled")
    elif payload["degraded"]:
        log.note(
            "viz.event_source",
            "event_source: hook is degraded (provider-without-hook-protocol) — "
            "no active provider with a verified hook_protocol; events only via "
            "log_viz_event/CLI",
        )

    content = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    changed = write_checked(
        target, content, log=log, rel_label=rel_label, dry_run=dry_run,
        allow_secrets=True, config=config)
    if changed:
        log.action(
            "WRITE", rel_label,
            f"viz.event_source {payload['configured']} -> {payload['effective']}")
    elif not dry_run:
        log.note_unchanged(rel_label)
    return payload


def read_event_source(project_root: Path) -> dict | None:
    """Tolerant reader for viz-report.py: missing/corrupt -> None (no raise).

    # PR-2 seam: consumed by viz-report.py
    """
    path = get_viz_dir(project_root) / VIZ_SOURCE_FILENAME
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        return None
    return data


def get_viz_dir(project_root: Path) -> Path:
    """Gibt das Viz-Verzeichnis zurück."""
    return project_root / VIZ_DIR


_SESSION_ID_UNSAFE_RE = re.compile(r"[^A-Za-z0-9._-]+")
MAX_SESSION_ID_CHARS = 64


def _safe_session_component(session_id: str) -> str:
    """Reduce a session id to path-safe filename component."""
    text = _SESSION_ID_UNSAFE_RE.sub("_", str(session_id))
    text = text.replace("..", "_").strip("._")[:MAX_SESSION_ID_CHARS]
    return text or "unnamed"


def get_event_log_path(project_root: Path, session_id: str | None = None) -> Path:
    """Gibt den Pfad zur Event-Log-Datei zurück.

    Wenn session_id gegeben: .meta-viz/events-<session_id>.jsonl
    Sonst: .meta-viz/events.jsonl (Legacy)
    """
    viz_dir = get_viz_dir(project_root)
    if session_id:
        safe_id = _safe_session_component(session_id)
        return viz_dir / f"events-{safe_id}.jsonl"
    return viz_dir / EVENT_LOG


def rotate_legacy_event_log(
    project_root: Path,
    *,
    max_bytes: int = LEGACY_MAX_BYTES,
    log: SyncLog | None = None,
    dry_run: bool = False,
) -> Path | None:
    """Move an oversized events.jsonl into archive/; return the archive path.

    No-op (None) below the cap or when the file is absent. ``dry_run`` reports
    the action without writing. Called by append_event() under the lock and by
    the sync cleanup stage. ``os.replace`` is attempted once plus exactly one
    retry; after that the file stays untouched (no throw, no data loss).
    """
    path = get_event_log_path(project_root)
    try:
        if path.stat().st_size <= max_bytes:
            return None
    except OSError:
        return None

    target = (get_viz_dir(project_root) / ARCHIVE_DIRNAME
              / f"{path.name}.{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}")
    if dry_run:
        if log:
            log.note("viz-rotate", f"geplant: {target.name}")
        return target

    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        if log:
            log.warning(f"viz-rotate: {exc}")
        return None

    for attempt in range(2):
        try:
            os.replace(path, target)
            if log:
                log.note("viz-rotate", f"archiviert: {target.name}")
            return target
        except OSError as exc:
            if attempt == 1:
                if log:
                    log.warning(f"viz-rotate: {path.name} nicht archiviert: {exc}")
                return None
    return None


def _acquire_lock(lockfile: Path) -> bool:
    """Acquire the cross-process lockfile, expiring stale locks (D4).

    A crashed writer leaves the lockfile behind; a lock older than
    LOCK_STALE_SECONDS is removed only after a re-stat confirmed its mtime
    did not change (R2: two holders must never both unlink). Returns True when
    the lock is held, False after all attempts were exhausted.
    """
    retries = 10
    delay = 0.1
    for _attempt in range(retries):
        try:
            fd = os.open(str(lockfile), os.O_CREAT | os.O_EXCL | os.O_RDWR)
            os.close(fd)
            return True
        except FileExistsError:
            try:
                mtime = lockfile.stat().st_mtime
            except OSError:
                continue  # lock vanished between open and stat: retry at once
            if time.time() - mtime > LOCK_STALE_SECONDS:
                try:
                    if lockfile.stat().st_mtime == mtime:
                        lockfile.unlink()
                        continue  # expired: retry at once
                except OSError:
                    pass
            time.sleep(delay)
    return False


def _append_without_lock(path: Path, line: str) -> bool:
    """Append one line lock-free via ``O_APPEND`` (POSIX-atomic below PIPE_BUF).

    Only used after the lockfile retries were exhausted; a single
    ``os.write`` keeps the line from interleaving with other writers. If a
    lock-holding writer rotates the log between open and write, the write
    lands in the archived inode; the inode check detects that and retries
    once against the fresh active file so the event is not lost.
    """
    data = line.encode("utf-8")
    for _attempt in range(2):
        try:
            fd = os.open(str(path), os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o644)
        except OSError:
            return False
        try:
            os.write(fd, data)
            try:
                written_ino = os.fstat(fd).st_ino
            except OSError:
                return False
        finally:
            os.close(fd)
        try:
            if os.stat(str(path)).st_ino == written_ino:
                return True
        except OSError:
            pass
        # Rotated/unlinked between open and write: fall through and retry once
        # against the current path.
    return False


def append_event(
    project_root: Path,
    event: dict,
    *,
    session_id: str | None = None,
    log: SyncLog | None = None,
) -> bool:
    """Append one event through the single writer. Never raises.

    Sets ``ts`` if missing, resolves the target via get_event_log_path() and
    serializes under the cross-process lockfile (O_EXCL; locks older than
    LOCK_STALE_SECONDS are expired). When the lock stays busy, the event is
    appended lock-free via ``O_APPEND`` with exactly one loud warning instead
    of being lost. ``O_APPEND`` line atomicity holds on POSIX for lines below
    ``PIPE_BUF``; the Windows boundary is not guaranteed, which is why the
    multi-process test is POSIX-only (AC-1267.6).
    Returns True iff the line was written. Error path: one warning through
    ``log`` and one stderr warning (mirroring viz-logger.py), then False.
    """
    event = dict(event)
    event.setdefault("ts", datetime.now(timezone.utc).isoformat())
    event_path = get_event_log_path(project_root, session_id)
    lockfile = event_path.with_suffix(".lock")

    try:
        event_path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(event, ensure_ascii=False) + "\n"
        with viz_lock:
            if _acquire_lock(lockfile):
                try:
                    # Rotate under the same lock; an explicit max_bytes pass
                    # keeps a monkeypatched module constant effective.
                    rotate_legacy_event_log(
                        project_root, max_bytes=LEGACY_MAX_BYTES, log=log)
                    with open(event_path, "a", encoding="utf-8") as f:
                        f.write(line)
                    return True
                except PermissionError:
                    pass
                finally:
                    try:
                        os.remove(lockfile)
                    except OSError:
                        pass
            elif _append_without_lock(event_path, line):
                print(
                    "Warnung: Lock blockiert, Event ohne Lock geschrieben (O_APPEND).",
                    file=sys.stderr,
                )
                return True
        raise OSError(f"Lockfile {lockfile} nach 10 Versuchen belegt")
    except Exception as exc:  # noqa: BLE001 -- fail-open: the writer never raises
        if log:
            log.warning(f"viz-event: konnte nicht schreiben: {exc}")
        print(f"Warnung: Konnte Event nicht schreiben: {exc}", file=sys.stderr)
        return False


def normalize_event(raw: dict) -> dict:
    """Map a persisted line to the documented event schema (D2/B).

    Already-conforming lines pass through unchanged. A ConfigWatcher line
    ({ts, type, path}) becomes {ts, event: "config_change", agent:
    "admin-server", payload: {type, path}}. Unknown shapes keep their keys and
    get event="" so the consumer's existing branches stay inert.
    """
    if "event" in raw:
        return dict(raw)
    if "type" in raw:
        return {
            "ts": raw.get("ts"),
            "event": "config_change",
            "agent": "admin-server",
            "payload": {"type": raw.get("type"), "path": raw.get("path")},
        }
    normalized = dict(raw)
    normalized["event"] = ""
    return normalized


def write_event(project_root: Path, event: dict, session_id: str | None = None, log: SyncLog | None = None):
    """Schreibe ein Event in das Event-Log (delegiert an append_event)."""
    append_event(project_root, event, session_id=session_id, log=log)


def _tail_read_lines(path: Path, max_lines: int) -> list[str]:
    """Read approximately the last max_lines lines from a text file efficiently."""
    with open(path, "rb") as f:
        f.seek(0, 2)
        end = f.tell()
        pos = end
        chunks = []
        chunk_size = 8192

        while pos > 0 and sum(c.count(b"\n") for c in chunks) < max_lines:
            read_size = min(chunk_size, pos)
            pos -= read_size
            f.seek(pos)
            chunk = f.read(read_size)
            chunks.insert(0, chunk)

        full = b"".join(chunks)
        lines = full.decode("utf-8", errors="replace").splitlines()
        # Skip potential partial first line unless we read from start
        if pos > 0 and lines and not full.startswith(b"\n"):
            lines = lines[1:]
        return lines[-max_lines:]


def _parse_event_lines(lines, since: datetime | None) -> list[dict]:
    """Parse JSONL *lines* into dict events, applying the optional ``since`` filter."""
    events = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            ev = json.loads(line)
            if not isinstance(ev, dict):
                continue
            if since:
                ev_ts = datetime.fromisoformat(ev.get("ts", "").replace("Z", "+00:00"))
                if ev_ts < since:
                    continue
            events.append(ev)
        except (json.JSONDecodeError, ValueError):
            continue
    return events


def read_events(project_root: Path, session_id: str | None = None, since: datetime | None = None) -> list[dict]:
    """Lese Events aus dem Log.

    Thread-safe via RLock. Uses tail-read heuristic for large files when
    a 'since' filter is active to avoid reading the entire file.
    """
    path = get_event_log_path(project_root, session_id)
    if not path.exists():
        return []

    events = []
    try:
        with viz_lock:
            file_size = path.stat().st_size
            use_tail = since is not None and file_size > _TAIL_READ_THRESHOLD_BYTES

            if use_tail:
                lines = _tail_read_lines(path, _TAIL_READ_MAX_LINES)
            else:
                with open(path, "r", encoding="utf-8-sig") as f:
                    lines = f.readlines()

            events = _parse_event_lines(lines, since)

            # Safety fallback: if tail-read yielded too few events, read full file
            if use_tail and len(events) < _TAIL_READ_MIN_EVENTS:
                with open(path, "r", encoding="utf-8-sig") as f:
                    events = _parse_event_lines(f, since)
    except OSError as e:
        # Best-effort read: the event log may be deleted/rotated/permission-
        # denied concurrently with a live viz session (dashboard polling
        # while sync.py or another process touches events.jsonl). Returning
        # whatever was collected so far (possibly []) is safe — callers treat
        # a short/empty result as "no events yet", never as an error signal.
        _logger.debug("read_events: I/O error reading %s: %s: %s", path, type(e).__name__, e)
    return events


def list_sessions(project_root: Path) -> list[str]:
    """Liste alle Session-IDs (aus Dateinamen)."""
    viz_dir = get_viz_dir(project_root)
    if not viz_dir.exists():
        return []

    sessions = []
    for f in viz_dir.glob("events-*.jsonl"):
        stem = f.stem  # events-<session_id>
        if stem.startswith("events-"):
            sessions.append(stem[7:])
    return sorted(sessions, reverse=True)


def cleanup_old_sessions(project_root: Path, retention_days: int = 7, log: SyncLog | None = None, dry_run: bool = False):
    """Lösche Sessions die älter als retention_days sind.

    Rotiert zu Beginn das Legacy-Log (D5) und prunt danach auch dessen
    Archivdateien unter ``archive/events.jsonl.*``. Sessions sind niemals
    Teil der Git-Ablage (via .gitignore); ``dry_run`` löscht nichts.
    """
    viz_dir = get_viz_dir(project_root)
    if not viz_dir.exists():
        return

    if dry_run:
        rotate_legacy_event_log(
            project_root, max_bytes=LEGACY_MAX_BYTES, log=log, dry_run=True)
    else:
        lockfile = get_event_log_path(project_root).with_suffix(".lock")
        if _acquire_lock(lockfile):
            try:
                rotate_legacy_event_log(
                    project_root, max_bytes=LEGACY_MAX_BYTES, log=log)
            finally:
                try:
                    os.remove(lockfile)
                except OSError:
                    pass
        elif log:
            log.warning("viz-cleanup: Lock belegt, Rotation übersprungen")

    cutoff = datetime.now(timezone.utc).timestamp() - (retention_days * 86400)
    removed = 0

    for f in viz_dir.glob("events-*.jsonl"):
        try:
            mtime = f.stat().st_mtime
            if mtime < cutoff:
                if not dry_run:
                    f.unlink()
                removed += 1
                if log:
                    log.note("viz-cleanup", f"gelöscht: {f.name}")
        except Exception as exc:  # noqa: BLE001
            if log:
                log.warning(f"viz-cleanup: {exc}")

    if log and removed:
        log.note("viz-cleanup", f"{removed} alte Session(s) entfernt")

    # Rotated legacy logs live in a sub-directory, so the glob above never
    # matches them (list_sessions stays unaffected); prune them separately.
    for f in (viz_dir / ARCHIVE_DIRNAME).glob("events.jsonl.*"):
        try:
            if f.stat().st_mtime < cutoff:
                if not dry_run:
                    f.unlink()
                if log:
                    log.note("viz-cleanup", f"gelöscht: {ARCHIVE_DIRNAME}/{f.name}")
        except Exception as exc:  # noqa: BLE001
            if log:
                log.warning(f"viz-cleanup: {exc}")


def get_gitignore_entries() -> list[str]:
    """Gibt die gitignore-Einträge für den Viz-Modus zurück."""
    return [
        f"{VIZ_DIR}/",
        f"{VIZ_DIR}/events-*.jsonl",
        f"{VIZ_DIR}/session-reports/",
    ]


def _get_terminal_tool(provider: str, agent_meta_root: Path | None = None,
                       config: dict | None = None) -> str | None:
    """Return the terminal tool name for a provider.

    With *config* (project config) the name comes from the resolved surface
    view (``provider-options.<P>.surface-profile``, #1171); without it the
    legacy lookup below is unchanged.

    Reads from config/provider-tools.yaml if available (legacy override path),
    falls back to config/ai-providers.yaml::bash_tool_name — the provider
    config truth source (issue #627, no hardcoded Python map anymore).
    """
    if agent_meta_root is None:
        return None
    if config:
        from .providers import load_provider_capabilities
        from .surface_view import resolve_surface_view
        return resolve_surface_view(
            provider, config, load_providers_config(agent_meta_root, config),
            load_provider_tools_config(agent_meta_root),
            load_provider_capabilities(agent_meta_root),
        ).get("terminal_tool")
    try:
        cfg = load_provider_tools_config(agent_meta_root)
        terminal_map = cfg.get("terminal_tool", {})
        if provider in terminal_map:
            return terminal_map[provider]
    except OSError as e:
        # load_provider_tools_config() already fails soft (returns {} on
        # its own I/O/YAML errors) — this only guards a directory-access
        # error surfacing from the Path operations around it. Falling
        # back to config/ai-providers.yaml below is always safe.
        _logger.debug("terminal tool config lookup failed for provider=%s: %s: %s", provider, type(e).__name__, e)

    return load_providers_config(agent_meta_root).get(provider, {}).get("bash_tool_name")


def _parse_agent_permissions(agent_content: str) -> dict[str, str]:
    """Extract the frontmatter ``permission:`` block (provider-agnostic).

    The block is injected by the provider transform for permission-based
    providers (e.g. Opencode). Any agent without such a block returns ``{}``,
    so callers can gate on the content instead of branching on the provider
    name (issue #735).
    """
    fm_match = re.search(r"^---\s*\n(.*?)\n---", agent_content, re.DOTALL)
    if not fm_match:
        return {}
    frontmatter = fm_match.group(1)
    perm_match = re.search(r"^permission:\s*\n((?:\s+\w+:\s+\w+\n?)+)", frontmatter, re.MULTILINE)
    if not perm_match:
        return {}
    perms: dict[str, str] = {}
    for line in perm_match.group(1).strip().split("\n"):
        kv = line.strip().split(":", 1)
        if len(kv) == 2:
            perms[kv[0].strip()] = kv[1].strip()
    return perms


def inject_viz_prompt_block(agent_content: str, role: str, provider: str,
                            viz_enabled: bool, model: str = "",
                            agent_meta_root: Path | None = None,
                            viz_debug: bool = False,
                            config: dict | None = None) -> str:
    """Injiziere den Visualization-Prompt-Block in einen Agenten.

    Nutzt bevorzugt das native MCP-Tool `log_viz_event` oder als Fallback das
    cross-platform CLI-Skript `scripts/viz-logger.py`.

    Provider-agnostic (issue #735): the CLI fallback is suppressed only when the
    agent's own frontmatter declares ``bash: deny`` — no provider-name branch.
    """
    if not viz_enabled:
        return agent_content

    cli_cmd = f"python scripts/viz-logger.py --agent {role} --provider {provider}"
    terminal_tool = _get_terminal_tool(provider, agent_meta_root, config)

    perms = _parse_agent_permissions(agent_content)
    has_terminal = perms.get("bash") != "deny"

    if has_terminal and terminal_tool:
        fallback = (
            f"**Fallback:** Falls das Tool nicht existiert, "
            f"führe den Befehl über das `{terminal_tool}`-Tool aus:\n"
            f"`{cli_cmd} --event <EVENT_TYPE> [weitere Parameter...]`"
        )
    elif has_terminal:
        fallback = (
            f"**Fallback:** Falls das Tool nicht existiert, "
            f"führe den Befehl über das in deiner Umgebung verfügbare Terminal-Tool aus:\n"
            f"`{cli_cmd} --event <EVENT_TYPE> [weitere Parameter...]`"
        )
    else:
        fallback = (
            "Du hast keinen Zugriff auf ein Terminal-Tool (bash ist deaktiviert). "
            "Verwende ausschließlich das MCP-Tool `log_viz_event`."
        )

    block = f"""
## Visualization Reporting (Pflicht-Anweisung)

Der Visualisierungsmodus ist aktiv. Du MUSST deine Aufrufe und Delegationen protokollieren, um den Graphen zu zeichnen.

**Bevorzugter Weg:** Nutze das MCP-Tool `log_viz_event`, falls es in deiner Umgebung verfügbar ist.
{fallback}

### Pflicht-Events & Handshake-Protokoll

**1. Beim Start deiner Aufgabe (erstes was du tust):**
- Event: `agent_start`
- Wurdest du von einem anderen Agenten delegiert, MUSST du zwingend den Caller und die übergebene Task-ID mitgeben:
  `--caller <parent_role> --task_id <uuid>`

**2. Wenn du an einen anderen Agenten delegierst (Outgoing):**
- Event: `delegate_out`
- Parameter: `--target <ZIEL_AGENT> --task_id <neue_eindeutige_uuid>`
- WICHTIG: Erstelle eine UUID für den Aufruf und übergib sie dem Subagenten (z.B. in der Prompt-Anweisung), damit er sie in Schritt 1 nutzen kann!
- Performance-Regel: Führe diesen Aufruf *gleichzeitig (concurrently)* mit dem Delegation-Befehl aus.

**3. Wenn du fertig bist (Erfolg oder Fehler):**
- Event: `agent_end`
- Parameter: `--status <success|error> --target <parent_role>`
- Optional: `--payload "{{\\"error\\": \\"Fehlermeldung\\"}}"

### Regeln
- Führe diese Schritte immer aus. Sie sind kritisch für die Nachvollziehbarkeit.
- Eingehende und ausgehende Delegationen müssen exakt über die `task_id` und `caller/target` verknüpft sein.
"""

    result = agent_content.rstrip() + "\n\n" + block.strip() + "\n"

    # A2A Debug Events — nur bei viz.debug:true injizieren (Null-Token-Kosten sonst)
    if viz_debug:
        a2a_block = """
## A2A Handoff Debug Events (Debug-Mode)

Der A2A-Debug-Modus ist aktiv. Protokolliere zusätzlich zu den viz-Handshake-Events die folgenden A2A-Events:

**Zusätzliche Pflicht-Events:**

**4. Wenn ein A2A-Envelope erstellt wird:**
- Event: `a2a_handoff_start`
- Parameter: `--event a2a_handoff_start --task_id <uuid> --caller <source_agent> --target <target_agent> --payload '{"handoff_id":"HOFF-...","contract":"..."}'`

**5. Wenn ein A2A-Envelope validiert wurde:**
- Event: `a2a_handoff_validated`
- Parameter: `--event a2a_handoff_validated --task_id <uuid> --payload '{"handoff_id":"HOFF-...","valid":true}'`

**6. Wenn ein A2A-Envelope delivered wurde:**
- Event: `a2a_handoff_delivered`
- Parameter: `--event a2a_handoff_delivered --task_id <uuid> --payload '{"handoff_id":"HOFF-...","status":"accepted"}'`

**7. Wenn ein A2A-Handoff fehlschlägt:**
- Event: `a2a_handoff_failed`
- Parameter: `--event a2a_handoff_failed --task_id <uuid> --payload '{"handoff_id":"HOFF-...","errors":["..."]}'`

**8. Wenn eine Supersession erstellt wird:**
- Event: `a2a_supersession`
- Parameter: `--event a2a_supersession --task_id <uuid> --payload '{"handoff_id":"HOFF-...","supersedes":"HOFF-...","reason":"..."}'`

### Regeln
- Diese Events sind ZUSÄTZLICH zu den viz-Handshake-Events (agent_start, delegate_out, agent_end).
- A2A-Events werden NUR im Debug-Modus protokolliert (viz.debug: true in project.yaml).
- Nutze dasselbe Tool wie für viz-Handshake-Events (MCP log_viz_event oder CLI-Fallback).
"""
        result += "\n\n" + a2a_block.strip() + "\n"

    return result
