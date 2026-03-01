"""
Vercel serverless entry point.

Adds the backend directory to the Python path and exports the FastAPI app
so Vercel's Python runtime can serve it as an ASGI application.
"""

import os
import sys

# Tell the app it's running in serverless mode
os.environ.setdefault("VERCEL", "1")

# Add backend/ to the Python path so all imports resolve
backend_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend")
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

# Import the FastAPI app — Vercel detects the ASGI `app` object automatically
from main import app  # noqa: E402
