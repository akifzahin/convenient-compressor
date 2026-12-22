"""Helpers that talk to the desktop: file pickers and opening the browser."""
import os
import subprocess
import sys
import tempfile
import webbrowser
from .core import ENTRY_SCRIPT, FROZEN, LOG


def self_cmd(*args):
    """Command line that starts this program again as a helper: works for 'python file.py' and for the .exe."""
    return [sys.executable] + list(args) if FROZEN else [sys.executable, ENTRY_SCRIPT] + list(args)


def tk_available():
    try:
        import importlib.util

        return importlib.util.find_spec("tkinter") is not None
    except Exception:
        return False


def run_picker(*args):
    """Runs the file/folder dialog helper. Returns (exit code, text); code 2 = no tkinter, use PowerShell dialogs.
    The answer comes back through a temp file because a windowed .exe has no stdout."""
    if not tk_available():
        return 2, ""
    fd, out = tempfile.mkstemp(prefix="pick_", suffix=".txt")
    os.close(fd)
    try:
        r = subprocess.run(self_cmd(*args) + ["--out", out], capture_output=True, timeout=900)
        try:
            with open(out, "r", encoding="utf-8") as f:
                txt = f.read()
        except OSError:
            txt = ""
        return r.returncode, txt
    finally:
        try:
            os.remove(out)
        except OSError:
            pass


def open_ui(url):
    """Opens the interface. The .exe (or --app) uses a plain app window - Edge or Chrome without tabs or address
    bar - and everything else a normal browser tab. --tab forces a tab."""
    if (FROZEN or "--app" in sys.argv) and "--tab" not in sys.argv and os.name == "nt":
        for var in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
            base = os.environ.get(var)
            if not base:
                continue
            for rel in (("Microsoft", "Edge", "Application", "msedge.exe"), ("Google", "Chrome", "Application", "chrome.exe")):
                exe = os.path.join(base, *rel)
                if os.path.isfile(exe):
                    try:
                        subprocess.Popen([exe, "--app=" + url, "--window-size=1200,900"], close_fds=True)
                        return
                    except Exception as e:  # noqa
                        LOG.info("could not open an app window with %s: %s", exe, e)
    webbrowser.open(url)
