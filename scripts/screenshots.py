"""Takes the README screenshots: makes made-up sample files, runs the app and photographs it.

Run by .github/workflows/screenshots.yml. Needs a built frontend, FFmpeg, Pillow and Playwright.
"""
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHECK = os.path.join(ROOT, "ui-check")  # extra pictures for checking the screens; not kept in the repository
OUT = os.path.join(ROOT, "docs", "screenshots")
URL = "http://127.0.0.1:8765/"
random.seed(7)


def scene(path, size=(1920, 1080)):
    """A simple made-up landscape with a little grain, so it compresses like a real picture."""
    w, h = size
    top, bottom = [random.randint(30, 200) for _ in range(3)], [random.randint(60, 240) for _ in range(3)]
    im = Image.new("RGB", size)
    d = ImageDraw.Draw(im)
    for y in range(h):
        d.line([(0, y), (w, y)], fill=tuple(int(a + (b - a) * y / h) for a, b in zip(top, bottom)))
    for layer in range(3):
        base = h * (0.5 + layer * 0.15)
        pts = [(x, base + random.randint(-90, 90)) for x in range(0, w + 160, 160)]
        d.polygon(pts + [(w, h), (0, h)], fill=(20 + layer * 15, 60 - layer * 10, 70 - layer * 12))
    grain = Image.effect_noise(size, 18).convert("RGB")
    Image.blend(im, grain, 0.08).save(path)


def stamp(path):
    t = time.time() - random.randint(5, 900) * 86400
    os.utime(path, (t, t))


def make_files(base):
    """Returns the folder. Real small files to compress, plus empty big ones so the report looks lived-in."""
    real, big = os.path.join(base, "Holiday photos"), os.path.join(base, "Old videos")
    os.makedirs(real)
    os.makedirs(big)
    for n in range(12):
        p = os.path.join(real, "photo_%02d.png" % (n + 1))
        scene(p)
        stamp(p)
    for n in (1, 2):  # an exact copy and a smaller re-save, so Find copies has something to show
        src = os.path.join(real, "photo_%02d.png" % n)
        if n == 1:
            shutil.copy2(src, os.path.join(real, "photo_01 copy.png"))
        else:
            Image.open(src).resize((960, 540)).save(os.path.join(real, "photo_02 small.jpg"), quality=85)
            stamp(os.path.join(real, "photo_02 small.jpg"))
    for n in range(2):
        p = os.path.join(real, "clip_%d.mp4" % (n + 1))
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=30",
                        "-t", "6", "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p", p], check=True)
        stamp(p)
    for n, mb in enumerate((2400, 1700, 1250, 820, 690, 540, 410, 300, 220, 160)):
        p = os.path.join(big, "video_%02d.mp4" % (n + 1))
        with open(p, "wb") as f:
            f.truncate(mb * 1024 * 1024)
        stamp(p)
    return base


LOAD = """async (folder) => {
  const post = (path, body) => fetch(path, { method: "POST",
    headers: { "Content-Type": "application/json", "X-Token": "dev" }, body: JSON.stringify(body) }).then((r) => r.json())
  const res = await post("/api/scan", { kind: "both", folders: [folder], recursive: true })
  const all = {}, real = {}
  for (const i of res.items) { all[i.id] = i; if (i.path.includes("Holiday photos")) real[i.id] = i }
  window.__demo = { all, real }
  sessionStorage.setItem("cc-state-v1", JSON.stringify({ step: "report", folders: [folder], items: all, allItems: all }))
  return Object.keys(all).length
}"""

REAL_ONLY = """() => {
  const s = JSON.parse(sessionStorage.getItem("cc-state-v1"))
  s.items = Object.fromEntries(Object.entries(s.allItems).filter(([, i]) => i.path.includes("Holiday photos")))
  s.step = "options"
  sessionStorage.setItem("cc-state-v1", JSON.stringify(s))
}"""


def main():
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(CHECK, exist_ok=True)
    work = tempfile.mkdtemp(prefix="cc_shots_")
    files = make_files(os.path.join(work, "My media"))
    env = dict(os.environ, CC_DEV="1", CC_DATA_DIR=os.path.join(work, "data"))
    app = subprocess.Popen([sys.executable, os.path.join(ROOT, "convenient_compressor.py")], env=env)
    try:
        time.sleep(3)
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1200, "height": 900}, color_scheme="light")

            def shot(name):
                time.sleep(1.5)  # let animations finish
                page.screenshot(path=os.path.join(OUT, name + ".png"))

            def check(name, locator=None):
                time.sleep(1.5)
                path = os.path.join(CHECK, name + ".png")
                if locator is None:
                    page.screenshot(path=path, full_page=True)
                else:
                    locator.screenshot(path=path)

            page.goto(URL)
            page.wait_for_load_state("networkidle")
            shot("welcome")
            page.evaluate(LOAD, files)
            page.reload()
            page.get_by_text("Here's what we found").wait_for()
            shot("report")
            page.get_by_role("button", name="Find copies", exact=True).click()
            page.get_by_text("Exact copy").first.wait_for(timeout=120000)
            check("find-copies", page.locator("section", has=page.get_by_role("heading", name="Find copies")))
            page.get_by_role("button", name=re.compile(r": \d+ files?, ")).first.click()
            check("calendar", page.locator("section", has=page.get_by_role("heading", name="Your files by day")))
            check("report-full")
            page.evaluate(REAL_ONLY)
            page.reload()
            page.get_by_role("button", name="Compress now").wait_for()
            page.wait_for_function("!document.body.innerText.includes('Working it out')", timeout=180000)
            shot("options")
            page.get_by_role("button", name="Show me").click()
            page.get_by_role("slider", name=re.compile("Drag to compare")).wait_for(timeout=60000)
            page.get_by_role("button", name=re.compile("^Videos")).click()
            check("options-full")
            page.get_by_role("button", name="Compress now").click()
            page.get_by_role("button", name="Pause").click()
            page.get_by_role("img", name=re.compile("^Squeezing ")).wait_for(timeout=60000)
            check("compressing")
            page.get_by_role("button", name="Resume").click()
            page.get_by_role("heading", name=re.compile("^Done")).wait_for(timeout=300000)
            shot("done")
            check("done-full")
            page.get_by_text("Every file").click()
            page.get_by_role("button", name="clip_1.mp4", exact=True).click()
            page.get_by_role("dialog").locator("video, button:has-text('Open in my video player')").first.wait_for()
            time.sleep(1)
            page.screenshot(path=os.path.join(CHECK, "viewer.png"))
            browser.close()
    finally:
        app.terminate()


if __name__ == "__main__":
    main()
