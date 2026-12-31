"""Move from Android, steps 2 to 4: list the phone's media, copy it, check every copy, then delete on request.

A file is only ever deleted from the phone after its copy on this PC has the same SHA-256, and only if
neither side has changed since. The page sends folder names from the listing, never paths to delete."""
import hashlib
import json
import os
import queue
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
# Where phones keep the files of cloned apps (a second Instagram, say). 999 is used by most makers, 95 by Samsung.
# Other numbers can be other people's accounts, so they are left alone.
CLONES = ("/storage/emulated/999", "/storage/emulated/95")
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
        with DATA:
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


DATA = threading.RLock()  # held while the files' notes are changed or written to disk
TIMER = [0.0]  # when the delete started
LONGEST = 250  # characters in a path on the PC; Windows stops near 260 and ".part" still has to fit
MANY = 40  # files fetched by one adb command
RECENT = []  # (time, bytes really copied), for the speed over the last few seconds
CHECK_T0 = [0.0]


def note(text, level="INFO"):
    """A line for the log box on screen."""
    MOVE["log"] = MOVE.get("log", [])[-199:] + [{"level": level, "text": time.strftime("%H:%M:%S ") + text}]


def speed():
    """Bytes a second over the last ten seconds, or the average while checking files already on the PC."""
    now = time.time()
    if MOVE.get("adopting"):
        return int(MOVE.get("checked_bytes", 0) / max(1.0, now - CHECK_T0[0]))
    done = MOVE.get("checked_bytes", 0) if MOVE["state"] == "checking" else MOVE.get("moved", 0) + MOVE.get("current", 0)
    if RECENT and done < RECENT[-1][1]:
        RECENT.clear()  # a new stage counts from zero
    RECENT.append((now, done))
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


def rel(path):
    """A phone path as shown to the user and used for the folders on the PC."""
    for clone in CLONES:
        if path == clone or path.startswith(clone + "/"):
            return "Cloned apps" + path[len(clone):]
    return path[len(ROOT) + 1:]


def list_script():
    names = " -o ".join("-iname '*%s'" % e for e in sorted(MEDIA))
    # Folders that are never listed are not even entered, which saves most of the waiting.
    roots = (ROOT,) + CLONES  # a phone without cloned apps just has nothing at the extra places
    skip = " -o ".join("-path %s" % shlex.quote(r + sep + p) for r in roots for p in ("Android/data", "Android/obb") for sep in ("/", "//"))
    # stat runs on 200 files at a time so results arrive steadily. "//" cannot be in a file name, so it ends each entry safely.
    return ("find %s \\( -name '.*' -o %s \\) -prune -o -type f \\( %s \\) -print0 2>/dev/null"
            " | xargs -0 -r -n 200 stat -c '%%s %%Y %%n//' 2>/dev/null\necho\n" % (" ".join(shlex.quote(r + "/") for r in roots), skip, names))


def parse_files(text):
    out = []
    for entry in text.split("//\n"):
        m = re.fullmatch(r"(\d+) (\d+) (.+)", entry.lstrip("\n"), re.S)
        if not m:
            continue
        path = re.sub("/{2,}", "/", m.group(3))
        if path.startswith(tuple(r + "/" for r in (ROOT,) + CLONES)) and not any(c in path for c in "\r\n"):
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
                SCAN["folder"] = rel(folder)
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
    rows = [{"path": p, "name": rel(p) or "Phone storage", "files": len(v), "bytes": sum(f["size"] for f in v),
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


def units(text):
    """Length the way Windows counts it."""
    return len(text.encode("utf-16-le")) // 2


def shorten(name, room, key):
    """Cut a name to fit, keeping its extension, with a short code so two long names cannot end up the same."""
    if units(name) <= room and len(name.encode("utf-8")) <= 240:
        return name
    stem, ext = os.path.splitext(name)
    if len(ext) > 10:
        stem, ext = name, ""
    tag = "~" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:6]
    while stem and (units(stem + tag + ext) > room or len((stem + tag + ext).encode("utf-8")) > 240):
        stem = stem[:-1]
    return stem.rstrip(" .") + tag + ext


def local_path(dest, remote):
    """Where a phone file goes on this PC. Names are only shortened when Windows could not take them."""
    raw = rel(remote).split("/")
    parts = [safe_part(p) for p in raw]
    folders = [shorten(p, 200, "/".join(raw[:i + 1])) for i, p in enumerate(parts[:-1])]
    for room in (60, 30, 16):  # long folders are cut the same way for every file inside them
        if units(os.path.join(dest, *folders)) + 41 <= LONGEST:
            break
        folders = [shorten(p, room, "/".join(raw[:i + 1])) for i, p in enumerate(folders)]
    folder = os.path.join(dest, *folders)
    return os.path.join(folder, shorten(parts[-1], max(20, min(200, LONGEST - units(folder) - 1)), remote))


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


def run_pull(args, arrived):
    """Run "adb pull". Stops on Cancel, or when nothing has arrived for a while."""
    p = subprocess.Popen([phone.find_adb()] + args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=phone.NOWIN, env=phone.env())
    last, since = -1, time.time()
    while p.poll() is None:
        size = arrived()
        MOVE["current"] = size
        if size != last:
            last, since = size, time.time()
        if CANCEL.is_set() or time.time() - since > STALL_AFTER:
            p.kill()
            p.wait()
            break
        try:
            p.wait(0.2)  # returns the moment the copy is done, so small files cost no extra waiting
        except subprocess.TimeoutExpired:
            pass
    return p.returncode == 0


def pull(serial, remote, local):
    return run_pull(["-s", serial, "pull", "-a", remote, local], lambda: os.path.getsize(local) if os.path.exists(local) else 0)


def pull_many(serial, remotes, folder):
    """Several files with one command, which skips the start-up wait for each."""
    def arrived():
        with os.scandir(folder) as found:
            return sum(e.stat().st_size for e in found)

    return run_pull(["-s", serial, "pull", "-a"] + remotes + [folder], arrived)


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


def keep(item, part, target):
    """A finished download takes its real name."""
    with open(part, "rb+") as written:
        os.fsync(written.fileno())  # really on the disk, so a power cut cannot damage a file marked as checked
    os.rename(part, target)
    MOVE["moved"] = MOVE.get("moved", 0) + item["size"]
    with DATA:
        item["local"] = target
    note("Copied " + rel(item["path"]))


def copy_one(serial, item, dest):
    target = local_path(dest, item["path"])
    os.makedirs(os.path.dirname(target), exist_ok=True)
    target, there = free_name(serial, item, target)
    if there:
        with DATA:
            item["local"] = target
        note("Already on this PC: " + rel(item["path"]))
        return
    part = target + ".part"
    try:
        if not pull(serial, item["path"], part) or os.path.getsize(part) != item["size"]:
            raise PhoneError("did not copy completely")
        keep(item, part, target)
    finally:
        MOVE["current"] = 0
        if os.path.exists(part):
            os.remove(part)


def plain(item, dest):
    """Can come down in a group: a small new file whose name needs no changes on this PC."""
    target = local_path(dest, item["path"])
    name = item["path"].rsplit("/", 1)[1]
    return (item["size"] <= 64 * 1024 ** 2 and os.path.basename(target) == name and units(target) + 20 <= LONGEST
            and not os.path.exists(target))


def groups(files, dest):
    """Neighbouring plain files from one phone folder travel together, everything else alone."""
    group, names, total, chars = [], set(), 0, 0
    for f in files:
        folder, name = f["path"].rsplit("/", 1)
        alone = "local" in f or "checked" in f or not plain(f, dest)
        if group and (alone or folder != group[0]["path"].rsplit("/", 1)[0] or len(group) >= MANY or name.casefold() in names
                      or total + f["size"] > 256 * 1024 ** 2 or chars + len(f["path"]) > 12000):
            yield group
            group, names, total, chars = [], set(), 0, 0
        if alone:
            yield [f]
            continue
        group.append(f)
        names.add(name.casefold())
        total += f["size"]
        chars += len(f["path"]) + 3
    if group:
        yield group


def copy_many(serial, files, dest):
    """Fetch a group into a temporary folder, then keep the complete ones. The caller retries the rest one by one."""
    folder = os.path.dirname(local_path(dest, files[0]["path"]))
    os.makedirs(folder, exist_ok=True)
    for old in os.listdir(folder):  # left behind by a power cut
        if old.startswith(".ccpart-"):
            shutil.rmtree(os.path.join(folder, old), ignore_errors=True)
    tmp = tempfile.mkdtemp(prefix=".ccpart-", dir=folder)
    try:
        pull_many(serial, [f["path"] for f in files], tmp)
        for f in files:
            part = os.path.join(tmp, f["path"].rsplit("/", 1)[1])
            target = local_path(dest, f["path"])
            if os.path.isfile(part) and os.path.getsize(part) == f["size"] and not os.path.exists(target):
                keep(f, part, target)
    finally:
        MOVE["current"] = 0
        shutil.rmtree(tmp, ignore_errors=True)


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


def check(serial, files, quiet=False):
    """Compare every copy with the phone's file, reading the phone and the PC at the same time.
    "quiet" is for files merely found on the PC: a mismatch then just means "copy it"."""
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
                with DATA:
                    f["checked"] = (st.st_size, st.st_mtime_ns)
                MOVE["verified"] += 1
                MOVE["verified_bytes"] += f["size"]
            elif not CANCEL.is_set():
                with DATA:
                    f.pop("local")  # copy it again
                if not quiet:
                    fail(f, "the copy does not match, so it stays on your phone")
            MOVE["checked_bytes"] += f["size"]
        note("Checked %d files, %d match so far" % (len(group), MOVE["verified"]))
        save()


def check_queue(serial, waiting, broken):
    """Checks files while later ones are still copying. Takes whatever has piled up, up to a batch."""
    done = False
    while not done:
        group = [waiting.get()]
        while group[-1] is not None and len(group) < 20:
            try:
                group.append(waiting.get_nowait())
            except queue.Empty:
                break
        if group[-1] is None:
            group.pop()
            done = True
        if group and not broken and not CANCEL.is_set():
            try:
                check(serial, group)
            except Exception as e:  # noqa
                LOG.exception("phone check stopped")
                broken.append(str(e)[:200])


def fail(item, why):
    name = rel(item["path"])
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


def adopt(serial, files, dest):
    """Files already sitting on the PC are checked in batches instead of one command each."""
    found = []
    for f in files:
        if "local" not in f and "checked" not in f:
            path = local_path(dest, f["path"])
            if os.path.isfile(path) and os.path.getsize(path) == f["size"]:
                with DATA:
                    f["local"] = path
                found.append(f)
    if not found:
        return
    MOVE.update(state="checking", adopting=True, check_total=sum(f["size"] for f in found), checked_bytes=0)
    CHECK_T0[0] = time.time()
    note("Checking %d files already on this PC" % len(found))
    check(serial, found, quiet=True)
    MOVE.update(state="copying", adopting=False, check_total=0, checked_bytes=0)


def run_copy(files, dest):
    waiting, broken, checker = queue.Queue(), [], None

    def done(f):
        MOVE["files_done"] += 1
        MOVE["bytes_done"] += f["size"]

    def to_check(f):
        MOVE["check_total"] += f["size"]
        waiting.put(f)

    try:
        serial, _ = current_phone(MOVE["phone"])
        for f in files:  # checked in an earlier run and untouched since
            if "checked" in f and not have_copy(f):
                continue
            if "checked" in f:
                MOVE["verified"] += 1
                MOVE["verified_bytes"] += f["size"]
        adopt(serial, files, dest)
        checker = threading.Thread(target=check_queue, args=(serial, waiting, broken), daemon=True)
        CHECK_T0[0] = time.time()
        checker.start()
        for group in groups(files, dest):
            if CANCEL.is_set() or broken:
                break
            MOVE["name"] = rel(group[0]["path"])
            if len(group) > 1:
                try:
                    copy_many(serial, group, dest)
                except OSError as e:
                    LOG.warning("phone: group copy: %s", e)
            for f in group:
                if CANCEL.is_set() or broken:
                    break
                try:
                    if "checked" in f:  # already counted
                        done(f)
                        continue
                    if not have_copy(f):
                        copy_one(serial, f, dest)
                    if "checked" in f:  # found under a numbered name, and compared there and then
                        MOVE["verified"] += 1
                        MOVE["verified_bytes"] += f["size"]
                    else:
                        to_check(f)
                except (OSError, RuntimeError) as e:
                    if CANCEL.is_set():
                        break
                    fail(f, str(e)[:160])
                    current_phone(MOVE["phone"])  # a lost connection ends the whole run instead of failing every file
                done(f)
            save()
    except Exception as e:  # noqa
        LOG.exception("phone copy stopped")
        broken.append(str(e)[:200])
    if checker:
        if not CANCEL.is_set():
            MOVE["state"] = "checking"
        save(True)
        waiting.put(None)
        checker.join()
    if broken:
        MOVE["error"] = broken[0]
        note(MOVE["error"], "ERROR")
    MOVE["adopting"] = False
    MOVE["cancelled"] = CANCEL.is_set()
    note("Cancelled" if CANCEL.is_set() else "Finished: %d copied and checked, %d failed" % (MOVE["verified"], MOVE["failed_count"]))
    phone.say("checked %d of %d, failed %d" % (MOVE["verified"], MOVE["files_total"], MOVE["failed_count"]))
    MOVE["state"] = "done"
    save(True)


def begin(files, dest, own):
    """Set the counters for a copy and start it. LOCK is held by the caller."""
    CANCEL.clear()
    RECENT.clear()
    MOVE.clear()
    MOVE.update(state="copying", phone=own, dest=dest, files=files, files_done=0, files_total=len(files), bytes_done=0,
                bytes_total=sum(f["size"] for f in files), current=0, checked_bytes=0, check_total=0, verified=0, verified_bytes=0,
                failed=[], failed_count=0, error="", cancelled=False, interrupted=False, deleted=0, deleted_bytes=0, kept=0, moved=0, name="", log=[],
                adopting=False, delete_total=0, delete_done=0)
    save(True)
    threading.Thread(target=run_copy, args=(files, dest), daemon=True).start()


def resume():
    """Carry on with the saved move: nothing that is already checked is read again."""
    with LOCK:
        if MOVE["state"] not in ("done", "deleted"):
            return {"error": "There is nothing to resume."}
        if not os.path.isdir(MOVE["dest"]):
            return {"error": "The folder on this PC is missing: " + MOVE["dest"]}
        begin([f for f in MOVE["files"] if "gone" not in f], MOVE["dest"], MOVE["phone"])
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
    with core.LOCK, DATA:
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
    if MOVE["state"] in ("done", "deleted"):
        left = [f for f in MOVE["files"] if "gone" not in f]
        out["unfinished"] = sum("checked" not in f for f in left)
        ready = [f for f in left if "checked" in f]
        out["deletable"], out["deletable_bytes"] = len(ready), sum(f["size"] for f in ready)
    if MOVE["state"] == "deleting":
        out["rate"] = MOVE.get("delete_done", 0) / max(1.0, time.time() - TIMER[0])  # files a second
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
        for group in batches(files, count=100, size=float("inf")):
            if CANCEL.is_set():
                break
            safe = [f for f in group if copy_intact(f)]
            gone = {int(m) for m in re.findall(r"^D (\d+)$", shell(serial, delete_script(safe)), re.M)}
            MOVE["deleted"] += len(gone)
            MOVE["deleted_bytes"] += sum(safe[i]["size"] for i in gone)
            MOVE["kept"] += len(group) - len(gone)
            MOVE["delete_done"] += len(group)
            with DATA:
                for i in gone:
                    safe[i]["gone"] = True
            note("Deleted %d of %d" % (MOVE["delete_done"], MOVE["delete_total"]))
            save()  # not every time: writing tens of thousands of entries is what made this slow
    except Exception as e:  # noqa
        LOG.exception("phone delete stopped")
        MOVE["error"] = str(e)[:200]
        note(MOVE["error"], "ERROR")
    phone.say("deleted %d files from the phone, kept %d" % (MOVE["deleted"], MOVE["kept"]))
    stopped = MOVE["delete_done"] < MOVE["delete_total"]
    MOVE["state"] = "done" if stopped else "deleted"  # "done" offers the delete button again for the rest
    LISTING.update(folders={})
    SCAN["state"] = "idle"  # what is on the phone has changed, so search again next time
    save(True)


def start_delete(count):
    """`count` is the number the page showed the user; anything else means the page is out of date."""
    with LOCK:
        if MOVE["state"] != "done":
            return {"error": "Copy and check the files first."}
        files = [f for f in MOVE["files"] if "checked" in f and "gone" not in f]
        if not files or count != len(files):
            return {"error": "Nothing was deleted. Check the number of files and try again."}
        CANCEL.clear()
        TIMER[0] = time.time()
        MOVE.setdefault("deleted", 0)
        MOVE.setdefault("deleted_bytes", 0)
        MOVE.update(state="deleting", error="", kept=0, delete_total=len(files), delete_done=0, log=[])
        save(True)
    threading.Thread(target=run_delete, args=(files,), daemon=True).start()
    return {"ok": True}


load()
