import subprocess

from compressor import phone


def test_devices_are_read_from_adb_output():
    text = "List of devices attached\n192.168.0.5:40000    device product:x model:Pixel_8 device:y\nabc    unauthorized\n"
    assert phone.parse_devices(text) == [
        {"serial": "192.168.0.5:40000", "state": "device", "name": "Pixel 8"},
        {"serial": "abc", "state": "unauthorized", "name": "abc"},
    ]


def test_scanning_the_qr_pairs_and_connects_by_itself(monkeypatch):
    calls = []
    phone.new_qr()
    name, password = phone.PAIRING["name"], phone.PAIRING["password"]

    def run(args, timeout=30):
        calls.append(args)
        if args[0] == "mdns":
            return "List of discovered mdns services\n%s\t_adb-tls-pairing._tcp\t192.168.0.5:1\nadb-X\t_adb-tls-connect._tcp.\t192.168.0.5:2" % name
        return {"devices": "List of devices attached", "pair": "Successfully paired to x", "connect": "connected to x"}[args[0]]

    monkeypatch.setattr(phone, "find_adb", lambda: "adb")
    monkeypatch.setattr(phone, "_run", run)
    phone.status()
    assert ["pair", "192.168.0.5:1", password] in calls and ["connect", "192.168.0.5:2"] in calls


def test_adb_is_restarted_once_when_it_cannot_search(monkeypatch):
    calls = []

    def run(args, timeout=30):
        calls.append(args)
        return "ERROR: mdns daemon unavailable" if args[0] == "mdns" else ""

    monkeypatch.setattr(phone, "_run", run)
    monkeypatch.setitem(phone.NOTE, "failed", False)
    monkeypatch.setitem(phone.SEARCH, "broken", False)
    phone._check_search()
    assert calls.count(["kill-server"]) == 1 and phone.SEARCH["broken"] and phone.NOTE["failed"]


def test_qr_is_a_square_grid():
    grid = phone.new_qr()["qr"]
    assert len(grid) == 29 and all(len(row) == 29 for row in grid)


def test_bad_input_never_reaches_adb(monkeypatch):
    monkeypatch.setattr(phone, "_run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("adb was called")))
    assert "error" in phone.pair("--help", "123456")
    assert "error" in phone.pair("192.168.0.5:1", "12ab56")
    assert "error" in phone.connect("192.168.0.5")


def test_replies_are_judged_by_their_text(monkeypatch):
    replies = {"pair": "Successfully paired to 192.168.0.5:1", "connect": "failed to connect to 192.168.0.5:2"}
    monkeypatch.setattr(phone, "_run", lambda args, timeout=30: replies[args[0]])
    assert phone.pair("192.168.0.5:1", "123456") == {"ok": True}
    assert "failed" in phone.connect("192.168.0.5:2")["error"]


def test_silent_phone_gives_a_plain_message(monkeypatch):
    def slow(args, timeout=30):
        raise subprocess.TimeoutExpired("adb", timeout)

    monkeypatch.setattr(phone, "_run", slow)
    assert "same Wi-Fi" in phone.connect("192.168.0.5:2")["error"]


def test_status_route(api, monkeypatch):
    monkeypatch.setattr(phone, "find_adb", lambda: None)
    reply = api("/api/phonestatus")
    assert "adb" in str(reply) and "devices" in str(reply)
