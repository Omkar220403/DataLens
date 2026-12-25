"""Single-process demo entry point for a static Next.js build and FastAPI."""
import os
from base64 import b64encode
from pathlib import Path
from secrets import compare_digest

from fastapi.staticfiles import StaticFiles
from starlette.datastructures import Headers
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.main import app


class DemoLogin:
    def __init__(self, app: ASGIApp, password: str):
        self.app = app
        self.expected = b"Basic " + b64encode(("datalens:" + password).encode())

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] == "http" and scope["path"] != "/api/v1/health":
            auth = Headers(scope=scope).get("authorization", "").encode("latin1")
            if not compare_digest(auth, self.expected):
                response = PlainTextResponse("Sign in to DataLens.", 401, headers={
                    "WWW-Authenticate": 'Basic realm="DataLens", charset="UTF-8"',
                    "Cache-Control": "no-store",
                })
                return await response(scope, receive, send)
        await self.app(scope, receive, send)


password = os.environ.get("DATALENS_PASSWORD")
if not password:
    raise RuntimeError("Set DATALENS_PASSWORD before starting the hosted service.")
app.add_middleware(DemoLogin, password=password)
web_dir = os.environ.get("DATALENS_WEB_DIR", Path(__file__).resolve().parents[1] / "static")
app.mount("/", StaticFiles(directory=web_dir, html=True))
