"""Move from Android, step 1: get Google's adb tool and pair/connect a phone over Wi-Fi."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

from .core import DATA_DIR, LOG

NOWIN = 0x08000000 if os.name == "nt" else 0
TOOLS_DIR = os.path.join(DATA_DIR, "platform-tools")
_OS = {"win32": "windows", "darwin": "darwin"}.get(sys.platform, "linux")
TOOLS_URL = "https://dl.google.com/android/repository/platform-tools-latest-%s.zip" % _OS
INSTALL = {"state": "idle", "pct": 0, "error": ""}
ADDRESS = re.compile(r"[A-Za-z0-9][A-Za-z0-9.\-]*:\d{1,5}")


def find_adb():
    local = os.path.join(TOOLS_DIR, "platform-tools", "adb.exe" if os.name == "nt" else "adb")
    return local if os.path.isfile(local) else shutil.which("adb")


def install_run():
    """Download Google's platform-tools zip and unpack it into the data folder."""
    try:
        with tempfile.TemporaryDirectory() as tmp:
            zpath = os.path.join(tmp, "tools.zip")
            with urllib.request.urlopen(TOOLS_URL, timeout=60) as r, open(zpath, "wb") as f:
                total, got = int(r.headers.get("Content-Length") or 0), 0
                while True:
                    chunk = r.read(256 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
                    got += len(chunk)
                    INSTALL["pct"] = got * 100 // total if total else 0
            with zipfile.ZipFile(zpath) as z:
                z.extractall(TOOLS_DIR)
        if os.name != "nt":
            os.chmod(find_adb(), 0o755)
        INSTALL.update(state="done", pct=100)
    except Exception as e:  # noqa
        LOG.exception("adb download failed")
        INSTALL.update(state="error", error=str(e)[:200])


def _run(args, timeout=30):
    adb = find_adb()
    if not adb:
        raise RuntimeError("The phone tool is not installed yet.")
    # Start the background server without pipes: on Windows it would keep them open and the next call would hang.
    subprocess.run([adb, "start-server"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30, creationflags=NOWIN)
    r = subprocess.run([adb] + args, capture_output=True, timeout=timeout, creationflags=NOWIN)
    return (r.stdout + r.stderr).decode("utf-8", "replace").strip()


def parse_devices(text):
    out = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 2 or parts[1] not in ("device", "unauthorized", "offline"):
            continue
        extra = dict(p.split(":", 1) for p in parts[2:] if ":" in p)
        out.append({"serial": parts[0], "state": parts[1], "name": extra.get("model", parts[0]).replace("_", " ")})
    return out


def status():
    if not find_adb():
        return {"adb": False, "devices": []}
    try:
        return {"adb": True, "devices": parse_devices(_run(["devices", "-l"]))}
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as e:
        return {"adb": True, "devices": [], "error": str(e)[:200]}


def _talk(args, good):
    try:
        text = _run(args)
    except subprocess.TimeoutExpired:
        return {"error": "The phone did not answer. Check that both are on the same Wi-Fi."}
    except (OSError, RuntimeError) as e:
        return {"error": str(e)[:200]}
    if re.search(good, text, re.I | re.M):
        return {"ok": True}
    return {"error": text[:200] or "That did not work."}


def pair(address, code):
    address, code = str(address or "").strip(), str(code or "").strip()
    if not ADDRESS.fullmatch(address) or not re.fullmatch(r"\d{6}", code):
        return {"error": "Enter the address like 192.168.0.5:37123 and the 6-digit code."}
    return _talk(["pair", address, code], r"successfully paired")


def connect(address):
    address = str(address or "").strip()
    if not ADDRESS.fullmatch(address):
        return {"error": "Enter the address like 192.168.0.5:40000."}
    return _talk(["connect", address], r"^(already )?connected to")
