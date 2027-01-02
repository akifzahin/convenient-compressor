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
SAMPLES = 6  # short test encodes shared between the groups below
HEAVY_MBPS, MEDIUM_MBPS = 8.0, 3.0  # how much data each second of a video holds


def video_group(size, dur):
    """Heavy videos usually shrink far more than light ones, so each group is tested and counted on its own."""
    mbps = size * 8 / dur / 1e6
    return "heavy" if mbps >= HEAVY_MBPS else "medium" if mbps >= MEDIUM_MBPS else "light"


def plan_samples(groups, total=SAMPLES):
    """groups: {name: [video]}. Returns {name: (videos to test, spares)}. Every group gets one test, the
    rest go to the groups holding the most data, and within a group big videos are the likelier picks."""
    size = {g: sum(v["size"] for v in vs) for g, vs in groups.items() if vs}
    count = {g: 1 for g in size}
    while sum(count.values()) < total:
        room = [g for g in count if count[g] < len(groups[g])]
        if not room:
            break
        count[max(room, key=lambda g: size[g] / count[g])] += 1
    plan = {}
    for g, n in count.items():
        vs = sorted(groups[g], key=lambda v: v["size"], reverse=True)
        picks, seen, at = [], 0, 0
        for k in range(n):
            target = (k + 0.5) / n * size[g]
            while seen + vs[at]["size"] < target:
                seen += vs[at]["size"]
                at += 1
            if vs[at] not in picks:
                picks.append(vs[at])
        spares = [v for v in vs if v not in picks]
        picks += spares[:n - len(picks)]
        plan[g] = (picks, [v for v in spares if v not in picks])
    return plan


def try_piece(ff, video, dur, info, vkey, vmode, vcodec, cancel):
    """Encodes a few seconds from the middle. Returns (size ratio, bytes covered, seconds taken, problem)."""
    secs = max(1, int(min(10 if vmode == "gpu" else 4, dur)))
    start = int(max(0, dur - secs) / 2)
    d = tempfile.mkdtemp(prefix="bench_", dir=BASE_DIR)
    try:
        out = os.path.join(d, "q.mp4")
        for m in ([vmode, "cpu"] if vmode == "gpu" else [vmode]):
            t0 = time.perf_counter()
            rc, errs, _n = encode_ff(ff, {}, video["path"], out, vkey, m, dict(info, d=dur), cancel,
                                     secs=secs, codec=vcodec, ss=start)
            if rc == 0 and os.path.isfile(out):
                part = video["size"] * min(secs, dur) / float(dur)
                return min(1.0, os.path.getsize(out) / part), part, time.perf_counter() - t0, ""
        LOG.warning("estimate encode failed for %s: %s", video["path"], errs[-8:])
        return None, 0, 0, error_tail(errs) or "FFmpeg stopped with code %s" % rc
    finally:
        shutil.rmtree(d, ignore_errors=True)


def est_videos(q, cancel, vids, ff, vkey, spec, vmode, vcodec):
    tot = sum(v["size"] for v in vids)
    groups, infos, problem = {}, {}, ""

    def length(v):
        if cancel.is_set():
            raise Cancelled()
        return v, probe_video(v["path"])

    q["text"] = "Reading your videos"
    with ThreadPoolExecutor(max_workers=4) as ex:
        for v, info in ex.map(length, vids):
            infos[v["path"]] = info
            if info.get("d"):
                groups.setdefault(video_group(v["size"], info["d"]), []).append(v)
    if not groups and ff:  # no length in any header: ask FFmpeg about a few
        for v in sorted(vids, key=lambda v: v["size"], reverse=True)[:SAMPLES]:
            if cancel.is_set():
                raise Cancelled()
            d = ff_duration(ff, v["path"])
            if d:
                infos[v["path"]] = dict(infos[v["path"]], d=d)
                groups.setdefault(video_group(v["size"], d), []).append(v)
            else:
                problem = "Couldn't read the length of %s" % v["name"]
    if not ff:
        problem = "FFmpeg isn't installed"

    plan = plan_samples(groups) if ff else {}
    q["total"] = q["done"] + sum(len(p) for p, _ in plan.values())
    q["text"] = "Trying short pieces of your videos"
    results = {}  # group -> list of (ratio, bytes covered, seconds)
    for g, (picks, spares) in plan.items():
        for v in picks:
            while v is not None:
                if cancel.is_set():
                    raise Cancelled()
                info = infos[v["path"]]
                ratio, part, took, err = try_piece(ff, v, info["d"], info, spec or vkey, vmode, vcodec, cancel)
                if ratio is not None:
                    results.setdefault(g, []).append((ratio, part, took))
                    break
                problem = err
                v = spares.pop(0) if spares else None
            q["done"] += 1

    # picks already favour big videos, so a plain average is the size-weighted one
    ratios = {g: sum(r for r, _, _ in rs) / len(rs) for g, rs in results.items()}
    pace = {g: sum(t for _, _, t in rs) / sum(p for _, p, _ in rs) for g, rs in results.items()}
    if ratios:
        size = {g: sum(v["size"] for v in groups[g]) for g in ratios}
        all_ratio = sum(ratios[g] * size[g] for g in ratios) / sum(size.values())
        all_pace = sum(pace[g] * size[g] for g in ratios) / sum(size.values())
        tested = sum(size.values())
        after = sum(ratios[g] * size[g] for g in ratios) + all_ratio * (tot - tested)
        seconds = sum(pace[g] * size[g] for g in ratios) + all_pace * (tot - tested)
        how, problem = "test", ""
    else:
        mid = sorted(vids, key=lambda v: v["size"])[len(vids) // 2]
        dur = infos[mid["path"]].get("d") or 0
        mbps = mid["size"] * 8 / dur / 1e6 if dur else 0
        tgt = VIDEO_GUESS_MBPS.get(vkey, 4.0)
        after = tot * (min(1.0, tgt / mbps) if mbps else 0.3)
        # no test possible: assume a typical 10 Mbit/s source and a typical encoding speed
        seconds = tot * 8 / 10e6 / {"gpu": 5.0, "cpu": 1.0, "slow": 0.4}[vmode]
        how = "guess"
    return {"n": len(vids), "bytes": tot, "after": int(after), "ratio": after / tot if tot else 1.0,
            "how": how, "seconds": int(seconds), "error": problem}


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
        q["total"] = len(picks) + min(len(vids), SAMPLES)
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
            res["videos"] = est_videos(q, cancel, vids, ff, vkey, spec, vmode, vcodec)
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
