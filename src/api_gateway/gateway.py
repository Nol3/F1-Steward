"""Instalacion del gateway sobre la app FastAPI existente (sin tocar sus endpoints)."""

from __future__ import annotations

import threading

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api_gateway import incidents, plots, regulations, triage
from src.api_gateway.errors import install_error_handlers
from src.api_gateway.middleware import APIKeyMiddleware, RateLimitMiddleware, RequestIDMiddleware
from src.api_gateway.settings import GatewaySettings


def configure_app(app: FastAPI) -> FastAPI:
    """Registra middlewares, errores y routers nuevos. Idempotente por atributo en `app.state`."""
    if getattr(app.state, "gateway_configured", False):
        return app
    app.state.gateway_configured = True
    settings = GatewaySettings.from_env()

    install_error_handlers(app)

    # El orden importa (se envuelve el ultimo agregado): CORS > RequestID > APIKey > RateLimit.
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(APIKeyMiddleware)
    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID", "X-RateLimit-Limit", "X-RateLimit-Remaining"],
        max_age=600,
    )

    app.include_router(plots.router)
    app.include_router(regulations.router)
    app.include_router(incidents.router)
    app.include_router(triage.router)

    if settings.warmup_rag:
        threading.Thread(target=regulations.warmup_rag, name="rag-warmup", daemon=True).start()
    return app
