"""The local web server, API endpoints and start-up (main)."""
import base64
import hmac
import io
import json
import os
import platform
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse
from .core import RECENT, APP_DIR, Cancelled, BASE_DIR, DATA_DIR, ENC_METHOD, EXTS, ITEMS, Image, JOB, LAST_SEEN, LOCK, LOG, NEXT_ID, OPT, PRESETS, RESERVED, RUNS, RUN_ID, SKIP_DIRS, VERSION, VIDEO_EXTS, VIDEO_PRESETS, APP_TITLE, FROZEN
from .delete import PROGRESS as DELETING, delete_originals
from .desktop import open_ui
from .dups import open_path
from .estimate import QE, quick_est
from . import copies, insights, phone, phonefiles, playable
from .special import special_check
from .ffmpeg import CODECS, HEIGHTS, FFINST, FF_PRESETS, NOWIN, error_tail, spec_label, spec_suffix, video_spec, encode_ff, ff_encoders, ff_fixable, ff_gpu_ok, ff_set_custom, ff_too_new, ff_version, ffinstall_run, find_ffmpeg
from .images import MAX_SIDES, _inside, limit_size, find_handbrake, run_ladder, run_ladder_jpeg, scan_all, to_working
from .probe import probe_video
from .reports import disk_warning, run_job, write_report
from .thumbs import byte_range, file_thumb, media_key, media_type
from .state import DB_PATH, LOG_PATH, _DB, db, db_dismiss, db_last_unfinished, db_run_start, db_tally, last_line


MIME = {".webp": "image/webp", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".bmp": "image/bmp"}


def web_root():
    """Folder with the built React interface (index.html inside), or '' when there is none."""
    for base in (APP_DIR, getattr(sys, "_MEIPASS", None)):
        if base:
            for sub in (os.path.join("frontend", "dist"), "web"):
                p = os.path.join(base, sub)
                if os.path.isfile(os.path.join(p, "index.html")):
                    return p
    return ""


NO_BUILD = """<!doctype html><meta charset="utf-8"><title>Convenient Compressor</title>
<body style="font-family:sans-serif;max-width:40rem;margin:4rem auto;line-height:1.6">
<h1>The interface isn't built yet</h1>
<p>In a terminal, open the <code>frontend</code> folder and run <code>npm install</code>, then <code>npm run build</code>.
Then reload this page.</p>
<p>Or double-click <code>scripts\\dev.bat</code> and use the page it opens.</p></body>"""
WINDOW = ["--window" in sys.argv or bool(os.environ.get("CC_WINDOW")) or (FROZEN and "--tab" not in sys.argv)]  # the .exe has its own window
DEV = bool(os.environ.get("CC_DEV"))  # development: fixed port 8765 and token "dev", for the Vite dev server


def list_dir(p):
    """Folders inside p for the in-app folder browser. p == '' lists shortcuts and drives."""
    p = (p or "").strip()
    home = os.path.expanduser("~")
    if not p:
        out = []
        for name in ("Desktop", "Pictures", "Videos", "Downloads", "Documents"):
            q = os.path.join(home, name)
            if os.path.isdir(q):
                out.append({"name": name, "path": q})
        if os.name == "nt":
            for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
                d = c + ":\\"
                if os.path.exists(d):
                    out.append({"name": "Drive " + c + ":", "path": d})
        else:
            out.append({"name": "/", "path": "/"})
        return {"path": "", "parent": None, "dirs": out, "media": 0}
    p = os.path.abspath(p)
    if not os.path.isdir(p):
        raise ValueError("That folder doesn't exist.")
    dirs, media, files = [], 0, []
    try:
        for e in sorted(os.scandir(p), key=lambda e: e.name.lower()):
            if e.name.startswith(".") or e.name.lower() in SKIP_DIRS:
                continue
            try:
                if e.is_dir():
                    dirs.append({"name": e.name, "path": e.path})
                else:
                    ext = os.path.splitext(e.name)[1].lower()
                    if ext in EXTS or ext in VIDEO_EXTS:
                        media += 1
                        if len(files) < 500:
                            files.append({"name": e.name, "path": e.path, "size": e.stat().st_size, "kind": "video" if ext in VIDEO_EXTS else "image"})
            except OSError:
                pass
    except OSError as ex:
        raise ValueError("Can't open that folder: %s" % ex)
    par = os.path.dirname(p)
    return {"path": p, "parent": "" if par == p else par, "dirs": dirs, "media": media, "files": files, "more": max(0, media - len(files))}


SETTINGS_PATH = os.path.join(DATA_DIR, "settings.json")
SETTINGS_KEYS = {"outdir": str, "outMode": str, "preset": str, "vspeed": str, "imgfmt": str, "vcodec": str, "protect": bool,
                 "vres": int, "vfps": int, "vq": int, "vaudio": str, "maxside": int,
                 "skipEff": bool, "stopAfter": int}


def settings_load():
    try:
        with open(SETTINGS_PATH, encoding="utf-8") as f:
            d = json.load(f)
        return {k: d[k] for k in SETTINGS_KEYS if k in d and isinstance(d[k], SETTINGS_KEYS[k])}
    except Exception:
        return {}


def settings_save(new):
    cur = settings_load()
    for k, t in SETTINGS_KEYS.items():
        if k in new and isinstance(new[k], t):
            cur[k] = new[k]
    tmp = SETTINGS_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cur, f)
    os.replace(tmp, SETTINGS_PATH)
    return cur


PV_LOCK = threading.Lock()
PREVIEW_W = 720


def _png_b64(im):
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def preview_image(item, preset, imgfmt, maxside=0):
    """Compress one photo in memory and return a same-size crop of before and after (pixels at 100%)."""
    path = item["path"]
    with Image.open(path) as im0:
        im0.load()
        exif, icc = im0.info.get("exif"), im0.info.get("icc_profile")
        im = to_working(im0)
    if im.mode == "RGBA" and im.getchannel("A").getextrema() == (255, 255):
        im = im.convert("RGB")
    full = im.size
    im = limit_size(im, maxside)
    d = tempfile.mkdtemp(prefix="bench_", dir=BASE_DIR)
    try:
        tmp = os.path.join(d, "p.part")
        jpeg = imgfmt == "jpeg" and im.mode != "RGBA"
        if jpeg:
            used, score = run_ladder_jpeg(im, preset, tmp, None, icc)
        else:
            used, score, _c = run_ladder(im, PRESETS[preset], tmp, None, icc)
        size = os.path.getsize(tmp)
        with Image.open(tmp) as c0:
            dec = c0.convert(im.mode)
            dec.load()
    finally:
        shutil.rmtree(d, ignore_errors=True)
    if im.size != full:  # stretch both back to the original size so they can be compared spot for spot
        with Image.open(path) as im0:
            im0.load()
            src = to_working(im0).convert(im.mode)
        dec, im = dec.resize(full, Image.LANCZOS), src
    w, h = im.size
    cw, ch = min(w, 640), min(h, 400)
    box = ((w - cw) // 2, (h - ch) // 2, (w - cw) // 2 + cw, (h - ch) // 2 + ch)
    return {"kind": "image", "before": _png_b64(im.crop(box)), "after": _png_b64(dec.crop(box)), "w": cw, "h": ch,
            "orig": item["size"], "new": min(size, item["size"]), "psnr": round(score, 1),
            "note": "Both sides are cut from the same spot, shown at full size."}


def _ff_frame(ff, src, out, ss):
    r = subprocess.run([ff, "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-ss", str(ss), "-i", src, "-frames:v", "1",
                        "-vf", "scale=%d:-2" % PREVIEW_W, out], capture_output=True, timeout=90, creationflags=NOWIN)
    return r.returncode == 0 and os.path.isfile(out)


def preview_video(item, vkey, vmode, vcodec):
    """Encode 3 seconds of a video with the chosen settings and return one frame, before and after."""
    ff = find_ffmpeg()
    if not ff:
        raise ValueError("A video preview needs FFmpeg. Set it up first.")
    path = item["path"]
    info = probe_video(path)
    dur = info.get("d") or 0
    start = int(max(0, min(dur * 0.3, dur - 4))) if dur else 0
    d = tempfile.mkdtemp(prefix="bench_", dir=BASE_DIR)
    try:
        clip = os.path.join(d, "c.mp4")
        cancel = threading.Event()
        mode = vmode
        # try as chosen, then without the graphics card, then from the very beginning of the file
        tries = [(mode, start or None)] + ([("cpu", start or None)] if mode == "gpu" else []) + ([("cpu", None)] if start else [])
        for m, ss in tries:
            rc, errs, _n = encode_ff(ff, {}, path, clip, vkey, m, info, cancel, secs=3, codec=vcodec, ss=ss)
            if rc == 0 and os.path.isfile(clip) and os.path.getsize(clip):
                start = ss or 0
                break
            LOG.warning("preview encode failed (%s, start %s, code %s) for %s: %s", m, ss, rc, path, errs[-8:])
        else:
            raise ValueError("Couldn't make a preview. FFmpeg said: %s" % (error_tail(errs) or "nothing (code %s)" % rc))
        a, b = os.path.join(d, "a.png"), os.path.join(d, "b.png")
        if not (_ff_frame(ff, path, a, start + 1) and _ff_frame(ff, clip, b, 1 if not dur or dur > 1.5 else 0)):
            raise ValueError("Couldn't read a picture from this video.")
        with Image.open(a) as ia, Image.open(b) as ib:
            ia.load(); ib.load()
            before, after = _png_b64(ia.convert("RGB")), _png_b64(ib.convert("RGB").resize(ia.size))
            w, h = ia.size
        csize = os.path.getsize(clip)
        part = item["size"] * 3.0 / dur if dur else 0
        ratio = min(1.0, csize / part) if part else None
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return {"kind": "video", "before": before, "after": after, "w": w, "h": h, "ratio": ratio,
            "note": "A frame from the same moment. The smaller version is stretched to match, so it looks softer than it will on a phone."}


# Background folder scan with live progress (start, status, cancel).
SC = {"state": "idle", "images": 0, "videos": 0, "bytes": 0, "folder": "", "status": "", "note": "", "error": "", "items": [],
      "t0": 0.0, "t1": 0.0, "cancel": threading.Event()}


def make_dir(parent, name):
    """A new folder inside parent, for the in-app folder browser."""
    name = str(name or "").strip()
    if not parent or not os.path.isdir(parent):
        raise ValueError("Open a folder first.")
    if not name or name in (".", "..") or name.endswith(".") or any(c in name for c in '<>:"/\\|?*'):
        raise ValueError("That name can't be used for a folder.")
    p = os.path.join(os.path.abspath(parent), name)
    if os.path.exists(p):
        raise ValueError("Something with that name is already there.")
    os.mkdir(p)
    return {"path": p}


def scan_args(body):
    want = body.get("kind")
    kinds = ("image", "video") if want == "both" else ("video",) if want == "video" else ("image",)
    given = [str(x) for x in (body.get("files") or [])]
    dirs_given = [x for x in given if os.path.isdir(x)]
    folders = list(body.get("folders", [])) + dirs_given
    return folders, [x for x in given if x not in dirs_given], bool(body.get("recursive", True)), kinds


def scan_register(kinds, found):
    """Puts scanned files into the ITEMS registry and returns them for the browser."""
    with LOCK:
        for i in [i for i, it in ITEMS.items() if it["kind"] in kinds]:
            del ITEMS[i]
        items = []
        for kind in kinds:
            for p, size, mt in found[kind]:
                i = NEXT_ID[0]
                NEXT_ID[0] += 1
                ITEMS[i] = {"id": i, "path": p, "name": os.path.basename(p), "size": size, "kind": kind,
                            "new_size": None, "psnr": None, "q": "", "status": "pending", "msg": ""}
                items.append({"id": i, "name": os.path.basename(p), "path": p, "size": size, "kind": kind, "mtime": mt})
    return items


def list_path():
    return os.path.join(DATA_DIR, "lastrun_files.json")


def save_run_list(run, ids):
    """Remembers which files a run was for, so Resume can start at once without scanning again."""
    try:
        data = {"run": run, "files": [[ITEMS[i]["path"], ITEMS[i]["kind"]] for i in ids]}
        with open(list_path() + ".part", "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(list_path() + ".part", list_path())
    except OSError as e:
        LOG.warning("could not save the file list for resume: %s", e)


def restore_run_list(run):
    """The saved files of that run that are still there, registered as if just scanned."""
    try:
        with open(list_path(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    if data.get("run") != run:
        return []
    found = {"image": [], "video": []}
    for path, kind in data.get("files", []):
        try:
            st = os.stat(path)
        except OSError:
            continue  # moved or deleted since
        found[kind].append((path, st.st_size, int(st.st_mtime)))
    return scan_register(("image", "video"), found)


def sc_run(folders, files, recursive, kinds, turbo=False):
    try:
        found = scan_all(folders, recursive, kinds, files, SC, SC["cancel"], turbo)
        SC.update(items=scan_register(kinds, found), state="done")
    except Cancelled:
        SC["state"] = "cancelled"
    except Exception as e:  # noqa
        LOG.exception("scan failed")
        SC.update(state="error", error=str(e))
    finally:
        SC["t1"] = time.time()


class H(BaseHTTPRequestHandler):
    token = ""
    port = 0

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype, extra=None):
        try:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj).encode("utf-8"), "application/json")

    def _host_ok(self):
        return self.headers.get("Host", "") in ("127.0.0.1:%d" % self.port, "localhost:%d" % self.port)

    def _media(self, query):
        """A scanned file, piece by piece, so the in-app viewer can show it and jump around in a video."""
        q = parse_qs(query)
        try:
            it = ITEMS.get(int(q["id"][0]))
            key = q["k"][0]
        except (KeyError, ValueError, IndexError):
            it, key = None, ""
        if not it or not hmac.compare_digest(key.encode("utf-8"), media_key(self.token, it).encode("ascii")):
            return self._send(403, b"forbidden", "text/plain")
        copy = q.get("copy") == ["1"]
        path = playable.ready_path(it["id"]) if copy else it["path"]
        try:
            size = os.path.getsize(path)
            f = open(path, "rb")
        except OSError:
            return self._send(404, b"not found", "text/plain")
        LAST_SEEN[0] = time.time()
        with f:
            span = byte_range(self.headers.get("Range"), size)
            start, end = span or (0, size - 1)
            left = max(0, end - start + 1)
            try:
                self.send_response(206 if span else 200)
                self.send_header("Content-Type", media_type(path))
                self.send_header("Content-Length", str(left))
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                if span:
                    self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
                self.end_headers()
                f.seek(start)
                while left > 0:
                    chunk = f.read(min(left, 256 * 1024))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass  # the player stopped asking, for example after a jump

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, b"forbidden", "text/plain")
        u = urlparse(self.path)
        root = web_root()
        if u.path == "/":
            if not root:
                return self._send(200, NO_BUILD.encode("utf-8"), "text/html; charset=utf-8")
            try:
                with open(os.path.join(root, "index.html"), "rb") as f:
                    page = f.read().decode("utf-8")
                inject = '<script>window.__CC_TOKEN__="%s";</script>' % self.token
                page = page.replace("</head>", inject + "</head>", 1) if "</head>" in page else inject + page
                return self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
            except OSError:
                return self._send(500, b"could not read the interface files", "text/plain")
        if u.path == "/api/media":
            return self._media(u.query)
        if root and not u.path.startswith("/api/"):  # the built React interface: scripts, styles, images
            import mimetypes
            full = os.path.normpath(os.path.join(root, unquote(u.path).lstrip("/\\")))
            if full.startswith(os.path.normpath(root) + os.sep) and os.path.isfile(full):
                ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
                if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
                    ctype += "; charset=utf-8"
                with open(full, "rb") as f:
                    return self._send(200, f.read(), ctype)
        self._send(404, b"not found", "text/plain")

    def do_POST(self):
        if not self._host_ok() or self.headers.get("X-Token") != self.token:
            try:  # read the body first: closing with unread data makes Windows reset the connection before the 403 arrives
                self.rfile.read(min(int(self.headers.get("Content-Length", "0")), 1 << 20))
            except Exception:
                pass
            return self._json({"error": "forbidden"}, 403)
        LAST_SEEN[0] = time.time()
        try:
            n = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return self._json({"error": "bad request"}, 400)
        path = urlparse(self.path).path
        try:
            if path == "/api/ping":
                return self._json({"ok": True})
            if path == "/api/scan":
                if JOB["running"]:
                    return self._json({"error": "a job is running"})
                folders, files, recursive, kinds = scan_args(body)
                found = scan_all(folders, recursive, kinds, files)
                return self._json({"items": scan_register(kinds, found)})
            if path == "/api/scanstart":
                if JOB["running"]:
                    return self._json({"error": "a job is running"})
                if SC["state"] == "scanning":
                    return self._json({"error": "a scan is already running"})
                folders, files, recursive, kinds = scan_args(body)
                SC.update(state="scanning", images=0, videos=0, bytes=0, folder="", status="", note="", error="", items=[],
                          t0=time.time(), t1=0.0, cancel=threading.Event())
                threading.Thread(target=sc_run, args=(folders, files, recursive, kinds, bool(body.get("turbo"))), daemon=True).start()
                return self._json({"ok": True})
            if path == "/api/scanstatus":
                out = {k: SC[k] for k in ("state", "images", "videos", "bytes", "folder", "status", "note", "error")}
                out["elapsed"] = round((SC["t1"] or time.time()) - SC["t0"], 1) if SC["t0"] else 0
                if SC["state"] == "done":
                    out["items"] = SC["items"]
                    SC["items"] = []
                return self._json(out)
            if path == "/api/restore":
                if busy():
                    return self._json({"error": "wait for the current job to finish"})
                return self._json({"items": restore_run_list(body.get("id"))})
            if path == "/api/scancancel":
                SC["cancel"].set()
                return self._json({"ok": True})
            if path == "/api/start":
                if JOB["running"]:
                    return self._json({"error": "already running"})
                preset = body.get("preset", "balanced")
                if preset not in PRESETS:
                    return self._json({"error": "unknown preset"})
                outdir = (body.get("outdir") or "").strip()
                if outdir:
                    outdir = os.path.abspath(outdir)
                    try:
                        os.makedirs(outdir, exist_ok=True)
                        probe = os.path.join(outdir, ".squeezer_write_test")
                        open(probe, "w").close()
                        os.remove(probe)
                    except OSError as e:
                        return self._json({"error": "Can't use that output folder: %s" % e})
                vkey = body.get("vpreset", "gameplay")
                if vkey in VIDEO_PRESETS:
                    vp = VIDEO_PRESETS[vkey]
                else:
                    return self._json({"error": "unknown video preset"})
                o = body.get("opts") if isinstance(body.get("opts"), dict) else {}
                try:
                    OPT.update(protect=bool(o.get("protect", True)), min_img_kb=max(0, int(float(o.get("min_img_kb") or 0))),
                               skip_hevc=bool(o.get("skip_hevc")), min_vmbps=max(0.0, float(o.get("min_vmbps") or 0)),
                               meta=o.get("meta") if o.get("meta") in ("keep", "gps", "all") else "keep",
                               gpu=bool(o.get("gpu")) or o.get("vmode") == "gpu", after=o.get("after") if o.get("after") in ("sleep", "shutdown") else "none",
                               vmode=o.get("vmode") if o.get("vmode") in ("gpu", "cpu", "slow") else ("gpu" if o.get("gpu") else "cpu"),
                               effort=int(o.get("effort") or 5) if int(o.get("effort") or 5) in (2, 4, 5, 6) else 5,
                               workers=max(0, min(32, int(float(o.get("workers") or 0)))),
                               imgfmt=o.get("imgfmt") if o.get("imgfmt") in ("webp", "jpeg") else "webp",
                               vcodec=o.get("vcodec") if o.get("vcodec") in CODECS else "hevc",
                               maxside=o.get("maxside") if o.get("maxside") in MAX_SIDES else 0,
                               recycle=o.get("recycle") is True and o.get("replace") is not True,
                               replace=o.get("replace") is True, skip_efficient=o.get("skip_efficient") is True,
                               skip_test=o.get("skip_test") is True,
                               stop_after=max(0.0, min(1000.0, float(o.get("stop_after") or 0))))
                    ENC_METHOD[0] = OPT["effort"]
                except (TypeError, ValueError):
                    return self._json({"error": "One of the numbers in Options isn't valid."})
                JOB["gpu"] = {"vkey": vkey} if OPT["gpu"] else None
                JOB["gpu_broken"] = False
                JOB["vkey"] = vkey
                spec = video_spec(body.get("video"))
                JOB["vspec"] = spec
                OPT.update(height=spec["h"] if spec else 1080, fps=spec["fps"] if spec else 0)
                JOB["recycled"] = None
                if spec:  # detailed settings: name the copy after them
                    vp = (spec_label(spec), spec_suffix(spec), spec_label(spec))
                if OPT["gpu"]:
                    vp = (vp[0], vp[1] + "_gpu", vp[2] + " GPU")
                elif OPT["vmode"] == "slow":
                    vp = (vp[0], vp[1] + "_slow", vp[2] + " slow")
                if OPT["vcodec"] in ("h264", "av1"):
                    vp = (vp[0], vp[1] + "_" + OPT["vcodec"], vp[2] + {"h264": " H.264", "av1": " AV1"}[OPT["vcodec"]])
                JOB["outdir"] = outdir
                roots = body.get("roots") if isinstance(body.get("roots"), list) else []
                roots = [os.path.abspath(str(r)) for r in roots if str(r).strip()]
                OPT.update(roots=roots, copy_rest=o.get("copy_rest") is True)
                JOB["vpreset"] = vp
                RESERVED.clear()
                want = body.get("ids")
                if not isinstance(want, list):
                    return self._json({"error": "Nothing selected. Scan first."})
                want = {w for w in want if isinstance(w, int)}
                if not OPT["skip_test"]:  # "compress anyway": put back what the short test left alone
                    for i in want:
                        if i in ITEMS and ITEMS[i].pop("test_skip", False):
                            ITEMS[i].update(status="pending", msg="")
                            ITEMS[i].pop("copied", None)
                ids = [i for i, it in ITEMS.items() if i in want and it["status"] in ("pending", "cancelled")]
                # an output folder inside a chosen folder holds earlier results: don't compress those again
                if outdir and not any(_inside(r, outdir) for r in roots):
                    ids = [i for i in ids if not _inside(ITEMS[i]["path"], outdir)]
                if not ids:
                    return self._json({"error": "Nothing to compress. Scan first."})
                stems = {}
                for i in ids:
                    if ITEMS[i]["kind"] == "image":
                        k = os.path.splitext(ITEMS[i]["name"])[0].lower()
                        stems[k] = stems.get(k, 0) + 1
                for i in ids:  # same file name in several folders: matching old outputs also compares the picture
                    ITEMS[i]["dupstem"] = ITEMS[i]["kind"] == "image" and stems.get(os.path.splitext(ITEMS[i]["name"])[0].lower(), 0) > 1
                if not body.get("force"):
                    warn = disk_warning(ids, outdir, OPT["replace"])
                    if warn:
                        return self._json({"confirm": warn})
                JOB["pause"] = threading.Event()
                JOB["shutdown"] = False
                RUN_ID[0] += 1
                meta = {"id": RUN_ID[0], "started": time.time(), "finished": None,
                        "image_label": (preset + (" JPEG" if OPT["imgfmt"] == "jpeg" else "")) if any(ITEMS[i]["kind"] == "image" for i in ids) else "",
                        "video_label": (vp[0] if vp[0] == vp[2] else "%s (%s)" % (vp[2], vp[0])) if any(ITEMS[i]["kind"] == "video" for i in ids) else "",
                        "outdir": outdir or "next to each original", "rows": [ITEMS[i] for i in ids]}
                for i in ids:
                    ITEMS[i]["run"] = meta["id"]
                RUNS[meta["id"]] = meta
                settings = body.get("settings") if isinstance(body.get("settings"), dict) else {}
                meta["db_id"] = db_run_start(settings, len(ids))
                save_run_list(meta["db_id"], ids)
                JOB["log_from"] = last_line()
                LOG.info("run %s started: %d files, image preset %s, video preset %s, output %s", meta["id"], len(ids),
                         preset, vp[0], outdir or "next to originals")
                JOB["already"] = 0
                JOB.update(running=True, total=len(ids), cancel=threading.Event())
                JOB["results"] = []
                threading.Thread(target=run_job, args=(ids, preset, meta), daemon=True).start()
                return self._json({"total": len(ids)})
            if path == "/api/status":
                since = int(body.get("since", 0))
                with LOCK:
                    res = JOB["results"][since:]
                    done = len(JOB["results"])
                cur = ITEMS.get(JOB["cur"]) if JOB["cur"] is not None else None
                cur = {"id": cur["id"], "name": cur["name"], "pct": cur.get("pct", 0), "testing": bool(cur.get("testing")),
                       "seconds": max(0, time.time() - cur.get("started", time.time()))} if cur else None
                m = RUNS.get(RUN_ID[0])
                rep_path = m.get("html_path", "") if (m and not JOB["running"]) else ""
                return self._json({"running": JOB["running"], "total": JOB["total"], "done": done, "results": res,
                                   "cur": cur, "run": RUN_ID[0], "report": rep_path,
                                   "card": bool(JOB["gpu"]) and not JOB["gpu_broken"], "card_failed": bool(JOB.get("gpu_broken")),
                                   "already": JOB["already"], "paused": JOB["pause"].is_set(), "shutdown": JOB["shutdown"], "recycled": JOB.get("recycled")})
            if path == "/api/log":  # the lines of the current (or last) run
                start = JOB.get("log_from", 0)
                return self._json({"lines": [{"level": level, "text": text} for n, level, text in list(RECENT) if n > start]})
            if path == "/api/pause":
                if not JOB["running"]:
                    return self._json({"paused": False})
                if JOB["pause"].is_set():
                    JOB["pause"].clear()
                else:
                    JOB["pause"].set()
                LOG.info("run %s", "paused" if JOB["pause"].is_set() else "resumed")
                return self._json({"paused": JOB["pause"].is_set()})
            if path == "/api/abortshutdown":
                JOB["shutdown"] = False
                if os.name == "nt":
                    subprocess.run(["shutdown", "/a"], capture_output=True, creationflags=0x08000000)
                return self._json({"ok": True})
            if path == "/api/copies":
                if body.get("start") and copies.COPIES["state"] != "running":
                    with LOCK:
                        rows = [{"p": it["path"], "s": it["size"], "id": it["id"], "kind": it["kind"]} for it in ITEMS.values()]
                    if not rows:
                        return self._json({"error": "Scan your folders first."})
                    copies.start(rows, bool(body.get("exact", True)), bool(body.get("similar", True)))
                if body.get("cancel"):
                    copies.COPIES["cancel"].set()
                return self._json(copies.status())
            if path == "/api/copiesdelete":
                if JOB["running"]:
                    return self._json({"error": "wait for compression to finish"})
                return self._json({"results": copies.remove(body.get("remove") or [], bool(body.get("permanent")))})
            if path == "/api/thumb":
                it = ITEMS.get(body.get("id")) if isinstance(body.get("id"), int) else None
                side = 1600 if body.get("big") else 320
                return self._json({"src": file_thumb(it["path"], it["kind"], side) if it else ""})
            if path == "/api/mediaurl":
                it = ITEMS.get(body.get("id")) if isinstance(body.get("id"), int) else None
                if not it or not os.path.exists(it["path"]):
                    return self._json({"error": "That file is no longer there."})
                return self._json({"url": "/api/media?id=%d&k=%s" % (it["id"], media_key(self.token, it)),
                                   "name": it["name"], "kind": it["kind"],
                                   "format": probe_video(it["path"]).get("c", "") if it["kind"] == "video" else ""})
            if path == "/api/playable":
                it = ITEMS.get(body.get("id")) if isinstance(body.get("id"), int) else None
                action = body.get("action")
                if action == "cancel":
                    playable.clear()
                    return self._json({"ok": True})
                if not it or it["kind"] != "video" or not os.path.exists(it["path"]):
                    return self._json({"state": "failed", "error": "That file is no longer there."})
                return self._json(playable.start(it) if action == "start" else playable.status(it["id"]))
            if path == "/api/openfile":
                it = ITEMS.get(body.get("id")) if isinstance(body.get("id"), int) else None
                if not it or not os.path.exists(it["path"]):
                    return self._json({"error": "that file is no longer there"})
                err = open_path(it["path"])
                return self._json({"error": err} if err else {"ok": True})
            if path == "/api/ffinfo":
                ff = find_ffmpeg()
                out = {"path": ff, "handbrake": find_handbrake(), "version": ff_version(ff) if ff else "",
                       "x265": ("libx265" in ff_encoders(ff)) if ff else False}
                out["av1"] = bool(ff) and "libsvtav1" in ff_encoders(ff)
                # the PC has a card, but this FFmpeg (often one that came with other software) can't use it
                out["limited"] = bool(ff) and bool(shutil.which("nvidia-smi")) and "hevc_nvenc" not in ff_encoders(ff)
                if ff and body.get("gpu"):
                    out["gpu"] = ff_gpu_ok(ff)
                    out["limited"] = out["limited"] or ff_too_new(ff)
                out["fix"] = out["limited"] and ff_fixable()
                return self._json(out)
            if path == "/api/ffinstall":
                if FFINST["state"] != "running":
                    threading.Thread(target=ffinstall_run, daemon=True).start()
                    FFINST.update(state="running", msg="Starting...", pct=0, error="")
                return self._json({"ok": True})
            if path == "/api/ffsetpath":
                try:
                    return self._json({"ok": True, "path": ff_set_custom(body.get("path"))})
                except Exception as e:  # noqa
                    return self._json({"error": str(e)[:200]})
            if path == "/api/ffstatus":
                return self._json(dict(FFINST))
            if path == "/api/phonestatus":
                return self._json(phone.status())
            if path == "/api/phoneinstall":
                if phone.INSTALL["state"] != "running":
                    phone.INSTALL.update(state="running", pct=0, error="")
                    threading.Thread(target=phone.install_run, daemon=True).start()
                return self._json({"ok": True})
            if path == "/api/phoneinstallstatus":
                return self._json(dict(phone.INSTALL))
            if path == "/api/phoneqr":
                return self._json(phone.new_qr())
            if path == "/api/phonereset":
                return self._json(phone.reset())
            if path == "/api/phonepair":
                return self._json(phone.pair(body.get("address"), body.get("code")))
            if path == "/api/phoneconnect":
                return self._json(phone.connect(body.get("address")))
            if path == "/api/phonefolders":
                return self._json(phonefiles.folders(body.get("fresh") is True))
            if path == "/api/phonecover":
                return self._json(phonefiles.cover(body.get("path")))
            if path == "/api/phonescancancel":
                return self._json(phonefiles.cancel_scan())
            if path == "/api/phonecopy":
                return self._json(phonefiles.start_copy(body.get("folders"), body.get("dest")))
            if path == "/api/phonecopystatus":
                return self._json(phonefiles.status())
            if path == "/api/phonecopied":
                return self._json(phonefiles.copied())
            if path == "/api/phoneresume":
                return self._json(phonefiles.resume())
            if path == "/api/phonecancel":
                return self._json(phonefiles.cancel())
            if path == "/api/phonedismiss":
                return self._json(phonefiles.dismiss())
            if path == "/api/phonedelete":
                return self._json(phonefiles.start_delete(body.get("count")))
            if path == "/api/tally":
                return self._json(db_tally())
            if path == "/api/savings":
                if body.get("start"):
                    insights.start(body.get("h") if body.get("h") in HEIGHTS else 1080, body.get("fps") if body.get("fps") in (0, 30, 60) else 0)
                return self._json(insights.status())
            if path == "/api/special":
                return self._json(special_check(body.get("ids")))
            if path == "/api/qestart":
                if QE["state"] == "running":
                    return self._json({"error": "already running"})
                QE.update(state="running", text="Starting", done=0, total=0, error="", result=None)
                QE["cancel"] = threading.Event()
                threading.Thread(target=quick_est, args=(body,), daemon=True).start()
                return self._json({"ok": True})
            if path == "/api/qestatus":
                return self._json({"state": QE["state"], "text": QE["text"], "done": QE["done"], "total": QE["total"],
                                   "error": QE["error"], "result": QE["result"] if QE["state"] == "done" else None})
            if path == "/api/qecancel":
                QE["cancel"].set()
                return self._json({"ok": True})
            if path == "/api/listdir":
                try:
                    return self._json(list_dir(body.get("path")))
                except ValueError as e:
                    return self._json({"error": str(e)})
            if path == "/api/mkdir":
                try:
                    return self._json(make_dir(body.get("path"), body.get("name")))
                except (ValueError, OSError) as e:
                    return self._json({"error": str(e)})
            if path == "/api/settings":
                try:
                    return self._json({"settings": settings_save(body["set"]) if isinstance(body.get("set"), dict) else settings_load()})
                except Exception as e:  # noqa
                    return self._json({"error": "Couldn't save settings: %s" % e})
            if path == "/api/preview":
                with LOCK:
                    it = dict(ITEMS.get(body.get("id"), {})) if isinstance(body.get("id"), int) else {}
                if not it:
                    return self._json({"error": "Pick a file first."})
                if not PV_LOCK.acquire(blocking=False):
                    return self._json({"error": "A preview is already being made."})
                try:
                    if it["kind"] == "image":
                        pr = body.get("preset") if body.get("preset") in PRESETS else "balanced"
                        side = body.get("maxside") if body.get("maxside") in MAX_SIDES else 0
                        return self._json(preview_image(it, pr, "jpeg" if body.get("imgfmt") == "jpeg" else "webp", side))
                    vk = body.get("vpreset") if body.get("vpreset") in FF_PRESETS else "balanced"
                    vm = body.get("vmode") if body.get("vmode") in ("gpu", "cpu", "slow") else "cpu"
                    codec = body.get("vcodec") if body.get("vcodec") in CODECS else "hevc"
                    return self._json(preview_video(it, video_spec(body.get("video")) or vk, vm, codec))
                except Exception as e:  # noqa
                    LOG.warning("preview failed: %s", e, exc_info=True)
                    return self._json({"error": str(e)[:400]})
                finally:
                    PV_LOCK.release()
            if path == "/api/reveal":
                p = str(body.get("path") or "")
                if p and os.path.exists(p):
                    d = p if os.path.isdir(p) else os.path.dirname(p)
                    if os.name == "nt":
                        os.startfile(d)  # noqa
                    return self._json({"path": d})
                return self._json({"error": "That folder no longer exists."})
            if path == "/api/cancel":
                JOB["cancel"].set()
                return self._json({"ok": True})
            if path == "/api/allowdelete":
                JOB["allow_delete"] = bool(body.get("on"))
                return self._json({"ok": True})
            if path == "/api/deletestatus":
                return self._json(dict(DELETING))
            if path == "/api/delete":
                if not JOB["allow_delete"]:
                    return self._json({"error": "Deleting originals is switched off (tick the checkbox first)."})
                if JOB["running"]:
                    return self._json({"error": "wait for compression to finish"})
                if DELETING["running"]:
                    return self._json({"error": "already moving originals"})
                res = delete_originals(body.get("ids", []), bool(body.get("permanent")))
                for rid in {ITEMS[x["id"]].get("run") for x in res if x["ok"] and x["id"] in ITEMS}:
                    if rid in RUNS:
                        write_report(RUNS[rid])  # keep the report's "original deleted" column up to date
                return self._json({"results": res})
            if path == "/api/lastrun":
                return self._json({"run": db_last_unfinished()})
            if path == "/api/dismissrun":
                db_dismiss(int(body.get("id", 0)))
                return self._json({"ok": True})
        except Exception as e:  # noqa
            LOG.exception("API %s failed", path)
            return self._json({"error": "%s (details in logs/squeezer.log)" % str(e)[:200]}, 500)
        self._json({"error": "unknown endpoint"}, 404)


def busy():
    """Work that closing the app would cut off."""
    return JOB["running"] or phonefiles.busy() or DELETING["running"]


def may_close():
    """Asked when the app's own window is closed: confirm if something is still running."""
    if not busy():
        return True
    if os.name == "nt":
        import ctypes

        yes_no_warning, yes = 0x4 | 0x30 | 0x100, 6
        if ctypes.windll.user32.MessageBoxW(0, "Work is still running. Close anyway?", APP_TITLE, yes_no_warning) != yes:
            return False
    JOB["cancel"].set()
    time.sleep(1.5)  # give the running tool a moment to stop
    return True


def watchdog():
    while True:
        time.sleep(15)
        if not busy() and phonefiles.SCAN["state"] != "scanning" and time.time() - LAST_SEEN[0] > 300:
            os._exit(0)


def main():
    H.token = "dev" if DEV else secrets.token_urlsafe(16)
    srv = ThreadingHTTPServer(("127.0.0.1", 8765 if DEV else 0), H)
    H.port = srv.server_address[1]
    playable.clear()  # a copy left behind by a closed window
    url = "http://127.0.0.1:%d/" % H.port
    LOG.info("=== Convenient Compressor %s starting: Python %s, %s, port %d", VERSION, sys.version.split()[0], platform.platform(), H.port)
    db()
    LOG.info("state database: %s (%s)", DB_PATH, "saved on disk" if _DB["persistent"] else "MEMORY ONLY: " + _DB["error"])
    print("Convenient Compressor", VERSION, "- running at", url)
    print("Log file:", LOG_PATH)
    if not DEV:
        print("Your browser should open by itself. Close this window (or press Ctrl+C) to quit.")
    if DEV:
        print("DEV mode: the interface runs from 'npm run dev' in the frontend folder (it talks to this server on port 8765).")
    else:
        threading.Thread(target=watchdog, daemon=True).start()
        if WINDOW[0]:  # own window instead of the browser (needs: pip install pywebview).
            try:
                import webview  # noqa
            except Exception as e:  # noqa
                print("--window needs pywebview (pip install pywebview). Using the browser instead.", e)
                webview = None
            if webview:
                threading.Thread(target=srv.serve_forever, daemon=True).start()
                try:
                    window = webview.create_window(APP_TITLE, url, width=1180, height=860, min_size=(900, 640))
                    window.events.closing += may_close
                    window.events.loaded += lambda: LOG.info("window loaded")
                    webview.start()
                    return
                except Exception as e:  # noqa
                    LOG.warning("window failed: %s", e)
                    open_ui(url)
                    threading.Event().wait()
                    return
        threading.Timer(0.6, lambda: open_ui(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
