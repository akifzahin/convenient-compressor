"""Shared test setup: imports the backend, redirects ALL its data files into a temp folder
(so tests never touch your real squeezer.db / settings / reports), and starts a throwaway server."""
import json
import os
import sys
import threading
import time
import urllib.request

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)  # the only line that changes when the backend becomes a package

import convenient_compressor as S  # noqa: E402
from PIL import Image  # noqa: E402

TOKEN = "test-token"


@pytest.fixture(autouse=True)
def _restore_globals():
    """/api/start changes the global option table; put it back so tests cannot affect each other."""
    saved = dict(S.OPT)
    yield
    S.OPT.clear()
    S.OPT.update(saved)


@pytest.fixture()
def app(tmp_path, monkeypatch):
    """Backend with its data files in tmp_path and a server on a free port."""
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setattr(S, "DB_PATH", str(data / "squeezer.db"))
    monkeypatch.setattr(S, "SETTINGS_PATH", str(data / "settings.json"))
    monkeypatch.setattr(S, "REPORT_DIR", str(data / "reports"))
    monkeypatch.setattr(S, "PROFILES_PATH", str(data / "profiles.json"))
    old = S._DB["con"]
    S._DB["con"] = None  # force a fresh database in the temp folder
    monkeypatch.setattr(S.H, "token", TOKEN, raising=False)
    srv = S.ThreadingHTTPServer(("127.0.0.1", 0), S.H)
    port = srv.server_address[1]
    monkeypatch.setattr(S.H, "port", port, raising=False)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield port
    srv.shutdown()
    srv.server_close()
    con = S._DB["con"]
    if con is not None:
        try:
            con.close()
        except Exception:
            pass
    S._DB["con"] = old


@pytest.fixture()
def api(app):
    port = app

    def call(path, body=None, token=TOKEN, host=None):
        headers = {"Host": host or "127.0.0.1:%d" % port, "Content-Type": "application/json"}
        if token is not None:
            headers["X-Token"] = token
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path),
                                     data=json.dumps(body or {}).encode(), headers=headers)
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read())

    return call


@pytest.fixture()
def wait_idle(api):
    def wait(timeout=120):
        end = time.time() + timeout
        while time.time() < end:
            s = api("/api/status", {"since": 0})
            if not s["running"]:
                return s
            time.sleep(0.5)
        raise AssertionError("job did not finish in time")
    return wait


def _photo(path, size=(900, 600), colour=(40, 90, 160)):
    im = Image.effect_noise(size, 30).convert("RGB")
    im = Image.blend(im, Image.new("RGB", size, colour), 0.8)
    im.save(path)


@pytest.fixture()
def photos(tmp_path):
    """Folder with 3 noisy photos (PNG) and one semi-transparent PNG."""
    d = tmp_path / "photos"
    d.mkdir()
    for n in range(3):
        _photo(str(d / ("p%d.png" % n)))
    Image.new("RGBA", (200, 200), (255, 0, 0, 100)).save(str(d / "alpha.png"))
    return str(d)


@pytest.fixture()
def ffmpeg():
    ff = S.find_ffmpeg()
    if not ff:
        pytest.skip("FFmpeg not found (put it on PATH or in the app's ffmpeg folder)")
    return ff


@pytest.fixture()
def video_dir(tmp_path, ffmpeg):
    """Folder with one 5 second 720p test video."""
    d = tmp_path / "videos"
    d.mkdir()
    out = str(d / "v.mp4")
    S.ff_run(ffmpeg, ["-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30",
                      "-f", "lavfi", "-i", "sine", "-t", "5", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                      "-c:a", "aac", out], timeout=120)
    assert os.path.isfile(out)
    return str(d)


def start_and_wait(api, wait_idle, ids, opts=None, **extra):
    body = {"preset": "balanced", "outdir": "", "vpreset": "gameplay", "ids": ids,
            "settings": {"react": True}, "opts": opts or {}, "force": True}
    body.update(extra)
    r = api("/api/start", body)
    assert not r.get("error"), r
    return wait_idle()
