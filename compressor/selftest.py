"""The --selftest check of the whole program."""
import io
import os
import shutil
import tempfile
from .bench import bench_image_once
from .core import BASE_DIR, HEIC_OK, Image, LOG, PRESETS
from .ffmpeg import ff_encoders, ff_version, find_ffmpeg
from .images import find_handbrake, hb_version, img_protect, psnr
from .state import DB_LOCK, DB_PATH, LOG_PATH, _DB, db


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
