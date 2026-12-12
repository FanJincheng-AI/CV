"""Absolute executable entrypoint; independent of current directory and global PYTHONPATH."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cv_workbench.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
