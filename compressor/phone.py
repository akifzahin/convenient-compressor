"""Move from Android, step 1: get Google's adb tool and pair/connect a phone over Wi-Fi."""
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

from . import qr
from .core import DATA_DIR, LOG

NOWIN = 0x08000000 if os.name == "nt" else 0
TOOLS_DIR = os.path.join(DATA_DIR, "platform-tools")
_OS = {"win32": "windows", "darwin": "darwin"}.get(sys.platform, "linux")
TOOLS_URL = "https://dl.google.com/android/repository/platform-tools-latest-%s.zip" % _OS
INSTALL = {"state": "idle", "pct": 0, "error": ""}
PAIRING = {"name": "", "password": ""}  # what the QR code on screen says
NOTE = {"text": "", "failed": False}  # why the phone has not connected yet, in plain words
SEARCH = {"broken": False}  # this copy of adb cannot look for phones on the Wi-Fi
_LAST = {}  # what was last printed, so checking every two seconds does not flood the terminal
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


def env():
    return dict(os.environ, ADB_MDNS_OPENSCREEN="1")  # adb's own Wi-Fi search, so no extra Windows service is needed


def _run(args, timeout=30):
    adb = find_adb()
    if not adb:
        raise RuntimeError("The phone tool is not installed yet.")
    # Start the background server without pipes: on Windows it would keep them open and the next call would hang.
    subprocess.run([adb, "start-server"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30, creationflags=NOWIN, env=env())
    r = subprocess.run([adb] + args, capture_output=True, timeout=timeout, creationflags=NOWIN, env=env())
    return (r.stdout + r.stderr).decode("utf-8", "replace").strip()


def say(msg):
    """Print to the terminal (and keep in the log file) for debugging the connection."""
    LOG.info("phone: %s", msg)
    print("[phone]", msg, flush=True)


def say_changes(key, msg):
    if _LAST.get(key) != msg:
        _LAST[key] = msg
        say(msg)


def parse_devices(text):
    out = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 2 or parts[1] not in ("device", "unauthorized", "offline"):
            continue
        extra = dict(p.split(":", 1) for p in parts[2:] if ":" in p)
        out.append({"serial": parts[0], "state": parts[1], "name": extra.get("model", parts[0]).replace("_", " ")})
    return out


def _check_search():
    """Can adb look for phones? A server that was already running may need one restart to be able to."""
    text = _run(["mdns", "check"])
    say("mdns check: " + text)
    if "unavailable" in text:
        say("restarting adb to switch its Wi-Fi search on")
        _run(["kill-server"])
        text = _run(["mdns", "check"])
        say("mdns check: " + text)
    SEARCH["broken"] = "unavailable" in text
    if SEARCH["broken"]:
        NOTE.update(text="This copy of adb can't search your Wi-Fi. Download the latest one, or close Android Studio and try again.",
                    failed=True)


def new_qr():
    """The pairing code to show as a QR, kept until it has been used: asking twice must not change it.
    The phone then announces itself on the Wi-Fi under this name."""
    if not PAIRING["name"]:
        PAIRING.update(name="cc-" + secrets.token_hex(4), password=secrets.token_hex(5))
        _LAST.clear()
        say("showing a new QR code, waiting for the phone to announce itself as " + PAIRING["name"])
        try:
            say("using %s | %s" % (find_adb(), _run(["version"]).replace("\n", " / ")))
            _check_search()
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as e:
            say("could not ask adb about itself: %s" % e)
    return {"qr": qr.matrix("WIFI:T:ADB;S:%s;P:%s;;" % (PAIRING["name"], PAIRING["password"]))}


def parse_services(text):
    """'adb mdns services': the phones announcing themselves on this Wi-Fi."""
    out = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 3 and "_adb" in parts[1] and ADDRESS.fullmatch(parts[2]):
            kind = "pairing" if "pairing" in parts[1] else "connect"
            out.append({"name": parts[0], "kind": kind, "address": parts[2]})
    return out


def reset():
    """'Try again': restart adb (which restarts its Wi-Fi search) and make a new QR code."""
    say("trying again: restarting adb")
    PAIRING.update(name="", password="")
    NOTE.update(text="", failed=False)
    try:
        _run(["kill-server"])
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as e:
        say("could not restart adb: %s" % e)
    return new_qr()


def _services():
    text = _run(["mdns", "services"])
    say_changes("mdns", "mdns services: " + (text.replace("\n", " | ") or "(nothing)"))
    return parse_services(text)


def _auto():
    """Finish a QR pairing if the phone has scanned it, then connect to any phone that is already paired."""
    found = _services()
    if not NOTE["failed"]:
        NOTE["text"] = "" if found else (
            "This PC can't see your phone on the Wi-Fi yet. If Wireless debugging is on, allow adb through Windows Firewall."
        )
    others = [s["name"] for s in found if s["kind"] == "pairing" and s["name"] != PAIRING["name"]]
    if others:
        say_changes("others", "a phone is offering to pair under another name: %s" % ", ".join(others))
    for s in found:
        if s["kind"] == "pairing" and PAIRING["name"] and s["name"] == PAIRING["name"]:
            reply = _talk(["pair", s["address"], PAIRING["password"]], r"successfully paired")
            say("QR scanned, pairing with %s: %s" % (s["address"], reply))
            if reply.get("ok"):
                PAIRING.update(name="", password="")
                NOTE.update(text="", failed=False)
                found = _services()
            else:
                NOTE.update(text="Your phone was found, but pairing failed: " + reply["error"], failed=True)
            break
    for s in found:
        if s["kind"] == "connect":
            say_changes("connect " + s["address"], "connect %s: %s" % (s["address"], _run(["connect", s["address"]])))


def status():
    if not find_adb():
        return {"adb": False, "devices": []}
    try:
        devices = parse_devices(_run(["devices", "-l"]))
        if not any(d["state"] == "device" for d in devices):
            _auto()
            devices = parse_devices(_run(["devices", "-l"]))
        say_changes("devices", "devices: %s" % (devices or "none"))
        if any(d["state"] == "device" for d in devices):
            NOTE.update(text="", failed=False)
        return {"adb": True, "devices": devices, "note": NOTE["text"], "failed": NOTE["failed"],
                "can_update": SEARCH["broken"] and not find_adb().startswith(TOOLS_DIR)}
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as e:
        say_changes("error", "error: %s" % e)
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
    """Pair with the 6-digit code. Without an address, the phone showing the code is found on the Wi-Fi."""
    address, code = str(address or "").strip(), str(code or "").strip()
    if not re.fullmatch(r"\d{6}", code):
        return {"error": "Enter the 6-digit code shown on your phone."}
    if not address:
        try:
            address = next((s["address"] for s in _services() if s["kind"] == "pairing"), "")
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as e:
            return {"error": str(e)[:200]}
        if not address:
            return {"error": "Couldn't see your phone. Keep the code showing, or type the address too."}
    if not ADDRESS.fullmatch(address):
        return {"error": "Enter the address like 192.168.0.5:37123."}
    return _talk(["pair", address, code], r"successfully paired")


def connect(address):
    address = str(address or "").strip()
    if not ADDRESS.fullmatch(address):
        return {"error": "Enter the address like 192.168.0.5:40000."}
    return _talk(["connect", address], r"^(already )?connected to")
