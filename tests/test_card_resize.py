from compressor import ffmpeg


def _fake(monkeypatch, bad):
    """Stand in for FFmpeg: files in `bad` fail when resized on the card."""
    used = []

    def cmd(ff, src, out, vkey, mode, info, secs=None, audio_copy=True, codec=None, ss=None, on_card=False):
        used.append(on_card)
        return (src, on_card)

    monkeypatch.setattr(ffmpeg, "ff_cmd", cmd)
    monkeypatch.setattr(ffmpeg, "_run_ff", lambda c, *a: (1, ["Invalid argument"]) if c[1] and c[0] in bad else (0, []))
    monkeypatch.setattr(ffmpeg, "card_can_resize", lambda mode, info: True)
    monkeypatch.setattr(ffmpeg, "_CARD_RESIZE_FAILS", {})
    return used


def _encode(src):
    return ffmpeg.encode_ff("ff", {}, src, "no-such-out.mp4", "balanced", "gpu", {}, None)[0]


def test_one_bad_file_keeps_card_resize_for_the_rest(monkeypatch):
    used = _fake(monkeypatch, {"odd"})
    assert _encode("odd") == 0
    used.clear()
    assert _encode("normal") == 0
    assert used == [True]


def test_card_resize_stops_after_repeated_failures(monkeypatch):
    used = _fake(monkeypatch, {"a", "b", "c", "d"})
    for src in "abc":
        _encode(src)
    used.clear()
    _encode("d")
    assert used == [False]
