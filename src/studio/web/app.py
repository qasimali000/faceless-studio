"""The dashboard's web server. Listens on this computer only; see phone.py for the one exception."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from ..domain.errors import StudioError
from ..infra.settings import get_settings
from . import phone, routes_accounts, routes_content, routes_media, routes_review

STATIC = Path(__file__).parent / "static"
POLICY = (
    "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
)


def create_app() -> FastAPI:
    app = FastAPI(title="Faceless Studio", docs_url=None, redoc_url=None, openapi_url=None)
    port = get_settings().port
    local = {f"localhost:{port}", f"127.0.0.1:{port}"}
    remote, owner = phone.allowed()

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        """There is no login, so refuse anything another website could trigger from your browser."""
        host, origin = request.headers.get("host"), request.headers.get("origin")
        # Tailscale says who is asking. Devices shared with other people must not get in.
        is_owner = bool(remote) and host == remote and request.headers.get("tailscale-user-login") == owner
        hosts = local | ({remote} if is_owner else set())
        foreign = origin is not None and urlparse(origin).netloc not in hosts
        unsafe = request.method not in ("GET", "HEAD")
        if host not in hosts or (unsafe and (foreign or request.headers.get("x-studio") != "1")):
            return JSONResponse({"error": "Request refused."}, status_code=403)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = POLICY
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        if not request.url.path.startswith("/media/"):
            response.headers["Cache-Control"] = "no-cache"
        return response

    @app.exception_handler(StudioError)
    async def expected(_: Request, error: StudioError):
        return JSONResponse({"error": str(error)}, status_code=409)

    app.include_router(routes_content.router)
    app.include_router(routes_media.router)
    app.include_router(routes_accounts.router)
    app.include_router(routes_review.router)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    return app
