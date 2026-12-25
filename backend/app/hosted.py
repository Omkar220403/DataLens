"""Render entry point. Local development uses app.main instead."""
import os
from pathlib import Path

from app.demo import create_demo
from app.services.workspace import DEMO

if not DEMO:
    raise RuntimeError("Set DATALENS_DEMO=1 when running the hosted entry point.")

directory = Path(os.environ.get("DATALENS_WEB_DIR", Path(__file__).resolve().parents[1] / "static"))
app = create_demo(directory, os.environ.get("DATALENS_PASSWORD", ""))
