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


def main():
    if listening(8765) or listening(5173):
        print("The app already seems to be running. Close the other window first.")
        return 1
    npm, node = shutil.which("npm"), shutil.which("node")
    if not npm or not node:
        print("Node.js was not found. Install Node.js (LTS) from https://nodejs.org")
        return 1
    if not os.path.isdir(os.path.join(FRONTEND, "node_modules")):
        print("First run on this PC: installing the frontend packages...")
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
    sys.exit(main())
