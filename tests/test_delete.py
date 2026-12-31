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


def test_replace_as_i_go_only_removes_a_checked_copy(tmp_path, monkeypatch):
    original, copy = tmp_path / "a.png", tmp_path / "a.webp"
    delete.Image.new("RGB", (40, 30)).save(str(original))
    delete.Image.new("RGB", (40, 30)).save(str(copy))
    item = {"path": str(original), "new_path": str(copy), "new_size": os.path.getsize(copy), "kind": "image",
            "status": "ok", "mtime_ns": os.stat(original).st_mtime_ns}
    monkeypatch.setitem(delete.ITEMS, 999, item)
    copy.write_bytes(b"broken")
    ok, why = delete.replace_original(999)
    assert not ok and original.exists() and "kept" in why
    delete.Image.new("RGB", (40, 30)).save(str(copy))
    ok, _ = delete.replace_original(999)
    assert ok and not original.exists() and copy.exists()
