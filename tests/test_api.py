"""Tests that talk to the real HTTP server (token, scan, folders, settings, history)."""
import os
import urllib.error

import pytest


def test_ping_works_with_token(api):
    assert api("/api/ping")


def test_wrong_token_is_forbidden(api):
    with pytest.raises(urllib.error.HTTPError) as e:
        api("/api/ping", token="nope")
    assert e.value.code == 403


def test_missing_token_is_forbidden(api):
    with pytest.raises(urllib.error.HTTPError) as e:
        api("/api/ping", token=None)
    assert e.value.code == 403


def test_foreign_host_header_is_forbidden(api):
    with pytest.raises(urllib.error.HTTPError) as e:
        api("/api/ping", host="evil.example.com")
    assert e.value.code == 403


def test_scan_finds_images_with_mtime(api, photos):
    r = api("/api/scan", {"kind": "image", "folders": [photos], "recursive": True})
    assert len(r["items"]) == 4
    assert all("mtime" in i for i in r["items"])


def test_scan_finds_video(api, video_dir):
    r = api("/api/scan", {"kind": "video", "folders": [video_dir], "recursive": True})
    assert len(r["items"]) == 1


def test_scan_ignores_unrelated_files(api, tmp_path):
    (tmp_path / "notes.txt").write_text("hi")
    r = api("/api/scan", {"kind": "image", "folders": [str(tmp_path)], "recursive": True})
    assert r["items"] == []


def test_listdir_counts_media(api, photos):
    d = api("/api/listdir", {"path": photos})
    assert d["media"] == 4 and d["parent"]


def test_listdir_roots(api):
    d = api("/api/listdir", {"path": ""})
    assert len(d["dirs"]) > 0 and d["parent"] is None


def test_listdir_error(api):
    assert "error" in api("/api/listdir", {"path": os.path.join("no", "such", "folder")})


def test_settings_whitelist(api):
    r = api("/api/settings", {"set": {"outdir": "/x", "protect": False, "evil": 1}})
    assert r["settings"] == {"outdir": "/x", "protect": False}
    assert api("/api/settings", {})["settings"] == {"outdir": "/x", "protect": False}


def test_listdir_returns_media_files(api, photos):
    d = api("/api/listdir", {"path": photos})
    names = [f["name"] for f in d["files"]]
    assert len(d["files"]) == d["media"] == 4 and d["more"] == 0
    assert all(f["kind"] in ("image", "video") and f["size"] > 0 and os.path.isfile(f["path"]) for f in d["files"])
    assert names == sorted(names, key=str.lower)


def test_scan_both_kinds_in_one_pass(api, tmp_path):
    deep = tmp_path / "a" / "b" / "c"
    deep.mkdir(parents=True)
    (deep / "clip.mp4").write_bytes(b"x" * 10)
    (deep / "shot.png").write_bytes(b"y" * 5)
    (deep / "shot_ccsmall.jpg").write_bytes(b"z")  # our own output, skipped
    (deep / "notes.txt").write_text("hi")
    r = api("/api/scan", {"kind": "both", "folders": [str(tmp_path)], "recursive": True})
    kinds = sorted(i["kind"] for i in r["items"])
    assert kinds == ["image", "video"]
    assert all(i["mtime"] > 0 and i["size"] > 0 for i in r["items"])


def test_scan_not_recursive_stays_in_top_folder(api, tmp_path):
    (tmp_path / "top.png").write_bytes(b"y")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "deep.png").write_bytes(b"y")
    r = api("/api/scan", {"kind": "both", "folders": [str(tmp_path)], "recursive": False})
    assert [i["name"] for i in r["items"]] == ["top.png"]


def _wait_scan(api, tries=100):
    import time
    for _ in range(tries):
        st = api("/api/scanstatus", {})
        if st["state"] != "scanning":
            return st
        time.sleep(0.1)
    raise AssertionError("scan did not finish")


def test_background_scan_reports_and_returns_items(api, tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "clip.mp4").write_bytes(b"x" * 10)
    (tmp_path / "a" / "shot.png").write_bytes(b"y" * 5)
    assert api("/api/scanstart", {"kind": "both", "folders": [str(tmp_path)], "recursive": True}) == {"ok": True}
    st = _wait_scan(api)
    assert st["state"] == "done"
    assert st["images"] == 1 and st["videos"] == 1 and st["bytes"] == 15
    assert sorted(i["kind"] for i in st["items"]) == ["image", "video"]


def test_background_scan_cancel(api, tmp_path):
    for n in range(50):
        d = tmp_path / ("d%d" % n)
        d.mkdir()
        (d / "p.png").write_bytes(b"y")
    api("/api/scanstart", {"kind": "both", "folders": [str(tmp_path)], "recursive": True})
    api("/api/scancancel", {})
    st = _wait_scan(api)
    assert st["state"] in ("cancelled", "done")


def test_scan_many_folders_in_parallel(api, tmp_path):
    for n in range(120):
        d = tmp_path / ("a%d" % (n % 7)) / ("b%d" % n)
        d.mkdir(parents=True)
        (d / "p.png").write_bytes(b"y" * 3)
    r = api("/api/scan", {"kind": "both", "folders": [str(tmp_path)], "recursive": True})
    assert len(r["items"]) == 120


def find_copies(api, **kinds):
    import time
    r = api("/api/copies", {"start": True, **kinds})
    for _ in range(200):
        if r["state"] != "running":
            break
        time.sleep(0.1)
        r = api("/api/copies")
    assert r["state"] == "done", r
    return r


def test_exact_copies_of_scanned_files(api, tmp_path):
    for name in ("one.png", "two.png"):
        (tmp_path / name).write_bytes(b"same-bytes" * 50)
    (tmp_path / "other.png").write_bytes(b"different" * 50)
    api("/api/scan", {"kind": "both", "folders": [str(tmp_path)], "recursive": True})
    for _ in range(2):  # the second search uses the remembered hashes
        r = find_copies(api)
        assert r["ngroups"] == 1 and r["groups"][0]["type"] == "exact"
        assert len(r["groups"][0]["files"]) == 2


def test_thumb_of_a_scanned_photo(api, photos):
    items = api("/api/scan", {"kind": "image", "folders": [photos], "recursive": True})["items"]
    assert api("/api/thumb", {"id": items[0]["id"]})["src"].startswith("data:image/jpeg;base64,")
    assert api("/api/thumb", {"id": 999999})["src"] == ""


def test_new_folder_for_the_browser(api, tmp_path):
    made = api("/api/mkdir", {"path": str(tmp_path), "name": "Compressed"})["path"]
    assert made == str(tmp_path / "Compressed") and (tmp_path / "Compressed").is_dir()
    for bad in ("", "..", "a/b", "Compressed"):
        assert api("/api/mkdir", {"path": str(tmp_path), "name": bad}).get("error")


def test_viewer_reads_a_scanned_file_in_pieces(api, app, photos):
    import urllib.error
    import urllib.request
    items = api("/api/scan", {"kind": "image", "folders": [photos], "recursive": True})["items"]
    url = "http://127.0.0.1:%d%s" % (app, api("/api/mediaurl", {"id": items[0]["id"]})["url"])
    with open(items[0]["path"], "rb") as f:
        data = f.read()

    def get(u, rng=None):
        req = urllib.request.Request(u, headers={"Range": rng} if rng else {})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read()

    assert get(url) == (200, data)
    assert get(url, "bytes=10-19") == (206, data[10:20])
    assert get(url, "bytes=-5") == (206, data[-5:])
    for bad in (url[:-1] + ("0" if url[-1] != "0" else "1"), url.split("&k=")[0]):
        try:
            get(bad)
            raise AssertionError("opened without its key")
        except urllib.error.HTTPError as e:
            assert e.code == 403


def test_viewer_makes_a_playable_copy(api, app, video_dir):
    import time
    import urllib.request
    item = api("/api/scan", {"kind": "video", "folders": [video_dir], "recursive": True})["items"][0]
    with open(item["path"], "rb") as f:
        before = f.read()
    media = api("/api/mediaurl", {"id": item["id"]})
    assert media["format"]
    state = api("/api/playable", {"id": item["id"], "action": "start"})
    for _ in range(600):
        if state["state"] != "working":
            break
        time.sleep(0.1)
        state = api("/api/playable", {"id": item["id"], "action": "status"})
    assert state["state"] == "ready", state
    url = "http://127.0.0.1:%d%s&copy=1" % (app, media["url"])
    with urllib.request.urlopen(url, timeout=30) as r:
        assert r.headers["Content-Type"] == "video/mp4"
        assert b"ftyp" in r.read(64)
    api("/api/playable", {"id": item["id"], "action": "cancel"})
    assert api("/api/playable", {"id": item["id"], "action": "status"})["state"] == "failed"
    with open(item["path"], "rb") as f:
        assert f.read() == before
