import time

import pytest

from compressor import delete


def test_a_file_too_big_for_the_recycle_bin_is_refused(tmp_path, monkeypatch):
    f = tmp_path / "big.mp4"
    f.write_bytes(b"x" * 100)
    monkeypatch.setattr(delete, "bin_room", lambda p: 99)
    with pytest.raises(OSError, match="no room"):
        delete.check_room(str(f))
    for room in (100, None):  # fits, or Windows has no size recorded
        monkeypatch.setattr(delete, "bin_room", lambda p, room=room: room)
        delete.check_room(str(f))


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
