"""Start the planner on this computer only."""

import os
from importlib import metadata
import secrets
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


RUN = ROOT / ".tatkal-running"
STOP = ROOT / ".tatkal-stop"


def stop_local():
    if not RUN.is_file():
        print("No launcher instance is running in this folder.")
        return
    token = RUN.read_bytes()
    STOP.write_bytes(token)
    for _ in range(250):
        if not RUN.exists() or RUN.read_bytes() != token:
            print("Tatkal stopped.")
            return
        time.sleep(0.1)
    sys.exit(
        "No shutdown acknowledgement. Check the original console and use Ctrl+C if needed."
    )


def watch_stop(server, token):
    while not server.should_exit:
        try:
            if STOP.read_bytes() == token:
                server.should_exit = True
                return
        except FileNotFoundError:
            pass
        time.sleep(0.2)


def serve(uvicorn, launch):
    # Keep the socket reserved between the port check and Uvicorn startup.
    with socket.socket() as listener:
        try:
            listener.bind(("127.0.0.1", 3000))
        except OSError:
            sys.exit("Cannot bind port 3000. Close the other server and try again.")
        server = uvicorn.Server(
            uvicorn.Config(
                "app.main:app",
                host="127.0.0.1",
                port=3000,
                access_log=False,
                proxy_headers=False,
            )
        )
        token = secrets.token_bytes(32)
        RUN.write_bytes(token)
        try:
            threading.Thread(
                target=watch_stop, args=(server, token), daemon=True
            ).start()
            print(f"Open {URL} on this computer. Press Ctrl+C to stop.", flush=True)
            if launch:
                threading.Thread(target=open_dashboard, daemon=True).start()
            server.run(sockets=[listener])
            if not server.started:
                sys.exit("Server failed to start. Check the local database and port.")
        finally:
            STOP.unlink(missing_ok=True)
            RUN.unlink(missing_ok=True)


def main():
    os.chdir(ROOT)
    if "--stop" in sys.argv:
        return stop_local()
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
        from app.agent import models

        available = models()
        print("Local dependencies and Chromium found.")
        if available:
            print("Local Ollama models:", ", ".join(available))
        else:
            print(
                "Local rules are ready. Optional AI: install Ollama from https://ollama.com/download and run ollama pull llama3.2:3b."
            )
        return

    serve(uvicorn, "--no-browser" not in sys.argv)


if __name__ == "__main__":
    try:
        main()
    except (subprocess.CalledProcessError, OSError):
        sys.exit(
            "Local setup failed. Check network access, disk space and folder permissions."
        )
