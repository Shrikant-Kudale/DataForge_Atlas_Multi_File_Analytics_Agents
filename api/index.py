"""Vercel entry point: the same FastAPI app, served as a Python serverless function behind /api/*.

Helper modules in api/ start with an underscore so the platform does not publish them as separate functions."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for p in (str(ROOT), str(ROOT / "src")):
    if p not in sys.path:
        sys.path.insert(0, p)

from api.main import app  # noqa: E402,F401
