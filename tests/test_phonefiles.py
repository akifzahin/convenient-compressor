import hashlib
import os
import shutil
import time

import pytest

from compressor import phonefiles as pf


@pytest.fixture
def fake(tmp_path, monkeypatch):
    """A phone that is just a folder on this computer. Only the parts that talk to adb are replaced."""
    card, dest = tmp_path / "card", tmp_path / "pc"
    (card / "DCIM" / "Camera").mkdir(parents=True)
    dest.mkdir()
    (card / "DCIM" / "Camera" / "a.jpg").write_bytes(b"first photo")
    (card / "DCIM" / "Camera" / "b.jpg").write_bytes(b"second photo")
    monkeypatch.setattr(pf, "ROOT", "/sdcard")
    real = lambda path: card / path[len("/sdcard/"):]  # noqa: E731

    def entry(p):
        st = p.stat()
        return {"path": "/sdcard/" + p.relative_to(card).as_posix(), "size": st.st_size, "mtime": int(st.st_mtime)}

    def shell(serial, script, timeout=600):
        if "rm -f" not in script:
            raise AssertionError("unexpected script: " + script)
        out = []
        for line in script.splitlines()[:-1]:
            path = line.split("rm -f ")[1].split(" && ")[0].strip("'")
            size, mtime = map(int, line.split('" ]')[0].rsplit('"', 1)[1].split())
            st = real(path).stat()
            if (st.st_size, int(st.st_mtime)) == (size, mtime):
                real(path).unlink()
                out.append("D " + line.rsplit("D ", 1)[1].rstrip('"'))
        return "\n".join(out) + "\n"

    def stream(serial, script):
        data = "".join("%d %d %s//\n" % (f["size"], f["mtime"], f["path"])
                       for f in map(entry, sorted(p for p in card.rglob("*") if p.is_file()))).encode()
        for i in range(0, len(data), 7):  # in awkward little pieces
            yield data[i:i + 7]

    monkeypatch.setattr(pf, "shell", shell)
    monkeypatch.setattr(pf, "stream", stream)
    monkeypatch.setattr(pf, "current_phone", lambda wanted="": ("serial", "phone1"))
    monkeypatch.setattr(pf, "pull", lambda serial, remote, local: bool(shutil.copy2(real(remote), local)))
    monkeypatch.setattr(pf, "pull_many", lambda serial, remotes, folder: all(shutil.copy2(real(r), folder) for r in remotes))
    monkeypatch.setattr(pf, "phone_hashes",
                        lambda serial, files: {f["path"]: hashlib.sha256(real(f["path"]).read_bytes()).hexdigest() for f in files})
    pf.LISTING.update(phone="phone1", folders={"/sdcard/DCIM/Camera": [entry(p) for p in sorted((card / "DCIM" / "Camera").iterdir())]})
    monkeypatch.setattr(pf, "SAVE", str(tmp_path / "move.json"))
    pf.MOVE.clear()
    pf.MOVE["state"] = "idle"
    pf.SCAN.clear()
    pf.SCAN["state"] = "idle"
    return card / "DCIM" / "Camera", dest


def wait(state):
    for _ in range(200):
        if pf.MOVE["state"] == state:
            return
        time.sleep(0.02)
    raise AssertionError("stuck at %s: %s" % (pf.MOVE["state"], pf.status()))


def copy(dest):
    assert pf.start_copy(["/sdcard/DCIM/Camera"], str(dest)) == {"ok": True}
    wait("done")


def test_copy_check_then_delete(fake):
    camera, dest = fake
    copy(dest)
    assert pf.MOVE["verified"] == 2 and len(list(camera.iterdir())) == 2  # copying alone deletes nothing
    assert "error" in pf.start_delete(1)  # the page showed a different number
    assert pf.start_delete(2) == {"ok": True}
    wait("deleted")
    assert list(camera.iterdir()) == []
    assert (dest / "DCIM" / "Camera" / "a.jpg").read_bytes() == b"first photo"


def test_copied_files_can_be_opened_in_the_viewer(fake):
    copy(fake[1])
    rows = pf.copied()["files"]
    assert [(r["name"], r["kind"], r["checked"]) for r in rows] == [("a.jpg", "image", True), ("b.jpg", "image", True)]
    assert pf.copied()["files"] == rows  # asking again keeps the same ids
    assert pf.core.ITEMS[rows[0]["id"]]["path"].startswith(str(fake[1]))


def test_a_bad_copy_stays_on_the_phone(fake, monkeypatch):
    camera, dest = fake

    def pull(serial, remote, local):
        data = (camera / remote.rsplit("/", 1)[1]).read_bytes()
        with open(local, "wb") as f:  # right size, one byte wrong
            f.write(b"X" + data[1:] if remote.endswith("a.jpg") else data)
        return True

    monkeypatch.setattr(pf, "pull", pull)
    monkeypatch.setattr(pf, "pull_many", lambda *a: False)  # the group command gets nothing either
    copy(dest)
    assert pf.MOVE["verified"] == 1 and pf.MOVE["failed_count"] == 1
    pf.start_delete(1)
    wait("deleted")
    assert [p.name for p in camera.iterdir()] == ["a.jpg"]


def test_files_changed_after_the_check_are_kept(fake):
    camera, dest = fake
    copy(dest)
    (camera / "a.jpg").write_bytes(b"edited on the phone since")
    os.remove(dest / "DCIM" / "Camera" / "b.jpg")  # its copy is gone
    pf.start_delete(2)
    wait("deleted")
    assert pf.MOVE["deleted"] == 0 and pf.MOVE["kept"] == 2 and len(list(camera.iterdir())) == 2


def test_never_overwrites_and_skips_what_is_already_there(fake):
    camera, dest = fake
    (dest / "DCIM" / "Camera").mkdir(parents=True)
    (dest / "DCIM" / "Camera" / "a.jpg").write_bytes(b"someone else")
    copy(dest)
    copy(dest)
    assert (dest / "DCIM" / "Camera" / "a.jpg").read_bytes() == b"someone else"
    assert sorted(p.name for p in (dest / "DCIM" / "Camera").iterdir()) == ["a (2).jpg", "a.jpg", "b.jpg"]


def test_incomplete_copy_leaves_nothing_behind(fake, monkeypatch):
    camera, dest = fake

    def pull(serial, remote, local):
        with open(local, "wb") as f:
            f.write(b"half")
        return False

    monkeypatch.setattr(pf, "pull", pull)
    monkeypatch.setattr(pf, "pull_many", lambda *a: False)  # the group command gets nothing either
    copy(dest)
    assert pf.MOVE["verified"] == 0 and list((dest / "DCIM" / "Camera").iterdir()) == []
    assert "error" in pf.start_delete(0)


def test_only_listed_folders_can_be_copied(fake):
    assert "error" in pf.start_copy(["/sdcard/../etc"], str(fake[1]))
    assert "error" in pf.start_copy(["/sdcard/DCIM/Camera"], "")


def test_the_search_runs_once_and_is_remembered(fake):
    camera, _ = fake
    pf.LISTING.update(folders={})
    assert pf.folders()["state"] == "scanning"
    wait_scan()
    first = pf.folders()
    assert first["folders"][0]["files"] == 2 and pf.SCAN["images"] == 2
    (camera / "c.jpg").write_bytes(b"new")
    assert pf.folders() == first  # reopening does not search again
    pf.folders(fresh=True)
    wait_scan()
    assert pf.folders()["folders"][0]["files"] == 3


def wait_scan():
    for _ in range(200):
        if pf.SCAN["state"] != "scanning":
            return
        time.sleep(0.02)
    raise AssertionError("search stuck")


def test_a_folder_cover_comes_from_its_newest_photo(fake, monkeypatch):
    from PIL import Image

    camera, _ = fake
    Image.new("RGB", (40, 30), "red").save(camera / "new.jpg")
    os.utime(camera / "new.jpg", (2_000_000_000, 2_000_000_000))
    pf.LISTING["folders"]["/sdcard/DCIM/Camera"].append(
        {"path": "/sdcard/DCIM/Camera/new.jpg", "size": (camera / "new.jpg").stat().st_size, "mtime": 2_000_000_000})
    fetched = []

    def fetch(serial, remote, local):
        fetched.append(remote)
        shutil.copy(camera / remote.rsplit("/", 1)[1], local)
        return True

    monkeypatch.setattr(pf, "fetch", fetch)
    pf.COVERS.clear()
    assert pf.cover("/sdcard/DCIM/Camera")["src"].startswith("data:image/jpeg")
    pf.cover("/sdcard/DCIM/Camera")
    assert fetched == ["/sdcard/DCIM/Camera/new.jpg"]  # fetched once, then remembered
    assert pf.cover("/sdcard/elsewhere") == {"src": ""}
    big = {"path": "/sdcard/v.mp4", "size": 10**9, "mtime": 1}
    assert pf.cover_file([big]) is None  # a huge video is not fetched just for a picture


def test_the_log_and_speed_are_reported(fake):
    copy(fake[1])
    lines = [line["text"] for line in pf.status()["log"]]
    assert any("Copied DCIM/Camera/a.jpg" in t for t in lines) and "Finished: 2 copied" in lines[-1]
    pf.MOVE["state"], pf.MOVE["moved"] = "copying", 0
    pf.RECENT[:] = [(time.time() - 5, 0)]
    pf.MOVE["current"] = 5_000_000
    assert 800_000 < pf.status()["speed"] < 1_200_000


def test_resume_after_a_power_cut(fake, monkeypatch):
    camera, dest = fake
    real_pull, real_hashes = pf.pull, pf.phone_hashes

    def pull(serial, remote, local):
        if remote.endswith("b.jpg"):
            raise SystemExit  # the lights go out in the middle of the second file
        return real_pull(serial, remote, local)

    monkeypatch.setattr(pf, "pull", pull)
    monkeypatch.setattr(pf, "pull_many", lambda *a: False)  # the group command gets nothing either
    pf.MOVE.update(state="copying", phone="phone1", dest=str(dest), files=[dict(f) for f in pf.LISTING["folders"]["/sdcard/DCIM/Camera"]],
                   files_done=0, bytes_done=0, verified=0, verified_bytes=0, failed=[], failed_count=0)
    with pytest.raises(SystemExit):
        pf.copy_one("serial", pf.MOVE["files"][0], str(dest))
        pf.save(True)
        pf.copy_one("serial", pf.MOVE["files"][1], str(dest))
    pf.MOVE.clear()  # the PC is off
    pf.LISTING.update(phone="", folders={})
    pf.load()
    assert pf.status()["interrupted"] and pf.status()["unfinished"] == 2

    pulled, hashed = [], []
    monkeypatch.setattr(pf, "pull", lambda s, remote, local: pulled.append(remote) or real_pull(s, remote, local))
    monkeypatch.setattr(pf, "phone_hashes", lambda s, files: hashed.extend(f["path"] for f in files) or real_hashes(s, files))
    assert pf.resume() == {"ok": True}
    wait("done")
    assert pulled == ["/sdcard/DCIM/Camera/b.jpg"]  # the first file is not copied again
    assert sorted(hashed) == ["/sdcard/DCIM/Camera/a.jpg", "/sdcard/DCIM/Camera/b.jpg"]  # and each is checked once
    assert pf.status()["unfinished"] == 0 and pf.MOVE["verified"] == 2


def test_files_already_on_the_pc_are_checked_only_once(fake, monkeypatch):
    camera, dest = fake
    copy(dest)
    pf.dismiss()
    hashed, real_hashes = [], pf.phone_hashes
    monkeypatch.setattr(pf, "phone_hashes", lambda s, files: hashed.extend(f["path"] for f in files) or real_hashes(s, files))
    copy(dest)
    assert len(hashed) == 2 and pf.MOVE["verified"] == 2


def test_files_already_copied_need_no_extra_space(fake, monkeypatch):
    camera, dest = fake
    copy(dest)
    pf.dismiss()
    monkeypatch.setattr(pf.shutil, "disk_usage", lambda p: shutil._ntuple_diskusage(100, 100, 0))  # a full disk
    copy(dest)  # everything is already there, so it still goes ahead
    pf.dismiss()
    (dest / "DCIM" / "Camera" / "b.jpg").unlink()
    assert "more is needed" in pf.start_copy(["/sdcard/DCIM/Camera"], str(dest))["error"]


def add(camera, name, data):
    p = camera / name
    p.write_bytes(data)
    st = p.stat()
    pf.LISTING["folders"]["/sdcard/DCIM/Camera"].append(
        {"path": "/sdcard/DCIM/Camera/" + name, "size": st.st_size, "mtime": int(st.st_mtime)})


def test_hundreds_of_files_go_in_groups(fake, monkeypatch):
    camera, dest = fake
    for i in range(300):
        add(camera, "IMG_%04d.jpg" % i, b"photo %d" % i)
    pulls, asked = [], []
    many, hashes = pf.pull_many, pf.phone_hashes
    monkeypatch.setattr(pf, "pull_many", lambda s, r, d: pulls.append(len(r)) or many(s, r, d))
    monkeypatch.setattr(pf, "phone_hashes", lambda s, files: asked.append(len(files)) or hashes(s, files))
    copy(dest)
    assert pf.MOVE["verified"] == 302 and pf.MOVE["files_done"] == 302
    assert len(pulls) <= 9 and sum(asked) == 302  # few commands, each file checked once
    assert not [p for p in (dest / "DCIM" / "Camera").iterdir() if p.name.startswith(".ccpart")]
    pf.dismiss()
    asked.clear()
    pulls.clear()
    copy(dest)  # everything is there already
    assert pulls == [] and sum(asked) == 302 and len(asked) <= 17 and pf.MOVE["verified"] == 302
    assert pf.start_delete(302) == {"ok": True}
    wait("deleted")
    assert pf.MOVE["delete_done"] == 302 and list(camera.iterdir()) == []


def test_a_group_that_breaks_off_is_finished_one_by_one(fake, monkeypatch):
    camera, dest = fake

    def pull_many(serial, remotes, folder):
        with open(os.path.join(folder, remotes[0].rsplit("/", 1)[1]), "wb") as f:
            f.write(b"half")
        return False

    monkeypatch.setattr(pf, "pull_many", pull_many)
    copy(dest)
    assert pf.MOVE["verified"] == 2 and pf.MOVE["failed_count"] == 0
    assert (dest / "DCIM" / "Camera" / "a.jpg").read_bytes() == b"first photo"


def test_very_long_names_are_shortened(fake):
    camera, dest = fake
    one, two = "x" * 230 + "one.jpg", "x" * 230 + "two.jpg"
    add(camera, one, b"1")
    add(camera, two, b"2")
    copy(dest)
    assert pf.MOVE["verified"] == 4 and pf.MOVE["failed_count"] == 0
    names = [p.name for p in (dest / "DCIM" / "Camera").iterdir()]
    assert len(names) == 4 and all(len(str(dest / "DCIM" / "Camera" / n)) <= pf.LONGEST for n in names)
    deep = pf.local_path("C:/out", "/sdcard/" + "/".join(["a very long folder name " * 4] * 4) + "/" + "y" * 200 + ".jpg")
    assert pf.units(deep) <= pf.LONGEST and deep.endswith(".jpg")


def test_delete_can_be_stopped_and_carried_on(fake, monkeypatch):
    camera, dest = fake
    for i in range(150):
        add(camera, "n%03d.jpg" % i, b"%d" % i)
    copy(dest)
    shell = pf.shell
    monkeypatch.setattr(pf, "shell", lambda *a, **k: pf.CANCEL.set() or shell(*a, **k))  # Stop, during the first batch
    pf.start_delete(152)
    wait("done")
    assert pf.status()["deletable"] == 52 and pf.MOVE["deleted"] == 100
    monkeypatch.setattr(pf, "shell", shell)
    pf.start_delete(52)
    wait("deleted")
    assert pf.MOVE["deleted"] == 152 and list(camera.iterdir()) == []


def test_cloned_app_folders(tmp_path):
    clone = "/storage/emulated/999/Movies/Instagram/v.mp4"
    assert pf.rel(clone) == "Cloned apps/Movies/Instagram/v.mp4"
    assert pf.rel("/sdcard/Movies/v.mp4") == "Movies/v.mp4"
    assert pf.local_path(str(tmp_path), clone) == os.path.join(str(tmp_path), "Cloned apps", "Movies", "Instagram", "v.mp4")
    listed = pf.parse_files("5 7 /storage/emulated/999//Movies/Instagram/v.mp4//\n5 7 /storage/emulated/10/x.jpg//\n")
    assert [f["path"] for f in listed] == [clone]  # other accounts on the phone are not touched
    assert "/storage/emulated/999/" in pf.list_script()


def test_names_windows_cannot_use():
    assert pf.safe_part('a:b?.jpg') == "a_b_.jpg" and pf.safe_part("CON.jpg") == "_CON.jpg" and pf.safe_part("..") == "_"


@pytest.mark.skipif(os.name == "nt" or not shutil.which("sha256sum"), reason="needs a phone-like shell")
def test_the_real_phone_scripts(tmp_path, monkeypatch):
    """Run the very scripts the phone gets, in a local shell."""
    import subprocess

    root = str(tmp_path / "card")
    odd = tmp_path / "card" / "My Pictures" / "it's $(odd) ছবি.jpg"
    odd.parent.mkdir(parents=True)
    odd.write_bytes(b"data")
    (tmp_path / "card" / ".thumbnails").mkdir()
    (tmp_path / "card" / ".thumbnails" / "t.jpg").write_bytes(b"thumb")
    (tmp_path / "card" / "notes.txt").write_bytes(b"no")
    monkeypatch.setattr(pf, "ROOT", root)
    monkeypatch.setattr(pf, "shell", lambda serial, script, timeout=600:
                        subprocess.run(["sh"], input=script.encode(), capture_output=True).stdout.decode())
    (tmp_path / "card" / "Android" / "data").mkdir(parents=True)
    (tmp_path / "card" / "Android" / "data" / "private.jpg").write_bytes(b"no")
    files = pf.parse_files(pf.shell("x", pf.list_script()))
    assert [f["path"] for f in files] == [root + "/My Pictures/it's $(odd) ছবি.jpg"]
    assert pf.phone_hashes("x", files) == {files[0]["path"]: hashlib.sha256(b"data").hexdigest()}
    assert "D 0" not in pf.shell("x", pf.delete_script([{**files[0], "size": 99}])) and odd.exists()
    assert "D 0" in pf.shell("x", pf.delete_script(files)) and not odd.exists()
