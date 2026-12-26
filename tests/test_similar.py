"""Similar photos: resized and re-saved copies are grouped, different pictures are not, and one always stays."""
import os
import random
import time

from PIL import Image

from compressor import similar


def picture(seed):
    r = random.Random(seed)
    im = Image.new("RGB", (9, 8))
    im.putdata([(v, v, v) for v in (r.randrange(256) for _ in range(72))])
    return im.resize((900, 800), Image.BICUBIC)


def test_groups_copies_but_not_other_pictures(api, tmp_path, monkeypatch):
    a = picture(1)
    a.save(str(tmp_path / "a.png"))
    a.resize((450, 400)).save(str(tmp_path / "a_copy.jpg"), quality=70)
    picture(2).save(str(tmp_path / "b.png"))
    Image.new("RGB", (900, 800)).save(str(tmp_path / "blank1.png"))
    Image.new("RGB", (900, 800)).save(str(tmp_path / "blank2.png"))
    api("/api/scan", {"kind": "image", "folders": [str(tmp_path)], "recursive": True})
    r = api("/api/similar", {"start": True})
    for _ in range(200):
        if r["state"] != "running":
            break
        time.sleep(0.1)
        r = api("/api/similar")
    assert r["state"] == "done" and r["ngroups"] == 1
    files = r["groups"][0]["files"]
    assert [os.path.basename(f["p"]) for f in files] == ["a.png", "a_copy.jpg"]
    assert api("/api/simthumb", {"group": 0, "idx": 0})["src"].startswith("data:image/jpeg")

    gone = []
    monkeypatch.setattr(similar, "recycle", lambda p: (gone.append(p), os.remove(p)))
    assert not api("/api/simdelete", {"remove": [[0, 0], [0, 1]]})["results"][0]["ok"]
    assert gone == []
    assert api("/api/simdelete", {"remove": [[0, 1]]})["results"][0]["ok"]
    assert gone == [files[1]["p"]] and os.path.exists(files[0]["p"])
