"""Tests del presupuesto de contexto, pasos y tiempo del agente (P0.5)."""

from __future__ import annotations

import sys
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

pytest.importorskip("fastapi", reason="el grupo `agent` no esta instalado")

from fastapi.testclient import TestClient  # noqa: E402
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage  # noqa: E402
from langgraph.errors import GraphRecursionError  # noqa: E402

from src.project2_race_engineer import api, graph  # noqa: E402
from src.project2_race_engineer.api import app  # noqa: E402


def _turn(n: int, tamano: int = 10) -> list:
    return [
        HumanMessage(content=f"pregunta {n} " + "x" * tamano),
        AIMessage(content=f"respuesta {n} " + "y" * tamano),
    ]


def test_history_window_conserva_solo_los_ultimos_turnos():
    mensajes = _turn(0) + _turn(1) + _turn(2)
    ventana = graph._history_window(mensajes, max_turns=2, max_chars=10_000)  # noqa: SLF001
    assert ventana == _turn(1) + _turn(2)
    assert isinstance(ventana[0], HumanMessage)


def test_history_window_no_rompe_pares_tool_call_tool_message():
    mensajes = _turn(0) + [
        HumanMessage(content="nueva pregunta"),
        AIMessage(content="", tool_calls=[{"name": "get_session_results", "args": {}, "id": "call-1"}]),
        ToolMessage(content="resultado", tool_call_id="call-1"),
    ]
    ventana = graph._history_window(mensajes, max_turns=1, max_chars=10_000)  # noqa: SLF001
    assert len(ventana) == 3
    assert isinstance(ventana[0], HumanMessage)
    assert isinstance(ventana[1], AIMessage) and ventana[1].tool_calls
    assert isinstance(ventana[2], ToolMessage)


def test_history_window_recorta_por_caracteres_sin_partir_turnos():
    mensajes = _turn(0, tamano=300) + _turn(1, tamano=300) + _turn(2, tamano=300)
    ventana = graph._history_window(mensajes, max_turns=5, max_chars=900)  # noqa: SLF001
    assert isinstance(ventana[0], HumanMessage)
    assert "pregunta 2" in ventana[0].content
    assert all("pregunta 0" not in str(m.content) for m in ventana)


def test_history_window_conserva_un_turno_enorme():
    mensajes = [HumanMessage(content="x" * 5000), AIMessage(content="y" * 5000)]
    ventana = graph._history_window(mensajes, max_turns=2, max_chars=100)  # noqa: SLF001
    assert len(ventana) == 2


def test_history_window_sin_humanos_no_revienta():
    mensajes = [AIMessage(content=str(i)) for i in range(10)]
    ventana = graph._history_window(mensajes, max_turns=2, max_chars=10_000)  # noqa: SLF001
    assert [m.content for m in ventana] == ["6", "7", "8", "9"]


def test_telemetry_agent_envia_solo_la_ventana_al_llm(monkeypatch):
    class _Bound:
        def __init__(self):
            self.seen = None

        def invoke(self, mensajes):  # noqa: ANN001
            self.seen = mensajes
            return AIMessage(content="ok")

    class _Falso:
        def __init__(self):
            self.bound = _Bound()

        def bind_tools(self, tools):  # noqa: ANN001
            return self.bound

    falso = _Falso()
    monkeypatch.setattr(graph, "_llm", lambda *a, **k: falso)
    mensajes = []
    for i in range(8):
        mensajes.extend(_turn(i))
    mensajes.append(HumanMessage(content="ultima pregunta"))
    estado = {
        "messages": mensajes,
        "intent": "telemetry",
        "current_session": None,
        "active_drivers": [],
        "last_driver": None,
    }
    graph.telemetry_agent_node(estado)
    assert falso.bound.seen is not None
    enviados = [m for m in falso.bound.seen if not isinstance(m, SystemMessage)]
    assert enviados == graph._history_window(mensajes)  # noqa: SLF001
    assert len(enviados) < len(mensajes)
    assert enviados[-1].content == "ultima pregunta"
    assert all("pregunta 0" not in str(m.content) for m in enviados)


def test_llm_pasa_timeout_de_llamada_configurable(monkeypatch):
    capturado = {}

    def _chat_model(role, **kwargs):  # noqa: ANN001
        capturado.update({"role": role, **kwargs})
        return SimpleNamespace()

    monkeypatch.setattr(graph, "chat_model", _chat_model)
    monkeypatch.setattr(graph, "AGENT_LLM_TIMEOUT_S", 12.5)
    graph._llm("agent")  # noqa: SLF001
    assert capturado["role"] == "agent"
    assert capturado["timeout"] == 12.5
    assert capturado["max_retries"] == 1


def test_graph_config_incluye_limite_de_recursion():
    config = api._graph_config("hilo-1")  # noqa: SLF001
    assert config["configurable"]["thread_id"] == "hilo-1"
    assert config["recursion_limit"] == api.AGENT_RECURSION_LIMIT
    assert config["recursion_limit"] > 0


class _FakeObs:
    def callbacks(self):
        return []

    @contextmanager
    def trace(self, *args, **kwargs):  # noqa: ANN002, ANN003
        yield SimpleNamespace(langfuse_trace_id=None)


def test_chat_devuelve_504_si_el_grafo_supera_el_timeout(monkeypatch):
    class _GrafoLento:
        def invoke(self, *args, **kwargs):  # noqa: ANN002, ANN003
            time.sleep(0.3)
            return {"messages": [], "intent": "chat"}

    monkeypatch.setenv("F1_REQUEST_TIMEOUT_S", "0.02")
    monkeypatch.setattr(api, "get_graph", lambda: _GrafoLento())
    monkeypatch.setattr(api, "get_obs", lambda: _FakeObs())
    respuesta = TestClient(app).post("/chat", json={"message": "Hola", "thread_id": "t-timeout"})
    assert respuesta.status_code == 504
    assert "timeout" in respuesta.json()["detail"]


def test_chat_devuelve_409_si_supera_el_limite_de_pasos(monkeypatch):
    class _GrafoSinPasos:
        def invoke(self, *args, **kwargs):  # noqa: ANN002, ANN003
            raise GraphRecursionError("Recursion limit of 20 reached")

    monkeypatch.setattr(api, "get_graph", lambda: _GrafoSinPasos())
    monkeypatch.setattr(api, "get_obs", lambda: _FakeObs())
    respuesta = TestClient(app).post("/chat", json={"message": "Hola", "thread_id": "t-limite"})
    assert respuesta.status_code == 409
    assert "limite de pasos" in respuesta.json()["detail"]
