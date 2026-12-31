"""Start Takrarsathi on this computer: the server, the officer dashboard and the citizen app. No key and no database is needed.

    uv run start.py            the three parts, for the browser of this computer
    uv run start.py --phone    the app also opens on an Android phone in the same Wi-Fi, with Expo Go
    uv run start.py --check    start everything, see that all three answer, and stop

Works on Windows and Mac. Needs Git, uv (https://docs.astral.sh/uv/) and Node 22 or newer (https://nodejs.org).
Nothing here reaches the live system: the cases stay in memory, and no message or call goes out. When a file .env has
AI keys (GEMINI_API_KEY, SARVAM_API_KEY, GOOGLE_MAPS_API_KEY), they are used. Everything else in it is ignored.
"""

from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
from typing import NoReturn
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = os.name == "nt"
PASSWORD = "takrarsathi-on-this-computer"
CODE = "123456"
SERVER, DASHBOARD, APP = 8000, 5173, 8081
running: list[subprocess.Popen] = []


def stop_with(message: str) -> NoReturn:
    print(f"\n{message}", flush=True)
    sys.exit(1)


def tool(name: str, where: str) -> str:
    return shutil.which(name) or stop_with(f"{name} is missing. Install it from {where} and open a new terminal.")


def my_address() -> str:
    """The address of this computer in the Wi-Fi. No data is sent for it."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.168.255.255", 9))
            return probe.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def install(uv: str, npm: str) -> None:
    """Only what is missing, or older than its list."""
    work = [([uv, "sync", "--frozen"], ROOT / "Backend")]
    for folder in (ROOT / "Frontend" / "admin-web", ROOT / "Frontend" / "citizen-app"):
        done = folder / "node_modules" / ".package-lock.json"
        if not done.exists() or done.stat().st_mtime < (folder / "package-lock.json").stat().st_mtime:
            work.append(([npm, "ci", "--no-audit", "--no-fund"], folder))
    names = ", ".join(folder.name for _, folder in work)
    print(f"Installing what is missing ({names}). The first start takes a few minutes.", flush=True)
    for (command, folder), process in [(job, subprocess.Popen(job[0], cwd=job[1])) for job in work]:
        if process.wait():
            stop_with(f"This did not work in the folder {folder.name}: {' '.join(command[1:])}")


def start(command: list[str], folder: str, settings: dict[str, str], keyboard: bool = False) -> None:
    # Without the keyboard, Ctrl+C reaches this script, and it stops every part.
    group = {} if WINDOWS or keyboard else {"start_new_session": True}
    stdin = None if keyboard else subprocess.DEVNULL
    environment = {**os.environ, **settings}
    running.append(subprocess.Popen(command, cwd=ROOT / folder, env=environment, stdin=stdin, **group))


def stop_all() -> None:
    for process in running:
        if process.poll() is not None:
            continue
        if WINDOWS:  # npm starts more programs. This ends them too, and only them.
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
        elif os.getpgid(process.pid) == process.pid:
            os.killpg(process.pid, signal.SIGTERM)
        else:
            process.terminate()


def page(address: str, seconds: int = 300) -> str:
    """The page behind an address, as soon as the part has started. Empty when it does not start."""
    until = time.time() + seconds
    while time.time() < until:
        try:
            with urllib.request.urlopen(address, timeout=seconds) as answer:
                return answer.read().decode("utf-8", "replace")
        except OSError:
            if any(process.poll() is not None for process in running):
                return ""
            time.sleep(0.5)
    return ""


def main() -> int:
    phone, check = "--phone" in sys.argv, "--check" in sys.argv
    uv = tool("uv", "https://docs.astral.sh/uv/getting-started/installation/")
    node, npm, npx = (tool(name, "https://nodejs.org") for name in ("node", "npm", "npx"))
    version = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip()
    if int(version.lstrip("v").split(".")[0]) < 22:
        stop_with(f"Node {version} is too old. Install version 22 or newer from https://nodejs.org.")
    for port in (SERVER, DASHBOARD, APP):
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                stop_with(f"Another program already uses port {port}. Close it first, perhaps an older start of Takrarsathi.")
    install(uv, npm)

    host = my_address() if phone else "localhost"
    api = f"http://{host}:{SERVER}"
    # These settings win over a file .env, so a test on this computer never touches the live database or a real phone.
    start(
        [uv, "run", "--frozen", "uvicorn", "app.main:app", "--port", str(SERVER),
         "--host", "0.0.0.0" if phone else "127.0.0.1", "--reload"],
        "Backend",
        {
            "APP_ENV": "development", "DATABASE_URL": "", "SUPABASE_URL": "", "SUPABASE_SERVICE_ROLE_KEY": "",
            "NOTIFICATION_MODE": "mock", "LANGFUSE_PUBLIC_KEY": "",
            # The mock department is a part of this server: it receives the signed work orders over HTTP.
            "WORK_ORDER_WEBHOOK_URL": f"http://127.0.0.1:{SERVER}/api/extensions/messages/mock-department",
            "WORK_ORDER_WEBHOOK_SECRET": "only-for-this-computer",
            "SUPERVISOR_PHONES": "+919800000001", "SUPERVISOR_EMAILS": "supervisor@example.org", "SIMULATE_UPDATES": "true",
            "LANGFUSE_SECRET_KEY": "", "PUBLIC_BASE_URL": "", "PYTHONUTF8": "1",
            "JWT_SECRET": "only-for-this-computer-never-for-a-live-server", "CITIZEN_IDENTITY_PEPPER": "",
            "DEMO_OFFICER_PASSCODE": PASSWORD, "CITIZEN_OTP_PROVIDER": "mock", "DEV_CITIZEN_MOCK_OTP": CODE,
            "ALLOWED_ORIGINS": f"http://localhost:{DASHBOARD},http://localhost:{APP},http://{host}:{APP}",
        },
    )
    start([npm, "run", "dev", "--", "--strictPort"], "Frontend/admin-web", {"VITE_API_BASE_URL": f"http://localhost:{SERVER}"})
    app_settings = {"EXPO_PUBLIC_API_URL": api, "EXPO_NO_TELEMETRY": "1"}
    if phone:
        app_settings["REACT_NATIVE_PACKAGER_HOSTNAME"] = host  # The address in the code that Expo Go scans.
    # With the keyboard, Expo shows the code to scan. Ctrl+C then ends Expo, and this script stops the rest.
    start([npx, "expo", "start", "--port", str(APP)], "Frontend/citizen-app", app_settings, keyboard=phone and not check)

    print("\nStarting. The first time, this takes a minute or two ...", flush=True)
    if '"status"' not in page(f"http://localhost:{SERVER}/api/health"):
        stop_with("The server did not start. The reason stands above.")
    if "<html" not in page(f"http://localhost:{DASHBOARD}"):
        stop_with("The officer dashboard did not start. The reason stands above.")
    script = re.search(r'src="(/[^"]+\.bundle[^"]*)"', page(f"http://localhost:{APP}"))
    code = page(f"http://localhost:{APP}{script[1].replace('&amp;', '&')}") if script else ""
    if api not in code:
        # Without this address the app would send its complaints to the live server.
        stop_with("The citizen app did not start with the address of this computer. The reason stands above.")
    on_phone = f"\nAndroid phone      Scan the code above with Expo Go, or enter exp://{host}:{APP}" if phone else ""
    print(f"""
==============================================================================
Takrarsathi runs on this computer. Cases disappear when you stop it.

Officer dashboard  http://localhost:{DASHBOARD}   name: collector   password: {PASSWORD}
                   Or press a role below the form: no password is needed on this computer.
Citizen app        http://localhost:{APP}   any made-up phone number, code: {CODE}
Server             http://localhost:{SERVER}/docs{on_phone}

Stop it with Ctrl+C.
==============================================================================
""", flush=True)
    while not check and all(process.poll() is None for process in running):
        time.sleep(1)
    return 0


if __name__ == "__main__":
    result = 0
    try:
        result = main()
    except KeyboardInterrupt:
        pass
    finally:
        stop_all()
    sys.exit(result)
