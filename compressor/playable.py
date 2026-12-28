"""A temporary copy of a video that the browser can play, for files it can't play as they are."""
import os
import shutil
import tempfile
import threading

from .core import DATA_DIR, LOG, Cancelled
from .ffmpeg import _run_ff, find_ffmpeg
from .insights import video_info

PLAY_DIR = os.path.join(DATA_DIR, "play")
_LOCK = threading.Lock()
_CUR = [None]  # one copy at a time: {"id", "state", "pct", "path", "error", "cancel"}


def clear():
    """Throws away any temporary copy, and stops one that is still being made."""
    with _LOCK:
        job, _CUR[0] = _CUR[0], None
    if job:
        job["cancel"].set()
    shutil.rmtree(PLAY_DIR, ignore_errors=True)


def start(item):
    ff = find_ffmpeg()
    if not ff:
        return {"state": "failed", "error": "Making a playable copy needs FFmpeg."}
    with _LOCK:
        job = _CUR[0]
        if job and job["id"] == item["id"] and job["state"] != "failed":
            return _public(job)
    clear()
    os.makedirs(PLAY_DIR, exist_ok=True)
    handle, out = tempfile.mkstemp(suffix=".mp4", dir=PLAY_DIR)
    os.close(handle)
    job = {"id": item["id"], "state": "working", "pct": 0.0, "path": out, "error": "", "cancel": threading.Event()}
    with _LOCK:
        _CUR[0] = job
    threading.Thread(target=_make, args=(ff, item["path"], job), daemon=True).start()
    return _public(job)


def _make(ff, src, job):
    fit = "scale='min(1280,iw)':'min(1280,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2"
    cmd = [ff, "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-progress", "pipe:1", "-nostats", "-i", src,
           "-map", "0:v:0", "-map", "0:a:0?", "-vf", fit, "-c:v", "libx264", "-preset", "veryfast", "-crf", "24",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", job["path"]]
    try:
        rc, errs = _run_ff(cmd, job, job["cancel"], video_info(src).get("d") or 0)
        if rc == 0 and os.path.getsize(job["path"]):
            job.update(state="ready", pct=100.0)
            return
        LOG.warning("playable copy failed for %s: %s", src, errs[-5:])
        job.update(state="failed", error="FFmpeg couldn't read this video.")
    except Cancelled:
        job.update(state="failed", error="Stopped.")
    except Exception as e:  # noqa
        LOG.warning("playable copy failed for %s: %s", src, e, exc_info=True)
        job.update(state="failed", error="Couldn't make a playable copy.")
    try:
        os.remove(job["path"])
    except OSError:
        pass


def _public(job):
    return {"state": job["state"], "pct": job["pct"], "error": job["error"]}


def status(item_id):
    job = _CUR[0]
    if not job or job["id"] != item_id:
        return {"state": "failed", "pct": 0, "error": "Stopped."}
    return _public(job)


def ready_path(item_id):
    job = _CUR[0]
    return job["path"] if job and job["id"] == item_id and job["state"] == "ready" else ""
