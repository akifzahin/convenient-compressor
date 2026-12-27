"""Small pictures of scanned files, for the squeeze animation and the lists."""
import base64
import io
from PIL import ImageOps

from .core import Image
from .ffmpeg import ff_run, find_ffmpeg


def _data(raw):
    return "data:image/jpeg;base64," + base64.b64encode(raw).decode("ascii")


def file_thumb(path, kind, side=320):
    """A JPEG data address of the picture, or of one frame of the video. '' when it can't be read."""
    try:
        if kind == "video":
            ff = find_ffmpeg()
            if not ff:
                return ""
            for start in ("1", "0"):  # a clip shorter than a second has no frame at 1 s
                out = ff_run(ff, ["-loglevel", "error", "-ss", start, "-i", path, "-frames:v", "1", "-vf",
                                  "scale=%d:-2" % side, "-f", "image2pipe", "-c:v", "mjpeg", "pipe:1"], timeout=30).stdout
                if out:
                    return _data(out)
            return ""
        with Image.open(path) as im:
            im.draft("RGB", (side, side))
            small = ImageOps.exif_transpose(im).convert("RGB")
        small.thumbnail((side, side))
        buf = io.BytesIO()
        small.save(buf, "JPEG", quality=80)
        return _data(buf.getvalue())
    except Exception:  # noqa
        return ""
