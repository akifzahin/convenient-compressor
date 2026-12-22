"""The benchmark tab."""
import base64
import io
import itertools
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from .core import BASE_DIR, Cancelled, ENC_METHOD, Image, LOG, PRESETS, VERSION, VIDEO_PRESETS, _features
from .ffmpeg import encode_ff, ff_version, find_ffmpeg
from .images import _run_hb, find_handbrake, gpu_plan, hb_version, run_ladder, scan, to_working
from .probe import probe_video
from .reports import fmt_bytes


BENCH = {"state": "idle", "text": "", "done": 0, "total": 0, "error": "", "result": None, "cancel": threading.Event()}
# (key, label shown in the table, WebP effort 0-6: higher = slower and a little smaller)
# (key, label, WebP effort, skip hopeless quality steps)
BENCH_VARIANTS = [("m5", "Effort 5 (default)", 5, True), ("m5o", "Effort 5, old way (tries every step)", 5, False),
                  ("m6", "Effort 6 (smallest, slowest)", 6, True), ("m4", "Effort 4", 4, True), ("m2", "Effort 2", 2, True)]
_BENCH_SEQ = itertools.count(1)


def _crop_png(im, w=320, h=200):
    """Centre crop of an image as a base64 PNG (for the before/after view)."""
    W, H = im.size
    w, h = min(w, W), min(h, H)
    x, y = (W - w) // 2, (H - h) // 2
    buf = io.BytesIO()
    im.crop((x, y, x + w, y + h)).convert("RGB").save(buf, "PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def bench_image_once(path, cfg, method, tmpdir, crops=False, skip=True):
    """One image through the same steps as a real run, with a stopwatch on each step. Output goes to tmpdir."""
    tmp = os.path.join(tmpdir, "b%d.webp" % next(_BENCH_SEQ))
    T = {"decode": 0.0, "encode": 0.0, "check": 0.0, "psnr": 0.0}
    try:
        a = time.perf_counter()
        with Image.open(path) as im0:
            im0.load()
            im = to_working(im0)
        if im.mode == "RGBA" and im.getchannel("A").getextrema() == (255, 255):
            im = im.convert("RGB")
        T["decode"] = time.perf_counter() - a
        if max(im.size) > 16383:
            raise RuntimeError("too large for WebP (over 16383 px)")
        used, score, chk = run_ladder(im, cfg, tmp, None, None, method=method, T=T, skip=skip)
        out = {"size": os.path.getsize(tmp), "psnr": round(score, 1), "q": used, "t": T, "total": sum(T.values()),
               "dims": list(im.size)}
        if crops and chk is not None:
            out["crop"] = _crop_png(chk)
            out["crop_o"] = _crop_png(im)
        return out
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def _gpu_name():
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=name,driver_version", "--format=csv,noheader"],
                           capture_output=True, timeout=8, creationflags=0x08000000 if os.name == "nt" else 0)
        return r.stdout.decode("utf-8", "replace").strip().splitlines()[0] if r.returncode == 0 and r.stdout.strip() else ""
    except Exception:  # noqa
        return ""


def _bench_env():
    try:
        webp_v = _features.version("webp")
    except Exception:  # noqa
        webp_v = "?"
    hb = find_handbrake()
    return {"cpus": os.cpu_count() or 1, "os": platform.platform(), "python": sys.version.split()[0],
            "pillow": getattr(Image, "__version__", "?"), "webp": webp_v, "gpu": _gpu_name(),
            "handbrake": hb_version(hb) if hb else "not found", "version": VERSION,
            "ffmpeg": ff_version(find_ffmpeg()) if find_ffmpeg() else "not found"}


def bench_summary(res):
    e = res["env"]
    L = ["BENCHMARK - Convenient Compressor %s | %d CPU threads | %s | Python %s | Pillow %s (WebP %s) | GPU: %s | FFmpeg: %s | HandBrake: %s" % (
        e["version"], e["cpus"], e["os"], e["python"], e["pillow"], e["webp"], e["gpu"] or "none found", e["ffmpeg"], e["handbrake"])]
    im = res.get("images")
    if im:
        L.append("Preset %s. %d sample image(s), average %s, %s" % (res["preset"], im["n"], fmt_bytes(im["avg_orig"]), im["dims"]))
        L.append("IMAGES  setting | s per image | size vs original | lowest PSNR | split decode/encode/check/psnr (s)")
        for v in im["variants"]:
            p = v["phases"]
            L.append("  %s | %.2f | %.1f%% | %.1f dB | %.2f/%.2f/%.2f/%.2f | steps %s" % (
                v["label"], v["mean"], 100 * v["ratio"], v["minpsnr"], p["decode"], p["encode"], p["check"], p["psnr"],
                ",".join("q" + r if r != "lossless" else "lossless" for r in v["rungs"])))
    wk = res.get("workers")
    if wk:
        L.append("WORKERS (effort %d, %d images per run, app default is %d): %s" % (
            wk["method"], wk["tasks"], wk["default"], "; ".join("%d -> %.0f img/min" % (r["w"], r["ipm"]) for r in wk["rows"])))
    vd = res.get("video")
    if vd:
        if vd.get("error"):
            L.append("VIDEO: " + vd["error"])
        for r in vd["rows"]:
            L.append("VIDEO %s | %s | %.1fx real time | %.1f Mbps out%s" % (
                r["file"], r["label"], r["speed"], r["mbps"], "" if r["ok"] else " | FAILED: " + r["err"]))
    return "\n".join(L)


def bench_run(params):
    B = BENCH
    cancel = B["cancel"]
    tmpdir = None
    try:
        imgs = [p for p in (params.get("images") or []) if os.path.isfile(p)][:12]
        vids = [p for p in (params.get("videos") or []) if os.path.isfile(p)][:2]
        tests = params.get("tests") or {}
        preset = params.get("preset") if params.get("preset") in PRESETS else "balanced"
        cfg = PRESETS[preset]
        cpus = os.cpu_count() or 1
        default_w = max(2, min(8, cpus))
        method_now = params.get("effort") if params.get("effort") in (2, 4, 5, 6) else ENC_METHOD[0]
        for d in os.listdir(BASE_DIR):  # leftovers of an interrupted earlier run
            if d.startswith("bench_") and os.path.isdir(os.path.join(BASE_DIR, d)):
                shutil.rmtree(os.path.join(BASE_DIR, d), ignore_errors=True)
        tmpdir = tempfile.mkdtemp(prefix="bench_", dir=BASE_DIR)

        do_img = bool(tests.get("images")) and imgs
        do_wk = bool(tests.get("workers")) and imgs
        do_vid = bool(tests.get("video")) and vids
        tasks = (imgs * 8)[:max(8, len(imgs))] if imgs else []
        wlist = sorted({1, 2, max(1, cpus // 2), cpus, default_w})
        ff = find_ffmpeg() if do_vid else ""
        hb = find_handbrake() if (do_vid and not ff) else ""
        vkey = params.get("vkey") if params.get("vkey") in VIDEO_PRESETS else "gameplay"
        vconf = []
        if do_vid and ff:
            vconf = [("CPU, medium (x265)", "cpu", [], []), ("CPU, slow (x265, smallest)", "slow", [], [])]
            if params.get("vgpu"):
                vconf.append(("NVIDIA graphics card", "gpu", [], []))
        elif do_vid and hb:
            pname = VIDEO_PRESETS[vkey][0]
            vconf.append(("CPU: " + pname, pname, [], []))
            if params.get("vgpu"):
                gname, gextra = gpu_plan(hb, vkey, pname)
                vconf.append(("NVIDIA GPU: " + gname, gname, gextra, []))
        B["total"] = (len(imgs) * len(BENCH_VARIANTS) if do_img else 0) + (len(tasks) * len(wlist) if do_wk else 0) + len(vids) * len(vconf)
        B["done"] = 0
        res = {"env": _bench_env(), "preset": preset, "images": None, "workers": None, "video": None}

        for p in imgs:  # read every sample once so the first timed run is not slowed by a cold disk
            with open(p, "rb") as f:
                while f.read(1 << 22):
                    pass

        if do_img:
            rows = []
            for p in imgs:
                row = {"name": os.path.basename(p), "orig": os.path.getsize(p), "v": {}}
                for key, label, method, skp in BENCH_VARIANTS:
                    if cancel.is_set():
                        raise Cancelled()
                    B["text"] = "Images: %s with %s" % (row["name"], label)
                    r = bench_image_once(p, cfg, method, tmpdir, crops=True, skip=skp)
                    row["dims"] = r["dims"]
                    if "crop_o" in r:
                        row["crop_o"] = r.pop("crop_o")
                    row["v"][key] = r
                    B["done"] += 1
                rows.append(row)
            n = len(rows)
            tot_orig = sum(r["orig"] for r in rows)
            variants = []
            for key, label, method, skp in BENCH_VARIANTS:
                tt = sum(r["v"][key]["total"] for r in rows)
                ph = {k: sum(r["v"][key]["t"][k] for r in rows) / n for k in ("decode", "encode", "check", "psnr")}
                size = sum(r["v"][key]["size"] for r in rows)
                variants.append({"key": key, "label": label, "method": method, "mean": tt / n, "size": size,
                                 "ratio": size / tot_orig if tot_orig else 1.0, "phases": ph,
                                 "minpsnr": min(r["v"][key]["psnr"] for r in rows),
                                 "rungs": [str(r["v"][key]["q"]) for r in rows]})
            d0 = rows[0].get("dims") or [0, 0]
            res["images"] = {"n": n, "rows": rows, "variants": variants, "avg_orig": tot_orig / n,
                             "dims": "%dx%d" % (d0[0], d0[1])}

        if do_wk:
            wrows = []
            for w in wlist:
                if cancel.is_set():
                    raise Cancelled()
                B["text"] = "Speed with %d worker%s" % (w, "" if w == 1 else "s")

                def one(p):
                    if cancel.is_set():
                        raise Cancelled()
                    bench_image_once(p, cfg, method_now, tmpdir)
                    B["done"] += 1

                t0 = time.perf_counter()
                with ThreadPoolExecutor(w) as ex:
                    for f in [ex.submit(one, p) for p in tasks]:
                        f.result()
                wall = time.perf_counter() - t0
                wrows.append({"w": w, "wall": wall, "ipm": len(tasks) * 60.0 / wall})
            res["workers"] = {"method": method_now, "tasks": len(tasks), "rows": wrows, "default": default_w}

        if do_vid:
            vd = {"rows": [], "error": ""}
            if not ff and not hb:
                vd["error"] = "No video tool found - download FFmpeg first (Compress tab > Videos, or the simple screen)."
                B["done"] += len(vids)
            else:
                secs_want = max(5, min(120, int(params.get("vseconds") or 20)))
                for vp in vids:
                    info = probe_video(vp)
                    dur = info.get("d") or 0
                    secs = int(min(secs_want, dur)) if dur else secs_want
                    secs = max(secs, 1)
                    for label, name, extra, _x in vconf:
                        if cancel.is_set():
                            raise Cancelled()
                        B["text"] = "Video: %s - %s" % (os.path.basename(vp), label)
                        out = os.path.join(tmpdir, "v%d.mp4" % next(_BENCH_SEQ))
                        t0 = time.perf_counter()
                        if ff:
                            rc, errs, _n = encode_ff(ff, {}, vp, out, vkey, name, info, cancel, secs=secs)
                        else:
                            cmd = [hb, "-i", vp, "-o", out, "--preset", name] + extra + ["--stop-at", "duration:%d" % secs]
                            rc, errs = _run_hb(cmd, {}, cancel)
                        wall = time.perf_counter() - t0
                        ok = rc == 0 and os.path.isfile(out) and os.path.getsize(out) > 0
                        size = os.path.getsize(out) if ok else 0
                        vd["rows"].append({"file": os.path.basename(vp), "label": label, "secs": secs, "wall": wall,
                                           "speed": secs / wall if wall else 0.0, "size": size,
                                           "mbps": size * 8 / secs / 1e6 if ok else 0.0, "ok": ok,
                                           "err": "" if ok else " | ".join(l for l in errs[-2:] if l)[:200],
                                           "dur": dur, "orig": os.path.getsize(vp)})
                        try:
                            os.remove(out)
                        except OSError:
                            pass
                        B["done"] += 1
            res["video"] = vd

        res["summary"] = bench_summary(res)
        B["result"] = res
        B["state"] = "done"
    except Cancelled:
        B["state"] = "cancelled"
    except Exception as e:  # noqa
        LOG.warning("benchmark failed: %s", e, exc_info=True)
        B["error"] = str(e)[:200]
        B["state"] = "error"
    finally:
        if tmpdir:
            shutil.rmtree(tmpdir, ignore_errors=True)


def bench_pick(folder, kind, n):
    """n sample files from a folder, spread over its size range (skips tiny files when there are enough big ones)."""
    found = scan([folder], True, "video" if kind == "video" else "image")
    big = [f for f in found if f[1] >= 500 * 1024]
    pool = sorted(big if len(big) >= n else found, key=lambda x: x[1])
    if not pool:
        return [], len(found)
    picks = []
    for i in range(min(n, len(pool))):
        picks.append(pool[int((i + 0.5) / min(n, len(pool)) * len(pool))][0])
    return picks, len(found)
