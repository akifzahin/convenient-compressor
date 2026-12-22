"""Log tail and debug information."""
import os
import platform
import sys
from .core import BASE_DIR, HEIC_OK, Image, JOB, OPT, REPORT_DIR, VERSION
from .images import find_handbrake, hb_version
from .state import DB_PATH, LOG_PATH, _DB, db_counts


def log_tail(n=80):
    try:
        with open(LOG_PATH, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 30000))
            return f.read().decode("utf-8", "replace").splitlines()[-n:]
    except OSError:
        return []


def debug_info():
    try:
        import tkinter  # noqa
        tk_ok = True
    except Exception:
        tk_ok = False
    hb = find_handbrake()
    try:
        pil_v = Image.__version__ if hasattr(Image, "__version__") else __import__("PIL").__version__
    except Exception:
        pil_v = "?"
    return {"version": VERSION, "python": "%s (%s)" % (sys.version.split()[0], sys.executable),
            "platform": platform.platform(), "cpus": os.cpu_count(), "pillow": pil_v,
            "webp": bool(__import__("PIL.features", fromlist=["x"]).check("webp")), "tkinter": tk_ok,
            "handbrake": (hb + " - " + hb_version(hb)) if hb else "not found",
            "program_folder": BASE_DIR, "database": DB_PATH + ("" if _DB["persistent"] else " (NOT saved: %s)" % _DB["error"]),
            "database_rows": db_counts(), "log_file": LOG_PATH, "reports_folder": REPORT_DIR,
            "heic": HEIC_OK, "options": dict(OPT), "gpu_fallback_active": JOB["gpu_broken"],
            "log_tail": log_tail()}
