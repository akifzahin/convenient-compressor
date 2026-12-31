"""Builds dist/ConvenientCompressor.exe: one file, no Python or Node needed to run it.

On this PC once:  py -m pip install pyinstaller pillow pillow-heif pywebview
Then:             py scripts/build_exe.py
"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONTEND = os.path.join(ROOT, "frontend")


def main():
    npm = shutil.which("npm")
    if not npm:
        print("Node.js was not found. Install Node.js (LTS) from https://nodejs.org")
        return 1
    try:
        import PyInstaller  # noqa: F401
        import pillow_heif  # noqa: F401
        import webview  # noqa: F401  (the app's own window)
    except ImportError:
        print("Missing build tools. Run:  py -m pip install pyinstaller pillow pillow-heif pywebview")
        return 1
    for command in ([npm, "ci"], [npm, "run", "build"]):
        if subprocess.run(command, cwd=FRONTEND).returncode:
            return 1
    return subprocess.run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--noconsole",
        "--name", "ConvenientCompressor",
        "--icon", os.path.join(FRONTEND, "public", "favicon.ico"),
        "--add-data", os.path.join(FRONTEND, "dist") + os.pathsep + "web",
        "--collect-all", "pillow_heif",  # iPhone HEIC photos
        "--specpath", "build",
        "convenient_compressor.py",
    ], cwd=ROOT).returncode


if __name__ == "__main__":
    sys.exit(main())
