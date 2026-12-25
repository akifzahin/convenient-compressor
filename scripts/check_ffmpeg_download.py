"""Downloads FFmpeg the way the app does and checks it can really make AV1. Run by CI on Windows."""
import os
import subprocess
import sys
import tempfile

os.environ["CC_DATA_DIR"] = tempfile.mkdtemp(prefix="cc_ff_")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from compressor.ffmpeg import install_ffmpeg  # noqa: E402

ff = install_ffmpeg(log=lambda m: None)
print(subprocess.run([ff, "-version"], capture_output=True, text=True).stdout.splitlines()[0])
encoders = subprocess.run([ff, "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
for name in ("libx264", "libx265", "libsvtav1", "av1_nvenc", "hevc_nvenc"):
    assert name in encoders, name + " is missing"
out = os.path.join(os.environ["CC_DATA_DIR"], "t.mp4")
subprocess.run([ff, "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30", "-t", "1",
                "-c:v", "libsvtav1", "-preset", "8", out], check=True)
print("AV1 test encode OK,", os.path.getsize(out), "bytes; ffmpeg.exe is", os.path.getsize(ff) >> 20, "MB")
