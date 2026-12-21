"""FastAPI application: API routes plus (optionally) the built frontend."""

from __future__ import annotations

import re
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from .api import agency, auth, demo, discovery, geo, insights, learning, network, personal, platform, settings, social
from .config import get_settings
from .db import session_scope
from .domain.placement import DomainError

app = FastAPI(title="Seva API", version="0.1.0")


@app.middleware("http")
async def privacy_headers(request: Request, call_next):
    """API answers are per person and per workspace: never cache them, so switching agency or signing out leaves
    no earlier workspace's data in the browser cache (REQ-NGO-007). Links never leak via the Referer header
    (invitation links carry a one-time token)."""
    resp = await call_next(request)
    if request.url.path.startswith("/api/"):
        resp.headers.setdefault("Cache-Control", "no-store")
        resp.headers.setdefault("Vary", "Cookie")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    return resp


@app.exception_handler(DomainError)
def domain_error(request: Request, exc: DomainError):
    # `private` details are only ever produced for the person who triggered the action
    return JSONResponse(status_code=exc.status, content={"detail": exc.message, "code": exc.code,
                                                         "private": exc.private})


@app.get("/api/health")
def health():
    with session_scope() as s:
        s.execute(text("select 1"))
    return {"ok": True, "env": get_settings().env}


for r in (auth.router, personal.router, personal.public, agency.router, settings.router, platform.router,
          insights.router, learning.router, social.router, discovery.router, geo.router, network.router):
    app.include_router(r)
if get_settings().demo_enabled:
    app.include_router(demo.router)

static = get_settings().static_dir
OPPORTUNITY_PAGE = re.compile(r"^o/([0-9a-fA-F-]{36})$")
if static and Path(static).is_dir():
    app.mount("/assets", StaticFiles(directory=Path(static) / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str, request: Request):
        root = Path(static).resolve()
        f = (root / path).resolve()
        if path and f.is_file() and f.is_relative_to(root):  # never serve files outside the build folder
            headers = {"Cache-Control": "no-cache"} if path in ("sw.js", "manifest.webmanifest") else None
            return FileResponse(f, headers=headers)
        m = OPPORTUNITY_PAGE.match(path)
        if m:  # link previews for shared activities (REQ-INS-004): same app, with the card's title and tags
            page = social.preview_html(m.group(1), (Path(static) / "index.html").read_text(encoding="utf-8"),
                                       get_settings().public_base_url or str(request.base_url))
            if page:
                return HTMLResponse(page)
        return FileResponse(Path(static) / "index.html")
