import glob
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

genai.configure(api_key=os.environ.get("GEMINI_API_KEY"))

# Use Gemini 1.5 Flash for fast, cheap translation
model = genai.GenerativeModel('gemini-1.5-flash')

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
        response = model.generate_content(prompt)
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
        docs_dir = Path(__file__).parent.parent / "docs"
    else:
        docs_dir = Path(docs_dir)

    # Find all markdown files in docs/
    md_files = glob.glob(str(docs_dir / "**" / "*.md"), recursive=True)

    print(f"Found {len(md_files)} markdown files in {docs_dir}.")

    errors = 0
    for md_file in md_files:
        # Skip already translated API files
        if "docs\\api\\" in md_file or "docs/api/" in md_file:
            continue
        if not translate_markdown(md_file):
            errors += 1

    print("Translation process finished.")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
