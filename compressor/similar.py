"""Finds photos that look alike (bursts, resized or re-saved copies), for the person to pick from."""
import base64
import io
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor

from PIL import ImageOps

from .core import Image, LOG
from .delete import recycle
from .state import DB_LOCK, db, db_commit, fkey

SIM = {"state": "idle", "done": 0, "total": 0, "groups": [], "error": "", "cancel": threading.Event()}
CLOSE = 5  # how many of the 64 bits may differ and still count as the same picture


def fingerprint(path):
    """[hash of the light and dark pattern, average colour, width, height], or None for plain or unreadable pictures."""
    try:
        with Image.open(path) as im:
            w, h = im.size
            im.draft("RGB", (64, 64))
            turned = ImageOps.exif_transpose(im)
            if (turned.width > turned.height) != (im.width > im.height):
                w, h = h, w
            small = turned.convert("RGB").resize((9, 8), Image.LANCZOS)
    except Exception:  # noqa
        return None
    grey = small.convert("L").tobytes()
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = bits << 1 | (grey[row * 9 + col] > grey[row * 9 + col + 1])
    if not 4 <= bin(bits).count("1") <= 60:  # almost no pattern (a blank screen): anything would look like it
        return None
    rgb = small.tobytes()
    return [bits, [sum(rgb[c::3]) // 72 for c in range(3)], w, h]


def _cached(path, st):
    con = db()
    if con is None:
        return fingerprint(path)
    with DB_LOCK:
        con.execute("CREATE TABLE IF NOT EXISTS phash(key TEXT PRIMARY KEY, size INTEGER, mtime_ns INTEGER, data TEXT)")
        row = con.execute("SELECT data FROM phash WHERE key=? AND size=? AND mtime_ns=?",
                          (fkey(path), st.st_size, st.st_mtime_ns)).fetchone()
    if row:
        return json.loads(row[0])
    data = fingerprint(path)
    with DB_LOCK:
        con.execute("INSERT OR REPLACE INTO phash VALUES (?,?,?,?)", (fkey(path), st.st_size, st.st_mtime_ns, json.dumps(data)))
    return data


def alike(a, b):
    ratio_a, ratio_b = a[2] / a[3], b[2] / b[3]
    return (bin(a[0] ^ b[0]).count("1") <= CLOSE and abs(ratio_a - ratio_b) < 0.03 * ratio_a
            and all(abs(x - y) <= 20 for x, y in zip(a[1], b[1])))


def group(prints):
    """prints = [(fingerprint, file)]. Every member of a group looks like its first one, so groups can't drift."""
    groups, buckets = [], {}
    for fp, f in prints:
        bands = [(n, fp[0] >> (8 * n) & 255) for n in range(8)]  # near hashes always share at least one byte
        found = next((g for band in bands for g in buckets.get(band, ()) if alike(groups[g][0][0], fp)), None)
        if found is None:
            for band in bands:
                buckets.setdefault(band, []).append(len(groups))
            groups.append([(fp, f)])
        else:
            groups[found].append((fp, f))
    return [g for g in groups if len(g) > 1]


def run(paths):
    s = SIM
    s.update(state="running", done=0, total=len(paths), groups=[], error="")
    try:
        def one(path):
            if s["cancel"].is_set():
                return None
            try:
                st = os.stat(path)
            except OSError:
                return None
            fp = _cached(path, st)
            s["done"] += 1
            return (fp, {"p": path, "size": st.st_size, "ns": st.st_mtime_ns}) if fp else None

        with ThreadPoolExecutor(max_workers=4) as ex:
            prints = [r for r in ex.map(one, sorted(paths)) if r]
        db_commit()
        if s["cancel"].is_set():
            s["state"] = "cancelled"
            return
        out = []
        for members in group(prints):
            files = [dict(f, w=fp[2], h=fp[3]) for fp, f in members]
            files.sort(key=lambda f: (f["w"] * f["h"], f["size"]), reverse=True)  # the best one comes first
            out.append({"files": files})
        out.sort(key=lambda g: sum(f["size"] for f in g["files"][1:]), reverse=True)
        for i, g in enumerate(out):
            g["id"] = i
        s.update(groups=out, state="done")
    except Exception as e:  # noqa
        LOG.exception("similar photo search failed")
        s.update(state="error", error=str(e)[:200])


def _file(gid, idx):
    try:
        return SIM["groups"][int(gid)]["files"][int(idx)]
    except Exception:  # noqa
        return None


def thumb(gid, idx):
    """A small picture of one file from the last search, as a data address."""
    f = _file(gid, idx)
    if not f or f.get("gone"):
        return ""
    try:
        with Image.open(f["p"]) as im:
            im.draft("RGB", (480, 480))
            small = ImageOps.exif_transpose(im).convert("RGB")
        small.thumbnail((320, 320))
    except Exception:  # noqa
        return ""
    buf = io.BytesIO()
    small.save(buf, "JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def remove(pairs):
    """Moves the picked files to the Recycle Bin. At least one of every group stays, and changed files are kept."""
    picked = {}
    for pair in pairs:
        try:
            picked.setdefault(int(pair[0]), set()).add(int(pair[1]))
        except Exception:  # noqa
            continue

    def unchanged(f):
        try:
            st = os.stat(f["p"])
        except OSError:
            return False
        return st.st_size == f["size"] and st.st_mtime_ns == f["ns"]

    out = []
    for gid, idxs in picked.items():
        if not 0 <= gid < len(SIM["groups"]):
            continue
        files = SIM["groups"][gid]["files"]
        if not any(i not in idxs and not f.get("gone") and unchanged(f) for i, f in enumerate(files)):
            out.append({"group": gid, "ok": False, "msg": "one has to stay, so nothing was removed from this set"})
            continue
        for i in sorted(idxs):
            f = _file(gid, i) if i >= 0 else None
            if not f or f.get("gone"):
                continue
            try:
                if not unchanged(f):
                    raise RuntimeError("changed since the search, so it was kept")
                recycle(f["p"])
                f["gone"] = True
                out.append({"group": gid, "idx": i, "ok": True, "size": f["size"]})
            except Exception as e:  # noqa
                out.append({"group": gid, "idx": i, "ok": False, "msg": str(e)[:160]})
    return out


def status():
    done = SIM["state"] == "done"
    return {"state": SIM["state"], "done": SIM["done"], "total": SIM["total"], "error": SIM["error"],
            "groups": SIM["groups"][:200] if done else [], "ngroups": len(SIM["groups"]) if done else 0}
