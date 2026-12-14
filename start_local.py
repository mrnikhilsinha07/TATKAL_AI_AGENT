"""Start the planner on this computer only."""
import os
from pathlib import Path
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

    requirements = Path("requirements.txt").read_bytes()
    marker = env / "installed-requirements.txt"
    if not marker.exists() or marker.read_bytes() != requirements:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"])
        marker.write_bytes(requirements)

    import uvicorn

    print(f"Open {URL} on this computer. Press Ctrl+C to stop.", flush=True)
    if "--no-browser" not in sys.argv:
        threading.Thread(target=open_dashboard, daemon=True).start()
    uvicorn.run("app.main:app", host="127.0.0.1", port=3000)


if __name__ == "__main__":
    main()
