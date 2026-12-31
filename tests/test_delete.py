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
