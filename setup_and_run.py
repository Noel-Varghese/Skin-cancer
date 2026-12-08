#!/usr/bin/env python3
"""
DermAI Scanner - one-click setup + launcher (Windows / macOS / Linux)

Put this file in the project root (next to backend/ and frontend/).
It will:
  1. Check Python and Node.js
  2. Create a virtual environment
  3. Install backend dependencies (backend/req.txt)
  4. Install frontend dependencies (npm install)
  5. Check the model file
  6. Start the backend (FastAPI) and frontend (Vite) and open the browser
"""

import os
import platform
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

# Make unicode symbols work on Windows consoles
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

IS_WIN = os.name == "nt"
IS_MAC = platform.system() == "Darwin"

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
VENV = ROOT / "venv"
VENV_PY = VENV / "Scripts" / "python.exe" if IS_WIN else VENV / "bin" / "python"
REQ_FILE = BACKEND / "req.txt"
MODEL_FILE = BACKEND / "models" / "smartphone_skin_model.pth"

BACKEND_URL = "http://127.0.0.1:8000"
FRONTEND_URL = "http://localhost:5173"
TOTAL_STEPS = 6

MIN_PY = (3, 10)
if IS_WIN:
    PY_CANDIDATES = [
        ["py", "-3.12"], ["py", "-3.11"], ["py", "-3.13"],
        ["py", "-3.10"], ["py", "-3"], ["python"],
    ]
    PY_HINT = "winget install Python.Python.3.12   (or download from python.org)"
    NODE_HINT = "winget install OpenJS.NodeJS.LTS   (or download from nodejs.org)"
else:
    PY_CANDIDATES = [
        ["python3.12"], ["python3.11"], ["python3.13"], ["python3.10"], ["python3"],
    ]
    PY_HINT = (
        "brew install python@3.12   (or from python.org)"
        if IS_MAC
        else "sudo apt install python3 python3-venv python3-pip"
    )
    NODE_HINT = (
        "brew install node   (or from nodejs.org)"
        if IS_MAC
        else "sudo apt install nodejs npm   (or from nodejs.org)"
    )

# Enable ANSI colours (also on Windows 10+)
if IS_WIN:
    os.system("")
USE_COLOR = sys.stdout.isatty()


def c(code, text):
    return f"\033[{code}m{text}\033[0m" if USE_COLOR else text


def step(n, text):
    print()
    print(c("1;36", f"[{n}/{TOTAL_STEPS}] {text}"))


def ok(text):
    print(c("32", f"  ✔ {text}"))


def info(text):
    print(c("90", f"    {text}"))


def warn(text):
    print(c("33", f"  ! {text}"))


def fail(text, hint=None):
    print(c("1;31", f"  ✘ {text}"))
    if hint:
        print(c("33", f"    → {hint}"))
    sys.exit(1)


def run(cmd, cwd=None, what="command"):
    """Run a command, streaming its output. Exit with a message on failure."""
    result = subprocess.run([str(x) for x in cmd], cwd=cwd)
    if result.returncode != 0:
        fail(f"{what} failed (exit code {result.returncode}).")


def py_version(cmd):
    try:
        out = subprocess.check_output(
            cmd + ["-c", "import sys; print(sys.version_info[0], sys.version_info[1])"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).split()
        return int(out[0]), int(out[1])
    except Exception:
        return None


def find_python():
    for cmd in PY_CANDIDATES:
        exe = shutil.which(cmd[0])
        if not exe:
            continue
        full = [exe] + cmd[1:]
        v = py_version(full)
        if v and v >= MIN_PY:
            return full, v
    return None, None


def read_text_any_encoding(path):
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-16"):
        try:
            return raw.decode(enc)
        except UnicodeError:
            continue
    return raw.decode("latin-1")


def prepare_requirements():
    """On macOS there is no NVIDIA CUDA, so drop the CUDA wheel index line."""
    text = read_text_any_encoding(REQ_FILE)
    lines = text.replace("\r\n", "\n").split("\n")
    if IS_MAC:
        lines = [l for l in lines if not l.strip().startswith("--extra-index-url")]
    cleaned = ROOT / ".req_tmp.txt"
    cleaned.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return cleaned


def popen(cmd, cwd):
    kwargs = {}
    if IS_WIN:
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    return subprocess.Popen([str(x) for x in cmd], cwd=cwd, **kwargs)


def wait_for_backend(proc, timeout=300):
    start = time.time()
    dots = 0
    while time.time() - start < timeout:
        if proc.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(BACKEND_URL + "/", timeout=2) as r:
                if r.status == 200:
                    print()
                    return True
        except Exception:
            pass
        dots = (dots + 1) % 4
        print(f"\r    waiting for backend (loading model){'.' * dots}   ", end="", flush=True)
        time.sleep(1)
    print()
    return False


def stop(proc, name):
    if not proc or proc.poll() is not None:
        return
    if IS_WIN:
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    else:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except Exception:
            proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        if not IS_WIN:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except Exception:
                proc.kill()
    info(f"stopped {name}")


def main():
    print(c("1;35", "=" * 56))
    print(c("1;35", "  DermAI Scanner - Setup & Launch"))
    print(c("1;35", "=" * 56))
    info(f"Platform: {platform.system()} {platform.machine()}")
    info(f"Project : {ROOT}")

    # ---------------------------------------------------------
    step(1, "Checking required tools")
    if not BACKEND.is_dir() or not FRONTEND.is_dir():
        fail(
            "backend/ or frontend/ folder not found.",
            "Place this script in the project root, next to backend/ and frontend/.",
        )
    if not REQ_FILE.is_file():
        fail("backend/req.txt not found.")

    py_cmd, py_ver = find_python()
    if not py_cmd:
        fail(f"Python {MIN_PY[0]}.{MIN_PY[1]}+ not found.", f"Install it with:  {PY_HINT}")
    ok(f"Python {py_ver[0]}.{py_ver[1]}  ({' '.join(py_cmd)})")

    node = shutil.which("node")
    npm = shutil.which("npm")
    if not node or not npm:
        fail("Node.js / npm not found.", f"Install it with:  {NODE_HINT}")
    node_v = subprocess.check_output([node, "--version"], text=True).strip()
    ok(f"Node {node_v}")

    # ---------------------------------------------------------
    step(2, "Setting up Python virtual environment")
    if VENV_PY.exists():
        ok("venv already exists, reusing it")
    else:
        run(py_cmd + ["-m", "venv", VENV], what="creating venv")
        ok("venv created")
    run([VENV_PY, "-m", "pip", "install", "--upgrade", "pip", "-q"], what="upgrading pip")
    ok("pip up to date")

    # ---------------------------------------------------------
    step(3, "Installing backend dependencies (PyTorch is large, be patient)")
    req = prepare_requirements()
    try:
        run([VENV_PY, "-m", "pip", "install", "-r", req], what="installing backend dependencies")
    finally:
        req.unlink(missing_ok=True)
    ok("backend dependencies installed")

    # ---------------------------------------------------------
    step(4, "Installing frontend dependencies")
    run([npm, "install"], cwd=FRONTEND, what="npm install")
    ok("frontend dependencies installed")

    # ---------------------------------------------------------
    step(5, "Checking model file")
    if MODEL_FILE.is_file():
        size_mb = MODEL_FILE.stat().st_size / (1024 * 1024)
        ok(f"found {MODEL_FILE.relative_to(ROOT)} ({size_mb:.1f} MB)")
    else:
        fail(
            f"Model file missing: {MODEL_FILE.relative_to(ROOT)}",
            "Ask the project owner for smartphone_skin_model.pth and put it in backend/models/",
        )
    if IS_MAC:
        info("Note: Macs have no NVIDIA GPU, so inference runs on CPU (fine for single images).")
    info("First launch downloads EfficientNet-B0 ImageNet weights (~20 MB), so it needs internet.")

    # ---------------------------------------------------------
    step(6, "Starting backend and frontend")
    backend = frontend = None
    try:
        backend = popen(
            [VENV_PY, "-m", "uvicorn", "api:app", "--host", "127.0.0.1", "--port", "8000"],
            BACKEND,
        )
        if not wait_for_backend(backend):
            fail(
                "Backend did not start.",
                "Scroll up for the error. Is port 8000 already in use?",
            )
        ok(f"backend running at {BACKEND_URL}")

        frontend = popen(
            [npm, "run", "dev", "--", "--host", "localhost", "--port", "5173"],
            FRONTEND,
        )
        time.sleep(4)
        if frontend.poll() is not None:
            fail("Frontend did not start.", "Scroll up for the error.")
        ok(f"frontend running at {FRONTEND_URL}")

        webbrowser.open(FRONTEND_URL)

        print()
        print(c("1;32", "  Everything is running! Opened in your browser."))
        print(c("1;32", f"  App:     {FRONTEND_URL}"))
        print(c("1;32", f"  API:     {BACKEND_URL}"))
        print(c("33", "  Press Ctrl+C to stop both servers."))
        print()

        while True:
            if backend.poll() is not None:
                warn("Backend stopped unexpectedly.")
                break
            if frontend.poll() is not None:
                warn("Frontend stopped unexpectedly.")
                break
            time.sleep(1)
    except KeyboardInterrupt:
        print()
        print(c("33", "Shutting down..."))
    finally:
        stop(frontend, "frontend")
        stop(backend, "backend")


if __name__ == "__main__":
    main()
