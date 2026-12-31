"""Click-through tests: each test starts the real app with an empty data folder and drives it in a real browser.

Needs a built frontend (npm run build), FFmpeg and Playwright. Run with: python -m pytest e2e
"""
import os
import socket
import subprocess
import sys
import time

import pytest
from PIL import Image
from playwright.sync_api import expect, sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = "http://127.0.0.1:8765/"
FAILURES = os.path.join(ROOT, "e2e", "failures")
expect.set_options(timeout=30000)


def _listening():
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", 8765)) == 0


@pytest.fixture()
def app(tmp_path):
    assert os.path.isfile(os.path.join(ROOT, "frontend", "dist", "index.html")), "build the frontend first: npm run build"
    assert not _listening(), "port 8765 is busy: close the running app first"
    env = dict(os.environ, CC_DEV="1", CC_DATA_DIR=str(tmp_path / "data"))
    exe = os.environ.get("CC_EXE")  # test a built .exe instead of the source
    proc = subprocess.Popen([exe] if exe else [sys.executable, os.path.join(ROOT, "convenient_compressor.py")], env=env)
    end = time.time() + 30
    while not _listening():
        assert proc.poll() is None and time.time() < end, "the app did not start"
        time.sleep(0.2)
    yield URL
    if exe:  # a one-file exe runs as two processes; end both so the port is free for the next test
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    else:
        proc.kill()
    proc.wait()


def pytest_collection_modifyitems(config, items):
    """E2E_PART=2/3 runs only the second third of the tests, so CI can share them between machines."""
    if part := os.environ.get("E2E_PART"):
        number, total = map(int, part.split("/"))
        items[:] = items[number - 1::total]


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    if outcome.get_result().when == "call":
        item.failed = outcome.get_result().failed


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture()
def page(app, browser, request):
    context = browser.new_context(viewport={"width": 1200, "height": 900})
    pg = context.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(app)
    yield pg
    if getattr(request.node, "failed", False):
        os.makedirs(FAILURES, exist_ok=True)
        name = "".join(c if c.isalnum() or c in "-_" else "_" for c in request.node.name)
        pg.screenshot(path=os.path.join(FAILURES, name + ".png"), full_page=True)
        print("\nPAGE TEXT WHEN IT FAILED:\n" + pg.inner_text("body")[:3000])
    context.close()
    assert not errors, "the page crashed: %s" % errors


@pytest.fixture()
def media(tmp_path):
    """A folder with two large photos and one short video with sound."""
    d = tmp_path / "media"
    d.mkdir()
    for n in range(2):
        grain = Image.effect_noise((2400, 1350), 12).convert("RGB")
        Image.blend(grain, Image.new("RGB", grain.size, (40, 90, 160)), 0.7).save(str(d / ("shot_%d.png" % n)))
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30",
                    "-f", "lavfi", "-i", "sine", "-t", "3", "-c:v", "libx264", "-crf", "8", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", str(d / "clip.mp4")], check=True)
    return d
