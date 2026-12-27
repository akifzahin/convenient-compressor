"""Exact duplicate finder."""
import hashlib
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from .core import Cancelled, LOCK, LOG
from .state import DB_LOCK, db, db_commit, fkey


DUP = {"state": "idle", "phase": "", "done": 0, "total": 0, "groups": [], "error": "", "wasted": 0, "files": 0,
       "stage": 0, "bytes": 0, "sets": 0, "t0": 0.0, "t1": 0.0, "cancel": threading.Event()}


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


def _cached(path, full, work):
    """A hash remembered from an earlier search, as long as the file has not changed since."""
    con = db()
    if con is None:
        return work()
    st = os.stat(path)
    key = (fkey(path), full, st.st_size, st.st_mtime_ns)
    with DB_LOCK:
        con.execute("CREATE TABLE IF NOT EXISTS hashes(key TEXT, full INTEGER, size INTEGER, mtime_ns INTEGER, h TEXT,"
                    " PRIMARY KEY(key, full))")
        row = con.execute("SELECT h FROM hashes WHERE key=? AND full=? AND size=? AND mtime_ns=?", key).fetchone()
    if row:
        return row[0]
    h = work()
    with DB_LOCK:
        con.execute("INSERT OR REPLACE INTO hashes VALUES (?,?,?,?,?)", key + (h,))
    return h


def dup_run(rows):
    d = DUP
    try:
        d.update(state="running", phase="Grouping by file size...", done=0, total=0, groups=[], error="", wasted=0, files=0,
                 stage=1, bytes=0, sets=0, t0=time.time(), t1=0.0)
        by = {}
        for r in rows:
            if r["s"] > 0:
                by.setdefault(r["s"], []).append(r["p"])
        cand = [(sz, ps) for sz, ps in by.items() if len(ps) > 1]
        d["total"] = sum(len(ps) for _, ps in cand)
        d["phase"] = "Comparing files that have the same size..."
        d["stage"] = 2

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
                hv = _cached(pth, 0, lambda: _hash_file(pth, sz))
            except OSError:
                hv = None
            with LOCK:
                d["done"] += 1
                d["bytes"] += min(sz, 2 << 20)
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
        d["sets"] = len(sub)
        big = [(k, v) for k, v in sub.items() if k[0] > (2 << 20)]
        d["total"] += sum(len(v) for _, v in big)

        def full(a):
            if d["cancel"].is_set():
                return None
            try:
                hv = _cached(a[1], 1, lambda: _hash_full(a[1]))
            except OSError:
                hv = None
            with LOCK:
                d["done"] += 1
                d["bytes"] += a[0]
            return (a[0], hv, a[1])

        final = {}
        for (sz, hv), ps in sub.items():
            if sz <= (2 << 20):
                final[(sz, hv)] = ps
        if big:
            d["phase"] = "Confirming large files..."
            d["stage"] = 3
            # one at a time: reading several big files at once makes a hard disk jump back and forth
            res2 = [full(a) for a in sorted(((k[0], pth) for k, v in big for pth in v), key=lambda a: a[1])]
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
        db_commit()
        d["wasted"] = sum(g["size"] * (len(g["files"]) - 1) for g in groups)
        d["files"] = sum(len(g["files"]) for g in groups)
        d["state"] = "done"
        LOG.info("duplicate scan finished: %d groups, %d files, %d bytes wasted", len(groups), d["files"], d["wasted"])
    except Cancelled:
        d["state"] = "cancelled"
    except Exception as e:  # noqa
        LOG.exception("duplicate scan failed")
        d.update(state="error", error="%s (details in logs/squeezer.log)" % str(e)[:200])
    finally:
        d["t1"] = time.time()


def open_path(path):
    """Open one file in the default app. Gives back an error message, or an empty string."""
    try:
        if os.name == "nt":
            os.startfile(path)  # noqa
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception as e:  # noqa
        return str(e)[:160]
    return ""
