"""How much each file is likely to shrink, worked out from its size and header (nothing is encoded)."""
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor

from .core import ITEMS, LOCK, LOG
from .probe import probe_video
from .state import DB_LOCK, db, db_commit, db_get, fkey

SAV = {"state": "idle", "done": 0, "total": 0, "items": {}, "key": None}
BITS_PER_PIXEL = 0.07  # what a good H.265 copy needs, per pixel per frame


def target_rate(info, height, fps):
    """Bits per second a good smaller copy of this video would need."""
    w, h, f = info.get("w") or 1920, info.get("h") or 1080, info.get("f") or 30
    if height and min(w, h) > height:  # "1080p" means the short side, upright or not
        k = height / min(w, h)
        w, h = w * k, h * k
    if fps:
        f = min(f, fps)
    return BITS_PER_PIXEL * w * h * min(f, 60)


def video_saving(info, size, height=1080, fps=0):
    """(bytes likely saved, "worth"). Only a rough guess for the report: the size for a video's length
    can't tell whether it will shrink, so no video is left out because of it. The short-piece test decides."""
    seconds = info.get("d") or 0
    if seconds <= 0:
        return int(size * 0.4), "worth"
    rate, want = size * 8 / seconds, target_rate(info, height, fps)
    return int(size * max(0.0, 1 - want / rate)), "worth"


def image_saving(path, size):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".heic", ".heif") or (ext in (".jpg", ".jpeg") and size < 150 * 1024):
        return 0, "efficient"
    return int(size * (0.3 if ext in (".jpg", ".jpeg") else 0.7)), "worth"


def video_info(path):
    """The video's header, remembered between runs so a big drive is only read once."""
    try:
        st = os.stat(path)
    except OSError:
        return {}
    con = db()
    if con is None:
        return probe_video(path)
    with DB_LOCK:
        con.execute("CREATE TABLE IF NOT EXISTS vinfo(key TEXT PRIMARY KEY, size INTEGER, mtime_ns INTEGER, info TEXT)")
        row = con.execute("SELECT info FROM vinfo WHERE key=? AND size=? AND mtime_ns=?",
                          (fkey(path), st.st_size, st.st_mtime_ns)).fetchone()
    if row:
        return json.loads(row[0])
    info = probe_video(path)
    with DB_LOCK:
        con.execute("INSERT OR REPLACE INTO vinfo VALUES (?,?,?,?)", (fkey(path), st.st_size, st.st_mtime_ns, json.dumps(info)))
    return info


def one(item, height=1080, fps=0):
    """[bytes likely saved, "done" | "worth" | "efficient"] for one scanned file."""
    known = db_get(item["path"])
    if known and known[0] == item["size"] and known[4] in ("ok", "warn", "kept"):
        return [0, "done" if known[4] != "kept" else "efficient"]
    if item["kind"] == "image":
        return list(image_saving(item["path"], item["size"]))
    return list(video_saving(video_info(item["path"]), item["size"], height, fps))


def start(height, fps):
    """Works through the scanned files in the background. Asking again for the same files and choices reuses the answer."""
    with LOCK:
        files = [dict(it) for it in ITEMS.values()]
        key = (height, fps, len(files), min((f["id"] for f in files), default=0))
        if SAV["state"] == "running" or (SAV["state"] == "done" and SAV["key"] == key):
            return
        SAV.update(state="running", done=0, total=len(files), items={}, key=key)

    def run():
        out = {}
        try:
            with ThreadPoolExecutor(max_workers=4) as ex:
                for item, result in zip(files, ex.map(lambda f: one(f, height, fps), files)):
                    out[item["id"]] = result
                    SAV["done"] = len(out)
                    if len(out) % 500 == 0:
                        db_commit()  # closing the app part way keeps what was already read
            db_commit()
        except Exception as e:  # noqa
            LOG.warning("could not work out the savings: %s", e, exc_info=True)
        SAV.update(items=out, state="done")

    threading.Thread(target=run, daemon=True).start()


def status():
    running = SAV["state"] != "done"
    return {"state": SAV["state"], "done": SAV["done"], "total": SAV["total"], "items": {} if running else SAV["items"]}
