import os
import time

import pytest

from compressor import delete


def test_a_file_too_big_for_the_recycle_bin_is_refused(tmp_path, monkeypatch):
    f = tmp_path / "big.mp4"
    f.write_bytes(b"x" * 100)
    monkeypatch.setattr(delete, "bin_room", lambda p: 99)
    with pytest.raises(OSError, match="no room"):
        delete.check_room(str(f), {})
    monkeypatch.setattr(delete, "bin_room", lambda p: None)  # Windows has no size recorded
    delete.check_room(str(f), {})


def test_the_bin_is_measured_once_and_fills_up(tmp_path, monkeypatch):
    f = tmp_path / "a.png"
    f.write_bytes(b"x" * 100)
    asked, rooms = [], {}
    monkeypatch.setattr(delete, "bin_room", lambda p: asked.append(p) or 250)
    delete.check_room(str(f), rooms)
    delete.check_room(str(f), rooms)
    with pytest.raises(OSError, match="no room"):
        delete.check_room(str(f), rooms)
    assert len(asked) == 1


@pytest.mark.skipif(os.name != "nt", reason="the Windows Recycle Bin")
def test_many_files_go_to_the_recycle_bin_together(tmp_path):
    paths = [str(tmp_path / ("file %d.txt" % n)) for n in range(5)]
    for p in paths:
        with open(p, "w") as f:
            f.write("x")
    gone = str(tmp_path / "missing.txt")
    out = delete.win_recycle(paths + [gone])
    assert [out[p] for p in paths] == [None] * 5 and "gone" in out[gone]
    assert not any(os.path.exists(p) for p in paths)


def test_one_slow_file_does_not_hold_the_counter(monkeypatch):
    seen = []

    def check(i):
        if i == 0:  # the first file waits until the others are counted
            for _ in range(500):
                if delete.PROGRESS["done"] >= 3:
                    break
                time.sleep(0.01)
            seen.append(delete.PROGRESS["done"])
        return "kept %d" % i

    monkeypatch.setattr(delete, "_check_delete", check)
    out = delete.delete_originals([0, 1, 2, 3], False)
    assert seen == [3]
    assert [r["msg"] for r in out] == ["kept 0", "kept 1", "kept 2", "kept 3"]
