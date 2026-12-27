"""End-to-end: real files are compressed by the real engine."""
import os
import time

from conftest import S
from conftest import start_and_wait


def _ids(api, kind, folder):
    return [i["id"] for i in api("/api/scan", {"kind": kind, "folders": [folder], "recursive": True})["items"]]


def test_default_webp_run(api, wait_idle, photos):
    s = start_and_wait(api, wait_idle, _ids(api, "image", photos))
    outs = [x.get("new_path") or "" for x in s["results"]]
    assert sum(o.endswith(".webp") for o in outs) == 4  # WebP keeps transparency, so alpha.png is converted too


def test_jpeg_output_named_small_jpg(api, wait_idle, photos):
    s = start_and_wait(api, wait_idle, _ids(api, "image", photos), {"imgfmt": "jpeg"})
    res = {x["name"]: x for x in s["results"]}
    for n in range(3):
        assert os.path.basename(res["p%d.png" % n]["new_path"]) == "p%d_small.jpg" % n


def test_alpha_png_is_skipped_for_jpeg(api, wait_idle, photos):
    s = start_and_wait(api, wait_idle, _ids(api, "image", photos), {"imgfmt": "jpeg"})
    res = {x["name"]: x for x in s["results"]}
    assert res["alpha.png"]["status"] == "skipped"


def test_rescan_ignores_our_own_jpeg_outputs(api, wait_idle, photos):
    start_and_wait(api, wait_idle, _ids(api, "image", photos), {"imgfmt": "jpeg"})
    assert len(_ids(api, "image", photos)) == 4


def test_second_run_skips_finished_files(api, wait_idle, photos):
    ids = _ids(api, "image", photos)
    start_and_wait(api, wait_idle, ids, {"imgfmt": "jpeg"})
    s = start_and_wait(api, wait_idle, _ids(api, "image", photos), {"imgfmt": "jpeg"})
    assert sum(x.get("msg") == "already compressed earlier" for x in s["results"]) == 3


def test_run_writes_history(api, wait_idle, photos):
    start_and_wait(api, wait_idle, _ids(api, "image", photos))
    with open(os.path.join(S.REPORT_DIR, "history.csv"), encoding="utf-8-sig") as f:
        assert len(f.read().splitlines()) == 2  # header and this run


def test_video_h264_suffix(api, wait_idle, video_dir):
    ids = _ids(api, "video", video_dir)
    s = start_and_wait(api, wait_idle, ids, {"vcodec": "h264", "vmode": "cpu", "protect": True})
    r = {x["name"]: x for x in s["results"]}["v.mp4"]
    assert r["status"] in ("ok", "kept")
    if r["status"] == "ok":
        assert r["new_path"].endswith("_480p_h264.mp4")


def test_video_rescan_ignores_output(api, wait_idle, video_dir):
    start_and_wait(api, wait_idle, _ids(api, "video", video_dir), {"vcodec": "h264", "vmode": "cpu"})
    assert len(_ids(api, "video", video_dir)) == 1


def test_probe_reads_mp4_header(video_dir):
    info = S.probe_video(os.path.join(video_dir, "v.mp4"))
    assert (info["w"], info["h"], info["c"]) == (1280, 720, "H.264")


def test_video_spec_and_photo_size_name_and_resize(api, wait_idle, video_dir):
    ids = _ids(api, "video", video_dir)
    s = start_and_wait(api, wait_idle, ids, {"vcodec": "h264", "vmode": "cpu"},
                       video={"h": 480, "fps": 30, "crf": 28, "audio": "small"})
    r = s["results"][0]
    assert r["status"] == "ok", r
    assert r["new_path"].endswith("_480p_h264.mp4")


def test_originals_are_removed_only_when_asked(api, wait_idle, photos):
    import os

    ids = _ids(api, "image", photos)
    s = start_and_wait(api, wait_idle, ids, {"imgfmt": "jpeg", "recycle": True, "maxside": 1920})
    done = [r for r in s["results"] if r["status"] == "ok"]
    assert done and s["recycled"]["ok"] == len(done), s["recycled"]
    assert all(not os.path.exists(r["path"]) and os.path.exists(r["new_path"]) for r in done)
    assert all(os.path.exists(r["path"]) for r in s["results"] if r["status"] != "ok")


def test_time_limit_leaves_the_rest_for_next_time(api, wait_idle, photos, monkeypatch):
    res = api("/api/scan", {"kind": "both", "folders": [photos], "recursive": True})
    ids = [i["id"] for i in res["items"]]
    clock = [1000.0]
    real = S.run_job.__globals__["time"]

    class Later:
        def time(self):
            clock[0] += 7200  # each look at the clock is two hours later
            return clock[0]

        def __getattr__(self, name):
            return getattr(real, name)

    job_globals = S.run_job.__globals__
    monkeypatch.setitem(job_globals, "time", Later())
    done = start_and_wait(api, wait_idle, ids, {"stop_after": 1})
    assert {r["status"] for r in done["results"]} == {"cancelled"} and len(done["results"]) == len(ids)


def test_savings_are_worked_out_for_scanned_files(api, photos):
    api("/api/scan", {"kind": "both", "folders": [photos], "recursive": True})
    r = api("/api/savings", {"start": True})
    for _ in range(100):
        if r["state"] == "done":
            break
        time.sleep(0.1)
        r = api("/api/savings")
    assert len(r["items"]) == 4 and all(v[1] == "worth" for v in r["items"].values())


def test_compare_and_tally_after_a_run(api, wait_idle, photos):
    ids = _ids(api, "image", photos)
    start_and_wait(api, wait_idle, ids)
    tally = api("/api/tally")
    assert tally["files"] >= 4 and tally["saved"] > 0
    seen = [api("/api/compare", {"id": i}) for i in ids]
    good = [c for c in seen if not c.get("error")]
    assert good and all(c["before"].startswith("data:image/png") and c["after"].startswith("data:image/png") for c in good)
    assert api("/api/compare", {"id": 10**9}).get("error")


def test_log_has_this_runs_lines(api, wait_idle, photos):
    ids = _ids(api, "image", photos)
    start_and_wait(api, wait_idle, ids)
    lines = api("/api/log")["lines"]
    assert any(" done " in line["text"] for line in lines)
    assert all(line["level"] and line["text"] for line in lines)


def test_output_folder_gets_every_file_in_the_same_subfolders(api, wait_idle, photos, tmp_path):
    os.makedirs(os.path.join(photos, "trip"))
    os.replace(os.path.join(photos, "p2.png"), os.path.join(photos, "trip", "p2.png"))
    out = os.path.join(photos, "compressed")  # inside the chosen folder, like D:\stuff\compressed
    for _ in range(2):  # a second run must not nest the output folder inside itself or make more copies
        ids = _ids(api, "image", photos)
        s = start_and_wait(api, wait_idle, ids, {"imgfmt": "jpeg", "copy_rest": True}, outdir=out, roots=[photos])
    got = sorted(os.path.relpath(os.path.join(d, f), out).replace("\\", "/") for d, _, fs in os.walk(out) for f in fs)
    assert got == ["alpha.png", "p0_small.jpg", "p1_small.jpg", "trip/p2_small.jpg"]
    assert os.path.isfile(os.path.join(photos, "alpha.png"))  # originals stay where they were
    assert {r["name"]: r for r in s["results"]}["alpha.png"]["copied"]
