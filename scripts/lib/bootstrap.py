"""Provider Abstraction Layer — Bootstrap Engine.

Führt provider-spezifische Bootstrap-Aktionen nach Agent-Generierung aus:
- Gemini: Erzeugt define_subagent Instruktionen
- ZCode: Injiziert statische Roster-Registrierungs-Instruktionen
- Continue: Erzeugt Config-Update Instruktionen

Usage:
    from scripts.lib.bootstrap import BootstrapEngine
    engine = BootstrapEngine()
    result = engine.run_bootstrap(provider="Gemini", agents_dir=Path("..."))
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .io import SyncError, invalidate_yaml_cache, load_yaml_file


class BootstrapEngine:
    """Handles provider-specific agent registration bootstrap."""

    def __init__(self, config_dir: Path | None = None) -> None:
        if config_dir is None:
            config_dir = Path(__file__).parent.parent.parent / "config"
        self.config_dir = config_dir
        self._bootstrap_registry: dict[str, Any] | None = None

    @property
    def bootstrap_registry(self) -> dict[str, Any]:
        if self._bootstrap_registry is None:
            # Canonical single-file loader (Issue #479), fail-soft: absent or
            # malformed registry yields {} — same as the former hand-rolled
            # loader (FileNotFoundError/yaml.YAMLError → {}).
            self._bootstrap_registry = load_yaml_file(
                self.config_dir / "provider-bootstrap.yaml",
                on_error="default",
                default={},
            )
        return self._bootstrap_registry or {}

    def get_bootstrap_config(self, provider: str) -> dict[str, Any]:
        """Return bootstrap configuration for a provider."""
        return self.bootstrap_registry.get("bootstrap", {}).get(provider, {})

    def injecting_providers(self) -> list[str]:
        """Registry-ordered providers that inject bootstrap instructions.

        Single source of truth for the context-file cleanup: the caller iterates
        this list instead of hardcoding a provider name (provider-agnostic
        policy, spec §2.4 / design §3.5).
        """
        return [
            name
            for name, cfg in (self.bootstrap_registry.get("bootstrap") or {}).items()
            if cfg.get("action") == "inject-bootstrap-instructions"
        ]

    def marker_id_for(self, provider: str) -> str:
        """Scoped marker id for a provider; defaults to the provider name."""
        return self.get_bootstrap_config(provider).get("marker_id") or provider

    def resolve_context_file(self, provider: str, provider_config: dict | None = None) -> str | None:
        """Resolve a provider's injection target.

        The bootstrap registry's ``context_file`` wins when set; otherwise the
        provider's ``ai-providers.yaml`` ``context_file`` is used. No hardcoded
        ``.gemini/GEMINI.md`` default remains (design §3.5).
        """
        explicit = self.get_bootstrap_config(provider).get("context_file")
        if explicit:
            return explicit
        if provider_config:
            return (provider_config.get(provider) or {}).get("context_file")
        return None

    def run_bootstrap(
        self,
        provider: str,
        agents_dir: Path,
        project_root: Path | None = None,
        *,
        dry_run: bool = False,
        log: Any = None,
        context_file: str | None = None,
        compact: bool = False,
        agents_label: str | None = None,
        hard_cap_guard: Any = None,
    ) -> dict[str, Any]:
        """Execute provider-specific bootstrap actions.

        The extra keyword-only args (dry_run/log/context_file/compact/
        agents_label) only matter for the api-based mechanism (Gemini's
        GEMINI.md injection) — config-based bootstrap (Continue) ignores
        them, it has no dry-run gate or compact mode of its own.

        Returns a dict with results/instructions.
        """
        config = self.get_bootstrap_config(provider)
        mechanism = config.get("mechanism", "none")

        if mechanism == "none" or config.get("action") == "none":
            return {"status": "skipped", "reason": f"{provider} needs no bootstrap"}

        if mechanism == "api-based":
            return self._bootstrap_api_based(
                provider, agents_dir, config, project_root,
                dry_run=dry_run, log=log, context_file=context_file,
                compact=compact, agents_label=agents_label,
                hard_cap_guard=hard_cap_guard,
            )
        elif mechanism == "config-based":
            return self._bootstrap_config_based(provider, agents_dir, config, project_root)

        return {"status": "skipped", "reason": f"Unknown mechanism: {mechanism}"}

    def _bootstrap_api_based(
        self,
        provider: str,
        agents_dir: Path,
        config: dict[str, Any],
        project_root: Path | None,
        *,
        dry_run: bool = False,
        log: Any = None,
        context_file: str | None = None,
        compact: bool = False,
        agents_label: str | None = None,
        hard_cap_guard: Any = None,
    ) -> dict[str, Any]:
        """Inject session-start bootstrap instructions into the provider's
        context file (e.g. GEMINI.md or the provider's AGENTS.md) for
        api-based providers (Gemini, ZCode).

        Issue #628: moved here from provider_transform.py's bespoke
        _inject_gemini_bootstrap so agent_sync.py has one unified bootstrap
        call site (like Continue's config-based path already had) instead of
        a special-cased direct call. Only handles the
        "inject-bootstrap-instructions" action.

        Instruction sources, selected via the provider-bootstrap.yaml entry:
        - ``instructions_mode: static`` + non-empty ``instructions``: the
          registry's static text is injected verbatim (trailing newlines
          stripped) — no per-agent roster generation (no agents_dir.glob).
          Used by ZCode, whose harness has no define_subagent API.
        - default (``instructions_mode: generated``, i.e. Gemini): the
          per-agent roster is generated from ``agents_dir`` via
          generate_gemini_bootstrap_instructions().

        The injected block is provider-scoped (design §3.5 / DECISION-4):
        ``<!-- agent-meta:bootstrap-begin:{marker_id} -->`` …
        ``<!-- agent-meta:bootstrap-end:{marker_id} -->`` with ``marker_id``
        defaulting to the provider name, so two providers sharing one context
        file no longer overwrite each other.
        """
        if config.get("action") != "inject-bootstrap-instructions":
            return {"status": "skipped", "reason": f"unsupported action for {provider}: {config.get('action')}"}

        if project_root is None:
            return {"status": "error", "reason": "project_root required for api-based bootstrap"}

        static_instructions = config.get("instructions")
        if config.get("instructions_mode") == "static" and static_instructions:
            # Static mode (e.g. ZCode): inject the registry text verbatim —
            # the generated-per-agent path (agents_dir.glob) is skipped.
            instructions = static_instructions.rstrip("\n")
        else:
            instructions = self.generate_gemini_bootstrap_instructions(
                agents_dir, compact=compact, agents_label=agents_label or agents_dir.name
            )
            if not instructions:
                return {"status": "skipped", "reason": "no agents found"}

        # Registry key wins; the passed-in ai-providers.yaml value is the
        # fallback. No hardcoded provider path remains (design §3.5).
        context_file = config.get("context_file") or context_file
        if not context_file:
            return {
                "status": "error",
                "reason": (
                    f"no context_file resolved for {provider} "
                    "(provider-bootstrap.yaml and ai-providers.yaml both empty)"
                ),
            }
        # Path-traversal guard: context_file must resolve inside project_root.
        resolved = (project_root / context_file).resolve()
        root_resolved = project_root.resolve()
        if root_resolved not in resolved.parents and resolved != root_resolved:
            if log:
                log.warning(f"{context_file} path escapes project root — skipping bootstrap injection")
            return {"status": "error", "reason": "context_file escapes project_root"}

        target_path = project_root / context_file
        if not target_path.exists():
            if log:
                log.warning(f"{target_path.relative_to(project_root)!s} does not exist — cannot inject bootstrap instructions")
            return {"status": "skipped", "reason": f"{context_file} does not exist"}

        existing = target_path.read_text(encoding="utf-8")
        marker_id = config.get("marker_id") or provider
        marker_begin = f"<!-- agent-meta:bootstrap-begin:{marker_id} -->"
        marker_end = f"<!-- agent-meta:bootstrap-end:{marker_id} -->"

        # Both markers must be present and in order. With only one of them the
        # regex in _compose cannot match, ``sub`` silently returns the text
        # unchanged and the caller reported "bootstrap instructions unchanged"
        # although nothing was ever injected (#1594).
        has_begin = marker_begin in existing
        has_end = marker_end in existing
        if has_begin != has_end or (
            has_begin and existing.index(marker_end) < existing.index(marker_begin)
        ):
            if has_begin and not has_end:
                problem = "bootstrap-begin without bootstrap-end"
            elif has_end and not has_begin:
                problem = "bootstrap-end without bootstrap-begin"
            else:
                problem = "bootstrap-end before bootstrap-begin"
            if log:
                log.warning(
                    f"{context_file}: {problem} marker ({marker_id}) — "
                    "bootstrap instructions not injected"
                )
            return {
                "status": "error",
                "reason": f"incomplete bootstrap markers in {context_file} ({problem})",
            }

        def _compose(text: str) -> str:
            block = f"{marker_begin}\n{text}\n{marker_end}"
            if has_begin:
                pattern = re.compile(
                    re.escape(marker_begin) + ".*?" + re.escape(marker_end), re.DOTALL)
                # Function replacement keeps the generated block verbatim (#674).
                return pattern.sub(lambda _m: block, existing, count=1)
            return existing.rstrip("\n") + "\n\n" + block + "\n"

        new_content = _compose(instructions)

        if new_content == existing:
            if log:
                log.note_unchanged(str(target_path.relative_to(project_root)))
            return {"status": "skipped", "mechanism": "api-based", "reason": "bootstrap instructions unchanged"}

        if hard_cap_guard is not None:
            try:
                hard_cap_guard(target_path, new_content)
            except SyncError as exc:
                # Hard-cap fallback (data-driven: the reader capability decides,
                # never a provider name). The explicit per-agent enumeration is
                # a convenience; the registration obligation is not. When the
                # full form pushes a shared file over a reader's cap, fall back
                # to the compact instruction form (same obligation, pointers
                # instead of an enumeration). Still over cap -> re-raise.
                if (
                    "context.over-hard-cap" not in str(exc)
                    or compact
                    or config.get("instructions_mode") == "static"
                ):
                    raise
                compact_instructions = self.generate_gemini_bootstrap_instructions(
                    agents_dir, compact=True,
                    agents_label=agents_label or agents_dir.name,
                )
                if not compact_instructions:
                    raise
                new_content = _compose(compact_instructions)
                hard_cap_guard(target_path, new_content)
                instructions = compact_instructions
                if log:
                    log.note(
                        str(target_path.relative_to(project_root)),
                        "bootstrap: explicit roster exceeds a reader hard cap, compact form used",
                    )
        if new_content == existing:
            # The compact fallback can reproduce the block already on disk byte
            # for byte (shared context file over a reader cap in full form only).
            # Logging UPDATE there reports false drift in --check, so the
            # equality check from above must run again on the final content.
            if log:
                log.note_unchanged(str(target_path.relative_to(project_root)))
            return {
                "status": "skipped",
                "mechanism": "api-based",
                "reason": "bootstrap instructions unchanged (compact form)",
            }
        if log:
            log.action("UPDATE", str(target_path.relative_to(project_root)), "bootstrap instructions")
        if not dry_run:
            target_path.write_text(new_content, encoding="utf-8")

        return {"status": "success", "provider": provider, "mechanism": "api-based", "instructions": instructions}

    def _bootstrap_config_based(
        self,
        provider: str,
        agents_dir: Path,
        config: dict[str, Any],
        project_root: Path | None,
    ) -> dict[str, Any]:
        """Remove the dead `.continue/config.yaml` agents block (OQ-2).

        `.continue/agents/*.md` keep being generated (they are read by
        ``cn review``); the generated config must not declare them as a chat
        auto-discovery surface, so no `agents:` block is written anymore. A
        block from an earlier sync is removed once, then the call is a no-op.
        """
        if project_root is None:
            return {
                "status": "error",
                "reason": "project_root required for config-based bootstrap",
            }

        config_path = project_root / ".continue" / "config.yaml"
        if not config_path.exists():
            return {
                "status": "skipped",
                "reason": f"{config_path} does not exist",
            }

        existing = config_path.read_text(encoding="utf-8")

        # OQ-2: `.continue/agents/` is a `cn review`-only surface, never a chat
        # auto-discovery surface. The old top-level `agents:` block was
        # therefore dead (and Zod-invalid) — stop emitting it and remove any
        # previously generated block on the next sync.
        marker = "# agent-meta:managed-agents-begin"
        marker_end = "# agent-meta:managed-agents-end"

        if marker in existing:
            pattern = re.compile(
                re.escape(marker) + ".*?" + re.escape(marker_end),
                re.DOTALL,
            )
            new_content = pattern.sub("", existing, count=1)
            new_content = re.sub(r"\n{3,}", "\n\n", new_content).rstrip("\n") + "\n"
            if new_content != existing:
                config_path.write_text(new_content, encoding="utf-8")
                invalidate_yaml_cache(config_path)
                return {
                    "status": "success",
                    "provider": provider,
                    "mechanism": "config-updated",
                    "agent_count": 0,
                    "instructions": (
                        "removed the dead .continue/config.yaml agents block "
                        "(.continue/agents is cn review-only, OQ-2)"
                    ),
                }

        return {
            "status": "skipped",
            "mechanism": "config-based",
            "reason": "no agents block — .continue/agents is cn review-only (OQ-2)",
        }

    def generate_gemini_bootstrap_instructions(
        self, agents_dir: Path, compact: bool = False,
        agents_label: str = ".gemini/agents",
    ) -> str:
        """Generate human-readable bootstrap instructions for Gemini GEMINI.md injection.

        compact=True (issue #540 B6) replaces the explicit per-agent enumeration
        (~106 of ~124 lines; discoverable via ``ls <agents_label>``) with a short
        form. The instruction core — session-start obligation, define_subagent
        registration and the runtime warning — is preserved in both modes.
        """
        agents = sorted(agents_dir.glob("*.md"))
        if not agents:
            return ""

        if compact:
            return "\n".join(
                [
                    "",
                    "## Agent Bootstrap — Session-Start Pflicht",
                    "",
                    "Gemini/Antigravity benötigt eine einmalige Agent-Registrierung pro Session.",
                    f"Lies alle `.md`-Dateien in `{agents_label}` und registriere jeden Agenten "
                    "unter seinem Dateinamen (ohne `.md`) via `define_subagent`.",
                    "Erst danach: Bearbeite User-Anfragen (Delegation an Orchestrator etc.).",
                    "",
                    "> **Ohne diese Registrierung existieren die Agenten NICHT in der Runtime**",
                    "> und der Orchestrator kann nicht delegieren.",
                ]
            )

        lines = [
            "",
            "## Agent Bootstrap — Session-Start Pflicht",
            "",
            "Gemini/Antigravity benötigt eine einmalige Agent-Registrierung pro Session.",
            "**Führe folgende Schritte zu Beginn JEDER Session aus:**",
            "",
            "1. Lies alle Agenten-Dateien aus `.gemini/agents/`:",
        ]

        for agent_file in agents:
            lines.append(f"   - `{agent_file.name}` → registriere als `{agent_file.stem}`")

        lines.extend(
            [
                "",
                "2. Registriere jeden Agenten via define_subagent API-Call:",
                "   ```",
            ]
        )

        for agent_file in agents:
            lines.append(f'   define_subagent(name="{agent_file.stem}", ...)')

        lines.extend(
            [
                "   ```",
                "",
                "3. Erst danach: Bearbeite User-Anfragen (Delegation an Orchestrator etc.)",
                "",
                "> **Ohne diese Registrierung existieren die Agenten NICHT in der Runtime**",
                "> und der Orchestrator kann nicht delegieren.",
            ]
        )

        return "\n".join(lines)
