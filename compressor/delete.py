"""Moving originals to the Recycle Bin after a verified compression."""
import os
import shutil
from concurrent.futures import ThreadPoolExecutor
from .core import ITEMS, Image
from .probe import probe_video


def win_recycle(path):
    import ctypes
    from ctypes import wintypes

    pack = 1 if ctypes.sizeof(ctypes.c_void_p) == 4 else 8
    S = type(
        "SHFILEOPSTRUCTW",
        (ctypes.Structure,),
        {
            "_pack_": pack,
            "_fields_": [
                ("hwnd", wintypes.HWND),
                ("wFunc", wintypes.UINT),
                ("pFrom", wintypes.LPCWSTR),
                ("pTo", wintypes.LPCWSTR),
                ("fFlags", ctypes.c_ushort),
                ("fAnyOperationsAborted", wintypes.BOOL),
                ("hNameMappings", ctypes.c_void_p),
                ("lpszProgressTitle", wintypes.LPCWSTR),
            ],
        },
    )
    full = os.path.abspath(path)
    # Network and removable drives have no Recycle Bin: Windows would delete for good without saying so.
    if full.startswith("\\\\") or ctypes.windll.kernel32.GetDriveTypeW(os.path.splitdrive(full)[0] + "\\") in (2, 4):
        raise OSError("this drive has no Recycle Bin - original kept")
    op = S()
    op.hwnd = None
    op.wFunc = 3  # FO_DELETE
    op.pFrom = os.path.abspath(path).replace("/", "\\") + "\0"  # double-null terminated
    op.pTo = None
    op.fFlags = 0x40 | 0x10 | 0x4 | 0x400  # ALLOWUNDO | NOCONFIRMATION | SILENT | NOERRORUI
    rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if rc != 0 or op.fAnyOperationsAborted or os.path.exists(path):
        raise OSError("Recycle Bin refused (code %s)" % rc)


def recycle(path):
    if os.name == "nt":
        win_recycle(path)
        return "Recycle Bin"
    try:
        from send2trash import send2trash

        send2trash(path)
        return "Trash"
    except ImportError:
        pass
    dd = os.path.join(os.path.dirname(path), "_squeezer_originals")
    os.makedirs(dd, exist_ok=True)
    dest = os.path.join(dd, os.path.basename(path))
    n = 1
    while os.path.exists(dest):
        n += 1
        dest = os.path.join(dd, "%d_%s" % (n, os.path.basename(path)))
    shutil.move(path, dest)
    return "_squeezer_originals folder"


def verify_pair(it):
    """Double-check the compressed copy really is a good copy before its original may be deleted."""
    p, n = it["path"], it["new_path"]
    if it["kind"] == "image":
        with Image.open(n) as o:
            o.load()  # full decode: catches truncated or corrupt files
            osz = o.size
        with Image.open(p) as sr:
            ssz = sr.size
        if osz != tuple(it.get("dims") or ssz):
            raise RuntimeError("compressed copy has different dimensions - original kept")
    else:
        out = probe_video(n)
        if not out.get("d") or not out.get("w"):
            raise RuntimeError("compressed video's header can't be read - original kept")
        src = probe_video(p)
        if src.get("d") and abs(out["d"] - src["d"]) > max(2.0, 0.03 * src["d"]):
            raise RuntimeError("compressed video has a different length (%.0fs vs %.0fs) - original kept" % (out["d"], src["d"]))


def _check_delete(i):
    it = ITEMS.get(i)
    if not it or it["status"] not in ("ok", "warn", "done"):
        return "not eligible"
    p, n = it["path"], it.get("new_path")
    try:
        if not n or not os.path.isfile(n) or os.path.getsize(n) != it["new_size"] or it["new_size"] <= 0:
            raise RuntimeError("compressed file missing or changed - original kept")
        if os.path.normcase(os.path.abspath(p)) == os.path.normcase(os.path.abspath(n)):
            raise RuntimeError("same file - skipped")
        if not os.path.isfile(p):
            raise RuntimeError("original already gone")
        if os.stat(p).st_mtime_ns != it.get("mtime_ns"):
            raise RuntimeError("original changed since compression - kept")
        verify_pair(it)
    except Exception as e:  # noqa
        return str(e)[:160] or type(e).__name__
    return None


def delete_originals(ids, permanent):
    with ThreadPoolExecutor(max_workers=max(2, min(8, os.cpu_count() or 2))) as ex:  # checks in parallel
        problems = list(ex.map(_check_delete, ids))
    out = []
    for i, bad in zip(ids, problems):  # the deleting itself is one at a time
        if bad:
            out.append({"id": i, "ok": False, "msg": bad})
            continue
        it = ITEMS[i]
        try:
            if permanent:
                os.remove(it["path"])
                where = "deleted permanently"
            else:
                where = "moved to " + recycle(it["path"])
            it["status"] = "deleted"
            out.append({"id": i, "ok": True, "msg": where})
        except Exception as e:  # noqa
            out.append({"id": i, "ok": False, "msg": str(e)[:160]})
    return out
