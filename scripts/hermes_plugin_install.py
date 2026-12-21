#!/usr/bin/env python3
"""Install the agent-meta Hermes plugin into the Hermes profile (IC-4).

The command copies the project-side plugin snapshot
(``<project>/<plugin_dir>/agent-meta``) into
``$HERMES_HOME/plugins/agent-meta`` and verifies every file against the
manifest. It is the only writer into the Hermes profile -- ``sync.py`` never
touches it (O2 boundary, AC-13, ADR 0020).

Usage::

    python3 scripts/hermes_plugin_install.py \\
        --config .meta-config/project.yaml \\
        [--hermes-home DIR] [--dry-run] [--force] [--json]

Exit codes: ``0`` installed/updated/unchanged/would-*, ``1`` on every error
path (missing config, plugin capability inactive, missing/invalid manifest,
symlink target, foreign directory without ``--force``, hash mismatch, I/O).

The command grants no trust: it prints an explicit hint on stderr and writes
no Hermes configuration.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Same bootstrap pattern as scripts/hermes_export.py: make ``scripts.lib``
# importable regardless of the current working directory.
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.lib.config import load_config
from scripts.lib.hermes_plugin_install import (
    TRUST_HINT,
    HermesInstallError,
    active_plugin_providers,
    build_install_ref,
    install_hermes_plugin,
    resolve_hermes_home,
)
from scripts.lib.hermes_plugin import CAPABILITY_EXPORT
from scripts.lib.log import SyncLog
from scripts.lib.providers import (
    load_provider_capabilities,
    load_providers_config,
    provider_capability_flag_enabled,
)

_CONFIG_CANDIDATES = (".meta-config/project.yaml", ".meta-config/project.yml")


def _project_root(config_path: Path) -> Path:
    """``.meta-config/project.yaml`` sits one level below the project root."""
    resolved = config_path.resolve()
    if resolved.parent.name == ".meta-config":
        return resolved.parent.parent
    return resolved.parent


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Copy the managed agent-meta Hermes plugin from the project "
            "checkout into $HERMES_HOME/plugins/agent-meta (verified against "
            "the manifest). The plugin stays untrusted: trust/enable is a "
            "Hermes/user step."
        ),
    )
    parser.add_argument(
        "--config",
        default=None,
        metavar="FILE",
        help=(
            "Project config (default: .meta-config/project.yaml or "
            ".meta-config/project.yml in the current directory)."
        ),
    )
    parser.add_argument(
        "--hermes-home",
        default=None,
        metavar="DIR",
        help="Hermes home (default: $HERMES_HOME, else $HOME/.hermes).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Report would-install/would-update without writing or deleting.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help=(
            "Take over a foreign target directory or repair an integrity "
            "conflict. Never overrides the symlink rejection."
        ),
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print the result as JSON on stdout.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run one install. Returns the process exit code."""
    args = _build_parser().parse_args(argv)

    config_path = Path(args.config) if args.config else None
    if config_path is None:
        for candidate in _CONFIG_CANDIDATES:
            if Path(candidate).exists():
                config_path = Path(candidate)
                break
    if config_path is None or not config_path.exists():
        print(
            "ERROR: no project config found -- pass --config "
            "(.meta-config/project.yaml)",
            file=sys.stderr,
        )
        return 1

    agent_meta_root = _REPO_ROOT
    project_root = _project_root(config_path)

    try:
        config = load_config(config_path)
    except Exception as exc:  # noqa: BLE001 - every loader error is rc 1 here
        print(f"ERROR: cannot read {config_path}: {exc}", file=sys.stderr)
        return 1

    providers_config = load_providers_config(agent_meta_root, project_config=config)
    capabilities = load_provider_capabilities(agent_meta_root)
    candidates = active_plugin_providers(config, providers_config, capabilities)

    if not candidates:
        print(
            "ERROR: no active provider declares the Hermes plugin capability "
            f"({CAPABILITY_EXPORT}) -- add the provider to 'ai-providers' first",
            file=sys.stderr,
        )
        return 1
    if len(candidates) > 1:
        names = ", ".join(name for name, _, _ in candidates)
        print(
            "ERROR: more than one active provider declares the Hermes plugin "
            f"capability ({names}) -- activate exactly one",
            file=sys.stderr,
        )
        return 1

    provider, provider_entry, provider_caps = candidates[0]
    if not provider_capability_flag_enabled(provider_caps, CAPABILITY_EXPORT):
        print(
            f"ERROR: {CAPABILITY_EXPORT} is off for provider {provider} -- the "
            "project plugin was not generated; enable the flag and run the "
            "sync first",
            file=sys.stderr,
        )
        return 1
    plugin_dir = provider_entry.get("plugin_dir")
    if not plugin_dir:
        print(
            f"ERROR: provider {provider} declares no 'plugin_dir' -- nothing "
            "to install",
            file=sys.stderr,
        )
        return 1

    log = SyncLog()
    try:
        hermes_home = resolve_hermes_home(args.hermes_home)
        ref = build_install_ref(project_root, plugin_dir, hermes_home)
        result = install_hermes_plugin(
            ref, dry_run=args.dry_run, force=args.force, log=log,
        )
    except HermesInstallError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"ERROR: install failed: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(
            json.dumps(
                {
                    "status": result.status,
                    "content-hash": result.content_hash,
                    "target": str(ref.target),
                    "copied": list(result.copied),
                    "removed": list(result.removed),
                    "message": result.message,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        print(f"{result.status}: {result.message}")
        for rel in result.copied:
            print(f"  copied  {rel}")
        for rel in result.removed:
            print(f"  removed {rel}")

    print(TRUST_HINT, file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
