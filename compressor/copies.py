"""Find copies: exact duplicates and/or photos that look alike, as one list of sets."""
import os
import threading
import time

from . import dups, similar
from .core import LOG
from .delete import recycle

COPIES = {"state": "idle", "groups": [], "error": "", "t0": 0.0, "t1": 0.0, "stage": 0,
          "cancel": threading.Event()}
SHOWN = 300


def merge(exact, alike):
    """exact = sets of identical files (oldest first); alike = sets of pictures that look the same (best first).
    A look-alike set also takes in the exact copies of its members, so no file is ever in two sets."""
    twins = {g[0]["p"]: g for g in exact}
    used, out = set(), []
    for g in alike:
        files = []
        for f in g:
            twin = twins.get(f["p"])
            if twin:
                used.add(f["p"])
                files.extend(dict(t, w=f["w"], h=f["h"], same=f["p"]) for t in twin)  # "same" = identical files
            else:
                files.append(f)
        out.append({"type": "alike", "files": files})
    out.extend({"type": "exact", "files": g} for g in exact if g[0]["p"] not in used)
    out.sort(key=lambda g: sum(f["size"] for f in g["files"][1:]), reverse=True)
    for i, g in enumerate(out):
        g["id"] = i
    return out


def run(rows, exact_on=True, alike_on=True):
    """rows = [{"p": path, "s": size, "id": item id, "kind": "image" or "video"}]"""
    c = COPIES
    cancel = c["cancel"]
    try:
        dups.DUP["cancel"] = similar.SIM["cancel"] = cancel
        exact, alike = [], []
        if exact_on:
            c["stage"] = 1
            dups.dup_run(rows)
            if dups.DUP["state"] == "error":
                raise RuntimeError(dups.DUP["error"])
            if cancel.is_set():
                c["state"] = "cancelled"
                return
            exact = [[{"p": f["p"], "ns": f["ns"], "size": g["size"]} for f in g["files"]] for g in dups.DUP["groups"]]
        if alike_on:
            extra = {f["p"] for g in exact for f in g[1:]}  # one of each exact set is enough to look at
            photos = [r["p"] for r in rows if r["kind"] == "image" and r["p"] not in extra]
            c["stage"] = 2
            similar.run(photos)
            if cancel.is_set():
                c["state"] = "cancelled"
                return
            if similar.SIM["state"] == "error":
                raise RuntimeError(similar.SIM["error"])
            alike = [g["files"] for g in similar.SIM["groups"]]
        groups = merge(exact, alike)
        ids = {r["p"]: (r["id"], r["kind"]) for r in rows}
        for g in groups:
            for f in g["files"]:
                f["id"], f["kind"] = ids.get(f["p"], (None, "image"))
        c.update(groups=groups, state="done")
    except Exception as e:  # noqa
        LOG.exception("find copies failed")
        c.update(state="error", error=str(e)[:200])
    finally:
        c["t1"] = time.time()


def start(rows, exact=True, alike=True):
    COPIES.update(state="running", groups=[], error="", stage=1 if exact else 2, t0=time.time(), t1=0.0, cancel=threading.Event())
    dups.DUP.update(stage=1, done=0, total=0, bytes=0, sets=0)
    similar.SIM.update(done=0, total=0, groups=[])
    threading.Thread(target=run, args=(rows, exact, alike), daemon=True).start()


def status():
    c = COPIES
    part = similar.SIM if c["stage"] == 2 else dups.DUP
    done = c["state"] == "done"
    return {"state": c["state"], "stage": c["stage"], "error": c["error"],
            "done": part.get("done", 0), "total": part.get("total", 0), "bytes": dups.DUP.get("bytes", 0),
            "elapsed": round((c["t1"] or time.time()) - c["t0"], 1) if c["t0"] else 0,
            "groups": c["groups"][:SHOWN] if done else [], "ngroups": len(c["groups"]) if done else 0}


def _unchanged(f):
    try:
        st = os.stat(f["p"])
    except OSError:
        return False
    return st.st_size == f["size"] and st.st_mtime_ns == f["ns"]


def remove(pairs, permanent=False):
    """pairs = [[set id, file index], ...]. One of every set always stays, and changed files are kept."""
    picked = {}
    for pair in pairs:
        try:
            picked.setdefault(int(pair[0]), set()).add(int(pair[1]))
        except Exception:  # noqa
            continue
    out = []
    for gid, idxs in picked.items():
        if not 0 <= gid < len(COPIES["groups"]):
            continue
        files = COPIES["groups"][gid]["files"]
        if not any(i not in idxs and not f.get("gone") and _unchanged(f) for i, f in enumerate(files)):
            out.append({"group": gid, "ok": False, "msg": "one has to stay, so nothing was removed from this set"})
            continue
        for i in sorted(idxs):
            if not 0 <= i < len(files) or files[i].get("gone"):
                continue
            f = files[i]
            try:
                if not _unchanged(f):
                    raise RuntimeError("changed since the search, so it was kept")
                if permanent:
                    os.remove(f["p"])
                else:
                    recycle(f["p"])
                f["gone"] = True
                out.append({"group": gid, "idx": i, "ok": True, "size": f["size"]})
            except Exception as e:  # noqa
                out.append({"group": gid, "idx": i, "ok": False, "msg": str(e)[:160]})
    LOG.info("copies %s: %d ok, %d failed", "deleted" if permanent else "recycled",
             sum(1 for x in out if x["ok"]), sum(1 for x in out if not x["ok"]))
    return out
