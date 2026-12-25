"""Start a dedicated local model server for one inference pass."""
import os
import socket
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
FILES = ROOT / ".video-local"
MODEL = "Qwen3-VL-2B-Instruct"
LLAMA = "http://127.0.0.1:18089"


@contextmanager
def service(cmd, cwd, env, health, logfile):
    addr = httpx.URL(health)
    for attempt in range(20):
        with socket.socket() as sock:
            sock.settimeout(0.25)
            if sock.connect_ex((addr.host, addr.port)) != 0:
                break
        time.sleep(0.2)
    else:
        raise RuntimeError(f"Port in use: {addr.port}")
    with logfile.open("xb") as log:
        process = subprocess.Popen(
            cmd,
            cwd=cwd,
            env=env,
            stdout=log,
            stderr=log,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            with httpx.Client(trust_env=False, timeout=2) as client:
                deadline = time.monotonic() + 90
                while process.poll() is None and time.monotonic() < deadline:
                    try:
                        if client.get(health).is_success and process.poll() is None:
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(0.5)
                else:
                    raise RuntimeError(f"Startup failed, inspect {logfile}")
            yield process
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=15)


def start_model(root, context=24576, *, cpu=False, with_vision=True):
    vision = ["--mmproj", "mmproj-Qwen3VL-2B-Instruct-Q8_0.gguf"] if with_vision else ["--no-mmproj"]
    if cpu:
        vision.extend(["--no-op-offload", "--no-mmproj-offload", "-t", "8"])
    cmd = [
        str(FILES / "llama/llama-server.exe"),
        "-m",
        "Qwen3VL-2B-Instruct-Q4_K_M.gguf",
        *vision,
        "--alias",
        MODEL,
        "--host",
        "127.0.0.1",
        "--port",
        "18089",
        "--no-webui",
        "--jinja",
        "--device",
        "none" if cpu else "Vulkan0",
        "-ngl",
        "0" if cpu else "99",
        "-c",
        str(context),
        "-np",
        "1",
        "--temp",
        "0.1",
        "--seed",
        "42",
        "-n",
        "1024",
    ]
    return service(
        cmd, FILES, os.environ.copy(), LLAMA + "/health", root / "inference.log"
    )
