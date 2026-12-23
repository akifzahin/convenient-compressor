r"""Makes a folder of FAKE photos and videos for testing every part of Convenient Compressor.

    py scripts\make_test_files.py D:\CC-TestData            (file sizes add up to about 1.9 GB, but far less real disk is used where sparse files work)
    py scripts\make_test_files.py D:\CC-TestData --big      (also adds 3 videos over 500 MB, about 2.5 GB more)
    py scripts\make_test_files.py D:\CC-TestData --real     (also makes a few REAL images and videos you can actually compress)

The fake files are random bytes with a photo or video extension. That is enough for Select, Report, charts and the
duplicate finder. To test real compression use --real (needs Pillow for images and FFmpeg for videos).
It only ever adds files to the folder you give it. It never deletes anything.
"""
import argparse
import glob
import os
import random
import shutil
import subprocess
import sys
import time

KB, MB = 1024, 1024 * 1024


def day(y, m, d=15):
    """A timestamp for noon on that date."""
    return time.mktime((y, m, d, 12, 0, 0, 0, 0, -1))


class Maker:
    def __init__(self, root, seed):
        self.root = root
        self.rng = random.Random(seed)
        self.files = 0
        self.bytes = 0

    def when(self, y1, y2):
        """A random date between January of y1 and December of y2."""
        return day(self.rng.randint(y1, y2), self.rng.randint(1, 12), self.rng.randint(1, 27))

    def make(self, parts, size, stamp):
        path = os.path.join(self.root, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        size += self.rng.randint(0, 997)  # sizes differ a little, so unrelated files are never mistaken for copies
        if size <= 8 * MB:
            with open(path, "wb") as f:
                f.write(self.rng.randbytes(size))
        else:  # big files: random start and end, empty in between (a sparse file where the disk supports it)
            open(path, "wb").close()
            if os.name == "nt":
                subprocess.run(["fsutil", "sparse", "setflag", path], capture_output=True)
            with open(path, "r+b") as f:
                f.write(self.rng.randbytes(64))
                f.truncate(size)
                f.seek(size - 64)
                f.write(self.rng.randbytes(64))
        os.utime(path, (stamp, stamp))
        self.files += 1
        self.bytes += size
        return path

    def copy(self, src, parts, stamp):
        dst = os.path.join(self.root, *parts)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst)
        os.utime(dst, (stamp, stamp))
        self.files += 1
        self.bytes += os.path.getsize(dst)
        return dst


def build(m, big):
    r = m.rng

    # PlayStation clips: videos of many sizes, 2024-2026
    for i, mb in enumerate([4, 9, 18, 30, 45, 70, 110, 150]):
        m.make(["PS5", "Captures", "Game A", "PS5_clip%02d.mp4" % i], mb * MB, m.when(2024, 2026))
    for i in range(6):
        m.make(["PS5", "Captures", "Game B", "PS5_clip%02d.mp4" % i], r.randint(6, 90) * MB, m.when(2025, 2026))
    for i in range(20):
        ext = r.choice([".png", ".jpg"])
        m.make(["PS5", "Screenshots", "PS5_shot%02d%s" % (i, ext)], r.randint(300, 4500) * KB, m.when(2024, 2026))
    for i in range(12):
        m.make(["PS4", "Screenshots", "PS4_shot%02d.jpg" % i], r.randint(150, 900) * KB, m.when(2020, 2022))

    # Phone: camera photos and videos, WhatsApp, screenshots
    for i in range(30):
        m.make(["Phone", "Camera", "IMG_%04d.jpg" % (2000 + i)], r.randint(15, 60) * 100 * KB, m.when(2022, 2026))
    for i in range(4):  # photos over 5 MB
        m.make(["Phone", "Camera", "IMG_BIG_%d.jpg" % i], r.randint(52, 95) * 100 * KB, m.when(2025, 2026))
    for i, mb in enumerate([15, 28, 40, 75, 120]):
        m.make(["Phone", "Camera", "VID_%04d.mp4" % (3000 + i)], mb * MB, m.when(2023, 2026))
    m.make(["Phone", "Camera", "VID_old.mov"], 55 * MB, day(2021, 6))
    m.make(["Phone", "Camera", "VID_old2.mkv"], 35 * MB, day(2020, 11))
    for i in range(25):
        m.make(["Phone", "WhatsApp", "WA_%04d.jpg" % i], r.randint(30, 300) * KB, m.when(2022, 2025))
    for i in range(5):
        m.make(["Phone", "WhatsApp", "WA_video%d.mp4" % i], r.randint(1, 4) * MB, m.when(2023, 2025))
    for i in range(15):
        m.make(["Phone", "Screenshots", "Screenshot_%03d.png" % i], r.randint(100, 1200) * KB, m.when(2024, 2026))

    # Odd files: other formats, empty file, odd names, non-media files that must be ignored
    m.make(["Downloads", "empty.jpg"], 0, day(2026, 12, 20))
    m.make(["Downloads", "photo with spaces and \u00e9 \u65e5\u672c.jpg"], 800 * KB, day(2026, 12, 1))
    m.make(["Downloads", "UPPERCASE.JPG"], 700 * KB, day(2026, 11, 1))
    m.make(["Downloads", "long_" + "name_" * 25 + ".png"], 300 * KB, day(2026, 10, 1))
    for name, size in [("a.webp", 200 * KB), ("b.avi", 12 * MB), ("c.webm", 9 * MB), ("d.m4v", 20 * MB), ("e.ts", 6 * MB)]:
        m.make(["Downloads", "Formats", name], size, m.when(2023, 2026))
    for name in ["notes.txt", "report.pdf", "archive.zip", "song.mp3"]:
        m.make(["Downloads", "Not media", name], 50 * KB, day(2025, 5))

    # Already compressed outputs next to their originals (the app should recognise these)
    orig = m.make(["PS5", "Captures", "Game A", "PS5_boss.mp4"], 120 * MB, day(2024, 3))
    m.make(["PS5", "Captures", "Game A", "PS5_boss_480p.mp4"], 12 * MB, day(2024, 3, 2))
    m.make(["PS5", "Captures", "Game A", "PS5_boss_1080p_gpu.mp4"], 30 * MB, day(2024, 3, 3))
    assert orig

    # Duplicates: different set sizes, different dates, different folders
    a = m.make(["Duplicates", "Set A (2 copies)", "holiday.jpg"], 3 * MB, day(2023, 1))
    m.copy(a, ["Duplicates", "Backup", "holiday copy.jpg"], day(2024, 2))
    b = m.make(["Duplicates", "Set B (3 copies)", "meme.png"], 120 * KB, day(2022, 5))
    m.copy(b, ["Duplicates", "Backup", "meme.png"], day(2023, 5))
    m.copy(b, ["Duplicates", "Phone sync", "meme (1).png"], day(2026, 5))
    c = m.make(["Duplicates", "Set C (5 copies)", "icon.png"], 40 * KB, day(2021, 3))
    for n in range(4):
        m.copy(c, ["Duplicates", "Many", "icon_%d.png" % n], day(2022 + n, 3))
    d = m.make(["Duplicates", "Set D (big video)", "clip.mp4"], 9 * MB, day(2025, 4))
    m.copy(d, ["Duplicates", "Backup", "clip.mp4"], day(2025, 9))
    e = m.make(["Duplicates", "Not duplicates", "same_size_1.jpg"], 3 * MB, day(2025, 1))
    e2 = os.path.join(m.root, "Duplicates", "Not duplicates", "same_size_2.jpg")
    shutil.copyfile(e, e2)
    with open(e2, "r+b") as f:  # same size, one byte different: must NOT be reported as a copy
        f.seek(-1, 2)
        last = f.read(1)
        f.seek(-1, 2)
        f.write(bytes([(last[0] + 1) % 256]))
    os.utime(e2, (day(2025, 1), day(2025, 1)))
    m.files += 1
    m.bytes += os.path.getsize(e2)

    # Scenarios: one folder only (small photos next to big videos), one month only
    for i, mb in enumerate([150, 90, 60]):
        m.make(["Scenarios", "OneFolderOnly", "video%d.mp4" % i], mb * MB, m.when(2026, 2026))
    for i in range(60):
        m.make(["Scenarios", "OneFolderOnly", "photo%02d.jpg" % i], r.randint(5, 40) * KB, m.when(2026, 2026))
    for i in range(10):
        m.make(["Scenarios", "OneMonthOnly", "file%d.jpg" % i], r.randint(200, 900) * KB, day(2026, 12, r.randint(1, 20)))

    # Videos over 500 MB (only with --big)
    if big:
        for i, mb in enumerate([520, 780, 1200]):
            m.make(["Scenarios", "HugeVideos", "huge%d.mp4" % i], mb * MB, m.when(2025, 2026))


def find_ffmpeg(given):
    if given:
        return given
    found = shutil.which("ffmpeg")
    if found:
        return found
    base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "ConvenientCompressor")
    hits = glob.glob(os.path.join(base, "**", "ffmpeg.exe"), recursive=True)
    return hits[0] if hits else None


def build_real(m, ffmpeg):
    """A few real files that can be compressed for real."""
    folder = os.path.join(m.root, "Real")
    os.makedirs(folder, exist_ok=True)
    try:
        from PIL import Image
    except ImportError:
        print("  Pillow is not installed, so no real images (py -m pip install pillow).")
    else:
        for i, (w, h) in enumerate([(4000, 3000), (3000, 2000), (1920, 1080)]):
            small = (w // 8, h // 8)
            img = Image.frombytes("RGB", small, m.rng.randbytes(small[0] * small[1] * 3)).resize((w, h), Image.BICUBIC)
            img.save(os.path.join(folder, "real_photo%d.jpg" % i), quality=95)
            m.files += 1
    exe = find_ffmpeg(ffmpeg)
    if not exe:
        print("  FFmpeg was not found, so no real videos. Use --ffmpeg C:\\path\\to\\ffmpeg.exe")
        return
    for i, (secs, mbps) in enumerate([(5, 20), (12, 25), (25, 30)]):
        out = os.path.join(folder, "real_video%d.mp4" % i)
        cmd = [exe, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=30",
               "-f", "lavfi", "-i", "sine=frequency=440", "-t", str(secs), "-c:v", "libx264", "-b:v", "%dM" % mbps,
               "-pix_fmt", "yuv420p", "-c:a", "aac", out]
        if subprocess.run(cmd).returncode == 0:
            m.files += 1
            print("  made", out)


def main():
    ap = argparse.ArgumentParser(description="Make fake photos and videos for testing Convenient Compressor.")
    ap.add_argument("folder", help="where to put the test files (it is created if needed)")
    ap.add_argument("--big", action="store_true", help="also add 3 videos over 500 MB")
    ap.add_argument("--real", action="store_true", help="also make a few real photos and videos")
    ap.add_argument("--ffmpeg", help="path to ffmpeg, only needed with --real if it is not found by itself")
    ap.add_argument("--seed", type=int, default=7, help="same number = same files")
    ap.add_argument("--force", action="store_true", help="allow adding to a folder that is not empty")
    args = ap.parse_args()

    root = os.path.abspath(args.folder)
    if os.path.isdir(root) and os.listdir(root) and not args.force:
        sys.exit("%s is not empty. Pick a new folder, or add --force to add files to it." % root)
    os.makedirs(root, exist_ok=True)
    m = Maker(root, args.seed)
    build(m, args.big)
    if args.real:
        build_real(m, args.ffmpeg)
    print("Made %d files, %.2f GB in total (before sparse savings) in %s" % (m.files, m.bytes / 1024 ** 3, root))
    print("Now scan these folders in the app:")
    for name in sorted(os.listdir(root)):
        print("  ", os.path.join(root, name))
    print("Good checks: Scenarios\\OneFolderOnly (small photos next to big videos), Scenarios\\OneMonthOnly (single month),")
    print("             Duplicates (5 sets, plus 'Not duplicates' which must NOT be matched), Downloads (odd files).")


if __name__ == "__main__":
    main()
