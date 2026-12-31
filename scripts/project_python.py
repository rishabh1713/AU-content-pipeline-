"""Import this first in a script to run it with the project's own packages.

`python scripts/intake.py` may start the computer's Python, which lacks them. This starts the script again
with .venv when setup.py has created it.
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PYTHON = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

started = Path(getattr(sys.modules["__main__"], "__file__", None) or "none").resolve()
if started.parent == ROOT / "scripts" and PYTHON.exists() and Path(sys.prefix).resolve() != (ROOT / ".venv").resolve():
    sys.exit(subprocess.call([str(PYTHON), str(started), *sys.argv[1:]]))
