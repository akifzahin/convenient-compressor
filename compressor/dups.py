"""Exact duplicate finder."""
import hashlib
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from .core import Cancelled, LOCK, LOG
from .delete import recycle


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
                hv = _hash_file(pth, sz)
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
                hv = _hash_full(a[1])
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
    finally:
        d["t1"] = time.time()


def dup_delete(remove, permanent=False):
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
                if permanent:
                    os.remove(f["p"])
                    where = ""
                else:
                    where = recycle(f["p"])
                f["gone"] = True
                out.append({"group": gid, "idx": i, "ok": True, "msg": "deleted permanently" if permanent else "moved to " + where, "size": g["size"]})
            except Exception as e:  # noqa
                out.append({"group": gid, "idx": i, "ok": False, "msg": str(e)[:160]})
    LOG.info("duplicates %s: %d ok, %d failed", "deleted" if permanent else "recycled", sum(1 for x in out if x["ok"]), sum(1 for x in out if not x["ok"]))
    return out


def dup_open(gid, idx):
    """Open one file of a duplicate set in the default app. Only files from the last scan can be opened."""
    try:
        f = DUP["groups"][int(gid)]["files"][int(idx)]
    except Exception:  # noqa
        return "unknown file"
    if f.get("gone") or not os.path.exists(f["p"]):
        return "that file is no longer there"
    try:
        if os.name == "nt":
            os.startfile(f["p"])  # noqa
        elif sys.platform == "darwin":
            subprocess.Popen(["open", f["p"]])
        else:
            subprocess.Popen(["xdg-open", f["p"]])
    except Exception as e:  # noqa
        return str(e)[:160]
    return ""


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
