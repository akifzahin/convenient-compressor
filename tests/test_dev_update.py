"""Start app pulls the newest code first, and starts anyway when it cannot."""
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dev  # noqa: E402


def git(folder, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"] + list(args),
                   cwd=folder, check=True, capture_output=True)


def commit(folder, name, text):
    path = folder / name
    path.parent.mkdir(exist_ok=True)
    path.write_text(text)
    git(folder, "add", "-A")
    git(folder, "commit", "-m", text)


def test_update_pulls_and_survives_problems(tmp_path):
    origin, mine = tmp_path / "origin", tmp_path / "mine"
    origin.mkdir()
    git(origin, "init")
    commit(origin, "a.txt", "one")
    git(tmp_path, "clone", str(origin), str(mine))
    assert dev.update(str(mine)) is False  # nothing new

    commit(origin, "a.txt", "two")
    assert dev.update(str(mine)) is False and (mine / "a.txt").read_text() == "two"

    commit(origin, "frontend/package-lock.json", "new packages")
    assert dev.update(str(mine)) is True

    commit(origin, "a.txt", "three")
    (mine / "a.txt").write_text("my own edit")
    assert dev.update(str(mine)) is False and (mine / "a.txt").read_text() == "my own edit"
