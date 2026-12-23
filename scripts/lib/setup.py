"""Interactive setup wizard for new projects.

Guides the user through creating .meta-config/project.yaml step by step,
then optionally runs --init sync.
"""
from __future__ import annotations

import copy
import os
import sys
from collections.abc import Mapping
from pathlib import Path

try:
    import yaml
    _YAML_AVAILABLE = True
except ImportError:
    _YAML_AVAILABLE = False

try:
    import questionary
    _QUESTIONARY_AVAILABLE = True
except ImportError:
    _QUESTIONARY_AVAILABLE = False

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ask(prompt: str, default: str = "", validator=None) -> str:
    """Prompt user for input. Returns default if user presses Enter."""
    if _QUESTIONARY_AVAILABLE and sys.stdin.isatty():
        def q_validator(text):
            if not validator: return True
            err = validator(text)
            return err if err else True
        ans = questionary.text(f"  {prompt}", default=default, validate=q_validator).ask()
        if ans is None:
            if default:
                return default
            print("\n  Aborted.")
            sys.exit(0)
        return ans

    if not sys.stdin.isatty():
        return default
    display = f" [{default}]" if default else ""
    while True:
        try:
            raw = input(f"  {prompt}{display}: ").strip()
        except (EOFError, KeyboardInterrupt):
            if default:
                return default
            print("\n  Aborted.")
            sys.exit(0)
        value = raw if raw else default
        if validator:
            error = validator(value)
            if error:
                print(f"  ! {error}")
                continue
        return value


def _ask_choice(prompt: str, choices: list[str], default: str) -> str:
    """Prompt for a choice from a list."""
    if _QUESTIONARY_AVAILABLE and sys.stdin.isatty():
        ans = questionary.select(
            f"  {prompt}",
            choices=choices,
            default=default
        ).ask()
        if ans is None:
            if default: return default
            sys.exit(0)
        return ans

    print(f"  {prompt}")
    for i, c in enumerate(choices, 1):
        marker = "*" if c == default else " "
        print(f"    [{i}] {c} {marker}")
    
    default_idx = choices.index(default) + 1 if default in choices else ""
    while True:
        raw = _ask(f"Choose (1-{len(choices)})", default=str(default_idx))
        if raw.isdigit():
            idx = int(raw)
            if 1 <= idx <= len(choices):
                return choices[idx - 1]
        if raw.lower() in [c.lower() for c in choices]:
            return next(c for c in choices if c.lower() == raw.lower())
        print(f"  ! Please enter a number between 1 and {len(choices)}.")


def _ask_list(prompt: str, default: list[str], choices: list[str] | None = None) -> list[str]:
    """Prompt for a comma-separated list. Returns default if empty."""
    if _QUESTIONARY_AVAILABLE and sys.stdin.isatty() and choices is not None:
        # Create questionary choice objects and mark defaults as checked
        q_choices = [questionary.Choice(c, checked=(c in default)) for c in choices]
        ans = questionary.checkbox(
            f"  {prompt}",
            choices=q_choices
        ).ask()
        if ans is None:
            return default
        return ans

    if choices:
        print(f"  {prompt}")
        for i, c in enumerate(choices, 1):
            marker = "*" if c in default else " "
            print(f"    [{i}] {c} {marker}")
        
        default_indices = [str(i+1) for i, c in enumerate(choices) if c in default]
        joined_defaults = ", ".join(default_indices)
        
        while True:
            raw = _ask("Choose (comma-separated numbers)", default=joined_defaults)
            parts = [x.strip() for x in raw.split(",") if x.strip()]
            valid = True
            result = []
            for p in parts:
                if p.isdigit():
                    idx = int(p)
                    if 1 <= idx <= len(choices):
                        result.append(choices[idx - 1])
                    else:
                        valid = False
                        break
                else:
                    matching = [c for c in choices if c.lower() == p.lower()]
                    if matching:
                        result.append(matching[0])
                    else:
                        valid = False
                        break
            if valid:
                seen = set()
                return [x for x in result if not (x in seen or seen.add(x))]
            print(f"  ! Invalid input. Please enter numbers (1-{len(choices)}) comma-separated.")
    
    joined = ", ".join(default)
    raw = _ask(f"{prompt} (comma-separated)", default=joined)
    return [x.strip() for x in raw.split(",") if x.strip()]


def _section(title: str) -> None:
    print(f"\n{'─' * 60}")
    print(f"  {title}")
    print(f"{'─' * 60}")


def _platform_prefill(agent_meta_root: Path, platforms: list[str], field: str, fallback: str) -> str:
    """Return the platform-cascaded default for `field` (either the literal
    string "dod-preset" or a variables.<FIELD> key) if `platforms` resolves
    one, else `fallback`.

    Pure helper (Task 7, design spec §5) -- kept separate from the
    interactive _ask()/_ask_choice() calls so it's unit-testable without
    mocking stdin/questionary.
    """
    if not platforms:
        return fallback
    from .platform import PLATFORM_CONFIGS_DIR, resolve_platform_defaults
    resolved = resolve_platform_defaults(platforms, agent_meta_root / PLATFORM_CONFIGS_DIR)
    # Key presence wins over the fallback, not truthiness (same precedence
    # as platform.resolve_preset_name): a deliberate empty-string default in
    # a platform-config is a real value, not "unset".
    if field == "dod-preset":
        value = resolved.get("dod-preset")
    else:
        value = resolved.get("variables", {}).get(field)
    return value if value is not None else fallback


# ---------------------------------------------------------------------------
# Validators
# ---------------------------------------------------------------------------

def _validate_prefix(v: str) -> str | None:
    if not v:
        return "Prefix must not be empty."
    if len(v) > 8:
        return "Prefix max 8 chars (e.g., 'mp', 'vwf', 'hi')."
    if not v.replace("-", "").isalnum():
        return "Prefix may only contain letters, numbers, and hyphens."
    return None


def _validate_nonempty(v: str) -> str | None:
    return "Must not be empty." if not v else None


# ---------------------------------------------------------------------------
# Pure builders (no prompts, no writes, no prints; only reads VERSION) --
# shared by CLI wizard and Admin-UI
# ---------------------------------------------------------------------------

GIT_PLATFORMS = ["GitHub", "GitLab", "Gitea", "Codeberg"]
DOD_PRESETS = ["full", "standard", "rapid-prototyping"]
_SECRET_GITIGNORE_PATTERNS = [
    ".env*", "*.pem", "*.key", "credentials*.json", "secret*.y*ml",
]
_MAX_FIELD_LEN = 500
_OPTIONAL_STRING_FIELDS = (
    "short", "description", "git_remote", "git_branch",
    "communication_language", "user_input_language", "docs_language",
    "internal_docs_language", "code_language", "agent_meta_repo",
    "project_context", "project_languages", "dev_commands", "test_commands",
)


def validate_setup_answers(answers: dict, agent_meta_root: Path) -> list[str]:
    """Validate setup answers. Returns a list of error messages (empty = ok)."""
    errors: list[str] = []
    name = answers.get("name")
    prefix = answers.get("prefix")
    err = _validate_nonempty(name if isinstance(name, str) else "")
    if err:
        errors.append(f"name: {err}")
    err = _validate_prefix(prefix if isinstance(prefix, str) else "")
    if err:
        errors.append(f"prefix: {err}")

    from .providers import load_providers_config
    registry = load_providers_config(agent_meta_root)
    valid_providers = list(registry.keys())
    providers = answers.get("providers")
    if not isinstance(providers, list) or not providers:
        errors.append("providers: at least one provider required.")
    else:
        unknown = [p for p in providers if p not in valid_providers]
        if unknown:
            errors.append(f"providers: unknown provider(s): {', '.join(map(str, unknown))}.")

    if "provider_options" in answers:
        from .surface_view import declared_surface_profiles
        provider_options = answers["provider_options"]
        if not isinstance(provider_options, Mapping):
            errors.append("provider_options: must be a mapping.")
        else:
            selected = providers if isinstance(providers, list) else []
            for provider, options in provider_options.items():
                if provider not in selected or provider not in registry:
                    errors.append(
                        f"provider_options: provider '{provider}' must be an "
                        "active, known provider."
                    )
                    continue
                if not isinstance(options, Mapping):
                    errors.append(f"provider_options.{provider}: must be a mapping.")
                    continue
                if "surface-profile" in options:
                    profile = options["surface-profile"]
                    declared = declared_surface_profiles(registry.get(provider))
                    if not isinstance(profile, str) or not profile:
                        errors.append(
                            f"provider_options.{provider}.surface-profile: must "
                            "be a non-empty string."
                        )
                    elif profile not in declared:
                        known = ", ".join(sorted(declared)) or "(none declared)"
                        errors.append(
                            f"provider_options.{provider}.surface-profile: "
                            f"unknown profile {profile!r} (declared: {known})."
                        )

    git_platform = answers.get("git_platform")
    if git_platform not in GIT_PLATFORMS:
        errors.append(f"git_platform: must be one of {', '.join(GIT_PLATFORMS)}.")

    if "dod_preset" in answers and answers["dod_preset"] not in DOD_PRESETS:
        errors.append(f"dod_preset: must be one of {', '.join(DOD_PRESETS)}.")

    for key in _OPTIONAL_STRING_FIELDS:
        if key in answers:
            value = answers[key]
            if not isinstance(value, str):
                errors.append(f"{key}: must be a string.")
            elif len(value) > _MAX_FIELD_LEN:
                errors.append(f"{key}: max {_MAX_FIELD_LEN} characters.")
    for key in ("name", "prefix", "short"):
        value = answers.get(key)
        if isinstance(value, str) and len(value) > _MAX_FIELD_LEN:
            errors.append(f"{key}: max {_MAX_FIELD_LEN} characters.")
    if "ignore_secrets" in answers and not isinstance(answers["ignore_secrets"], bool):
        errors.append("ignore_secrets: must be a boolean.")
    if "platforms" in answers:
        platforms = answers["platforms"]
        if not (isinstance(platforms, list)
                and all(isinstance(p, str) and 0 < len(p) <= _MAX_FIELD_LEN for p in platforms)):
            errors.append("platforms: must be a list of non-empty strings.")
    if isinstance(providers, list) and not all(isinstance(p, str) for p in providers):
        errors.append("providers: entries must be strings.")
    return errors


def build_setup_config(answers: dict, agent_meta_root: Path) -> dict:
    """Assemble the project.yaml config dict from setup answers.

    No prompts, writes or prints; only reads the VERSION file.

    Required keys: name, prefix, providers, git_platform. All others fall back
    to the wizard defaults. Callers should run validate_setup_answers first.
    """
    name = answers["name"]
    dev_commands = answers.get("dev_commands", "bun run build")
    project_context = answers.get("project_context", f"{name} — short description.")
    # Issue #1683: project.description seeds {{PROJECT_DESCRIPTION}} (#1037);
    # the wizard has only its short-description answer, so reuse it unless a
    # distinct description was supplied (Admin-UI/API caller).
    project_description = (
        answers.get("description") or project_context or f"{name} — short description."
    )
    test_commands = answers.get("test_commands", "bun test")
    config: dict = {
        "agent-meta-version": _read_version(agent_meta_root),
        "ai-providers": list(answers["providers"]),
        "roles": [
            "orchestrator",
            "agent-meta-manager",
            "developer",
            "documenter",
            "meta-feedback",
            "log-analyzer",
            "git"
        ]
    }
    platforms = list(answers.get("platforms") or [])
    if platforms:
        config["platforms"] = platforms

    if answers.get("ignore_secrets", True):
        config["gitignore"] = {"custom_entries": list(_SECRET_GITIGNORE_PATTERNS)}

    provider_options = answers.get("provider_options")
    if isinstance(provider_options, Mapping) and provider_options:
        config["provider-options"] = copy.deepcopy(dict(provider_options))

    config["dod-preset"] = answers.get("dod_preset", "standard")
    config["project"] = {
        "name": name,
        "prefix": answers["prefix"],
        "short": answers.get("short") or name,
        "description": project_description,
    }
    config["variables"] = {
        "PROJECT_CONTEXT": project_context,
        "PROJECT_GOAL": f"Primary goal of {name}.",
        "PROJECT_LANGUAGES": answers.get("project_languages", "TypeScript"),
        "COMMUNICATION_LANGUAGE": answers.get("communication_language", "English"),
        "USER_INPUT_LANGUAGE": answers.get("user_input_language", "English"),
        "DOCS_LANGUAGE": answers.get("docs_language", "English"),
        "INTERNAL_DOCS_LANGUAGE": answers.get("internal_docs_language", "English"),
        "CODE_LANGUAGE": answers.get("code_language", "English"),
        "AGENT_META_REPO": answers.get("agent_meta_repo", "Popoboxxo/agent-meta"),
        "GIT_PLATFORM": answers["git_platform"],
        "GIT_REMOTE_URL": answers.get("git_remote", ""),
        "GIT_MAIN_BRANCH": answers.get("git_branch", "main"),
        "DEV_COMMANDS": dev_commands,
        # Issue #1683: TEST_COMMAND (context metadata/release) and TEST_COMMANDS
        # (tester/documenter) are the same project setting; the wizard writes
        # both so neither generated path falls back to a placeholder.
        "TEST_COMMAND": test_commands,
        "TEST_COMMANDS": test_commands,
        "BUILD_COMMANDS": dev_commands,
        "CODE_CONVENTIONS": "- TypeScript ES6+, no `any`, no `var`",
        "ARCHITECTURE": "src/\\n  index.ts  # Entry-Point",
        "REQ_CATEGORIES": "- Core features\\n- Non-functional requirements",
    }
    return config


# ---------------------------------------------------------------------------
# Wizard
# ---------------------------------------------------------------------------

def run_setup_wizard(
    agent_meta_root: Path,
    project_root: Path,
    target_config: Path,
    dry_run: bool,
) -> dict:
    """Run the interactive setup wizard and return the generated config dict."""
    if not _YAML_AVAILABLE:
        print(
            "ERROR: PyYAML not installed but required for --setup wizard. "
            "Run: pip install pyyaml",
            file=sys.stderr,
        )
        sys.exit(1)

    print("\n" + "=" * 60)
    print("  agent-meta Setup-Wizard")
    if not _QUESTIONARY_AVAILABLE:
        print("  Tip: For arrow key support, install: pip install questionary")
    print("  Abort: Ctrl+C")
    print("=" * 60)

    # ------------------------------------------------------------------
    # Phase 1: Pflichtfelder (Mandatory)
    # ------------------------------------------------------------------
    _section("1. Project Identity")
    print("  INFO: This defines the core identity of your project.")
    name = _ask("Project Name (kebab-case)", default="my-project",
                validator=_validate_nonempty)
    prefix = _ask(
        "Extension Prefix (2-6 chars, e.g., 'mp' for 'my-project')",
        default=name[:3].lower().replace("-", ""),
        validator=_validate_prefix,
    )
    short = _ask("Display Name", default=name)

    _section("2. AI Providers")
    print("  INFO: Select the AI providers you plan to use for your agents.")
    from .providers import load_providers_config
    from .surface_view import declared_surface_profiles, default_surface_profile
    registry = load_providers_config(agent_meta_root)
    valid_providers = list(registry.keys())
    providers_raw = _ask_list("Active AI Providers", default=["Claude"], choices=valid_providers)
    providers = [p for p in providers_raw if p in valid_providers]
    if not providers:
        print("  ! No valid providers selected — using Claude as default.")
        providers = ["Claude"]

    # #1680: providers declaring surface-profiles get an explicit profile
    # choice, defaulting to the deterministic provider-block match.
    provider_options: dict[str, dict[str, str]] = {}
    for provider in providers:
        entry = registry.get(provider)
        choices = sorted(str(name) for name in declared_surface_profiles(entry))
        if not choices:
            continue
        default_profile = default_surface_profile(entry) or choices[0]
        chosen = _ask_choice(
            f"Surface profile for {provider}", choices, default=default_profile)
        provider_options[provider] = {"surface-profile": chosen}

    _section("3. Git Configuration")
    print("  INFO: Used by agents to interact with your repository.")
    git_platform = _ask_choice("Git Platform", GIT_PLATFORMS, default="GitHub")
    git_remote = _ask("Remote URL (e.g., https://github.com/owner/repo)", default="")
    git_branch = _ask("Main Branch", default="main")

    print("\n  INFO: Protects against accidentally committed secrets in your own code")
    print("  (not just framework files) -- .gitignore only affects untracked files;")
    print("  already-committed secrets still need rotation + history rewrite.")
    ignore_secrets = _ask_choice(
        "Automatically .gitignore typical secret patterns "
        "(.env*, *.pem, *.key, credentials*.json, secret*.y*ml)?",
        ["yes", "no"],
        default="yes",
    )

    # ------------------------------------------------------------------
    # Phase 2: Entscheidung
    # ------------------------------------------------------------------
    print("\n" + "=" * 60)
    print("  INFO: The following details configure languages, commands, and architecture.")
    do_optional = _ask_choice(
        "Do you want to configure optional details now?\n  (If 'no', defaults will be used. You can ask @agent-meta-manager to do this later!)",
        ["yes", "no"],
        default="no"
    )

    # Standardwerte (Kür-Felder)
    platforms = []
    dod_preset = "standard"
    comm_lang = "English"
    input_lang = "English"
    docs_lang = "English"
    internal_lang = "English"
    code_lang = "English"
    agent_meta_repo = "Popoboxxo/agent-meta"
    project_context = f"{name} — short description."
    project_langs = "TypeScript"
    dev_commands = "bun run build"
    test_commands = "bun test"

    # ------------------------------------------------------------------
    # Phase 3: Optionale Felder (Wenn Ja)
    # ------------------------------------------------------------------
    if do_optional == "yes":
        _section("4. Platform (optional)")
        print("  INFO: Activate platform-specific agent layers (e.g., 'sharkord'). Leave empty if not needed.")
        platform_raw = _ask("Platform(s) — comma-separated or empty", default="")
        platforms = [p.strip() for p in platform_raw.split(",") if p.strip()] if platform_raw else []

        _section("5. Quality Profile (DoD-Preset)")
        print("  INFO: Defines the strictness of the Definition of Done checks.")
        print("  full              — REQ-IDs, tests, CODEBASE_OVERVIEW required")
        print("  standard          — Tests required, REQ-IDs optional")
        print("  rapid-prototyping — All checks disabled for fast iteration")
        dod_preset = _ask_choice(
            "DoD-Preset", DOD_PRESETS,
            default=_platform_prefill(agent_meta_root, platforms, "dod-preset", "standard"),
        )

        _section("6. Languages")
        print("  INFO: Define the languages used by agents for different types of communication.")
        comm_lang = _ask("Agent→User Language (COMMUNICATION_LANGUAGE)", default="English")
        input_lang = _ask("User→Agent Language (USER_INPUT_LANGUAGE)", default="English")
        docs_lang = _ask("External Docs Language (DOCS_LANGUAGE)", default="English")
        internal_lang = _ask(
            "Internal Docs Language (INTERNAL_DOCS_LANGUAGE)",
            default="English",
        )
        code_lang = _ask("Code/Commit Language (CODE_LANGUAGE)", default="English")

        _section("7. Project Variables")
        print("  INFO: Technical context and commands for the agents.")
        agent_meta_repo = _ask("agent-meta GitHub Repo (owner/repo)", default="Popoboxxo/agent-meta")
        project_context = _ask("Short Project Description (PROJECT_CONTEXT)", default=f"{name} — short description.")
        project_langs = _ask("Programming Languages (PROJECT_LANGUAGES)", default="TypeScript")
        dev_commands = _ask("Build/Dev Command (DEV_COMMANDS)", default="bun run build")
        test_commands = _ask(
            "Test Command (TEST_COMMANDS)",
            default=_platform_prefill(agent_meta_root, platforms, "TEST_COMMANDS", "bun test"),
        )

    # ------------------------------------------------------------------
    # Assemble config (pure builder, shared with the Admin-UI setup mode)
    # ------------------------------------------------------------------
    answers = {
        "name": name,
        "prefix": prefix,
        "short": short,
        "providers": providers,
        "git_platform": git_platform,
        "git_remote": git_remote,
        "git_branch": git_branch,
        "ignore_secrets": ignore_secrets == "yes",
        "platforms": platforms,
        "dod_preset": dod_preset,
        "communication_language": comm_lang,
        "user_input_language": input_lang,
        "docs_language": docs_lang,
        "internal_docs_language": internal_lang,
        "code_language": code_lang,
        "agent_meta_repo": agent_meta_repo,
        "project_context": project_context,
        "project_languages": project_langs,
        "dev_commands": dev_commands,
        "test_commands": test_commands,
    }
    if provider_options:
        answers["provider_options"] = provider_options
    config = build_setup_config(answers, agent_meta_root)

    # ------------------------------------------------------------------
    # Preview + write
    # ------------------------------------------------------------------
    print("\n" + "=" * 60)
    print("  Configuration — Preview")
    print("=" * 60)
    _print_config_summary(config)

    if dry_run:
        print("\n  DRY-RUN — no files will be written.")
        return config

    if target_config.exists():
        overwrite = _ask_choice(
            f"\n  {target_config} already exists. Overwrite?",
            ["yes", "no"],
            default="no",
        )
        if overwrite.lower() != "yes":
            print("  Aborted — keeping existing config.")
            sys.exit(0)

    target_config.parent.mkdir(parents=True, exist_ok=True)
    _write_config(target_config, config)
    print(f"\n  ✓ Config written: {target_config}")
    
    print("\n  " + "=" * 60)
    print("  TIP: Now use @agent-meta-manager to activate more agents")
    print("       and fine-tune your project settings!")
    print("  " + "=" * 60 + "\n")

    return config


def _read_version(agent_meta_root: Path) -> str:
    version_file = agent_meta_root / "VERSION"
    if version_file.exists():
        return version_file.read_text(encoding="utf-8").strip()
    return "0.0.0"


def _print_config_summary(config: dict) -> None:
    proj = config.get("project", {})
    vars_ = config.get("variables", {})
    print(f"  Project:    {proj.get('name')}  [prefix: {proj.get('prefix')}]")
    print(f"  Providers:  {', '.join(config.get('ai-providers', []))}")
    print(f"  Platform:   {', '.join(config.get('platforms', [])) or '(none)'}")
    print(f"  DoD-Preset: {config.get('dod-preset', 'standard')}")
    print(f"  Language:   {vars_.get('COMMUNICATION_LANGUAGE')} / {vars_.get('DOCS_LANGUAGE')}")
    print(f"  Git:        {vars_.get('GIT_PLATFORM')} — {vars_.get('GIT_REMOTE_URL') or '(not set)'}")


def _render_config_document(config: dict) -> str:
    """Return the full project.yaml text (header comment + YAML body)."""
    header = (
        "# agent-meta project.yaml — generated by --setup wizard\n"
        "# Edit this file to customize variables and settings.\n"
        "# Then run: py .agent-meta/scripts/sync.py\n\n"
    )
    from .io import yaml_dump_preserving_multiline
    body = yaml_dump_preserving_multiline(yaml, config, allow_unicode=True,
                                          sort_keys=False, default_flow_style=False)
    return header + body


def _harden_meta_config_siblings(path: Path) -> None:
    """Best-effort owner-only chmod for ``.meta-config`` siblings of ``path``.

    Issue #1355: the fd-based branch of :func:`_write_config` must not touch
    ``path`` again — ``os.fchmod`` already restricted the exact inode it wrote
    to, and any later ``os.chmod(path)`` would re-open the very symlink window
    that branch exists to close. The ``plugin-catalog.yaml`` sibling is
    therefore hardened separately, through its directory entry only, exactly
    like :func:`lib.permissions.harden_admin_config_files` does after the
    path-based write (issue #864).

    The containing directory is healed to ``0700`` as well (Issue #1594,
    review finding F-6): a ``0600`` file in a ``0755`` ``.meta-config`` reveals
    which config files exist and lets anyone with directory write access swap
    them out. The path-based branch already does this through
    ``harden_admin_config_files``; the fd branch wrote straight to its own
    descriptor, so it has to do it explicitly.
    """
    from .permissions import (
        _ADMIN_CONFIG_SIBLINGS,
        ensure_private_dir,
        restrict_owner_only,
    )
    if path.parent.name != ".meta-config":
        return
    ensure_private_dir(path.parent)
    for name in _ADMIN_CONFIG_SIBLINGS:
        sibling = path.parent / name
        if sibling != path:
            restrict_owner_only(sibling)  # soft no-op when absent


def _write_config(path: Path, config: dict, *, fd: int | None = None) -> None:
    """Write config as YAML with a short header comment.

    ``fd`` (issue #1355): when given, the payload is written straight to that
    already-open descriptor instead of re-opening ``path``. This closes the
    defense-in-depth gap in the Admin-UI setup route, where the temp file was
    created with ``O_CREAT|O_EXCL`` and then re-opened by path: a symlink
    swapped in between would have redirected the write to an attacker-chosen
    target. **The caller hands ownership of ``fd`` over** — this function
    always closes it, on success as well as on any failure.
    """
    if not _YAML_AVAILABLE:
        if fd is not None:
            try:
                os.close(fd)  # we own it now — never leak the descriptor
            except OSError:
                pass
        print(
            "ERROR: PyYAML not installed but required for --setup wizard. "
            "Run: pip install pyyaml",
            file=sys.stderr,
        )
        sys.exit(1)
    from .io import invalidate_yaml_cache
    if fd is not None:
        from .permissions import OWNER_ONLY_MODE
        try:
            handle = os.fdopen(fd, "w", encoding="utf-8", newline="\n")
        except OSError:
            try:
                os.close(fd)  # fdopen failed — the descriptor is still ours
            except OSError:
                pass
            raise
        with handle:  # closes fd on success and on any write failure
            # Defense in depth: narrow the mode *before* the first payload byte
            # is written, so not even a partial write is group/world-readable.
            if hasattr(os, "fchmod"):
                try:
                    os.fchmod(handle.fileno(), OWNER_ONLY_MODE)
                except OSError:
                    pass  # best-effort, mirrors restrict_owner_only()
            handle.write(_render_config_document(config))
        invalidate_yaml_cache(path)
        _harden_meta_config_siblings(path)
        return
    path.write_text(_render_config_document(config), encoding="utf-8")
    invalidate_yaml_cache(path)
    # Issue #864: project.yaml may hold a plaintext admin token — match the
    # Admin-UI save path and restrict it to owner-only (best-effort).
    from .permissions import harden_admin_config_files
    harden_admin_config_files(path)
