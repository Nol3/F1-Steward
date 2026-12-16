"""Tests de la observabilidad dual (Hito 1.4). Sin red: no se envia nada a LangSmith ni Langfuse."""

from __future__ import annotations

import pytest
from langchain_core.callbacks import BaseCallbackHandler

from src.project1_virtual_steward.observability import (
    PRICING_PER_MTOK,
    Observability,
    UsageCollector,
    estimate_cost_usd,
)


def offline() -> Observability:
    return Observability(langsmith=False, langfuse=False)


# --------------------------------------------------------------------------- #
# Coste
# --------------------------------------------------------------------------- #

def test_cost_estimado_con_modelo_conocido():
    # 1M tokens de entrada + 1M de salida = suma de los dos precios.
    price = PRICING_PER_MTOK["openai/gpt-oss-120b"]
    assert estimate_cost_usd("openai/gpt-oss-120b", 1_000_000, 1_000_000) == pytest.approx(
        price["input"] + price["output"]
    )


def test_cost_estimado_devuelve_none_si_el_modelo_no_esta_en_la_tabla():
    # Preferimos "no lo se" a inventarnos un precio.
    assert estimate_cost_usd("modelo/desconocido", 1000, 1000) is None


def test_cost_cero_sin_tokens():
    assert estimate_cost_usd("openai/gpt-oss-20b", 0, 0) == 0.0


# --------------------------------------------------------------------------- #
# Captura de consumo
# --------------------------------------------------------------------------- #

class _FakeMessage:
    def __init__(self, usage):
        self.usage_metadata = usage


class _FakeGeneration:
    def __init__(self, usage):
        self.message = _FakeMessage(usage)


class _FakeLLMResult:
    def __init__(self, usage):
        self.generations = [[_FakeGeneration(usage)]]


def test_usage_collector_es_un_callback_valido_de_langchain():
    """Regresion: un objeto con `on_llm_end` pero SIN heredar de BaseCallbackHandler revienta.

    LangChain consulta atributos de la interfaz (`raise_error`) al registrar el handler, y el
    error aparece antes de ejecutar nada, con un AttributeError que no dice nada util.
    """
    collector = UsageCollector()
    assert isinstance(collector, BaseCallbackHandler)
    assert hasattr(collector, "raise_error")


def test_usage_collector_suma_tokens():
    collector = UsageCollector()
    collector.on_llm_end(
        _FakeLLMResult(
            {"input_tokens": 100, "output_tokens": 40, "output_token_details": {"reasoning": 25}}
        )
    )
    collector.on_llm_end(_FakeLLMResult({"input_tokens": 10, "output_tokens": 5}))
    data = collector.as_dict()
    assert data["llm_calls"] == 2
    assert data["input_tokens"] == 110
    assert data["output_tokens"] == 45
    assert data["reasoning_tokens"] == 25


def test_usage_collector_reset():
    collector = UsageCollector()
    collector.on_llm_end(_FakeLLMResult({"input_tokens": 100, "output_tokens": 40}))
    collector.reset()
    assert collector.as_dict() == {
        "llm_calls": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "reasoning_tokens": 0,
    }


def test_usage_collector_ignora_respuestas_sin_usage_metadata():
    collector = UsageCollector()
    collector.on_llm_end(_FakeLLMResult({}))
    assert collector.as_dict()["llm_calls"] == 0


# --------------------------------------------------------------------------- #
# Observabilidad desactivada
# --------------------------------------------------------------------------- #

def test_status_cuando_todo_esta_apagado():
    status = offline().status()
    assert status["langsmith"] is False
    assert status["langfuse"] is False


def test_callbacks_siempre_incluye_el_medidor_de_tokens():
    # El medidor de consumo no depende de ningun servicio externo: es local.
    callbacks = offline().callbacks()
    assert len(callbacks) == 1
    assert isinstance(callbacks[0], UsageCollector)


def test_trace_sin_servicios_no_falla_y_mide_la_latencia():
    observability = offline()
    with observability.trace("prueba") as info:
        pass
    assert info.langfuse_trace_id is None
    assert info.langsmith_enabled is False
    assert info.latency_ms >= 0


def test_score_devuelve_false_sin_langfuse():
    assert offline().score("utilidad", 1) is False


def test_set_langsmith_no_activa_sin_clave(monkeypatch):
    # Sin clave, activar tracing solo produciria 401 en cada llamada: debe quedarse en false.
    monkeypatch.delenv("LANGCHAIN_API_KEY", raising=False)
    observability = Observability(langsmith=False, langfuse=False)
    observability.set_langsmith(True)
    import os

    assert observability.langsmith_active is False
    assert os.environ["LANGCHAIN_TRACING_V2"] == "false"


def test_set_langsmith_activa_con_clave(monkeypatch):
    """OJO con el entorno: config.py carga el .env al importar, asi que la suite corre CON la
    clave real presente. Aqui se sustituye por una falsa para no depender de eso, y se deja
    apagado al terminar para que ningun test posterior intente enviar trazas de verdad."""
    monkeypatch.setenv("LANGCHAIN_API_KEY", "lsv2_pt_clave_falsa_para_test")
    observability = Observability(langsmith=False, langfuse=False)
    observability.set_langsmith(True)
    try:
        assert observability.langsmith_active is True
    finally:
        observability.set_langsmith(False)


def test_langfuse_inactivo_sin_claves(monkeypatch):
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    observability = Observability(langsmith=False, langfuse=True)
    assert observability.langfuse_active is False
    assert observability.langfuse_client is None


def test_set_langfuse_permite_conmutar(monkeypatch):
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    observability = Observability(langsmith=False, langfuse=False)
    observability.set_langfuse(True)
    # Sin claves seguira inactivo, pero no debe lanzar ni romper.
    assert observability.langfuse_active is False
    observability.set_langfuse(False)
    assert observability.langfuse_active is False
