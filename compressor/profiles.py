"""Saved profiles and the free-disk-space check."""
import json
import os
import shutil
from .core import ITEMS, PROFILES_PATH
from .reports import fmt_bytes


def profiles_load():
    try:
        with open(PROFILES_PATH, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def profiles_save(data):
    tmp = PROFILES_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    os.replace(tmp, PROFILES_PATH)


def disk_warning(ids, outdir):
    need = {}
    for i in ids:
        it = ITEMS[i]
        folder = outdir or os.path.dirname(it["path"])
        try:
            dev = os.stat(folder).st_dev
        except OSError:
            continue
        cur = need.setdefault(dev, [folder, 0.0])
        cur[1] += it["size"] * (0.35 if it["kind"] == "image" else 0.6)
    msgs = []
    for folder, nb in need.values():
        try:
            free = shutil.disk_usage(folder).free
        except OSError:
            continue
        if free < nb + 256 * 1024 * 1024:
            msgs.append("%s has only %s free; this run may need up to about %s." % (folder, fmt_bytes(free), fmt_bytes(nb)))
    return "\n".join(msgs)
