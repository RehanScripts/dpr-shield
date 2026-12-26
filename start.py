"""Set up and run DPR Shield with one command: python start.py

Creates a virtual environment, installs what is missing, builds the web pages
once, then serves everything at http://localhost:8000.
"""
import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENV = ROOT / ".venv"
PY = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
WEB = ROOT / "frontend"


def run(*cmd, cwd=ROOT):
    subprocess.run([str(c) for c in cmd], cwd=cwd, check=True)


def newest(folder: Path) -> float:
    return max((p.stat().st_mtime for p in folder.rglob("*") if p.is_file()), default=0)


def main() -> None:
    if sys.version_info < (3, 10):
        sys.exit("Python 3.10 or newer is needed.")
    if not PY.exists():
        print("Creating the Python environment...")
        venv.create(ENV, with_pip=True)
    stamp, wanted = ENV / ".installed", ROOT / "backend/requirements.txt"
    if not stamp.exists() or stamp.read_text() != wanted.read_text():
        print("Installing Python packages...")
        run(PY, "-m", "pip", "install", "-q", "-r", wanted)
        stamp.write_text(wanted.read_text())
    built = WEB / "dist/index.html"
    if not built.exists() or built.stat().st_mtime < newest(WEB / "src"):
        npm = shutil.which("npm")
        if not npm:
            sys.exit("Node.js 20.19 or newer is needed to build the web pages. Get it from https://nodejs.org and run this again.")
        print("Building the web pages...")
        run(npm, "ci", "--no-audit", "--no-fund", cwd=WEB)
        run(npm, "run", "build", cwd=WEB)
    port = os.environ.get("PORT", "8000")
    print(f"\nOpen http://localhost:{port}  (Ctrl+C stops it)\n")
    try:
        run(PY, "-m", "uvicorn", "app.main:app", "--host", os.environ.get("HOST", "127.0.0.1"), "--port", port, cwd=ROOT / "backend")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
