"""Preview and savings-estimate endpoints."""
import time

import pytest


def _first(api, kind, folder):
    return api("/api/scan", {"kind": kind, "folders": [folder], "recursive": True})["items"]


@pytest.mark.parametrize("fmt", ["webp", "jpeg"])
def test_image_preview(api, photos, fmt):
    img = _first(api, "image", photos)[0]
    p = api("/api/preview", {"id": img["id"], "preset": "balanced", "imgfmt": fmt})
    assert p.get("kind") == "image", p
    assert p["before"].startswith("data:image/png")


@pytest.mark.parametrize("mode,codec", [("cpu", "h264"), ("gpu", "hevc")])
def test_video_preview(api, video_dir, mode, codec):
    v = _first(api, "video", video_dir)[0]
    p = api("/api/preview", {"id": v["id"], "vpreset": "gameplay", "vmode": mode, "vcodec": codec})
    assert p.get("kind") == "video", p  # gpu falls back to cpu when there is no NVIDIA card
    assert p["ratio"] is not None


def test_estimate_jpeg_and_h264(api, photos, video_dir):
    ids = [i["id"] for i in _first(api, "image", photos)] + [_first(api, "video", video_dir)[0]["id"]]
    api("/api/qestart", {"ids": ids, "preset": "balanced", "vpreset": "gameplay", "vmode": "cpu",
                         "imgfmt": "jpeg", "vcodec": "h264"})
    s = {}
    for _ in range(120):
        s = api("/api/qestatus")
        if s["state"] != "running":
            break
        time.sleep(0.5)
    assert s["state"] == "done"
    assert s["result"]["images"] and s["result"]["videos"]


def test_video_settings_and_special_check(api, video_dir, photos):
    v = _first(api, "video", video_dir)[0]
    spec = {"h": 720, "fps": 30, "crf": 28, "audio": "remove"}
    p = api("/api/preview", {"id": v["id"], "video": spec, "vmode": "cpu", "vcodec": "h264"})
    assert p.get("kind") == "video", p
    ids = [i["id"] for i in _first(api, "image", photos)]
    for _ in range(60):
        s = api("/api/special", {"ids": ids})
        if not s["running"]:
            break
        time.sleep(0.2)
    assert s["done"] == len(ids)
