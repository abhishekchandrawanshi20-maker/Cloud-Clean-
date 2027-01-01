"""
Pod bridge for Cloud Clean.

The pod's supervisor contract (read-only) runs this directory with:
    uvicorn server:app --host 0.0.0.0 --port 8001
Cloud Clean is a Flask app (see /app/cloud_clean), so we hand the Flask WSGI
app to uvicorn through its WSGI middleware — same app, same port, zero changes
to the pod configuration. The Vite dev server (port 3000, the preview URL)
proxies every Cloud Clean page to this port (see /app/frontend/vite.config.ts).
"""
import sys
from pathlib import Path

CLOUD_CLEAN_DIR = Path(__file__).resolve().parent.parent / "cloud_clean"
sys.path.insert(0, str(CLOUD_CLEAN_DIR))

from uvicorn.middleware.wsgi import WSGIMiddleware  # noqa: E402
from app import app as cloud_clean_app              # noqa: E402

# uvicorn (ASGI) serves the Flask (WSGI) app.
app = WSGIMiddleware(cloud_clean_app)
