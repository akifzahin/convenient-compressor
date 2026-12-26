"""Downloads FFmpeg the way the app does and checks it can really make AV1. Run by CI on Windows."""
import os
import subprocess
import sys
import tempfile
import urllib.request

os.environ["CC_DATA_DIR"] = tempfile.mkdtemp(prefix="cc_ff_")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from compressor.ffmpeg import FF_BASE, _fetch, install_ffmpeg, pick_builds  # noqa: E402

ff = install_ffmpeg(log=lambda m: None)
print(subprocess.run([ff, "-version"], capture_output=True, text=True).stdout.splitlines()[0])
encoders = subprocess.run([ff, "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
for name in ("libx264", "libx265", "libsvtav1", "av1_nvenc", "hevc_nvenc"):
    assert name in encoders, name + " is missing"
out = os.path.join(os.environ["CC_DATA_DIR"], "t.mp4")
subprocess.run([ff, "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30", "-t", "1",
                "-c:v", "libsvtav1", "-preset", "8", out], check=True)
print("AV1 test encode OK,", os.path.getsize(out), "bytes; ffmpeg.exe is", os.path.getsize(ff) >> 20, "MB")


# Which graphics driver does each release build ask for? Read from the program itself, as CI has no card.
listing = urllib.request.urlopen(FF_BASE + "checksums.sha256", timeout=30).read().decode()
for name, sha in pick_builds(listing):
    folder = tempfile.mkdtemp(prefix="cc_build_")
    _fetch(name, sha, folder, lambda m: None, None)
    with open(os.path.join(folder, "ffmpeg.exe"), "rb") as f:
        exe = f.read()
    asks = [v for v in ("551.76", "570.0", "610.00") if b"\0" + v.encode() + b"\0" in exe]
    print(name, "needs driver:", asks)
