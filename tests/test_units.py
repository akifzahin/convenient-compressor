"""Small pure-function tests: no server, no files."""
import convenient_compressor as S


def test_fmt_bytes():
    assert S.fmt_bytes(None) == ""
    assert S.fmt_bytes(512) == "512 B"
    assert S.fmt_bytes(1024) == "1.00 KB"
    assert S.fmt_bytes(5 * 1024 ** 3) == "5.00 GB"


def test_output_suffix_regex_recognises_our_own_files():
    for stem in ("clip_480p", "clip_1080p_gpu", "clip_480p_h264", "clip_480p_slow_h264_2", "clip_4k_hevc"):
        assert S.OUT_SUFFIX_RE.search(stem), stem
    assert not S.OUT_SUFFIX_RE.search("holiday_video")


def test_defaults_are_sane():
    assert S.OPT["imgfmt"] == "webp" and S.OPT["vcodec"] == "hevc" and S.OPT["protect"] is True
    assert set(S.JPEG_LADDER) == {"max", "balanced", "high", "archive"}
    assert {"gameplay", "balanced", "high", "keep4k"} <= set(S.FF_PRESETS)
