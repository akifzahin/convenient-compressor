"""Find copies: resized and exact copies share one set, different pictures do not, and one always stays."""
import os
import random
import shutil

from PIL import Image

from compressor import copies
from test_api import find_copies


def picture(seed):
    r = random.Random(seed)
    im = Image.new("RGB", (9, 8))
    im.putdata([(v, v, v) for v in (r.randrange(256) for _ in range(72))])
    return im.resize((900, 800), Image.BICUBIC)


def test_one_set_for_exact_and_look_alike_copies(api, tmp_path, monkeypatch):
    a = picture(1)
    a.save(str(tmp_path / "a.png"))
    shutil.copy2(str(tmp_path / "a.png"), str(tmp_path / "a_same.png"))
    a.resize((450, 400)).save(str(tmp_path / "a_web.jpg"), quality=70)
    picture(2).save(str(tmp_path / "b.png"))
    Image.new("RGB", (900, 800)).save(str(tmp_path / "blank1.png"))
    Image.new("RGB", (900, 800), (200, 200, 200)).save(str(tmp_path / "blank2.png"))
    api("/api/scan", {"kind": "image", "folders": [str(tmp_path)], "recursive": True})
    r = find_copies(api)
    assert r["ngroups"] == 1 and r["groups"][0]["type"] == "alike"
    files = r["groups"][0]["files"]
    names = [os.path.basename(f["p"]) for f in files]
    assert sorted(names) == ["a.png", "a_same.png", "a_web.jpg"] and names[-1] == "a_web.jpg"
    assert all(f["id"] is not None for f in files)

    gone = []
    monkeypatch.setattr(copies, "recycle", lambda p: (gone.append(p), os.remove(p)))
    assert not api("/api/copiesdelete", {"remove": [[0, 0], [0, 1], [0, 2]]})["results"][0]["ok"]
    assert gone == []
    assert all(x["ok"] for x in api("/api/copiesdelete", {"remove": [[0, 1], [0, 2]]})["results"])
    assert gone == [files[1]["p"], files[2]["p"]] and os.path.exists(files[0]["p"])
