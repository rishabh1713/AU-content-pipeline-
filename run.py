"""Start everything: python run.py (works from any folder).

The first time, it also sets the project up. Then it opens the dashboard in the browser.

The publisher runs while this is open. It sends only approved content, and only in live mode.
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PYTHON = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

if __name__ == "__main__":
    os.chdir(ROOT)  # Streamlit reads its settings from the current folder
    if Path(sys.prefix).resolve() != (ROOT / ".venv").resolve():
        # .env is written after the packages are in, so without it setup never finished.
        if not PYTHON.exists() or not (ROOT / ".env").exists():
            code = subprocess.call([sys.executable, str(ROOT / "setup.py")])
            if code:
                sys.exit(code)
        sys.exit(subprocess.call([str(PYTHON), str(ROOT / "run.py"), *sys.argv[1:]]))
    try:
        from streamlit.web.cli import main
    except ImportError:
        sys.exit("Packages are missing. Run: python setup.py")
    # Localhost only: anyone who can open the dashboard can approve content.
    sys.argv = ["streamlit", "run", str(ROOT / "app" / "dashboard.py"), "--server.address=localhost",
                *sys.argv[1:]]
    # The open pipe tells the publisher when this program ends, however it ends.
    publisher = subprocess.Popen([sys.executable, str(ROOT / "scripts" / "publish.py"), "--loop",
                                  "--with-parent"], stdin=subprocess.PIPE)
    main()
