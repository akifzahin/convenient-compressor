import subprocess

from compressor import phone


def test_devices_are_read_from_adb_output():
    text = "List of devices attached\n192.168.0.5:40000    device product:x model:Pixel_8 device:y\nabc    unauthorized\n"
    assert phone.parse_devices(text) == [
        {"serial": "192.168.0.5:40000", "state": "device", "name": "Pixel 8"},
        {"serial": "abc", "state": "unauthorized", "name": "abc"},
    ]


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
