"""
Convenient Compressor - shrink game screenshots for cloud upload.

Double-click run.bat (or run:  python convenient_compressor.py).
Needs Python 3.8+ and Pillow (pip install pillow). Nothing leaves your PC.

Flow: pick folders -> scan -> compress to WebP (originals untouched)
      -> review size / quality / before-after -> confirm -> originals go to the Recycle Bin.
"""
import sys
import os

# ---- running as a packaged .exe (PyInstaller)? Data then lives next to the .exe, not in a temp folder ----
FROZEN = bool(getattr(sys, "frozen", False))
APP_DIR = os.path.dirname(os.path.abspath(sys.executable)) if FROZEN else os.path.dirname(os.path.abspath(__file__))
APP_TITLE = "Convenient Compressor"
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


if sys.version_info < (3, 8):
    print("Convenient Compressor needs Python 3.8 or newer. You have %s." % sys.version.split()[0])
    print("Get a newer one from https://www.python.org/downloads/")
    input("Press Enter to close...")
    sys.exit(1)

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

import csv
import html as _html
import json
import re
import time
import math
import shutil
import secrets
import threading
import subprocess
import webbrowser
import io
import hashlib
import base64
import itertools
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, unquote
from concurrent.futures import ThreadPoolExecutor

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
            sys.exit(subprocess.call([sys.executable, os.path.abspath(__file__)] + sys.argv[1:], env=_env))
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
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".wmv", ".m4v", ".webm", ".ts", ".mts", ".m2ts", ".flv"}
# key -> (official HandBrake preset name, output suffix, short label)
VIDEO_PRESETS = {
    "gameplay": ("Very Fast 480p30", "_480p", "480p30"),
    "balanced": ("Fast 1080p30", "_1080p", "1080p30"),
    "high": ("HQ 1080p30 Surround", "_1080p_hq", "HQ 1080p30"),
    "keep4k": ("Fast 2160p60 4K HEVC", "_4k_hevc", "4K HEVC"),
}
OUT_SUFFIX_RE = re.compile(r"_(480p|1080p|1080p_hq|4k_hevc|hb)(_gpu|_slow)?(_h264)?(_\d+)?$")
ENC_METHOD = [5]  # WebP encoder effort for real runs (0 fastest .. 6 smallest)
GPU_Q = {"gameplay": 30, "balanced": 28, "high": 24, "keep4k": 28, "custom": 28}  # NVENC quality fallback values
# choices from the Options box (set by /api/start for each run)
OPT = {"protect": True, "min_img_kb": 0, "skip_hevc": False, "min_vmbps": 0.0, "meta": "keep", "gpu": False, "after": "none", "effort": 5, "workers": 0, "vmode": "cpu", "engine": "auto", "imgfmt": "webp", "vcodec": "hevc"}
BASE_DIR0 = APP_DIR
PROFILES_PATH = os.path.join(BASE_DIR0, "profiles.json")
_EMPTY_SRC = {"folders": [], "files": [], "rec": True, "label": ""}
DEFAULT_PROFILES = {
    "PS5 screenshots": {"preset": "balanced", "opts": {"protect": True, "meta": "keep"}, "image": dict(_EMPTY_SRC)},
    "PS5 videos": {"vpreset": "gameplay", "opts": {"gpu": True, "protect": True}, "video": dict(_EMPTY_SRC)},
    "Phone photos": {"preset": "balanced", "opts": {"protect": True, "min_img_kb": 300, "meta": "keep"}, "image": dict(_EMPTY_SRC)},
    "Phone videos": {"vpreset": "balanced", "opts": {"protect": True, "gpu": True, "min_vmbps": 6}, "video": dict(_EMPTY_SRC)},
}
REPORT_DIR = os.path.join(APP_DIR, "reports")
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
LAST_SEEN = [time.time()]


# ------------------------------------------------------------------ scanning
def scan(folders, recursive, kind, files=()):
    exts = EXTS if kind == "image" else VIDEO_EXTS
    seen, out = set(), []

    def take(p):
        stem, ext = os.path.splitext(os.path.basename(p))
        if os.path.basename(p).startswith(".") or ext.lower() not in exts:
            return
        if kind == "video" and OUT_SUFFIX_RE.search(stem.lower()):
            return  # our own output
        if kind == "image" and ext.lower() in (".jpg", ".jpeg") and re.search(r"_small(_\d+)?$", stem.lower()):
            return  # our own JPEG output
        key = os.path.normcase(os.path.abspath(p))
        if key in seen:
            return
        try:
            if not os.path.isfile(p):
                return
            size = os.path.getsize(p)
        except OSError:
            return
        seen.add(key)
        out.append((os.path.abspath(p), size))

    for fpath in files:
        take(fpath)
    for f in folders:
        f = os.path.abspath(f)
        if not os.path.isdir(f):
            continue
        if recursive:
            walker = os.walk(f)
        else:
            try:
                walker = [(f, [], os.listdir(f))]
            except OSError:
                continue
        for root, dirs, names in walker:
            dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in SKIP_DIRS]
            for fn in names:
                take(os.path.join(root, fn))
    out.sort(key=lambda x: x[0].lower())
    return out


# ------------------------------------------------------------------ compression
class Cancelled(Exception):
    pass


def to_working(im):
    if im.mode in ("RGB", "RGBA"):
        return im
    if im.mode == "P":
        return im.convert("RGBA" if "transparency" in im.info else "RGB")
    if im.mode in ("LA", "PA") or (im.mode == "L" and "transparency" in im.info):
        return im.convert("RGBA")
    return im.convert("RGB")


def psnr(a, b):
    """PSNR in dB between two same-mode, same-size images. 99 = identical."""
    st = ImageStat.Stat(ImageChops.difference(a, b))
    mse = sum(r * r for r in st.rms) / len(st.rms)
    if mse == 0:
        return 99.0
    return min(99.0, 10 * math.log10(255.0 * 255.0 / mse))


def encode(img, q, exif, icc, path, method=None):
    kw = {"method": ENC_METHOD[0] if method is None else method}
    if q == "lossless":
        kw.update(lossless=True, quality=80)
    else:
        kw.update(quality=int(q))
    meta = dict(kw)
    if exif:
        meta["exif"] = exif
    if icc:
        meta["icc_profile"] = icc
    try:
        img.save(path, "WEBP", **meta)
    except Exception:
        img.save(path, "WEBP", **kw)  # retry without metadata


JPEG_LADDER = {"max": [78, 86], "balanced": [88, 93], "high": [94, 97], "archive": [98]}


def run_ladder_jpeg(im, preset, tmp, exif, icc, cancel=None):
    """Same idea as run_ladder but for JPEG output (opens everywhere). im must be RGB. Returns (quality, PSNR)."""
    cfg = PRESETS[preset]
    used, score = None, 0.0
    for q in JPEG_LADDER[preset]:
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        kw = {"quality": q, "optimize": True, "subsampling": 0 if q >= 93 else 2}
        meta = dict(kw)
        if exif:
            meta["exif"] = exif
        if icc:
            meta["icc_profile"] = icc
        try:
            im.save(tmp, "JPEG", **meta)
        except Exception:
            im.save(tmp, "JPEG", **kw)
        with Image.open(tmp) as c0:
            chk = c0.convert("RGB")
            chk.load()
        score = psnr(im, chk)
        used = q
        if cfg["min_psnr"] is None or score >= cfg["min_psnr"]:
            break
    return used, score


SKIP_GAP = 3.0  # dB: when a lossy step misses the target by more than this, the next lossy step cannot rescue it


def run_ladder(im, cfg, tmp, exif, icc, method=None, cancel=None, T=None, skip=True):
    """Try each quality in turn until one meets the target. Returns (quality used, PSNR score, decoded result).
    skip: when a lossy step is hopelessly short of the target, go straight to lossless instead of trying the
    next lossy step (saves a slow encode; the result is still verified, never worse)."""
    ladder = cfg["ladder"]
    used, score, chk, i = None, 0.0, None, 0
    while i < len(ladder):
        q = ladder[i]
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        a = time.perf_counter()
        encode(im, q, exif, icc, tmp, method=method)
        b = time.perf_counter()
        with Image.open(tmp) as c0:
            chk = c0.convert(im.mode)
            chk.load()
        c = time.perf_counter()
        score = psnr(im, chk)
        d = time.perf_counter()
        if T is not None:
            T["encode"] += b - a
            T["check"] += c - b
            T["psnr"] += d - c
        used = q
        if q == "lossless":
            if score >= 99.0:
                break
        elif cfg["min_psnr"] is None or score >= cfg["min_psnr"]:
            break
        elif skip and "lossless" in ladder[i + 1:] and score < cfg["min_psnr"] - SKIP_GAP:
            i = ladder.index("lossless")
            continue
        i += 1
    return used, score, chk


def img_protect(info):
    """Phone photos that WebP cannot hold without losing something. Returns a reason, or ''."""
    x = info.get("xmp") or b""
    if isinstance(x, str):
        x = x.encode("utf-8", "ignore")
    if b"hdrgm" in x or b"GainMap" in x:
        return "Ultra HDR photo - skipped (WebP would drop its HDR layer)"
    if b"MotionPhoto" in x or b"MicroVideo" in x:
        return "Motion Photo - skipped (WebP would drop its video)"
    return ""


def video_skip_reason(info, size):
    if OPT["protect"] and info.get("hdr"):
        return "%s video - skipped (re-encoding would wash out the colours)" % info["hdr"]
    if OPT["skip_hevc"] and info.get("c") in ("H.265", "AV1"):
        return "already %s - skipped" % info["c"]
    d = info.get("d")
    if OPT["min_vmbps"] and d:
        mb = size * 8.0 / d / 1e6
        if mb < OPT["min_vmbps"]:
            return "already small (%.1f Mbps) - skipped" % mb
    return ""


def clean_exif(exif_bytes, mode):
    """keep = everything; gps = remove location only; all = remove everything (the capture date is added back by with_date)."""
    if mode == "keep" or not exif_bytes:
        return exif_bytes
    if mode == "all":
        return None
    try:
        ex = Image.Exif()
        ex.load(exif_bytes)
        if 0x8825 in ex:
            del ex[0x8825]
        return ex.tobytes()
    except Exception:
        return None  # when unsure, drop it rather than leak a location


def wait_if_paused():
    while JOB["pause"].is_set() and not JOB["cancel"].is_set():
        time.sleep(0.3)


def _thumb(p):
    with Image.open(p) as im:
        try:
            im.draft("RGB", (96, 96))
        except Exception:
            pass
        im = im.convert("RGB")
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


def with_date(exif_bytes, mtime):
    """Make sure the EXIF has a capture date (Google Photos sorts by it). Existing dates are kept."""
    try:
        ex = Image.Exif()
        if exif_bytes:
            ex.load(exif_bytes)
        ifd = ex.get_ifd(0x8769)
        if 0x9003 in ifd:
            return exif_bytes
        lt = time.localtime(mtime)
        stamp = time.strftime("%Y:%m:%d %H:%M:%S", lt)
        ifd[0x9003] = stamp
        ifd[0x9004] = stamp
        off = lt.tm_gmtoff or 0
        ifd[0x9011] = "%s%02d:%02d" % ("+" if off >= 0 else "-", abs(off) // 3600, abs(off) % 3600 // 60)
        if 0x0132 not in ex:
            ex[0x0132] = stamp
        return ex.tobytes()
    except Exception:
        return exif_bytes


def set_win_ctime(path, ctime_ns):
    """Windows only: copy the original 'Date created' onto the new file."""
    import ctypes
    from ctypes import wintypes

    k = ctypes.windll.kernel32
    k.CreateFileW.restype = ctypes.c_void_p
    k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                              wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
    k.SetFileTime.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    h = k.CreateFileW(path, 0x100, 7, None, 3, 0x80, None)  # FILE_WRITE_ATTRIBUTES, share all, OPEN_EXISTING
    if not h or h == ctypes.c_void_p(-1).value:
        return
    try:
        ft = ctypes.c_ulonglong(ctime_ns // 100 + 116444736000000000)
        k.SetFileTime(h, ctypes.byref(ft), None, None)
    finally:
        k.CloseHandle(h)


def process(item, preset):
    cancel = JOB["cancel"]
    path = item["path"]
    tmp = None
    reserved = None
    try:
        wait_if_paused()
        if cancel.is_set():
            item["status"] = "cancelled"
            return
        jpeg = OPT.get("imgfmt") == "jpeg"
        sfx, oext = ("_small", ".jpg") if jpeg else ("", ".webp")
        prev = already_done(item, sfx, oext, preset + ("-jpg" if jpeg else ""), JOB["outdir"])
        if prev:
            item.update(prev)
            with LOCK:
                JOB["already"] += 1
            return
        if OPT["min_img_kb"] and item["size"] < OPT["min_img_kb"] * 1024:
            item.update(status="skipped", msg="smaller than %d KB - skipped" % OPT["min_img_kb"])
            return
        target, reserved, skip = alloc_target(path, sfx, oext)
        if skip:
            item.update(status="skipped", msg=skip)
            return
        st = os.stat(path)
        item["mtime_ns"] = st.st_mtime_ns
        cfg = PRESETS[preset]
        with Image.open(path) as im0:
            if OPT["protect"]:
                why = img_protect(im0.info)
                if why:
                    item.update(status="skipped", msg=why)
                    return
            im0.load()
            exif, icc = with_date(clean_exif(im0.info.get("exif"), OPT["meta"]), st.st_mtime), im0.info.get("icc_profile")
            im = to_working(im0)
            if im.mode == "RGBA" and im.getchannel("A").getextrema() == (255, 255):
                im = im.convert("RGB")
            if max(im.size) > 16383:
                item.update(status="skipped", msg="too large for WebP (over 16383 px)")
                return
            tmp = target + ".part"
            if jpeg:
                if im.mode == "RGBA":
                    item.update(status="skipped", msg="has transparency - JPEG can't keep it")
                    return
                used, score = run_ladder_jpeg(im.convert("RGB") if im.mode != "RGB" else im, preset, tmp, exif, icc, cancel=cancel)
            else:
                used, score, _chk = run_ladder(im, cfg, tmp, exif, icc, cancel=cancel)
                _chk = None
            warn = used != "lossless" and cfg["min_psnr"] is not None and score < cfg["min_psnr"]
            if used == "lossless" and score < 99.0:
                raise RuntimeError("lossless check failed")
        new_size = os.path.getsize(tmp)
        if new_size >= item["size"]:
            os.remove(tmp)
            item.update(status="kept", msg="compressed copy was not smaller", psnr=round(score, 1))
            return
        os.replace(tmp, target)
        tmp = None
        try:
            os.utime(target, ns=(st.st_atime_ns, st.st_mtime_ns))  # date modified
            if os.name == "nt":  # date created
                bt = getattr(st, "st_birthtime", None)
                set_win_ctime(target, int(bt * 1e9) if bt else st.st_ctime_ns)
        except Exception:
            pass
        item.update(
            status="warn" if warn else "ok",
            new_path=target,
            new_size=new_size,
            psnr=round(score, 1),
            q="lossless" if used == "lossless" else "q%d" % used,
            msg="",
        )
    except Cancelled:
        item["status"] = "cancelled"
    except Exception as e:  # noqa
        item.update(status="error", msg=str(e)[:160])
        LOG.warning("image failed: %s: %s", path, e, exc_info=True)
    finally:
        if tmp and os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
        if item.get("status") in ("ok", "warn", "kept", "done"):
            db_put(item, item.get("q") if item["status"] == "done" else preset + ("-jpg" if OPT.get("imgfmt") == "jpeg" else ""))
        with LOCK:
            if reserved and not item.get("new_path"):
                RESERVED.discard(reserved)
            JOB["results"].append(dict(item))


def alloc_target(path, suffix, ext):
    """Pick the output path: the first free name (name, name_2, name_3 ...). Nothing is ever overwritten.
    Returns (target, reserved_name_or_None, skip_message_or_None)."""
    d, base = os.path.split(path)
    stem = os.path.splitext(base)[0] + suffix
    outdir = JOB["outdir"] or d
    with LOCK:
        n = 1
        while True:
            target = os.path.join(outdir, stem + ext if n == 1 else "%s_%d%s" % (stem, n, ext))
            if target not in RESERVED and not os.path.exists(target):
                break
            n += 1
            if n > 999:
                return None, None, "too many files with the same name"
        RESERVED.add(target)
        return target, target, None


def find_handbrake():
    here = APP_DIR
    cands = [HB_CUSTOM[0]] if HB_CUSTOM[0] else []
    cands += [os.path.join(here, "HandBrakeCLI.exe"), os.path.join(here, "HandBrakeCLI", "HandBrakeCLI.exe"),
              os.path.join(here, "HandBrakeCLI")]
    w = shutil.which("HandBrakeCLI")
    if w:
        cands.append(w)
    if os.name == "nt":
        for var in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            base = os.environ.get(var)
            if base:
                cands.append(os.path.join(base, "HandBrake", "HandBrakeCLI.exe"))
                cands.append(os.path.join(base, "HandBrakeCLI", "HandBrakeCLI.exe"))
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return ""


def install_handbrake(log=print):
    """Windows: download the newest official HandBrakeCLI zip from HandBrake's GitHub releases."""
    import platform
    import tempfile
    import urllib.request
    import zipfile

    if os.name != "nt":
        raise RuntimeError("automatic download is Windows-only - install HandBrakeCLI with your package manager")
    here = APP_DIR
    dest = os.path.join(here, "HandBrakeCLI")
    arch = "aarch64" if platform.machine().lower() in ("arm64", "aarch64") else "x86_64"
    hdr = {"User-Agent": "ShotSqueezer"}
    log("Looking up the latest HandBrake release...")
    with urllib.request.urlopen(urllib.request.Request("https://github.com/HandBrake/HandBrake/releases/latest", headers=hdr), timeout=30) as r:
        tag = r.geturl().rstrip("/").rsplit("/", 1)[-1]
    if not re.match(r"^\d+(\.\d+)+$", tag):
        raise RuntimeError("could not read the latest version number (got %r)" % tag)
    url = "https://github.com/HandBrake/HandBrake/releases/download/%s/HandBrakeCLI-%s-win-%s.zip" % (tag, tag, arch)
    log("Downloading %s" % url)
    zpath = os.path.join(tempfile.gettempdir(), "HandBrakeCLI-%s-%s.zip" % (tag, arch))
    with urllib.request.urlopen(urllib.request.Request(url, headers=hdr), timeout=120) as r, open(zpath, "wb") as f:
        shutil.copyfileobj(r, f)
    os.makedirs(dest, exist_ok=True)
    root = os.path.abspath(dest) + os.sep
    with zipfile.ZipFile(zpath) as z:
        if not any(os.path.basename(n).lower() == "handbrakecli.exe" for n in z.namelist()):
            raise RuntimeError("the download did not contain HandBrakeCLI.exe")
        for m in z.infolist():
            out = os.path.abspath(os.path.join(dest, m.filename))
            if m.is_dir() or not out.startswith(root):  # never write outside our folder
                continue
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with z.open(m) as src, open(out, "wb") as dst:
                shutil.copyfileobj(src, dst)
    try:
        os.remove(zpath)
    except OSError:
        pass
    exe = ""
    for r_, _d, fs in os.walk(dest):
        for fn in fs:
            if fn.lower() == "handbrakecli.exe":
                exe = os.path.join(r_, fn)
    if not exe:
        raise RuntimeError("HandBrakeCLI.exe missing after extracting")
    chk = subprocess.run([exe, "--version"], capture_output=True, timeout=60, creationflags=0x08000000)
    if chk.returncode != 0:
        raise RuntimeError("HandBrakeCLI was downloaded but does not start (code %s)" % chk.returncode)
    log("Installed HandBrake %s -> %s" % (tag, exe))
    return exe


def patch_mp4_times(path, unix_ts):
    """Write the original capture time into the MP4's own creation/modification fields
    (HandBrake stamps 'now'; Google Photos reads this for videos). Fixed-size fields, edited in place."""
    mp = int(unix_ts) + 2082844800  # MP4 epoch is 1904-01-01

    with open(path, "r+b") as f:
        size = os.fstat(f.fileno()).st_size

        def walk(start, end):
            pos = start
            while pos + 8 <= end:
                f.seek(pos)
                hdr = f.read(8)
                sz, typ, hlen = int.from_bytes(hdr[:4], "big"), hdr[4:8], 8
                if sz == 1:
                    sz, hlen = int.from_bytes(f.read(8), "big"), 16
                elif sz == 0:
                    sz = end - pos
                if sz < hlen:
                    break
                if typ in (b"moov", b"trak", b"mdia"):
                    walk(pos + hlen, pos + sz)
                elif typ in (b"mvhd", b"tkhd", b"mdhd"):
                    f.seek(pos + hlen)
                    ver = f.read(1)[0]
                    f.seek(pos + hlen + 4)
                    f.write(mp.to_bytes(8, "big") * 2 if ver == 1 else (mp & 0xFFFFFFFF).to_bytes(4, "big") * 2)
                pos += sz

        walk(0, size)


_HB_PRESETS = {}


def hb_preset_names(hb):
    """All preset names this HandBrakeCLI knows (cached)."""
    if hb in _HB_PRESETS:
        return _HB_PRESETS[hb]
    names = []
    try:
        r = subprocess.run([hb, "--preset-list"], capture_output=True, timeout=30,
                           creationflags=0x08000000 if os.name == "nt" else 0)
        for line in (r.stdout + b"\n" + r.stderr).decode("utf-8", "replace").splitlines():
            if line.startswith("    ") and not line.startswith("     ") and line.strip() and not line.strip().endswith("/"):
                names.append(line.strip())
    except Exception as e:  # noqa
        LOG.info("could not list HandBrake presets: %s", e)
    _HB_PRESETS[hb] = names
    return names


def gpu_plan(hb, vkey, pname):
    """Which HandBrake preset + extra arguments to use for the NVIDIA encoder."""
    want = {"gameplay": "480p", "balanced": "1080p", "high": "1080p", "keep4k": "2160p"}.get(vkey)
    if want:
        for n in hb_preset_names(hb):
            if "NVENC" in n.upper() and "265" in n and want in n:  # HandBrake's own hardware preset
                return n, (["-q", "23"] if vkey == "high" else [])
    return pname, ["-e", "nvenc_h265", "-q", str(GPU_Q.get(vkey, 28))]


def _run_hb(cmd, item, cancel):
    """Run HandBrakeCLI, keep item['pct'] up to date. Returns (exit code, last stderr lines)."""
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            creationflags=0x08000000 if os.name == "nt" else 0)
    errs = []

    def drain():
        for line in proc.stderr:
            errs.append(line.decode("utf-8", "replace").rstrip())
            del errs[:-40]

    t = threading.Thread(target=drain, daemon=True)
    t.start()
    buf = b""
    try:
        while True:
            if cancel.is_set():
                proc.terminate()
                raise Cancelled()
            ch = proc.stdout.read(1)
            if not ch:
                break
            if ch in (b"\r", b"\n"):
                m = re.search(r"(\d+(?:\.\d+)?) %", buf.decode("utf-8", "replace"))
                if m:
                    item["pct"] = float(m.group(1))
                buf = b""
            else:
                buf += ch
        rc = proc.wait()
        t.join(2)
    finally:
        if proc.poll() is None:
            proc.kill()
    return rc, errs


def process_video(item):
    cancel = JOB["cancel"]
    path = item["path"]
    tmp = reserved = None
    try:
        wait_if_paused()
        if cancel.is_set():
            item["status"] = "cancelled"
            return
        ff = find_ffmpeg() if (JOB["vkey"] != "custom" and OPT.get("engine") != "handbrake") else ""
        hb = find_handbrake()
        if not ff and not hb:
            item.update(status="skipped", msg="no video tool found - download FFmpeg first")
            return
        pname, psuffix, plabel = JOB["vpreset"]
        prev = already_done(item, psuffix, ".mp4", plabel, JOB["outdir"], strict=True)
        if prev:
            item.update(prev)
            with LOCK:
                JOB["already"] += 1
            return
        info = probe_video(path)
        if OPT["protect"] or OPT["skip_hevc"] or OPT["min_vmbps"]:
            why = video_skip_reason(info, item["size"])
            if why:
                item.update(status="skipped", msg=why)
                return
        target, reserved, skip = alloc_target(path, psuffix, ".mp4")
        if skip:
            item.update(status="skipped", msg=skip)
            return
        st = os.stat(path)
        item["mtime_ns"] = st.st_mtime_ns
        tmp = target[:-4] + ".part.mp4"
        item["pct"] = 0.0
        JOB["cur"] = item["id"]
        gpu = JOB["gpu"] and not JOB["gpu_broken"]

        def attempt(use_gpu):
            if ff:
                mode = "gpu" if use_gpu else ("slow" if OPT.get("vmode") == "slow" else "cpu")
                return encode_ff(ff, item, path, tmp, JOB["vkey"], mode, info, cancel)
            use_name, extra = gpu_plan(hb, JOB["vkey"], pname) if use_gpu else (pname, [])
            rc_, errs_ = _run_hb([hb, "-i", path, "-o", tmp, "--preset", use_name] + extra, item, cancel)
            return rc_, errs_, ""

        rc, errs, note = attempt(gpu)
        bad = rc != 0 or not os.path.isfile(tmp) or os.path.getsize(tmp) == 0
        if bad and gpu:
            LOG.warning("GPU encode failed (code %s) for %s: %s | engine=%s", rc, path, errs[-3:], "ffmpeg" if ff else "handbrake")
            JOB["gpu_broken"] = True  # don't keep trying on every file
            try:
                os.remove(tmp)
            except OSError:
                pass
            item["pct"] = 0.0
            rc, errs, note = attempt(False)
            bad = rc != 0 or not os.path.isfile(tmp) or os.path.getsize(tmp) == 0
            note = "GPU failed - used CPU (see Debug)"
        if bad:
            tail = " | ".join(l for l in errs[-3:] if l)
            raise RuntimeError("%s failed (code %s) %s" % ("FFmpeg" if ff else "HandBrake", rc, tail))
        new_size = os.path.getsize(tmp)
        if new_size >= item["size"]:
            os.remove(tmp)
            item.update(status="kept", msg="compressed copy was not smaller")
            return
        try:
            patch_mp4_times(tmp, st.st_mtime)
        except Exception:
            pass
        os.replace(tmp, target)
        tmp = None
        try:
            os.utime(target, ns=(st.st_atime_ns, st.st_mtime_ns))
            if os.name == "nt":
                bt = getattr(st, "st_birthtime", None)
                set_win_ctime(target, int(bt * 1e9) if bt else st.st_ctime_ns)
        except Exception:
            pass
        item.update(status="ok", new_path=target, new_size=new_size, q=plabel, msg=note)
    except Cancelled:
        item["status"] = "cancelled"
    except Exception as e:  # noqa
        item.update(status="error", msg=str(e)[:160])
        LOG.warning("video failed: %s: %s", path, e, exc_info=True)
    finally:
        JOB["cur"] = None
        if tmp and os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
        if item.get("status") in ("ok", "warn", "kept", "done"):
            db_put(item, item.get("q") if item["status"] == "done" else JOB["vpreset"][2])
        with LOCK:
            if reserved and not item.get("new_path"):
                RESERVED.discard(reserved)
            JOB["results"].append(dict(item))


# ------------------------------------------------------------------ FFmpeg video engine
FF_URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
FF_ANY_OS = [False]  # tests only: allow the Windows download logic to run elsewhere
NOWIN = 0x08000000 if os.name == "nt" else 0
_FF = {"enc": {}, "ver": {}, "gpu": {}}
FFINST = {"state": "idle", "msg": "", "pct": 0, "error": ""}
# per preset: biggest height kept (smaller videos are not enlarged), frame-rate cap (0 = none), CPU quality (lower = better)
FF_PRESETS = {
    "gameplay": {"h": 480, "fps": 30, "crf": 28},
    "balanced": {"h": 1080, "fps": 30, "crf": 26},
    "high": {"h": 1080, "fps": 30, "crf": 22},
    "keep4k": {"h": 2160, "fps": 60, "crf": 26},
}
_AUDIO_TROUBLE = re.compile(r"(?i)(container|write header|tag|aac|opus|pcm|ac-?3|dts|flac|vorbis|mp3|audio)")


FF_CUSTOM = [None]  # None = not loaded yet; '' = none chosen
FF_PATH_FILE = os.path.join(APP_DIR, "ffmpeg_path.txt")


def ff_custom():
    if FF_CUSTOM[0] is None:
        try:
            with open(FF_PATH_FILE, encoding="utf-8") as f:
                FF_CUSTOM[0] = f.read().strip()
        except OSError:
            FF_CUSTOM[0] = ""
    return FF_CUSTOM[0]


def ff_set_custom(p):
    """The user points at their own ffmpeg (a file, or a folder that holds it). Returns the exe path or raises."""
    p = (p or "").strip().strip('"')
    exe = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    if os.path.isdir(p):
        for c in (os.path.join(p, exe), os.path.join(p, "bin", exe)):
            if os.path.isfile(c):
                p = c
                break
    if not os.path.isfile(p):
        raise RuntimeError("That file or folder does not exist.")
    r = subprocess.run([p, "-version"], capture_output=True, timeout=30, creationflags=NOWIN)
    if r.returncode != 0 or b"ffmpeg" not in r.stdout[:200].lower():
        raise RuntimeError("That file does not look like ffmpeg.")
    FF_CUSTOM[0] = p
    with open(FF_PATH_FILE, "w", encoding="utf-8") as f:
        f.write(p)
    for k in ("ver", "enc", "gpu"):
        _FF[k].pop(p, None)
    return p


def find_ffmpeg():
    exe = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    cands = [ff_custom(), os.path.join(APP_DIR, exe), os.path.join(APP_DIR, "ffmpeg", exe), os.path.join(APP_DIR, "ffmpeg", "bin", exe)]
    w = shutil.which("ffmpeg")
    if w:
        cands.append(w)
    if os.name == "nt":
        la = os.environ.get("LOCALAPPDATA")
        if la:
            cands.append(os.path.join(la, "Microsoft", "WinGet", "Links", "ffmpeg.exe"))
        pf = os.environ.get("ProgramFiles")
        if pf:
            cands.append(os.path.join(pf, "ffmpeg", "bin", "ffmpeg.exe"))
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return ""


def ff_run(ff, args, timeout=30):
    return subprocess.run([ff, "-hide_banner"] + list(args), capture_output=True, timeout=timeout, creationflags=NOWIN)


def ff_version(ff):
    if ff not in _FF["ver"]:
        try:
            line = (ff_run(ff, ["-version"]).stdout.decode("utf-8", "replace").splitlines() or [""])[0]
            m = re.search(r"version\s+(\S+)", line)
            _FF["ver"][ff] = m.group(1) if m else (line[:60] or "(no output)")
        except Exception as e:  # noqa
            _FF["ver"][ff] = "could not run: %s" % e
    return _FF["ver"][ff]


def ff_encoders(ff):
    """Names of the encoders this ffmpeg has (cached)."""
    if ff not in _FF["enc"]:
        names = set()
        try:
            for line in ff_run(ff, ["-encoders"]).stdout.decode("utf-8", "replace").splitlines():
                p = line.split()
                if len(p) >= 2 and len(p[0]) == 6 and set(p[0]) <= set("VASFSXBD."):
                    names.add(p[1])
        except Exception as e:  # noqa
            LOG.info("could not list ffmpeg encoders: %s", e)
        _FF["enc"][ff] = names
    return _FF["enc"][ff]


def ff_gpu_ok(ff):
    """Does this PC's graphics card really encode HEVC with NVENC? A tiny test encode, cached."""
    if ff not in _FF["gpu"]:
        ok = False
        if "hevc_nvenc" in ff_encoders(ff):
            try:
                r = ff_run(ff, ["-f", "lavfi", "-i", "color=c=black:s=640x360:d=0.2:r=10", "-c:v", "hevc_nvenc", "-f", "null", "-"], timeout=40)
                ok = r.returncode == 0
            except Exception:  # noqa
                ok = False
        _FF["gpu"][ff] = ok
    return _FF["gpu"][ff]


def ff_cmd(ff, src, out, vkey, mode, info, secs=None, audio_copy=True, codec=None, ss=None):
    """The ffmpeg command line. mode: 'gpu' (NVIDIA), 'cpu' (x265 medium) or 'slow' (x265 slow)."""
    p = FF_PRESETS.get(vkey) or FF_PRESETS["balanced"]
    enc = ff_encoders(ff)
    cmd = [ff, "-hide_banner", "-nostdin", "-y", "-loglevel", "error"]
    if mode == "gpu":
        cmd += ["-hwaccel", "auto"]  # decode on the graphics card too; falls back to the CPU by itself
    if ss:
        cmd += ["-ss", str(ss)]
    cmd += ["-i", src]
    if secs:
        cmd += ["-t", str(int(secs))]
    cmd += ["-map", "0:v:0", "-map", "0:a?", "-sn", "-dn", "-map_metadata", "0"]
    vf = []
    if p["h"]:
        vf.append("scale=-2:'min(%d,ih)'" % p["h"])
    fps = info.get("f") or 0
    if p["fps"] and fps > p["fps"] + 0.5:
        vf.append("fps=%d" % p["fps"])
    if vf:
        cmd += ["-vf", ",".join(vf)]
    codec = codec or OPT.get("vcodec", "hevc")
    if codec == "h264" and mode == "gpu" and "h264_nvenc" in enc:  # plays everywhere, files are bigger
        cmd += ["-c:v", "h264_nvenc", "-preset", "p5", "-tune", "hq", "-rc", "vbr", "-cq", str(max(18, GPU_Q.get(vkey, 28) - 2)), "-b:v", "0"]
    elif codec == "h264" and "libx264" in enc:
        cmd += ["-c:v", "libx264", "-preset", "slow" if mode == "slow" else "medium", "-crf", str(max(18, p["crf"] - 3))]
    elif mode == "gpu" and "hevc_nvenc" in enc:
        cmd += ["-c:v", "hevc_nvenc", "-preset", "p5", "-tune", "hq", "-rc", "vbr", "-cq", str(GPU_Q.get(vkey, 28)), "-b:v", "0", "-tag:v", "hvc1"]
    elif "libx265" in enc:
        cmd += ["-c:v", "libx265", "-preset", "slow" if mode == "slow" else "medium", "-crf", str(p["crf"]),
                "-x265-params", "log-level=error", "-tag:v", "hvc1"]
    else:  # a build without x265: H.264 instead (bigger files)
        cmd += ["-c:v", "libx264", "-preset", "slow" if mode == "slow" else "medium", "-crf", str(max(18, p["crf"] - 5))]
    cmd += ["-pix_fmt", "yuv420p"]
    cmd += ["-c:a", "copy"] if audio_copy else ["-c:a", "aac", "-b:a", "160k"]
    cmd += ["-movflags", "+faststart", "-progress", "pipe:1", "-nostats", out]
    return cmd


def _run_ff(cmd, item, cancel, dur):
    """Run ffmpeg and keep item['pct'] up to date. Returns (exit code, last stderr lines)."""
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NOWIN)
    errs = []

    def drain():
        for line in proc.stderr:
            errs.append(line.decode("utf-8", "replace").rstrip())
            del errs[:-40]

    t = threading.Thread(target=drain, daemon=True)
    t.start()
    try:
        for raw in iter(proc.stdout.readline, b""):
            if cancel.is_set():
                proc.terminate()
                raise Cancelled()
            line = raw.decode("utf-8", "replace").strip()
            if line.startswith("out_time_us=") and dur:
                try:
                    item["pct"] = max(0.0, min(99.9, int(line.split("=", 1)[1]) / 1e6 / dur * 100.0))
                except ValueError:
                    pass
        rc = proc.wait()
        t.join(2)
    finally:
        if proc.poll() is None:
            proc.kill()
    return rc, errs


def encode_ff(ff, item, src, out, vkey, mode, info, cancel, secs=None, codec=None, ss=None):
    """Encode one video. Returns (exit code, error lines, note). Retries once with AAC audio when the
    original audio cannot be copied into an MP4."""
    dur = info.get("d") or 0
    if secs and dur:
        dur = min(dur, secs)
    rc, errs = _run_ff(ff_cmd(ff, src, out, vkey, mode, info, secs, True, codec, ss), item, cancel, dur)
    note = ""
    if rc != 0 and _AUDIO_TROUBLE.search(" ".join(errs[-6:])):
        try:
            os.remove(out)
        except OSError:
            pass
        item["pct"] = 0.0
        rc, errs = _run_ff(ff_cmd(ff, src, out, vkey, mode, info, secs, False, codec, ss), item, cancel, dur)
        if rc == 0:
            note = "audio re-encoded to AAC"
    return rc, errs, note


def install_ffmpeg(log=print, prog=None):
    """Windows: download the official 'release essentials' build (gyan.dev), check its SHA-256, unpack ffmpeg.exe
    (and ffprobe.exe) into the 'ffmpeg' folder next to the program."""
    import tempfile
    import urllib.request
    import zipfile

    if os.name != "nt" and not FF_ANY_OS[0]:
        raise RuntimeError("automatic download is Windows-only - install FFmpeg with your package manager")
    hdr = {"User-Agent": APP_TITLE}
    log("Checking the download...")
    with urllib.request.urlopen(urllib.request.Request(FF_URL + ".sha256", headers=hdr), timeout=30) as r:
        want = (r.read(300).decode("ascii", "replace").split() or [""])[0].lower()
    if not re.fullmatch(r"[0-9a-f]{64}", want):
        raise RuntimeError("could not read the checksum of the download")
    fd, tmpzip = tempfile.mkstemp(suffix=".zip")
    os.close(fd)
    try:
        h = hashlib.sha256()
        with urllib.request.urlopen(urllib.request.Request(FF_URL, headers=hdr), timeout=60) as r, open(tmpzip, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            got = 0
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                f.write(b)
                h.update(b)
                got += len(b)
                log("Downloading FFmpeg... %d of %d MB" % (got >> 20, total >> 20) if total else "Downloading FFmpeg... %d MB" % (got >> 20))
                if prog and total:
                    prog(min(95, int(95 * got / total)))
        if h.hexdigest() != want:
            raise RuntimeError("the download did not match its checksum, so it was not installed")
        log("Unpacking...")
        dest = os.path.join(APP_DIR, "ffmpeg")
        os.makedirs(dest, exist_ok=True)
        with zipfile.ZipFile(tmpzip) as z:
            for exe in ("ffmpeg.exe", "ffprobe.exe"):
                names = [n for n in z.namelist() if n.lower().endswith("/bin/" + exe)]
                if not names:
                    if exe == "ffmpeg.exe":
                        raise RuntimeError("ffmpeg.exe was not inside the download")
                    continue
                part = os.path.join(dest, exe + ".part")
                with z.open(names[0]) as src_, open(part, "wb") as dst:
                    shutil.copyfileobj(src_, dst)
                os.chmod(part, 0o755)
                os.replace(part, os.path.join(dest, exe))
    finally:
        try:
            os.remove(tmpzip)
        except OSError:
            pass
    ff = os.path.join(dest, "ffmpeg.exe")
    chk = subprocess.run([ff, "-version"], capture_output=True, timeout=60, creationflags=NOWIN)
    if chk.returncode != 0:
        raise RuntimeError("the downloaded ffmpeg.exe does not start")
    for k in ("ver", "enc", "gpu"):
        _FF[k].pop(ff, None)
    return ff


def ffinstall_run():
    FFINST.update(state="running", msg="Starting...", pct=0, error="")
    try:
        p = install_ffmpeg(lambda m: FFINST.update(msg=m), lambda n: FFINST.update(pct=n))
        FFINST.update(state="done", msg="Installed: " + p, pct=100)
    except Exception as e:  # noqa
        LOG.warning("FFmpeg download failed: %s", e, exc_info=True)
        FFINST.update(state="error", error=str(e)[:300])


# ---- quick "how much would I save" estimate for the simple screen
QE = {"state": "idle", "text": "", "done": 0, "total": 0, "error": "", "result": None, "cancel": threading.Event()}
VIDEO_GUESS_MBPS = {"gameplay": 0.8, "balanced": 4.0, "high": 8.0, "keep4k": 14.0}


def quick_est(params):
    q = QE
    cancel = q["cancel"]
    try:
        preset = params.get("preset") if params.get("preset") in PRESETS else "balanced"
        vkey = params.get("vpreset") if params.get("vpreset") in FF_PRESETS else "balanced"
        vmode = params.get("vmode") if params.get("vmode") in ("gpu", "cpu", "slow") else "cpu"
        vcodec = params.get("vcodec") if params.get("vcodec") in ("hevc", "h264") else "hevc"
        imgfmt = params.get("imgfmt") if params.get("imgfmt") in ("webp", "jpeg") else "webp"
        want = {i for i in (params.get("ids") or []) if isinstance(i, int)}
        with LOCK:
            its = [dict(ITEMS[i]) for i in want if i in ITEMS]
        imgs = sorted([x for x in its if x["kind"] == "image"], key=lambda x: x["size"])
        vids = sorted([x for x in its if x["kind"] == "video"], key=lambda x: x["size"])
        picks = []
        if imgs:
            n = min(len(imgs), 6)
            picks = [imgs[int((i + 0.5) / n * len(imgs))] for i in range(n)]
        ff = find_ffmpeg() if vids else ""
        q["total"] = len(picks) + (1 if vids else 0)
        q["done"] = 0
        res = {"images": None, "videos": None}
        if picks:
            q["text"] = "Trying your photos"

            def one(x):
                if cancel.is_set():
                    raise Cancelled()
                try:
                    r = est_image_one(x["path"], x["size"], preset, imgfmt)
                except Exception as e:  # noqa
                    LOG.info("quick estimate skipped %s: %s", x["path"], e)
                    r = None
                q["done"] += 1
                return x, r

            with ThreadPoolExecutor(max_workers=max(1, min(4, os.cpu_count() or 2))) as ex:
                got = [g for g in ex.map(one, picks) if g[1]]
            so = sum(x["size"] for x, _ in got)
            sa = sum(r[0] for _, r in got)
            ratio = min(1.0, sa / so) if so else 1.0
            tot = sum(x["size"] for x in imgs)
            res["images"] = {"n": len(imgs), "bytes": tot, "after": int(tot * ratio), "ratio": ratio, "sampled": len(got)}
        if vids:
            q["text"] = "Trying a short piece of a video"
            tot = sum(x["size"] for x in vids)
            ratio, how = None, "guess"
            mid = vids[len(vids) // 2]
            info = probe_video(mid["path"])
            dur = info.get("d") or 0
            if ff and dur and not cancel.is_set():
                secs = int(min(10, dur))
                d = tempfile.mkdtemp(prefix="bench_", dir=BASE_DIR)
                try:
                    out = os.path.join(d, "q.mp4")
                    rc, errs, _n = encode_ff(ff, {}, mid["path"], out, vkey, "cpu" if vmode == "slow" else vmode, info, cancel, secs=secs, codec=vcodec)
                    if rc != 0 and vmode == "gpu":  # no usable graphics card: judge by the CPU instead
                        rc, errs, _n = encode_ff(ff, {}, mid["path"], out, vkey, "cpu", info, cancel, secs=secs, codec=vcodec)
                    if rc == 0 and os.path.isfile(out):
                        part = mid["size"] * secs / float(dur)
                        ratio, how = min(1.0, os.path.getsize(out) / part), "test"
                finally:
                    shutil.rmtree(d, ignore_errors=True)
            if ratio is None:
                mbps = mid["size"] * 8 / dur / 1e6 if dur else 0
                tgt = VIDEO_GUESS_MBPS.get(vkey, 4.0)
                ratio = min(1.0, tgt / mbps) if mbps else 0.3
            q["done"] += 1
            res["videos"] = {"n": len(vids), "bytes": tot, "after": int(tot * ratio), "ratio": ratio, "how": how}
        q["result"] = res
        q["state"] = "done"
    except Cancelled:
        q["state"] = "cancelled"
    except Exception as e:  # noqa
        LOG.warning("quick estimate failed: %s", e, exc_info=True)
        q["error"] = str(e)[:200]
        q["state"] = "error"


# ------------------------------------------------------------------ reports
RESULT_TEXT = {"ok": "compressed", "warn": "compressed (below quality target)", "kept": "kept original (no gain)",
               "skipped": "skipped", "error": "error", "cancelled": "cancelled",
               "deleted": "compressed, original deleted", "pending": "not processed",
               "done": "already compressed earlier"}
CSV_HEAD = ["file", "type", "original_path", "new_path", "original_bytes", "new_bytes", "saved_percent",
            "psnr_db", "setting", "result", "note", "original_deleted"]


def fmt_bytes(n):
    if n is None:
        return ""
    n = float(n)
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or u == "TB":
            return "%d B" % n if u == "B" else "%.2f %s" % (n, u)
        n /= 1024.0


def _saved(it):
    return round(100.0 * (1 - it["new_size"] / it["size"]), 1) if it.get("new_size") and it["size"] else ""


def report_csv_text(meta):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_HEAD)
    for it in meta["rows"]:
        w.writerow([it["name"], it["kind"], it["path"], it.get("new_path") or "", it["size"],
                    it.get("new_size") if it.get("new_size") is not None else "", _saved(it),
                    it.get("psnr") if it.get("psnr") is not None else "", it.get("q") or "",
                    RESULT_TEXT.get(it["status"], it["status"]), it.get("msg") or "",
                    "yes" if it["status"] == "deleted" else "no"])
    return buf.getvalue()


def report_html(meta):
    E = _html.escape
    rows = meta["rows"]
    done = [r for r in rows if r.get("new_size") is not None]
    before, after = sum(r["size"] for r in done), sum(r["new_size"] for r in done)
    pct = (100.0 * (1 - after / before)) if before else 0.0
    removed = sum(1 for r in rows if r["status"] == "deleted")
    when = lambda t: time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)) if t else "-"
    dur = ""
    if meta.get("finished"):
        sec = int(meta["finished"] - meta["started"])
        dur = "%dh %02dm %02ds" % (sec // 3600, sec % 3600 // 60, sec % 60)
    by_kind = []
    for kind, label in (("image", "Images"), ("video", "Videos")):
        k = [r for r in rows if r["kind"] == kind]
        if not k:
            continue
        kd = [r for r in k if r.get("new_size") is not None]
        kb, ka = sum(r["size"] for r in kd), sum(r["new_size"] for r in kd)
        by_kind.append("<tr><td>%s</td><td>%d</td><td>%d</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            label, len(k), len(kd), fmt_bytes(kb), fmt_bytes(ka),
            ("%.1f%%" % (100.0 * (1 - ka / kb))) if kb else "-"))
    other = [r for r in rows if r.get("new_size") is None]

    def tr(r):
        st = RESULT_TEXT.get(r["status"], r["status"])
        sv = _saved(r)
        return ("<tr><td title=\"%s\">%s</td><td>%s</td><td class=n>%s</td><td class=n>%s</td><td class=n>%s</td>"
                "<td class=n>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>") % (
            E(r["path"]), E(r["name"]), r["kind"], fmt_bytes(r["size"]), fmt_bytes(r.get("new_size")),
            ("%s%%" % sv) if sv != "" else "", r.get("psnr") if r.get("psnr") is not None else "",
            E(str(r.get("q") or "")), E(st), E(r.get("msg") or ""))

    head = "<tr><th>File</th><th>Type</th><th>Original</th><th>New</th><th>Saved</th><th>PSNR</th><th>Setting</th><th>Result</th><th>Note</th></tr>"
    return """<!doctype html><html><head><meta charset="utf-8"><title>Convenient Compressor report</title><style>
body{font:14px/1.45 system-ui,Segoe UI,Roboto,sans-serif;margin:30px auto;max-width:1100px;padding:0 16px;color:#1b1f24}
h1{margin:0 0 4px}h2{margin:26px 0 8px;font-size:16px}.mut{color:#667}.cards{display:flex;gap:12px;flex-wrap:wrap;margin:14px 0}
.c{border:1px solid #d5d9e0;border-radius:10px;padding:10px 16px;min-width:150px}.c b{display:block;font-size:20px}
table{border-collapse:collapse;width:100%%}th,td{padding:5px 8px;border-bottom:1px solid #e6e9ee;text-align:left;vertical-align:top}
th{background:#f3f5f8;position:sticky;top:0}td.n{text-align:right;white-space:nowrap}
button{padding:6px 12px;border:1px solid #aab;border-radius:6px;background:#f6f7f9;cursor:pointer}
@media print{button{display:none}th{position:static}}</style></head><body>
<h1>Convenient Compressor report</h1>
<div class="mut">Started %s%s &middot; Convenient Compressor %s</div>
<div class="mut">Image setting: %s &middot; Video setting: %s &middot; Saved to: %s</div>
<div class="cards"><div class="c">Files compressed<b>%d of %d</b></div><div class="c">Before<b>%s</b></div>
<div class="c">After<b>%s</b></div><div class="c">Space saved<b>%s (%.1f%%)</b></div>
<div class="c">Originals removed<b>%d</b></div></div>
<p><button onclick="window.print()">Print / save as PDF</button></p>
<h2>By type</h2><table><tr><th>Type</th><th>Files</th><th>Compressed</th><th>Before</th><th>After</th><th>Saved</th></tr>%s</table>
%s
<h2>All files (%d)</h2><table>%s%s</table></body></html>""" % (
        when(meta["started"]), (" &middot; took " + dur) if dur else "", VERSION,
        E(meta.get("image_label") or "-"), E(meta.get("video_label") or "-"), E(meta.get("outdir") or "-"),
        len(done), len(rows), fmt_bytes(before), fmt_bytes(after), fmt_bytes(before - after), pct, removed,
        "".join(by_kind),
        ("<h2>Left alone, skipped or failed (%d)</h2><table>%s%s</table>" % (len(other), head, "".join(tr(r) for r in other))) if other else "",
        len(rows), head, "".join(tr(r) for r in rows))


def write_report(meta):
    try:
        os.makedirs(REPORT_DIR, exist_ok=True)
        base = os.path.join(REPORT_DIR, "ShotSqueezer-report-" + time.strftime("%Y-%m-%d_%H-%M-%S", time.localtime(meta["started"])))
        with open(base + ".csv", "w", newline="", encoding="utf-8-sig") as f:
            f.write(report_csv_text(meta))
        with open(base + ".html", "w", encoding="utf-8") as f:
            f.write(report_html(meta))
        meta["html_path"], meta["csv_path"] = base + ".html", base + ".csv"
    except Exception as e:  # noqa
        meta["report_error"] = str(e)


def append_history(meta):
    """One line per run in reports/history.csv - a running total of what you have saved."""
    try:
        os.makedirs(REPORT_DIR, exist_ok=True)
        path = os.path.join(REPORT_DIR, "history.csv")
        new = not os.path.exists(path)
        done = [r for r in meta["rows"] if r.get("new_size") is not None and r["status"] != "done"]
        b, a = sum(r["size"] for r in done), sum(r["new_size"] for r in done)
        with open(path, "a", newline="", encoding="utf-8-sig" if new else "utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["started", "files_in_run", "files_compressed", "images", "videos", "before_bytes",
                            "after_bytes", "saved_bytes", "saved_percent", "image_setting", "video_setting", "report"])
            w.writerow([time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(meta["started"])), len(meta["rows"]), len(done),
                        sum(1 for r in done if r["kind"] == "image"), sum(1 for r in done if r["kind"] == "video"),
                        b, a, b - a, round(100.0 * (1 - a / b), 1) if b else "",
                        meta.get("image_label", ""), meta.get("video_label", ""), os.path.basename(meta.get("html_path", ""))])
    except Exception:
        pass


def keep_awake(on):
    """Windows: stop the PC going to sleep while a run is in progress."""
    if os.name != "nt":
        return
    try:
        import ctypes

        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if on else 0x80000000)
    except Exception:
        pass


def after_run(cancelled):
    """Beep, then optionally sleep / shut down (Windows only)."""
    if os.name != "nt":
        return
    try:
        import winsound

        winsound.Beep(880, 160)
        winsound.Beep(1175, 240)
    except Exception:
        pass
    if cancelled:
        return
    try:
        if OPT["after"] == "shutdown":
            JOB["shutdown"] = True
            subprocess.Popen(["shutdown", "/s", "/t", "90", "/c", "Convenient Compressor finished - shutting down in 90 seconds."],
                             creationflags=0x08000000)
        elif OPT["after"] == "sleep":
            time.sleep(4)
            subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"], creationflags=0x08000000)
    except Exception as e:  # noqa
        LOG.warning("after-run action failed: %s", e)


def run_job(ids, preset, meta):
    keep_awake(True)
    try:
        workers = OPT["workers"] or max(2, min(8, (os.cpu_count() or 2)))
        with ThreadPoolExecutor(max_workers=workers) as ex:
            for i in ids:
                if ITEMS[i]["kind"] == "image":
                    ex.submit(process, ITEMS[i], preset)
        for i in ids:  # videos one at a time: HandBrake already uses every CPU core
            if ITEMS[i]["kind"] == "video":
                process_video(ITEMS[i])
    finally:
        meta["finished"] = time.time()
        write_report(meta)
        append_history(meta)
        db_commit()
        cancelled = JOB["cancel"].is_set()
        db_run_end(meta.get("db_id"), "cancelled" if cancelled else "finished")
        cnt = {}
        for r in meta["rows"]:
            cnt[r["status"]] = cnt.get(r["status"], 0) + 1
        LOG.info("run %s %s: %s", meta["id"], "cancelled" if cancelled else "finished", cnt)
        keep_awake(False)
        JOB["running"] = False
        after_run(cancelled)


# ------------------------------------------------------------------ deleting
def win_recycle(path):
    import ctypes
    from ctypes import wintypes

    pack = 1 if ctypes.sizeof(ctypes.c_void_p) == 4 else 8
    S = type(
        "SHFILEOPSTRUCTW",
        (ctypes.Structure,),
        {
            "_pack_": pack,
            "_fields_": [
                ("hwnd", wintypes.HWND),
                ("wFunc", wintypes.UINT),
                ("pFrom", wintypes.LPCWSTR),
                ("pTo", wintypes.LPCWSTR),
                ("fFlags", ctypes.c_ushort),
                ("fAnyOperationsAborted", wintypes.BOOL),
                ("hNameMappings", ctypes.c_void_p),
                ("lpszProgressTitle", wintypes.LPCWSTR),
            ],
        },
    )
    op = S()
    op.hwnd = None
    op.wFunc = 3  # FO_DELETE
    op.pFrom = os.path.abspath(path).replace("/", "\\") + "\0"  # double-null terminated
    op.pTo = None
    op.fFlags = 0x40 | 0x10 | 0x4 | 0x400  # ALLOWUNDO | NOCONFIRMATION | SILENT | NOERRORUI
    rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if rc != 0 or op.fAnyOperationsAborted or os.path.exists(path):
        raise OSError("Recycle Bin refused (code %s)" % rc)


def recycle(path):
    if os.name == "nt":
        win_recycle(path)
        return "Recycle Bin"
    try:
        from send2trash import send2trash

        send2trash(path)
        return "Trash"
    except ImportError:
        pass
    dd = os.path.join(os.path.dirname(path), "_squeezer_originals")
    os.makedirs(dd, exist_ok=True)
    dest = os.path.join(dd, os.path.basename(path))
    n = 1
    while os.path.exists(dest):
        n += 1
        dest = os.path.join(dd, "%d_%s" % (n, os.path.basename(path)))
    shutil.move(path, dest)
    return "_squeezer_originals folder"


def verify_pair(it):
    """Double-check the compressed copy really is a good copy before its original may be deleted."""
    p, n = it["path"], it["new_path"]
    if it["kind"] == "image":
        with Image.open(n) as o:
            o.load()  # full decode: catches truncated or corrupt files
            osz = o.size
        with Image.open(p) as sr:
            ssz = sr.size
        if osz != ssz:
            raise RuntimeError("compressed copy has different dimensions - original kept")
    else:
        out = probe_video(n)
        if not out.get("d") or not out.get("w"):
            raise RuntimeError("compressed video's header can't be read - original kept")
        src = probe_video(p)
        if src.get("d") and abs(out["d"] - src["d"]) > max(2.0, 0.03 * src["d"]):
            raise RuntimeError("compressed video has a different length (%.0fs vs %.0fs) - original kept" % (out["d"], src["d"]))


def _check_delete(i):
    it = ITEMS.get(i)
    if not it or it["status"] not in ("ok", "warn", "done"):
        return "not eligible"
    p, n = it["path"], it.get("new_path")
    try:
        if not n or not os.path.isfile(n) or os.path.getsize(n) != it["new_size"] or it["new_size"] <= 0:
            raise RuntimeError("compressed file missing or changed - original kept")
        if os.path.normcase(os.path.abspath(p)) == os.path.normcase(os.path.abspath(n)):
            raise RuntimeError("same file - skipped")
        if not os.path.isfile(p):
            raise RuntimeError("original already gone")
        if os.stat(p).st_mtime_ns != it.get("mtime_ns"):
            raise RuntimeError("original changed since compression - kept")
        verify_pair(it)
    except Exception as e:  # noqa
        return str(e)[:160] or type(e).__name__
    return None


def delete_originals(ids, permanent):
    with ThreadPoolExecutor(max_workers=max(2, min(8, os.cpu_count() or 2))) as ex:  # checks in parallel
        problems = list(ex.map(_check_delete, ids))
    out = []
    for i, bad in zip(ids, problems):  # the deleting itself is one at a time
        if bad:
            out.append({"id": i, "ok": False, "msg": bad})
            continue
        it = ITEMS[i]
        try:
            if permanent:
                os.remove(it["path"])
                where = "deleted permanently"
            else:
                where = "moved to " + recycle(it["path"])
            it["status"] = "deleted"
            out.append({"id": i, "ok": True, "msg": where})
        except Exception as e:  # noqa
            out.append({"id": i, "ok": False, "msg": str(e)[:160]})
    return out


# ------------------------------------------------------------------ logging, state database (resume), debug helpers
import logging
import logging.handlers
import platform
import random
import stat as _stat
import struct
import tempfile

try:
    import sqlite3
except ImportError:  # very unusual Python build: resume then relies on file names only
    sqlite3 = None

BASE_DIR = APP_DIR


def self_cmd(*args):
    """Command line that starts this program again as a helper: works for 'python file.py' and for the .exe."""
    return [sys.executable] + list(args) if FROZEN else [sys.executable, os.path.abspath(__file__)] + list(args)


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
LOG_DIR = os.path.join(BASE_DIR, "logs")
LOG_PATH = os.path.join(LOG_DIR, "squeezer.log")
DB_PATH = os.path.join(BASE_DIR, "squeezer.db")
LOG = logging.getLogger("squeezer")


def setup_logging():
    if LOG.handlers:
        return
    LOG.setLevel(logging.INFO)
    LOG.propagate = False
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        h = logging.handlers.RotatingFileHandler(LOG_PATH, maxBytes=1000000, backupCount=3, encoding="utf-8")
    except Exception:
        h = logging.StreamHandler()
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    LOG.addHandler(h)


setup_logging()

SCHEMA = """
CREATE TABLE IF NOT EXISTS files(key TEXT PRIMARY KEY, src TEXT, kind TEXT, size INTEGER, mtime_ns INTEGER,
  out TEXT, new_size INTEGER, status TEXT, preset TEXT, psnr REAL, ts REAL);
CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY AUTOINCREMENT, started REAL, finished REAL, status TEXT,
  total INTEGER, settings TEXT);
"""
DB_LOCK = threading.RLock()
_DB = {"con": None, "persistent": True, "writes": 0, "error": ""}


def _open_db():
    con = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
    try:
        con.execute("PRAGMA journal_mode=WAL")
    except Exception:
        pass
    con.execute("PRAGMA synchronous=NORMAL")
    con.executescript(SCHEMA)
    con.commit()
    return con


def db():
    """The small state database next to the program (remembers what is already compressed).
    If that folder is read-only it falls back to memory, so nothing breaks - you just lose resume-after-restart."""
    if sqlite3 is None:
        return None
    with DB_LOCK:
        if _DB["con"] is None:
            try:
                _DB["con"] = _open_db()
            except Exception as e:  # noqa
                LOG.warning("cannot use %s (%s) - keeping state in memory only", DB_PATH, e)
                _DB.update(persistent=False, error=str(e))
                con = sqlite3.connect(":memory:", check_same_thread=False)
                con.executescript(SCHEMA)
                _DB["con"] = con
        return _DB["con"]


def fkey(p):
    return os.path.normcase(os.path.abspath(p))


def db_commit():
    con = _DB["con"]
    if con is not None:
        try:
            with DB_LOCK:
                con.commit()
        except Exception:
            pass


def db_get(path):
    con = db()
    if con is None:
        return None
    try:
        with DB_LOCK:
            return con.execute("SELECT size, mtime_ns, out, new_size, status, preset FROM files WHERE key=?",
                               (fkey(path),)).fetchone()
    except Exception as e:  # noqa
        LOG.warning("db read failed: %s", e)
        return None


def db_put(item, label):
    """Remember the outcome of one file (compressed or deliberately left alone)."""
    status = "ok" if item.get("status") in ("ok", "warn", "done") else "kept" if item.get("status") == "kept" else None
    con = db() if status else None
    if con is None:
        return
    try:
        with DB_LOCK:
            con.execute("INSERT OR REPLACE INTO files VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (fkey(item["path"]), item["path"], item["kind"], item["size"], item.get("mtime_ns"),
                         item.get("new_path") or "", item.get("new_size"), status, label, item.get("psnr"), time.time()))
            _DB["writes"] += 1
            if _DB["writes"] % 25 == 0:
                con.commit()
    except Exception as e:  # noqa
        LOG.warning("db write failed: %s", e)


def db_known(path, size, mtime_ns, label, strict):
    r = db_get(path)
    if not r:
        return None
    rsize, rmt, out, new_size, status, rlabel = r
    if rsize != size or rmt != mtime_ns:
        return None  # the source changed since - treat as new
    if status == "ok":
        if strict and label is not None and rlabel != label:
            return None
        try:
            if out and new_size and os.path.getsize(out) == new_size:
                return ("ok", out, new_size, rlabel)
        except OSError:
            pass
        return None
    if status == "kept" and (label is None or rlabel == label):
        return ("kept", None, None, rlabel)
    return None


def image_dims(p):
    with Image.open(p) as im:
        return im.size


def find_output(src, st, outdir, suffix, ext, content=False):
    """Look for an output of an earlier run, even one made before this version existed: same name (or name_2,
    name_3 ...), smaller, same 'date modified'. Images must also have the same dimensions; with content=True (or when
    the date doesn't match) a tiny-thumbnail comparison makes sure it really is the same picture."""
    folder = outdir or os.path.dirname(src)
    stem = os.path.splitext(os.path.basename(src))[0] + suffix
    is_img = ext in (".webp", ".jpg")
    sd = ts = None
    for n in range(1, 60):
        cand = os.path.join(folder, stem + ext if n == 1 else "%s_%d%s" % (stem, n, ext))
        try:
            so = os.stat(cand)
        except OSError:
            return None
        if not (0 < so.st_size < st.st_size):
            continue
        date_ok = abs(so.st_mtime - st.st_mtime) <= 2.0
        if not is_img:
            if date_ok:
                return cand, so.st_size
            continue
        try:
            if sd is None:
                sd = image_dims(src)
            if image_dims(cand) != sd:
                continue
            if date_ok and not content:
                return cand, so.st_size
            if ts is None:
                ts = _thumb(src)
        except Exception:
            continue
        if same_picture(ts, cand):  # also rescues files that were moved/copied and got a new date
            return cand, so.st_size
    return None


def already_done(item, suffix, ext, label, outdir, strict=False, check_db=True):
    """Return a dict of item fields if this file was already handled, else None."""
    path = item["path"]
    try:
        st = os.stat(path)
    except OSError:
        return None
    base = {"mtime_ns": st.st_mtime_ns}
    if check_db:
        hit = db_known(path, item["size"], st.st_mtime_ns, label, strict)
        if hit and hit[0] == "kept":
            return dict(base, status="kept", msg="left alone earlier (no gain)")
        if hit:
            return dict(base, status="done", new_path=hit[1], new_size=hit[2], q=hit[3] or "earlier",
                        msg="already compressed earlier")
    found = find_output(path, st, outdir, suffix, ext, content=bool(item.get("dupstem")))
    if found:
        return dict(base, status="done", new_path=found[0], new_size=found[1], q="earlier", msg="already compressed earlier")
    return None


def db_run_start(settings, total):
    con = db()
    if con is None:
        return None
    try:
        with DB_LOCK:
            cur = con.execute("INSERT INTO runs(started,status,total,settings) VALUES (?,?,?,?)",
                              (time.time(), "running", total, json.dumps(settings)[:4000000]))
            con.commit()
            return cur.lastrowid
    except Exception as e:  # noqa
        LOG.warning("db run start failed: %s", e)
        return None


def db_run_end(rid, status):
    con = db()
    if con is None or rid is None:
        return
    try:
        with DB_LOCK:
            con.execute("UPDATE runs SET finished=?, status=? WHERE id=?", (time.time(), status, rid))
            con.commit()
    except Exception as e:  # noqa
        LOG.warning("db run end failed: %s", e)


def db_last_unfinished():
    con = db()
    if con is None:
        return None
    try:
        with DB_LOCK:
            r = con.execute("SELECT id, started, status, total, settings FROM runs ORDER BY id DESC LIMIT 1").fetchone()
            if not r or r[2] not in ("running", "cancelled"):
                return None
            done = con.execute("SELECT COUNT(*) FROM files WHERE ts >= ?", (r[1] - 1,)).fetchone()[0]
        left = max(0, (r[3] or 0) - done)
        if not left:
            return None
        try:
            settings = json.loads(r[4] or "{}")
        except Exception:
            settings = {}
        return {"id": r[0], "when": time.strftime("%Y-%m-%d %H:%M", time.localtime(r[1])), "status": r[2],
                "total": r[3], "done": done, "left": left, "settings": settings}
    except Exception as e:  # noqa
        LOG.warning("db last run failed: %s", e)
        return None


def db_dismiss(rid):
    con = db()
    if con is None:
        return
    try:
        with DB_LOCK:
            con.execute("UPDATE runs SET status='dismissed' WHERE id=?", (rid,))
            con.commit()
    except Exception:
        pass


def db_counts():
    con = db()
    if con is None:
        return {}
    try:
        with DB_LOCK:
            return {"files": con.execute("SELECT COUNT(*) FROM files").fetchone()[0],
                    "runs": con.execute("SELECT COUNT(*) FROM runs").fetchone()[0]}
    except Exception:
        return {}


# ------------------------------------------------------------------ reading video headers (no ffprobe needed)
def _boxes(buf, a, b):
    pos = a
    while pos + 8 <= b:
        sz = int.from_bytes(buf[pos:pos + 4], "big")
        typ = bytes(buf[pos + 4:pos + 8])
        hl = 8
        if sz == 1:
            sz, hl = int.from_bytes(buf[pos + 8:pos + 16], "big"), 16
        elif sz == 0:
            sz = b - pos
        if sz < hl or pos + sz > b:
            break
        yield typ, pos + hl, pos + sz
        pos += sz


MP4_CODECS = {"avc1": "H.264", "avc3": "H.264", "hvc1": "H.265", "hev1": "H.265", "vp09": "VP9", "av01": "AV1",
              "mp4v": "MPEG-4", "apch": "ProRes", "apcn": "ProRes"}


def _probe_mp4(path):
    out = {}
    with open(path, "rb") as f:
        size = os.fstat(f.fileno()).st_size
        pos, moov = 0, None
        while pos + 8 <= size:
            f.seek(pos)
            hdr = f.read(16)
            if len(hdr) < 8:
                break
            sz, typ, hl = int.from_bytes(hdr[:4], "big"), hdr[4:8], 8
            if sz == 1 and len(hdr) >= 16:
                sz, hl = int.from_bytes(hdr[8:16], "big"), 16
            elif sz == 0:
                sz = size - pos
            if sz < hl:
                break
            if typ == b"moov":
                if sz - hl > 64 * 1024 * 1024:
                    return out
                f.seek(pos + hl)
                moov = f.read(sz - hl)
                break
            pos += sz
    if not moov:
        return out
    movie_ts = movie_du = None
    for typ, a, b in _boxes(moov, 0, len(moov)):
        if typ == b"mvhd":
            if moov[a] == 1:
                movie_ts, movie_du = int.from_bytes(moov[a + 20:a + 24], "big"), int.from_bytes(moov[a + 24:a + 32], "big")
            else:
                movie_ts, movie_du = int.from_bytes(moov[a + 12:a + 16], "big"), int.from_bytes(moov[a + 16:a + 20], "big")
        elif typ == b"trak":
            handler, info = None, {}
            for t1, a1, b1 in _boxes(moov, a, b):
                if t1 == b"tkhd":
                    info["w"] = int.from_bytes(moov[b1 - 8:b1 - 4], "big") >> 16
                    info["h"] = int.from_bytes(moov[b1 - 4:b1], "big") >> 16
                elif t1 == b"mdia":
                    for t2, a2, b2 in _boxes(moov, a1, b1):
                        if t2 == b"mdhd":
                            if moov[a2] == 1:
                                info["ts"], info["du"] = int.from_bytes(moov[a2 + 20:a2 + 24], "big"), int.from_bytes(moov[a2 + 24:a2 + 32], "big")
                            else:
                                info["ts"], info["du"] = int.from_bytes(moov[a2 + 12:a2 + 16], "big"), int.from_bytes(moov[a2 + 16:a2 + 20], "big")
                        elif t2 == b"hdlr":
                            handler = bytes(moov[a2 + 8:a2 + 12])
                        elif t2 == b"minf":
                            for t3, a3, b3 in _boxes(moov, a2, b2):
                                if t3 != b"stbl":
                                    continue
                                for t4, a4, b4 in _boxes(moov, a3, b3):
                                    if t4 == b"stsd":
                                        cc = bytes(moov[a4 + 12:a4 + 16]).decode("latin1")
                                        info["codec"] = MP4_CODECS.get(cc, cc)
                                        sd = bytes(moov[a4:b4])
                                        if b"dvcC" in sd or b"dvvC" in sd or cc in ("dvh1", "dvhe"):
                                            info["hdr"] = "Dolby Vision"
                                        else:
                                            k = sd.find(b"colr")
                                            if k >= 0 and sd[k + 4:k + 8] == b"nclx":
                                                tr = int.from_bytes(sd[k + 10:k + 12], "big")  # transfer: 16 = PQ (HDR10), 18 = HLG
                                                if tr in (16, 18):
                                                    info["hdr"] = "HLG HDR" if tr == 18 else "HDR10"
                                    elif t4 == b"stts":
                                        n = int.from_bytes(moov[a4 + 4:a4 + 8], "big")
                                        info["frames"] = sum(int.from_bytes(moov[a4 + 8 + 8 * i:a4 + 12 + 8 * i], "big")
                                                             for i in range(min(n, 200000)))
            if handler == b"vide":
                out["w"], out["h"], out["c"] = info.get("w"), info.get("h"), info.get("codec")
                if info.get("hdr"):
                    out["hdr"] = info["hdr"]
                if info.get("ts") and info.get("du"):
                    out["d"] = info["du"] / float(info["ts"])
                    if info.get("frames"):
                        out["f"] = round(info["frames"] / out["d"], 2)
                break
    if "d" not in out and movie_ts and movie_du:
        out["d"] = movie_du / float(movie_ts)
    return out


def _ebml_id(buf, pos):
    b, n, m = buf[pos], 1, 0x80
    while n <= 4 and not (b & m):
        m >>= 1
        n += 1
    if n > 4:
        raise ValueError("bad id")
    return int.from_bytes(buf[pos:pos + n], "big"), n


def _ebml_size(buf, pos):
    b, n, m = buf[pos], 1, 0x80
    while n <= 8 and not (b & m):
        m >>= 1
        n += 1
    if n > 8:
        raise ValueError("bad size")
    v = b & (m - 1)
    for i in range(1, n):
        v = (v << 8) | buf[pos + i]
    return (None if v == (1 << (7 * n)) - 1 else v), n


def _ebml_children(buf, a, b):
    pos = a
    while pos < b:
        eid, n1 = _ebml_id(buf, pos)
        sz, n2 = _ebml_size(buf, pos + n1)
        s = pos + n1 + n2
        e = b if sz is None else min(b, s + sz)
        yield eid, s, e
        pos = e


MKV_CODECS = {"V_VP9": "VP9", "V_VP8": "VP8", "V_AV1": "AV1", "V_MPEG4/ISO/AVC": "H.264", "V_MPEGH/ISO/HEVC": "H.265"}


def _probe_mkv(path):
    with open(path, "rb") as f:
        buf = f.read(2 * 1024 * 1024)
    out, scale = {}, 1000000
    try:
        for eid, a, b in _ebml_children(buf, 0, len(buf)):
            if eid != 0x18538067:  # Segment
                continue
            for e2, a2, b2 in _ebml_children(buf, a, b):
                if e2 == 0x1549A966:  # Info
                    dur = None
                    for e3, a3, b3 in _ebml_children(buf, a2, b2):
                        if e3 == 0x2AD7B1:
                            scale = int.from_bytes(buf[a3:b3], "big")
                        elif e3 == 0x4489:
                            dur = struct.unpack(">f" if b3 - a3 == 4 else ">d", buf[a3:b3])[0]
                    if dur:
                        out["d"] = dur * scale / 1e9
                elif e2 == 0x1654AE6B:  # Tracks
                    for e3, a3, b3 in _ebml_children(buf, a2, b2):
                        if e3 != 0xAE:
                            continue
                        t = {}
                        for e4, a4, b4 in _ebml_children(buf, a3, b3):
                            if e4 == 0x83:
                                t["type"] = int.from_bytes(buf[a4:b4], "big")
                            elif e4 == 0x86:
                                t["codec"] = bytes(buf[a4:b4]).decode("latin1")
                            elif e4 == 0x23E383:
                                t["dd"] = int.from_bytes(buf[a4:b4], "big")
                            elif e4 == 0xE0:
                                for e5, a5, b5 in _ebml_children(buf, a4, b4):
                                    if e5 == 0xB0:
                                        t["w"] = int.from_bytes(buf[a5:b5], "big")
                                    elif e5 == 0xBA:
                                        t["h"] = int.from_bytes(buf[a5:b5], "big")
                        if t.get("type") == 1 and "w" not in out:
                            out["w"], out["h"] = t.get("w"), t.get("h")
                            out["c"] = MKV_CODECS.get(t.get("codec"), (t.get("codec") or "").replace("V_", ""))
                            if t.get("dd"):
                                out["f"] = round(1e9 / t["dd"], 2)
                elif e2 == 0x1F43B675:  # first Cluster: header part is over
                    break
            break
    except Exception:
        pass
    return out


def probe_video(path):
    """Resolution / codec / length / fps from the file's own header. Returns {} when it can't tell."""
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext in (".mp4", ".mov", ".m4v"):
            return _probe_mp4(path)
        if ext in (".webm", ".mkv"):
            return _probe_mkv(path)
    except Exception as e:  # noqa
        LOG.info("could not read video header of %s: %s", path, e)
    return {}


# ------------------------------------------------------------------ Report tab: scan every file and describe it
RS = {"state": "idle", "phase": "", "found": 0, "done": 0, "error": "", "rows": [], "folders": [], "outdir": "",
      "cancel": threading.Event(),
      "est": {"state": "idle", "done": 0, "total": 0, "msg": "", "error": "", "result": None, "cancel": threading.Event()}}
VIDEO_SUFFIXES = tuple(b + e for e in ("", "_gpu", "_slow") for b in ("_480p", "_1080p", "_1080p_hq", "_4k_hevc", "_hb"))


def rs_row(p, size, mns, outdir):
    ext = os.path.splitext(p)[1].lower()
    stem = os.path.splitext(os.path.basename(p))[0].lower()
    is_video = ext in VIDEO_EXTS
    row = {"p": p, "s": size, "m": int(mns // 1000000000), "k": "v" if is_video else "i", "e": ext, "st": "todo"}
    if is_video:
        info = probe_video(p)
        for k in ("w", "h", "c", "d", "f"):
            if info.get(k):
                row[k] = info[k]
        if info.get("hdr"):
            row["pr"] = info["hdr"]
        if row.get("d"):
            row["b"] = int(size * 8 / row["d"])
        if OUT_SUFFIX_RE.search(stem):
            row["st"] = "out"
            return row
    else:
        try:
            with Image.open(p) as im:
                row["w"], row["h"], row["c"], row["x"] = im.size[0], im.size[1], im.format or "", im.mode
                why = img_protect(im.info)
                if why:
                    row["pr"] = why.split(" - ")[0]
        except Exception:
            row["c"] = "unreadable"
        if ext == ".webp":
            row["st"] = "out"
            return row
    item = {"path": p, "size": size}
    res = None
    if is_video:
        for i, sfx in enumerate(VIDEO_SUFFIXES):
            res = already_done(item, sfx, ".mp4", None, outdir, check_db=(i == 0))
            if res:
                break
    else:
        res = already_done(item, "", ".webp", None, outdir)
    if res and res["status"] == "done":
        row["st"], row["ns"] = "done", res["new_size"]
    elif res and res["status"] == "kept":
        row["st"] = "kept"
    return row


def rs_run(folders, recursive, outdir):
    st = RS
    try:
        st.update(state="scanning", phase="Listing files...", found=0, done=0, error="", rows=[])
        found, seen = [], set()
        for f in folders:
            f = os.path.abspath(f)
            if not os.path.isdir(f):
                continue
            walker = os.walk(f) if recursive else [(f, [], os.listdir(f))]
            for root, dirs, names in walker:
                if st["cancel"].is_set():
                    raise Cancelled()
                dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in SKIP_DIRS]
                for fn in names:
                    ext = os.path.splitext(fn)[1].lower()
                    if fn.startswith(".") or (ext not in EXTS and ext not in VIDEO_EXTS and ext != ".webp"):
                        continue
                    p = os.path.join(root, fn)
                    k = fkey(p)
                    if k in seen:
                        continue
                    try:
                        s = os.stat(p)
                    except OSError:
                        continue
                    if not _stat.S_ISREG(s.st_mode):
                        continue
                    seen.add(k)
                    found.append((p, s.st_size, s.st_mtime_ns))
                st["found"] = len(found)
        st["phase"] = "Reading details..."
        st["total"] = len(found)

        def work(a):
            if st["cancel"].is_set():
                return None
            try:
                r = rs_row(a[0], a[1], a[2], outdir)
            except Exception as e:  # noqa
                LOG.warning("report: could not read %s: %s", a[0], e)
                r = {"p": a[0], "s": a[1], "m": int(a[2] // 1000000000), "k": "i", "e": os.path.splitext(a[0])[1].lower(),
                     "st": "todo", "c": "unreadable"}
            with LOCK:
                st["done"] += 1
            return r

        with ThreadPoolExecutor(max_workers=4) as ex:
            rows = list(ex.map(work, found))
        if st["cancel"].is_set():
            raise Cancelled()
        rows = [r for r in rows if r]
        rows.sort(key=lambda r: r["p"].lower())
        st["rows"] = rows
        st["state"] = "done"
        LOG.info("report scan finished: %d files in %s", len(rows), folders)
    except Cancelled:
        st["state"] = "cancelled"
    except Exception as e:  # noqa
        LOG.exception("report scan failed")
        st.update(state="error", error="%s (details in logs/squeezer.log)" % str(e)[:200])


# ------------------------------------------------------------------ Report tab: estimating savings
EST_IMAGE_PRESETS = ["balanced", "high", "archive", "max"]
# rough typical output of each HandBrake preset: (Mbit/s at the preset's own size, width, height, fps)
VIDEO_REF = {"gameplay": (1.6, 854, 480, 30), "balanced": (6.0, 1920, 1080, 30),
             "high": (10.0, 1920, 1080, 30), "keep4k": (18.0, 3840, 2160, 60)}


def est_image_one(path, orig_size, preset, fmt="webp"):
    cfg = PRESETS[preset]
    with Image.open(path) as im0:
        im0.load()
        im = to_working(im0)
    if im.mode == "RGBA" and im.getchannel("A").getextrema() == (255, 255):
        im = im.convert("RGB")
    if max(im.size) > 16383:
        return None
    if fmt == "jpeg" and im.mode != "RGBA":
        size, score, q = 0, 0.0, None
        for q in JPEG_LADDER[preset]:
            buf = io.BytesIO()
            im.convert("RGB").save(buf, "JPEG", quality=q, optimize=True, subsampling=0 if q >= 93 else 2)
            size = buf.tell()
            buf.seek(0)
            chk = Image.open(buf).convert("RGB")
            chk.load()
            score = psnr(im.convert("RGB"), chk)
            if cfg["min_psnr"] is None or score >= cfg["min_psnr"]:
                break
        return min(size, orig_size), score, q
    size, score, q = 0, 0.0, None
    for q in cfg["ladder"]:
        buf = io.BytesIO()
        if q == "lossless":
            im.save(buf, "WEBP", method=5, lossless=True, quality=80)
        else:
            im.save(buf, "WEBP", method=5, quality=int(q))
        size = buf.tell()
        buf.seek(0)
        chk = Image.open(buf).convert(im.mode)
        chk.load()
        score = psnr(im, chk)
        if q == "lossless" or cfg["min_psnr"] is None or score >= cfg["min_psnr"]:
            break
    return min(size, orig_size), score, q


def _boot(pairs, rng, k=300):
    vals = []
    for _ in range(k):
        s = [pairs[rng.randrange(len(pairs))] for _ in pairs]
        o = sum(x[0] for x in s)
        vals.append(sum(x[1] for x in s) / o if o else 1.0)
    vals.sort()
    return vals[int(k * 0.1)], vals[int(k * 0.9)]


def est_images(rows, n_total, est):
    todo = [r for r in rows if r["k"] == "i" and r["st"] == "todo" and r.get("c") != "unreadable" and not (OPT["protect"] and r.get("pr"))]
    if not todo:
        return None
    rng = random.Random(12345)
    groups = {}
    for r in todo:
        groups.setdefault(".jpg" if r["e"] == ".jpeg" else r["e"], []).append(r)
    picks = {}
    for e, g in groups.items():
        n = min(len(g), max(4, int(round(n_total * len(g) / float(len(todo))))))
        g = sorted(g, key=lambda r: r["s"])
        step = len(g) / float(n)
        picks[e] = [g[rng.randrange(int(i * step), max(int(i * step) + 1, min(len(g), int((i + 1) * step))))] for i in range(n)]
    jobs = [(e, r, p) for e, rs_ in picks.items() for r in rs_ for p in EST_IMAGE_PRESETS]
    est["total"] += len(jobs)
    samples = {p: {e: [] for e in groups} for p in EST_IMAGE_PRESETS}
    below = {p: 0 for p in EST_IMAGE_PRESETS}

    def work(j):
        e, r, p = j
        if est["cancel"].is_set():
            return None
        try:
            res = est_image_one(r["p"], r["s"], p)
        except Exception as ex_:  # noqa
            LOG.info("estimate skipped %s: %s", r["p"], ex_)
            res = None
        with LOCK:
            est["done"] += 1
        return (e, r, p, res)

    with ThreadPoolExecutor(max_workers=max(1, min(4, os.cpu_count() or 2))) as ex:
        results = list(ex.map(work, jobs))
    if est["cancel"].is_set():
        raise Cancelled()
    psn = {p: [] for p in EST_IMAGE_PRESETS}
    for item in results:
        if not item or not item[3]:
            continue
        e, r, p, (new, score, q) = item
        samples[p][e].append((r["s"], new))
        psn[p].append(score)
        cfg = PRESETS[p]
        if cfg["min_psnr"] and score < cfg["min_psnr"]:
            below[p] += 1
    total_bytes = sum(r["s"] for r in todo)
    gbytes = {e: sum(r["s"] for r in g) for e, g in groups.items()}
    out = {"todo_files": len(todo), "todo_bytes": total_bytes, "sample": sum(len(v) for v in picks.values()),
           "presets": {}, "groups": {}}
    for p in EST_IMAGE_PRESETS:
        after = lo_after = hi_after = 0.0
        for e, gb in gbytes.items():
            pairs = samples[p][e]
            if not pairs:
                after += gb
                lo_after += gb
                hi_after += gb
                continue
            ratio = sum(x[1] for x in pairs) / float(sum(x[0] for x in pairs))
            rl, rh = _boot(pairs, rng)
            after += gb * ratio
            lo_after += gb * rl
            hi_after += gb * rh
            if p == "balanced":
                out["groups"][e] = {"files": len(groups[e]), "bytes": gb, "ratio": ratio}
        n = len(psn[p])
        out["presets"][p] = {"after": int(after), "saved": int(total_bytes - after),
                             "saved_low": int(total_bytes - hi_after), "saved_high": int(total_bytes - lo_after),
                             "psnr_avg": round(sum(psn[p]) / n, 1) if n else None,
                             "psnr_min": round(min(psn[p]), 1) if n else None,
                             "below_target": round(100.0 * below[p] / n) if n else 0}
    return out


def video_guess(row, key):
    br, rw, rh, rfps = VIDEO_REF[key]
    w, h, d, b = row.get("w"), row.get("h"), row.get("d"), row.get("b")
    if not (w and h and d and b):
        return None
    fps = min(row.get("f") or rfps, rfps)
    scale = min(1.0, (min(w, rw) * min(h, rh) * fps) / float(rw * rh * rfps))
    return int(min(row["s"], br * 1e6 * scale * d / 8.0))


def est_videos(rows, keys, test, n_samples, est):
    todo = [r for r in rows if r["k"] == "v" and r["st"] == "todo" and not (OPT["protect"] and r.get("pr"))]
    if not todo:
        return None
    total_bytes = sum(r["s"] for r in todo)
    out = {"todo_files": len(todo), "todo_bytes": total_bytes, "mode": "guess", "presets": {},
           "unknown": sum(1 for r in todo if not r.get("d"))}
    if not test:
        for k in VIDEO_REF:
            after = 0
            for r in todo:
                g = video_guess(r, k)
                after += g if g is not None else int(r["s"] * 0.5)
            out["presets"][k] = {"after": after, "saved": total_bytes - after}
        return out
    hb = find_handbrake()
    if not hb:
        raise RuntimeError("HandBrakeCLI not found - needed for test encodes")
    cand = sorted([r for r in todo if (r.get("d") or 0) >= 6], key=lambda r: r["s"])
    if not cand:
        raise RuntimeError("no videos longer than 6 seconds to test with")
    n = min(n_samples, len(cand))
    rng = random.Random(777)
    step = len(cand) / float(n)
    sample = [cand[rng.randrange(int(i * step), max(int(i * step) + 1, min(len(cand), int((i + 1) * step))))] for i in range(n)]
    est["total"] += n * len(keys)
    tmp = tempfile.mkdtemp(prefix="squeezer_est_")
    ratios = {k: [] for k in keys}
    try:
        for r in sample:
            clip = min(10, int(r["d"]))
            start = max(0, int(min(r["d"] * 0.3, r["d"] - clip)))
            for k in keys:
                if est["cancel"].is_set():
                    raise Cancelled()
                est["msg"] = "test-encoding %s (%s)" % (os.path.basename(r["p"]), VIDEO_PRESETS[k][2])
                dst = os.path.join(tmp, "t.mp4")
                cmd = [hb, "-i", r["p"], "-o", dst, "--preset", VIDEO_PRESETS[k][0],
                       "--start-at", "duration:%d" % start, "--stop-at", "duration:%d" % clip]
                proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                        creationflags=0x08000000 if os.name == "nt" else 0)
                t0 = time.time()
                while proc.poll() is None:
                    if est["cancel"].is_set() or time.time() - t0 > 900:
                        proc.kill()
                        raise Cancelled()
                    time.sleep(0.3)
                if proc.returncode == 0 and os.path.isfile(dst) and os.path.getsize(dst) > 0:
                    src_rate = r["s"] / float(r["d"])
                    ratios[k].append((r["s"], min(1.0, (os.path.getsize(dst) / float(clip)) / src_rate)))
                else:
                    LOG.warning("test encode failed for %s (%s): code %s", r["p"], k, proc.returncode)
                try:
                    os.remove(dst)
                except OSError:
                    pass
                est["done"] += 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    out["mode"] = "test"
    out["sampled"] = [os.path.basename(r["p"]) for r in sample]
    for k in keys:
        pairs = ratios[k]
        if not pairs:
            continue
        w = sum(p[0] for p in pairs)
        ratio = sum(p[0] * p[1] for p in pairs) / w
        lo, hi = min(p[1] for p in pairs), max(p[1] for p in pairs)
        out["presets"][k] = {"after": int(total_bytes * ratio), "saved": int(total_bytes * (1 - ratio)),
                             "saved_low": int(total_bytes * (1 - hi)), "saved_high": int(total_bytes * (1 - lo))}
    for k in VIDEO_REF:  # presets that were not test-encoded still get the rough guess
        if k not in out["presets"]:
            after = sum((video_guess(r, k) or int(r["s"] * 0.5)) for r in todo)
            out["presets"][k] = {"after": after, "saved": total_bytes - after, "guess": True}
    return out


def est_run(params):
    est = RS["est"]
    try:
        est.update(state="running", done=0, total=0, msg="", error="", result=None)
        rows = RS["rows"]
        result = {}
        if params.get("images", True):
            est["msg"] = "compressing sample images..."
            result["images"] = est_images(rows, max(8, min(200, int(params.get("sample", 40)))), est)
        if params.get("videos", True):
            keys = [k for k in params.get("vpresets", []) if k in VIDEO_REF] or ["gameplay", "balanced"]
            result["videos"] = est_videos(rows, keys, bool(params.get("vtest")), 3, est)
        est.update(state="done", result=result, msg="")
        LOG.info("estimate finished")
    except Cancelled:
        est.update(state="cancelled", msg="")
    except Exception as e:  # noqa
        LOG.exception("estimate failed")
        est.update(state="error", error="%s (details in logs/squeezer.log)" % str(e)[:200])


def rs_status():
    est = RS["est"]
    return {"state": RS["state"], "phase": RS["phase"], "found": RS["found"], "done": RS["done"],
            "total": RS.get("total", 0), "error": RS["error"], "count": len(RS["rows"]),
            "est": {"state": est["state"], "done": est["done"], "total": est["total"], "msg": est["msg"],
                    "error": est["error"], "result": est["result"] if est["state"] == "done" else None}}


# ------------------------------------------------------------------ debug helpers
_HB_VER = {}


def hb_version(hb):
    if hb not in _HB_VER:
        try:
            r = subprocess.run([hb, "--version"], capture_output=True, timeout=20,
                               creationflags=0x08000000 if os.name == "nt" else 0)
            txt = (r.stdout + r.stderr).decode("utf-8", "replace").strip().splitlines()
            _HB_VER[hb] = txt[0] if txt else "(no output, code %s)" % r.returncode
        except Exception as e:  # noqa
            _HB_VER[hb] = "could not run: %s" % e
    return _HB_VER[hb]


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


def selftest():
    res = []

    def check(name, fn):
        try:
            ok, detail = fn()
        except Exception as e:  # noqa
            ok, detail = False, "%s: %s" % (type(e).__name__, e)
        res.append({"name": name, "ok": bool(ok), "detail": detail})

    def writable():
        p = os.path.join(BASE_DIR, ".squeezer_selftest")
        with open(p, "w") as f:
            f.write("x")
        os.remove(p)
        return True, BASE_DIR

    def webp():
        im = Image.effect_noise((64, 64), 30).convert("RGB")
        b = io.BytesIO()
        im.save(b, "WEBP", lossless=True)
        b.seek(0)
        back = Image.open(b).convert("RGB")
        s = psnr(im, back)
        return s >= 99, "lossless round trip PSNR %.1f" % s

    def database():
        con = db()
        if con is None:
            return False, "sqlite3 is not available in this Python"
        with DB_LOCK:
            con.execute("SELECT 1").fetchone()
        return True, DB_PATH if _DB["persistent"] else "memory only (%s)" % _DB["error"]

    def tk():
        try:
            import tkinter  # noqa
            return True, "available"
        except Exception:
            return True, "missing - Windows' own dialogs are used instead" if os.name == "nt" else "missing - paste paths instead"

    def ps():
        if os.name != "nt":
            return True, "not needed on this system"
        w = shutil.which("powershell")
        return bool(w), w or "powershell.exe not found"

    def hbc():
        hb = find_handbrake()
        if not hb:
            return True, "not installed (only needed for videos)"
        return True, hb + " - " + hb_version(hb)

    def logf():
        LOG.info("self-test")
        return os.path.isfile(LOG_PATH), LOG_PATH

    check("Program folder is writable", writable)
    check("Pillow can write and read WebP", webp)
    check("Resume database works", database)
    check("Folder picker window (tkinter)", tk)
    check("Windows dialogs (PowerShell)", ps)
    check("HandBrakeCLI (videos)", hbc)
    def heic():
        return True, "available (.heic photos are included)" if HEIC_OK else "not installed (only needed for .heic photos) - run:  python -m pip install pillow-heif"

    def prot():
        a = img_protect({"xmp": b'<x hdrgm:Version="1.0"/>'})
        b = img_protect({"xmp": b'GCamera:MotionPhoto="1"'})
        return bool(a and b and not img_protect({})), "Ultra HDR and Motion Photo markers are recognised"

    check("HEIC photos", heic)
    check("Phone-photo protection logic", prot)
    def benchc():
        d = tempfile.mkdtemp(prefix="bench_", dir=BASE_DIR)
        try:
            p = os.path.join(d, "t.png")
            Image.effect_noise((320, 240), 40).convert("RGB").save(p)
            r = bench_image_once(p, PRESETS["balanced"], 4, d)
            return r["size"] > 0 and r["psnr"] > 20, "%.2fs, %d bytes, %.1f dB" % (r["total"], r["size"], r["psnr"])
        finally:
            shutil.rmtree(d, ignore_errors=True)

    check("Benchmark engine", benchc)

    def ffc():
        ff = find_ffmpeg()
        if not ff:
            return True, "not installed (only needed for videos) - the program can download it"
        enc = ff_encoders(ff)
        return True, "%s - HEVC CPU encoder: %s, NVIDIA encoder listed: %s" % (ff_version(ff), "yes" if "libx265" in enc else "NO", "yes" if "hevc_nvenc" in enc else "no")

    check("FFmpeg (videos)", ffc)
    check("Log file", logf)
    return res


# ------------------------------------------------------------------ Benchmark tab
BENCH = {"state": "idle", "text": "", "done": 0, "total": 0, "error": "", "result": None, "cancel": threading.Event()}
# (key, label shown in the table, WebP effort 0-6: higher = slower and a little smaller)
# (key, label, WebP effort, skip hopeless quality steps)
BENCH_VARIANTS = [("m5", "Effort 5 (default)", 5, True), ("m5o", "Effort 5, old way (tries every step)", 5, False),
                  ("m6", "Effort 6 (smallest, slowest)", 6, True), ("m4", "Effort 4", 4, True), ("m2", "Effort 2", 2, True)]
_BENCH_SEQ = itertools.count(1)


def _crop_png(im, w=320, h=200):
    """Centre crop of an image as a base64 PNG (for the before/after view)."""
    W, H = im.size
    w, h = min(w, W), min(h, H)
    x, y = (W - w) // 2, (H - h) // 2
    buf = io.BytesIO()
    im.crop((x, y, x + w, y + h)).convert("RGB").save(buf, "PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def bench_image_once(path, cfg, method, tmpdir, crops=False, skip=True):
    """One image through the same steps as a real run, with a stopwatch on each step. Output goes to tmpdir."""
    tmp = os.path.join(tmpdir, "b%d.webp" % next(_BENCH_SEQ))
    T = {"decode": 0.0, "encode": 0.0, "check": 0.0, "psnr": 0.0}
    try:
        a = time.perf_counter()
        with Image.open(path) as im0:
            im0.load()
            im = to_working(im0)
        if im.mode == "RGBA" and im.getchannel("A").getextrema() == (255, 255):
            im = im.convert("RGB")
        T["decode"] = time.perf_counter() - a
        if max(im.size) > 16383:
            raise RuntimeError("too large for WebP (over 16383 px)")
        used, score, chk = run_ladder(im, cfg, tmp, None, None, method=method, T=T, skip=skip)
        out = {"size": os.path.getsize(tmp), "psnr": round(score, 1), "q": used, "t": T, "total": sum(T.values()),
               "dims": list(im.size)}
        if crops and chk is not None:
            out["crop"] = _crop_png(chk)
            out["crop_o"] = _crop_png(im)
        return out
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def _gpu_name():
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=name,driver_version", "--format=csv,noheader"],
                           capture_output=True, timeout=8, creationflags=0x08000000 if os.name == "nt" else 0)
        return r.stdout.decode("utf-8", "replace").strip().splitlines()[0] if r.returncode == 0 and r.stdout.strip() else ""
    except Exception:  # noqa
        return ""


def _bench_env():
    try:
        webp_v = _features.version("webp")
    except Exception:  # noqa
        webp_v = "?"
    hb = find_handbrake()
    return {"cpus": os.cpu_count() or 1, "os": platform.platform(), "python": sys.version.split()[0],
            "pillow": getattr(Image, "__version__", "?"), "webp": webp_v, "gpu": _gpu_name(),
            "handbrake": hb_version(hb) if hb else "not found", "version": VERSION,
            "ffmpeg": ff_version(find_ffmpeg()) if find_ffmpeg() else "not found"}


def bench_summary(res):
    e = res["env"]
    L = ["BENCHMARK - Convenient Compressor %s | %d CPU threads | %s | Python %s | Pillow %s (WebP %s) | GPU: %s | FFmpeg: %s | HandBrake: %s" % (
        e["version"], e["cpus"], e["os"], e["python"], e["pillow"], e["webp"], e["gpu"] or "none found", e["ffmpeg"], e["handbrake"])]
    im = res.get("images")
    if im:
        L.append("Preset %s. %d sample image(s), average %s, %s" % (res["preset"], im["n"], fmt_bytes(im["avg_orig"]), im["dims"]))
        L.append("IMAGES  setting | s per image | size vs original | lowest PSNR | split decode/encode/check/psnr (s)")
        for v in im["variants"]:
            p = v["phases"]
            L.append("  %s | %.2f | %.1f%% | %.1f dB | %.2f/%.2f/%.2f/%.2f | steps %s" % (
                v["label"], v["mean"], 100 * v["ratio"], v["minpsnr"], p["decode"], p["encode"], p["check"], p["psnr"],
                ",".join("q" + r if r != "lossless" else "lossless" for r in v["rungs"])))
    wk = res.get("workers")
    if wk:
        L.append("WORKERS (effort %d, %d images per run, app default is %d): %s" % (
            wk["method"], wk["tasks"], wk["default"], "; ".join("%d -> %.0f img/min" % (r["w"], r["ipm"]) for r in wk["rows"])))
    vd = res.get("video")
    if vd:
        if vd.get("error"):
            L.append("VIDEO: " + vd["error"])
        for r in vd["rows"]:
            L.append("VIDEO %s | %s | %.1fx real time | %.1f Mbps out%s" % (
                r["file"], r["label"], r["speed"], r["mbps"], "" if r["ok"] else " | FAILED: " + r["err"]))
    return "\n".join(L)


def bench_run(params):
    B = BENCH
    cancel = B["cancel"]
    tmpdir = None
    try:
        imgs = [p for p in (params.get("images") or []) if os.path.isfile(p)][:12]
        vids = [p for p in (params.get("videos") or []) if os.path.isfile(p)][:2]
        tests = params.get("tests") or {}
        preset = params.get("preset") if params.get("preset") in PRESETS else "balanced"
        cfg = PRESETS[preset]
        cpus = os.cpu_count() or 1
        default_w = max(2, min(8, cpus))
        method_now = params.get("effort") if params.get("effort") in (2, 4, 5, 6) else ENC_METHOD[0]
        for d in os.listdir(BASE_DIR):  # leftovers of an interrupted earlier run
            if d.startswith("bench_") and os.path.isdir(os.path.join(BASE_DIR, d)):
                shutil.rmtree(os.path.join(BASE_DIR, d), ignore_errors=True)
        tmpdir = tempfile.mkdtemp(prefix="bench_", dir=BASE_DIR)

        do_img = bool(tests.get("images")) and imgs
        do_wk = bool(tests.get("workers")) and imgs
        do_vid = bool(tests.get("video")) and vids
        tasks = (imgs * 8)[:max(8, len(imgs))] if imgs else []
        wlist = sorted({1, 2, max(1, cpus // 2), cpus, default_w})
        ff = find_ffmpeg() if do_vid else ""
        hb = find_handbrake() if (do_vid and not ff) else ""
        vkey = params.get("vkey") if params.get("vkey") in VIDEO_PRESETS else "gameplay"
        vconf = []
        if do_vid and ff:
            vconf = [("CPU, medium (x265)", "cpu", [], []), ("CPU, slow (x265, smallest)", "slow", [], [])]
            if params.get("vgpu"):
                vconf.append(("NVIDIA graphics card", "gpu", [], []))
        elif do_vid and hb:
            pname = VIDEO_PRESETS[vkey][0]
            vconf.append(("CPU: " + pname, pname, [], []))
            if params.get("vgpu"):
                gname, gextra = gpu_plan(hb, vkey, pname)
                vconf.append(("NVIDIA GPU: " + gname, gname, gextra, []))
        B["total"] = (len(imgs) * len(BENCH_VARIANTS) if do_img else 0) + (len(tasks) * len(wlist) if do_wk else 0) + len(vids) * len(vconf)
        B["done"] = 0
        res = {"env": _bench_env(), "preset": preset, "images": None, "workers": None, "video": None}

        for p in imgs:  # read every sample once so the first timed run is not slowed by a cold disk
            with open(p, "rb") as f:
                while f.read(1 << 22):
                    pass

        if do_img:
            rows = []
            for p in imgs:
                row = {"name": os.path.basename(p), "orig": os.path.getsize(p), "v": {}}
                for key, label, method, skp in BENCH_VARIANTS:
                    if cancel.is_set():
                        raise Cancelled()
                    B["text"] = "Images: %s with %s" % (row["name"], label)
                    r = bench_image_once(p, cfg, method, tmpdir, crops=True, skip=skp)
                    row["dims"] = r["dims"]
                    if "crop_o" in r:
                        row["crop_o"] = r.pop("crop_o")
                    row["v"][key] = r
                    B["done"] += 1
                rows.append(row)
            n = len(rows)
            tot_orig = sum(r["orig"] for r in rows)
            variants = []
            for key, label, method, skp in BENCH_VARIANTS:
                tt = sum(r["v"][key]["total"] for r in rows)
                ph = {k: sum(r["v"][key]["t"][k] for r in rows) / n for k in ("decode", "encode", "check", "psnr")}
                size = sum(r["v"][key]["size"] for r in rows)
                variants.append({"key": key, "label": label, "method": method, "mean": tt / n, "size": size,
                                 "ratio": size / tot_orig if tot_orig else 1.0, "phases": ph,
                                 "minpsnr": min(r["v"][key]["psnr"] for r in rows),
                                 "rungs": [str(r["v"][key]["q"]) for r in rows]})
            d0 = rows[0].get("dims") or [0, 0]
            res["images"] = {"n": n, "rows": rows, "variants": variants, "avg_orig": tot_orig / n,
                             "dims": "%dx%d" % (d0[0], d0[1])}

        if do_wk:
            wrows = []
            for w in wlist:
                if cancel.is_set():
                    raise Cancelled()
                B["text"] = "Speed with %d worker%s" % (w, "" if w == 1 else "s")

                def one(p):
                    if cancel.is_set():
                        raise Cancelled()
                    bench_image_once(p, cfg, method_now, tmpdir)
                    B["done"] += 1

                t0 = time.perf_counter()
                with ThreadPoolExecutor(w) as ex:
                    for f in [ex.submit(one, p) for p in tasks]:
                        f.result()
                wall = time.perf_counter() - t0
                wrows.append({"w": w, "wall": wall, "ipm": len(tasks) * 60.0 / wall})
            res["workers"] = {"method": method_now, "tasks": len(tasks), "rows": wrows, "default": default_w}

        if do_vid:
            vd = {"rows": [], "error": ""}
            if not ff and not hb:
                vd["error"] = "No video tool found - download FFmpeg first (Compress tab > Videos, or the simple screen)."
                B["done"] += len(vids)
            else:
                secs_want = max(5, min(120, int(params.get("vseconds") or 20)))
                for vp in vids:
                    info = probe_video(vp)
                    dur = info.get("d") or 0
                    secs = int(min(secs_want, dur)) if dur else secs_want
                    secs = max(secs, 1)
                    for label, name, extra, _x in vconf:
                        if cancel.is_set():
                            raise Cancelled()
                        B["text"] = "Video: %s - %s" % (os.path.basename(vp), label)
                        out = os.path.join(tmpdir, "v%d.mp4" % next(_BENCH_SEQ))
                        t0 = time.perf_counter()
                        if ff:
                            rc, errs, _n = encode_ff(ff, {}, vp, out, vkey, name, info, cancel, secs=secs)
                        else:
                            cmd = [hb, "-i", vp, "-o", out, "--preset", name] + extra + ["--stop-at", "duration:%d" % secs]
                            rc, errs = _run_hb(cmd, {}, cancel)
                        wall = time.perf_counter() - t0
                        ok = rc == 0 and os.path.isfile(out) and os.path.getsize(out) > 0
                        size = os.path.getsize(out) if ok else 0
                        vd["rows"].append({"file": os.path.basename(vp), "label": label, "secs": secs, "wall": wall,
                                           "speed": secs / wall if wall else 0.0, "size": size,
                                           "mbps": size * 8 / secs / 1e6 if ok else 0.0, "ok": ok,
                                           "err": "" if ok else " | ".join(l for l in errs[-2:] if l)[:200],
                                           "dur": dur, "orig": os.path.getsize(vp)})
                        try:
                            os.remove(out)
                        except OSError:
                            pass
                        B["done"] += 1
            res["video"] = vd

        res["summary"] = bench_summary(res)
        B["result"] = res
        B["state"] = "done"
    except Cancelled:
        B["state"] = "cancelled"
    except Exception as e:  # noqa
        LOG.warning("benchmark failed: %s", e, exc_info=True)
        B["error"] = str(e)[:200]
        B["state"] = "error"
    finally:
        if tmpdir:
            shutil.rmtree(tmpdir, ignore_errors=True)


def bench_pick(folder, kind, n):
    """n sample files from a folder, spread over its size range (skips tiny files when there are enough big ones)."""
    found = scan([folder], True, "video" if kind == "video" else "image")
    big = [f for f in found if f[1] >= 500 * 1024]
    pool = sorted(big if len(big) >= n else found, key=lambda x: x[1])
    if not pool:
        return [], len(found)
    picks = []
    for i in range(min(n, len(pool))):
        picks.append(pool[int((i + 0.5) / min(n, len(pool)) * len(pool))][0])
    return picks, len(found)


# ------------------------------------------------------------------ exact duplicate finder (Report tab)
DUP = {"state": "idle", "phase": "", "done": 0, "total": 0, "groups": [], "error": "", "wasted": 0, "files": 0,
       "cancel": threading.Event()}


def _hash_file(path, size):
    h = hashlib.blake2b(digest_size=16)
    with open(path, "rb") as f:
        if size <= 2 << 20:
            h.update(f.read())
        else:  # first + last megabyte first; only look at the whole file if those match
            h.update(f.read(1 << 20))
            f.seek(-(1 << 20), 2)
            h.update(f.read(1 << 20))
    return h.hexdigest()


def _hash_full(path):
    h = hashlib.blake2b(digest_size=16)
    with open(path, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def dup_run(rows):
    d = DUP
    try:
        d.update(state="running", phase="Grouping by file size...", done=0, total=0, groups=[], error="", wasted=0, files=0)
        by = {}
        for r in rows:
            if r["s"] > 0:
                by.setdefault(r["s"], []).append(r["p"])
        cand = [(sz, ps) for sz, ps in by.items() if len(ps) > 1]
        d["total"] = sum(len(ps) for _, ps in cand)
        d["phase"] = "Comparing files that have the same size..."

        def stat_ns(pth):
            try:
                return os.stat(pth).st_mtime_ns
            except OSError:
                return None

        def first(a):
            sz, pth = a
            if d["cancel"].is_set():
                return None
            try:
                hv = _hash_file(pth, sz)
            except OSError:
                hv = None
            with LOCK:
                d["done"] += 1
            return (sz, hv, pth)

        with ThreadPoolExecutor(max_workers=4) as ex:
            res = list(ex.map(first, [(sz, pth) for sz, ps in cand for pth in ps]))
        if d["cancel"].is_set():
            raise Cancelled()
        sub = {}
        for r in res:
            if r and r[1]:
                sub.setdefault((r[0], r[1]), []).append(r[2])
        sub = {k: v for k, v in sub.items() if len(v) > 1}
        big = [(k, v) for k, v in sub.items() if k[0] > (2 << 20)]
        d["total"] += sum(len(v) for _, v in big)

        def full(a):
            if d["cancel"].is_set():
                return None
            try:
                hv = _hash_full(a[1])
            except OSError:
                hv = None
            with LOCK:
                d["done"] += 1
            return (a[0], hv, a[1])

        final = {}
        for (sz, hv), ps in sub.items():
            if sz <= (2 << 20):
                final[(sz, hv)] = ps
        if big:
            d["phase"] = "Confirming large files..."
            with ThreadPoolExecutor(max_workers=4) as ex:
                res2 = list(ex.map(full, [(k[0], pth) for k, v in big for pth in v]))
            if d["cancel"].is_set():
                raise Cancelled()
            for r in res2:
                if r and r[1]:
                    final.setdefault((r[0], r[1]), []).append(r[2])
        groups = []
        for (sz, hv), ps in final.items():
            if len(ps) < 2:
                continue
            files = [{"p": q, "ns": stat_ns(q)} for q in sorted(ps, key=lambda x: (stat_ns(x) or 0, x.lower()))]
            files = [f for f in files if f["ns"] is not None]
            if len(files) > 1:
                groups.append({"size": sz, "files": files})
        groups.sort(key=lambda g: g["size"] * (len(g["files"]) - 1), reverse=True)
        for i, g in enumerate(groups):
            g["id"] = i
        d["groups"] = groups
        d["wasted"] = sum(g["size"] * (len(g["files"]) - 1) for g in groups)
        d["files"] = sum(len(g["files"]) for g in groups)
        d["state"] = "done"
        LOG.info("duplicate scan finished: %d groups, %d files, %d bytes wasted", len(groups), d["files"], d["wasted"])
    except Cancelled:
        d["state"] = "cancelled"
    except Exception as e:  # noqa
        LOG.exception("duplicate scan failed")
        d.update(state="error", error="%s (details in logs/squeezer.log)" % str(e)[:200])


def dup_delete(remove):
    """remove = [[group id, file index], ...]. At least one copy of every group always stays."""
    out = []
    by = {}
    for pair in remove:
        try:
            by.setdefault(int(pair[0]), set()).add(int(pair[1]))
        except Exception:
            continue
    for gid, idxs in by.items():
        try:
            g = DUP["groups"][gid]
        except Exception:
            out.append({"group": gid, "ok": False, "msg": "unknown group"})
            continue
        files = g["files"]
        keepers = [f for i, f in enumerate(files) if i not in idxs and not f.get("gone")]

        def same(f):
            try:
                st = os.stat(f["p"])
                return st.st_size == g["size"] and st.st_mtime_ns == f["ns"]
            except OSError:
                return False

        if not keepers or not any(same(f) for f in keepers):
            out.append({"group": gid, "ok": False, "msg": "a copy has to stay - nothing removed from this group"})
            continue
        for i in sorted(idxs):
            if i < 0 or i >= len(files) or files[i].get("gone"):
                continue
            f = files[i]
            try:
                if not same(f):
                    raise RuntimeError("file changed since the scan - kept")
                where = recycle(f["p"])
                f["gone"] = True
                out.append({"group": gid, "idx": i, "ok": True, "msg": "moved to " + where, "size": g["size"]})
            except Exception as e:  # noqa
                out.append({"group": gid, "idx": i, "ok": False, "msg": str(e)[:160]})
    LOG.info("duplicates removed: %d ok, %d failed", sum(1 for x in out if x["ok"]), sum(1 for x in out if not x["ok"]))
    return out


# ------------------------------------------------------------------ saved profiles, disk space check
def profiles_load():
    try:
        with open(PROFILES_PATH, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def profiles_save(data):
    tmp = PROFILES_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    os.replace(tmp, PROFILES_PATH)


def disk_warning(ids, outdir):
    need = {}
    for i in ids:
        it = ITEMS[i]
        folder = outdir or os.path.dirname(it["path"])
        try:
            dev = os.stat(folder).st_dev
        except OSError:
            continue
        cur = need.setdefault(dev, [folder, 0.0])
        cur[1] += it["size"] * (0.35 if it["kind"] == "image" else 0.6)
    msgs = []
    for folder, nb in need.values():
        try:
            free = shutil.disk_usage(folder).free
        except OSError:
            continue
        if free < nb + 256 * 1024 * 1024:
            msgs.append("%s has only %s free; this run may need up to about %s." % (folder, fmt_bytes(free), fmt_bytes(nb)))
    return "\n".join(msgs)


# ------------------------------------------------------------------ http
MIME = {".webp": "image/webp", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".bmp": "image/bmp"}


def ps_dialog(kind):
    """Windows-only fallback when tkinter is missing: native dialogs through PowerShell.
    kind: 'folder' | 'image' | 'video'. Returns a list of paths (maybe empty), or None if it can't run."""
    if os.name != "nt":
        return None
    pre = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Add-Type -AssemblyName System.Windows.Forms; " \
          "$o=New-Object System.Windows.Forms.Form; $o.TopMost=$true; "
    if kind == "folder":
        script = pre + "$d=New-Object System.Windows.Forms.FolderBrowserDialog; $d.Description='Choose a folder'; " \
                       "if($d.ShowDialog($o) -eq 'OK'){ Write-Output $d.SelectedPath }"
    else:
        flt = ("Videos|*.mp4;*.mov;*.mkv;*.avi;*.wmv;*.m4v;*.webm;*.ts;*.mts;*.m2ts;*.flv|All files|*.*" if kind == "video"
               else "Images|*.png;*.jpg;*.jpeg;*.bmp;*.tif;*.tiff|All files|*.*")
        script = pre + "$d=New-Object System.Windows.Forms.OpenFileDialog; $d.Multiselect=$true; $d.Title='Choose files'; " \
                       "$d.Filter='%s'; if($d.ShowDialog($o) -eq 'OK'){ $d.FileNames | ForEach-Object { Write-Output $_ } }" % flt
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-STA", "-ExecutionPolicy", "Bypass", "-Command", script],
                           capture_output=True, timeout=900)
    except Exception:
        return None
    if r.returncode != 0:
        return None
    return [x.strip() for x in r.stdout.decode("utf-8-sig", "replace").splitlines() if x.strip()]


def web_root():
    """Folder with the built React interface (index.html inside), or '' when there is none."""
    for base in (APP_DIR, getattr(sys, "_MEIPASS", None)):
        if base:
            for sub in (os.path.join("frontend", "dist"), "web"):
                p = os.path.join(base, sub)
                if os.path.isfile(os.path.join(p, "index.html")):
                    return p
    return ""


CLASSIC = ["--classic" in sys.argv or bool(os.environ.get("CC_CLASSIC"))]
WINDOW = ["--window" in sys.argv or bool(os.environ.get("CC_WINDOW"))]
DEV = bool(os.environ.get("CC_DEV"))  # development: fixed port 8765 and token "dev", for the Vite dev server


# ------------------------------------------------------------------ helpers for the React interface
def list_dir(p):
    """Folders inside p for the in-app folder browser. p == '' lists shortcuts and drives."""
    p = (p or "").strip()
    home = os.path.expanduser("~")
    if not p:
        out = []
        for name in ("Desktop", "Pictures", "Videos", "Downloads", "Documents"):
            q = os.path.join(home, name)
            if os.path.isdir(q):
                out.append({"name": name, "path": q})
        if os.name == "nt":
            for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
                d = c + ":\\"
                if os.path.exists(d):
                    out.append({"name": "Drive " + c + ":", "path": d})
        else:
            out.append({"name": "/", "path": "/"})
        return {"path": "", "parent": None, "dirs": out, "media": 0}
    p = os.path.abspath(p)
    if not os.path.isdir(p):
        raise ValueError("That folder doesn't exist.")
    dirs, media = [], 0
    try:
        for e in sorted(os.scandir(p), key=lambda e: e.name.lower()):
            if e.name.startswith(".") or e.name.lower() in SKIP_DIRS:
                continue
            try:
                if e.is_dir():
                    dirs.append({"name": e.name, "path": e.path})
                elif os.path.splitext(e.name)[1].lower() in (EXTS | VIDEO_EXTS):
                    media += 1
            except OSError:
                pass
    except OSError as ex:
        raise ValueError("Can't open that folder: %s" % ex)
    par = os.path.dirname(p)
    return {"path": p, "parent": "" if par == p else par, "dirs": dirs, "media": media}


SETTINGS_PATH = os.path.join(APP_DIR, "settings.json")
SETTINGS_KEYS = {"outdir": str, "outMode": str, "preset": str, "vsize": str, "vspeed": str, "imgfmt": str, "vcodec": str, "protect": bool}


def settings_load():
    try:
        with open(SETTINGS_PATH, encoding="utf-8") as f:
            d = json.load(f)
        return {k: d[k] for k in SETTINGS_KEYS if k in d and isinstance(d[k], SETTINGS_KEYS[k])}
    except Exception:
        return {}


def settings_save(new):
    cur = settings_load()
    for k, t in SETTINGS_KEYS.items():
        if k in new and isinstance(new[k], t):
            cur[k] = new[k]
    tmp = SETTINGS_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cur, f)
    os.replace(tmp, SETTINGS_PATH)
    return cur


def history_rows():
    path = os.path.join(REPORT_DIR, "history.csv")
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
    except OSError:
        return []
    return rows[-60:][::-1]


PV_LOCK = threading.Lock()
PREVIEW_W = 720


def _png_b64(im):
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def preview_image(item, preset, imgfmt):
    """Compress one photo in memory and return a same-size crop of before and after (pixels at 100%)."""
    path = item["path"]
    with Image.open(path) as im0:
        im0.load()
        exif, icc = im0.info.get("exif"), im0.info.get("icc_profile")
        im = to_working(im0)
    if im.mode == "RGBA" and im.getchannel("A").getextrema() == (255, 255):
        im = im.convert("RGB")
    d = tempfile.mkdtemp(prefix="bench_", dir=BASE_DIR)
    try:
        tmp = os.path.join(d, "p.part")
        jpeg = imgfmt == "jpeg" and im.mode != "RGBA"
        if jpeg:
            used, score = run_ladder_jpeg(im, preset, tmp, None, icc)
        else:
            used, score, _c = run_ladder(im, PRESETS[preset], tmp, None, icc)
        size = os.path.getsize(tmp)
        with Image.open(tmp) as c0:
            dec = c0.convert(im.mode)
            dec.load()
    finally:
        shutil.rmtree(d, ignore_errors=True)
    w, h = im.size
    cw, ch = min(w, 640), min(h, 400)
    box = ((w - cw) // 2, (h - ch) // 2, (w - cw) // 2 + cw, (h - ch) // 2 + ch)
    return {"kind": "image", "before": _png_b64(im.crop(box)), "after": _png_b64(dec.crop(box)), "w": cw, "h": ch,
            "orig": item["size"], "new": min(size, item["size"]), "psnr": round(score, 1),
            "note": "Both sides are cut from the same spot, shown at full size."}


def _ff_frame(ff, src, out, ss):
    r = subprocess.run([ff, "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-ss", str(ss), "-i", src, "-frames:v", "1",
                        "-vf", "scale=%d:-2" % PREVIEW_W, out], capture_output=True, timeout=90, creationflags=NOWIN)
    return r.returncode == 0 and os.path.isfile(out)


def preview_video(item, vkey, vmode, vcodec):
    """Encode 3 seconds of a video with the chosen settings and return one frame, before and after."""
    ff = find_ffmpeg()
    if not ff:
        raise ValueError("A video preview needs FFmpeg. Set it up first.")
    path = item["path"]
    info = probe_video(path)
    dur = info.get("d") or 0
    start = int(max(0, min(dur * 0.3, dur - 4))) if dur else 0
    d = tempfile.mkdtemp(prefix="bench_", dir=BASE_DIR)
    try:
        clip = os.path.join(d, "c.mp4")
        cancel = threading.Event()
        mode = vmode
        rc, errs, _n = encode_ff(ff, {}, path, clip, vkey, mode, info, cancel, secs=3, codec=vcodec, ss=start or None)
        if (rc != 0 or not os.path.isfile(clip)) and vmode == "gpu":
            rc, errs, _n = encode_ff(ff, {}, path, clip, vkey, "cpu", info, cancel, secs=3, codec=vcodec, ss=start or None)
        if rc != 0 or not os.path.isfile(clip):
            raise ValueError("Couldn't make a preview of this video.")
        a, b = os.path.join(d, "a.png"), os.path.join(d, "b.png")
        if not (_ff_frame(ff, path, a, start + 1) and _ff_frame(ff, clip, b, 1)):
            raise ValueError("Couldn't read a picture from this video.")
        with Image.open(a) as ia, Image.open(b) as ib:
            ia.load(); ib.load()
            before, after = _png_b64(ia.convert("RGB")), _png_b64(ib.convert("RGB").resize(ia.size))
            w, h = ia.size
        csize = os.path.getsize(clip)
        part = item["size"] * 3.0 / dur if dur else 0
        ratio = min(1.0, csize / part) if part else None
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return {"kind": "video", "before": before, "after": after, "w": w, "h": h, "ratio": ratio,
            "note": "A frame from the same moment. The smaller version is stretched to match, so it looks softer than it will on a phone."}


class H(BaseHTTPRequestHandler):
    token = ""
    port = 0

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype, extra=None):
        try:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj).encode("utf-8"), "application/json")

    def _host_ok(self):
        return self.headers.get("Host", "") in ("127.0.0.1:%d" % self.port, "localhost:%d" % self.port)

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, b"forbidden", "text/plain")
        u = urlparse(self.path)
        root = web_root()
        if u.path == "/classic" or (u.path == "/" and (not root or CLASSIC[0])):
            html = PAGE.replace("__TOKEN__", self.token).encode("utf-8")
            return self._send(200, html, "text/html; charset=utf-8")
        if u.path == "/" and root:
            try:
                with open(os.path.join(root, "index.html"), "rb") as f:
                    page = f.read().decode("utf-8")
                inject = '<script>window.__CC_TOKEN__="%s";</script>' % self.token
                page = page.replace("</head>", inject + "</head>", 1) if "</head>" in page else inject + page
                return self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
            except OSError:
                return self._send(500, b"could not read the interface files", "text/plain")
        if u.path in ("/report", "/report.csv"):
            q = parse_qs(u.query)
            if q.get("t", [""])[0] != self.token:
                return self._send(403, b"forbidden", "text/plain")
            try:
                meta = RUNS[int(q.get("run", [RUN_ID[0]])[0])]
            except Exception:
                return self._send(404, b"no report yet", "text/plain")
            if u.path == "/report":
                return self._send(200, report_html(meta).encode("utf-8"), "text/html; charset=utf-8")
            return self._send(200, report_csv_text(meta).encode("utf-8-sig"), "text/csv; charset=utf-8",
                              {"Content-Disposition": 'attachment; filename="ShotSqueezer-report.csv"'})
        if u.path == "/favicon.ico":
            return self._send(204, b"", "image/x-icon")
        if u.path == "/img":
            q = parse_qs(u.query)
            if q.get("t", [""])[0] != self.token:
                return self._send(403, b"forbidden", "text/plain")
            try:
                it = ITEMS[int(q["id"][0])]
                p = it["path"] if q.get("w", ["new"])[0] == "orig" else it.get("new_path")
                if not p or not os.path.isfile(p):
                    raise KeyError
                ext = os.path.splitext(p)[1].lower()
                if ext in MIME:
                    with open(p, "rb") as f:
                        data = f.read()
                    return self._send(200, data, MIME[ext])
                with Image.open(p) as im:
                    buf = io.BytesIO()
                    to_working(im).save(buf, "PNG")
                return self._send(200, buf.getvalue(), "image/png")
            except Exception:
                return self._send(404, b"not found", "text/plain")
        if root and not u.path.startswith("/api/"):  # the built React interface: scripts, styles, images
            import mimetypes
            full = os.path.normpath(os.path.join(root, unquote(u.path).lstrip("/\\")))
            if full.startswith(os.path.normpath(root) + os.sep) and os.path.isfile(full):
                ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
                if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
                    ctype += "; charset=utf-8"
                with open(full, "rb") as f:
                    return self._send(200, f.read(), ctype)
        self._send(404, b"not found", "text/plain")

    def do_POST(self):
        if not self._host_ok() or self.headers.get("X-Token") != self.token:
            return self._json({"error": "forbidden"}, 403)
        LAST_SEEN[0] = time.time()
        try:
            n = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return self._json({"error": "bad request"}, 400)
        path = urlparse(self.path).path
        try:
            if path == "/api/ping":
                return self._json({"ok": True})
            if path == "/api/pick":
                try:
                    rc, txt = run_picker("--pick")
                except Exception as e:  # noqa
                    return self._json({"error": "folder dialog failed: %s" % e})
                if rc == 2:
                    got = ps_dialog("folder")
                    if got is None:
                        return self._json({"error": "No folder dialog available - paste the folder path instead."})
                    return self._json({"path": got[0] if got else ""})
                return self._json({"path": txt.strip()})
            if path == "/api/pickfiles":
                try:
                    rc, txt = run_picker("--pickfiles", "video" if body.get("kind") == "video" else "image")
                except Exception as e:  # noqa
                    return self._json({"error": "file dialog failed: %s" % e})
                if rc == 2:
                    got = ps_dialog("video" if body.get("kind") == "video" else "image")
                    if got is None:
                        return self._json({"error": "No file dialog available - paste the file path instead."})
                    return self._json({"paths": got})
                lines = txt.splitlines()
                return self._json({"paths": [x.strip() for x in lines if x.strip()]})
            if path == "/api/scan":
                if JOB["running"]:
                    return self._json({"error": "a job is running"})
                kind = "video" if body.get("kind") == "video" else "image"
                given = [str(x) for x in (body.get("files") or [])]
                dirs_given = [x for x in given if os.path.isdir(x)]
                found = scan(list(body.get("folders", [])) + dirs_given, bool(body.get("recursive", True)), kind,
                             [x for x in given if x not in dirs_given])
                with LOCK:
                    for i in [i for i, it in ITEMS.items() if it["kind"] == kind]:
                        del ITEMS[i]
                    items = []
                    for p, s in found:
                        i = NEXT_ID[0]
                        NEXT_ID[0] += 1
                        ITEMS[i] = {"id": i, "path": p, "name": os.path.basename(p), "size": s, "kind": kind,
                                    "new_size": None, "psnr": None, "q": "", "status": "pending", "msg": ""}
                        try:
                            mt = int(os.path.getmtime(p))
                        except OSError:
                            mt = 0
                        items.append({"id": i, "name": os.path.basename(p), "path": p, "size": s, "kind": kind, "mtime": mt})
                return self._json({"items": items})
            if path == "/api/start":
                if JOB["running"]:
                    return self._json({"error": "already running"})
                preset = body.get("preset", "balanced")
                if preset not in PRESETS:
                    return self._json({"error": "unknown preset"})
                outdir = (body.get("outdir") or "").strip()
                if outdir:
                    outdir = os.path.abspath(outdir)
                    try:
                        os.makedirs(outdir, exist_ok=True)
                        probe = os.path.join(outdir, ".squeezer_write_test")
                        open(probe, "w").close()
                        os.remove(probe)
                    except OSError as e:
                        return self._json({"error": "Can't use that output folder: %s" % e})
                vkey = body.get("vpreset", "gameplay")
                if vkey == "custom":
                    cname = (body.get("vcustom") or "").strip()
                    if not cname or cname.startswith("-") or len(cname) > 80:
                        return self._json({"error": "Type the exact name of a HandBrake preset (for example: Fast 720p30)."})
                    vp = (cname, "_hb", cname)
                elif vkey in VIDEO_PRESETS:
                    vp = VIDEO_PRESETS[vkey]
                else:
                    return self._json({"error": "unknown video preset"})
                o = body.get("opts") if isinstance(body.get("opts"), dict) else {}
                try:
                    OPT.update(protect=bool(o.get("protect", True)), min_img_kb=max(0, int(float(o.get("min_img_kb") or 0))),
                               skip_hevc=bool(o.get("skip_hevc")), min_vmbps=max(0.0, float(o.get("min_vmbps") or 0)),
                               meta=o.get("meta") if o.get("meta") in ("keep", "gps", "all") else "keep",
                               gpu=bool(o.get("gpu")) or o.get("vmode") == "gpu", after=o.get("after") if o.get("after") in ("sleep", "shutdown") else "none",
                               vmode=o.get("vmode") if o.get("vmode") in ("gpu", "cpu", "slow") else ("gpu" if o.get("gpu") else "cpu"),
                               effort=int(o.get("effort") or 5) if int(o.get("effort") or 5) in (2, 4, 5, 6) else 5,
                               workers=max(0, min(32, int(float(o.get("workers") or 0)))),
                               imgfmt=o.get("imgfmt") if o.get("imgfmt") in ("webp", "jpeg") else "webp",
                               vcodec=o.get("vcodec") if o.get("vcodec") in ("hevc", "h264") else "hevc")
                    ENC_METHOD[0] = OPT["effort"]
                except (TypeError, ValueError):
                    return self._json({"error": "One of the numbers in Options isn't valid."})
                JOB["gpu"] = {"vkey": vkey} if OPT["gpu"] else None
                JOB["gpu_broken"] = False
                JOB["vkey"] = vkey
                if OPT["gpu"]:
                    vp = (vp[0], vp[1] + "_gpu", vp[2] + " GPU")
                elif OPT["vmode"] == "slow" and vkey != "custom":
                    vp = (vp[0], vp[1] + "_slow", vp[2] + " slow")
                if OPT["vcodec"] == "h264" and vkey != "custom":
                    vp = (vp[0], vp[1] + "_h264", vp[2] + " H.264")
                JOB["outdir"] = outdir
                JOB["vpreset"] = vp
                RESERVED.clear()
                want = body.get("ids")
                if not isinstance(want, list):
                    return self._json({"error": "Nothing selected. Scan first."})
                want = {w for w in want if isinstance(w, int)}
                ids = [i for i, it in ITEMS.items() if i in want and it["status"] in ("pending", "cancelled")]
                if not ids:
                    return self._json({"error": "Nothing to compress. Scan first."})
                stems = {}
                for i in ids:
                    if ITEMS[i]["kind"] == "image":
                        k = os.path.splitext(ITEMS[i]["name"])[0].lower()
                        stems[k] = stems.get(k, 0) + 1
                for i in ids:  # same file name in several folders: matching old outputs also compares the picture
                    ITEMS[i]["dupstem"] = ITEMS[i]["kind"] == "image" and stems.get(os.path.splitext(ITEMS[i]["name"])[0].lower(), 0) > 1
                if not body.get("force"):
                    warn = disk_warning(ids, outdir)
                    if warn:
                        return self._json({"confirm": warn})
                JOB["pause"] = threading.Event()
                JOB["shutdown"] = False
                RUN_ID[0] += 1
                meta = {"id": RUN_ID[0], "started": time.time(), "finished": None,
                        "image_label": (preset + (" JPEG" if OPT["imgfmt"] == "jpeg" else "")) if any(ITEMS[i]["kind"] == "image" for i in ids) else "",
                        "video_label": (vp[0] if vp[0] == vp[2] else "%s (%s)" % (vp[2], vp[0])) if any(ITEMS[i]["kind"] == "video" for i in ids) else "",
                        "outdir": outdir or "next to each original", "rows": [ITEMS[i] for i in ids]}
                for i in ids:
                    ITEMS[i]["run"] = meta["id"]
                RUNS[meta["id"]] = meta
                settings = body.get("settings") if isinstance(body.get("settings"), dict) else {}
                meta["db_id"] = db_run_start(settings, len(ids))
                LOG.info("run %s started: %d files, image preset %s, video preset %s, output %s", meta["id"], len(ids),
                         preset, vp[0], outdir or "next to originals")
                JOB["already"] = 0
                JOB.update(running=True, total=len(ids), cancel=threading.Event())
                JOB["results"] = []
                threading.Thread(target=run_job, args=(ids, preset, meta), daemon=True).start()
                return self._json({"total": len(ids)})
            if path == "/api/status":
                since = int(body.get("since", 0))
                with LOCK:
                    res = JOB["results"][since:]
                    done = len(JOB["results"])
                cur = ITEMS.get(JOB["cur"]) if JOB["cur"] is not None else None
                cur = {"id": cur["id"], "name": cur["name"], "pct": cur.get("pct", 0)} if cur else None
                m = RUNS.get(RUN_ID[0])
                rep_path = m.get("html_path", "") if (m and not JOB["running"]) else ""
                return self._json({"running": JOB["running"], "total": JOB["total"], "done": done, "results": res,
                                   "cur": cur, "run": RUN_ID[0], "report": rep_path,
                                   "already": JOB["already"], "paused": JOB["pause"].is_set(), "shutdown": JOB["shutdown"]})
            if path == "/api/pause":
                if not JOB["running"]:
                    return self._json({"paused": False})
                if JOB["pause"].is_set():
                    JOB["pause"].clear()
                else:
                    JOB["pause"].set()
                LOG.info("run %s", "paused" if JOB["pause"].is_set() else "resumed")
                return self._json({"paused": JOB["pause"].is_set()})
            if path == "/api/abortshutdown":
                JOB["shutdown"] = False
                if os.name == "nt":
                    subprocess.run(["shutdown", "/a"], capture_output=True, creationflags=0x08000000)
                return self._json({"ok": True})
            if path == "/api/profiles":
                saved = profiles_load()
                merged = dict(DEFAULT_PROFILES)
                merged.update({k: v for k, v in saved.items() if isinstance(v, dict)})
                return self._json({"profiles": merged, "builtin": list(DEFAULT_PROFILES), "saved": list(saved)})
            if path == "/api/profilesave":
                name = str(body.get("name") or "").strip()[:60]
                st_ = body.get("settings")
                if not name or not isinstance(st_, dict) or len(json.dumps(st_)) > 2000000:
                    return self._json({"error": "Give the profile a name."})
                data = profiles_load()
                data[name] = st_
                profiles_save(data)
                return self._json({"ok": True})
            if path == "/api/profiledelete":
                data = profiles_load()
                data.pop(str(body.get("name") or ""), None)
                profiles_save(data)
                return self._json({"ok": True})
            if path == "/api/benchstart":
                if JOB["running"]:
                    return self._json({"error": "Wait for the compression to finish first - it would distort the timings."})
                if BENCH["state"] == "running":
                    return self._json({"error": "A benchmark is already running."})
                BENCH.update(state="running", text="starting", done=0, total=0, error="", result=None)
                BENCH["cancel"] = threading.Event()
                threading.Thread(target=bench_run, args=(body,), daemon=True).start()
                return self._json({"ok": True})
            if path == "/api/benchstatus":
                b = BENCH
                return self._json({"state": b["state"], "text": b["text"], "done": b["done"], "total": b["total"],
                                   "error": b["error"], "result": b["result"] if b["state"] == "done" else None})
            if path == "/api/benchcancel":
                BENCH["cancel"].set()
                return self._json({"ok": True})
            if path == "/api/benchpick":
                files, found = bench_pick(str(body.get("folder") or ""), body.get("kind") or "image", 4)
                return self._json({"files": files, "found": found})
            if path == "/api/dscan":
                if RS["state"] != "done":
                    return self._json({"error": "Scan first."})
                if DUP["state"] == "running":
                    return self._json({"error": "already running"})
                DUP["cancel"] = threading.Event()
                threading.Thread(target=dup_run, args=(list(RS["rows"]),), daemon=True).start()
                return self._json({"ok": True})
            if path == "/api/dstatus":
                d = DUP
                return self._json({"state": d["state"], "phase": d["phase"], "done": d["done"], "total": d["total"],
                                   "error": d["error"], "wasted": d["wasted"], "files": d["files"],
                                   "ngroups": len(d["groups"]),
                                   "groups": d["groups"][:300] if d["state"] == "done" else []})
            if path == "/api/dcancel":
                DUP["cancel"].set()
                return self._json({"ok": True})
            if path == "/api/ddelete":
                if JOB["running"]:
                    return self._json({"error": "wait for compression to finish"})
                return self._json({"results": dup_delete(body.get("remove") or [])})
            if path == "/api/openreports":
                os.makedirs(REPORT_DIR, exist_ok=True)
                if os.name == "nt":
                    os.startfile(REPORT_DIR)  # noqa
                return self._json({"path": REPORT_DIR})
            if path == "/api/installhb":
                try:
                    return self._json({"path": install_handbrake()})
                except Exception as e:  # noqa
                    return self._json({"error": "Could not download HandBrakeCLI: %s\nGet it manually from handbrake.fr (Downloads > Command line) and put HandBrakeCLI.exe next to this program." % e})
            if path == "/api/ffinfo":
                ff = find_ffmpeg()
                out = {"path": ff, "handbrake": find_handbrake(), "version": ff_version(ff) if ff else "",
                       "x265": ("libx265" in ff_encoders(ff)) if ff else False}
                if ff and body.get("gpu"):
                    out["gpu"] = ff_gpu_ok(ff)
                return self._json(out)
            if path == "/api/ffinstall":
                if FFINST["state"] != "running":
                    threading.Thread(target=ffinstall_run, daemon=True).start()
                    FFINST.update(state="running", msg="Starting...", pct=0, error="")
                return self._json({"ok": True})
            if path == "/api/ffsetpath":
                try:
                    return self._json({"ok": True, "path": ff_set_custom(body.get("path"))})
                except Exception as e:  # noqa
                    return self._json({"error": str(e)[:200]})
            if path == "/api/ffstatus":
                return self._json(dict(FFINST))
            if path == "/api/qestart":
                if QE["state"] == "running":
                    return self._json({"error": "already running"})
                QE.update(state="running", text="Starting", done=0, total=0, error="", result=None)
                QE["cancel"] = threading.Event()
                threading.Thread(target=quick_est, args=(body,), daemon=True).start()
                return self._json({"ok": True})
            if path == "/api/qestatus":
                return self._json({"state": QE["state"], "text": QE["text"], "done": QE["done"], "total": QE["total"],
                                   "error": QE["error"], "result": QE["result"] if QE["state"] == "done" else None})
            if path == "/api/qecancel":
                QE["cancel"].set()
                return self._json({"ok": True})
            if path == "/api/listdir":
                try:
                    return self._json(list_dir(body.get("path")))
                except ValueError as e:
                    return self._json({"error": str(e)})
            if path == "/api/settings":
                try:
                    return self._json({"settings": settings_save(body["set"]) if isinstance(body.get("set"), dict) else settings_load()})
                except Exception as e:  # noqa
                    return self._json({"error": "Couldn't save settings: %s" % e})
            if path == "/api/history":
                return self._json({"rows": history_rows(), "counts": db_counts()})
            if path == "/api/preview":
                with LOCK:
                    it = dict(ITEMS.get(body.get("id"), {})) if isinstance(body.get("id"), int) else {}
                if not it:
                    return self._json({"error": "Pick a file first."})
                if not PV_LOCK.acquire(blocking=False):
                    return self._json({"error": "A preview is already being made."})
                try:
                    if it["kind"] == "image":
                        pr = body.get("preset") if body.get("preset") in PRESETS else "balanced"
                        return self._json(preview_image(it, pr, "jpeg" if body.get("imgfmt") == "jpeg" else "webp"))
                    vk = body.get("vpreset") if body.get("vpreset") in FF_PRESETS else "balanced"
                    vm = body.get("vmode") if body.get("vmode") in ("gpu", "cpu", "slow") else "cpu"
                    return self._json(preview_video(it, vk, vm, "h264" if body.get("vcodec") == "h264" else "hevc"))
                except Exception as e:  # noqa
                    LOG.warning("preview failed: %s", e, exc_info=True)
                    return self._json({"error": str(e)[:200]})
                finally:
                    PV_LOCK.release()
            if path == "/api/reveal":
                p = str(body.get("path") or "")
                if p and os.path.exists(p):
                    d = p if os.path.isdir(p) else os.path.dirname(p)
                    if os.name == "nt":
                        os.startfile(d)  # noqa
                    return self._json({"path": d})
                return self._json({"error": "That folder no longer exists."})
            if path == "/api/handbrake":
                if body.get("path") is not None:
                    HB_CUSTOM[0] = str(body["path"]).strip().strip('"')
                return self._json({"path": find_handbrake()})
            if path == "/api/cancel":
                JOB["cancel"].set()
                return self._json({"ok": True})
            if path == "/api/allowdelete":
                JOB["allow_delete"] = bool(body.get("on"))
                return self._json({"ok": True})
            if path == "/api/delete":
                if not JOB["allow_delete"]:
                    return self._json({"error": "Deleting originals is switched off (tick the checkbox first)."})
                if JOB["running"]:
                    return self._json({"error": "wait for compression to finish"})
                res = delete_originals(body.get("ids", []), bool(body.get("permanent")))
                for rid in {ITEMS[x["id"]].get("run") for x in res if x["ok"] and x["id"] in ITEMS}:
                    if rid in RUNS:
                        write_report(RUNS[rid])  # keep the report's "original deleted" column up to date
                return self._json({"results": res})
            if path == "/api/lastrun":
                return self._json({"run": db_last_unfinished()})
            if path == "/api/dismissrun":
                db_dismiss(int(body.get("id", 0)))
                return self._json({"ok": True})
            if path == "/api/rscan":
                if RS["state"] == "scanning":
                    return self._json({"error": "a scan is already running"})
                folders = [str(x).strip().strip('"') for x in body.get("folders", []) if str(x).strip()]
                if not folders:
                    return self._json({"error": "Add a folder first."})
                rec = bool(body.get("recursive", True))
                RS.update(state="scanning", phase="Listing files...", found=0, done=0, total=0, rows=[], folders=folders,
                          outdir=str(body.get("outdir") or "").strip().strip('"'), cancel=threading.Event())
                RS["est"].update(state="idle", result=None, error="")
                LOG.info("report scan started: %s (subfolders=%s)", folders, rec)
                threading.Thread(target=rs_run, args=(folders, rec, RS["outdir"]), daemon=True).start()
                return self._json({"ok": True})
            if path == "/api/rstatus":
                return self._json(rs_status())
            if path == "/api/rdata":
                return self._json({"rows": RS["rows"], "folders": RS["folders"], "outdir": RS["outdir"]})
            if path == "/api/rcancel":
                RS["cancel"].set()
                return self._json({"ok": True})
            if path == "/api/restimate":
                if RS["state"] != "done":
                    return self._json({"error": "Scan first."})
                if RS["est"]["state"] == "running":
                    return self._json({"error": "an estimate is already running"})
                RS["est"].update(state="running", done=0, total=0, msg="starting...", error="", result=None, cancel=threading.Event())
                params = {"sample": body.get("sample", 40), "images": bool(body.get("images", True)),
                          "videos": bool(body.get("videos", True)), "vtest": bool(body.get("vtest")),
                          "vpresets": [str(k) for k in body.get("vpresets", [])]}
                LOG.info("estimate started: %s", params)
                threading.Thread(target=est_run, args=(params,), daemon=True).start()
                return self._json({"ok": True})
            if path == "/api/ecancel":
                RS["est"]["cancel"].set()
                return self._json({"ok": True})
            if path == "/api/debug":
                return self._json(debug_info())
            if path == "/api/selftest":
                return self._json({"checks": selftest()})
            if path == "/api/clientlog":
                LOG.error("browser error: %s | %s", str(body.get("msg"))[:500], str(body.get("stack"))[:1500])
                return self._json({"ok": True})
            if path == "/api/openlogs":
                os.makedirs(LOG_DIR, exist_ok=True)
                if os.name == "nt":
                    os.startfile(LOG_DIR)  # noqa
                return self._json({"path": LOG_DIR})
            if path == "/api/quit":
                self._json({"ok": True})
                threading.Timer(0.3, lambda: os._exit(0)).start()
                return
        except Exception as e:  # noqa
            LOG.exception("API %s failed", path)
            return self._json({"error": "%s (details in logs/squeezer.log)" % str(e)[:200]}, 500)
        self._json({"error": "unknown endpoint"}, 404)


def watchdog():
    while True:
        time.sleep(15)
        if not JOB["running"] and time.time() - LAST_SEEN[0] > 300:
            os._exit(0)


def main():
    H.token = "dev" if DEV else secrets.token_urlsafe(16)
    srv = ThreadingHTTPServer(("127.0.0.1", 8765 if DEV else 0), H)
    H.port = srv.server_address[1]
    url = "http://127.0.0.1:%d/" % H.port
    LOG.info("=== Convenient Compressor %s starting: Python %s, %s, port %d", VERSION, sys.version.split()[0], platform.platform(), H.port)
    db()
    LOG.info("state database: %s (%s)", DB_PATH, "saved on disk" if _DB["persistent"] else "MEMORY ONLY: " + _DB["error"])
    print("Convenient Compressor", VERSION, "- running at", url)
    print("Log file:", LOG_PATH)
    print("Your browser should open by itself. Close this window (or press Ctrl+C) to quit.")
    if DEV:
        print("DEV mode: the interface runs from 'npm run dev' in the frontend folder (it talks to this server on port 8765).")
    else:
        threading.Thread(target=watchdog, daemon=True).start()
        if WINDOW[0]:  # own window instead of the browser (needs: pip install pywebview). Dropped files then keep their paths.
            try:
                import webview  # noqa
            except Exception as e:  # noqa
                print("--window needs pywebview (pip install pywebview). Using the browser instead.", e)
                webview = None
            if webview:
                threading.Thread(target=srv.serve_forever, daemon=True).start()
                try:
                    webview.create_window("Convenient Compressor", url, width=1180, height=860, min_size=(900, 640))
                    webview.start()
                    return
                except Exception as e:  # noqa
                    LOG.warning("window failed: %s", e)
                    open_ui(url)
                    threading.Event().wait()
                    return
        threading.Timer(0.6, lambda: open_ui(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


from classic_ui import PAGE  # noqa: E402  (moved out to keep this file smaller)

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
