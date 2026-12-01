"""Portable entry point. Local vendoring is optional; normal venvs work too."""
import sys
from pathlib import Path

vendor = Path(__file__).parent / ".vendor"
if vendor.exists():
    sys.path.insert(0, str(vendor))

from campus.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
