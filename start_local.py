"""Start the planner on this computer only."""

import os
from importlib import metadata
import socket
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
from urllib.request import urlopen
import webbrowser

ROOT = Path(__file__).resolve().parent
URL = "http://127.0.0.1:3000/"


def open_dashboard():
    for _ in range(60):
        try:
            with urlopen(URL, timeout=1) as response:
                if b"<title>Tatkal AI Agent</title>" in response.read():
                    webbrowser.open(URL)
                    return
        except OSError:
            pass
        time.sleep(0.25)


def dependencies_ready():
    try:
        from packaging.requirements import Requirement

        for line in Path("requirements.txt").read_text(encoding="utf8").splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            item = Requirement(line)
            if item.marker and not item.marker.evaluate():
                continue
            if metadata.version(item.name) not in item.specifier:
                return False
    except ImportError:
        return False
    return subprocess.run([sys.executable, "-m", "pip", "check"]).returncode == 0


def ensure_dependencies():
    if dependencies_ready():
        return
    print("Installing missing or incompatible dependencies...", flush=True)
    subprocess.check_call(
        [sys.executable, "-m", "pip", "install", "-r", "requirements.txt"]
    )
    if not dependencies_ready():
        sys.exit(
            "Package check failed. See README.md to recreate the virtual environment."
        )


def main():
    os.chdir(ROOT)
    if sys.version_info < (3, 11):
        sys.exit("Please install Python 3.12 and try again.")
    env = ROOT / ".venv"
    python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.exists():
        subprocess.check_call([sys.executable, "-m", "venv", str(env)])
    if Path(sys.prefix).resolve() != env.resolve():
        sys.exit(subprocess.call([str(python), __file__, *sys.argv[1:]]))

    ensure_dependencies()

    import uvicorn
    from playwright.sync_api import sync_playwright

    installed = bool(shutil.which("chromium"))
    if not installed:
        with sync_playwright() as pw:
            installed = Path(pw.chromium.executable_path).is_file()
        if not installed:
            print("Installing Chromium for the offline booking simulator…", flush=True)
            result = subprocess.run(
                [sys.executable, "-m", "playwright", "install", "chromium"]
            )
            installed = result.returncode == 0
            if not installed:
                print(
                    "Chromium installation failed. The planner can still run. Retry installation before starting the agent."
                )

    if "--check" in sys.argv:
        if not installed:
            sys.exit("Chromium is required to run simulations.")
        print("Local dependencies and Chromium found.")
        return

    with socket.socket() as probe:
        try:
            probe.bind(("127.0.0.1", 3000))
        except OSError:
            sys.exit("Cannot bind port 3000. Close the other server and try again.")
    print(f"Open {URL} on this computer. Press Ctrl+C to stop.", flush=True)
    if "--no-browser" not in sys.argv:
        threading.Thread(target=open_dashboard, daemon=True).start()
    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=3000,
        access_log=False,
        proxy_headers=False,
    )


if __name__ == "__main__":
    try:
        main()
    except (subprocess.CalledProcessError, OSError):
        sys.exit(
            "Local setup failed. Check network access, disk space and folder permissions."
        )
