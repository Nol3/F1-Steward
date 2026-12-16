"""Configuracion del gateway leida del entorno en cada peticion.

Existe para que los tests puedan cambiar una variable con `monkeypatch.setenv` sin recargar
modulos: CORS se fija al construir la app (una vez), pero auth y rate limit se leen por peticion.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_CORS_ORIGINS: tuple[str, ...] = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "https://nol3.vercel.app",
)

_PUBLIC_PATHS = frozenset({"/health", "/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"})
_PUBLIC_PREFIXES = ("/docs/", "/openapi.json")


def _flag(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class GatewaySettings:
    api_key: str
    cors_origins: tuple[str, ...]
    rate_limit_per_minute: int
    warmup_rag: bool
    request_budget_usd: float
    request_timeout_s: float

    @classmethod
    def from_env(cls) -> GatewaySettings:
        raw_origins = os.getenv("F1_CORS_ORIGINS", "").strip()
        origins = (
            tuple(o.strip() for o in raw_origins.split(",") if o.strip())
            if raw_origins
            else DEFAULT_CORS_ORIGINS
        )
        try:
            limit = int(os.getenv("F1_RATE_LIMIT_PER_MINUTE", "120"))
        except ValueError:
            limit = 120
        try:
            budget = float(os.getenv("F1_REQUEST_BUDGET_USD", "0.05"))
        except ValueError:
            budget = 0.05
        try:
            timeout = float(os.getenv("F1_REQUEST_TIMEOUT_S", "90"))
        except ValueError:
            timeout = 90.0
        return cls(
            api_key=os.getenv("F1_API_KEY", "").strip(),
            cors_origins=origins,
            rate_limit_per_minute=max(0, limit),
            warmup_rag=_flag(os.getenv("F1_RAG_WARMUP")),
            request_budget_usd=max(0.0, budget),
            request_timeout_s=max(0.0, timeout),
        )


def is_public_path(path: str) -> bool:
    """Rutas que no exigen API key: salud y documentacion interactiva."""
    return path in _PUBLIC_PATHS or any(path.startswith(p) for p in _PUBLIC_PREFIXES)
