"""Write frontend/engine/thresholds.json from configs/thresholds.yaml, so the browser engine and the Python engine share one source of truth."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from configs.settings import load_thresholds  # noqa: E402


def render() -> str:
    return json.dumps(load_thresholds(ROOT / "configs" / "thresholds.yaml").public_dict(), indent=1) + "\n"


if __name__ == "__main__":
    (ROOT / "frontend" / "engine" / "thresholds.json").write_text(render())
    print("wrote frontend/engine/thresholds.json")
