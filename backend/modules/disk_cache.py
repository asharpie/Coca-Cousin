"""
Disk-based cache persistence for module scan results.

Saves JSON snapshots to backend/data/ so that scan results survive
server restarts and users never see a blank page.
"""

import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
_DATA_DIR.mkdir(exist_ok=True)

# In Vercel serverless, the bundled data/ dir is read-only.
# We read from it but write to /tmp.
_IS_SERVERLESS = bool(os.environ.get("VERCEL"))
_TMP_DATA_DIR = Path("/tmp/cc-data")
if _IS_SERVERLESS:
    _TMP_DATA_DIR.mkdir(exist_ok=True)


def _path(name: str) -> Path:
    if _IS_SERVERLESS:
        return _TMP_DATA_DIR / f"{name}.json"
    return _DATA_DIR / f"{name}.json"


def _bundled_path(name: str) -> Path:
    """Path to the read-only bundled data file (used as fallback in serverless)."""
    return _DATA_DIR / f"{name}.json"


def save(name: str, data: Any) -> None:
    """Persist *data* to backend/data/<name>.json."""
    try:
        tmp = _path(name).with_suffix(".tmp")
        with open(tmp, "w") as f:
            json.dump(data, f, default=str)   # default=str handles datetime etc.
        tmp.replace(_path(name))              # atomic rename
        logger.info("Disk cache saved: %s (%.1f KB)", name, tmp.stat().st_size / 1024 if tmp.exists() else _path(name).stat().st_size / 1024)
    except Exception as e:
        logger.warning("Failed to save disk cache %s: %s", name, e)


def load(name: str) -> Optional[Any]:
    """Load previously saved data from backend/data/<name>.json.
    Returns None if no file exists or it can't be parsed.
    In serverless, falls back to the bundled read-only data file."""
    p = _path(name)
    if not p.exists() and _IS_SERVERLESS:
        p = _bundled_path(name)
    if not p.exists():
        return None
    try:
        with open(p) as f:
            data = json.load(f)
        size_kb = p.stat().st_size / 1024
        logger.info("Disk cache loaded: %s (%.1f KB)", name, size_kb)
        return data
    except Exception as e:
        logger.warning("Failed to load disk cache %s: %s", name, e)
        return None
