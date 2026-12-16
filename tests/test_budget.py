"""Tests del presupuesto de coste por peticion (P0.3): callback y respuesta 402."""

from __future__ import annotations

import sys
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

pytest.importorskip("fastapi", reason="el grupo `agent` no esta instalado")

from fastapi.testclient import TestClient  # noqa: E402

from src.api_gateway import regulations  # noqa: E402
from src.api_gateway.settings import GatewaySettings  # noqa: E402
from src.common.budget import (  # noqa: E402
    CostBudgetCallback,
    CostBudgetExceeded,
    make_budget_callback,
)
from src.project2_race_engineer import api  # noqa: E402
from src.project2_race_engineer.api import app  # noqa: E402


def _respuesta_llm(input_tokens: int, output_tokens: int, modelo: str = "gpt-6-luna"):
    mensaje = SimpleNamespace(
        usage_metadata={"input_tokens": input_tokens, "output_tokens": output_tokens},
        response_metadata={"model_name": modelo},
    )
    generacion = SimpleNamespace(message=mensaje)
    return SimpleNamespace(generations=[[generacion]], llm_output={})


def test_callback_suma_coste_y_no_salta_si_esta_bajo_el_techo():
    # gpt-6-luna: 0,10 $/M entrada · 0,50 $/M salida -> 1.000 + 1.000 tokens = 0,0006 $
    callback = CostBudgetCallback(limit_usd=0.05, model="gpt-6-luna")
    callback.on_llm_end(_respuesta_llm(1000, 1000))
    assert callback.cost_usd == pytest.approx(0.0006)
    assert callback.calls == 1
    assert callback.input_tokens == 1000
    assert callback.output_tokens == 1000


def test_callback_aborta_al_superar_el_techo():
    # 100k entrada + 100k salida = 0,01 + 0,05 = 0,06 $ > 0,05 $
    callback = CostBudgetCallback(limit_usd=0.05, model="gpt-6-luna")
    with pytest.raises(CostBudgetExceeded) as excinfo:
        callback.on_llm_end(_respuesta_llm(100_000, 100_000))
    assert excinfo.value.limit_usd == 0.05
    assert excinfo.value.spent_usd == pytest.approx(0.06)
    assert "Presupuesto de coste por peticion agotado" in str(excinfo.value)
    assert "gpt-6-luna" in str(excinfo.value)


def test_callback_tolera_modelo_sin_tarifa_sin_inventarse_precio():
    callback = CostBudgetCallback(limit_usd=0.000001, model="modelo-sin-tarifa")
    callback.on_llm_end(_respuesta_llm(1_000_000, 1_000_000, modelo="modelo-sin-tarifa"))
    assert callback.cost_usd == 0.0
    assert callback.unpriced_calls == 1
    assert callback.calls == 0


def test_make_budget_callback_respeta_zero_como_desactivado():
    assert make_budget_callback(0) is None
    assert make_budget_callback(None) is None
    assert isinstance(make_budget_callback(0.05), CostBudgetCallback)


def test_settings_parsea_el_presupuesto_por_peticion(monkeypatch):
    monkeypatch.setenv("F1_REQUEST_BUDGET_USD", "0.02")
    assert GatewaySettings.from_env().request_budget_usd == 0.02
    monkeypatch.setenv("F1_REQUEST_BUDGET_USD", "no-es-un-numero")
    assert GatewaySettings.from_env().request_budget_usd == 0.05


def test_regulations_ask_devuelve_402_si_se_agota_el_presupuesto(monkeypatch):
    class _StewardSinCredito:
        def ask(self, *args, **kwargs):  # noqa: ANN002, ANN003
            raise CostBudgetExceeded(limit_usd=0.05, spent_usd=0.06, model="gpt-6-luna")

    monkeypatch.setattr(regulations, "get_steward", lambda: _StewardSinCredito())
    respuesta = TestClient(app).post("/regulations/ask", json={"question": "Que dice el reglamento?"})
    assert respuesta.status_code == 402
    assert "Presupuesto de coste por peticion agotado" in respuesta.json()["detail"]


def test_chat_devuelve_402_si_el_grafo_supera_el_presupuesto(monkeypatch):
    class _GrafoSinCredito:
        def invoke(self, *args, **kwargs):  # noqa: ANN002, ANN003
            raise CostBudgetExceeded(limit_usd=0.05, spent_usd=0.06, model="gpt-6-luna")

    class _Obs:
        def callbacks(self):
            return []

        @contextmanager
        def trace(self, *args, **kwargs):  # noqa: ANN002, ANN003
            yield SimpleNamespace(langfuse_trace_id=None)

    monkeypatch.setattr(api, "get_graph", lambda: _GrafoSinCredito())
    monkeypatch.setattr(api, "get_obs", lambda: _Obs())
    respuesta = TestClient(app).post("/chat", json={"message": "Hola", "thread_id": "t"})
    assert respuesta.status_code == 402
    assert "Presupuesto" in respuesta.json()["detail"]


def test_callbacks_por_peticion_incluyen_presupuesto_si_esta_activo(monkeypatch):
    monkeypatch.setenv("F1_REQUEST_BUDGET_USD", "0.05")

    class _Obs:
        def callbacks(self):
            return []

    callbacks = api._callbacks_for_request(_Obs(), "agent")  # noqa: SLF001
    assert any(isinstance(cb, CostBudgetCallback) for cb in callbacks)

    monkeypatch.setenv("F1_REQUEST_BUDGET_USD", "0")
    assert api._callbacks_for_request(_Obs(), "agent") == []  # noqa: SLF001
