"""'How much will I save' estimates and the Report tab scan."""
import io
import os
import shutil
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from .core import BASE_DIR, Cancelled, ITEMS, Image, LOCK, LOG, PRESETS
from .ffmpeg import CODECS, FF_PRESETS, encode_ff, error_tail, ff_duration, find_ffmpeg, video_spec
from .images import JPEG_LADDER, MAX_SIDES, limit_size, psnr, to_working
from .probe import probe_video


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
