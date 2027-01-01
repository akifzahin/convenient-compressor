"""Reads video file headers (MP4/MKV) without needing ffprobe."""
import os
import struct
from .core import LOG


def _boxes(buf, a, b):
    pos = a
    while pos + 8 <= b:
        sz = int.from_bytes(buf[pos:pos + 4], "big")
        typ = bytes(buf[pos + 4:pos + 8])
        hl = 8
        if sz == 1:
            sz, hl = int.from_bytes(buf[pos + 8:pos + 16], "big"), 16
        elif sz == 0:
            sz = b - pos
        if sz < hl or pos + sz > b:
            break
        yield typ, pos + hl, pos + sz
        pos += sz


MP4_CODECS = {"avc1": "H.264", "avc3": "H.264", "hvc1": "H.265", "hev1": "H.265", "vp09": "VP9", "av01": "AV1",
              "mp4v": "MPEG-4", "apch": "ProRes", "apcn": "ProRes"}


def _probe_mp4(path):
    out = {}
    with open(path, "rb") as f:
        size = os.fstat(f.fileno()).st_size
        pos, moov = 0, None
        while pos + 8 <= size:
            f.seek(pos)
            hdr = f.read(16)
            if len(hdr) < 8:
                break
            sz, typ, hl = int.from_bytes(hdr[:4], "big"), hdr[4:8], 8
            if sz == 1 and len(hdr) >= 16:
                sz, hl = int.from_bytes(hdr[8:16], "big"), 16
            elif sz == 0:
                sz = size - pos
            if sz < hl:
                break
            if typ == b"moov":
                if sz - hl > 64 * 1024 * 1024:
                    return out
                f.seek(pos + hl)
                moov = f.read(sz - hl)
                break
            pos += sz
    if not moov:
        return out
    movie_ts = movie_du = None
    for typ, a, b in _boxes(moov, 0, len(moov)):
        if typ == b"mvhd":
            if moov[a] == 1:
                movie_ts, movie_du = int.from_bytes(moov[a + 20:a + 24], "big"), int.from_bytes(moov[a + 24:a + 32], "big")
            else:
                movie_ts, movie_du = int.from_bytes(moov[a + 12:a + 16], "big"), int.from_bytes(moov[a + 16:a + 20], "big")
        elif typ == b"trak":
            handler, info = None, {}
            for t1, a1, b1 in _boxes(moov, a, b):
                if t1 == b"tkhd":
                    info["w"] = int.from_bytes(moov[b1 - 8:b1 - 4], "big") >> 16
                    info["h"] = int.from_bytes(moov[b1 - 4:b1], "big") >> 16
                    a11 = int.from_bytes(moov[b1 - 44:b1 - 40], "big")  # display matrix: 1.0 when not turned
                    a22 = int.from_bytes(moov[b1 - 28:b1 - 24], "big")
                    info["rot"] = (a11, a22) != (0x10000, 0x10000)
                elif t1 == b"mdia":
                    for t2, a2, b2 in _boxes(moov, a1, b1):
                        if t2 == b"mdhd":
                            if moov[a2] == 1:
                                info["ts"], info["du"] = int.from_bytes(moov[a2 + 20:a2 + 24], "big"), int.from_bytes(moov[a2 + 24:a2 + 32], "big")
                            else:
                                info["ts"], info["du"] = int.from_bytes(moov[a2 + 12:a2 + 16], "big"), int.from_bytes(moov[a2 + 16:a2 + 20], "big")
                        elif t2 == b"hdlr":
                            handler = bytes(moov[a2 + 8:a2 + 12])
                        elif t2 == b"minf":
                            for t3, a3, b3 in _boxes(moov, a2, b2):
                                if t3 != b"stbl":
                                    continue
                                for t4, a4, b4 in _boxes(moov, a3, b3):
                                    if t4 == b"stsd":
                                        cc = bytes(moov[a4 + 12:a4 + 16]).decode("latin1")
                                        info["codec"] = MP4_CODECS.get(cc, cc)
                                        sd = bytes(moov[a4:b4])
                                        if b"dvcC" in sd or b"dvvC" in sd or cc in ("dvh1", "dvhe"):
                                            info["hdr"] = "Dolby Vision"
                                        else:
                                            k = sd.find(b"colr")
                                            if k >= 0 and sd[k + 4:k + 8] == b"nclx":
                                                tr = int.from_bytes(sd[k + 10:k + 12], "big")  # transfer: 16 = PQ (HDR10), 18 = HLG
                                                if tr in (16, 18):
                                                    info["hdr"] = "HLG HDR" if tr == 18 else "HDR10"
                                    elif t4 == b"stts":
                                        n = int.from_bytes(moov[a4 + 4:a4 + 8], "big")
                                        info["frames"] = sum(int.from_bytes(moov[a4 + 8 + 8 * i:a4 + 12 + 8 * i], "big")
                                                             for i in range(min(n, 200000)))
            if handler == b"vide":
                out["w"], out["h"], out["c"] = info.get("w"), info.get("h"), info.get("codec")
                out["rot"] = bool(info.get("rot"))
                if info.get("hdr"):
                    out["hdr"] = info["hdr"]
                if info.get("ts") and info.get("du"):
                    out["d"] = info["du"] / float(info["ts"])
                    if info.get("frames"):
                        out["f"] = round(info["frames"] / out["d"], 2)
                break
    if "d" not in out and movie_ts and movie_du:
        out["d"] = movie_du / float(movie_ts)
    return out


def _ebml_id(buf, pos):
    b, n, m = buf[pos], 1, 0x80
    while n <= 4 and not (b & m):
        m >>= 1
        n += 1
    if n > 4:
        raise ValueError("bad id")
    return int.from_bytes(buf[pos:pos + n], "big"), n


def _ebml_size(buf, pos):
    b, n, m = buf[pos], 1, 0x80
    while n <= 8 and not (b & m):
        m >>= 1
        n += 1
    if n > 8:
        raise ValueError("bad size")
    v = b & (m - 1)
    for i in range(1, n):
        v = (v << 8) | buf[pos + i]
    return (None if v == (1 << (7 * n)) - 1 else v), n


def _ebml_children(buf, a, b):
    pos = a
    while pos < b:
        eid, n1 = _ebml_id(buf, pos)
        sz, n2 = _ebml_size(buf, pos + n1)
        s = pos + n1 + n2
        e = b if sz is None else min(b, s + sz)
        yield eid, s, e
        pos = e


MKV_CODECS = {"V_VP9": "VP9", "V_VP8": "VP8", "V_AV1": "AV1", "V_MPEG4/ISO/AVC": "H.264", "V_MPEGH/ISO/HEVC": "H.265"}


def _probe_mkv(path):
    with open(path, "rb") as f:
        buf = f.read(2 * 1024 * 1024)
    out, scale = {}, 1000000
    try:
        for eid, a, b in _ebml_children(buf, 0, len(buf)):
            if eid != 0x18538067:  # Segment
                continue
            for e2, a2, b2 in _ebml_children(buf, a, b):
                if e2 == 0x1549A966:  # Info
                    dur = None
                    for e3, a3, b3 in _ebml_children(buf, a2, b2):
                        if e3 == 0x2AD7B1:
                            scale = int.from_bytes(buf[a3:b3], "big")
                        elif e3 == 0x4489:
                            dur = struct.unpack(">f" if b3 - a3 == 4 else ">d", buf[a3:b3])[0]
                    if dur:
                        out["d"] = dur * scale / 1e9
                elif e2 == 0x1654AE6B:  # Tracks
                    for e3, a3, b3 in _ebml_children(buf, a2, b2):
                        if e3 != 0xAE:
                            continue
                        t = {}
                        for e4, a4, b4 in _ebml_children(buf, a3, b3):
                            if e4 == 0x83:
                                t["type"] = int.from_bytes(buf[a4:b4], "big")
                            elif e4 == 0x86:
                                t["codec"] = bytes(buf[a4:b4]).decode("latin1")
                            elif e4 == 0x23E383:
                                t["dd"] = int.from_bytes(buf[a4:b4], "big")
                            elif e4 == 0xE0:
                                for e5, a5, b5 in _ebml_children(buf, a4, b4):
                                    if e5 == 0xB0:
                                        t["w"] = int.from_bytes(buf[a5:b5], "big")
                                    elif e5 == 0xBA:
                                        t["h"] = int.from_bytes(buf[a5:b5], "big")
                                    elif e5 == 0x55B0:  # Colour
                                        for e6, a6, b6 in _ebml_children(buf, a5, b5):
                                            if e6 == 0x55BA:  # transfer: 16 = PQ (HDR10), 18 = HLG
                                                t["tr"] = int.from_bytes(buf[a6:b6], "big")
                        if t.get("type") == 1 and "w" not in out:
                            out["w"], out["h"] = t.get("w"), t.get("h")
                            out["c"] = MKV_CODECS.get(t.get("codec"), (t.get("codec") or "").replace("V_", ""))
                            if t.get("tr") in (16, 18):
                                out["hdr"] = "HLG HDR" if t["tr"] == 18 else "HDR10"
                            if t.get("dd"):
                                out["f"] = round(1e9 / t["dd"], 2)
                elif e2 == 0x1F43B675:  # first Cluster: header part is over
                    break
            break
    except Exception:
        pass
    return out


def probe_video(path):
    """Resolution / codec / length / fps from the file's own header. Returns {} when it can't tell."""
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext in (".mp4", ".mov", ".m4v"):
            return _probe_mp4(path)
        if ext in (".webm", ".mkv"):
            return _probe_mkv(path)
    except Exception as e:  # noqa
        LOG.info("could not read video header of %s: %s", path, e)
    return {}
