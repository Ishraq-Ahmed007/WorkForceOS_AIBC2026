"""Start AgentAxis for a demo with one command, from the project folder (Windows, macOS or Linux):

    backend\\.venv\\Scripts\\python start_demo.py                     start with the demo data you have
    backend\\.venv\\Scripts\\python start_demo.py --reset a-password   first put the sample teams back to new

It starts the server and the web app together, waits until both answer and opens the browser.
Ctrl+C stops both. It uses its own database, backend/demo.db, and never touches agentaxis.db.
The AI settings always come from backend/.env, whatever was typed in this window before.
"""
import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND, FRONTEND = ROOT / "backend", ROOT / "frontend"
WINDOWS = os.name == "nt"
PYTHON = BACKEND / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")
API, WEB = "http://127.0.0.1:8000", "http://localhost:3000"


def stop(message: str) -> None:
    sys.exit(f"\nNot started: {message}")


def port_in_use(port: int) -> bool:
    for family, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        try:
            with socket.socket(family, socket.SOCK_STREAM) as s:
                s.settimeout(1)
                if s.connect_ex((host, port)) == 0:
                    return True
        except OSError:
            pass
    return False


def answer(url: str) -> bytes | None:
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=5) as res:
            return res.read()
    except OSError:
        return None


def wait_for(url: str, process: subprocess.Popen, seconds: int, name: str) -> bytes:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if process.poll() is not None:
            stop(f"{name} stopped by itself. The reason is in the lines above.")
        found = answer(url)
        if found is not None:
            return found
        time.sleep(0.5)
    stop(f"{name} didn't answer within {seconds} seconds.")
    raise AssertionError  # stop() always exits


def end(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    if WINDOWS:  # npm starts more processes: end the whole tree
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
    else:
        os.killpg(process.pid, 15)
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()


def main() -> None:
    parser = argparse.ArgumentParser(description="Start AgentAxis for a demo.")
    parser.add_argument("--reset", metavar="PASSWORD",
                        help="delete everything in the three sample workspaces and create them again; log in with this password")
    parser.add_argument("--no-browser", action="store_true", help="don't open the browser")
    args = parser.parse_args()

    if args.reset is not None and len(args.reset) < 8:
        stop("the password needs at least 8 characters.")
    if not PYTHON.exists():
        stop("the server isn't installed yet. Run: cd backend, then: uv sync")
    npm = shutil.which("npm")
    if npm is None:
        stop("Node.js isn't installed (npm was not found).")
    for port, what in ((8000, "server"), (3000, "web app")):
        if port_in_use(port):
            stop(f"an older {what} is still running on port {port}. Close its window (or press Ctrl+C in it) and try again.")

    # A value typed earlier in this window would silently win over backend/.env
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("LLM_", "OLLAMA_", "GEMINI_"))}
    env.update(DATABASE_URL="sqlite:///./demo.db", FRONTEND_ORIGIN=WEB, API_URL=API)
    own_group = {} if WINDOWS else {"start_new_session": True}

    print("Preparing the demo database...")
    first_time = not (BACKEND / "demo.db").exists()
    if first_time and not args.reset:
        stop("there is no demo data yet. Run it once with: --reset a-password-you-choose")
    if subprocess.run([PYTHON, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, env=env).returncode:
        stop("the demo database couldn't be prepared. The reason is in the lines above.")
    if args.reset and subprocess.run([PYTHON, "-m", "app.seed", "--reset", "--yes", "--sample-password", args.reset],
                                     cwd=BACKEND, env=env).returncode:
        stop("the sample teams couldn't be created. The reason is in the lines above.")
    if not (FRONTEND / "node_modules").exists():
        print("Installing the web app (first time only)...")
        if subprocess.run([npm, "ci"], cwd=FRONTEND, env=env).returncode:
            stop("the web app couldn't be installed. The reason is in the lines above.")

    running: list[subprocess.Popen] = []
    try:
        running.append(subprocess.Popen([PYTHON, "-m", "uvicorn", "app.main:app", "--port", "8000", "--log-level", "warning"],
                                        cwd=BACKEND, env=env, **own_group))
        ai = json.loads(wait_for(f"{API}/api/health", running[0], 60, "The server"))["ai"]
        running.append(subprocess.Popen([npm, "run", "dev"], cwd=FRONTEND, env=env, **own_group))
        wait_for(f"{WEB}/login", running[1], 120, "The web app")
        print("\n" + "=" * 60)
        print(f"  Ready: {WEB}")
        print("  Log in: tania@padma-creative.example")
        print(f"  AI: {ai['model']}" if ai["mode"] == "llm" else f"  AI: built-in rules only, because {ai['reason']}")
        print("  Keep this window open. Press Ctrl+C to stop.")
        print("=" * 60 + "\n")
        if not args.no_browser:
            webbrowser.open(f"{WEB}/login")
        while all(p.poll() is None for p in running):
            time.sleep(1)
        print("\nOne part stopped by itself, so everything was stopped. Run the command again.")
    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        for process in reversed(running):
            end(process)


if __name__ == "__main__":
    main()
