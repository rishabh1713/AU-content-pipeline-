"""Run every test: python tests/run_all.py

Each file runs in its own process with its own temporary tracker, several at a time. Nothing is sent.
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PYTHON = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

running = [(path.stem, subprocess.Popen(
    [str(PYTHON if PYTHON.exists() else sys.executable), "-W", "ignore", "-m", "unittest", f"tests.{path.stem}"],
    cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace"))
    for path in sorted(Path(__file__).parent.glob("test_*.py"))]
failed = 0
for name, process in running:
    output = process.communicate()[0]
    count = next((line for line in output.splitlines() if line.startswith("Ran ")), "Did not run")
    print(f"{'FAILED' if process.returncode else 'OK':7}{name}: {count}")
    if process.returncode:
        failed += 1
        print(output)
sys.exit(1 if failed else 0)
