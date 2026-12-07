"""FastAPI application: `uvicorn app.main:app`.

Caddy serves the web app at / and proxies /api/* here, so every route carries the /api prefix and there is no CORS.
"""

import logging

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from . import request_context
from .config import get_settings
from .errors import register_error_handlers
from .routers import (
    academics,
    assessment,
    auth,
    bank,
    changes,
    console,
    dev,
    events,
    feedback,
    health,
    imports,
    insights,
    kpis,
    log,
    me,
    mentoring,
    notifications,
    people,
    programmes,
    registration,
    teams,
)
from .routers import settings as settings_routes


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    production = settings.environment == "production"

    app = FastAPI(
        title="KIET Project Portal API",
        version=settings.app_version,
        # Interactive docs and the OpenAPI schema only outside production (the web app's typed client is generated from it).
        docs_url=None if production else "/api/docs",
        redoc_url=None,
        openapi_url=None if production else "/api/openapi.json",
    )
    register_error_handlers(app)

    if settings.cors_origins:
        # Development only (config.py refuses it elsewhere).
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["Authorization", "Content-Type"],
            # The browser may read these on cross-origin responses (download names, request ids).
            expose_headers=["Content-Disposition", "X-Request-Id"],
            max_age=600,
        )

    @app.middleware("http")
    async def security_headers(request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next) -> Response:
        # Outermost (added last): the activity log reads these for every entry written while handling the request.
        rid = request_context.new_request_id(request)
        tokens = (request_context.request_id.set(rid), request_context.client_ip.set(request_context.ip_of(request)))
        try:
            response = await call_next(request)
        finally:
            request_context.request_id.reset(tokens[0])
            request_context.client_ip.reset(tokens[1])
        response.headers["X-Request-Id"] = rid
        return response

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(me.router)
    app.include_router(people.router)
    app.include_router(log.router)
    app.include_router(imports.router)
    app.include_router(academics.router)
    app.include_router(settings_routes.router)
    app.include_router(bank.router)
    app.include_router(programmes.router)
    app.include_router(teams.router)
    app.include_router(notifications.router)
    app.include_router(changes.router)
    app.include_router(mentoring.router)
    app.include_router(assessment.router)
    app.include_router(insights.router)
    app.include_router(registration.router)
    app.include_router(kpis.router)
    app.include_router(feedback.router)
    app.include_router(events.router)
    app.include_router(console.router)
    if settings.environment == "development" and settings.dev_sign_in:
        app.include_router(dev.router)
    return app


app = create_app()
