"""Small pictures of scanned files, for the squeeze animation and the lists."""
import base64
import hashlib
import hmac
import io
import os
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


# what the browser can be told a file is; anything else is sent as plain bytes
TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".bmp": "image/bmp",
         ".gif": "image/gif", ".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/mp4", ".mkv": "video/x-matroska",
         ".webm": "video/webm"}


def media_type(path):
    return TYPES.get(os.path.splitext(path)[1].lower(), "application/octet-stream")


def media_key(token, item):
    """Lets one <img> or <video> read one scanned file, without putting the real token in an address."""
    return hmac.new(token.encode("utf-8"), ("%d|%s" % (item["id"], item["path"])).encode("utf-8", "replace"),
                    hashlib.sha256).hexdigest()


def byte_range(header, size):
    """(start, end) for a "bytes=a-b" request header, or None to send the whole file."""
    try:
        unit, _, spec = (header or "").partition("=")
        if unit.strip() != "bytes" or "," in spec:
            return None
        a, _, b = spec.strip().partition("-")
        if a:
            start, end = int(a), int(b) if b else size - 1
        else:  # "-500": the last 500 bytes
            start, end = size - int(b), size - 1
    except ValueError:
        return None
    start, end = max(0, start), min(size - 1, end)
    return (start, end) if start <= end else None
