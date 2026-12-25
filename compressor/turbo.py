"""Turbo scan: lists files by reading the NTFS master file table (MFT), as WizTree does.

Reading the MFT needs administrator rights, so only a small helper process gets them. The app
itself stays a normal program. The helper only reads the drive, and only answers "list the media
files under this folder". It connects back to the app over 127.0.0.1 with a one-time key and
exits when the app closes.

This file uses only the standard library so it can also run on its own as the helper.
"""

import gzip
import json
import os
import secrets
import struct
import subprocess
import sys
import threading
from multiprocessing.connection import Client, Listener

ROOT_RECORD = 5
RECORD_MASK = (1 << 48) - 1
CHUNK = 4 << 20
_EPOCH = 116444736000000000  # 1970-01-01 as a Windows FILETIME


class TurboOff(Exception):
    """Turbo scan cannot be used here. The message says why, in plain words."""


class TurboCancelled(Exception):
    pass


# ---------------------------------------------------------------- MFT parsing

def _fix(rec):
    """NTFS stores a check number at the end of every 512 bytes. Put the real bytes back."""
    off, count = struct.unpack_from("<HH", rec, 4)
    mark = rec[off:off + 2]
    for i in range(1, count):
        end = i * 512 - 2
        if end + 2 > len(rec) or rec[end:end + 2] != mark:
            return False
        rec[end:end + 2] = rec[off + 2 * i:off + 2 * i + 2]
    return True


def _attrs(rec):
    pos = struct.unpack_from("<H", rec, 0x14)[0]
    size = len(rec)
    while pos + 16 <= size:
        kind, length = struct.unpack_from("<II", rec, pos)
        if kind == 0xFFFFFFFF or length < 16 or pos + length > size:
            return
        yield kind, pos, length
        pos += length


def _value(rec, pos):
    """The content of an attribute that is stored inside the record itself."""
    length, off = struct.unpack_from("<IH", rec, pos + 0x10)
    return rec[pos + off:pos + off + length]


def _runs(data):
    """Decodes a run list into [(first cluster, number of clusters), ...]."""
    out, pos, lcn = [], 0, 0
    while pos < len(data) and data[pos]:
        ln, lo = data[pos] & 0x0F, data[pos] >> 4
        pos += 1
        count = int.from_bytes(data[pos:pos + ln], "little")
        pos += ln
        if lo:
            lcn += int.from_bytes(data[pos:pos + lo], "little", signed=True)
            out.append((lcn, count))
        pos += lo
    return out


def _geometry(boot):
    if boot[3:11] != b"NTFS    ":
        raise TurboOff("This drive is not NTFS.")
    sector = struct.unpack_from("<H", boot, 0x0B)[0]
    spc = boot[0x0D]
    cluster = sector * (spc if spc <= 0x80 else 1 << (256 - spc))
    mft_lcn = struct.unpack_from("<Q", boot, 0x30)[0]
    r = struct.unpack_from("<b", boot, 0x40)[0]
    record = r * cluster if r > 0 else 1 << -r
    return cluster, mft_lcn, record


def _read_record(read_at, runs, cluster, record, number):
    want = number * record
    for lcn, count in runs:
        length = count * cluster
        if want < length:
            start = lcn * cluster + want
            base = start - start % cluster
            buf = read_at(base, cluster * (1 + record // cluster))
            return bytearray(buf[start - base:start - base + record])
        want -= length
    raise TurboOff("The file table is laid out in a way Turbo scan does not understand.")


def _mft_layout(read_at):
    """Where the MFT lives on the drive: (cluster size, record size, runs, length in bytes)."""
    cluster, mft_lcn, record = _geometry(read_at(0, 4096))
    start = mft_lcn * cluster
    first = bytearray(read_at(start, max(cluster, record))[:record])
    if first[:4] != b"FILE" or not _fix(first):
        raise TurboOff("The file table could not be read.")
    extents, size, alist = {}, 0, None

    def take(rec):
        nonlocal size
        for kind, pos, length in _attrs(rec):
            if kind == 0x80 and not rec[pos + 9] and rec[pos + 8]:
                vcn = struct.unpack_from("<Q", rec, pos + 0x10)[0]
                off = struct.unpack_from("<H", rec, pos + 0x20)[0]
                extents[vcn] = _runs(rec[pos + off:pos + length])
                if vcn == 0:
                    size = struct.unpack_from("<Q", rec, pos + 0x30)[0]

    take(first)
    for kind, pos, length in _attrs(first):
        if kind == 0x20:
            if first[pos + 8]:  # the list itself is stored elsewhere on the drive
                off = struct.unpack_from("<H", first, pos + 0x20)[0]
                real = struct.unpack_from("<Q", first, pos + 0x30)[0]
                alist = b"".join(read_at(c * cluster, n * cluster) for c, n in _runs(first[pos + off:pos + length]))[:real]
            else:
                alist = bytes(_value(first, pos))
    if alist:  # a very fragmented MFT keeps the rest of its layout in other records
        p = 0
        while p + 0x18 <= len(alist):
            kind, length = struct.unpack_from("<IH", alist, p)
            if length < 0x18:
                break
            number = struct.unpack_from("<Q", alist, p + 0x10)[0] & RECORD_MASK
            if kind == 0x80 and not alist[p + 6] and number:
                known = [r for v in sorted(extents) for r in extents[v]]
                rec = _read_record(read_at, known, cluster, record, number)
                if rec[:4] == b"FILE" and _fix(rec):
                    take(rec)
            p += length
    runs = [r for v in sorted(extents) for r in extents[v]]
    if not runs or not size:
        raise TurboOff("The file table could not be read.")
    return cluster, record, runs, size


def read_table(read_at, exts, progress=None):
    """Reads the whole file table once: every folder, and every file with one of these endings.

    read_at(offset, length) reads the raw drive.
    progress(done, total) is called between chunks; it may raise to stop the scan.
    """
    cluster, record, runs, total = _mft_layout(read_at)
    table = {"suffixes": tuple(e.lower() for e in exts), "names": {}, "sizes": {}, "times": {}, "dirs": set(), "ext": {}}
    done, number = 0, 0
    for lcn, count in runs:
        offset, left = lcn * cluster, min(count * cluster, total - done)
        while left > 0:
            step = min(CHUNK, left)
            buf = read_at(offset, (step + cluster - 1) // cluster * cluster)
            for p in range(0, step - record + 1, record):
                me, number = number, number + 1
                if buf[p:p + 4] != b"FILE" or not buf[p + 0x16] & 1:
                    continue
                rec = bytearray(buf[p:p + record])
                if _fix(rec):
                    _add(table, me, rec)
            offset += step
            left -= step
            done += step
            if progress:
                progress(done, total)
        if done >= total:
            break
    return table


def _add(table, me, rec):
    """Puts what one in-use file record says into the table."""
    unpack = struct.unpack_from
    base = unpack("<Q", rec, 0x20)[0] & RECORD_MASK
    key = base or me
    if base:
        table["ext"].setdefault(base, set()).add(me)
    elif rec[0x16] & 2:
        table["dirs"].add(key)
    split = bool(base)  # this file's details are spread over several records
    is_dir = bool(rec[0x16] & 2)
    wanted = False
    size = mtime = None
    for kind, pos, length in _attrs(rec):
        if kind == 0x10:
            v = pos + unpack("<H", rec, pos + 0x14)[0]
            mtime = (unpack("<Q", rec, v + 8)[0] - _EPOCH) // 10000000
        elif kind == 0x20:
            split = True
        elif kind == 0x30:
            v = pos + unpack("<H", rec, pos + 0x14)[0]
            if rec[v + 0x41] == 2:  # the old 8.3 short name
                continue
            name = rec[v + 0x42:v + 0x42 + 2 * rec[v + 0x40]].decode("utf-16-le", "replace")
            match = name.lower().endswith(table["suffixes"])
            if match or is_dir or split:
                wanted = wanted or match
                table["names"].setdefault(key, []).append((unpack("<Q", rec, v)[0] & RECORD_MASK, name))
        elif kind == 0x80 and not rec[pos + 9]:
            if not rec[pos + 8]:
                size = unpack("<I", rec, pos + 0x10)[0]
            elif not unpack("<Q", rec, pos + 0x10)[0]:
                size = unpack("<Q", rec, pos + 0x30)[0]
    if wanted or split:
        if size is not None:
            table["sizes"][key] = size
        if mtime is not None:
            table["times"][key] = mtime


class Stale(Exception):
    """The kept table can't be brought up to date; read the whole drive again."""


def update_table(read_at, table, changed):
    """Reads only the records of the changed files and folders, and corrects the table."""
    cluster, record, runs, total = _mft_layout(read_at)

    def load(number):
        if (number + 1) * record > total:
            return None
        rec = _read_record(read_at, runs, cluster, record, number)
        return rec if rec[:4] == b"FILE" and rec[0x16] & 1 and _fix(rec) else None

    for key in changed:
        for part in ("names", "sizes", "times", "ext"):
            table[part].pop(key, None)
        table["dirs"].discard(key)
    for key in changed:
        rec = load(key)
        if rec is None or struct.unpack_from("<Q", rec, 0x20)[0] & RECORD_MASK:
            continue  # deleted, or now only a part of another file
        _add(table, key, rec)
        for kind, pos, length in _attrs(rec):
            if kind != 0x20:
                continue
            if rec[pos + 8]:  # a very scattered file: not worth following
                raise Stale()
            alist = bytes(_value(rec, pos))
            others, p = set(), 0
            while p + 0x18 <= len(alist):
                step = struct.unpack_from("<H", alist, p + 4)[0]
                if step < 0x18:
                    break
                others.add(struct.unpack_from("<Q", alist, p + 0x10)[0] & RECORD_MASK)
                p += step
            for number in others - {key}:
                extra = load(number)
                if extra is not None and struct.unpack_from("<Q", extra, 0x20)[0] & RECORD_MASK == key:
                    _add(table, number, extra)


def list_under(table, target, skip_dirs=()):
    """The media files under one folder, from a table already read.

    target is the folder's record number. Returns [(path relative to the folder, size, mtime), ...].
    """
    suffixes, names, sizes, times, dirs = (table[k] for k in ("suffixes", "names", "sizes", "times", "dirs"))
    skip = {s.lower() for s in skip_dirs}
    memo = {target: ""}

    def folder(rec_no):
        """The path of a folder below the target, or None if it is outside it or skipped."""
        chain = []
        while rec_no not in memo:
            entry = names.get(rec_no)
            if rec_no == ROOT_RECORD or not entry or len(chain) > 500:
                memo[rec_no] = None
                break
            memo[rec_no] = None  # stops loops in a damaged table
            chain.append((rec_no, entry[0]))
            rec_no = entry[0][0]
        rel = memo[rec_no]
        for child, (_, name) in reversed(chain):
            if rel is not None and not name.startswith(".") and name.lower() not in skip:
                rel = rel + "/" + name if rel else name
            else:
                rel = None
            memo[child] = rel
        return rel

    if target != ROOT_RECORD and target not in names:
        raise TurboOff("Turbo scan could not find that folder in the file table.")
    out = []
    for key, links in names.items():
        if key in dirs or key < 24:  # folders, and NTFS's own system records
            continue
        for parent, name in links:
            if name.startswith(".") or not name.lower().endswith(suffixes):
                continue
            rel = folder(parent)
            if rel is not None:
                out.append((rel + "/" + name if rel else name, sizes.get(key, 0), times.get(key, 0)))
    return out


def scan_volume(read_at, target, exts, skip_dirs=(), progress=None):
    """Reads the table and lists one folder."""
    return list_under(read_table(read_at, exts, progress), target, skip_dirs)


# ---------------------------------------------------------------- keeping the table

_TABLES = {}  # drive letter -> the last table read from it, while the helper runs
MAX_CHANGES = 100000  # beyond this, reading everything again is just as quick
_PACK_VERSION = 1


def _journal_call(drive, code, request, size):
    """One change-journal request to Windows. Returns the answer, or None."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                   wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                       ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.CreateFileW("\\\\.\\%s:" % drive, 0x80000000, 3, None, 3, 0, None)  # read, shared, open existing
    if handle == wintypes.HANDLE(-1).value:
        return None
    try:
        out = ctypes.create_string_buffer(size)
        got = wintypes.DWORD()
        if not kernel.DeviceIoControl(handle, code, request, len(request) if request else 0, out, size, ctypes.byref(got), None):
            return None
        return out.raw[:got.value]
    finally:
        kernel.CloseHandle(handle)


def change_stamp(drive):
    """Changes whenever anything on the drive changes (the NTFS change journal). None if unknown."""
    out = _journal_call(drive, 0x000900F4, None, 80)  # FSCTL_QUERY_USN_JOURNAL
    if not out or len(out) < 24:
        return None
    journal, _first, following = struct.unpack_from("<Qqq", out)
    return (journal, following)


def parse_journal(data):
    """One block of journal entries -> (where to continue, record numbers that changed)."""
    following = struct.unpack_from("<q", data)[0]
    changed, pos = set(), 8
    while pos + 16 <= len(data):
        length, major = struct.unpack_from("<IH", data, pos)
        if length < 16:
            break
        if major == 2:
            changed.add(struct.unpack_from("<Q", data, pos + 8)[0] & RECORD_MASK)
        pos += length
    return following, changed


def read_changes(drive, journal, start, end):
    """Record numbers changed between two journal positions, or None if Windows no longer has them."""
    changed = set()
    while start < end:
        request = struct.pack("<qIIQQQ", start, 0xFFFFFFFF, 0, 0, 0, journal)
        data = _journal_call(drive, 0x000900BB, request, 1 << 16)  # FSCTL_READ_USN_JOURNAL
        if data is None or len(data) < 8:
            return None
        following, found = parse_journal(data)
        changed |= found
        if len(changed) > MAX_CHANGES:
            return None
        if following <= start:
            break
        start = following
    return changed


def pack_table(kept):
    """A kept table as compressed bytes, so the app can save it for next time."""
    t = kept["table"]
    plain = {"version": _PACK_VERSION, "stamp": kept["stamp"], "recheck": sorted(kept["recheck"]), "suffixes": list(t["suffixes"]),
             "names": list(t["names"].items()), "sizes": list(t["sizes"].items()), "times": list(t["times"].items()),
             "dirs": sorted(t["dirs"]), "ext": [(k, sorted(v)) for k, v in t["ext"].items()]}
    return gzip.compress(json.dumps(plain, separators=(",", ":")).encode("utf-8"), 1)


def unpack_table(blob):
    """The reverse of pack_table. None if the bytes are missing, damaged or from another version."""
    try:
        d = json.loads(gzip.decompress(blob).decode("utf-8"))
        if d["version"] != _PACK_VERSION or not d["stamp"]:
            return None
        table = {"suffixes": tuple(d["suffixes"]), "names": {k: v for k, v in d["names"]}, "sizes": dict(d["sizes"]),
                 "times": dict(d["times"]), "dirs": set(d["dirs"]), "ext": {k: set(v) for k, v in d["ext"]}}
        return {"table": table, "stamp": tuple(d["stamp"]), "recheck": set(d["recheck"]), "batch": None}
    except Exception:  # noqa
        return None


def _update(drive, kept, stamp):
    """Brings a kept table up to date from the change journal. False if that isn't possible."""
    old = kept["stamp"]
    if not stamp or not old or old[0] != stamp[0]:
        return False
    changed = read_changes(drive, stamp[0], old[1], stamp[1])
    if changed is None:
        return False
    try:
        f, read_at = open_volume(drive)
        with f:
            # the last round is read once more, in case Windows had not finished writing it to the drive
            update_table(read_at, kept["table"], changed | kept["recheck"])
    except (Stale, TurboOff, OSError, struct.error):
        return False
    kept.update(stamp=stamp, recheck=changed)
    return True


def _table_for(drive, exts, batch, progress, load=None, note=None):
    """(table for a drive, what to save or None). Reused within one scan; later only the changes are read."""
    suffixes = tuple(e.lower() for e in exts)
    stamp = change_stamp(drive)  # taken before reading, so a change during the read is noticed next time
    kept = _TABLES.get(drive) or (load() if load else None)
    if kept and kept["table"]["suffixes"] == suffixes:
        unchanged = stamp is not None and kept["stamp"] == stamp and not kept["recheck"]
        if (batch and kept["batch"] == batch) or unchanged:
            kept["batch"] = batch
            _TABLES[drive] = kept
            return kept["table"], None
        if note:
            note("Checking what changed since last time...")
        if _update(drive, kept, stamp):
            kept["batch"] = batch
            _TABLES[drive] = kept
            return kept["table"], kept
    _TABLES.pop(drive, None)
    while len(_TABLES) > 1:  # keep at most two drives in memory
        _TABLES.pop(next(iter(_TABLES)))
    f, read_at = open_volume(drive)
    with f:
        table = read_table(read_at, exts, progress)
    kept = {"table": table, "stamp": stamp, "recheck": set(), "batch": batch}
    _TABLES[drive] = kept
    return table, kept if stamp else None


def open_volume(drive):
    """Opens a drive such as "H" for raw reading (administrator only). Returns (file, read_at)."""
    f = open("\\\\.\\%s:" % drive, "rb", buffering=0)

    def read_at(offset, length):
        f.seek(offset)
        parts = []
        while length > 0:
            b = f.read(length)
            if not b:
                break
            parts.append(b)
            length -= len(b)
        return b"".join(parts)

    return f, read_at


# ---------------------------------------------------------------- the administrator helper

def _send(conn, obj):
    conn.send_bytes(json.dumps(obj).encode("utf-8"))


def _recv(conn):
    return json.loads(conn.recv_bytes().decode("utf-8"))


def _serve_one(conn, req):
    def progress(done, total):
        if conn.poll() and _recv(conn).get("op") == "cancel":
            raise TurboCancelled()
        _send(conn, {"progress": done, "total": total})

    try:
        drive = str(req["drive"]).upper()
        if len(drive) != 1 or not "A" <= drive <= "Z":
            raise TurboOff("Bad drive letter.")
        def load():
            """Asks the app for the table it saved last time."""
            _send(conn, {"want_table": True})
            cancelled = False
            while True:
                data = conn.recv_bytes()
                if data == b"none" or data[:2] == b"\x1f\x8b":
                    break
                cancelled = True  # a cancel that crossed our question
            if cancelled:
                raise TurboCancelled()
            return unpack_table(data)

        table, save = _table_for(drive, req["exts"], req.get("batch"), progress, load,
                                 lambda text: _send(conn, {"note": text}))
        if save:
            _send(conn, {"save": True})
            conn.send_bytes(pack_table(save))
        found = list_under(table, int(req["target"]), req["skip"])
        for i in range(0, len(found), 20000):
            _send(conn, {"files": found[i:i + 20000]})
        _send(conn, {"done": True})
    except TurboCancelled:
        _send(conn, {"cancelled": True})
    except Exception as e:  # noqa
        _send(conn, {"error": str(e)[:200]})


def helper_main(port, key):
    conn = Client(("127.0.0.1", int(port)), authkey=bytes.fromhex(key))
    try:
        while True:
            try:
                req = _recv(conn)
            except ValueError:
                continue  # left over from a scan that was stopped
            if req.get("op") == "scan":
                _serve_one(conn, req)
    except (EOFError, OSError):
        pass  # the app closed


# ---------------------------------------------------------------- used by the app

_HELPER = {"conn": None, "declined": False}
_LOCK = threading.Lock()


def _volume_of(path):
    """(drive letter, folder record number) for a folder on a local NTFS drive."""
    if os.name != "nt":
        raise TurboOff("Turbo scan works on Windows only.")
    import ctypes
    real = os.path.realpath(path)
    drive = os.path.splitdrive(real)[0]
    if len(drive) != 2 or drive[1] != ":":
        raise TurboOff("Turbo scan works on local drives only, not network folders.")
    kernel = ctypes.windll.kernel32
    if kernel.GetDriveTypeW(drive + "\\") not in (2, 3):
        raise TurboOff("Turbo scan works on local drives only.")
    fs = ctypes.create_unicode_buffer(32)
    if not kernel.GetVolumeInformationW(drive + "\\", None, 0, None, None, None, fs, 32) or fs.value != "NTFS":
        raise TurboOff("Drive %s is %s, not NTFS." % (drive, fs.value or "unknown"))
    return drive[0], os.stat(real).st_ino & RECORD_MASK


def _start_helper():
    """Asks Windows for permission and starts the helper. Returns the connection to it."""
    import ctypes
    key = secrets.token_bytes(32)
    listener = Listener(("127.0.0.1", 0), authkey=key)
    try:
        args = [str(listener.address[1]), key.hex()]
        exe = sys.executable
        if getattr(sys, "frozen", False):
            args = ["--turbo-helper"] + args
        else:
            quiet = os.path.join(os.path.dirname(exe), "pythonw.exe")
            exe = quiet if os.path.isfile(quiet) else exe
            args = ["-I", "-B", os.path.abspath(__file__), "helper"] + args
        got = []

        def accept():
            try:
                got.append(listener.accept())
            except Exception:  # noqa
                pass

        t = threading.Thread(target=accept, daemon=True)
        t.start()
        code = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, subprocess.list2cmdline(args), None, 0)
        if code <= 32:
            _HELPER["declined"] = True
            raise TurboOff("Windows permission was not given. Restart the app to be asked again.")
        t.join(30)
        if not got:
            raise TurboOff("The Turbo scan helper did not start.")
        return got[0]
    finally:
        listener.close()


def _saved_table(keep, drive):
    try:
        with open(os.path.join(keep, drive.upper() + ".table"), "rb") as f:
            return f.read()
    except (OSError, TypeError):
        return b"none"


def _save_table(keep, drive, blob):
    if not keep:
        return
    try:
        os.makedirs(keep, exist_ok=True)
        path = os.path.join(keep, drive.upper() + ".table")
        with open(path + ".part", "wb") as f:
            f.write(blob)
        os.replace(path + ".part", path)
    except OSError:
        pass  # next time the drive is simply read again


def list_folder(folder, exts, skip_dirs, prog=None, cancel=None, batch=None, keep=None):
    """[(full path, size, mtime), ...] for one folder and everything inside it, or raises TurboOff.

    keep is a folder where the drive's table is saved between runs of the app.
    """
    drive, target = _volume_of(folder)

    def status(text):
        if prog is not None:
            prog["status"] = text

    with _LOCK:
        if _HELPER["declined"]:
            raise TurboOff("Windows permission was not given. Restart the app to be asked again.")
        try:
            if _HELPER["conn"] is None:
                status("Waiting for you to allow Turbo scan in Windows...")
                _HELPER["conn"] = _start_helper()
            conn = _HELPER["conn"]
            status("Reading the drive's file table...")
            _send(conn, {"op": "scan", "drive": drive, "target": target, "exts": sorted(exts), "skip": sorted(skip_dirs), "batch": batch})
            files, asked = [], False
            while True:
                if cancel is not None and cancel.is_set() and not asked:
                    _send(conn, {"op": "cancel"})
                    asked = True
                if not conn.poll(0.2):
                    continue
                msg = _recv(conn)
                if "progress" in msg:
                    status("Reading the drive's file table, %d%%" % (100 * msg["progress"] // max(1, msg["total"])))
                elif "note" in msg:
                    status(msg["note"])
                elif "want_table" in msg:
                    conn.send_bytes(_saved_table(keep, drive))
                elif "save" in msg:
                    _save_table(keep, drive, conn.recv_bytes())
                elif "files" in msg:
                    files.extend(msg["files"])
                elif "cancelled" in msg:
                    raise TurboCancelled()
                elif "error" in msg:
                    raise TurboOff(msg["error"])
                else:
                    break
        except (EOFError, OSError) as e:
            _HELPER["conn"] = None
            raise TurboOff("Turbo scan stopped: %s" % (str(e) or "the helper closed")) from e
        finally:
            status("")
    if cancel is not None and cancel.is_set():
        raise TurboCancelled()
    base = os.path.abspath(folder)
    return [(os.path.join(base, *rel.split("/")), size, mtime) for rel, size, mtime in files]


if __name__ == "__main__" and len(sys.argv) == 4 and sys.argv[1] == "helper":
    helper_main(sys.argv[2], sys.argv[3])
