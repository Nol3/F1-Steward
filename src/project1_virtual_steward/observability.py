"""Hito 1.4 - Observabilidad dual: LangSmith y Langfuse sobre las MISMAS ejecuciones.

Como se conecta cada uno (y por que son tan distintos)
-----------------------------------------------------
**LangSmith** se activa por variables de entorno y no toca el codigo de la cadena: en cuanto
existen `LANGCHAIN_TRACING_V2=true`, `LANGCHAIN_API_KEY` y `LANGCHAIN_ENDPOINT`, LangChain
instrumenta cualquier `Runnable` automaticamente. La contra: no puedes trazar "a medias" sin
cambiar el entorno del proceso, y el ambito de una traza lo decide la jerarquia de Runnables.

**Langfuse** va por callback explicito (`langfuse.langchain.CallbackHandler`) que se pasa en el
`config` de la invocacion. Eso permite trazarlo todo o solo algunas llamadas, y ademas ofrece
`propagate_attributes(...)` para colgar metadatos de USUARIO y SESION en la traza (que es lo que
LangChain no te da gratis).

El detalle importante de la region de LangSmith: la nube EU y la US son independientes. El SDK
elige con `LANGCHAIN_ENDPOINT`; sin esa variable asume US y una clave europea recibe 403.
"""

from __future__ import annotations

import os
import time
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler

# Precios por millon de tokens (USD). Se usan solo para ESTIMAR el coste por consulta.
# En el tier gratuito de Groq el coste real es 0; esto sirve para saber cuanto costaria en pago.
# Verificar en https://groq.com/pricing antes de tomar decisiones con este numero.
# La tabla de precios vive en `src/common/llm.py`: es la misma que usa el registro de proveedores,
# asi que añadir un modelo (o cambiar de proveedor) no obliga a tocar dos sitios. Se reexporta con
# el nombre de siempre para no romper lo que ya la importaba.
from src.common.llm import PRICING_PER_MTOK, estimate_cost_usd  # noqa: E402
from src.project1_virtual_steward.config import (
    LANGSMITH_DEFAULT_HOST,
    ROOT,
)


@dataclass
class TraceInfo:
    """Identificadores de la traza para poder enlazarla desde fuera (feedback, informes)."""

    name: str
    langfuse_trace_id: str | None = None
    langfuse_url: str | None = None
    langsmith_enabled: bool = False
    started_at: float = 0.0
    latency_ms: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "langfuse_trace_id": self.langfuse_trace_id,
            "langfuse_url": self.langfuse_url,
            "langsmith_enabled": self.langsmith_enabled,
            "latency_ms": round(self.latency_ms, 1),
        }


class UsageCollector(BaseCallbackHandler):
    """Callback que captura el consumo de tokens de cada llamada al LLM.

    Hace falta porque con LCEL la cadena acaba en `StrOutputParser`, que devuelve solo el texto
    y tira el objeto `AIMessage` donde vienen los `usage_metadata`. Sin este callback no habria
    forma de calcular coste por consulta.

    OJO: tiene que heredar de `BaseCallbackHandler`. Un objeto cualquiera con un metodo
    `on_llm_end` NO sirve: LangChain consulta atributos de la interfaz (`raise_error`, ...) al
    registrar el handler y revienta con AttributeError antes de llegar a ejecutar nada.
    """

    def __init__(self) -> None:
        super().__init__()
        self.calls: list[dict[str, Any]] = []
        self.input_tokens = 0
        self.output_tokens = 0
        self.reasoning_tokens = 0

    def on_llm_end(self, response, **kwargs) -> None:  # noqa: ANN001
        try:
            for generation_list in response.generations:
                for generation in generation_list:
                    message = getattr(generation, "message", None)
                    usage = getattr(message, "usage_metadata", None) or {}
                    if not usage:
                        continue
                    details = usage.get("output_token_details") or {}
                    self.calls.append(dict(usage))
                    self.input_tokens += usage.get("input_tokens", 0) or 0
                    self.output_tokens += usage.get("output_tokens", 0) or 0
                    self.reasoning_tokens += details.get("reasoning", 0) or 0
        except Exception:
            pass

    def reset(self) -> None:
        self.calls.clear()
        self.input_tokens = self.output_tokens = self.reasoning_tokens = 0

    def as_dict(self) -> dict[str, int]:
        return {
            "llm_calls": len(self.calls),
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "reasoning_tokens": self.reasoning_tokens,
        }


class Observability:
    """Prepara y expone el trazado dual para las ejecuciones de la cadena RAG."""

    def __init__(
        self,
        langsmith: bool = True,
        langfuse: bool = True,
        project: str | None = None,
        tags: list[str] | None = None,
    ) -> None:
        self.project = project or os.getenv("LANGCHAIN_PROJECT", "f1-virtual-steward")
        self.tags = tags or ["f1-llm-lab", "virtual-steward"]
        self._langsmith_requested = langsmith
        self._langfuse_requested = langfuse
        self._langfuse_client = None
        self._handler = None
        self.usage = UsageCollector()
        if langsmith:
            self._configure_langsmith()

    # ------------------------------------------------------------------ config
    def _configure_langsmith(self) -> None:
        """Traza a LangSmith via entorno. Sin clave, se desactiva en vez de fallar en cada llamada."""
        key = os.getenv("LANGCHAIN_API_KEY", "").strip()
        if not key or not self._langsmith_requested:
            os.environ["LANGCHAIN_TRACING_V2"] = "false"
            self._langsmith_requested = False
            return
        os.environ["LANGCHAIN_TRACING_V2"] = "true"
        os.environ.setdefault("LANGCHAIN_PROJECT", self.project)
        # La region importa: una clave EU contra el endpoint US devuelve 403.
        os.environ.setdefault("LANGCHAIN_ENDPOINT", os.getenv("LANGCHAIN_ENDPOINT", LANGSMITH_DEFAULT_HOST))

    @property
    def langsmith_active(self) -> bool:
        return self._langsmith_requested and os.getenv("LANGCHAIN_TRACING_V2", "").lower() == "true"

    @property
    def langfuse_client(self):
        if self._langfuse_client is None:
            from langfuse import get_client

            if not (os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")):
                self._langfuse_requested = False
                return None
            self._langfuse_client = get_client()
        return self._langfuse_client

    @property
    def langfuse_active(self) -> bool:
        if not self._langfuse_requested:
            return False
        return self.langfuse_client is not None

    def callbacks(self) -> list:
        """Callbacks a pasar en el `config` de la invocacion.

        El de Langfuse va explicito; el de LangSmith no existe como callback porque su
        instrumentacion es automatica via variables de entorno.
        """
        collected = [self.usage]
        if self.langfuse_active:
            if self._handler is None:
                from langfuse.langchain import CallbackHandler

                self._handler = CallbackHandler()
            collected.append(self._handler)
        return collected

    def set_langsmith(self, enabled: bool) -> None:
        """Permite medir el coste/sobrecarga de trazar apagandolo en caliente."""
        if enabled and os.getenv("LANGCHAIN_API_KEY", "").strip():
            os.environ["LANGCHAIN_TRACING_V2"] = "true"
            self._langsmith_requested = True
        else:
            os.environ["LANGCHAIN_TRACING_V2"] = "false"
            self._langsmith_requested = enabled

    def set_langfuse(self, enabled: bool) -> None:
        """Activa o desactiva el callback de Langfuse en caliente (para benchmarks)."""
        self._langfuse_requested = enabled
        if not enabled:
            self._handler = None

    # ------------------------------------------------------------------ trazas
    @contextmanager
    def trace(
        self,
        name: str,
        user_id: str | None = None,
        session_id: str | None = None,
        metadata: dict[str, Any] | None = None,
        tags: list[str] | None = None,
        input_data: Any | None = None,
    ):
        """Envuelve una ejecucion y devuelve un `TraceInfo` con sus identificadores.

        Hacen falta DOS contextos anidados, y cada uno resuelve una cosa distinta:
          - `start_as_current_observation(...)` crea el span RAIZ y, sobre todo, establece un
            span ACTIVO. Sin el, `propagate_attributes` avisa de "No active span in current
            context" y la traza se queda sin id ni metadatos.
          - `propagate_attributes(...)` cuelga usuario, sesion y etiquetas, que son datos de
            TRAZA y no de span: por eso no los acepta `start_as_current_observation`.
        """
        info = TraceInfo(name=name, langsmith_enabled=self.langsmith_active)
        started = time.perf_counter()
        if self.langfuse_active:
            from langfuse import propagate_attributes

            with self.langfuse_client.start_as_current_observation(
                name=name, as_type="chain", input=input_data, metadata=metadata or {}
            ):
                with propagate_attributes(
                    user_id=user_id,
                    session_id=session_id,
                    metadata=metadata or {},
                    tags=tags or self.tags,
                    trace_name=name,
                ):
                    try:
                        info.langfuse_trace_id = self.langfuse_client.get_current_trace_id()
                    except Exception:
                        info.langfuse_trace_id = None
                    yield info
                try:
                    info.langfuse_url = self.langfuse_client.get_trace_url(
                        trace_id=info.langfuse_trace_id
                    )
                except Exception:
                    info.langfuse_url = None
        else:
            yield info
        info.latency_ms = (time.perf_counter() - started) * 1000

    def set_current_output(self, output: Any) -> None:
        """Registra la salida en el span ACTIVO. Hay que llamarlo dentro del `with trace(...)`."""
        if not self.langfuse_active:
            return
        try:
            self.langfuse_client.update_current_span(output=output)
        except Exception:
            pass

    def set_current_metadata(self, **metadata: Any) -> None:
        """Cuelga metadatos adicionales en el span activo (dentro del `with trace(...)`)."""
        if not self.langfuse_active:
            return
        try:
            self.langfuse_client.update_current_span(metadata=metadata)
        except Exception:
            pass

    def score(
        self,
        name: str,
        value: float | str,
        comment: str | None = None,
        trace_id: str | None = None,
        data_type: str | None = None,
    ) -> bool:
        """Registra feedback del usuario como score en Langfuse (Hito 2.5 lo usara)."""
        if not self.langfuse_active:
            return False
        try:
            self.langfuse_client.create_score(
                name=name, value=value, comment=comment, trace_id=trace_id, data_type=data_type
            )
            return True
        except Exception:
            return False

    def flush(self) -> None:
        if self.langfuse_active:
            try:
                self.langfuse_client.flush()
            except Exception:
                pass

    def status(self) -> dict[str, Any]:
        return {
            "langsmith": self.langsmith_active,
            "langsmith_endpoint": os.getenv("LANGCHAIN_ENDPOINT", "no configurado"),
            "langfuse": self.langfuse_active,
            "langfuse_host": os.getenv("LANGFUSE_HOST", "no configurado"),
            "project": self.project,
        }


__all__ = [
    "Observability",
    "TraceInfo",
    "UsageCollector",
    "estimate_cost_usd",
    "PRICING_PER_MTOK",
    "ROOT",
]
