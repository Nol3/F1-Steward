"""Manejadores de error del gateway: respuestas utiles sin filtrar detalles internos."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger("f1_steward.api")


def request_id_of(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        errores = [
            {
                "loc": ".".join(str(p) for p in err.get("loc", ())),
                "msg": err.get("msg", "valor invalido"),
                "type": err.get("type", "value_error"),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={
                "detail": "Peticion invalida",
                "errors": errores,
                "request_id": request_id_of(request),
            },
        )

    @app.exception_handler(Exception)
    async def _unhandled_error(request: Request, exc: Exception) -> JSONResponse:
        rid = request_id_of(request)
        logger.exception("Error no controlado en %s %s (request_id=%s)", request.method, request.url.path, rid)
        # El mensaje de la excepcion NO sale en la respuesta: puede llevar rutas, hosts internos o
        # claves. El detalle queda en el log del servidor, correlacionado por request_id.
        return JSONResponse(
            status_code=500,
            content={"detail": "Error interno del servidor", "request_id": rid},
        )
