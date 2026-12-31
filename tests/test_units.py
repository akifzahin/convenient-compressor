"""Small pure-function tests: no server, no files."""
import os
import pytest
from conftest import S


def test_fmt_bytes():
    assert S.fmt_bytes(None) == ""
    assert S.fmt_bytes(512) == "512 B"
    assert S.fmt_bytes(1024) == "1.00 KB"
    assert S.fmt_bytes(5 * 1024 ** 3) == "5.00 GB"


def test_output_suffix_regex_recognises_our_own_files():
    for stem in ("clip_cc480p", "clip_cc1080p_gpu", "clip_cc480p_h264", "clip_cc480p_slow_h264_2", "clip_cc4k_hevc", "shot_ccsmall"):
        assert S.OUT_SUFFIX_RE.search(stem), stem
    for stem in ("holiday_video", "vid_720p", "movie_1080p", "shot_small"):
        assert not S.OUT_SUFFIX_RE.search(stem), stem


def test_defaults_are_sane():
    assert S.OPT["imgfmt"] == "webp" and S.OPT["vcodec"] == "hevc" and S.OPT["protect"] is True
    assert set(S.JPEG_LADDER) == {"max", "balanced", "high", "archive"}
    assert {"gameplay", "balanced", "high", "keep4k"} <= set(S.FF_PRESETS)


def test_copies_delete_permanent_removes_the_copy_and_keeps_one(tmp_path):
    from compressor import copies

    a, b = tmp_path / "a.bin", tmp_path / "b.bin"
    a.write_bytes(b"x" * 10)
    b.write_bytes(b"x" * 10)
    files = [{"p": str(p), "ns": p.stat().st_mtime_ns, "size": 10} for p in (a, b)]
    copies.COPIES["groups"] = [{"id": 0, "type": "exact", "files": files}]
    res = copies.remove([[0, 1]], permanent=True)
    assert res[0]["ok"] and not b.exists() and a.exists()
    res = copies.remove([[0, 0]], permanent=True)
    assert not res[0]["ok"] and a.exists()


def test_scan_all_raises_when_cancelled(tmp_path):
    import threading
    from compressor.core import Cancelled
    from compressor.images import scan_all
    (tmp_path / "p.png").write_bytes(b"y")
    ev = threading.Event()
    ev.set()
    with pytest.raises(Cancelled):
        scan_all([str(tmp_path)], True, ("image",), (), None, ev)


def test_pick_build_prefers_newest_release_and_falls_back_to_master():
    a, b, c = "a" * 64, "b" * 64, "c" * 64
    listing = "%s  ffmpeg-master-latest-win64-gpl.zip\n%s  ffmpeg-n7.1-latest-win64-gpl-7.1.zip\n" % (a, b)
    listing += "%s  ffmpeg-n10.0-latest-win64-gpl-10.0.zip\n%s  ffmpeg-n10.0-latest-win64-gpl-shared-10.0.zip\n" % (c, a)
    assert S.pick_build(listing) == ("ffmpeg-n10.0-latest-win64-gpl-10.0.zip", c)
    assert S.pick_build("%s  ffmpeg-master-latest-win64-gpl.zip\n" % a) == ("ffmpeg-master-latest-win64-gpl.zip", a)


def test_resizing_stays_on_the_card_only_when_safe(monkeypatch):
    from compressor import ffmpeg

    monkeypatch.setattr(ffmpeg, "ff_encoders", lambda ff: {"hevc_nvenc", "libx265"})
    info = {"c": "H.264", "rot": False, "f": 30}
    assert ffmpeg.card_can_resize("gpu", info)
    assert not ffmpeg.card_can_resize("cpu", info)
    assert not ffmpeg.card_can_resize("gpu", dict(info, rot=True))  # phone video held upright
    assert not ffmpeg.card_can_resize("gpu", {})
    spec = {"h": 720, "fps": 0, "crf": 26, "audio": "keep"}
    on = " ".join(ffmpeg.ff_cmd("ff", "a.mp4", "b.mp4", spec, "gpu", info, codec="hevc", on_card=True))
    assert "scale_cuda=" in on and "-pix_fmt" not in on and "-hwaccel cuda" in on
    off = " ".join(ffmpeg.ff_cmd("ff", "a.mp4", "b.mp4", spec, "gpu", info, codec="hevc"))
    assert "scale_cuda" not in off and "-pix_fmt yuv420p" in off


def test_savings_guess_tells_bloated_from_efficient():
    from compressor import insights

    info = {"w": 1920, "h": 1080, "f": 30, "d": 600}
    bloated = 600 * 20_000_000 // 8  # 20 Mbit/s
    saved, verdict = insights.video_saving(info, bloated)
    assert verdict == "worth" and 0.7 * bloated < saved < 0.85 * bloated
    assert insights.video_saving(info, 600 * 4_000_000 // 8) == (0, "worth")  # low size is not a reason to leave it out
    assert insights.video_saving(info, 600 * 4_000_000 // 8, height=480)[0] > 0  # a smaller picture needs less
    assert insights.video_saving({}, 1000) == (400, "worth")
    assert insights.image_saving("a.heic", 10**6) == (0, "efficient")


def test_a_cut_down_ffmpeg_is_passed_over(monkeypatch, tmp_path):
    from compressor import ffmpeg

    exe = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    cut_down, full = str(tmp_path / "anaconda" / exe), str(tmp_path / "data" / "ffmpeg" / exe)
    for p in (cut_down, full):
        os.makedirs(os.path.dirname(p))
        open(p, "w").close()
    monkeypatch.setattr(ffmpeg, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(ffmpeg, "APP_DIR", str(tmp_path / "app"))
    monkeypatch.setattr(ffmpeg, "ff_custom", lambda: "")
    monkeypatch.setattr(ffmpeg.shutil, "which", lambda name: cut_down)
    monkeypatch.setattr(ffmpeg, "ff_encoders", lambda ff: {"libx264", "libx265"} if ff == full else {"mpeg4"})
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "none"))
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "none"))
    assert ffmpeg.find_ffmpeg() == full
    os.remove(full)
    assert ffmpeg.find_ffmpeg() == ""


def test_an_older_ffmpeg_is_fetched_when_the_driver_is_too_old(monkeypatch, tmp_path):
    import io
    import urllib.request

    from compressor import ffmpeg

    newest, older = "ffmpeg-n9.1-latest-win64-gpl-9.1.zip", "ffmpeg-n8.1-latest-win64-gpl-8.1.zip"
    listing = "%s  %s\n%s  %s\n" % ("a" * 64, older, "b" * 64, newest)

    def fetch(name, want, folder, log, prog):
        (tmp_path / folder / "ffmpeg.exe").write_text(name)

    monkeypatch.setattr(ffmpeg, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(ffmpeg, "FF_ANY_OS", [True])
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: io.BytesIO(listing.encode()))
    monkeypatch.setattr(ffmpeg, "_fetch", fetch)
    monkeypatch.setattr(ffmpeg, "ff_too_new", lambda exe: open(exe).read() == newest)
    monkeypatch.setattr(ffmpeg.shutil, "which", lambda name: "nvidia-smi")
    monkeypatch.setattr(ffmpeg.subprocess, "run", lambda *a, **k: type("R", (), {"returncode": 0})())
    monkeypatch.setattr(ffmpeg, "CARD_OS", [True])
    with open(ffmpeg.install_ffmpeg(log=lambda m: None)) as f:
        assert f.read() == older


def test_start_downloads_for_the_card_only_once(monkeypatch, tmp_path):
    from compressor import ffmpeg

    monkeypatch.setattr(ffmpeg, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(ffmpeg, "CARD_OS", [True])
    monkeypatch.setattr(ffmpeg, "FF_CUSTOM", [""])
    assert ffmpeg.ff_fixable()
    (tmp_path / "ffmpeg").mkdir()
    (tmp_path / "ffmpeg" / "card_checked").write_text("ok")
    assert not ffmpeg.ff_fixable()


def test_downloads_named_like_copies_are_still_found(tmp_path):
    from compressor.images import scan_all
    for name in ("vid_720p.mp4", "clip.mp4", "clip_720p.mp4", "mine_cc720p.mp4", "shot_small.jpg", "p.png", "p_small.jpg"):
        (tmp_path / name).write_bytes(b"x")
        os.utime(tmp_path / name, (1000000, 1000000))
    for name in ("clip.mp4", "p.png"):  # originals are bigger than their copies
        (tmp_path / name).write_bytes(b"original")
        os.utime(tmp_path / name, (1000000, 1000000))
    (tmp_path / "clip_1080p.mp4").write_bytes(b"x")  # a download beside a file it did not come from
    found = scan_all([str(tmp_path)], True)
    assert [os.path.basename(p) for p, _, _ in found["video"]] == ["clip.mp4", "clip_1080p.mp4", "vid_720p.mp4"]
    assert [os.path.basename(p) for p, _, _ in found["image"]] == ["p.png", "shot_small.jpg"]
