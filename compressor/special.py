"""Finds photos and videos that compression would damage, so the report can warn about them."""
import threading
from concurrent.futures import ThreadPoolExecutor
from .core import ITEMS, LOCK, LOG
from .probe import probe_video

HEAD = 192 * 1024  # the camera's notes sit at the start of a photo, after EXIF and its thumbnail
_SP = {"key": None, "cancel": threading.Event()}


def special_kind(path, kind):
    """'ultra', 'motion', 'hdr' or ''."""
    try:
        if kind == "video":
            return "hdr" if probe_video(path).get("hdr") else ""
        with open(path, "rb") as f:
            head = f.read(HEAD)
    except OSError:
        return ""
    if b"hdrgm" in head or b"GainMap" in head:
        return "ultra"
    if b"MotionPhoto" in head or b"MicroVideo" in head:
        return "motion"
    return ""


def _scan(state, files, cancel):
    try:
        with ThreadPoolExecutor(max_workers=4) as ex:
            for i in range(0, len(files), 200):
                if cancel.is_set():
                    return
                for k in ex.map(lambda f: special_kind(*f), files[i:i + 200]):
                    if k:
                        state[k] += 1
                    state["done"] += 1
    except Exception as e:  # noqa
        LOG.warning("special file check failed: %s", e, exc_info=True)
    state["running"] = False


def special_check(ids):
    """Start checking these files in the background (once) and return how far it has got."""
    want = tuple(i for i in (ids or []) if isinstance(i, int))
    with LOCK:
        if _SP["key"] != hash(want):
            _SP["cancel"].set()
            files = [(ITEMS[i]["path"], ITEMS[i]["kind"]) for i in want if i in ITEMS]
            state = {"running": True, "done": 0, "total": len(files), "ultra": 0, "motion": 0, "hdr": 0}
            _SP.update(key=hash(want), cancel=threading.Event(), state=state)
            threading.Thread(target=_scan, args=(state, files, _SP["cancel"]), daemon=True).start()
        return dict(_SP["state"])
