"""Scanning folders, image compression (WebP/JPEG) and the HandBrake fallback for videos."""
import math
import os
import re
import secrets
import shutil
import stat
import subprocess
import threading
import time
from collections import namedtuple
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from . import skiptest
from .core import APP_DIR, Cancelled, DATA_DIR, ENC_METHOD, EXTS, GPU_Q, HB_CUSTOM, Image, ImageChops, ImageStat, JOB, LOCK, LOG, OLD_SUFFIX_RE, OPT, OUT_SUFFIX_RE, PRESETS, RESERVED, SKIP_DIRS, VIDEO_EXTS
from .turbo import TurboCancelled, TurboOff, list_folder
from .ffmpeg import encode_ff, find_ffmpeg
from .probe import probe_video
from .insights import video_info, video_saving
from .state import db_outputs, already_done, db_put


def _scan_workers():
    try:
        return max(1, min(32, int(os.environ.get("CC_SCAN_THREADS", "8"))))
    except ValueError:
        return 8


def _list_dir(d, kinds_exts):
    """Reads one folder. Returns (folder, subfolders, [(kind, path, stat), ...])."""
    subs, found = [], []
    try:
        it = os.scandir(d)
    except OSError:
        return d, subs, found
    with it:
        for e in it:
            name = e.name
            if name.startswith("."):
                continue
            try:
                if e.is_dir(follow_symlinks=False):
                    if name.lower() not in SKIP_DIRS:
                        subs.append(e.path)
                    continue
                ext = os.path.splitext(name)[1].lower()
                kind = next((k for k, xs in kinds_exts if ext in xs), None)
                if not kind:
                    continue
                st = e.stat()
            except OSError:
                continue
            if stat.S_ISREG(st.st_mode):
                found.append((kind, e.path, st))
    return d, subs, found


_Stat = namedtuple("_Stat", "st_size st_mtime")


def _turbo_roots(roots, exts, add, kind_of, prog, cancel):
    """Turbo-scans what it can. Returns the folders that still need the normal walk."""
    left = []
    batch = secrets.token_hex(8)  # folders on the same drive in this scan share one read of the file table
    for r in roots:
        try:
            found = list_folder(r, exts, SKIP_DIRS, prog, cancel, batch, keep=os.path.join(DATA_DIR, "turbo"))
        except TurboCancelled:
            raise Cancelled()
        except TurboOff as e:
            LOG.info("turbo scan not used for %s: %s", r, e)
            if prog is not None:
                prog["note"] = str(e)
            left.append(r)
            continue
        except Exception as e:  # noqa - a damaged table must never stop a scan
            LOG.exception("turbo scan failed for %s", r)
            if prog is not None:
                prog["note"] = "Turbo scan failed: %s" % str(e)[:120]
            left.append(r)
            continue
        for path, size, mtime in found:
            kind = kind_of(os.path.basename(path))
            if kind:
                add(kind, path, _Stat(size, mtime))
    return left


def scan_all(folders, recursive, kinds=("image", "video"), files=(), prog=None, cancel=None, turbo=False):
    """One pass over the folders. Returns {kind: [(path, size, mtime), ...]} sorted by path.

    Uses os.scandir: on Windows the size and date come with the folder listing,
    so there is no extra disk access per file.
    prog is an optional dict updated as files are found (images, videos, bytes, folder);
    cancel is an optional Event - when set, the scan raises Cancelled.
    turbo reads the NTFS file table instead (see turbo.py); folders where that is not
    possible are walked normally, with the reason left in prog["note"].
    """
    wanted = {"image": EXTS, "video": VIDEO_EXTS}
    out = {k: [] for k in kinds}
    seen = set()

    def add(kind, path, st):
        name = os.path.basename(path)
        stem, ext = os.path.splitext(name)
        low = stem.lower()
        photo_copy = ext.lower() in (".jpg", ".jpeg")  # the only kind of photo name we add a mark to
        if (kind == "video" or photo_copy) and (OUT_SUFFIX_RE.search(low) or old_copy(kind, path, stem, st)):
            return  # our own output
        key = os.path.normcase(os.path.abspath(path))
        if key in seen:
            return
        seen.add(key)
        out[kind].append((os.path.abspath(path), st.st_size, int(st.st_mtime)))
        if prog is not None:
            prog["images" if kind == "image" else "videos"] += 1
            prog["bytes"] += st.st_size

    made = db_outputs()

    def old_copy(kind, path, stem, st):
        """Named the old way: ours only if the history says so, or its original is right next to it.
        A copy we made is smaller than its original and has the same "date modified"."""
        m = OLD_SUFFIX_RE.search(stem.lower())
        if not m or (m.group(1) == "small") != (kind == "image"):
            return False
        if os.path.normcase(os.path.abspath(path)) in made:
            return True
        first = os.path.join(os.path.dirname(path), stem[:m.start()])
        for x in (x for e in wanted[kind] for x in (e, e.upper())):
            try:
                o = os.stat(first + x)
            except OSError:
                continue
            if o.st_size > st.st_size and abs(o.st_mtime - st.st_mtime) <= 2:
                return True
        return False

    def kind_of(name):
        if name.startswith("."):
            return None
        ext = os.path.splitext(name)[1].lower()
        for k in kinds:
            if ext in wanted[k]:
                return k
        return None

    for fpath in files:
        k = kind_of(os.path.basename(fpath))
        if k:
            try:
                st = os.stat(fpath)
            except OSError:
                continue
            if stat.S_ISREG(st.st_mode):
                add(k, fpath, st)

    roots = [os.path.abspath(f) for f in folders]
    roots = [f for f in roots if os.path.isdir(f)]
    if turbo and recursive:
        roots = _turbo_roots(roots, {e for k in kinds for e in wanted[k]}, add, kind_of, prog, cancel)
    if roots:
        kinds_exts = [(k, wanted[k]) for k in kinds]
        # Several folders are read at the same time: the disk calls release Python's lock, so
        # this is much faster than one folder after another. Results are gathered in this thread.
        with ThreadPoolExecutor(max_workers=_scan_workers()) as ex:
            pending = {ex.submit(_list_dir, r, kinds_exts) for r in roots}
            try:
                while pending:
                    done, pending = wait(pending, return_when=FIRST_COMPLETED)
                    for fut in done:
                        d, subs, found = fut.result()
                        if prog is not None:
                            prog["folder"] = d
                        for kind, path, st in found:
                            add(kind, path, st)
                        if recursive:
                            for sd in subs:
                                pending.add(ex.submit(_list_dir, sd, kinds_exts))
                    if cancel is not None and cancel.is_set():
                        raise Cancelled()
            except BaseException:
                for fut in pending:
                    fut.cancel()
                raise
    for k in out:
        out[k].sort(key=lambda x: x[0].lower())
    return out


def scan(folders, recursive, kind, files=()):
    """Old single-kind form: a list of (path, size)."""
    return [(p, sz) for p, sz, _ in scan_all(folders, recursive, (kind,), files)[kind]]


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


MAX_SIDES = (0, 1920, 2560, 4096)  # 0 = keep the original photo size


def limit_size(im, maxside):
    """Shrink so the longest side is at most maxside pixels. Never enlarges."""
    if not maxside or max(im.size) <= maxside:
        return im
    k = maxside / float(max(im.size))
    return im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)


def image_label(preset):
    return preset + ("-jpg" if OPT.get("imgfmt") == "jpeg" else "") + ("-%d" % OPT["maxside"] if OPT.get("maxside") else "")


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
        sfx, oext = ("_ccsmall", ".jpg") if jpeg else ("", ".webp")
        prev = already_done(item, sfx, oext, image_label(preset), out_folder(path) if JOB["outdir"] else "")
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
            full = im.size
            im = limit_size(im, OPT["maxside"])
            if im.size != full:
                item["dims"] = im.size  # the safety check before removing an original expects this size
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
            db_put(item, item.get("q") if item["status"] == "done" else image_label(preset))
        copy_rest(item)
        with LOCK:
            if reserved and not item.get("new_path"):
                RESERVED.discard(reserved)
            JOB["results"].append(dict(item))
        log_result(item)


def log_result(item):
    """One line per finished file. Failures are already logged in full where they happen."""
    status = item.get("status")
    if status == "error":
        return
    if status in ("ok", "warn"):
        LOG.info("done %s: %d -> %d bytes%s", item["name"], item["size"], item.get("new_size") or 0,
                 " (%s)" % item["msg"] if item.get("msg") else "")
    else:
        LOG.info("%s %s: %s", status, item["name"], item.get("msg") or "")


def _inside(path, folder):
    path, folder = os.path.normcase(os.path.abspath(path)), os.path.normcase(os.path.abspath(folder))
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def out_folder(path):
    """Where the copy of this file goes: next to it, or the same subfolder inside the chosen output folder."""
    out, d = JOB["outdir"], os.path.dirname(os.path.abspath(path))
    if not out:
        return d
    roots = [os.path.abspath(r) for r in OPT.get("roots") or []]
    mine = max((r for r in roots if _inside(d, r)), key=len, default="")
    if not mine:
        return out
    rel = os.path.relpath(d, mine)
    if len(roots) > 1:  # keep several chosen folders apart
        rel = os.path.join(os.path.basename(mine.rstrip("\\/")) or "drive", rel)
    return os.path.normpath(os.path.join(out, rel))


def copy_rest(item):
    """A file that got no new copy in the output folder is copied there as it is, so the folder is complete.
    The original is only read."""
    out, status = JOB["outdir"], item.get("status")
    if not out or not OPT.get("copy_rest") or status not in ("skipped", "kept", "error", "done"):
        return
    src = item["path"]
    if status == "done":  # compressed earlier: bring that copy over if it lives somewhere else
        src = item.get("new_path") or src
        if _inside(src, out):
            return
    tmp = None
    try:
        folder = out_folder(item["path"])
        os.makedirs(folder, exist_ok=True)
        stem, ext = os.path.splitext(os.path.basename(src))
        size = os.path.getsize(src)
        with LOCK:
            n = 1
            while True:
                target = os.path.join(folder, stem + ext if n == 1 else "%s_%d%s" % (stem, n, ext))
                if os.path.isfile(target) and os.path.getsize(target) == size and target not in RESERVED:
                    item["copied"] = True  # an earlier run already put it there
                    return
                if target not in RESERVED and not os.path.exists(target):
                    break
                n += 1
            RESERVED.add(target)
        tmp = target + ".part"
        shutil.copy2(src, tmp)
        os.replace(tmp, target)
        tmp = None
        item["copied"] = True
    except Exception as e:  # noqa
        item["msg"] = ("%s; could not copy it: %s" % (item.get("msg") or status, e))[:200]
        LOG.warning("copy failed: %s: %s", src, e, exc_info=True)
    finally:
        if tmp and os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def alloc_target(path, suffix, ext):
    """Pick the output path: the first free name (name, name_2, name_3 ...). Nothing is ever overwritten.
    Returns (target, reserved_name_or_None, skip_message_or_None)."""
    d, base = os.path.split(path)
    stem = os.path.splitext(base)[0] + suffix
    outdir = out_folder(path)
    if JOB["outdir"]:
        os.makedirs(outdir, exist_ok=True)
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
        prev = already_done(item, psuffix, ".mp4", plabel, out_folder(path) if JOB["outdir"] else "", strict=True)
        if prev:
            item.update(prev)
            with LOCK:
                JOB["already"] += 1
            return
        info = probe_video(path)
        if OPT["skip_efficient"] and video_saving(video_info(path), item["size"], OPT["height"], OPT["fps"])[1] == "efficient":
            item.update(status="skipped", msg="already small for its length - left alone")
            return
        if OPT["protect"] or OPT["skip_hevc"] or OPT["min_vmbps"]:
            why = video_skip_reason(info, item["size"])
            if why:
                item.update(status="skipped", msg=why)
                return
        if OPT["skip_test"] and ff:
            JOB["cur"] = item["id"]
            item.update(pct=0.0, started=time.time(), testing=True)
            LOG.info("trying short pieces of %s first", path)
            mode = "gpu" if JOB["gpu"] and not JOB["gpu_broken"] else ("slow" if OPT.get("vmode") == "slow" else "cpu")
            ratio = skiptest.guess_ratio(ff, path, item["size"], JOB.get("vspec") or JOB["vkey"], mode, info, None, cancel)
            item.pop("testing", None)
            if ratio is not None:
                LOG.info("guess for %s: about %d%% of the original size", path, round(ratio * 100))
                if ratio >= skiptest.SKIP_AT:
                    item.update(status="skipped", test_skip=True, msg="short test pieces barely shrank, so it was left alone")
                    return
        target, reserved, skip = alloc_target(path, psuffix, ".mp4")
        if skip:
            item.update(status="skipped", msg=skip)
            return
        st = os.stat(path)
        item["mtime_ns"] = st.st_mtime_ns
        tmp = target[:-4] + ".part.mp4"
        item["pct"] = 0.0
        item["started"] = time.time()
        JOB["cur"] = item["id"]
        gpu = JOB["gpu"] and not JOB["gpu_broken"]
        LOG.info("compressing %s with the %s", path, "graphics card" if gpu else "processor")

        def attempt(use_gpu):
            if ff:
                mode = "gpu" if use_gpu else ("slow" if OPT.get("vmode") == "slow" else "cpu")
                return encode_ff(ff, item, path, tmp, JOB.get("vspec") or JOB["vkey"], mode, info, cancel)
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
            note = "graphics card failed, so the processor was used"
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
        copy_rest(item)
        with LOCK:
            if reserved and not item.get("new_path"):
                RESERVED.discard(reserved)
            JOB["results"].append(dict(item))
        log_result(item)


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
