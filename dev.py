"""One command for local mode: FastAPI on 127.0.0.1:8000 and Next.js on :3000, wired together. Run: python dev.py"""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from configs.settings import get_settings  # noqa: E402


def main() -> int:
    s = get_settings()
    if not shutil.which("npm"):
        print("npm was not found. Install Node.js 20+ or run the API alone: uvicorn api.main:app --reload")
        return 1
    api_url = f"http://{s.api_host}:{s.api_port}"
    env = {**os.environ, "NEXT_PUBLIC_API_URL": os.environ.get("NEXT_PUBLIC_API_URL", api_url)}
    if not (ROOT / "frontend" / "node_modules").exists():
        subprocess.run(["npm", "install"], cwd=ROOT / "frontend", check=True)
    procs = [
        subprocess.Popen([sys.executable, "-m", "uvicorn", "api.main:app", "--reload", "--host", s.api_host, "--port", str(s.api_port)], cwd=ROOT, env=env),
        subprocess.Popen(["npm", "run", "dev"], cwd=ROOT / "frontend", env=env),
    ]
    print(f"\nAPI      {api_url}/api/docs\nFrontend http://127.0.0.1:3000\n(CORS must allow the frontend origin: see CORS_ORIGINS in .env)\n")
    try:
        signal.pause() if hasattr(signal, "pause") else [p.wait() for p in procs]
    except KeyboardInterrupt:
        pass
    finally:
        for p in procs:
            p.terminate()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
