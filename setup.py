"""Prepare this computer: python setup.py (safe to run again).

It installs the packages in .venv, creates .env and loads the finished sample campaigns.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def install():
    if not PYTHON.exists():
        print("Creating .venv ...", flush=True)
        subprocess.check_call([sys.executable, "-m", "venv", str(VENV)])
    print("Installing packages (this can take a few minutes) ...", flush=True)
    code = subprocess.call([str(PYTHON), "-m", "pip", "install", "-q", "--disable-pip-version-check",
                            "-r", str(ROOT / "requirements.txt")])
    if code:
        hint = ("\nThis folder's path is long, which breaks some Windows packages. Move the project to a "
                "short path such as C:\\content-engine and try again."
                if os.name == "nt" and len(str(ROOT)) > 80 else "")
        sys.exit(f"The packages could not be installed. See the message above.{hint}")


def claude_status() -> str:
    local = Path.home() / ".local" / "bin" / ("claude.exe" if os.name == "nt" else "claude")
    command = shutil.which("claude") or (str(local) if local.is_file() else None)
    if not command:
        return ("not installed. You can view, edit, approve and publish without it. To create content, "
                "install it from https://code.claude.com/docs/en/setup")
    try:
        done = subprocess.run([command, "auth", "status"], capture_output=True, text=True, timeout=30)
        if json.loads(done.stdout).get("loggedIn"):
            return "ready"
    except (OSError, subprocess.TimeoutExpired, ValueError, AttributeError):
        pass
    return "installed but not signed in. To create content, run: claude auth login --claudeai"


def main():
    if sys.version_info < (3, 11):
        sys.exit(f"Python 3.11 or later is needed. This is {sys.version.split()[0]}.")
    install()
    if not (ROOT / ".env").exists():
        shutil.copy(ROOT / ".env.example", ROOT / ".env")
        print("Created .env. Publishing is in dry-run mode.")
    subprocess.check_call([str(PYTHON), str(ROOT / "scripts" / "sample.py"), "load"])
    print(f"Claude Code: {claude_status()}")
    print("\nReady. Open the dashboard with: python run.py")


if __name__ == "__main__":
    main()
