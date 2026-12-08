#!/usr/bin/env python3
"""
DermAI Scanner - environment checker (Windows / macOS / Linux)

Only LOOKS at the setup, never installs or changes anything.

    python checker.py           quick check
    python checker.py --deep    also loads the model and runs a test prediction
"""

import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import urllib.request
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

IS_WIN = os.name == "nt"
if IS_WIN:
    os.system("")
USE_COLOR = sys.stdout.isatty()

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
VENV_PY = (
    ROOT / "venv" / "Scripts" / "python.exe" if IS_WIN else ROOT / "venv" / "bin" / "python"
)
MODEL_FILE = BACKEND / "models" / "smartphone_skin_model.pth"
MIN_PY = (3, 10)

counts = {"pass": 0, "warn": 0, "fail": 0}


def c(code, text):
    return f"\033[{code}m{text}\033[0m" if USE_COLOR else text


def section(title):
    print()
    print(c("1;36", f"── {title}"))


def good(msg):
    counts["pass"] += 1
    print(c("32", f"  ✔ {msg}"))


def warn(msg, hint=None):
    counts["warn"] += 1
    print(c("33", f"  ! {msg}"))
    if hint:
        print(c("90", f"    → {hint}"))


def bad(msg, hint=None):
    counts["fail"] += 1
    print(c("1;31", f"  ✘ {msg}"))
    if hint:
        print(c("90", f"    → {hint}"))


def port_in_use(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


def check_layout():
    section("Project layout")
    needed = [
        BACKEND / "api.py",
        BACKEND / "predict.py",
        BACKEND / "model.py",
        BACKEND / "req.txt",
        FRONTEND / "package.json",
        ROOT / "setup_and_run.py",
    ]
    for p in needed:
        if p.exists():
            good(str(p.relative_to(ROOT)))
        else:
            bad(f"missing {p.relative_to(ROOT)}")


def check_tools():
    section("System tools")
    v = sys.version_info
    if (v.major, v.minor) >= MIN_PY:
        good(f"Python {v.major}.{v.minor}.{v.micro} (running the checker)")
    else:
        bad(f"Python {v.major}.{v.minor} is too old, need {MIN_PY[0]}.{MIN_PY[1]}+")

    node, npm = shutil.which("node"), shutil.which("npm")
    if node:
        out = subprocess.check_output([node, "--version"], text=True).strip()
        good(f"Node {out}")
    else:
        bad("Node.js not found", "Windows: winget install OpenJS.NodeJS.LTS | Mac: brew install node")
    if npm:
        out = subprocess.check_output([npm, "--version"], text=True).strip()
        good(f"npm {out}")
    else:
        bad("npm not found")


SNIPPET = r"""
import importlib, json
out = {}
for name in ["torch", "torchvision", "PIL", "pandas", "fastapi", "uvicorn",
             "multipart", "cv2", "sklearn"]:
    try:
        m = importlib.import_module(name)
        out[name] = getattr(m, "__version__", "ok")
    except Exception:
        out[name] = None
try:
    import torch
    out["_cuda"] = bool(torch.cuda.is_available())
    mps = getattr(torch.backends, "mps", None)
    out["_mps"] = bool(mps and mps.is_available())
except Exception:
    pass
print(json.dumps(out))
"""


def check_backend_env():
    section("Backend (Python environment)")
    if not VENV_PY.exists():
        bad("venv not found", "Run start_mac.command / start_windows.bat once to set it up")
        return False

    good(f"venv found ({VENV_PY.relative_to(ROOT)})")
    try:
        res = subprocess.run(
            [str(VENV_PY), "-c", SNIPPET], capture_output=True, text=True, timeout=120
        )
        data = json.loads(res.stdout.strip().splitlines()[-1])
    except Exception as e:
        bad(f"could not inspect venv packages ({e})")
        return False

    required = ["torch", "torchvision", "PIL", "pandas", "fastapi", "uvicorn", "multipart"]
    labels = {"PIL": "Pillow", "multipart": "python-multipart"}
    all_ok = True
    for name in required:
        ver = data.get(name)
        if ver:
            good(f"{labels.get(name, name)} {ver if ver != 'ok' else ''}".rstrip())
        else:
            all_ok = False
            bad(f"{labels.get(name, name)} NOT installed", "Re-run the setup script")
    for name, label in [("cv2", "opencv-python"), ("sklearn", "scikit-learn")]:
        if data.get(name):
            good(f"{label} {data[name]} (optional)")
        else:
            warn(f"{label} not installed (optional, only needed by training code)")

    if "_cuda" in data:
        if data["_cuda"]:
            good("PyTorch device: CUDA GPU available")
        elif data.get("_mps"):
            good("PyTorch device: Apple GPU (MPS) available, but the app uses CPU")
        else:
            warn("PyTorch device: CPU only", "Fine for single images, just slower")
    return all_ok


def check_model():
    section("Model")
    if MODEL_FILE.is_file():
        good(f"{MODEL_FILE.relative_to(ROOT)} ({MODEL_FILE.stat().st_size / 1048576:.1f} MB)")
    else:
        bad(
            f"{MODEL_FILE.relative_to(ROOT)} missing",
            "Get smartphone_skin_model.pth from the project owner",
        )
    hub = Path(os.environ.get("TORCH_HOME", Path.home() / ".cache" / "torch")) / "hub" / "checkpoints"
    if list(hub.glob("efficientnet_b0*")):
        good("EfficientNet-B0 ImageNet weights already cached")
    else:
        warn(
            "EfficientNet-B0 ImageNet weights not cached yet",
            "First launch will download ~20 MB, so internet is needed once",
        )


def check_frontend():
    section("Frontend")
    if (FRONTEND / "node_modules").is_dir():
        good("node_modules installed")
    else:
        bad("node_modules missing", "Re-run the setup script (runs npm install)")
    if (FRONTEND / "node_modules" / ".bin" / ("vite.cmd" if IS_WIN else "vite")).exists():
        good("vite installed")
    elif (FRONTEND / "node_modules").is_dir():
        bad("vite not found in node_modules", "Re-run the setup script")


def check_ports():
    section("Ports")
    for port, name in [(8000, "backend"), (5173, "frontend")]:
        if port_in_use(port):
            msg = f"port {port} ({name}) is in use"
            if port == 8000:
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2) as r:
                        msg += f", API responded: {r.read().decode()[:80]}"
                except Exception:
                    pass
            warn(msg, "OK if the app is already running, otherwise close whatever is using it")
        else:
            good(f"port {port} ({name}) is free")


DEEP = r"""
import os, tempfile
from PIL import Image
import predict
p = os.path.join(tempfile.gettempdir(), "dermai_check.png")
Image.new("RGB", (300, 300), (180, 120, 100)).save(p)
r = predict.predict_image(p)
os.remove(p)
print("RESULT", r["diagnosis"], round(r["confidence"], 4))
"""


def check_deep():
    section("Deep check (load model + test prediction)")
    if not VENV_PY.exists() or not MODEL_FILE.is_file():
        bad("skipped, venv or model file missing")
        return
    print(c("90", "    running, this can take a minute..."))
    try:
        res = subprocess.run(
            [str(VENV_PY), "-c", DEEP],
            cwd=BACKEND,
            capture_output=True,
            text=True,
            timeout=600,
        )
    except subprocess.TimeoutExpired:
        bad("timed out after 10 minutes")
        return
    line = next((l for l in res.stdout.splitlines() if l.startswith("RESULT")), None)
    if res.returncode == 0 and line:
        good(f"model loaded and predicted on a dummy image ({line[7:]})")
    else:
        tail = "\n".join(res.stderr.strip().splitlines()[-8:])
        bad("model load / prediction failed")
        print(c("90", "    " + tail.replace("\n", "\n    ")))


def main():
    deep = "--deep" in sys.argv
    print(c("1;35", "=" * 56))
    print(c("1;35", "  DermAI Scanner - Environment Checker"))
    print(c("1;35", "=" * 56))
    print(c("90", f"    Platform: {platform.system()} {platform.machine()}"))
    print(c("90", f"    Project : {ROOT}"))

    check_layout()
    check_tools()
    check_backend_env()
    check_model()
    check_frontend()
    check_ports()
    if deep:
        check_deep()

    print()
    print(c("1;35", "=" * 56))
    summary = f"  {counts['pass']} passed, {counts['warn']} warnings, {counts['fail']} failed"
    if counts["fail"]:
        print(c("1;31", summary + "  → NOT ready"))
    elif counts["warn"]:
        print(c("1;33", summary + "  → ready (see warnings)"))
    else:
        print(c("1;32", summary + "  → all good"))
    if not deep:
        print(c("90", "  Tip: run with --deep to also test the model end to end."))
    print(c("1;35", "=" * 56))
    sys.exit(1 if counts["fail"] else 0)


if __name__ == "__main__":
    main()
