import os
import sys
import tempfile
from pathlib import Path

# To use this script, install: pip install google-generativeai
# and set the environment variable GEMINI_API_KEY.
try:
    import google.generativeai as genai
except ImportError:
    print("Please install google-generativeai: pip install google-generativeai")
    sys.exit(1)

_api_key = os.environ.get("GEMINI_API_KEY")
model = None


def _get_model():
    """Configure the Gemini client lazily (keeps library import side-effect free)."""
    global model
    if model is None:
        genai.configure(api_key=_api_key)
        # Use Gemini 1.5 Flash for fast, cheap translation
        model = genai.GenerativeModel('gemini-1.5-flash')
    return model

def translate_markdown(file_path):
    print(f"Translating {file_path}...")
    content = Path(file_path).read_text(encoding='utf-8')
    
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
        response = _get_model().generate_content(prompt)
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
    if not _api_key:
        print(
            "GEMINI_API_KEY is not set; export it before running this script.",
            file=sys.stderr,
        )
        sys.exit(1)
    sys.exit(main())
