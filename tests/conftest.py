"""Shared test setup: imports the backend, redirects ALL its data files into a temp folder
(so tests never touch your real squeezer.db / settings / reports), and starts a throwaway server."""
import json
import os
import sys
import threading
import time
import urllib.request

import pytest

import tempfile

# the program must not touch your real data folder while testing
os.environ["CC_DATA_DIR"] = tempfile.mkdtemp(prefix="cc_test_data_")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)  # so "import compressor" finds the package next to this tests folder

import compressor  # noqa: E402
from compressor import (bench, core, debug, delete, desktop, dups, estimate, ffmpeg as ffmpeg_mod, images,  # noqa: E402
                        probe, profiles, reports, selftest, server, state)
from PIL import Image  # noqa: E402

MODULES = [core, state, probe, ffmpeg_mod, images, reports, delete, estimate, debug, bench, dups, profiles,
           desktop, selftest, server]


class _All:
    """Lets tests say S.name without caring which module of the package owns it."""

    def __getattr__(self, name):
        for m in MODULES:
            if name in vars(m):
                return getattr(m, name)
        raise AttributeError(name)


S = _All()


def patch_everywhere(monkeypatch, name, value):
    """Set a module-level name in every module that has it (each module holds its own copy of imported names)."""
    hit = False
    for m in MODULES:
        if name in vars(m):
            monkeypatch.setattr(m, name, value)
            hit = True
    assert hit, name


TOKEN = "test-token"


@pytest.fixture(autouse=True)
def _restore_globals():
    """/api/start changes the global option table; put it back so tests cannot affect each other."""
    saved = dict(core.OPT)
    yield
    core.OPT.clear()
    core.OPT.update(saved)


@pytest.fixture()
def app(tmp_path, monkeypatch):
    """Backend with its data files in tmp_path and a server on a free port."""
    data = tmp_path / "data"
    data.mkdir()
    patch_everywhere(monkeypatch, "DB_PATH", str(data / "squeezer.db"))
    patch_everywhere(monkeypatch, "SETTINGS_PATH", str(data / "settings.json"))
    patch_everywhere(monkeypatch, "REPORT_DIR", str(data / "reports"))
    patch_everywhere(monkeypatch, "PROFILES_PATH", str(data / "profiles.json"))
    old = state._DB["con"]
    state._DB["con"] = None  # force a fresh database in the temp folder
    monkeypatch.setattr(server.H, "token", TOKEN, raising=False)
    srv = server.ThreadingHTTPServer(("127.0.0.1", 0), server.H)
    port = srv.server_address[1]
    monkeypatch.setattr(server.H, "port", port, raising=False)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield port
    srv.shutdown()
    srv.server_close()
    con = state._DB["con"]
    if con is not None:
        try:
            con.close()
        except Exception:
            pass
    state._DB["con"] = old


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
