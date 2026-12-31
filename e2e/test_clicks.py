"""Clicks through the app like a user and checks the files that come out."""
import hashlib
import json
import re
import subprocess

import pytest
from PIL import Image
from playwright.sync_api import expect


def snapshot(folder):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir() if p.is_file()}


def button(page, name):
    return page.get_by_role("button", name=name, exact=True)


def to_options(page, folder):
    button(page, "Start").click()
    page.get_by_text("Paste a folder path instead").click()
    box = page.get_by_placeholder("Paste a folder path and press Enter")
    box.fill(str(folder))
    box.press("Enter")
    button(page, "Continue").click()
    expect(page.get_by_text("Here's what we found")).to_be_visible(timeout=90000)
    button(page, "Continue").click()
    expect(button(page, "Compress now")).to_be_visible()


def open_row(page, name):
    page.get_by_role("button", name=re.compile("^" + name)).click()


def card(page, title):
    return page.get_by_role("radio", name=re.compile("^" + re.escape(title)))


def compress(page):
    button(page, "Compress now").click()
    expect(page.get_by_role("heading", name=re.compile("^Done"))).to_be_visible(timeout=240000)


def new_files(folder, before, extensions):
    return sorted(p for p in folder.iterdir() if p.name not in before and p.suffix.lower() in extensions)


def streams(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)],
                         check=True, capture_output=True, text=True).stdout
    return {s["codec_type"]: s for s in json.loads(out)["streams"]}


def test_whole_flow_keeps_originals(page, media):
    before = snapshot(media)
    to_options(page, media)
    compress(page)
    after = snapshot(media)
    assert {name: after.get(name) for name in before} == before, "an original was changed or removed"
    assert len(new_files(media, before, {".webp"})) == 2
    assert len(new_files(media, before, {".mp4"})) == 1
    expect(page.get_by_text("Smaller copies", exact=True)).to_be_visible()
    expect(page.get_by_text("All your runs")).to_be_visible()
    expect(button(page, "Move 3 originals to Recycle Bin")).to_be_visible()
    expect(page.get_by_text("Empty the Recycle Bin")).to_be_visible()
    expect(page.get_by_title("Open this folder")).to_be_visible()
    button(page, "Go back to select").click()
    expect(button(page, "Continue")).to_be_visible()


@pytest.mark.parametrize("fmt, size, extension, width", [
    ("WebP", "Original size", ".webp", 2400),
    ("JPEG", "Longest side up to 1920 px", ".jpg", 1920),
])
def test_photo_choices(page, media, fmt, size, extension, width):
    before = snapshot(media)
    to_options(page, media)
    open_row(page, "Photos")
    card(page, fmt).click()
    page.get_by_label("Photo size").select_option(label=size)
    compress(page)
    made = new_files(media, before, {extension})
    assert len(made) == 2
    with Image.open(made[0]) as im:
        assert im.width == width


@pytest.mark.parametrize("codec, resolution, sound, want_codec, want_height, want_sound", [
    ("H.265", "480p", "Keep as it is", "hevc", 480, True),
    ("H.264", "Original", "Remove the sound", "h264", 720, False),
    ("AV1", "720p", "Make it smaller", "av1", 720, True),
])
def test_video_choices(page, media, codec, resolution, sound, want_codec, want_height, want_sound):
    before = snapshot(media)
    to_options(page, media)
    open_row(page, "Videos")
    page.get_by_label("Resolution").select_option(label=resolution)
    page.get_by_label("Sound").select_option(label=sound)
    expect(card(page, codec)).to_be_enabled(timeout=60000)
    card(page, codec).click()
    compress(page)
    made = new_files(media, before, {".mp4"})
    assert len(made) == 1
    found = streams(made[0])
    assert found["video"]["codec_name"] == want_codec
    assert found["video"]["height"] == want_height
    assert ("audio" in found) == want_sound


def test_save_to_another_folder(page, media, tmp_path):
    before = snapshot(media)
    out = tmp_path / "smaller"
    to_options(page, media)
    open_row(page, "Save to")
    card(page, "A folder I pick").click()
    button(page, "Choose").click()
    page.get_by_role("button", name=re.compile("^Drive C")).click()
    expect(button(page, "New folder")).to_be_visible()
    button(page, "Cancel").click()
    page.get_by_placeholder("Folder for the smaller copies").fill(str(out))
    expect(page.get_by_role("checkbox", name=re.compile("^Copy the files that aren't compressed"))).to_be_checked()
    compress(page)
    assert snapshot(media) == before
    assert len(list(out.iterdir())) == 3


def test_saying_no_to_removing_originals_does_nothing(page, media):
    before = snapshot(media)
    to_options(page, media)
    button(page, "Move originals to Recycle Bin").click()
    asked = []

    def say_no(dialog):
        asked.append(dialog.message)
        dialog.dismiss()

    page.on("dialog", say_no)
    button(page, "Compress now").click()
    page.wait_for_timeout(2000)
    assert asked and "Recycle Bin" in asked[0]
    expect(button(page, "Compress now")).to_be_visible()
    assert snapshot(media) == before


def test_reload_and_back(page, media):
    to_options(page, media)
    page.wait_for_timeout(1000)  # the app saves its place a moment after each change
    page.reload()
    expect(button(page, "Compress now")).to_be_visible()
    button(page, "Back").click()
    expect(page.get_by_text("Here's what we found")).to_be_visible()


def test_report_ranks_by_savings(page, media):
    button(page, "Start").click()
    page.get_by_text("Paste a folder path instead").click()
    box = page.get_by_placeholder("Paste a folder path and press Enter")
    box.fill(str(media))
    box.press("Enter")
    button(page, "Continue").click()
    expect(page.get_by_text("What's worth compressing")).to_be_visible(timeout=90000)
    expect(page.get_by_text(re.compile("You could free about"))).to_be_visible(timeout=60000)
    expect(page.get_by_text(re.compile("→ about ")).first).to_be_visible()
    page.get_by_role("button", name=re.compile(": 3 files,")).click()
    page.get_by_role("button", name="clip.mp4", exact=True).last.click()
    viewer = page.get_by_role("dialog", name="clip.mp4")
    expect(viewer.locator("video").or_(viewer.get_by_role("button", name="Open in my video player"))).to_be_visible()
    button(page, "Close").click()
    expect(viewer).to_have_count(0)


def test_stop_after_and_skip_are_offered(page, media):
    to_options(page, media)
    page.get_by_label("Stop after").select_option(label="8 hours")
    expect(page.get_by_text("Biggest savings go first.", exact=False)).to_be_visible()
    open_row(page, "Videos")
    expect(page.get_by_text(re.compile("Videos would come to about"))).to_be_visible(timeout=90000)
    expect(page.get_by_role("checkbox", name="Skip videos that are already small for their length")).to_be_checked()
    compress(page)


def test_copies_are_found_and_nothing_is_picked(page, media):
    with Image.effect_noise((12, 8), 90) as pattern:
        big = pattern.convert("RGB").resize((1200, 800), Image.BICUBIC)
    big.save(str(media / "beach.png"))
    big.resize((600, 400)).save(str(media / "beach_copy.jpg"), quality=80)
    button(page, "Start").click()
    page.get_by_text("Paste a folder path instead").click()
    box = page.get_by_placeholder("Paste a folder path and press Enter")
    box.fill(str(media))
    box.press("Enter")
    button(page, "Continue").click()
    expect(page.get_by_text("Here's what we found")).to_be_visible(timeout=90000)
    button(page, "Find copies").click()
    expect(page.get_by_role("img", name="beach.png")).to_be_visible(timeout=60000)
    expect(page.get_by_text("Similar", exact=True)).to_be_visible()
    expect(page.get_by_role("checkbox", name="Remove beach_copy.jpg")).not_to_be_checked()
    button(page, "Tick the extras for me").click()
    expect(page.get_by_role("checkbox", name="Remove beach_copy.jpg")).to_be_checked()
    expect(page.get_by_role("checkbox", name="Remove beach.png")).not_to_be_checked()
    page.get_by_role("checkbox", name="Similar photos (look alike)").click()  # exact copies only: these two are not
    button(page, "Look again").click()
    expect(page.get_by_text("No copies found. Nice and tidy.")).to_be_visible(timeout=60000)


def test_progress_screen_has_files_and_log(page, media):
    to_options(page, media)
    button(page, "Compress now").click()
    button(page, "Pause").click()
    expect(page.get_by_text("Paused")).to_be_visible()
    expect(page.get_by_text("saved so far")).to_be_visible()
    expect(page.get_by_role("img", name=re.compile("^Squeezing "))).to_be_visible(timeout=60000)
    expect(page.get_by_label("Log", exact=True)).to_have_value(re.compile("run "), timeout=30000)
    expect(button(page, "Copy")).to_be_enabled()
    button(page, "Resume").click()
    expect(page.get_by_role("heading", name=re.compile("^Done"))).to_be_visible(timeout=240000)
    expect(page.get_by_label("Log", exact=True)).to_have_value(re.compile("done "))


def test_replace_as_i_go_warns_then_deletes_the_originals(page, media):
    before = snapshot(media)
    to_options(page, media)
    button(page, "Replace as I go (saves space)").click()
    expect(page.get_by_text("Originals are deleted for good")).to_be_visible()
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.accept()))
    compress(page)
    assert "DELETED FOR GOOD" in asked[0]
    assert not set(before) & set(snapshot(media)), "an original was left behind"
    assert len(new_files(media, before, {".webp"})) == 2
    assert len(new_files(media, before, {".mp4"})) == 1
    expect(page.get_by_text("deleted for good as it went", exact=False)).to_be_visible()
    expect(page.get_by_text("Empty the Recycle Bin")).to_be_hidden()


def test_resume_goes_straight_to_compressing(page, media):
    to_options(page, media)
    page.on("dialog", lambda d: d.accept())
    button(page, "Compress now").click()
    button(page, "Pause").click()
    button(page, "Stop").click()
    expect(page.get_by_role("heading", name="Stopped")).to_be_visible(timeout=120000)
    page.evaluate("sessionStorage.clear()")  # like closing the app
    page.reload()
    scans = []
    page.on("request", lambda r: scans.append(r.url) if "scanstart" in r.url else None)
    button(page, "Resume").click()
    expect(page.get_by_role("heading", name=re.compile("^Done"))).to_be_visible(timeout=240000)
    assert len(list(media.glob("*.webp"))) == 2
    assert len(list(media.glob("*_cc*.mp4"))) == 1
    assert not scans, "Resume scanned the folders again"


def test_move_from_android_opens_and_closes(page):
    button(page, "Start").click()
    button(page, "Move from Android").click()
    dialog = page.get_by_role("dialog", name="Move from Android")
    expect(dialog).to_be_visible()
    button(page, "Close").click()
    expect(dialog).to_be_hidden()


def test_a_video_left_alone_by_the_test_can_be_compressed_anyway(page, tmp_path):
    folder = tmp_path / "long"
    folder.mkdir()
    # already very low quality, so compressing it again can't make it smaller
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30",
                    "-vf", "noise=alls=40:allf=t", "-t", "125", "-c:v", "libx264", "-preset", "veryfast", "-crf", "40",
                    "-pix_fmt", "yuv420p", str(folder / "long.mp4")], check=True)
    to_options(page, folder)
    open_row(page, "Videos")
    page.get_by_label("Skip videos that are already small for their length").uncheck()
    compress(page)
    expect(page.get_by_text("Left alone after a short test")).to_be_visible()
    button(page, "Compress anyway").click()
    expect(page.get_by_role("heading", name=re.compile("^Done"))).to_be_visible(timeout=180000)
    expect(button(page, "Compress anyway")).to_be_hidden()


def test_move_from_android_asks_before_deleting(page, tmp_path):
    """The phone is faked in the browser: this checks the screens and what they send."""
    sent = []
    move = {"state": "idle"}
    done = {"state": "done", "dest": str(tmp_path), "files_done": 2, "files_total": 2, "bytes_done": 20, "bytes_total": 20,
            "checked_bytes": 20, "check_total": 20, "verified": 2, "verified_bytes": 20, "failed": [], "failed_count": 0,
            "error": "", "cancelled": False, "deleted": 0, "deleted_bytes": 0, "kept": 0, "deletable": 2, "deletable_bytes": 20}

    def answer(route):
        name = route.request.url.rsplit("/", 1)[1]
        body = route.request.post_data_json
        sent.append((name, body))
        if name == "phonecopy":
            move.update(done)
        if name == "phonedelete":
            move.update(state="deleted", deleted=2, deleted_bytes=20, deletable=0)
        replies = {"phonestatus": {"adb": True, "devices": [{"serial": "x", "state": "device", "name": "Test phone"}]},
                   "phonefolders": {"state": "done", "folders": [{"path": "/sdcard/DCIM", "name": "DCIM", "files": 2, "bytes": 20, "videos": 0}]},
                   "phonecover": {"src": ""},
                   "phonecopystatus": move,
                   "phonecopied": {"files": [{"id": 1, "name": "IMG_1.jpg", "size": 10, "kind": "image", "checked": True}], "more": 0}}
        route.fulfill(json=replies.get(name, {"ok": True}))

    page.route("**/api/phone*", answer)
    page.route("**/api/listdir", lambda r: r.fulfill(json={"path": str(tmp_path), "parent": "", "dirs": [], "files": [], "media": 0}))
    button(page, "Start").click()
    button(page, "Move from Android").click()
    page.get_by_role("checkbox", name=re.compile("Select all")).click()
    page.get_by_role("button", name=re.compile("Choose where to copy")).click()
    button(page, "Choose this folder").click()
    expect(page.get_by_text("IMG_1.jpg")).to_be_visible()
    button(page, "Delete 2 files from phone").click()
    assert not [s for s in sent if s[0] == "phonedelete"]  # nothing is deleted before the second yes
    button(page, "Yes, delete").click()
    expect(page.get_by_text("2 files deleted from your phone")).to_be_visible()
    assert ("phonedelete", {"count": 2}) in sent


def test_size_groups_are_added_up_before_compressing(page, tmp_path):
    folder = tmp_path / "big"
    folder.mkdir()
    for name, megabytes in (("large.mp4", 1100), ("medium.mp4", 600)):
        with open(folder / name, "wb") as f:
            f.truncate(megabytes * 1024 * 1024)  # only the size matters on this screen
    button(page, "Start").click()
    page.get_by_text("Paste a folder path instead").click()
    box = page.get_by_placeholder("Paste a folder path and press Enter")
    box.fill(str(folder))
    box.press("Enter")
    button(page, "Continue").click()
    expect(page.get_by_text("Pick the files to compress first")).to_be_visible(timeout=90000)
    bar = page.get_by_role("region", name="Selection")
    expect(bar).to_have_count(0)
    page.get_by_role("button", name="Add Largest to selection").click()
    expect(bar).to_contain_text("1 file selected")
    page.get_by_role("button", name="Add Medium to selection").click()
    expect(bar).to_contain_text("2 files selected")
    button(page, "Compress selected").click()
    expect(button(page, "Compress now")).to_be_visible()
