"""Contract tests de la API del Race Engineer (Hito 2.5).

Que se protege aqui
-------------------
El contrato HTTP, no la logica del agente. Un endpoint puede responder 200 con un cuerpo que rompe
al cliente: campos que faltan, tipos cambiados, identificadores que no se pueden correlacionar.

Y la validacion de ENTRADA: un mensaje vacio, una decision que no existe o un valor de feedback sin
rango no deberian llegar nunca al agente. Cada uno de esos casos cuesta una llamada al proveedor y
deja una traza que no significa nada.

Son rapidos y sin red: solo tocan el esquema y `/health`. La coleccion de Postman
(`scripts/qa/api_collection.json`) cubre los caminos que si llaman al proveedor.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

pytest.importorskip("fastapi", reason="el grupo `agent` no esta instalado")

from pydantic import ValidationError  # noqa: E402

from src.project2_race_engineer.api import (  # noqa: E402
    ApprovalRequest,
    ChatRequest,
    FeedbackRequest,
)

# ---------------------------------------------------------------------------------------------
# Validacion de entrada. Los tres huecos que encontraron estos tests estan en el registro:
# BUG-030 (mensaje vacio), BUG-031 (decision libre), BUG-032 (valor de feedback sin rango).
# ---------------------------------------------------------------------------------------------

def test_un_mensaje_vacio_no_llega_al_agente():
    """BUG-030: `message: str` sin `min_length` aceptaba "" y gastaba una llamada al proveedor.

    Un mensaje vacio no es una pregunta: es un cliente mal formado o un formulario enviado sin
    querer. Debe rechazarse en el contrato, no descubrirse en la factura.
    """
    with pytest.raises(ValidationError):
        ChatRequest(message="")


def test_un_mensaje_de_solo_espacios_tampoco():
    """Un `"   "` pasa cualquier comprobacion de longitud, y no es una pregunta."""
    with pytest.raises(ValidationError):
        ChatRequest(message="   \n  ")


def test_la_decision_de_aprobacion_tiene_valores_cerrados():
    """BUG-031: `decision: str` aceptaba cualquier cadena, incluida una que no existe.

    Con `approve`/`reject`/`edit` como valores cerrados, una errata del cliente se detecta en la
    puerta en vez de dejar el grafo en un estado que nadie sabe interpretar.
    """
    assert ApprovalRequest(thread_id="t", decision="approve").decision == "approve"
    for valida in ("reject", "edit"):
        ApprovalRequest(thread_id="t", decision=valida)
    with pytest.raises(ValidationError):
        ApprovalRequest(thread_id="t", decision="quizas")


def test_el_feedback_solo_admite_dos_valores():
    """BUG-032: `value: float` sin rango admitia 7 o -3, y el score quedaba en el dashboard.

    El endpoint esta definido como pulgar arriba / pulgar abajo. Un valor fuera de {0, 1} no es un
    matiz, es un cliente que no ha entendido el contrato.
    """
    assert FeedbackRequest(trace_id="t", value=1).value == 1
    assert FeedbackRequest(trace_id="t", value=0).value == 0
    for invalido in (2, -1, 0.5):
        with pytest.raises(ValidationError):
            FeedbackRequest(trace_id="t", value=invalido)


# ---------------------------------------------------------------------------------------------
# Contrato de respuesta: los campos de los que depende el cliente
# ---------------------------------------------------------------------------------------------

def test_la_respuesta_declara_los_campos_que_el_cliente_necesita():
    """Si falta `trace_id`, el feedback no se puede enlazar a nada y el bucle de calidad se rompe."""
    campos = set(ChatRequest.model_fields) | {"answer", "intent", "plot_paths", "sources",
                                              "citations", "strategy", "pending_approval", "trace_id"}
    from src.project2_race_engineer.api import ChatResponse

    assert set(ChatResponse.model_fields) == campos - set(ChatRequest.model_fields)


def test_los_campos_de_lista_son_listas_por_defecto():
    """Un `None` donde el cliente espera una lista obliga a cada consumidor a defenderse."""
    from src.project2_race_engineer.api import ChatResponse

    respuesta = ChatResponse(answer="x", intent="telemetry")
    assert respuesta.plot_paths == []
    assert respuesta.sources == []
    assert respuesta.citations == []
    assert respuesta.pending_approval is None


def test_pending_approval_es_lo_que_distingue_una_parada_de_una_respuesta():
    """El HITL se detecta por este campo: si viene vacio, el cliente debe seguir conversando."""
    from src.project2_race_engineer.api import ChatResponse

    normal = ChatResponse(answer="x", intent="telemetry")
    parada = ChatResponse(answer="x", intent="strategy", pending_approval={"propuesta": "parar"})
    assert normal.pending_approval is None
    assert parada.pending_approval is not None


# ---------------------------------------------------------------------------------------------
# /health: sin dependencias externas
# ---------------------------------------------------------------------------------------------

def test_health_responde_y_declara_los_modelos_reales():
    """"Que modelo estas usando" no puede ser una adivinanza con varios proveedores configurados."""
    try:
        from fastapi.testclient import TestClient
    except ImportError:  # pragma: no cover
        pytest.skip("httpx no instalado")

    from src.project2_race_engineer.api import app

    respuesta = TestClient(app).get("/health")
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["status"] == "ok"
    assert "models" in cuerpo and isinstance(cuerpo["models"], dict)
