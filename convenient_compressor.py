"""
Convenient Compressor - shrink game screenshots and videos for cloud upload.

Start it with scripts/dev.bat or run.bat, or:  py convenient_compressor.py
The program itself lives in the compressor/ folder.
"""

import os
import sys

if sys.version_info < (3, 8):
    print("Convenient Compressor needs Python 3.8 or newer. You have %s." % sys.version.split()[0])
    print("Get a newer one from https://www.python.org/downloads/")
    input("Press Enter to close...")
    sys.exit(1)

# ---- the Turbo scan helper (only used by the .exe; from source turbo.py runs itself) ----
if __name__ == "__main__" and len(sys.argv) == 4 and sys.argv[1] == "--turbo-helper":
    from compressor.turbo import helper_main
    helper_main(sys.argv[2], sys.argv[3])
    sys.exit(0)

# ---- file/folder pickers run as a tiny separate process (tkinter likes the main thread) ----
if __name__ == "__main__" and ("--pick" in sys.argv or "--pickfiles" in sys.argv):
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception:
        sys.exit(2)
    root = tk.Tk()
    root.withdraw()
    try:
        root.attributes("-topmost", True)
    except Exception:
        pass
    if "--pickfiles" in sys.argv:
        kind = sys.argv[sys.argv.index("--pickfiles") + 1]
        if kind == "video":
            ft = [("Videos", "*.mp4 *.mov *.mkv *.avi *.wmv *.m4v *.webm *.ts *.mts *.m2ts *.flv")]
        else:
            ft = [("Images", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff")]
        out = "\n".join(filedialog.askopenfilenames(title="Choose files", filetypes=ft + [("All files", "*.*")]))
    else:
        out = filedialog.askdirectory(title="Choose a folder", mustexist=True)
    root.destroy()
    if out:
        if "--out" in sys.argv:
            with open(sys.argv[sys.argv.index("--out") + 1], "wb") as _f:
                _f.write(out.encode("utf-8"))
        else:
            sys.stdout.buffer.write(out.encode("utf-8"))
            sys.stdout.buffer.flush()
    sys.exit(0)

from compressor.core import APP_DIR, APP_TITLE, FROZEN, LOG, _fatal, _pause
from compressor.images import find_handbrake, install_handbrake
from compressor.selftest import selftest
from compressor.server import main

if __name__ == "__main__":
    if "--selftest" in sys.argv:
        _lines = ["[%s] %s - %s" % ("OK" if _c["ok"] else "FAIL", _c["name"], _c["detail"]) for _c in selftest()]
        print("\n".join(_lines))
        if FROZEN:  # no console in the .exe: leave the result in a text file next to it
            with open(os.path.join(APP_DIR, "selftest.txt"), "w", encoding="utf-8") as _f:
                _f.write("\n".join(_lines) + "\n")
        _pause()
        sys.exit(0)
    if "--setup-handbrake" in sys.argv:
        _hb = find_handbrake()
        if _hb:
            print("HandBrakeCLI (for videos) found:", _hb)
        else:
            print("HandBrakeCLI (needed for videos) was not found. Downloading it now (about 20 MB)...")
            try:
                install_handbrake(print)
            except Exception as _e:  # noqa
                print("Could not install HandBrakeCLI automatically:", _e)
                print("Videos will be skipped until HandBrakeCLI.exe is next to this program")
                print("(handbrake.fr > Downloads > Command line). Images work without it.")
        sys.exit(0)
    try:
        main()
    except Exception as _e:  # noqa
        try:
            LOG.exception("fatal error at start-up")
        except Exception:
            pass
        _fatal("%s could not start:\n\n%s\n\nMore details are in the logs folder next to the program." % (APP_TITLE, _e))
        raise
