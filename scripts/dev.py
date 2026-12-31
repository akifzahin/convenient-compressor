"""Development start-up in one window: the Python engine and the React dev server together.

Press Ctrl+C (or close the window) to stop both.
"""
import os
import shutil
import socket
import subprocess
import sys
import time
import webbrowser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONTEND = os.path.join(ROOT, "frontend")
URL = "http://localhost:5173"


def listening(port):
    try:
        with socket.create_connection(("localhost", port), timeout=0.3):
            return True
    except OSError:
        return False


def stop(proc):
    if proc is None or proc.poll() is not None:
        return
    if os.name == "nt":  # npm starts node underneath, so stop the whole tree we started
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    else:
        proc.terminate()


def pids_on(netstat, ports):
    """Which processes are listening on these ports, read from 'netstat -ano' (Windows)."""
    found = set()
    for line in netstat.splitlines():
        parts = line.split()
        if len(parts) == 5 and parts[3] == "LISTENING" and parts[1].rsplit(":", 1)[-1] in ports:
            found.add(parts[4])
    return found


def stop_all():
    """For the VS Code stop button: end whatever is still serving the app."""
    if os.name != "nt":
        return 0
    out = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, errors="replace").stdout
    for pid in pids_on(out, {"8765", "5173"}):
        subprocess.run(["taskkill", "/PID", pid, "/T", "/F"], capture_output=True)
    return 0


def update(root=ROOT):
    """Get the newest code from GitHub before starting. Any problem is only a warning: the app still starts.
    Returns True when the frontend packages changed and need installing again."""
    git = shutil.which("git")
    if not git:
        return False

    def run(*args):
        return subprocess.run([git] + list(args), cwd=root, capture_output=True, text=True, errors="replace", timeout=60,
                              stdin=subprocess.DEVNULL, env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))

    try:
        print("Checking for updates...")
        before = run("rev-parse", "HEAD").stdout.strip()
        pulled = run("pull", "--ff-only")  # never merges, so it cannot leave your files half changed
        if pulled.returncode:
            print("Could not update, starting the version you have:\n" + pulled.stderr.strip())
            return False
        after = run("rev-parse", "HEAD").stdout.strip()
        if before == after:
            print("Already up to date.")
            return False
        print("Updated to " + run("log", "-1", "--format=%h %s").stdout.strip())
        return run("diff", "--quiet", before, after, "--", "frontend/package-lock.json").returncode == 1
    except (OSError, subprocess.TimeoutExpired) as e:
        print("Could not update, starting the version you have:", e)
        return False


def main():
    if listening(8765) or listening(5173):
        print("The app already seems to be running. Close the other window first.")
        return 1
    npm, node = shutil.which("npm"), shutil.which("node")
    if not npm or not node:
        print("Node.js was not found. Install Node.js (LTS) from https://nodejs.org")
        return 1
    if update() or not os.path.isdir(os.path.join(FRONTEND, "node_modules")):
        print("Installing the frontend packages...")
        if subprocess.run([npm, "ci"], cwd=FRONTEND).returncode:
            return 1
    engine = web = None
    try:
        engine = subprocess.Popen([sys.executable, "convenient_compressor.py"], cwd=ROOT, env=dict(os.environ, CC_DEV="1"))
        # Vite is started through node itself: going through npm.cmd makes Windows ask questions on Ctrl+C.
        web = subprocess.Popen([node, os.path.join("node_modules", "vite", "bin", "vite.js"), "--strictPort"], cwd=FRONTEND)
        opened = False
        while engine.poll() is None and web.poll() is None:
            if not opened and listening(5173) and listening(8765):
                webbrowser.open(URL)
                opened = True
            time.sleep(0.4)
        print("One part stopped unexpectedly. The messages above say why.")
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        stop(web)
        stop(engine)


if __name__ == "__main__":
    sys.exit(stop_all() if "--stop" in sys.argv else main())
