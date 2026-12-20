#!/usr/bin/env python3
"""One command to run Sentinel locally.

Builds the React app the first time (or with --build), then starts the server
on http://localhost:8000.

    python run.py             # build if needed, then serve
    python run.py --build     # always rebuild the React app first
    python run.py --reload    # restart the server when Python files change
"""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

WEB = Path(__file__).resolve().parent / "web"


def build_web(force: bool) -> None:
    if not force and (WEB / "build" / "index.html").exists():
        return
    npm = shutil.which("npm")
    if not npm:
        sys.exit("npm not found. Install Node.js 22 or newer, then run this again.")
    if not (WEB / "node_modules").exists():
        subprocess.run([npm, "ci"], cwd=WEB, check=True)
    subprocess.run([npm, "run", "build"], cwd=WEB, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Sentinel locally")
    parser.add_argument("--build", action="store_true", help="rebuild the React app first")
    parser.add_argument("--reload", action="store_true", help="restart on Python changes")
    args = parser.parse_args()

    build_web(force=args.build)

    import uvicorn

    print("Sentinel is starting on http://localhost:8000")
    uvicorn.run("sentinel.app:app", host="127.0.0.1", port=8000, reload=args.reload)


if __name__ == "__main__":
    main()
