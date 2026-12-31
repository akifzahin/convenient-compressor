"""Move from Android, steps 2 to 4: list the phone's media, copy it, check every copy, then delete on request.

A file is only ever deleted from the phone after its copy on this PC has the same SHA-256, and only if
neither side has changed since. The page sends folder names from the listing, never paths to delete."""
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import core, phone, thumbs
from .core import DATA_DIR, EXTS, LOG, VIDEO_EXTS

ROOT = "/sdcard"
# more than the app can compress: moving off the phone should not leave photos behind
MEDIA = EXTS | VIDEO_EXTS | {".heic", ".heif", ".webp", ".gif", ".dng", ".3gp"}
STALL_AFTER = 120  # seconds without a single new byte before a copy is given up
LISTING = {"phone": "", "folders": {}}  # phone's own serial number, and folder -> [file]
MOVE = {"state": "idle"}  # idle, copying, checking, done, deleting, deleted
CANCEL = threading.Event()
SCAN = {"state": "idle"}  # the search for photos: idle, scanning, done, cancelled, error
SCAN_CANCEL = threading.Event()
LOCK = threading.Lock()
VIDEOS = VIDEO_EXTS | {".3gp"}
COVERS = {}  # (phone, path, size, time) -> small picture, so a folder's cover is fetched once
COVER_LOCK = threading.Lock()  # one at a time, so the phone is not asked for dozens of files at once
RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.I)


class PhoneError(RuntimeError):
    pass


# The move is written down as it goes, so a power cut or a restart can carry on where it stopped.
SAVE = os.path.join(DATA_DIR, "phone_move.json")
SAVED = [0.0]  # when it was last written


def save(now=False):
    if not now and time.time() - SAVED[0] < 5:
        return
    SAVED[0] = time.time()
    try:
        with open(SAVE + ".tmp", "w", encoding="utf-8") as f:
            json.dump({k: v for k, v in MOVE.items() if k != "current"}, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(SAVE + ".tmp", SAVE)  # the old notes stay whole until the new ones are
    except OSError as e:
        LOG.warning("phone: could not save the move: %s", e)


def load():
    """Bring back a move from before the app was closed. Anything that was running counts as interrupted."""
    try:
        with open(SAVE, encoding="utf-8") as f:
            data = json.load(f)
        for item in data["files"]:
            if "checked" in item:
                item["checked"] = tuple(item["checked"])
    except (OSError, ValueError, KeyError, TypeError):
        return
    data["interrupted"] = data["state"] in ("copying", "checking", "deleting")
    if data["interrupted"]:
        data["state"] = "done"
    MOVE.clear()
    MOVE.update(data)


RECENT = []  # (time, bytes really copied), for the speed over the last few seconds
CHECK_T0 = [0.0]


def note(text, level="INFO"):
    """A line for the log box on screen."""
    MOVE["log"] = MOVE.get("log", [])[-199:] + [{"level": level, "text": time.strftime("%H:%M:%S ") + text}]


def speed():
    """Bytes a second: the last ten seconds while copying, the average so far while checking."""
    now = time.time()
    if MOVE["state"] == "checking":
        return int(MOVE.get("checked_bytes", 0) / max(1.0, now - CHECK_T0[0]))
    RECENT.append((now, MOVE.get("moved", 0) + MOVE.get("current", 0)))
    while len(RECENT) > 2 and now - RECENT[0][0] > 10:
        RECENT.pop(0)
    (t0, b0), (t1, b1) = RECENT[0], RECENT[-1]
    return int(max(0, b1 - b0) / (t1 - t0)) if t1 - t0 >= 1 else 0


def shell(serial, script, timeout=600):
    """Run a script on the phone. It goes in through stdin, so long lists and odd names are no problem."""
    try:
        r = subprocess.run([phone.find_adb(), "-s", serial, "shell", "sh"], input=script.encode("utf-8"), capture_output=True,
                           timeout=timeout, creationflags=phone.NOWIN, env=phone.env())
    except subprocess.TimeoutExpired:
        raise PhoneError("The phone stopped answering.") from None
    text = r.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
    if r.returncode and not text:
        raise PhoneError(r.stderr.decode("utf-8", "replace").strip()[:200] or "Lost the connection to the phone.")
    return text


def current_phone(wanted=""):
    """(serial adb uses now, the phone's own serial number). With `wanted`, only that same phone will do."""
    for d in phone.parse_devices(phone._run(["devices", "-l"])):
        if d["state"] != "device":
            continue
        own = shell(d["serial"], "getprop ro.serialno\n", 30).strip() or d["serial"]
        if not wanted or own == wanted:
            return d["serial"], own
    raise PhoneError("The phone is not connected. Connect the same phone again." if wanted else "The phone is not connected.")


def list_script():
    names = " -o ".join("-iname '*%s'" % e for e in sorted(MEDIA))
    # Folders that are never listed are not even entered, which saves most of the waiting.
    skip = " -o ".join("-path %s" % shlex.quote(ROOT + sep + p) for p in ("Android/data", "Android/obb") for sep in ("/", "//"))
    # stat runs on 200 files at a time so results arrive steadily. "//" cannot be in a file name, so it ends each entry safely.
    return ("find %s \\( -name '.*' -o %s \\) -prune -o -type f \\( %s \\) -print0 2>/dev/null"
            " | xargs -0 -r -n 200 stat -c '%%s %%Y %%n//' 2>/dev/null\necho\n" % (shlex.quote(ROOT + "/"), skip, names))


def parse_files(text):
    out = []
    for entry in text.split("//\n"):
        m = re.fullmatch(r"(\d+) (\d+) (.+)", entry.lstrip("\n"), re.S)
        if not m:
            continue
        path = re.sub("/{2,}", "/", m.group(3))
        if path.startswith(ROOT + "/") and not any(c in path for c in "\r\n"):
            out.append({"path": path, "size": int(m.group(1)), "mtime": int(m.group(2))})
    return out


def stream(serial, script):
    """Like shell(), but hands over the output as it arrives."""
    p = subprocess.Popen([phone.find_adb(), "-s", serial, "shell", "sh"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, creationflags=phone.NOWIN, env=phone.env())
    last = [time.time()]

    def guard():  # stop on Cancel, or when the phone has gone quiet
        while p.poll() is None:
            if SCAN_CANCEL.is_set() or time.time() - last[0] > 300:
                p.kill()
                return
            time.sleep(0.3)

    threading.Thread(target=guard, daemon=True).start()
    try:
        p.stdin.write(script.encode("utf-8"))
        p.stdin.close()
        while chunk := p.stdout.read1(65536):
            last[0] = time.time()
            yield chunk
        if p.wait() and not SCAN_CANCEL.is_set():
            raise PhoneError("Lost the connection to the phone.")
    finally:
        if p.poll() is None:
            p.kill()


def run_scan(serial, own):
    groups, rest = {}, b""
    try:
        for chunk in stream(serial, list_script()):
            *entries, rest = (rest + chunk).replace(b"\r\n", b"\n").split(b"//\n")
            for f in parse_files(b"".join(e + b"//\n" for e in entries).decode("utf-8", "replace")):
                folder = f["path"].rsplit("/", 1)[0]
                groups.setdefault(folder, []).append(f)
                SCAN["videos" if os.path.splitext(f["path"])[1].lower() in VIDEOS else "images"] += 1
                SCAN["bytes"] += f["size"]
                SCAN["folder"] = folder[len(ROOT) + 1:]
        if SCAN_CANCEL.is_set():
            SCAN["state"] = "cancelled"
        else:
            LISTING.update(phone=own, folders=groups)
            SCAN["state"] = "done"
            phone.say("found %d photos and videos in %d folders in %.0f s"
                      % (SCAN["images"] + SCAN["videos"], len(groups), time.time() - SCAN["t0"]))
    except Exception as e:  # noqa
        LOG.exception("phone search stopped")
        SCAN.update(state="error", error=str(e)[:200])


def is_video(path):
    return os.path.splitext(path)[1].lower() in VIDEOS


def cover_file(files):
    """The file to picture a folder with: its newest photo, or else its newest video that is quick to fetch."""
    photos = [f for f in files if not is_video(f["path"]) and f["size"] <= 40 * 1024 ** 2]
    small = [f for f in files if is_video(f["path"]) and f["size"] <= 30 * 1024 ** 2]
    return max(photos or small, key=lambda f: f["mtime"], default=None)


def cover(folder):
    """A small picture for one listed folder, as a data address. Empty when there is none to show."""
    f = cover_file(LISTING["folders"].get(str(folder), []))
    if not f or busy() or SCAN["state"] == "scanning":
        return {"src": ""}
    key = (LISTING["phone"], f["path"], f["size"], f["mtime"])
    with COVER_LOCK:
        if key not in COVERS:
            try:
                serial, _ = current_phone(LISTING["phone"])
                with tempfile.TemporaryDirectory() as tmp:
                    local = os.path.join(tmp, "cover" + os.path.splitext(f["path"])[1].lower())
                    if not fetch(serial, f["path"], local):
                        return {"src": ""}
                    COVERS[key] = thumbs.file_thumb(local, "video" if is_video(local) else "image", 240)
            except (OSError, RuntimeError, subprocess.TimeoutExpired) as e:
                phone.say("no cover for %s: %s" % (folder, e))
                return {"src": ""}
    return {"src": COVERS[key]}


def fetch(serial, remote, local):
    """One small file from the phone, for a cover."""
    return subprocess.run([phone.find_adb(), "-s", serial, "pull", remote, local], capture_output=True, timeout=60,
                          creationflags=phone.NOWIN, env=phone.env()).returncode == 0


def folder_rows():
    rows = [{"path": p, "name": p[len(ROOT) + 1:] or "Phone storage", "files": len(v), "bytes": sum(f["size"] for f in v),
             "videos": sum(is_video(f["path"]) for f in v)}
            for p, v in LISTING["folders"].items()]
    return sorted(rows, key=lambda r: -r["bytes"])


def scan_progress():
    out = {k: SCAN[k] for k in ("state", "images", "videos", "bytes", "folder")}
    out["elapsed"] = round(time.time() - SCAN["t0"], 1)
    return out


def folders(fresh=False):
    """Every folder on the phone holding photos or videos, biggest first.
    The first call starts the search and later ones report on it. The result is kept until `fresh` is asked for."""
    with LOCK:
        if SCAN["state"] == "scanning":
            return scan_progress()
        if busy():
            return {"error": "A move is already running."}
        try:
            serial, own = current_phone()
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as e:
            return {"error": str(e)[:200]}
        if SCAN["state"] == "error" and not fresh:
            error, SCAN["state"] = SCAN["error"], "idle"
            return {"error": error}
        if not fresh:
            if LISTING["folders"] and LISTING["phone"] == own:
                return {"state": "done", "folders": folder_rows()}
            if SCAN["state"] == "done" and SCAN["phone"] == own:
                return {"state": "done", "folders": []}
            if SCAN["state"] == "cancelled":
                return {"state": "cancelled"}
        SCAN_CANCEL.clear()
        LISTING.update(folders={})
        SCAN.update(state="scanning", phone=own, images=0, videos=0, bytes=0, folder="", error="", t0=time.time())
        threading.Thread(target=run_scan, args=(serial, own), daemon=True).start()
        return scan_progress()


def cancel_scan():
    SCAN_CANCEL.set()
    return {"ok": True}


def safe_part(name):
    """A phone file name as Windows will accept it."""
    name = re.sub(r'[<>:"\\|?*\x00-\x1f]', "_", name).rstrip(" .") or "_"
    return "_" + name if RESERVED.fullmatch(name) else name


def local_path(dest, remote):
    return os.path.join(dest, *[safe_part(p) for p in remote[len(ROOT) + 1:].split("/")])


def pc_hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1024 * 1024):
            if CANCEL.is_set():
                return ""
            h.update(chunk)
    return h.hexdigest()


def phone_hashes(serial, files):
    """path -> SHA-256 as the phone sees it. A file that can't be read is left out."""
    script = "".join("sha256sum %s 2>/dev/null\n" % shlex.quote(f["path"]) for f in files)
    out = shell(serial, script + "echo\n", 120 + sum(f["size"] for f in files) // (10 * 1024 * 1024))
    wanted = {f["path"] for f in files}
    found = (re.fullmatch(r"([0-9a-f]{64}) [ *](.+)", line) for line in out.split("\n"))
    return {m.group(2): m.group(1) for m in found if m and m.group(2) in wanted}


def pull(serial, remote, local):
    """Copy one file from the phone. Stops on Cancel, or when nothing has arrived for a while."""
    p = subprocess.Popen([phone.find_adb(), "-s", serial, "pull", "-a", remote, local], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=phone.NOWIN, env=phone.env())
    last, since = -1, time.time()
    while p.poll() is None:
        size = os.path.getsize(local) if os.path.exists(local) else 0
        MOVE["current"] = size
        if size != last:
            last, since = size, time.time()
        if CANCEL.is_set() or time.time() - since > STALL_AFTER:
            p.kill()
            p.wait()
            break
        try:
            p.wait(0.2)  # returns the moment the file is done, so small files cost no extra waiting
        except subprocess.TimeoutExpired:
            pass
    return p.returncode == 0


def free_name(serial, item, target):
    """Where to put this file without overwriting anything. Returns (path, already there)."""
    stem, ext = os.path.splitext(target)
    n, path, theirs = 1, target, None
    while os.path.exists(path):
        if os.path.isfile(path) and os.path.getsize(path) == item["size"]:
            theirs = theirs or phone_hashes(serial, [item]).get(item["path"])
            if theirs and pc_hash(path) == theirs:
                st = os.stat(path)
                item["checked"] = (st.st_size, st.st_mtime_ns)  # already compared, no need to read it all again
                return path, True
        n += 1
        path = "%s (%d)%s" % (stem, n, ext)
    return path, False


def copy_one(serial, item, dest):
    target = local_path(dest, item["path"])
    os.makedirs(os.path.dirname(target), exist_ok=True)
    target, there = free_name(serial, item, target)
    if not there:
        part = target + ".part"
        try:
            if not pull(serial, item["path"], part) or os.path.getsize(part) != item["size"]:
                raise PhoneError("did not copy completely")
            with open(part, "rb+") as written:
                os.fsync(written.fileno())  # really on the disk, so a power cut cannot damage a file marked as checked
            os.rename(part, target)
            MOVE["moved"] = MOVE.get("moved", 0) + item["size"]
            MOVE["current"] = 0
            note("Copied " + item["path"][len(ROOT) + 1:])
        finally:
            if os.path.exists(part):
                os.remove(part)
    else:
        note("Already on this PC: " + item["path"][len(ROOT) + 1:])
    item["local"] = target


def batches(files, count=20, size=2 * 1024 ** 3):
    group, total = [], 0
    for f in files:
        if group and (len(group) >= count or total + f["size"] > size):
            yield group
            group, total = [], 0
        group.append(f)
        total += f["size"]
    if group:
        yield group


def check(serial, files):
    """Compare every copy with the phone's file, reading the phone and the PC at the same time."""
    for group in batches([f for f in files if "checked" not in f]):
        if CANCEL.is_set():
            return
        with ThreadPoolExecutor(max_workers=2) as ex:
            theirs = ex.submit(phone_hashes, serial, group)
            mine = ex.submit(lambda g: [pc_hash(f["local"]) for f in g], group)
            theirs, mine = theirs.result(), mine.result()
        for f, ours in zip(group, mine):
            if ours and theirs.get(f["path"]) == ours:
                st = os.stat(f["local"])
                f["checked"] = (st.st_size, st.st_mtime_ns)
                MOVE["verified"] += 1
                MOVE["verified_bytes"] += f["size"]
            elif not CANCEL.is_set():
                f.pop("local")  # copy it again next time
                fail(f, "the copy does not match, so it stays on your phone")
            MOVE["checked_bytes"] += f["size"]
        note("Checked %d files, %d match so far" % (len(group), MOVE["verified"]))
        save()


def fail(item, why):
    name = item["path"][len(ROOT) + 1:]
    LOG.warning("phone: %s: %s", name, why)
    note("%s: %s" % (name, why), "WARNING")
    MOVE["failed_count"] += 1
    if len(MOVE["failed"]) < 20:
        MOVE["failed"].append({"name": name, "why": why})


def have_copy(f):
    """Copied earlier and still there, so only the check is left (or nothing, if it was checked too)."""
    if "checked" in f:
        if copy_intact(f):
            return True
        del f["checked"]
        f.pop("local", None)
    local = f.get("local")
    return bool(local) and os.path.isfile(local) and os.path.getsize(local) == f["size"]


def run_copy(files, dest):
    copied = []
    try:
        serial, _ = current_phone(MOVE["phone"])
        for f in files:
            if CANCEL.is_set():
                break
            MOVE["name"] = f["path"][len(ROOT) + 1:]
            try:
                if not have_copy(f):
                    copy_one(serial, f, dest)
                copied.append(f)
                if "checked" in f:
                    MOVE["verified"] += 1
                    MOVE["verified_bytes"] += f["size"]
            except (OSError, RuntimeError) as e:
                if CANCEL.is_set():
                    break
                fail(f, str(e)[:160])
                current_phone(MOVE["phone"])  # a lost connection ends the whole run instead of failing every file
            MOVE["current"] = 0
            MOVE["files_done"] += 1
            MOVE["bytes_done"] += f["size"]
            save()
        if copied and not CANCEL.is_set():
            MOVE["state"] = "checking"
            CHECK_T0[0] = time.time()
            note("Checking every copy against the phone")
            MOVE["check_total"] = sum(f["size"] for f in copied if "checked" not in f)
            save(True)
            check(serial, copied)
    except Exception as e:  # noqa
        LOG.exception("phone copy stopped")
        MOVE["error"] = str(e)[:200]
        note(MOVE["error"], "ERROR")
    MOVE["cancelled"] = CANCEL.is_set()
    note("Cancelled" if CANCEL.is_set() else "Finished: %d copied and checked, %d failed" % (MOVE["verified"], MOVE["failed_count"]))
    MOVE["state"] = "done"
    save(True)
    phone.say("copied %d, checked %d, failed %d" % (len(copied), MOVE["verified"], MOVE["failed_count"]))


def begin(files, dest, own):
    """Set the counters for a copy and start it. LOCK is held by the caller."""
    CANCEL.clear()
    RECENT.clear()
    MOVE.clear()
    MOVE.update(state="copying", phone=own, dest=dest, files=files, files_done=0, files_total=len(files), bytes_done=0,
                bytes_total=sum(f["size"] for f in files), current=0, checked_bytes=0, check_total=0, verified=0, verified_bytes=0,
                failed=[], failed_count=0, error="", cancelled=False, interrupted=False, deleted=0, deleted_bytes=0, kept=0, moved=0, name="", log=[])
    save(True)
    threading.Thread(target=run_copy, args=(files, dest), daemon=True).start()


def resume():
    """Carry on with the saved move: nothing that is already checked is read again."""
    with LOCK:
        if MOVE["state"] != "done":
            return {"error": "There is nothing to resume."}
        if not os.path.isdir(MOVE["dest"]):
            return {"error": "The folder on this PC is missing: " + MOVE["dest"]}
        begin(MOVE["files"], MOVE["dest"], MOVE["phone"])
    return {"ok": True}


def space_needed(files, dest):
    """Room the copy still needs: a file already there at the same size is not copied again."""
    need = 0
    for f in files:
        path = local_path(dest, f["path"])
        if not (os.path.isfile(path) and os.path.getsize(path) == f["size"]):
            need += f["size"]
    return need


def start_copy(names, dest):
    dest = os.path.abspath(str(dest or "")) if dest else ""
    if not dest or not os.path.isdir(dest):
        return {"error": "Choose a folder on this PC."}
    with LOCK:
        if busy():
            return {"error": "A move is already running."}
        files = [dict(f) for n in names or [] for f in LISTING["folders"].get(n, [])]
        if not files:
            return {"error": "Tick at least one folder."}
        need, free = space_needed(files, dest), shutil.disk_usage(dest).free
        if free < need:
            return {"error": "Not enough free space: %.1f GB more is needed and %.1f GB is free." % (need / 1024**3, free / 1024**3)}
        begin(files, dest, LISTING["phone"])
    return {"ok": True}


def busy():
    return MOVE["state"] in ("copying", "checking", "deleting")


def copied(limit=500):
    """The files now on this PC, registered so the app's own viewer can open them."""
    files = [f for f in MOVE.get("files", []) if "local" in f and os.path.isfile(f["local"])]
    rows = []
    with core.LOCK:
        for f in files[:limit]:
            it = core.ITEMS.get(f.get("id"))
            if not it or it["path"] != f["local"]:
                f["id"] = core.NEXT_ID[0]
                core.NEXT_ID[0] += 1
                video = is_video(f["local"])
                it = core.ITEMS[f["id"]] = {"id": f["id"], "path": f["local"], "name": os.path.basename(f["local"]), "size": f["size"],
                                            "kind": "video" if video else "image", "new_size": None, "psnr": None, "q": "",
                                            "status": "pending", "msg": ""}
            rows.append({"id": f["id"], "name": it["name"], "size": f["size"], "kind": it["kind"], "checked": "checked" in f})
    return {"files": rows, "more": max(0, len(files) - limit)}


def status():
    out = {k: v for k, v in MOVE.items() if k not in ("files", "current")}
    if MOVE["state"] == "done":
        out["unfinished"] = sum("checked" not in f for f in MOVE["files"])
    if busy():
        out["speed"] = speed()
    if "bytes_done" in out:
        out["bytes_done"] += MOVE.get("current", 0)
    return out


def cancel():
    CANCEL.set()
    return {"ok": True}


def dismiss():
    """Forget a finished move."""
    with LOCK:
        if MOVE["state"] in ("done", "deleted"):
            MOVE.clear()
            MOVE["state"] = "idle"
            if os.path.exists(SAVE):
                os.remove(SAVE)
    return {"ok": True}


def delete_script(files):
    """Delete each file only if its size and time are still what they were when it was checked."""
    return "".join(
        '[ "$(stat -c \'%%s %%Y\' %(p)s 2>/dev/null)" = "%(s)d %(m)d" ] && rm -f %(p)s && [ ! -e %(p)s ] && echo "D %(i)d"\n'
        % {"p": shlex.quote(f["path"]), "s": f["size"], "m": f["mtime"], "i": i}
        for i, f in enumerate(files)) + "echo\n"


def copy_intact(f):
    try:
        st = os.stat(f["local"])
    except OSError:
        return False
    return (st.st_size, st.st_mtime_ns) == f["checked"]


def run_delete(files):
    try:
        serial, _ = current_phone(MOVE["phone"])
        for group in batches(files, count=50, size=float("inf")):
            safe = [f for f in group if copy_intact(f)]
            gone = {int(m) for m in re.findall(r"^D (\d+)$", shell(serial, delete_script(safe)), re.M)}
            MOVE["deleted"] += len(gone)
            MOVE["deleted_bytes"] += sum(safe[i]["size"] for i in gone)
            MOVE["kept"] += len(group) - len(gone)
            for i in gone:
                safe[i]["gone"] = True
            save(True)
    except Exception as e:  # noqa
        LOG.exception("phone delete stopped")
        MOVE["error"] = str(e)[:200]
    MOVE["state"] = "deleted"
    LISTING.update(folders={})
    SCAN["state"] = "idle"  # what is on the phone has changed, so search again next time
    save(True)
    phone.say("deleted %d files from the phone, kept %d" % (MOVE["deleted"], MOVE["kept"]))


def start_delete(count):
    """`count` is the number the page showed the user; anything else means the page is out of date."""
    with LOCK:
        if MOVE["state"] != "done":
            return {"error": "Copy and check the files first."}
        files = [f for f in MOVE["files"] if "checked" in f and "gone" not in f]
        if not files or count != len(files):
            return {"error": "Nothing was deleted. Check the number of files and try again."}
        MOVE.update(state="deleting", error="", deleted=0, deleted_bytes=0, kept=0)
        save(True)
    threading.Thread(target=run_delete, args=(files,), daemon=True).start()
    return {"ok": True}


load()
