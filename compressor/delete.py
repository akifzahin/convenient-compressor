"""Moving originals to the Recycle Bin after a verified compression."""
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from .core import ITEMS, LOG, Image, _thumb, same_picture, several_pictures
from .ffmpeg import ff_duration, find_ffmpeg
from .probe import probe_video


PROGRESS = {"running": False, "stage": "", "done": 0, "total": 0}  # for the progress bar on the finish screen


def bin_room(path):
    """Bytes the drive's Recycle Bin can still take without Windows deleting anything for good.
    None when Windows has not recorded a size for this drive."""
    import ctypes
    import winreg

    root = os.path.splitdrive(os.path.abspath(path))[0] + "\\"
    volume = ctypes.create_unicode_buffer(64)
    if not ctypes.windll.kernel32.GetVolumeNameForVolumeMountPointW(root, volume, 64):
        return None
    guid = volume.value[volume.value.find("{") : volume.value.find("}") + 1]
    try:
        key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\BitBucket\Volume" + "\\" + guid
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            if winreg.QueryValueEx(k, "NukeOnDelete")[0]:
                return 0  # this drive is set to delete straight away
            capacity = winreg.QueryValueEx(k, "MaxCapacity")[0] * 1024 * 1024
    except OSError:
        return None

    class Info(ctypes.Structure):
        _pack_ = 1 if ctypes.sizeof(ctypes.c_void_p) == 4 else 8
        _fields_ = [("cbSize", ctypes.c_uint32), ("size", ctypes.c_int64), ("count", ctypes.c_int64)]

    info = Info()
    info.cbSize = ctypes.sizeof(info)
    if ctypes.windll.shell32.SHQueryRecycleBinW(root, ctypes.byref(info)) != 0:
        return None
    return max(0, capacity - info.size)


def check_room(path, rooms):
    """Refuses a file the Recycle Bin can't hold, because Windows would delete it for good instead.
    rooms remembers the space left on each drive: asking Windows reads through the whole bin, which is slow."""
    drive = os.path.splitdrive(os.path.abspath(path))[0].lower()
    if drive not in rooms:
        rooms[drive] = bin_room(path)
    if rooms[drive] is None:
        return
    size = os.path.getsize(path)
    if size > rooms[drive]:
        raise OSError("Recycle Bin has no room for it - original kept. Empty the bin or make it bigger")
    rooms[drive] -= size


def win_recycle(paths):
    """Moves several files to the Recycle Bin in one go. Returns {path: why it was kept, or None}."""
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
    kept, rooms, sending = {}, {}, []
    for path in paths:
        full = os.path.abspath(path).replace("/", "\\")
        try:
            # Network and removable drives have no Recycle Bin: Windows would delete for good without saying so.
            if full.startswith("\\\\") or ctypes.windll.kernel32.GetDriveTypeW(os.path.splitdrive(full)[0] + "\\") in (2, 4):
                raise OSError("this drive has no Recycle Bin - original kept")
            if not os.path.isfile(full):
                raise OSError("original already gone")
            check_room(full, rooms)
            sending.append((path, full))
        except OSError as e:
            kept[path] = str(e)
    if not sending:
        return kept
    op = S()
    op.hwnd = None
    op.wFunc = 3  # FO_DELETE
    op.pFrom = "\0".join(full for _, full in sending) + "\0"  # each name ends in a null, the list in two
    op.pTo = None
    op.fFlags = 0x40 | 0x10 | 0x4 | 0x400 | 0x4000  # ALLOWUNDO | NOCONFIRMATION | SILENT | NOERRORUI | WANTNUKEWARNING
    rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    left = [(path, full) for path, full in sending if os.path.exists(full)]
    kept.update({path: None for path, _ in sending})
    for path, _ in left:
        kept[path] = "Recycle Bin refused (code %s)" % rc
    if left and len(sending) > 1 and not op.fAnyOperationsAborted:  # one bad file can stop the lot: try them singly
        for path, _ in left:
            kept.update(win_recycle([path]))
    return kept


def recycle(path):
    if os.name == "nt":
        why = win_recycle([path]).get(path)
        if why:
            raise OSError(why)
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


def remove_many(paths, permanent):
    """Returns {path: (removed, what happened)}."""
    out = {}
    if os.name == "nt" and not permanent:
        for path, why in win_recycle(paths).items():
            out[path] = (False, why) if why else (True, "moved to Recycle Bin")
        return out
    for path in paths:
        try:
            if permanent:
                os.remove(path)
                out[path] = (True, "deleted permanently")
            else:
                out[path] = (True, "moved to " + recycle(path))
        except Exception as e:  # noqa
            out[path] = (False, str(e))
    return out


def verify_pair(it):
    """Double-check the compressed copy really is a good copy before its original may be deleted."""
    p, n = it["path"], it["new_path"]
    if it["kind"] == "image":
        with Image.open(n) as o:
            o.load()  # full decode: catches truncated or corrupt files
            osz = o.size
        with Image.open(p) as sr:
            if several_pictures(sr):
                raise RuntimeError("the original has several pictures inside - original kept")
            ssz = sr.size
        if osz != tuple(it.get("dims") or ssz):
            raise RuntimeError("compressed copy has different dimensions - original kept")
        # a copy from an earlier run may come from an older version, so look at what's in it
        if it["status"] == "done" and not same_picture(_thumb(p), n):
            raise RuntimeError("the earlier copy doesn't look like the original - original kept")
    else:
        out = probe_video(n)
        if not out.get("d") or not out.get("w"):
            raise RuntimeError("compressed video's header can't be read - original kept")
        src = probe_video(p)
        length = src.get("d")
        if not length:  # AVI, WMV and the like: ask FFmpeg
            ff = find_ffmpeg()
            length = ff_duration(ff, p) if ff else 0
        if not length:
            raise RuntimeError("can't read the original's length - original kept")
        if abs(out["d"] - length) > max(2.0, 0.03 * length):
            raise RuntimeError("compressed video has a different length (%.0fs vs %.0fs) - original kept" % (out["d"], length))


def _check_delete(i):
    it = ITEMS.get(i)
    if not it or it["status"] not in ("ok", "warn", "done"):
        return "not eligible"
    if it["status"] == "warn" or it.get("warn"):
        return "the copy has a quality warning - original kept"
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


def _timed_check(i):
    """_check_delete, noting in the log any file that takes long, so a stall can be traced."""
    start = time.time()
    problem = _check_delete(i)
    if time.time() - start > 5:
        LOG.info("slow check (%.0f s): %s", time.time() - start, ITEMS.get(i, {}).get("path", i))
    return problem


def replace_original(i):
    """"Replace as I go": deletes one original for good, only after the same checks as the button.
    Returns (removed, what happened)."""
    it = ITEMS[i]
    path = it["path"]
    bad = _timed_check(i)
    ok, msg = (False, bad) if bad else remove_many([path], True)[path]
    LOG.info("original %s: %s: %s", "removed" if ok else "KEPT", path, msg)
    return ok, msg[:160]


BATCH = 50  # files moved in one go: far quicker than one at a time, and the bar still moves


def delete_originals(ids, permanent):
    PROGRESS.update(running=True, stage="checking", done=0, total=len(ids))
    try:
        LOG.info("checking %d originals before removing them", len(ids))
        problems = [None] * len(ids)
        with ThreadPoolExecutor(max_workers=max(2, min(8, os.cpu_count() or 2))) as ex:  # checks in parallel
            checks = {ex.submit(_timed_check, i): n for n, i in enumerate(ids)}
            for done in as_completed(checks):  # count each as it finishes: one slow file must not freeze the bar
                problems[checks[done]] = done.result()
                PROGRESS["done"] += 1
        PROGRESS.update(stage="moving", done=0)
        out = []
        for start in range(0, len(ids), BATCH):
            batch = list(zip(ids[start : start + BATCH], problems[start : start + BATCH]))
            paths = [ITEMS[i]["path"] for i, bad in batch if not bad]
            try:
                done = remove_many(paths, permanent) if paths else {}
            except Exception as e:  # noqa
                done = {p: (False, str(e)) for p in paths}
            for i, bad in batch:
                it = ITEMS.get(i)
                ok, msg = (False, bad) if bad else done[it["path"]]
                if ok:
                    it["status"] = "deleted"
                LOG.info("original %s: %s: %s", "removed" if ok else "KEPT", it["path"] if it else i, msg)
                out.append({"id": i, "ok": ok, "msg": msg[:160]})
                PROGRESS["done"] += 1
        return out
    finally:
        PROGRESS["running"] = False
