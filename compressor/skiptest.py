"""Before compressing a long video, try a few short pieces of it to see whether the full run would save anything."""
import os
import shutil
import tempfile

from .core import DATA_DIR, LOG
from .ffmpeg import encode_ff, ff_duration

PIECES = 5
PIECE_SECONDS = 4
MIN_SECONDS = 120  # shorter videos are quick to compress, so just do them
SKIP_AT = 0.95  # skip only when the pieces come out at 95% of their share of the file, or more


def guess_ratio(ff, path, size, vkey, mode, info, codec, cancel):
    """Expected new size / old size, or None when the video is too short or a piece could not be tried."""
    dur = info.get("d") or ff_duration(ff, path)
    if not dur or dur < MIN_SECONDS or not size:
        return None
    info = dict(info, d=dur)
    folder = tempfile.mkdtemp(prefix="skiptest_", dir=DATA_DIR)
    try:
        out = os.path.join(folder, "piece.mp4")
        total = 0
        for n in range(PIECES):  # spread from start to end
            start = max(0.0, dur * (n + 0.5) / PIECES - PIECE_SECONDS / 2.0)
            rc, errs, _note = encode_ff(ff, {}, path, out, vkey, mode, info, cancel,
                                        secs=PIECE_SECONDS, codec=codec, ss=round(start, 2))
            if rc != 0 or not os.path.isfile(out) or not os.path.getsize(out):
                LOG.info("could not try a piece of %s, so it will be compressed: %s", path, errs[-3:])
                return None
            total += os.path.getsize(out)
            os.remove(out)
        return total / (size * PIECES * PIECE_SECONDS / float(dur))
    finally:
        shutil.rmtree(folder, ignore_errors=True)
