"""The FFmpeg video engine: finding/installing FFmpeg and encoding videos."""
import hashlib
import os
import re
import shutil
import subprocess
import threading
import time
from .core import APP_DIR, APP_TITLE, DATA_DIR, Cancelled, GPU_Q, LOG, OPT


# BtbN's "gpl" builds: they include the AV1 encoder (SVT-AV1) and come as a zip, which Python can open.
FF_BASE = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/"
FF_ANY_OS = [False]  # tests only: allow the Windows download logic to run elsewhere
NOWIN = 0x08000000 if os.name == "nt" else 0
_FF = {"enc": {}, "ver": {}, "gpu": {}, "old_driver": {}}
FFINST = {"state": "idle", "msg": "", "pct": 0, "error": ""}
# per preset: biggest height kept (smaller videos are not enlarged), frame-rate cap (0 = none), CPU quality (lower = better)
FF_PRESETS = {
    "gameplay": {"h": 480, "fps": 30, "crf": 28},
    "balanced": {"h": 1080, "fps": 30, "crf": 26},
    "high": {"h": 1080, "fps": 30, "crf": 22},
    "keep4k": {"h": 2160, "fps": 60, "crf": 26},
}
HEIGHTS = (0, 480, 720, 1080, 1440, 2160)  # 0 = keep the original resolution
AUDIO = ("keep", "small", "remove")
CODECS = ("hevc", "h264", "av1")


def video_spec(raw):
    """Checked video settings from a request, or None when the request only names a preset."""
    if not isinstance(raw, dict):
        return None
    try:
        h, fps, crf = int(raw.get("h", 1080)), int(raw.get("fps", 0)), int(raw.get("crf", 26))
    except (TypeError, ValueError):
        return None
    return {"h": h if h in HEIGHTS else 1080, "fps": fps if fps in (0, 30, 60) else 0, "crf": max(18, min(32, crf)),
            "audio": raw.get("audio") if raw.get("audio") in AUDIO else "keep"}


def spec_suffix(spec):
    return ("_cc%dp" % spec["h"] if spec["h"] else "_ccfull") + ("_hq" if spec["crf"] <= 23 else "")


def spec_label(spec):
    return "%s q%d%s%s" % ("%dp" % spec["h"] if spec["h"] else "original size", spec["crf"],
                          " %dfps" % spec["fps"] if spec["fps"] else "",
                          {"keep": "", "small": " small audio", "remove": " no audio"}[spec["audio"]])


def ff_duration(ff, path):
    """Length in seconds as FFmpeg reports it, for files whose header we can't read. 0 when unknown."""
    try:
        text = ff_run(ff, ["-i", path]).stderr.decode("utf-8", "replace")
    except Exception:  # noqa
        return 0
    m = re.search(r"Duration: (\d+):(\d\d):(\d\d(?:\.\d+)?)", text)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0


def error_tail(errs):
    """The last lines FFmpeg printed, short enough to show on screen."""
    return " | ".join(line.strip() for line in errs if line.strip())[-300:]


_AUDIO_TROUBLE = re.compile(r"(?i)(container|write header|tag|aac|opus|pcm|ac-?3|dts|flac|vorbis|mp3|audio)")

FF_CUSTOM = [None]  # None = not loaded yet; '' = none chosen
FF_PATH_FILE = os.path.join(DATA_DIR, "ffmpeg_path.txt")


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
    cands = [ff_custom(), os.path.join(DATA_DIR, "ffmpeg", exe), os.path.join(APP_DIR, exe), os.path.join(APP_DIR, "ffmpeg", exe), os.path.join(APP_DIR, "ffmpeg", "bin", exe)]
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
        if c and os.path.isfile(c) and (c == ff_custom() or ff_usable(c)):
            return c
    return ""


def ff_usable(ff):
    """Some programs ship a cut-down FFmpeg (Anaconda, for one) that can't make H.264 or H.265: don't use those."""
    return {"libx264", "libx265"} <= ff_encoders(ff)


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
        ok, old = False, False
        if "hevc_nvenc" in ff_encoders(ff):
            try:
                r = ff_run(ff, ["-f", "lavfi", "-i", "color=c=black:s=640x360:d=0.2:r=10", "-c:v", "hevc_nvenc", "-f", "null", "-"], timeout=40)
                ok = r.returncode == 0
                old = not ok and b"required nvenc API version" in r.stderr
            except Exception:  # noqa
                ok = False
        _FF["gpu"][ff] = ok
        _FF["old_driver"][ff] = old
    return _FF["gpu"][ff]


def ff_too_new(ff):
    """True when the card is fine but this FFmpeg wants a newer graphics driver than the PC has."""
    ff_gpu_ok(ff)
    return _FF["old_driver"].get(ff, False)


def card_can_resize(mode, info):
    """True when the whole job (read, resize, write) can stay on the graphics card. Only for upright videos
    whose header we could read; the card's resize filter can't turn a picture."""
    return mode == "gpu" and info.get("rot") is False and info.get("c") in ("H.264", "H.265", "VP9", "AV1")


def ff_cmd(ff, src, out, vkey, mode, info, secs=None, audio_copy=True, codec=None, ss=None, on_card=False):
    """The ffmpeg command line. vkey: a preset name or a video_spec() dict.
    mode: 'gpu' (NVIDIA), 'cpu' (medium) or 'slow'."""
    if isinstance(vkey, dict):
        p, gpu_q = vkey, vkey["crf"] + 2
    else:
        p, gpu_q = FF_PRESETS.get(vkey) or FF_PRESETS["balanced"], GPU_Q.get(vkey, 28)
    audio = p.get("audio", "keep")
    enc = ff_encoders(ff)
    cmd = [ff, "-hide_banner", "-nostdin", "-y", "-loglevel", "error"]
    if on_card:
        cmd += ["-hwaccel", "cuda", "-hwaccel_output_format", "cuda"]  # frames never leave the card
    elif mode == "gpu":
        cmd += ["-hwaccel", "auto"]  # decode on the graphics card too; falls back to the CPU by itself
    if ss:
        cmd += ["-ss", str(ss)]
    cmd += ["-i", src]
    if secs:
        cmd += ["-t", str(int(secs))]
    cmd += ["-map", "0:v:0"] + ([] if audio == "remove" else ["-map", "0:a?"]) + ["-sn", "-dn", "-map_metadata", "0"]
    vf = []
    # never upscales; both sides must be even numbers for the encoders
    # "1080p" is the short side: the height of a wide video, the width of an upright one
    side = p["h"]
    wide_w, tall = "'trunc(min(%d,iw)/2)*2'" % (side or 0), "'trunc(min(%d,ih)/2)*2'" % (side or 0)
    vf.append("scale='if(gt(iw,ih),-2,trunc(min(%d,iw)/2)*2)':'if(gt(iw,ih),trunc(min(%d,ih)/2)*2,-2)'" % (side, side)
              if side else "scale='trunc(iw/2)*2':'trunc(ih/2)*2'")
    if on_card:  # only for videos that aren't turned, so the header's width and height can be trusted
        upright = (info.get("h") or 0) > (info.get("w") or 0)
        size = ((wide_w + ":-2") if upright else ("-2:" + tall)) if side else "'trunc(iw/2)*2':'trunc(ih/2)*2'"
        vf = ["scale_cuda=%s:format=yuv420p" % size]
    fps = info.get("f") or 0
    if p["fps"] and (not fps or fps > p["fps"] + 0.5):
        vf.append("fps=%d" % p["fps"])
    cmd += ["-vf", ",".join(vf)]
    codec = codec or OPT.get("vcodec", "hevc")
    speed = "slow" if mode == "slow" else "medium"
    nv = ["-preset", "p5", "-tune", "hq", "-rc", "vbr"]
    if codec == "av1" and mode == "gpu" and "av1_nvenc" in enc:
        cmd += ["-c:v", "av1_nvenc"] + nv + ["-cq", str(gpu_q + 6), "-b:v", "0"]
    elif codec == "av1" and "libsvtav1" in enc:
        cmd += ["-c:v", "libsvtav1", "-preset", "5" if mode == "slow" else "8", "-crf", str(p["crf"] + 6)]
    elif codec == "h264" and mode == "gpu" and "h264_nvenc" in enc:  # plays everywhere, files are bigger
        cmd += ["-c:v", "h264_nvenc"] + nv + ["-cq", str(max(18, gpu_q - 2)), "-b:v", "0"]
    elif codec == "h264" and "libx264" in enc:
        cmd += ["-c:v", "libx264", "-preset", speed, "-crf", str(max(18, p["crf"] - 3))]
    elif mode == "gpu" and "hevc_nvenc" in enc:
        cmd += ["-c:v", "hevc_nvenc"] + nv + ["-cq", str(gpu_q), "-b:v", "0", "-tag:v", "hvc1"]
    elif "libx265" in enc:
        cmd += ["-c:v", "libx265", "-preset", speed, "-crf", str(p["crf"]), "-x265-params", "log-level=error", "-tag:v", "hvc1"]
    else:  # a build without x265: H.264 instead (bigger files)
        cmd += ["-c:v", "libx264", "-preset", speed, "-crf", str(max(18, p["crf"] - 5))]
    if not on_card:  # on the card the format is set by scale_cuda
        cmd += ["-pix_fmt", "yuv420p"]
    if audio != "remove":
        if audio == "small":
            cmd += ["-c:a", "aac", "-b:a", "96k"]
        else:
            cmd += ["-c:a", "copy"] if audio_copy else ["-c:a", "aac", "-b:a", "160k"]
    # Screen recordings can sit still for minutes. FFmpeg may pick such a fine clock for the copy that one long
    # frame no longer fits in the MP4, and it fails with "not yet implemented". 1/90000 of a second is standard.
    cmd += ["-video_track_timescale", "90000"]
    cmd += ["-movflags", "+faststart", "-progress", "pipe:1", "-nostats", out]
    return cmd


STALL = 300  # seconds without a single new frame before a file is given up on


class Stalled(Exception):
    pass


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
    moved, stalled = [time.time()], []

    def watch():  # its own thread: reading the output blocks for as long as FFmpeg says nothing
        while proc.poll() is None:
            if cancel.is_set():  # Stop must work even when FFmpeg is silent
                proc.kill()
                return
            if time.time() - moved[0] > STALL:
                stalled.append(True)
                proc.kill()
                return
            time.sleep(min(0.5, STALL / 4))

    threading.Thread(target=watch, daemon=True).start()
    seen = {}
    try:
        for raw in iter(proc.stdout.readline, b""):
            if cancel.is_set():
                proc.terminate()
                raise Cancelled()
            line = raw.decode("utf-8", "replace").strip()
            name, _, value = line.partition("=")
            if name in ("frame", "out_time_us", "total_size") and seen.get(name) != value:
                seen[name], moved[0] = value, time.time()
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
    if cancel.is_set():
        raise Cancelled()
    if stalled:
        raise Stalled("no progress for %d minutes, so it was skipped" % max(1, STALL // 60))
    return rc, errs


_CARD_RESIZE_FAILS = {}  # FFmpeg copy -> files in a row that only worked without resizing on the card
_CARD_RESIZE_LIMIT = 3  # one odd file says nothing; this many in a row means this FFmpeg can't do it


def encode_ff(ff, item, src, out, vkey, mode, info, cancel, secs=None, codec=None, ss=None):
    """Encode one video. Returns (exit code, error lines, note). Retries once with AAC audio when the
    original audio cannot be copied into an MP4."""
    dur = info.get("d") or 0
    if secs and dur:
        dur = min(dur, secs)
    on_card = card_can_resize(mode, info) and _CARD_RESIZE_FAILS.get(ff, 0) < _CARD_RESIZE_LIMIT
    rc, errs = _run_ff(ff_cmd(ff, src, out, vkey, mode, info, secs, True, codec, ss, on_card), item, cancel, dur)
    note = ""
    if rc != 0 and on_card and not _AUDIO_TROUBLE.search(" ".join(errs[-6:])):  # do it the ordinary way instead
        LOG.info("resizing on the graphics card failed for %s: %s", src, errs[-12:])
        on_card = False
        try:
            os.remove(out)
        except OSError:
            pass
        item["pct"] = 0.0
        rc, errs = _run_ff(ff_cmd(ff, src, out, vkey, mode, info, secs, True, codec, ss), item, cancel, dur)
        if rc == 0:
            _CARD_RESIZE_FAILS[ff] = _CARD_RESIZE_FAILS.get(ff, 0) + 1
    elif rc == 0 and on_card:
        _CARD_RESIZE_FAILS.pop(ff, None)
    if rc != 0 and _AUDIO_TROUBLE.search(" ".join(errs[-6:])):
        try:
            os.remove(out)
        except OSError:
            pass
        item["pct"] = 0.0
        rc, errs = _run_ff(ff_cmd(ff, src, out, vkey, mode, info, secs, False, codec, ss, on_card), item, cancel, dur)
        if rc == 0:
            note = "audio re-encoded to AAC"
    return rc, errs, note


CARD_OS = [False]  # tests turn this on to try the older-driver path off Windows


def ff_fixable():
    """Would downloading help an FFmpeg that can't use the graphics card? Only once, and never over the person's own choice."""
    return (os.name == "nt" or CARD_OS[0]) and not ff_custom() and not os.path.isfile(os.path.join(DATA_DIR, "ffmpeg", "card_checked"))


def pick_builds(listing):
    """From BtbN's checksum list: [(file name, sha256)] of the release builds, newest first; else the daily master build."""
    releases, master = [], []
    for line in listing.splitlines():
        parts = line.split()
        if len(parts) != 2 or not re.fullmatch(r"[0-9a-fA-F]{64}", parts[0]):
            continue
        sha, name = parts[0].lower(), parts[1].lstrip("*")
        m = re.fullmatch(r"ffmpeg-n(\d+)\.(\d+)-latest-win64-gpl-\d+\.\d+\.zip", name)
        if m:
            releases.append(((int(m.group(1)), int(m.group(2))), name, sha))
        elif name == "ffmpeg-master-latest-win64-gpl.zip":
            master = [(name, sha)]
    out = [(name, sha) for _, name, sha in sorted(releases, reverse=True)] or master
    if not out:
        raise RuntimeError("could not find the right download in the list")
    return out


def pick_build(listing):
    return pick_builds(listing)[0]


def _fetch(name, want, folder, log, prog):
    """Downloads one build, checks its SHA-256 and unpacks ffmpeg.exe (and ffprobe.exe) into folder."""
    import urllib.request
    import zipfile

    tmpzip = os.path.join(folder, "download.zip")
    h = hashlib.sha256()
    with urllib.request.urlopen(urllib.request.Request(FF_BASE + name, headers={"User-Agent": APP_TITLE}), timeout=60) as r, open(tmpzip, "wb") as f:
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
    with zipfile.ZipFile(tmpzip) as z:
        for exe in ("ffmpeg.exe", "ffprobe.exe"):
            names = [n for n in z.namelist() if n.lower().endswith("/bin/" + exe)]
            if not names:
                if exe == "ffmpeg.exe":
                    raise RuntimeError("ffmpeg.exe was not inside the download")
                continue
            with z.open(names[0]) as src_, open(os.path.join(folder, exe), "wb") as dst:
                shutil.copyfileobj(src_, dst)
            os.chmod(os.path.join(folder, exe), 0o755)
    os.remove(tmpzip)


def install_ffmpeg(log=print, prog=None):
    """Windows: download BtbN's full FFmpeg build into the app's 'ffmpeg' folder. If the graphics driver is too
    old for the newest one, the next older release is tried instead."""
    import tempfile
    import urllib.request

    if os.name != "nt" and not FF_ANY_OS[0]:
        raise RuntimeError("automatic download is Windows-only - install FFmpeg with your package manager")
    log("Checking the download...")
    with urllib.request.urlopen(urllib.request.Request(FF_BASE + "checksums.sha256", headers={"User-Agent": APP_TITLE}), timeout=30) as r:
        builds = pick_builds(r.read(200000).decode("ascii", "replace"))
    has_card = bool(shutil.which("nvidia-smi"))
    dest = os.path.join(DATA_DIR, "ffmpeg")
    os.makedirs(dest, exist_ok=True)
    work = tempfile.mkdtemp(prefix="ffdl_", dir=dest)
    try:
        chosen = None
        for n, (name, want) in enumerate(builds):
            folder = os.path.join(work, str(n))
            os.makedirs(folder)
            _fetch(name, want, folder, log, prog)
            exe = os.path.join(folder, "ffmpeg.exe")
            chosen = chosen or folder  # the newest is kept if nothing older suits the card either
            if not (has_card and (os.name == "nt" or CARD_OS[0]) and ff_too_new(exe)):
                chosen = folder
                break
            log("Your graphics driver is older than that one needs. Trying an earlier FFmpeg...")
        for exe in ("ffmpeg.exe", "ffprobe.exe"):
            if os.path.isfile(os.path.join(chosen, exe)):
                os.replace(os.path.join(chosen, exe), os.path.join(dest, exe))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if has_card:  # the best copy for this card is now in place, so Start doesn't download again
        with open(os.path.join(dest, "card_checked"), "w") as f:
            f.write("ok")
    ff = os.path.join(dest, "ffmpeg.exe")
    chk = subprocess.run([ff, "-version"], capture_output=True, timeout=60, creationflags=NOWIN)
    if chk.returncode != 0:
        raise RuntimeError("the downloaded ffmpeg.exe does not start")
    for k in ("ver", "enc", "gpu", "old_driver"):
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
