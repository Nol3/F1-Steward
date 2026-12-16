"""Gateway HTTP de F1 Steward (P0.3).

Capa fina alrededor del grafo existente: CORS, API key, rate limit, request-id, errores sin
filtrar excepciones, servido de graficos y endpoints de P1/P3. No cambia la orquestacion de P2.
"""

from __future__ import annotations

__all__ = ["configure_app"]


def configure_app(app):
    """Se importa tarde para evitar ciclos con `project2_race_engineer.api`."""
    from src.api_gateway.gateway import configure_app as _configure

    return _configure(app)
