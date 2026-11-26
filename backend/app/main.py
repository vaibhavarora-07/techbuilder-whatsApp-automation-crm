"""TechBuilder CRM — FastAPI application."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import (
    appointments,
    auth,
    contacts,
    conversations,
    dashboard,
    playground,
    settings,
    users,
    webhook,
)
from app.bootstrap import bootstrap
from app.config import get_settings
from app.security import CSRF_HEADER
from app.services.scheduler import start_scheduler, stop_scheduler

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("techbuilder")

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
CSRF_EXEMPT_PREFIXES = ("/api/webhook/",)


@asynccontextmanager
async def lifespan(_: FastAPI):
    s = get_settings()
    for problem in s.config_problems():
        log.error("Setup problem: %s", problem)
    if s.is_production and not s.whatsapp_app_secret:
        log.warning("WHATSAPP_APP_SECRET is empty: webhook signatures cannot be verified (requests will be rejected)")
    bootstrap()
    start_scheduler()
    yield
    stop_scheduler()


app = FastAPI(title="TechBuilder CRM", version="1.0.0", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[get_settings().frontend_origin],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", CSRF_HEADER],
)


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    # CSRF: browsers can't add custom headers cross-site without a CORS preflight we don't allow.
    path = request.url.path
    if request.method in UNSAFE_METHODS and path.startswith("/api/") and not path.startswith(CSRF_EXEMPT_PREFIXES):
        if request.headers.get(CSRF_HEADER) != "1":
            return JSONResponse({"detail": "Missing CSRF header"}, status_code=403)
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


for r in (auth, users, conversations, contacts, appointments, dashboard, settings, playground, webhook):
    app.include_router(r.router)


@app.get("/api/health")
def health():
    """Liveness plus setup diagnostics (no secrets are ever included)."""
    from sqlalchemy import text

    from app.db import DB_CONFIG_ERROR, engine

    problems = get_settings().config_problems()
    database = "ok"
    if DB_CONFIG_ERROR:
        database = DB_CONFIG_ERROR
    else:
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
                has_users = conn.execute(text("SELECT count(*) FROM users")).scalar()
            if not has_users:
                problems.append("No users yet: set INITIAL_ADMIN_EMAIL / INITIAL_ADMIN_PASSWORD (10+ chars, upper+lower case, a number) and redeploy")
        except Exception as exc:  # noqa: BLE001
            database = f"error: {type(exc).__name__}: {str(exc).splitlines()[0][:160]}"
    if database != "ok":
        problems.append(f"Database: {database}")
    return {"ok": not problems, "database": database, "problems": problems}


# Serve the built CRM (frontend/dist) from the same origin in production.
_dist = get_settings().serve_frontend_dir
if _dist and Path(_dist).is_dir():
    dist = Path(_dist).resolve()
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        candidate = (dist / full_path).resolve()
        if full_path and candidate.is_file() and dist in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(dist / "index.html")
