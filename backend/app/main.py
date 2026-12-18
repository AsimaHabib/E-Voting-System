"""FastAPI application entry point."""
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import get_settings
from .database import Base, engine
from .routers import admin, auth, biometric, elections

log = logging.getLogger("evoting")


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    os.makedirs(s.upload_dir, exist_ok=True)
    if s.auto_create_tables and not s.is_production:
        Base.metadata.create_all(engine)  # dev convenience; production uses `alembic upgrade head`
    yield


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(
        title="IrisVote - Secure E-Voting API",
        version="1.0.0",
        description="Iris-authenticated e-voting. See docs/API.md for the workflow and security model.",
        docs_url="/api/docs" if s.docs_enabled else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if s.docs_enabled else None,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.cors_origin_list,
        allow_credentials=False,  # tokens travel in the Authorization header, never cookies
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Vote-Token"],
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        # Reject oversized bodies early (also enforce a limit at the reverse proxy).
        cl = request.headers.get("content-length")
        if cl and cl.isdigit() and int(cl) > 40_000_000:
            return JSONResponse({"detail": "Request too large"}, status_code=413)
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers.setdefault("Permissions-Policy", "camera=(self), microphone=(), geolocation=()")
        if not request.url.path.startswith("/api/docs"):
            response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        if s.is_production:
            response.headers.setdefault("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
        return response

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        log.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse({"detail": "Internal server error"}, status_code=500)

    app.include_router(auth.router)
    app.include_router(biometric.router)
    app.include_router(elections.router)
    app.include_router(admin.router)

    os.makedirs(s.upload_dir, exist_ok=True)
    app.mount("/uploads", StaticFiles(directory=s.upload_dir), name="uploads")

    @app.get("/api/health", tags=["meta"])
    def health():
        return {"status": "ok"}

    return app


app = create_app()
