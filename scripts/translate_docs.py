#!/usr/bin/env python3
"""Translate German documentation under ``docs/`` to English with Gemini.

Optional developer/tooling script -- it is **not** part of the sync/runtime
import path and is never imported by ``scripts/sync.py`` or ``scripts/lib``.

It needs the third-party package ``google-generativeai`` and a
``GEMINI_API_KEY``. That dependency is a documented dev-/tool exception to the
"no external Python dependencies except PyYAML" convention (ADR 0013,
``docs/adr/0013-google-generativeai-dev-tool-ausnahme.md``): the import is lazy
and guarded, so importing this module always works -- only an actual
translation run without the package reports an actionable error.

Install: pip install google-generativeai
"""
import os
import sys
import tempfile
from pathlib import Path

_MISSING_DEP_MESSAGE = (
    "google-generativeai is not installed. "
    "Install it with: pip install google-generativeai "
    "(and set GEMINI_API_KEY)."
)

_model = None


class OptionalDependencyError(RuntimeError):
    """Raised when an optional third-party tool dependency is missing."""


def _load_model():
    """Import and configure the Gemini client on first use, then reuse it.

    The import lives here instead of the module top so that importing this
    script stays dependency-free; the package is only required when a
    translation actually runs.
    """
    global _model
    if _model is not None:
        return _model
    try:
        import google.generativeai as genai
    except ImportError as exc:
        raise OptionalDependencyError(_MISSING_DEP_MESSAGE) from exc
    genai.configure(api_key=os.environ.get("GEMINI_API_KEY"))
    # Use Gemini 1.5 Flash for fast, cheap translation.
    _model = genai.GenerativeModel("gemini-1.5-flash")
    return _model


def translate_markdown(file_path):
    print(f"Translating {file_path}...")
    content = Path(file_path).read_text(encoding="utf-8")

    prompt = f"""
    Translate the following technical documentation from German to English.
    Maintain all Markdown formatting, code blocks, links, and technical terms.
    Do NOT translate variable names, file paths, or CLI flags.

    Document content:
    {content}
    """

    target = Path(file_path)
    tmp_name = None
    try:
        response = _load_model().generate_content(prompt)
        translated_content = response.text
        # Write to a temp file in the same directory and atomically replace the
        # source so a failed write never truncates the original document.
        fd, tmp_name = tempfile.mkstemp(
            dir=str(target.parent), prefix=target.name + ".", suffix=".tmp"
        )
        with os.fdopen(fd, "w", encoding="utf-8") as tmp_file:
            tmp_file.write(translated_content)
        os.replace(tmp_name, target)
        tmp_name = None
        print(f"✅ Success: {file_path}")
        return True
    except Exception as e:  # noqa: BLE001
        print(f"❌ Failed to translate {file_path}: {e}")
        return False
    finally:
        if tmp_name is not None:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass


def main(docs_dir=None):
    if docs_dir is None:
        docs_dir = Path(__file__).resolve().parent.parent / "docs"
    else:
        docs_dir = Path(docs_dir)
    docs_dir = docs_dir.resolve()

    # Find all markdown files in docs/
    md_files = sorted(str(path) for path in docs_dir.rglob("*.md"))

    print(f"Found {len(md_files)} markdown files in {docs_dir}.")

    api_dir = docs_dir / "api"
    pending = [
        md_file for md_file in md_files
        if api_dir not in Path(md_file).resolve().parents
    ]
    if pending:
        # Fail once with an actionable message instead of once per file.
        try:
            _load_model()
        except OptionalDependencyError as exc:
            print(f"❌ {exc}", file=sys.stderr)
            return 1

    errors = 0
    for md_file in md_files:
        # Skip already translated API files (path-normalized, OS-independent)
        if api_dir in Path(md_file).resolve().parents:
            continue
        if not translate_markdown(md_file):
            errors += 1

    print("Translation process finished.")
    return 1 if errors else 0


if __name__ == "__main__":
    if not os.environ.get("GEMINI_API_KEY"):
        print(
            "GEMINI_API_KEY is not set; export it before running this script.",
            file=sys.stderr,
        )
        sys.exit(1)
    sys.exit(main())
