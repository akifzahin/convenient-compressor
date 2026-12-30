from compressor import skiptest
from conftest import start_and_wait
from test_compress import _ids


def test_guess_uses_real_pieces(video_dir, ffmpeg, monkeypatch):
    monkeypatch.setattr(skiptest, "MIN_SECONDS", 2)
    monkeypatch.setattr(skiptest, "PIECE_SECONDS", 1)
    path = video_dir + "/v.mp4"
    with open(path, "rb") as f:
        size = len(f.read())
    ratio = skiptest.guess_ratio(ffmpeg, path, size, "gameplay", "cpu", {}, None, __import__("threading").Event())
    assert ratio is not None and 0 < ratio < 5


def test_short_videos_are_not_tested(video_dir, ffmpeg):
    assert skiptest.guess_ratio(ffmpeg, video_dir + "/v.mp4", 1000, "gameplay", "cpu", {}, None, None) is None


def test_skipped_video_can_be_compressed_anyway(api, wait_idle, video_dir, monkeypatch):
    monkeypatch.setattr(skiptest, "guess_ratio", lambda *a: 1.2)
    ids = _ids(api, "video", video_dir)
    first = start_and_wait(api, wait_idle, ids, {"skip_test": True})["results"][0]
    assert first["status"] == "skipped" and first["test_skip"]
    second = start_and_wait(api, wait_idle, ids, {"skip_test": False})["results"][0]
    assert second["status"] in ("ok", "kept") and not second.get("test_skip")


def test_good_guess_compresses_as_usual(api, wait_idle, video_dir, monkeypatch):
    monkeypatch.setattr(skiptest, "guess_ratio", lambda *a: 0.4)
    result = start_and_wait(api, wait_idle, _ids(api, "video", video_dir), {"skip_test": True})["results"][0]
    assert result["status"] in ("ok", "kept")
