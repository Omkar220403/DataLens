"""Access and resource limits for a single-process, password-protected demo."""

import os
from base64 import b64encode
from collections import deque
from ipaddress import ip_address
from pathlib import Path
from secrets import compare_digest
from time import monotonic

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.routers import health, workspaces
from app.services import workspace

HEALTH = "/api/v1/health"
IMPORT = "/api/v1/datasets/import"
WINDOW = 60
FORM_LIMIT = 512 * 1024


class Window:
    """One event loop owns the counters. Each entry expires after one minute."""

    def __init__(self, per_client: int, total: int):
        self.per_client = per_client
        self.total = total
        self.events: deque[tuple[float, str]] = deque()

    def full(self, address: str) -> bool:
        now = monotonic()
        while self.events and now - self.events[0][0] >= WINDOW:
            self.events.popleft()
        return (len(self.events) >= self.total or
                sum(key == address for _, key in self.events) >= self.per_client)

    def allow(self, address: str) -> bool:
        if self.full(address):
            return False
        self.events.append((monotonic(), address))
        return True


def client_key(scope: Scope, headers: Headers) -> str:
    peer = scope.get("client")
    fallback = peer[0] if peer else "unknown"
    if os.getenv("RENDER") != "true":
        return fallback
    # Trust only the last hop added at the hosted ingress. Global caps still apply.
    forwarded = headers.getlist("x-forwarded-for")
    if forwarded:
        try:
            return str(ip_address(forwarded[-1].split(",")[-1].strip()))
        except ValueError:
            pass
    return fallback


class DemoGuard:
    def __init__(self, app: ASGIApp, password: str):
        self.app = app
        self.expected = b"Basic " + b64encode(("datalens:" + password).encode())
        self.failures = Window(5, 30)
        self.uploads = Window(3, 10)
        self.queries = Window(90, 180)
        self.importing = False
        self.exporting = False
        self.active = 0

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)
        path = scope["path"]
        method = scope["method"]
        address = client_key(scope, headers)

        async def respond(message):
            if message["type"] == "http.response.start":
                out = MutableHeaders(scope=message)
                out["Cache-Control"] = "no-store"
                out["X-Content-Type-Options"] = "nosniff"
                out["Referrer-Policy"] = "no-referrer"
                out["Content-Security-Policy"] = "frame-ancestors 'none'; base-uri 'self'; object-src 'none'"
            await send(message)

        async def deny(status, detail, extra=None):
            await JSONResponse({"detail": detail}, status, headers=extra)(scope, receive, respond)

        if path == HEALTH and method in {"GET", "HEAD"}:
            return await self.app(scope, receive, respond)
        auth = headers.get("authorization", "").encode("latin1")
        if auth and self.failures.full(address):
            return await deny(429, "Too many failed sign-ins. Wait one minute.", {"Retry-After": "60"})
        if not compare_digest(auth, self.expected):
            if auth:
                self.failures.allow(address)
            return await deny(401, "Sign in to DataLens.", {
                "WWW-Authenticate": 'Basic realm="DataLens", charset="UTF-8"',
            })
        if method in {"GET", "HEAD", "OPTIONS"}:
            return await self.app(scope, receive, respond)

        scheme = "https" if os.getenv("RENDER") == "true" else scope["scheme"]
        origin = headers.get("origin")
        if headers.get("sec-fetch-site") == "cross-site" or (
            origin and origin != scheme + "://" + headers.get("host", "")
        ):
            return await deny(403, "Use the DataLens page to submit changes.")

        importing = path.rstrip("/") == IMPORT
        exporting = path.rstrip("/") == "/api/v1/datasets/query/export"
        maximum = workspace.MAX_UPLOAD if importing else FORM_LIMIT
        size = headers.get("content-length", "0")
        if not size.isascii() or not size.isdecimal() or len(size) > 20 or int(size) > maximum:
            return await deny(413, "Request exceeds the demo size limit.")
        if self.active >= 4 or (importing and self.importing) or (exporting and self.exporting):
            return await deny(429, "Demo busy. Retry shortly.", {"Retry-After": "5"})
        if not (self.uploads if importing else self.queries).allow(address):
            return await deny(429, "Request limit reached. Wait one minute.", {"Retry-After": "60"})

        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > maximum:
                raise HTTPException(413, "Request exceeds the demo size limit.")
            return message

        if exporting:
            self.exporting = True
        self.active += 1
        if importing:
            self.importing = True
        try:
            await self.app(scope, limited_receive, respond)
        finally:
            self.active -= 1
            if exporting:
                self.exporting = False
            if importing:
                self.importing = False


def create_demo(directory: Path, password: str) -> FastAPI:
    if not password or not password.strip():
        raise RuntimeError("Set DATALENS_PASSWORD before starting the demo.")
    app = FastAPI(title="DataLens API", lifespan=workspaces.lifecycle, docs_url=None,
                  redoc_url=None, openapi_url=None)
    app.add_middleware(DemoGuard, password=password)
    app.include_router(health.router, prefix="/api/v1")
    app.include_router(workspaces.router, prefix="/api/v1")
    app.mount("/", StaticFiles(directory=directory, html=True))
    return app
