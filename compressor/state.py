"""Logging and the small SQLite database that remembers what was already compressed."""
import json
import logging
import logging.handlers
import os
import threading
import time
from .core import copy_stem, BASE_DIR, EXTS, PRESETS, VIDEO_EXTS, Image, LOG, _thumb, same_picture, RECENT


try:
    import sqlite3
except ImportError:  # very unusual Python build: resume then relies on file names only
    sqlite3 = None

LOG_DIR = os.path.join(BASE_DIR, "logs")
LOG_PATH = os.path.join(LOG_DIR, "squeezer.log")
DB_PATH = os.path.join(BASE_DIR, "squeezer.db")


class _Recent(logging.Handler):
    """Keeps the latest lines in memory so the app can show them."""
    count = 0

    def emit(self, record):
        _Recent.count += 1
        RECENT.append((_Recent.count, record.levelname, self.format(record)))


def last_line():
    return _Recent.count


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
    recent = _Recent()
    recent.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%H:%M:%S"))
    LOG.addHandler(recent)


setup_logging()

SCHEMA = """
CREATE TABLE IF NOT EXISTS files(key TEXT PRIMARY KEY, src TEXT, kind TEXT, size INTEGER, mtime_ns INTEGER,
  out TEXT, new_size INTEGER, status TEXT, preset TEXT, psnr REAL, ts REAL);
CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY AUTOINCREMENT, started REAL, finished REAL, status TEXT,
  total INTEGER, settings TEXT);
CREATE INDEX IF NOT EXISTS files_out ON files(out COLLATE NOCASE);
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
            return con.execute("SELECT size, mtime_ns, out, new_size, status, preset, psnr FROM files WHERE key=?",
                               (fkey(path),)).fetchone()
    except Exception as e:  # noqa
        LOG.warning("db read failed: %s", e)
        return None


def db_tally():
    """Files compressed since the app was first used, and how much smaller the copies are."""
    con = db()
    if con is None:
        return {"files": 0, "saved": 0}
    with DB_LOCK:
        n, saved = con.execute("SELECT COUNT(*), COALESCE(SUM(size - new_size), 0) FROM files"
                               " WHERE status IN ('ok','warn') AND new_size IS NOT NULL AND new_size < size").fetchone()
    return {"files": n, "saved": saved}


def db_put(item, label):
    """Remember the outcome of one file (compressed or deliberately left alone)."""
    status = "ok" if item.get("status") in ("ok", "warn", "done") else "kept" if item.get("status") == "kept" else None
    if status == "ok" and (item.get("status") == "warn" or item.get("warn")):
        status = "warn"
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


def _was_poor(label, score):
    lowest = (PRESETS.get((label or "").split("-")[0]) or {}).get("min_psnr")
    return lowest is not None and score is not None and score < lowest


def _claimed(out, src, label=None):
    """True when the history says this copy was made from another file, or (with a label) with other settings."""
    con = db()
    if con is None or not out:
        return False
    with DB_LOCK:
        rows = con.execute("SELECT key, preset FROM files WHERE out = ? COLLATE NOCASE", (out,)).fetchall()
    return any(key != fkey(src) or (label and preset not in (label, "earlier")) for key, preset in rows)


def _shares_name(src):
    """Is there another picture (or video) with the same name and a different ending? Then a copy's name can't say whose it is."""
    stem, ext = os.path.splitext(src)
    kinds = VIDEO_EXTS if ext.lower() in VIDEO_EXTS else EXTS
    return any(os.path.isfile(stem + other) for other in kinds if other != ext.lower())


def db_known(path, size, mtime_ns, label, strict):
    r = db_get(path)
    if not r:
        return None
    rsize, rmt, out, new_size, status, rlabel, score = r
    if rsize != size or rmt != mtime_ns:
        return None  # the source changed since - treat as new
    if status in ("ok", "warn"):
        if _claimed(out, path):  # two sources on record for one copy: can't tell whose it is
            return None
        if status == "ok" and _was_poor(rlabel, score):  # saved by an older version as plain "ok"
            status = "warn"
        if strict and label is not None and rlabel != label:
            return None
        try:
            if out and new_size and os.path.getsize(out) == new_size:
                return (status, out, new_size, rlabel)
        except OSError:
            pass
        return None
    if status == "kept" and (label is None or rlabel == label):
        return ("kept", None, None, rlabel)
    return None


def image_dims(p):
    with Image.open(p) as im:
        return im.size


def find_output(src, st, outdir, suffix, ext, content=False, label=None):
    """Look for an output of an earlier run, even one made before this version existed: same name (or name_2,
    name_3 ...), smaller, same 'date modified'. Images must also have the same dimensions; with content=True (or when
    the date doesn't match) a tiny-thumbnail comparison makes sure it really is the same picture."""
    found = _find_output(src, st, outdir, suffix, ext, content)
    if not found and suffix.startswith("_cc"):  # made before copies were marked "_cc"
        found = _find_output(src, st, outdir, "_" + suffix[3:], ext, content)
    if found and (_shares_name(src) or _claimed(found[0], src, label)):
        return None  # not surely ours: compress again rather than trust it
    return found


def db_outputs():
    """Every file the history says this app made."""
    con = db()
    if con is None:
        return set()
    try:
        with DB_LOCK:
            rows = con.execute("SELECT out FROM files WHERE out != ''").fetchall()
    except Exception as e:  # noqa
        LOG.warning("db read failed: %s", e)
        return set()
    return {os.path.normcase(os.path.abspath(r[0])) for r in rows}


def _find_output(src, st, outdir, suffix, ext, content=False):
    folder = outdir or os.path.dirname(src)
    stem = copy_stem(folder or ".", os.path.splitext(os.path.basename(src))[0], suffix, ext)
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
            return dict(base, status="done", new_path=hit[1], new_size=hit[2], q=hit[3] or "earlier", warn=hit[0] == "warn",
                        msg="already compressed earlier")
    found = find_output(path, st, outdir, suffix, ext, content=bool(item.get("dupstem")), label=label if strict else None)
    if found:
        return dict(base, status="done", new_path=found[0], new_size=found[1], q="earlier", warn=False, msg="already compressed earlier")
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
