"""Turbo scan: the MFT reader against a tiny hand-made NTFS drive, and against the real one on Windows."""
import ctypes
import os
import struct
import subprocess

import pytest
from compressor import turbo

CL = 4096
REC = 1024
MFT_LCN = 4
EPOCH = 116444736000000000


def attr(kind, value):
    size = (0x18 + len(value) + 7) // 8 * 8
    head = struct.pack("<IIBBHHHIHH", kind, size, 0, 0, 0, 0, 0, len(value), 0x18, 0)
    return (head + value).ljust(size, b"\0")


def nonresident(kind, runs, real):
    body = runs + b"\0"
    size = (0x40 + len(body) + 7) // 8 * 8
    head = struct.pack("<IIBBHHHQQHHIQQQ", kind, size, 1, 0, 0, 0, 0, 0, 0, 0x40, 0, 0, real, real, real)
    return (head + body).ljust(size, b"\0")


def fname(parent, name, space=1):
    raw = name.encode("utf-16-le")
    return attr(0x30, struct.pack("<Q", parent) + b"\0" * 56 + bytes([len(name), space]) + raw)


def stdinfo(mtime):
    return attr(0x10, struct.pack("<QQ", 0, mtime * 10000000 + EPOCH) + b"\0" * 32)


def record(attrs, is_dir=False, base=0, used=True):
    r = bytearray(REC)
    r[0:4] = b"FILE"
    struct.pack_into("<HH", r, 4, 0x30, 3)
    struct.pack_into("<HH", r, 0x14, 0x38, (1 if used else 0) | (2 if is_dir else 0))
    struct.pack_into("<Q", r, 0x20, base)
    body = b"".join(attrs) + struct.pack("<I", 0xFFFFFFFF)
    r[0x38:0x38 + len(body)] = body
    r[0x30:0x32] = b"\x07\x00"
    for i in (1, 2):  # fixups: move the real bytes aside, write the check number
        end = i * 512 - 2
        r[0x30 + 2 * i:0x32 + 2 * i] = r[end:end + 2]
        r[end:end + 2] = b"\x07\x00"
    return bytes(r)


def volume(records, count=40):
    boot = bytearray(CL)
    boot[3:11] = b"NTFS    "
    struct.pack_into("<H", boot, 0x0B, 512)
    boot[0x0D] = 8
    struct.pack_into("<Q", boot, 0x30, MFT_LCN)
    struct.pack_into("<b", boot, 0x40, -10)
    clusters = count * REC // CL
    runs = bytes([0x11, clusters, MFT_LCN])
    records = dict(records)
    records[0] = record([nonresident(0x80, runs, count * REC)])
    mft = b"".join(records.get(i, bytes(REC)) for i in range(count))
    image = bytes(boot) + bytes(CL * (MFT_LCN - 1)) + mft
    return lambda off, n: image[off:off + n]


def sample():
    return volume({
        5: record([fname(5, ".")], is_dir=True),
        24: record([fname(5, "Media")], is_dir=True),
        25: record([fname(24, "PS5")], is_dir=True),
        26: record([stdinfo(1000), fname(25, "clip.mp4"), fname(25, "CLIP~1.MP4", 2), attr(0x80, b"x" * 30)]),
        27: record([stdinfo(2000), fname(24, "big.PNG"), nonresident(0x80, b"", 5_000_000)]),
        28: record([fname(24, "notes.txt"), attr(0x80, b"hi")]),
        29: record([fname(24, ".hidden")], is_dir=True),
        30: record([fname(29, "secret.png")]),
        31: record([fname(5, "outside.png")]),
        32: record([fname(24, "gone.png")], used=False),
        33: record([stdinfo(3000), attr(0x20, b"\0" * 8)]),  # its name is in record 34
        34: record([fname(24, "split.png"), attr(0x80, b"abc")], base=33),
        35: record([fname(24, "node_modules")], is_dir=True),
        36: record([fname(35, "lib.png")]),
    })


EXTS = [".png", ".mp4"]


def test_lists_media_under_the_chosen_folder():
    got = sorted(turbo.scan_volume(sample(), 24, EXTS, ["node_modules"]))
    assert got == [("PS5/clip.mp4", 30, 1000), ("big.PNG", 5_000_000, 2000), ("split.png", 3, 3000)]


def test_whole_drive_and_progress():
    seen = []
    got = turbo.scan_volume(sample(), 5, EXTS, ["node_modules"], lambda a, b: seen.append((a, b)))
    assert sorted(r[0] for r in got) == ["Media/PS5/clip.mp4", "Media/big.PNG", "Media/split.png", "outside.png"]
    assert seen[-1][0] == seen[-1][1]


def test_unknown_folder_and_wrong_filesystem_are_refused():
    with pytest.raises(turbo.TurboOff):
        turbo.scan_volume(sample(), 999, EXTS)
    with pytest.raises(turbo.TurboOff):
        turbo.scan_volume(lambda o, n: bytes(n), 5, EXTS)


def test_file_table_is_read_again_only_when_needed(monkeypatch):
    import contextlib

    reads, stamp = [], [(1, 100)]

    def fake_open(drive):
        reads.append(drive)
        return contextlib.nullcontext(), sample()

    monkeypatch.setattr(turbo, "_TABLES", {})
    monkeypatch.setattr(turbo, "open_volume", fake_open)
    monkeypatch.setattr(turbo, "change_stamp", lambda drive: stamp[0])
    monkeypatch.setattr(turbo, "read_changes", lambda *a: None)  # Windows no longer has the changes
    turbo._table_for("C", EXTS, "a", None)
    turbo._table_for("C", EXTS, "b", None)  # nothing changed: reused
    assert len(reads) == 1
    stamp[0] = (1, 101)
    turbo._table_for("C", EXTS, "b", None)  # same scan: reused
    assert len(reads) == 1
    turbo._table_for("C", EXTS, "c", None)  # a later scan after a change: read again
    assert len(reads) == 2
    stamp[0] = None  # no change journal: never reused between scans
    turbo._table_for("C", EXTS, "d", None)
    turbo._table_for("C", EXTS, "e", None)
    assert len(reads) == 4


def _admin_on_ntfs(path):
    if os.name != "nt" or not ctypes.windll.shell32.IsUserAnAdmin():
        return False
    try:
        turbo._volume_of(str(path))
    except turbo.TurboOff:
        return False
    return True


def test_matches_a_normal_listing_on_a_real_drive(tmp_path):
    if not _admin_on_ntfs(tmp_path):
        pytest.skip("needs Windows, administrator rights and an NTFS drive")
    deep = tmp_path / "Media" / "sub folder" / "ভিডিও"
    deep.mkdir(parents=True)
    (deep / "small.png").write_bytes(b"x" * 10)
    (deep / "large.mp4").write_bytes(os.urandom(300_000))
    for i in range(300):
        (tmp_path / "Media" / ("shot %03d with a fairly long file name.png" % i)).write_bytes(b"y" * i)
    os.link(str(deep / "small.png"), str(tmp_path / "Media" / "linked.png"))
    drive, target = turbo._volume_of(str(tmp_path))
    subprocess.run(["powershell", "-NoProfile", "-Command", "Write-VolumeCache -DriveLetter " + drive], check=True)
    f, read_at = turbo.open_volume(drive)
    with f:
        got = turbo.scan_volume(read_at, target, [".png", ".mp4"])
    want = []
    for root, _, files in os.walk(tmp_path):
        for n in files:
            st = os.stat(os.path.join(root, n))
            want.append((os.path.relpath(os.path.join(root, n), tmp_path).replace("\\", "/"), st.st_size, int(st.st_mtime)))
    assert sorted((p, s) for p, s, _ in got) == sorted((p, s) for p, s, _ in want)
    assert turbo.change_stamp(drive) is None or len(turbo.change_stamp(drive)) == 2
    times = {p: m for p, _, m in want}
    assert all(abs(times[p] - m) <= 2 for p, _, m in got)


def test_app_and_helper_talk_to_each_other(monkeypatch, tmp_path):
    import contextlib
    import threading
    from multiprocessing.connection import Listener

    key = b"k" * 32
    listener = Listener(("127.0.0.1", 0), authkey=key)
    threading.Thread(target=turbo.helper_main, args=(listener.address[1], key.hex()), daemon=True).start()
    conn = listener.accept()
    listener.close()
    monkeypatch.setattr(turbo, "open_volume", lambda drive: (contextlib.nullcontext(), sample()))
    monkeypatch.setattr(turbo, "_volume_of", lambda path: ("C", 24))
    monkeypatch.setitem(turbo._HELPER, "conn", conn)
    monkeypatch.setattr(turbo, "_TABLES", {})
    prog = {}
    got = turbo.list_folder(str(tmp_path), EXTS, ["node_modules"], prog)
    assert (str(tmp_path / "PS5" / "clip.mp4"), 30, 1000) in got and len(got) == 3
    assert prog["status"] == ""
    monkeypatch.setattr(turbo, "_volume_of", lambda path: ("C", 999))
    with pytest.raises(turbo.TurboOff):
        turbo.list_folder(str(tmp_path), EXTS, [], prog)
    conn.close()


def test_scan_falls_back_to_the_normal_walk(monkeypatch, tmp_path):
    from compressor import images

    def refuse(*a, **kw):
        raise turbo.TurboOff("Drive X: is exFAT, not NTFS.")

    monkeypatch.setattr(images, "list_folder", refuse)
    (tmp_path / "a.png").write_bytes(b"y")
    prog = {"images": 0, "videos": 0, "bytes": 0}
    out = images.scan_all([str(tmp_path)], True, ("image",), (), prog, None, True)
    assert len(out["image"]) == 1 and "exFAT" in prog["note"]


def test_saved_table_comes_back_the_same():
    table = turbo.read_table(sample(), EXTS)
    back = turbo.unpack_table(turbo.pack_table({"table": table, "stamp": (7, 500), "recheck": {26}, "batch": "a"}))
    assert back["stamp"] == (7, 500) and back["recheck"] == {26}
    assert sorted(turbo.list_under(back["table"], 24)) == sorted(turbo.list_under(table, 24))
    assert turbo.unpack_table(b"none") is None and turbo.unpack_table(b"\x1f\x8bbroken") is None


def test_only_changed_records_are_read():
    table = turbo.read_table(sample(), EXTS, None)
    after = volume({
        5: record([fname(5, ".")], is_dir=True),
        24: record([fname(5, "Media")], is_dir=True),
        25: record([fname(24, "Renamed")], is_dir=True),                                 # folder renamed
        26: record([stdinfo(1000), fname(25, "clip.mp4"), attr(0x80, b"x" * 31)]),       # file grew
        27: record([fname(24, "big.PNG")], used=False),                                  # deleted
        37: record([stdinfo(4000), fname(24, "new.png"), attr(0x80, b"ab")]),            # added
    })
    turbo.update_table(after, table, {25, 26, 27, 37, 5000})
    got = sorted(turbo.list_under(table, 24, ["node_modules"]))
    assert got == [("Renamed/clip.mp4", 31, 1000), ("new.png", 2, 4000), ("split.png", 3, 3000)]


def test_journal_entries_are_understood():
    def entry(number):
        return struct.pack("<IHHQ", 64, 2, 0, number | (3 << 48)).ljust(64, b"\0")

    assert turbo.parse_journal(struct.pack("<q", 900) + entry(26) + entry(27) + entry(26)) == (900, {26, 27})


def test_next_app_run_starts_from_the_saved_table(monkeypatch, tmp_path):
    import contextlib
    import threading
    from multiprocessing.connection import Listener

    reads = []
    monkeypatch.setattr(turbo, "open_volume", lambda drive: (reads.append(drive), (contextlib.nullcontext(), sample()))[1])
    monkeypatch.setattr(turbo, "_volume_of", lambda path: ("C", 24))
    monkeypatch.setattr(turbo, "change_stamp", lambda drive: (1, 100))
    keep = str(tmp_path / "keep")

    def one_app_run():
        key = b"k" * 32
        listener = Listener(("127.0.0.1", 0), authkey=key)
        threading.Thread(target=turbo.helper_main, args=(listener.address[1], key.hex()), daemon=True).start()
        conn = listener.accept()
        listener.close()
        monkeypatch.setitem(turbo._HELPER, "conn", conn)
        monkeypatch.setattr(turbo, "_TABLES", {})  # a new helper remembers nothing
        got = turbo.list_folder(str(tmp_path), EXTS, ["node_modules"], keep=keep)
        conn.close()
        return got

    first = one_app_run()
    assert len(reads) == 1 and (tmp_path / "keep" / "C.table").is_file()
    assert one_app_run() == first and len(reads) == 1  # nothing changed: the drive isn't even opened


def test_update_from_the_journal_on_a_real_drive(tmp_path, monkeypatch):
    if not _admin_on_ntfs(tmp_path):
        pytest.skip("needs Windows, administrator rights and an NTFS drive")
    drive, target = turbo._volume_of(str(tmp_path))
    if turbo.change_stamp(drive) is None:
        pytest.skip("this drive has no change journal")

    def flush():
        subprocess.run(["powershell", "-NoProfile", "-Command", "Write-VolumeCache -DriveLetter " + drive], check=True)

    def listing():
        out = []
        for root, _, files in os.walk(tmp_path):
            for n in files:
                full = os.path.join(root, n)
                out.append((os.path.relpath(full, tmp_path).replace("\\", "/"), os.path.getsize(full)))
        return sorted(out)

    old = tmp_path / "old folder"
    old.mkdir()
    (old / "stays.png").write_bytes(b"a" * 5)
    (old / "grows.mp4").write_bytes(b"b" * 5000)
    (old / "goes.png").write_bytes(b"c")
    flush()
    monkeypatch.setattr(turbo, "_TABLES", {})
    table, _ = turbo._table_for(drive, [".png", ".mp4"], "first", None)
    assert sorted((p, s) for p, s, _ in turbo.list_under(table, target)) == listing()

    (old / "goes.png").unlink()
    (old / "grows.mp4").write_bytes(b"b" * 900_000)
    old.rename(tmp_path / "new folder")
    (tmp_path / "added later.png").write_bytes(b"d" * 77)
    flush()
    full_reads = []
    real_read = turbo.read_table
    monkeypatch.setattr(turbo, "read_table", lambda *a: (full_reads.append(1), real_read(*a))[1])
    table, save = turbo._table_for(drive, [".png", ".mp4"], "second", None)
    assert not full_reads, "it read the whole drive instead of the changes"
    assert save and sorted((p, s) for p, s, _ in turbo.list_under(table, target)) == listing()
