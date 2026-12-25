"""The local web server, API endpoints and start-up (main)."""
import base64
import csv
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
from .classic_ui import PAGE
from urllib.parse import parse_qs, unquote, urlparse
from .bench import BENCH, bench_pick, bench_run
from .core import APP_DIR, Cancelled, BASE_DIR, DATA_DIR, DEFAULT_PROFILES, ENC_METHOD, EXTS, HB_CUSTOM, ITEMS, Image, JOB, LAST_SEEN, LOCK, LOG, NEXT_ID, OPT, PRESETS, REPORT_DIR, RESERVED, RUNS, RUN_ID, SKIP_DIRS, VERSION, VIDEO_EXTS, VIDEO_PRESETS
from .debug import debug_info
from .delete import delete_originals
from .desktop import open_ui, run_picker
from .dups import DUP, dup_delete, dup_open, dup_run, open_path
from .estimate import QE, RS, est_run, quick_est, rs_run, rs_status
from .special import special_check
from .ffmpeg import CODECS, FFINST, FF_PRESETS, NOWIN, error_tail, spec_label, spec_suffix, video_spec, encode_ff, ff_encoders, ff_gpu_ok, ff_set_custom, ff_version, ffinstall_run, find_ffmpeg
from .images import MAX_SIDES, limit_size, find_handbrake, install_handbrake, run_ladder, run_ladder_jpeg, scan_all, to_working
from .probe import probe_video
from .profiles import disk_warning, profiles_load, profiles_save
from .reports import report_csv_text, report_html, run_job, write_report
from .selftest import selftest
from .state import DB_PATH, LOG_DIR, LOG_PATH, _DB, db, db_counts, db_dismiss, db_last_unfinished, db_run_start


MIME = {".webp": "image/webp", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".bmp": "image/bmp"}


def ps_dialog(kind):
    """Windows-only fallback when tkinter is missing: native dialogs through PowerShell.
    kind: 'folder' | 'image' | 'video'. Returns a list of paths (maybe empty), or None if it can't run."""
    if os.name != "nt":
        return None
    pre = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Add-Type -AssemblyName System.Windows.Forms; " \
          "$o=New-Object System.Windows.Forms.Form; $o.TopMost=$true; "
    if kind == "folder":
        script = pre + "$d=New-Object System.Windows.Forms.FolderBrowserDialog; $d.Description='Choose a folder'; " \
                       "if($d.ShowDialog($o) -eq 'OK'){ Write-Output $d.SelectedPath }"
    else:
        flt = ("Videos|*.mp4;*.mov;*.mkv;*.avi;*.wmv;*.m4v;*.webm;*.ts;*.mts;*.m2ts;*.flv|All files|*.*" if kind == "video"
               else "Images|*.png;*.jpg;*.jpeg;*.bmp;*.tif;*.tiff|All files|*.*")
        script = pre + "$d=New-Object System.Windows.Forms.OpenFileDialog; $d.Multiselect=$true; $d.Title='Choose files'; " \
                       "$d.Filter='%s'; if($d.ShowDialog($o) -eq 'OK'){ $d.FileNames | ForEach-Object { Write-Output $_ } }" % flt
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-STA", "-ExecutionPolicy", "Bypass", "-Command", script],
                           capture_output=True, timeout=900)
    except Exception:
        return None
    if r.returncode != 0:
        return None
    return [x.strip() for x in r.stdout.decode("utf-8-sig", "replace").splitlines() if x.strip()]


def web_root():
    """Folder with the built React interface (index.html inside), or '' when there is none."""
    for base in (APP_DIR, getattr(sys, "_MEIPASS", None)):
        if base:
            for sub in (os.path.join("frontend", "dist"), "web"):
                p = os.path.join(base, sub)
                if os.path.isfile(os.path.join(p, "index.html")):
                    return p
    return ""


CLASSIC = ["--classic" in sys.argv or bool(os.environ.get("CC_CLASSIC"))]
WINDOW = ["--window" in sys.argv or bool(os.environ.get("CC_WINDOW"))]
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
SETTINGS_KEYS = {"outdir": str, "outMode": str, "preset": str, "vsize": str, "vspeed": str, "imgfmt": str, "vcodec": str, "protect": bool,
                 "vres": int, "vfps": int, "vq": int, "vaudio": str, "maxside": int}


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


def history_rows():
    path = os.path.join(REPORT_DIR, "history.csv")
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
    except OSError:
        return []
    return rows[-60:][::-1]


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

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, b"forbidden", "text/plain")
        u = urlparse(self.path)
        root = web_root()
        if u.path == "/classic" or (u.path == "/" and (not root or CLASSIC[0])):
            html = PAGE.replace("__TOKEN__", self.token).encode("utf-8")
            return self._send(200, html, "text/html; charset=utf-8")
        if u.path == "/" and root:
            try:
                with open(os.path.join(root, "index.html"), "rb") as f:
                    page = f.read().decode("utf-8")
                inject = '<script>window.__CC_TOKEN__="%s";</script>' % self.token
                page = page.replace("</head>", inject + "</head>", 1) if "</head>" in page else inject + page
                return self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
            except OSError:
                return self._send(500, b"could not read the interface files", "text/plain")
        if u.path in ("/report", "/report.csv"):
            q = parse_qs(u.query)
            if q.get("t", [""])[0] != self.token:
                return self._send(403, b"forbidden", "text/plain")
            try:
                meta = RUNS[int(q.get("run", [RUN_ID[0]])[0])]
            except Exception:
                return self._send(404, b"no report yet", "text/plain")
            if u.path == "/report":
                return self._send(200, report_html(meta).encode("utf-8"), "text/html; charset=utf-8")
            return self._send(200, report_csv_text(meta).encode("utf-8-sig"), "text/csv; charset=utf-8",
                              {"Content-Disposition": 'attachment; filename="ShotSqueezer-report.csv"'})
        if u.path == "/favicon.ico":
            return self._send(204, b"", "image/x-icon")
        if u.path == "/img":
            q = parse_qs(u.query)
            if q.get("t", [""])[0] != self.token:
                return self._send(403, b"forbidden", "text/plain")
            try:
                it = ITEMS[int(q["id"][0])]
                p = it["path"] if q.get("w", ["new"])[0] == "orig" else it.get("new_path")
                if not p or not os.path.isfile(p):
                    raise KeyError
                ext = os.path.splitext(p)[1].lower()
                if ext in MIME:
                    with open(p, "rb") as f:
                        data = f.read()
                    return self._send(200, data, MIME[ext])
                with Image.open(p) as im:
                    buf = io.BytesIO()
                    to_working(im).save(buf, "PNG")
                return self._send(200, buf.getvalue(), "image/png")
            except Exception:
                return self._send(404, b"not found", "text/plain")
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
            if path == "/api/pick":
                try:
                    rc, txt = run_picker("--pick")
                except Exception as e:  # noqa
                    return self._json({"error": "folder dialog failed: %s" % e})
                if rc == 2:
                    got = ps_dialog("folder")
                    if got is None:
                        return self._json({"error": "No folder dialog available - paste the folder path instead."})
                    return self._json({"path": got[0] if got else ""})
                return self._json({"path": txt.strip()})
            if path == "/api/pickfiles":
                try:
                    rc, txt = run_picker("--pickfiles", "video" if body.get("kind") == "video" else "image")
                except Exception as e:  # noqa
                    return self._json({"error": "file dialog failed: %s" % e})
                if rc == 2:
                    got = ps_dialog("video" if body.get("kind") == "video" else "image")
                    if got is None:
                        return self._json({"error": "No file dialog available - paste the file path instead."})
                    return self._json({"paths": got})
                lines = txt.splitlines()
                return self._json({"paths": [x.strip() for x in lines if x.strip()]})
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
                if vkey == "custom":
                    cname = (body.get("vcustom") or "").strip()
                    if not cname or cname.startswith("-") or len(cname) > 80:
                        return self._json({"error": "Type the exact name of a HandBrake preset (for example: Fast 720p30)."})
                    vp = (cname, "_hb", cname)
                elif vkey in VIDEO_PRESETS:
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
                               recycle=o.get("recycle") is True)
                    ENC_METHOD[0] = OPT["effort"]
                except (TypeError, ValueError):
                    return self._json({"error": "One of the numbers in Options isn't valid."})
                JOB["gpu"] = {"vkey": vkey} if OPT["gpu"] else None
                JOB["gpu_broken"] = False
                JOB["vkey"] = vkey
                spec = video_spec(body.get("video")) if vkey != "custom" else None
                JOB["vspec"] = spec
                JOB["recycled"] = None
                if spec:  # detailed settings: name the copy after them
                    vp = (spec_label(spec), spec_suffix(spec), spec_label(spec))
                if OPT["gpu"]:
                    vp = (vp[0], vp[1] + "_gpu", vp[2] + " GPU")
                elif OPT["vmode"] == "slow" and vkey != "custom":
                    vp = (vp[0], vp[1] + "_slow", vp[2] + " slow")
                if OPT["vcodec"] in ("h264", "av1") and vkey != "custom":
                    vp = (vp[0], vp[1] + "_" + OPT["vcodec"], vp[2] + {"h264": " H.264", "av1": " AV1"}[OPT["vcodec"]])
                JOB["outdir"] = outdir
                JOB["vpreset"] = vp
                RESERVED.clear()
                want = body.get("ids")
                if not isinstance(want, list):
                    return self._json({"error": "Nothing selected. Scan first."})
                want = {w for w in want if isinstance(w, int)}
                ids = [i for i, it in ITEMS.items() if i in want and it["status"] in ("pending", "cancelled")]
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
                    warn = disk_warning(ids, outdir)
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
                cur = {"id": cur["id"], "name": cur["name"], "pct": cur.get("pct", 0)} if cur else None
                m = RUNS.get(RUN_ID[0])
                rep_path = m.get("html_path", "") if (m and not JOB["running"]) else ""
                return self._json({"running": JOB["running"], "total": JOB["total"], "done": done, "results": res,
                                   "cur": cur, "run": RUN_ID[0], "report": rep_path,
                                   "already": JOB["already"], "paused": JOB["pause"].is_set(), "shutdown": JOB["shutdown"], "recycled": JOB.get("recycled")})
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
            if path == "/api/profiles":
                saved = profiles_load()
                merged = dict(DEFAULT_PROFILES)
                merged.update({k: v for k, v in saved.items() if isinstance(v, dict)})
                return self._json({"profiles": merged, "builtin": list(DEFAULT_PROFILES), "saved": list(saved)})
            if path == "/api/profilesave":
                name = str(body.get("name") or "").strip()[:60]
                st_ = body.get("settings")
                if not name or not isinstance(st_, dict) or len(json.dumps(st_)) > 2000000:
                    return self._json({"error": "Give the profile a name."})
                data = profiles_load()
                data[name] = st_
                profiles_save(data)
                return self._json({"ok": True})
            if path == "/api/profiledelete":
                data = profiles_load()
                data.pop(str(body.get("name") or ""), None)
                profiles_save(data)
                return self._json({"ok": True})
            if path == "/api/benchstart":
                if JOB["running"]:
                    return self._json({"error": "Wait for the compression to finish first - it would distort the timings."})
                if BENCH["state"] == "running":
                    return self._json({"error": "A benchmark is already running."})
                BENCH.update(state="running", text="starting", done=0, total=0, error="", result=None)
                BENCH["cancel"] = threading.Event()
                threading.Thread(target=bench_run, args=(body,), daemon=True).start()
                return self._json({"ok": True})
            if path == "/api/benchstatus":
                b = BENCH
                return self._json({"state": b["state"], "text": b["text"], "done": b["done"], "total": b["total"],
                                   "error": b["error"], "result": b["result"] if b["state"] == "done" else None})
            if path == "/api/benchcancel":
                BENCH["cancel"].set()
                return self._json({"ok": True})
            if path == "/api/benchpick":
                files, found = bench_pick(str(body.get("folder") or ""), body.get("kind") or "image", 4)
                return self._json({"files": files, "found": found})
            if path == "/api/dscan":
                if DUP["state"] == "running":
                    return self._json({"error": "already running"})
                if body.get("fromitems"):
                    with LOCK:
                        rows = [{"p": it["path"], "s": it["size"]} for it in ITEMS.values()]
                    if not rows:
                        return self._json({"error": "Scan your folders first."})
                else:
                    if RS["state"] != "done":
                        return self._json({"error": "Scan first."})
                    rows = list(RS["rows"])
                DUP.update(state="running", stage=1, done=0, total=0, bytes=0, sets=0, groups=[], error="", t0=time.time(), t1=0.0)
                DUP["cancel"] = threading.Event()
                threading.Thread(target=dup_run, args=(rows,), daemon=True).start()
                return self._json({"ok": True, "v": 2})
            if path == "/api/dstatus":
                d = DUP
                elapsed = round((d["t1"] or time.time()) - d["t0"], 1) if d["t0"] else 0
                return self._json({"state": d["state"], "phase": d["phase"], "done": d["done"], "total": d["total"],
                                   "error": d["error"], "wasted": d["wasted"], "files": d["files"],
                                   "stage": d["stage"], "bytes": d["bytes"], "sets": d["sets"], "elapsed": elapsed,
                                   "ngroups": len(d["groups"]),
                                   "groups": d["groups"][:300] if d["state"] == "done" else []})
            if path == "/api/dcancel":
                DUP["cancel"].set()
                return self._json({"ok": True})
            if path == "/api/ddelete":
                if JOB["running"]:
                    return self._json({"error": "wait for compression to finish"})
                return self._json({"results": dup_delete(body.get("remove") or [], bool(body.get("permanent")))})
            if path == "/api/dopen":
                err = dup_open(body.get("group"), body.get("idx"))
                return self._json({"error": err} if err else {"ok": True})
            if path == "/api/openfile":
                it = ITEMS.get(body.get("id")) if isinstance(body.get("id"), int) else None
                if not it or not os.path.exists(it["path"]):
                    return self._json({"error": "that file is no longer there"})
                err = open_path(it["path"])
                return self._json({"error": err} if err else {"ok": True})
            if path == "/api/openreports":
                os.makedirs(REPORT_DIR, exist_ok=True)
                if os.name == "nt":
                    os.startfile(REPORT_DIR)  # noqa
                return self._json({"path": REPORT_DIR})
            if path == "/api/installhb":
                try:
                    return self._json({"path": install_handbrake()})
                except Exception as e:  # noqa
                    return self._json({"error": "Could not download HandBrakeCLI: %s\nGet it manually from handbrake.fr (Downloads > Command line) and put HandBrakeCLI.exe next to this program." % e})
            if path == "/api/ffinfo":
                ff = find_ffmpeg()
                out = {"path": ff, "handbrake": find_handbrake(), "version": ff_version(ff) if ff else "",
                       "x265": ("libx265" in ff_encoders(ff)) if ff else False}
                out["av1"] = bool(ff) and "libsvtav1" in ff_encoders(ff)
                if ff and body.get("gpu"):
                    out["gpu"] = ff_gpu_ok(ff)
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
            if path == "/api/settings":
                try:
                    return self._json({"settings": settings_save(body["set"]) if isinstance(body.get("set"), dict) else settings_load()})
                except Exception as e:  # noqa
                    return self._json({"error": "Couldn't save settings: %s" % e})
            if path == "/api/history":
                return self._json({"rows": history_rows(), "counts": db_counts()})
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
            if path == "/api/handbrake":
                if body.get("path") is not None:
                    HB_CUSTOM[0] = str(body["path"]).strip().strip('"')
                return self._json({"path": find_handbrake()})
            if path == "/api/cancel":
                JOB["cancel"].set()
                return self._json({"ok": True})
            if path == "/api/allowdelete":
                JOB["allow_delete"] = bool(body.get("on"))
                return self._json({"ok": True})
            if path == "/api/delete":
                if not JOB["allow_delete"]:
                    return self._json({"error": "Deleting originals is switched off (tick the checkbox first)."})
                if JOB["running"]:
                    return self._json({"error": "wait for compression to finish"})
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
            if path == "/api/rscan":
                if RS["state"] == "scanning":
                    return self._json({"error": "a scan is already running"})
                folders = [str(x).strip().strip('"') for x in body.get("folders", []) if str(x).strip()]
                if not folders:
                    return self._json({"error": "Add a folder first."})
                rec = bool(body.get("recursive", True))
                RS.update(state="scanning", phase="Listing files...", found=0, done=0, total=0, rows=[], folders=folders,
                          outdir=str(body.get("outdir") or "").strip().strip('"'), cancel=threading.Event())
                RS["est"].update(state="idle", result=None, error="")
                LOG.info("report scan started: %s (subfolders=%s)", folders, rec)
                threading.Thread(target=rs_run, args=(folders, rec, RS["outdir"]), daemon=True).start()
                return self._json({"ok": True})
            if path == "/api/rstatus":
                return self._json(rs_status())
            if path == "/api/rdata":
                return self._json({"rows": RS["rows"], "folders": RS["folders"], "outdir": RS["outdir"]})
            if path == "/api/rcancel":
                RS["cancel"].set()
                return self._json({"ok": True})
            if path == "/api/restimate":
                if RS["state"] != "done":
                    return self._json({"error": "Scan first."})
                if RS["est"]["state"] == "running":
                    return self._json({"error": "an estimate is already running"})
                RS["est"].update(state="running", done=0, total=0, msg="starting...", error="", result=None, cancel=threading.Event())
                params = {"sample": body.get("sample", 40), "images": bool(body.get("images", True)),
                          "videos": bool(body.get("videos", True)), "vtest": bool(body.get("vtest")),
                          "vpresets": [str(k) for k in body.get("vpresets", [])]}
                LOG.info("estimate started: %s", params)
                threading.Thread(target=est_run, args=(params,), daemon=True).start()
                return self._json({"ok": True})
            if path == "/api/ecancel":
                RS["est"]["cancel"].set()
                return self._json({"ok": True})
            if path == "/api/debug":
                return self._json(debug_info())
            if path == "/api/selftest":
                return self._json({"checks": selftest()})
            if path == "/api/clientlog":
                LOG.error("browser error: %s | %s", str(body.get("msg"))[:500], str(body.get("stack"))[:1500])
                return self._json({"ok": True})
            if path == "/api/openlogs":
                os.makedirs(LOG_DIR, exist_ok=True)
                if os.name == "nt":
                    os.startfile(LOG_DIR)  # noqa
                return self._json({"path": LOG_DIR})
            if path == "/api/quit":
                self._json({"ok": True})
                threading.Timer(0.3, lambda: os._exit(0)).start()
                return
        except Exception as e:  # noqa
            LOG.exception("API %s failed", path)
            return self._json({"error": "%s (details in logs/squeezer.log)" % str(e)[:200]}, 500)
        self._json({"error": "unknown endpoint"}, 404)


def watchdog():
    while True:
        time.sleep(15)
        if not JOB["running"] and time.time() - LAST_SEEN[0] > 300:
            os._exit(0)


def main():
    H.token = "dev" if DEV else secrets.token_urlsafe(16)
    srv = ThreadingHTTPServer(("127.0.0.1", 8765 if DEV else 0), H)
    H.port = srv.server_address[1]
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
                    webview.create_window("Convenient Compressor", url, width=1180, height=860, min_size=(900, 640))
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
