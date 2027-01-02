"""Settings, constants and shared state used by every other part (also checks that Pillow is installed)."""
import hashlib
import logging
from collections import deque
import logging.handlers
import os
import re
import subprocess
import sys
import threading
import time


# ---- running as a packaged .exe (PyInstaller)? Data then lives next to the .exe, not in a temp folder ----
FROZEN = bool(getattr(sys, "frozen", False))
APP_DIR = os.path.dirname(os.path.abspath(sys.executable)) if FROZEN else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # split: project folder, one level above this package
ENTRY_SCRIPT = os.path.join(APP_DIR, "convenient_compressor.py")  # split: the start-up file
APP_TITLE = "Convenient Compressor"

# Where the program keeps its own files (database, settings, logs, reports, downloaded FFmpeg).
# Separate from the code folder so the project stays clean and the .exe can live anywhere.
DATA_DIR = os.environ.get("CC_DATA_DIR") or (
    os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "ConvenientCompressor") if os.name == "nt"
    else os.path.join(os.path.expanduser("~"), ".local", "share", "ConvenientCompressor"))
try:
    os.makedirs(DATA_DIR, exist_ok=True)
except OSError:
    DATA_DIR = APP_DIR  # cannot create it: fall back to the old place next to the program
if sys.stdout is None:  # a windowed .exe has no console: give print() somewhere harmless to go
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")


def _pause():
    """'Press Enter to close' for the console version. Nothing to wait for in the windowed .exe."""
    if FROZEN:
        return
    try:
        input("Press Enter to close...")
    except Exception:
        pass


def _fatal(msg):
    """Tell the person something went wrong: printed, and as a message box in the .exe (it has no console)."""
    print(msg)
    if FROZEN and os.name == "nt":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(0, msg, APP_TITLE, 0x10)
        except Exception:
            pass


VERSION = "v16"
try:
    from PIL import Image, ImageChops, ImageStat
except ImportError as _e:
    print("Convenient Compressor", VERSION)
    print("Pillow could not be loaded by this Python:")
    print("  Python:", sys.executable, sys.version.split()[0])
    print("  Reason:", _e)
    if not FROZEN and not os.environ.get("SQUEEZER_RETRY"):
        print("Trying to install Pillow now...")
        _cmd = [sys.executable, "-m", "pip", "install", "--upgrade"]
        if subprocess.call(_cmd + ["pillow"]) == 0 or subprocess.call(_cmd + ["--user", "pillow"]) == 0:
            _env = dict(os.environ, SQUEEZER_RETRY="1")
            sys.exit(subprocess.call([sys.executable, ENTRY_SCRIPT] + sys.argv[1:], env=_env))
    print("Could not fix this automatically. Please send me everything printed above, and the output of:")
    print('  "%s" -m pip install pillow' % sys.executable)
    if FROZEN:
        _fatal("This build is missing Pillow, so it cannot work with images.\n\n%s" % _e)
    else:
        _pause()
    sys.exit(1)

try:
    from PIL import features as _features

    if not _features.check("webp"):
        print("Your Pillow was built without WebP support. Fix:  python -m pip install --upgrade pillow")
        _pause()
        sys.exit(1)
except ImportError:
    pass

HEIC_OK = False
try:  # optional: lets the program read iPhone/Android .heic photos
    import pillow_heif

    pillow_heif.register_heif_opener()
    HEIC_OK = True
except Exception:
    pass

EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}
if HEIC_OK:
    EXTS |= {".heic", ".heif"}


def several_pictures(im):
    """An animation or a file with pages. (A phone's JPEG can carry a hidden second picture: that doesn't count.)"""
    return im.format in ("PNG", "TIFF", "GIF", "WEBP") and getattr(im, "n_frames", 1) > 1


VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".wmv", ".m4v", ".webm", ".ts", ".mts", ".m2ts", ".flv"}
# key -> (official HandBrake preset name, output suffix, short label)
VIDEO_PRESETS = {
    "gameplay": ("Very Fast 480p30", "_cc480p", "480p30"),
    "balanced": ("Fast 1080p30", "_cc1080p", "1080p30"),
    "high": ("HQ 1080p30 Surround", "_cc1080p_hq", "HQ 1080p30"),
    "keep4k": ("Fast 2160p60 4K HEVC", "_cc4k_hevc", "4K HEVC"),
}
# Our copies carry "_cc", so a download that merely ends in "_720p" is not taken for one.
OUT_SUFFIX_RE = re.compile(r"_cc(\d{3,4}p|full|4k_hevc|hb|small)(_hq)?(_gpu|_slow)?(_h264|_av1)?(_\d+)?$")
# Copies made before the mark. The name alone proves nothing, so more is needed to skip one.
OLD_SUFFIX_RE = re.compile(r"_(small|(480p|720p|1080p|1440p|2160p|full|4k_hevc|hb)(_hq)?(_gpu|_slow)?(_h264|_av1)?)(_\d+)?$")
ENC_METHOD = [5]  # WebP encoder effort for real runs (0 fastest .. 6 smallest)
GPU_Q = {"gameplay": 30, "balanced": 28, "high": 24, "keep4k": 28, "custom": 28}  # NVENC quality fallback values
# choices from the Options box (set by /api/start for each run)
OPT = {"protect": True, "min_img_kb": 0, "skip_hevc": False, "min_vmbps": 0.0, "meta": "keep", "gpu": False, "after": "none", "effort": 5, "workers": 0, "vmode": "cpu", "engine": "auto", "imgfmt": "webp", "vcodec": "hevc", "maxside": 0, "recycle": False, "replace": False, "stop_after": 0.0, "height": 1080, "fps": 0, "copy_rest": False, "roots": []}
BASE_DIR0 = DATA_DIR
_EMPTY_SRC = {"folders": [], "files": [], "rec": True, "label": ""}
REPORT_DIR = os.path.join(DATA_DIR, "reports")
RUNS = {}  # run id -> metadata for the report
RUN_ID = [0]
HB_CUSTOM = [""]
SKIP_DIRS = {"$recycle.bin", "system volume information", "_squeezer_originals"}

# ladder = qualities to try in order; stops at the first one that meets min_psnr (dB)
PRESETS = {
    "balanced": {"ladder": [90, 95, "lossless"], "min_psnr": 38.0},
    "high": {"ladder": [95, 98, "lossless"], "min_psnr": 42.0},
    "archive": {"ladder": ["lossless"], "min_psnr": None},
    "max": {"ladder": [80, 90], "min_psnr": 34.0},
}

LOCK = threading.Lock()
ITEMS = {}  # id -> item dict
NEXT_ID = [0]
JOB = {"running": False, "results": [], "total": 0, "cancel": threading.Event(), "allow_delete": False, "outdir": "", "cur": None, "vpreset": VIDEO_PRESETS["gameplay"], "already": 0,
       "pause": threading.Event(), "gpu": None, "gpu_broken": False, "vkey": "gameplay", "shutdown": False}
RESERVED = set()
RECENT = deque(maxlen=500)  # (number, level, text) of the latest log lines, for the Log tab
LAST_SEEN = [time.time()]


class Cancelled(Exception):
    pass


def shallow(im):
    """16 bits a channel scaled down to 8. A plain convert turns everything above 255 white."""
    if not im.mode.startswith("I"):
        return im
    deep = im.convert("I")
    if im.mode != "I" or deep.getextrema()[1] > 255:
        deep = deep.point(lambda v: v * (1 / 256))
    return deep.convert("L")


LONGEST_COPY = 250  # characters in a copy's whole path: many players stop at 260, and ".part" still has to fit


def copy_stem(folder, stem, suffix, ext):
    """The copy's name without its ending: name + suffix, with the name cut short if the path would get too long.
    A short code made from the whole name keeps two long names apart, and the same name always gives the same result."""

    def units(text):  # length the way Windows counts it
        return len(text.encode("utf-16-le")) // 2

    room = LONGEST_COPY - units(os.path.join(os.path.abspath(folder), "")) - units(suffix + ext) - 4  # 4: "_999"
    if units(stem) <= room:
        return stem + suffix
    code = "~" + hashlib.sha1(stem.encode("utf-8", "surrogatepass")).hexdigest()[:6]
    cut = stem[: max(room - len(code), 8)]
    while units(cut) > max(room - len(code), 8):
        cut = cut[:-1]
    return cut.rstrip(" .") + code + suffix


def _thumb(p):
    with Image.open(p) as im:
        try:
            im.draft("RGB", (96, 96))
        except Exception:
            pass
        im = shallow(im).convert("RGB")
        im.thumbnail((24, 24))
        return im.copy()


def same_picture(thumb_a, path_b):
    """True when path_b shows the same picture as thumb_a (tiny-thumbnail comparison)."""
    try:
        tb = _thumb(path_b)
        ta = thumb_a
        if ta.size != tb.size:
            tb = tb.resize(ta.size)
        d = ImageStat.Stat(ImageChops.difference(ta, tb)).mean
        return sum(d) / len(d) < 8.0
    except Exception:
        return False


BASE_DIR = DATA_DIR

LOG = logging.getLogger("squeezer")
