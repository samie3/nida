"""FastAPI application factory."""

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.routers import health
from app.tenancy import TenantViolation


def create_app() -> FastAPI:
    s = get_settings()
    weak = s.secret_key.startswith("change-me") or len(s.secret_key) < 32  # noqa: S105
    if s.is_production and (weak or not s.encryption_key or s.encryption_key.startswith("change-me")):
        raise RuntimeError(
            "Set a strong SECRET_KEY (32+ chars) and ENCRYPTION_KEY before running in production"
        )
    if weak:
        logging.getLogger("nida").warning("SECRET_KEY is a placeholder. Change it in .env before real use.")
    app = FastAPI(
        title="Nida AI API",
        version="0.1.0",
        docs_url=None if s.is_production else "/docs",
        redoc_url=None,
        openapi_url=None if s.is_production else "/openapi.json",
    )
    # Strict CORS: only the configured web origins, with cookies.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-Requested-With"],
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.exception_handler(TenantViolation)
    async def tenant_violation(_: Request, __: TenantViolation):
        return JSONResponse({"detail": "not_found"}, status_code=404)

    app.include_router(health.router)
    for router in _feature_routers():  # every feature router enforces auth + tenant scope itself
        app.include_router(router)
    return app


def _feature_routers():
    from app.routers import (
        agents,
        auth,
        calls,
        campaigns,
        compliance,
        crm,
        dashboard,
        imports,
        integrations,
        internal,
        internal_calls,
        knowledge,
        lines,
        platform,
        settings,
        users,
        voice,
        workspace,
    )

    modules = [
        auth,
        platform,
        users,
        settings,
        workspace,
        knowledge,
        crm,
        imports,
        dashboard,
        integrations,
        agents,
        voice,
        internal,
    ]
    # Phase 2: phone lines, campaigns, calls, call rules, and service-to-service endpoints.
    modules += [lines, campaigns, calls, compliance, internal_calls]
    return [m.router for m in modules]


app = create_app()
