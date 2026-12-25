"""'How much will I save' estimates and the Report tab scan."""
import io
import os
import random
import shutil
import stat as _stat
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from .core import BASE_DIR, Cancelled, EXTS, ITEMS, Image, LOCK, LOG, OPT, OUT_SUFFIX_RE, PRESETS, SKIP_DIRS, VIDEO_EXTS, VIDEO_PRESETS
from .ffmpeg import CODECS, FF_PRESETS, encode_ff, error_tail, ff_duration, find_ffmpeg, video_spec
from .images import JPEG_LADDER, MAX_SIDES, limit_size, find_handbrake, img_protect, psnr, to_working
from .probe import probe_video
from .state import already_done, fkey


# ---- quick "how much would I save" estimate for the simple screen
QE = {"state": "idle", "text": "", "done": 0, "total": 0, "error": "", "result": None, "cancel": threading.Event()}
VIDEO_GUESS_MBPS = {"gameplay": 0.8, "balanced": 4.0, "high": 8.0, "keep4k": 14.0}


def quick_est(params):
    q = QE
    cancel = q["cancel"]
    try:
        preset = params.get("preset") if params.get("preset") in PRESETS else "balanced"
        vkey = params.get("vpreset") if params.get("vpreset") in FF_PRESETS else "balanced"
        vmode = params.get("vmode") if params.get("vmode") in ("gpu", "cpu", "slow") else "cpu"
        vcodec = params.get("vcodec") if params.get("vcodec") in CODECS else "hevc"
        spec = video_spec(params.get("video"))
        maxside = params.get("maxside") if params.get("maxside") in MAX_SIDES else 0
        imgfmt = params.get("imgfmt") if params.get("imgfmt") in ("webp", "jpeg") else "webp"
        want = {i for i in (params.get("ids") or []) if isinstance(i, int)}
        with LOCK:
            its = [dict(ITEMS[i]) for i in want if i in ITEMS]
        imgs = sorted([x for x in its if x["kind"] == "image"], key=lambda x: x["size"])
        vids = sorted([x for x in its if x["kind"] == "video"], key=lambda x: x["size"])
        picks = []
        if imgs:
            n = min(len(imgs), 6)
            picks = [imgs[int((i + 0.5) / n * len(imgs))] for i in range(n)]
        ff = find_ffmpeg() if vids else ""
        q["total"] = len(picks) + (1 if vids else 0)
        q["done"] = 0
        res = {"images": None, "videos": None}
        if picks:
            q["text"] = "Trying your photos"

            def one(x):
                if cancel.is_set():
                    raise Cancelled()
                try:
                    r = est_image_one(x["path"], x["size"], preset, imgfmt, maxside)
                except Exception as e:  # noqa
                    LOG.info("quick estimate skipped %s: %s", x["path"], e)
                    r = None
                q["done"] += 1
                return x, r

            t0 = time.perf_counter()
            with ThreadPoolExecutor(max_workers=max(1, min(4, os.cpu_count() or 2))) as ex:
                got = [g for g in ex.map(one, picks) if g[1]]
            per_photo = (time.perf_counter() - t0) / len(got) if got else None
            so = sum(x["size"] for x, _ in got)
            sa = sum(r[0] for _, r in got)
            ratio = min(1.0, sa / so) if so else 1.0
            tot = sum(x["size"] for x in imgs)
            res["images"] = {"n": len(imgs), "bytes": tot, "after": int(tot * ratio), "ratio": ratio, "sampled": len(got),
                             "seconds": int((per_photo if per_photo is not None else 0.3) * len(imgs))}
        if vids:
            q["text"] = "Trying a short piece of a video"
            tot = sum(x["size"] for x in vids)
            ratio, how, seconds, problem = None, "guess", None, ""
            middle = len(vids) // 2
            dur, mid = 0, vids[middle]
            # the middle file first; if it can't be tried, two others
            for mid in [vids[middle], vids[-1], vids[0]][:min(3, len(vids))]:
                if cancel.is_set():
                    raise Cancelled()
                info = probe_video(mid["path"])
                dur = info.get("d") or (ff_duration(ff, mid["path"]) if ff else 0)
                if not ff or not dur:
                    problem = "Couldn't read the length of %s" % mid["name"] if ff else "FFmpeg isn't installed"
                    continue
                info["d"] = dur
                secs = max(1, int(min(10 if vmode == "gpu" else 4, dur)))
                d = tempfile.mkdtemp(prefix="bench_", dir=BASE_DIR)
                try:
                    out = os.path.join(d, "q.mp4")
                    for m in ([vmode, "cpu"] if vmode == "gpu" else ["cpu"]):
                        t0 = time.perf_counter()
                        rc, errs, _n = encode_ff(ff, {}, mid["path"], out, spec or vkey, m, info, cancel, secs=secs, codec=vcodec)
                        if rc == 0 and os.path.isfile(out):
                            break
                    if rc == 0 and os.path.isfile(out):
                        part = mid["size"] * min(secs, dur) / float(dur)
                        ratio, how = min(1.0, os.path.getsize(out) / part), "test"
                        # time taken for this piece, scaled up to all the video data: a rough guide only
                        seconds = int((time.perf_counter() - t0) * tot / part)
                        problem = ""
                        break
                    problem = error_tail(errs) or "FFmpeg stopped with code %s" % rc
                    LOG.warning("estimate encode failed for %s: %s", mid["path"], errs[-8:])
                finally:
                    shutil.rmtree(d, ignore_errors=True)
            if ratio is None:
                mbps = mid["size"] * 8 / dur / 1e6 if dur else 0
                tgt = VIDEO_GUESS_MBPS.get(vkey, 4.0)
                ratio = min(1.0, tgt / mbps) if mbps else 0.3
                # no test possible: assume a typical 10 Mbit/s source and a typical encoding speed
                speed = {"gpu": 5.0, "cpu": 1.0, "slow": 0.4}[vmode]
                seconds = int(tot * 8 / 10e6 / speed)
            q["done"] += 1
            res["videos"] = {"n": len(vids), "bytes": tot, "after": int(tot * ratio), "ratio": ratio, "how": how, "seconds": seconds, "error": problem}
        q["result"] = res
        q["state"] = "done"
    except Cancelled:
        q["state"] = "cancelled"
    except Exception as e:  # noqa
        LOG.warning("quick estimate failed: %s", e, exc_info=True)
        q["error"] = str(e)[:200]
        q["state"] = "error"


RS = {"state": "idle", "phase": "", "found": 0, "done": 0, "error": "", "rows": [], "folders": [], "outdir": "",
      "cancel": threading.Event(),
      "est": {"state": "idle", "done": 0, "total": 0, "msg": "", "error": "", "result": None, "cancel": threading.Event()}}
VIDEO_SUFFIXES = tuple(b + e + c for c in ("", "_h264", "_av1") for e in ("", "_gpu", "_slow")
                       for b in ("_480p", "_720p", "_1080p", "_1080p_hq", "_1440p", "_1440p_hq", "_2160p", "_2160p_hq",
                                 "_720p_hq", "_480p_hq", "_full", "_full_hq", "_4k_hevc", "_hb"))


def rs_row(p, size, mns, outdir):
    ext = os.path.splitext(p)[1].lower()
    stem = os.path.splitext(os.path.basename(p))[0].lower()
    is_video = ext in VIDEO_EXTS
    row = {"p": p, "s": size, "m": int(mns // 1000000000), "k": "v" if is_video else "i", "e": ext, "st": "todo"}
    if is_video:
        info = probe_video(p)
        for k in ("w", "h", "c", "d", "f"):
            if info.get(k):
                row[k] = info[k]
        if info.get("hdr"):
            row["pr"] = info["hdr"]
        if row.get("d"):
            row["b"] = int(size * 8 / row["d"])
        if OUT_SUFFIX_RE.search(stem):
            row["st"] = "out"
            return row
    else:
        try:
            with Image.open(p) as im:
                row["w"], row["h"], row["c"], row["x"] = im.size[0], im.size[1], im.format or "", im.mode
                why = img_protect(im.info)
                if why:
                    row["pr"] = why.split(" - ")[0]
        except Exception:
            row["c"] = "unreadable"
        if ext == ".webp":
            row["st"] = "out"
            return row
    item = {"path": p, "size": size}
    res = None
    if is_video:
        for i, sfx in enumerate(VIDEO_SUFFIXES):
            res = already_done(item, sfx, ".mp4", None, outdir, check_db=(i == 0))
            if res:
                break
    else:
        res = already_done(item, "", ".webp", None, outdir)
    if res and res["status"] == "done":
        row["st"], row["ns"] = "done", res["new_size"]
    elif res and res["status"] == "kept":
        row["st"] = "kept"
    return row


def rs_run(folders, recursive, outdir):
    st = RS
    try:
        st.update(state="scanning", phase="Listing files...", found=0, done=0, error="", rows=[])
        found, seen = [], set()
        for f in folders:
            f = os.path.abspath(f)
            if not os.path.isdir(f):
                continue
            walker = os.walk(f) if recursive else [(f, [], os.listdir(f))]
            for root, dirs, names in walker:
                if st["cancel"].is_set():
                    raise Cancelled()
                dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in SKIP_DIRS]
                for fn in names:
                    ext = os.path.splitext(fn)[1].lower()
                    if fn.startswith(".") or (ext not in EXTS and ext not in VIDEO_EXTS and ext != ".webp"):
                        continue
                    p = os.path.join(root, fn)
                    k = fkey(p)
                    if k in seen:
                        continue
                    try:
                        s = os.stat(p)
                    except OSError:
                        continue
                    if not _stat.S_ISREG(s.st_mode):
                        continue
                    seen.add(k)
                    found.append((p, s.st_size, s.st_mtime_ns))
                st["found"] = len(found)
        st["phase"] = "Reading details..."
        st["total"] = len(found)

        def work(a):
            if st["cancel"].is_set():
                return None
            try:
                r = rs_row(a[0], a[1], a[2], outdir)
            except Exception as e:  # noqa
                LOG.warning("report: could not read %s: %s", a[0], e)
                r = {"p": a[0], "s": a[1], "m": int(a[2] // 1000000000), "k": "i", "e": os.path.splitext(a[0])[1].lower(),
                     "st": "todo", "c": "unreadable"}
            with LOCK:
                st["done"] += 1
            return r

        with ThreadPoolExecutor(max_workers=4) as ex:
            rows = list(ex.map(work, found))
        if st["cancel"].is_set():
            raise Cancelled()
        rows = [r for r in rows if r]
        rows.sort(key=lambda r: r["p"].lower())
        st["rows"] = rows
        st["state"] = "done"
        LOG.info("report scan finished: %d files in %s", len(rows), folders)
    except Cancelled:
        st["state"] = "cancelled"
    except Exception as e:  # noqa
        LOG.exception("report scan failed")
        st.update(state="error", error="%s (details in logs/squeezer.log)" % str(e)[:200])


EST_IMAGE_PRESETS = ["balanced", "high", "archive", "max"]
# rough typical output of each HandBrake preset: (Mbit/s at the preset's own size, width, height, fps)
VIDEO_REF = {"gameplay": (1.6, 854, 480, 30), "balanced": (6.0, 1920, 1080, 30),
             "high": (10.0, 1920, 1080, 30), "keep4k": (18.0, 3840, 2160, 60)}


def est_image_one(path, orig_size, preset, fmt="webp", maxside=0):
    cfg = PRESETS[preset]
    with Image.open(path) as im0:
        im0.load()
        im = to_working(im0)
    if im.mode == "RGBA" and im.getchannel("A").getextrema() == (255, 255):
        im = im.convert("RGB")
    im = limit_size(im, maxside)
    if max(im.size) > 16383:
        return None
    if fmt == "jpeg" and im.mode != "RGBA":
        size, score, q = 0, 0.0, None
        for q in JPEG_LADDER[preset]:
            buf = io.BytesIO()
            im.convert("RGB").save(buf, "JPEG", quality=q, optimize=True, subsampling=0 if q >= 93 else 2)
            size = buf.tell()
            buf.seek(0)
            chk = Image.open(buf).convert("RGB")
            chk.load()
            score = psnr(im.convert("RGB"), chk)
            if cfg["min_psnr"] is None or score >= cfg["min_psnr"]:
                break
        return min(size, orig_size), score, q
    size, score, q = 0, 0.0, None
    for q in cfg["ladder"]:
        buf = io.BytesIO()
        if q == "lossless":
            im.save(buf, "WEBP", method=5, lossless=True, quality=80)
        else:
            im.save(buf, "WEBP", method=5, quality=int(q))
        size = buf.tell()
        buf.seek(0)
        chk = Image.open(buf).convert(im.mode)
        chk.load()
        score = psnr(im, chk)
        if q == "lossless" or cfg["min_psnr"] is None or score >= cfg["min_psnr"]:
            break
    return min(size, orig_size), score, q


def _boot(pairs, rng, k=300):
    vals = []
    for _ in range(k):
        s = [pairs[rng.randrange(len(pairs))] for _ in pairs]
        o = sum(x[0] for x in s)
        vals.append(sum(x[1] for x in s) / o if o else 1.0)
    vals.sort()
    return vals[int(k * 0.1)], vals[int(k * 0.9)]


def est_images(rows, n_total, est):
    todo = [r for r in rows if r["k"] == "i" and r["st"] == "todo" and r.get("c") != "unreadable" and not (OPT["protect"] and r.get("pr"))]
    if not todo:
        return None
    rng = random.Random(12345)
    groups = {}
    for r in todo:
        groups.setdefault(".jpg" if r["e"] == ".jpeg" else r["e"], []).append(r)
    picks = {}
    for e, g in groups.items():
        n = min(len(g), max(4, int(round(n_total * len(g) / float(len(todo))))))
        g = sorted(g, key=lambda r: r["s"])
        step = len(g) / float(n)
        picks[e] = [g[rng.randrange(int(i * step), max(int(i * step) + 1, min(len(g), int((i + 1) * step))))] for i in range(n)]
    jobs = [(e, r, p) for e, rs_ in picks.items() for r in rs_ for p in EST_IMAGE_PRESETS]
    est["total"] += len(jobs)
    samples = {p: {e: [] for e in groups} for p in EST_IMAGE_PRESETS}
    below = {p: 0 for p in EST_IMAGE_PRESETS}

    def work(j):
        e, r, p = j
        if est["cancel"].is_set():
            return None
        try:
            res = est_image_one(r["p"], r["s"], p)
        except Exception as ex_:  # noqa
            LOG.info("estimate skipped %s: %s", r["p"], ex_)
            res = None
        with LOCK:
            est["done"] += 1
        return (e, r, p, res)

    with ThreadPoolExecutor(max_workers=max(1, min(4, os.cpu_count() or 2))) as ex:
        results = list(ex.map(work, jobs))
    if est["cancel"].is_set():
        raise Cancelled()
    psn = {p: [] for p in EST_IMAGE_PRESETS}
    for item in results:
        if not item or not item[3]:
            continue
        e, r, p, (new, score, q) = item
        samples[p][e].append((r["s"], new))
        psn[p].append(score)
        cfg = PRESETS[p]
        if cfg["min_psnr"] and score < cfg["min_psnr"]:
            below[p] += 1
    total_bytes = sum(r["s"] for r in todo)
    gbytes = {e: sum(r["s"] for r in g) for e, g in groups.items()}
    out = {"todo_files": len(todo), "todo_bytes": total_bytes, "sample": sum(len(v) for v in picks.values()),
           "presets": {}, "groups": {}}
    for p in EST_IMAGE_PRESETS:
        after = lo_after = hi_after = 0.0
        for e, gb in gbytes.items():
            pairs = samples[p][e]
            if not pairs:
                after += gb
                lo_after += gb
                hi_after += gb
                continue
            ratio = sum(x[1] for x in pairs) / float(sum(x[0] for x in pairs))
            rl, rh = _boot(pairs, rng)
            after += gb * ratio
            lo_after += gb * rl
            hi_after += gb * rh
            if p == "balanced":
                out["groups"][e] = {"files": len(groups[e]), "bytes": gb, "ratio": ratio}
        n = len(psn[p])
        out["presets"][p] = {"after": int(after), "saved": int(total_bytes - after),
                             "saved_low": int(total_bytes - hi_after), "saved_high": int(total_bytes - lo_after),
                             "psnr_avg": round(sum(psn[p]) / n, 1) if n else None,
                             "psnr_min": round(min(psn[p]), 1) if n else None,
                             "below_target": round(100.0 * below[p] / n) if n else 0}
    return out


def video_guess(row, key):
    br, rw, rh, rfps = VIDEO_REF[key]
    w, h, d, b = row.get("w"), row.get("h"), row.get("d"), row.get("b")
    if not (w and h and d and b):
        return None
    fps = min(row.get("f") or rfps, rfps)
    scale = min(1.0, (min(w, rw) * min(h, rh) * fps) / float(rw * rh * rfps))
    return int(min(row["s"], br * 1e6 * scale * d / 8.0))


def est_videos(rows, keys, test, n_samples, est):
    todo = [r for r in rows if r["k"] == "v" and r["st"] == "todo" and not (OPT["protect"] and r.get("pr"))]
    if not todo:
        return None
    total_bytes = sum(r["s"] for r in todo)
    out = {"todo_files": len(todo), "todo_bytes": total_bytes, "mode": "guess", "presets": {},
           "unknown": sum(1 for r in todo if not r.get("d"))}
    if not test:
        for k in VIDEO_REF:
            after = 0
            for r in todo:
                g = video_guess(r, k)
                after += g if g is not None else int(r["s"] * 0.5)
            out["presets"][k] = {"after": after, "saved": total_bytes - after}
        return out
    hb = find_handbrake()
    if not hb:
        raise RuntimeError("HandBrakeCLI not found - needed for test encodes")
    cand = sorted([r for r in todo if (r.get("d") or 0) >= 6], key=lambda r: r["s"])
    if not cand:
        raise RuntimeError("no videos longer than 6 seconds to test with")
    n = min(n_samples, len(cand))
    rng = random.Random(777)
    step = len(cand) / float(n)
    sample = [cand[rng.randrange(int(i * step), max(int(i * step) + 1, min(len(cand), int((i + 1) * step))))] for i in range(n)]
    est["total"] += n * len(keys)
    tmp = tempfile.mkdtemp(prefix="squeezer_est_")
    ratios = {k: [] for k in keys}
    try:
        for r in sample:
            clip = min(10, int(r["d"]))
            start = max(0, int(min(r["d"] * 0.3, r["d"] - clip)))
            for k in keys:
                if est["cancel"].is_set():
                    raise Cancelled()
                est["msg"] = "test-encoding %s (%s)" % (os.path.basename(r["p"]), VIDEO_PRESETS[k][2])
                dst = os.path.join(tmp, "t.mp4")
                cmd = [hb, "-i", r["p"], "-o", dst, "--preset", VIDEO_PRESETS[k][0],
                       "--start-at", "duration:%d" % start, "--stop-at", "duration:%d" % clip]
                proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                        creationflags=0x08000000 if os.name == "nt" else 0)
                t0 = time.time()
                while proc.poll() is None:
                    if est["cancel"].is_set() or time.time() - t0 > 900:
                        proc.kill()
                        raise Cancelled()
                    time.sleep(0.3)
                if proc.returncode == 0 and os.path.isfile(dst) and os.path.getsize(dst) > 0:
                    src_rate = r["s"] / float(r["d"])
                    ratios[k].append((r["s"], min(1.0, (os.path.getsize(dst) / float(clip)) / src_rate)))
                else:
                    LOG.warning("test encode failed for %s (%s): code %s", r["p"], k, proc.returncode)
                try:
                    os.remove(dst)
                except OSError:
                    pass
                est["done"] += 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    out["mode"] = "test"
    out["sampled"] = [os.path.basename(r["p"]) for r in sample]
    for k in keys:
        pairs = ratios[k]
        if not pairs:
            continue
        w = sum(p[0] for p in pairs)
        ratio = sum(p[0] * p[1] for p in pairs) / w
        lo, hi = min(p[1] for p in pairs), max(p[1] for p in pairs)
        out["presets"][k] = {"after": int(total_bytes * ratio), "saved": int(total_bytes * (1 - ratio)),
                             "saved_low": int(total_bytes * (1 - hi)), "saved_high": int(total_bytes * (1 - lo))}
    for k in VIDEO_REF:  # presets that were not test-encoded still get the rough guess
        if k not in out["presets"]:
            after = sum((video_guess(r, k) or int(r["s"] * 0.5)) for r in todo)
            out["presets"][k] = {"after": after, "saved": total_bytes - after, "guess": True}
    return out


def est_run(params):
    est = RS["est"]
    try:
        est.update(state="running", done=0, total=0, msg="", error="", result=None)
        rows = RS["rows"]
        result = {}
        if params.get("images", True):
            est["msg"] = "compressing sample images..."
            result["images"] = est_images(rows, max(8, min(200, int(params.get("sample", 40)))), est)
        if params.get("videos", True):
            keys = [k for k in params.get("vpresets", []) if k in VIDEO_REF] or ["gameplay", "balanced"]
            result["videos"] = est_videos(rows, keys, bool(params.get("vtest")), 3, est)
        est.update(state="done", result=result, msg="")
        LOG.info("estimate finished")
    except Cancelled:
        est.update(state="cancelled", msg="")
    except Exception as e:  # noqa
        LOG.exception("estimate failed")
        est.update(state="error", error="%s (details in logs/squeezer.log)" % str(e)[:200])


def rs_status():
    est = RS["est"]
    return {"state": RS["state"], "phase": RS["phase"], "found": RS["found"], "done": RS["done"],
            "total": RS.get("total", 0), "error": RS["error"], "count": len(RS["rows"]),
            "est": {"state": est["state"], "done": est["done"], "total": est["total"], "msg": est["msg"],
                    "error": est["error"], "result": est["result"] if est["state"] == "done" else None}}
