"""Presupuesto de coste por peticion (P0.3) con un callback de LangChain.

Por que un callback y no un `if` despues de invocar
---------------------------------------------------
El grafo puede hacer varias llamadas al LLM por peticion (router, telemetria, synthesizer...). Un
`if` al final solo detecta el exceso cuando ya se ha pagado. `CostBudgetCallback` se cuelga del
`config` de la invocacion, suma el coste de cada `on_llm_end` y **aborta en cuanto supera el techo**
(`raise_error=True` hace que LangChain propague `CostBudgetExceeded`).

Si el modelo no esta en `PRICING_PER_MTOK` no se inventa un precio: se cuenta la llamada como no
valorada y no se bloquea; el presupuesto protege con los modelos del plan, que si tienen tarifa.
"""

from __future__ import annotations

from typing import Any

from langchain_core.callbacks import BaseCallbackHandler

from src.common.llm import estimate_cost_usd


class CostBudgetExceeded(RuntimeError):
    """La peticion supero el techo de coste configurado (`F1_REQUEST_BUDGET_USD`)."""

    def __init__(self, limit_usd: float, spent_usd: float, model: str | None = None) -> None:
        self.limit_usd = limit_usd
        self.spent_usd = spent_usd
        self.model = model
        detalle_modelo = f" (modelo {model})" if model else ""
        super().__init__(
            f"Presupuesto de coste por peticion agotado{detalle_modelo}: "
            f"${spent_usd:.6f} > ${limit_usd:.6f}"
        )


def _extract_usage(response: Any) -> tuple[int, int, str | None, bool]:
    """Devuelve (input_tokens, output_tokens, modelo, precio_conocido).

    Usa `usage_metadata` de los mensajes (lo mismo que `UsageCollector`); si no viene, recurre a
    `response.llm_output.token_usage` para no perder el gasto con proveedores que solo lo ponen ahi.
    """
    input_tokens = 0
    output_tokens = 0
    model: str | None = None
    con_usage = False

    for generation_list in getattr(response, "generations", None) or []:
        for generation in generation_list:
            message = getattr(generation, "message", None)
            if message is None:
                continue
            usage = getattr(message, "usage_metadata", None) or {}
            if isinstance(usage, dict) and usage:
                con_usage = True
                input_tokens += int(usage.get("input_tokens") or 0)
                output_tokens += int(usage.get("output_tokens") or 0)
            metadata = getattr(message, "response_metadata", None) or {}
            if isinstance(metadata, dict):
                model = model or metadata.get("model_name") or metadata.get("model")

    llm_output = getattr(response, "llm_output", None) or {}
    if isinstance(llm_output, dict):
        model = model or llm_output.get("model_name") or llm_output.get("model")
        if not con_usage:
            usage = llm_output.get("token_usage") or llm_output.get("usage") or {}
            if isinstance(usage, dict) and usage:
                input_tokens += int(usage.get("prompt_tokens") or usage.get("input_tokens") or 0)
                output_tokens += int(usage.get("completion_tokens") or usage.get("output_tokens") or 0)

    return input_tokens, output_tokens, model, con_usage


class CostBudgetCallback(BaseCallbackHandler):
    """Acumula el coste estimado de las llamadas al LLM de UNA peticion y corta al superar el techo."""

    def __init__(self, limit_usd: float, model: str | None = None) -> None:
        super().__init__()
        self.raise_error = True
        self.limit_usd = float(limit_usd)
        self.model = model
        self.cost_usd = 0.0
        self.input_tokens = 0
        self.output_tokens = 0
        self.calls = 0
        self.unpriced_calls = 0

    def on_llm_end(self, response, **kwargs) -> None:  # noqa: ANN001, ARG002
        input_tokens, output_tokens, model, _con_usage = _extract_usage(response)
        if input_tokens == 0 and output_tokens == 0:
            return
        modelo = model or self.model
        coste = estimate_cost_usd(modelo, input_tokens, output_tokens) if modelo else None
        if coste is None and self.model and self.model != modelo:
            coste = estimate_cost_usd(self.model, input_tokens, output_tokens)
        if coste is None:
            self.unpriced_calls += 1
            return

        self.input_tokens += input_tokens
        self.output_tokens += output_tokens
        self.calls += 1
        self.cost_usd = round(self.cost_usd + coste, 8)
        if self.limit_usd > 0 and self.cost_usd > self.limit_usd:
            raise CostBudgetExceeded(self.limit_usd, self.cost_usd, modelo)

    def as_dict(self) -> dict[str, Any]:
        return {
            "cost_usd": self.cost_usd,
            "limit_usd": self.limit_usd,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "calls": self.calls,
            "unpriced_calls": self.unpriced_calls,
        }


def make_budget_callback(limit_usd: float | None, model: str | None = None) -> CostBudgetCallback | None:
    """Devuelve el callback si el techo es > 0; `None` lo desactiva."""
    if limit_usd is None or limit_usd <= 0:
        return None
    return CostBudgetCallback(limit_usd=limit_usd, model=model)


def default_model_for_role(role: str) -> str | None:
    """Modelo configurado para un rol, o None si el .env no permite resolverlo (no revienta)."""
    try:
        from src.common.llm import resolve

        return resolve(role).model
    except Exception:
        return None
