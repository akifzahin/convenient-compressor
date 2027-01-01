"""Things that once let an original be removed without a good copy of it, and other review findings."""
import os
import subprocess

from PIL import Image, ImageDraw

from compressor import core, delete, ffmpeg as ff_mod, images, probe, state


def _item(i, path, kind="image"):
    core.ITEMS[i] = {"id": i, "path": str(path), "name": os.path.basename(str(path)), "size": os.path.getsize(path),
                     "kind": kind, "status": "pending", "new_size": None, "msg": "", "q": "", "psnr": None}
    return core.ITEMS[i]


def _run(ffmpeg, *args):
    subprocess.run([ffmpeg, "-loglevel", "error", "-y"] + [str(a) for a in args], check=True)


def _card(text):
    im = Image.new("RGB", (1280, 720), (30, 30, 40))
    draw = ImageDraw.Draw(im)
    draw.rectangle([100, 100, 700, 500], fill=(200, 120, 60))
    draw.text((900, 600), text, fill="white")
    return im


def test_same_name_different_type_gets_its_own_copy(tmp_path):
    _card("one").save(tmp_path / "a.png")
    _card("two").save(tmp_path / "a.bmp")
    made = []
    for i, name in ((901, "a.png"), (902, "a.bmp")):
        it = _item(i, tmp_path / name)
        it["dupstem"] = True
        images.process(it, "balanced")
        assert it["status"] == "ok", it["msg"]
        made.append(it["new_path"])
    assert made[0] != made[1]


def test_16_bit_pictures_keep_their_shades(tmp_path):
    ramp = Image.new("I;16", (512, 64))
    ramp.putdata([x * 128 for _y in range(64) for x in range(512)])
    ramp.save(tmp_path / "deep.png")
    it = _item(903, tmp_path / "deep.png")
    images.process(it, "balanced")
    with Image.open(it["new_path"]) as out:
        shade = out.convert("L").getpixel((128, 10))
    assert 55 <= shade <= 73  # a quarter of the way along the ramp is dark, not white


def test_files_with_several_pictures_are_left_alone(tmp_path):
    pages = [Image.new("RGB", (300, 200), c) for c in ("red", "green", "blue")]
    for i, name in ((904, "pages.tif"), (905, "moving.png")):
        pages[0].save(tmp_path / name, save_all=True, append_images=pages[1:])
        it = _item(i, tmp_path / name)
        images.process(it, "balanced")
        assert it["status"] == "skipped" and "several pages" in it["msg"]


def test_a_quality_warning_is_remembered(tmp_path, monkeypatch):
    Image.effect_noise((600, 400), 30).convert("RGB").save(tmp_path / "noisy.png")
    monkeypatch.setitem(core.PRESETS, "max", dict(core.PRESETS["max"], ladder=[5], min_psnr=60.0))
    for i, want in ((906, "warn"), (907, "done")):
        it = _item(i, tmp_path / "noisy.png")
        images.process(it, "max")
        assert it["status"] == want and it["warn"]
        assert "quality warning" in delete._check_delete(i)


def test_a_short_copy_of_an_avi_is_caught(tmp_path, ffmpeg):
    long, short = tmp_path / "long.avi", tmp_path / "short.mp4"
    _run(ffmpeg, "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30", "-t", "10", "-c:v", "mpeg4", "-q:v", "2", long)
    _run(ffmpeg, "-i", long, "-t", "1", "-c:v", "libx264", short)
    it = _item(908, long, "video")
    it.update(status="ok", new_path=str(short), new_size=os.path.getsize(short), mtime_ns=os.stat(long).st_mtime_ns)
    assert "different length" in delete._check_delete(908)


def test_1080p_means_the_short_side(tmp_path, ffmpeg):
    for name, size, want in (("up.mp4", "720x1600", (720, 1600)), ("tall.mp4", "1440x2560", (1080, 1920)),
                             ("wide.mp4", "2560x1440", (1920, 1080))):
        src, out = tmp_path / name, tmp_path / ("o_" + name)
        _run(ffmpeg, "-f", "lavfi", "-i", "testsrc2=size=%s:rate=10" % size, "-t", "0.5", "-c:v", "libx264",
             "-pix_fmt", "yuv420p", src)
        spec = {"h": 1080, "fps": 0, "crf": 30, "audio": "keep"}
        subprocess.run(ff_mod.ff_cmd(ffmpeg, str(src), str(out), spec, "cpu", probe.probe_video(str(src))),
                       check=True, capture_output=True)
        info = probe.probe_video(str(out))
        assert (info["w"], info["h"]) == want


def test_hdr_is_seen_in_mkv(tmp_path, ffmpeg):
    path = tmp_path / "hdr.mkv"
    # setparams marks the frames themselves: newer FFmpeg versions take the file's colour tags from them
    _run(ffmpeg, "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30", "-t", "1", "-vf",
         "setparams=color_primaries=bt2020:color_trc=smpte2084:colorspace=bt2020nc", "-c:v", "libx265", "-x265-params",
         "log-level=error:colorprim=bt2020:transfer=smpte2084:colormatrix=bt2020nc", "-color_primaries", "bt2020",
         "-color_trc", "smpte2084", "-colorspace", "bt2020nc", "-pix_fmt", "yuv420p10le", path)
    assert probe.probe_video(str(path)).get("hdr") == "HDR10"


def test_other_video_settings_do_not_count_as_done(tmp_path):
    src, out = tmp_path / "v.mp4", tmp_path / "v_cc1080p.mp4"
    src.write_bytes(b"x" * 1000)
    out.write_bytes(b"y" * 100)
    st = os.stat(src)
    os.utime(out, ns=(st.st_atime_ns, st.st_mtime_ns))
    state.db_put({"path": str(src), "kind": "video", "size": 1000, "mtime_ns": st.st_mtime_ns, "status": "ok",
                  "new_path": str(out), "new_size": 100}, "first settings")
    item = {"path": str(src), "size": 1000}
    assert state.already_done(item, "_cc1080p", ".mp4", "first settings", "", strict=True)["status"] == "done"
    assert state.already_done(item, "_cc1080p", ".mp4", "new settings", "", strict=True) is None


def test_an_old_white_copy_of_a_16_bit_picture_is_not_trusted(tmp_path):
    ramp = Image.new("I;16", (512, 64))
    ramp.putdata([x * 128 for _y in range(64) for x in range(512)])
    ramp.save(tmp_path / "deep.png")
    Image.new("RGB", (512, 64), "white").save(tmp_path / "deep.webp")  # what older versions made
    it = _item(909, tmp_path / "deep.png")
    it.update(status="done", new_path=str(tmp_path / "deep.webp"), new_size=os.path.getsize(tmp_path / "deep.webp"),
              mtime_ns=os.stat(tmp_path / "deep.png").st_mtime_ns)
    assert "doesn't look like" in delete._check_delete(909)
