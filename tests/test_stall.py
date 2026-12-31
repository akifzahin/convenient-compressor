import sys
import threading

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
