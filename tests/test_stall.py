import sys
import threading
import time

import pytest

from compressor import ffmpeg


def run(code):
    return ffmpeg._run_ff([sys.executable, "-u", "-c", code], {}, threading.Event(), 100)


def test_a_file_that_makes_no_progress_is_given_up(monkeypatch):
    monkeypatch.setattr(ffmpeg, "STALL", 2)
    with pytest.raises(ffmpeg.Stalled, match="skipped"):
        run("import time\nwhile True:\n print('frame=0'); time.sleep(0.2)")


def test_a_slow_file_that_keeps_moving_is_left_to_finish(monkeypatch):
    monkeypatch.setattr(ffmpeg, "STALL", 2)
    rc, _errs = run("import time\nfor n in range(8):\n print('frame=%d' % n); time.sleep(0.5)")
    assert rc == 0


def test_stop_works_while_ffmpeg_is_silent():
    cancel = threading.Event()
    threading.Timer(1, cancel.set).start()
    start = time.time()
    with pytest.raises(ffmpeg.Cancelled):
        ffmpeg._run_ff([sys.executable, "-c", "import time; time.sleep(60)"], {}, cancel, 100)
    assert time.time() - start < 15


def test_the_copy_uses_a_clock_that_fits_long_still_frames(monkeypatch):
    monkeypatch.setattr(ffmpeg, "ff_encoders", lambda ff: {"libx264", "libx265"})
    cmd = ffmpeg.ff_cmd("ffmpeg", "a.mp4", "b.mp4", "balanced", "cpu", {})
    assert cmd[cmd.index("-video_track_timescale") + 1] == "90000"
