"""Middlewares del gateway: API key, rate limit y X-Request-ID.

Orden con el que se registran en `gateway.configure_app` (de dentro hacia fuera):
    app -> RateLimit -> APIKey -> RequestID -> CORS
Asi CORS es lo ultimo que envuelve (atiende preflight), RequestID envuelve a auth/rate limit
(sus respuestas de error llevan id) y el limitador solo se aplica a lo que ya paso la auth.
"""

from __future__ import annotations

import hmac
import re
import threading
import time
import uuid
from collections import deque

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from src.api_gateway.settings import GatewaySettings, is_public_path

REQUEST_ID_HEADER = "X-Request-ID"
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", None) or uuid.uuid4().hex[:12]


def _jwt_safe_bearer(header: str) -> str:
    value = header.strip()
    if value.lower().startswith("bearer "):
        return value[7:].strip()
    return ""


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Acepta un X-Request-ID valido del cliente o genera uno; lo devuelve en la respuesta."""

    async def dispatch(self, request: Request, call_next):
        incoming = request.headers.get(REQUEST_ID_HEADER, "").strip()
        rid = incoming if _REQUEST_ID_RE.fullmatch(incoming) else uuid.uuid4().hex[:12]
        request.state.request_id = rid
        response = await call_next(request)
        response.headers[REQUEST_ID_HEADER] = rid
        return response


class APIKeyMiddleware(BaseHTTPMiddleware):
    """Si `F1_API_KEY` esta definida, exige `X-API-Key` o `Authorization: Bearer`.

    Sin la variable definida el gateway queda abierto (modo desarrollo local). `/health` y la
    documentacion siempre son publicas para que un healthcheck y `/docs` funcionen sin clave.
    """

    async def dispatch(self, request: Request, call_next):
        settings = GatewaySettings.from_env()
        if not settings.api_key or request.method == "OPTIONS" or is_public_path(request.url.path):
            return await call_next(request)

        supplied = request.headers.get("X-API-Key", "").strip() or _jwt_safe_bearer(
            request.headers.get("Authorization", "")
        )
        if not supplied or not hmac.compare_digest(supplied, settings.api_key):
            return JSONResponse(
                status_code=401,
                content={"detail": "API key requerida o incorrecta", "request_id": _request_id(request)},
                headers={"WWW-Authenticate": "Bearer"},
            )
        return await call_next(request)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Limite deslizante por cliente y minuto, en memoria del proceso.

    Suficiente para una demo de un solo proceso. Si se escala horizontalmente hay que moverlo a
    Redis o al proxy (y se dice en el README en vez de fingir que aguanta).
    """

    _hits: dict[str, deque[float]] = {}
    _lock = threading.Lock()

    @classmethod
    def reset(cls) -> None:
        with cls._lock:
            cls._hits.clear()

    async def dispatch(self, request: Request, call_next):
        settings = GatewaySettings.from_env()
        limit = settings.rate_limit_per_minute
        if (
            limit <= 0
            or request.method == "OPTIONS"
            or is_public_path(request.url.path)
        ):
            return await call_next(request)

        client = request.client.host if request.client else "desconocido"
        now = time.monotonic()
        with self._lock:
            hits = self._hits.setdefault(client, deque())
            cutoff = now - 60.0
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= limit:
                retry = max(1, int(60.0 - (now - hits[0])))
                return JSONResponse(
                    status_code=429,
                    content={
                        "detail": "Demasiadas peticiones; prueba en unos segundos",
                        "request_id": _request_id(request),
                    },
                    headers={"Retry-After": str(retry)},
                )
            hits.append(now)
            remaining = max(0, limit - len(hits))

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(limit)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        return response
