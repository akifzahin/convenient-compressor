"""Opening the interface."""
import os
import subprocess
import sys
import webbrowser
from .core import FROZEN, LOG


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
