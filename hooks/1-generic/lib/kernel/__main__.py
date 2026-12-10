"""``python3 -m kernel``: NormEvent JSON on stdin, Decision JSON on stdout."""
from __future__ import annotations

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], sys.stdin.read()))
