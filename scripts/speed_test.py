"""Times a few of your own videos three ways, to see which speed-ups are worth it on this PC.

Nothing of yours is changed: the test copies go to a temporary folder and are deleted afterwards.
Run scripts\\speed_test.bat and drag a folder of videos onto the window.
"""
import os
import shutil
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from compressor.core import VIDEO_EXTS  # noqa: E402
from compressor.ffmpeg import _run_ff, card_can_resize, ff_cmd, ff_encoders, ff_gpu_ok, ff_run, ff_version, find_ffmpeg  # noqa: E402
from compressor.probe import probe_video  # noqa: E402

SECONDS = 60


def explain(ff):
    """Says why the graphics card test failed, with FFmpeg's own words."""
    print("FFmpeg could not use the graphics card.")
    print("FFmpeg used: %s (%s)" % (ff, ff_version(ff)))
    if "hevc_nvenc" not in ff_encoders(ff):
        return print("This FFmpeg was built without graphics card support. In the app, open Options, then Videos, and get the full FFmpeg.")
    r = ff_run(ff, ["-f", "lavfi", "-i", "color=c=black:s=640x360:d=0.2:r=10", "-c:v", "hevc_nvenc", "-f", "null", "-"], timeout=40)
    print("What it said:")
    print("\n".join(r.stderr.decode("utf-8", "replace").strip().splitlines()[-12:]))


def main():
    ff = find_ffmpeg()
    if not ff:
        return print("FFmpeg was not found. Open the app once and set it up, then run this again.")
    if not ff_gpu_ok(ff):
        return explain(ff)
    folder = (sys.argv[1] if len(sys.argv) > 1 else input("Folder with videos: ")).strip().strip('"')
    found = []
    for root, _, names in os.walk(folder):
        found += [os.path.join(root, n) for n in names if os.path.splitext(n)[1].lower() in VIDEO_EXTS]
    videos = [p for p in sorted(found, key=os.path.getsize, reverse=True) if card_can_resize("gpu", probe_video(p))][:4]
    if len(videos) < 2:
        return print("Need at least 2 upright MP4 or MOV videos in that folder.")
    out = tempfile.mkdtemp(prefix="cc_speed_")
    spec = {"h": 1080, "fps": 0, "crf": 26, "audio": "keep"}

    def encode(job):
        n, src, on_card = job
        cmd = ff_cmd(ff, src, os.path.join(out, "%d.mp4" % n), spec, "gpu", probe_video(src), SECONDS, True, "hevc", None, on_card)
        rc, errs = _run_ff(cmd, {}, threading.Event(), 0)
        if rc != 0:
            raise RuntimeError(" | ".join(errs[-3:]))

    try:
        for title, on_card, together in (("As before", False, 1), ("Resizing on the graphics card", True, 1),
                                         ("On the card, 2 videos at once", True, 2)):
            print("Testing: %s ..." % title)
            start = time.time()
            try:
                with ThreadPoolExecutor(max_workers=together) as ex:
                    list(ex.map(encode, [(n, v, on_card) for n, v in enumerate(videos)]))
                print("    %.0f seconds" % (time.time() - start))
            except RuntimeError as e:
                print("    failed:", e)
        print("\nSend these numbers to Claude.")
    finally:
        shutil.rmtree(out, ignore_errors=True)


if __name__ == "__main__":
    main()
