"""Run reports (CSV/HTML), history, and the main compress job loop."""
import csv
import html as _html
import io
import os
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from .core import ITEMS, JOB, LOCK, LOG, OPT, REPORT_DIR, VERSION
from .delete import delete_originals, replace_original
from .images import process, process_video
from .insights import video_info, video_saving
from .state import db_commit, db_run_end


RESULT_TEXT = {"ok": "compressed", "warn": "compressed (below quality target)", "kept": "kept original (no gain)",
               "skipped": "skipped", "error": "error", "cancelled": "cancelled",
               "deleted": "compressed, original deleted", "pending": "not processed",
               "done": "already compressed earlier"}
CSV_HEAD = ["file", "type", "original_path", "new_path", "original_bytes", "new_bytes", "saved_percent",
            "psnr_db", "setting", "result", "note", "original_deleted"]


def fmt_bytes(n):
    if n is None:
        return ""
    n = float(n)
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or u == "TB":
            return "%d B" % n if u == "B" else "%.2f %s" % (n, u)
        n /= 1024.0


def _saved(it):
    return round(100.0 * (1 - it["new_size"] / it["size"]), 1) if it.get("new_size") and it["size"] else ""


def report_csv_text(meta):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_HEAD)
    for it in meta["rows"]:
        w.writerow([it["name"], it["kind"], it["path"], it.get("new_path") or "", it["size"],
                    it.get("new_size") if it.get("new_size") is not None else "", _saved(it),
                    it.get("psnr") if it.get("psnr") is not None else "", it.get("q") or "",
                    RESULT_TEXT.get(it["status"], it["status"]), it.get("msg") or "",
                    "yes" if it["status"] == "deleted" else "no"])
    return buf.getvalue()


def report_html(meta):
    E = _html.escape
    rows = meta["rows"]
    done = [r for r in rows if r.get("new_size") is not None]
    before, after = sum(r["size"] for r in done), sum(r["new_size"] for r in done)
    pct = (100.0 * (1 - after / before)) if before else 0.0
    removed = sum(1 for r in rows if r["status"] == "deleted")
    when = lambda t: time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)) if t else "-"
    dur = ""
    if meta.get("finished"):
        sec = int(meta["finished"] - meta["started"])
        dur = "%dh %02dm %02ds" % (sec // 3600, sec % 3600 // 60, sec % 60)
    by_kind = []
    for kind, label in (("image", "Images"), ("video", "Videos")):
        k = [r for r in rows if r["kind"] == kind]
        if not k:
            continue
        kd = [r for r in k if r.get("new_size") is not None]
        kb, ka = sum(r["size"] for r in kd), sum(r["new_size"] for r in kd)
        by_kind.append("<tr><td>%s</td><td>%d</td><td>%d</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            label, len(k), len(kd), fmt_bytes(kb), fmt_bytes(ka),
            ("%.1f%%" % (100.0 * (1 - ka / kb))) if kb else "-"))
    other = [r for r in rows if r.get("new_size") is None]

    def tr(r):
        st = RESULT_TEXT.get(r["status"], r["status"])
        sv = _saved(r)
        return ("<tr><td title=\"%s\">%s</td><td>%s</td><td class=n>%s</td><td class=n>%s</td><td class=n>%s</td>"
                "<td class=n>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>") % (
            E(r["path"]), E(r["name"]), r["kind"], fmt_bytes(r["size"]), fmt_bytes(r.get("new_size")),
            ("%s%%" % sv) if sv != "" else "", r.get("psnr") if r.get("psnr") is not None else "",
            E(str(r.get("q") or "")), E(st), E(r.get("msg") or ""))

    head = "<tr><th>File</th><th>Type</th><th>Original</th><th>New</th><th>Saved</th><th>PSNR</th><th>Setting</th><th>Result</th><th>Note</th></tr>"
    return """<!doctype html><html><head><meta charset="utf-8"><title>Convenient Compressor report</title><style>
body{font:14px/1.45 system-ui,Segoe UI,Roboto,sans-serif;margin:30px auto;max-width:1100px;padding:0 16px;color:#1b1f24}
h1{margin:0 0 4px}h2{margin:26px 0 8px;font-size:16px}.mut{color:#667}.cards{display:flex;gap:12px;flex-wrap:wrap;margin:14px 0}
.c{border:1px solid #d5d9e0;border-radius:10px;padding:10px 16px;min-width:150px}.c b{display:block;font-size:20px}
table{border-collapse:collapse;width:100%%}th,td{padding:5px 8px;border-bottom:1px solid #e6e9ee;text-align:left;vertical-align:top}
th{background:#f3f5f8;position:sticky;top:0}td.n{text-align:right;white-space:nowrap}
button{padding:6px 12px;border:1px solid #aab;border-radius:6px;background:#f6f7f9;cursor:pointer}
@media print{button{display:none}th{position:static}}</style></head><body>
<h1>Convenient Compressor report</h1>
<div class="mut">Started %s%s &middot; Convenient Compressor %s</div>
<div class="mut">Image setting: %s &middot; Video setting: %s &middot; Saved to: %s</div>
<div class="cards"><div class="c">Files compressed<b>%d of %d</b></div><div class="c">Before<b>%s</b></div>
<div class="c">After<b>%s</b></div><div class="c">Space saved<b>%s (%.1f%%)</b></div>
<div class="c">Originals removed<b>%d</b></div></div>
<p><button onclick="window.print()">Print / save as PDF</button></p>
<h2>By type</h2><table><tr><th>Type</th><th>Files</th><th>Compressed</th><th>Before</th><th>After</th><th>Saved</th></tr>%s</table>
%s
<h2>All files (%d)</h2><table>%s%s</table></body></html>""" % (
        when(meta["started"]), (" &middot; took " + dur) if dur else "", VERSION,
        E(meta.get("image_label") or "-"), E(meta.get("video_label") or "-"), E(meta.get("outdir") or "-"),
        len(done), len(rows), fmt_bytes(before), fmt_bytes(after), fmt_bytes(before - after), pct, removed,
        "".join(by_kind),
        ("<h2>Left alone, skipped or failed (%d)</h2><table>%s%s</table>" % (len(other), head, "".join(tr(r) for r in other))) if other else "",
        len(rows), head, "".join(tr(r) for r in rows))


def write_report(meta):
    try:
        os.makedirs(REPORT_DIR, exist_ok=True)
        base = os.path.join(REPORT_DIR, "ShotSqueezer-report-" + time.strftime("%Y-%m-%d_%H-%M-%S", time.localtime(meta["started"])))
        with open(base + ".csv", "w", newline="", encoding="utf-8-sig") as f:
            f.write(report_csv_text(meta))
        with open(base + ".html", "w", encoding="utf-8") as f:
            f.write(report_html(meta))
        meta["html_path"], meta["csv_path"] = base + ".html", base + ".csv"
    except Exception as e:  # noqa
        meta["report_error"] = str(e)


def append_history(meta):
    """One line per run in reports/history.csv - a running total of what you have saved."""
    try:
        os.makedirs(REPORT_DIR, exist_ok=True)
        path = os.path.join(REPORT_DIR, "history.csv")
        new = not os.path.exists(path)
        done = [r for r in meta["rows"] if r.get("new_size") is not None and r["status"] != "done"]
        b, a = sum(r["size"] for r in done), sum(r["new_size"] for r in done)
        with open(path, "a", newline="", encoding="utf-8-sig" if new else "utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["started", "files_in_run", "files_compressed", "images", "videos", "before_bytes",
                            "after_bytes", "saved_bytes", "saved_percent", "image_setting", "video_setting", "report"])
            w.writerow([time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(meta["started"])), len(meta["rows"]), len(done),
                        sum(1 for r in done if r["kind"] == "image"), sum(1 for r in done if r["kind"] == "video"),
                        b, a, b - a, round(100.0 * (1 - a / b), 1) if b else "",
                        meta.get("image_label", ""), meta.get("video_label", ""), os.path.basename(meta.get("html_path", ""))])
    except Exception:
        pass


def keep_awake(on):
    """Windows: stop the PC going to sleep while a run is in progress."""
    if os.name != "nt":
        return
    try:
        import ctypes

        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if on else 0x80000000)
    except Exception:
        pass


def after_run(cancelled):
    """Beep, then optionally sleep / shut down (Windows only)."""
    if os.name != "nt":
        return
    try:
        import winsound

        winsound.Beep(880, 160)
        winsound.Beep(1175, 240)
    except Exception:
        pass
    if cancelled:
        return
    try:
        if OPT["after"] == "shutdown":
            JOB["shutdown"] = True
            subprocess.Popen(["shutdown", "/s", "/t", "90", "/c", "Convenient Compressor finished - shutting down in 90 seconds."],
                             creationflags=0x08000000)
        elif OPT["after"] == "sleep":
            time.sleep(4)
            subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"], creationflags=0x08000000)
    except Exception as e:  # noqa
        LOG.warning("after-run action failed: %s", e)


def recycle_originals(ids, meta):
    """The "remove originals when finished" switch: only copies made or found this run, only after the same
    safety checks as the button, and only ever to the Recycle Bin. Copies with a quality warning are left."""
    good = [i for i in ids if ITEMS[i]["status"] in ("ok", "done") and not ITEMS[i].get("warn") and ITEMS[i].get("new_path")]
    res = delete_originals(good, False)
    bad = [r for r in res if not r["ok"]]
    JOB["recycled"] = {"ok": len(res) - len(bad), "failed": len(bad), "msg": bad[0]["msg"] if bad else ""}
    write_report(meta)
    LOG.info("originals moved to the Recycle Bin: %s", JOB["recycled"])


def run_job(ids, preset, meta):
    keep_awake(True)
    try:
        workers = OPT["workers"] or max(2, min(8, (os.cpu_count() or 2)))
        deadline = time.time() + OPT["stop_after"] * 3600 if OPT["stop_after"] else None
        videos = [i for i in ids if ITEMS[i]["kind"] == "video"]
        if deadline:  # not everything will fit, so the biggest savings go first
            worth = {i: video_saving(video_info(ITEMS[i]["path"]), ITEMS[i]["size"], OPT["height"], OPT["fps"])[0] for i in videos}
            videos.sort(key=lambda i: worth[i], reverse=True)
        elif OPT["replace"]:  # smallest first, so space is freed before the big ones need it
            videos.sort(key=lambda i: ITEMS[i]["size"])
        replaced = []
        if OPT["replace"]:
            JOB["recycled"] = {"ok": 0, "failed": 0, "msg": "", "replaced": True}

        def replace(item):
            if item.get("status") not in ("ok", "done") or item.get("warn") or not item.get("new_path"):
                return
            ok, msg = replace_original(item["id"])
            with LOCK:
                if ok:
                    replaced.append(item["id"])
                    JOB["recycled"]["ok"] += 1
                else:
                    JOB["recycled"]["failed"] += 1
                    JOB["recycled"]["msg"] = JOB["recycled"]["msg"] or msg

        def in_time(work, item, *args):
            if deadline and time.time() >= deadline:
                item.update(status="cancelled", msg="time was up - run again to continue")
                with LOCK:
                    JOB["results"].append(dict(item))
                return
            work(item, *args)
            if OPT["replace"]:
                try:
                    replace(item)
                except Exception as e:  # noqa
                    LOG.warning("removing an original failed: %s: %s", item["path"], e, exc_info=True)

        with ThreadPoolExecutor(max_workers=workers) as ex:
            for i in ids:
                if ITEMS[i]["kind"] == "image":
                    ex.submit(in_time, process, ITEMS[i], preset)
        for i in videos:  # one at a time: the encoder already uses the whole processor or card
            in_time(process_video, ITEMS[i])
    finally:
        meta["finished"] = time.time()
        write_report(meta)
        append_history(meta)
        db_commit()
        cancelled = JOB["cancel"].is_set()
        db_run_end(meta.get("db_id"), "cancelled" if cancelled else "finished")
        cnt = {}
        for r in meta["rows"]:
            cnt[r["status"]] = cnt.get(r["status"], 0) + 1
        LOG.info("run %s %s: %s", meta["id"], "cancelled" if cancelled else "finished", cnt)
        try:
            if OPT["recycle"] and not cancelled:
                recycle_originals(ids, meta)
        except Exception as e:  # noqa
            LOG.warning("removing originals failed: %s", e, exc_info=True)
        if OPT["replace"] and replaced:  # marked last, so the history still counts what was saved
            for i in replaced:
                ITEMS[i]["status"] = "deleted"
            write_report(meta)
        keep_awake(False)
        JOB["running"] = False
        after_run(cancelled)


def disk_warning(ids, outdir, replace=False):
    need = {}
    for i in ids:
        it = ITEMS[i]
        folder = outdir or os.path.dirname(it["path"])
        try:
            dev = os.stat(folder).st_dev
        except OSError:
            continue
        cur = need.setdefault(dev, [folder, 0.0])
        copy = it["size"] * (0.35 if it["kind"] == "image" else 0.6)
        if replace and os.stat(os.path.dirname(it["path"])).st_dev == dev:
            cur[1] = max(cur[1], copy)  # each original makes room for the next: only the biggest copy counts
        else:
            cur[1] += copy
    msgs = []
    for folder, nb in need.values():
        try:
            free = shutil.disk_usage(folder).free
        except OSError:
            continue
        if free < nb + 256 * 1024 * 1024:
            msgs.append("%s has only %s free; this run may need up to about %s." % (folder, fmt_bytes(free), fmt_bytes(nb)))
    return "\n".join(msgs)
