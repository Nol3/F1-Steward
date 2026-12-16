"""Hito 2.5 - API FastAPI del F1 Race Engineer.

Endpoints
---------
    POST /chat      -> respuesta + graficos generados + fuentes + traza
    POST /approve   -> reanuda el grafo cuando se paro pidiendo aprobacion humana (HITL)
    POST /feedback  -> 👍/👎 del usuario, registrado en Langfuse contra la traza de esa respuesta
    GET  /health    -> estado

Por que el feedback va contra el `trace_id`
-------------------------------------------
Un 👍/👎 suelto no sirve de nada. Lo util es poder abrir la traza concreta de esa respuesta y ver
que herramienta se llamo, con que argumentos y que devolvio. Por eso la respuesta devuelve su
`trace_id` y el feedback se cuelga de el: asi se localiza el prompt o la herramienta culpable.
(Este mecanismo se probo y midio en el Hito 1.4; `Observability.score()` ya lo dejaba preparado.)
"""

from __future__ import annotations

import contextvars
import logging
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeoutError
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request
from langchain_core.messages import HumanMessage
from langgraph.errors import GraphRecursionError
from langgraph.types import Command
from pydantic import BaseModel, Field, field_validator

from src.api_gateway.settings import GatewaySettings
from src.common.budget import CostBudgetExceeded, default_model_for_role, make_budget_callback
from src.common.llm import message_text
from src.project1_virtual_steward.observability import Observability
from src.project2_race_engineer.config import AGENT_RECURSION_LIMIT
from src.project2_race_engineer.graph import build_graph, make_checkpointer

logger = logging.getLogger("f1_steward.api")

app = FastAPI(
    title="F1 Steward API",
    description=(
        "Gateway HTTP de F1 Steward: RAG sobre reglamentos FIA (P1), Race Engineer con "
        "telemetria FastF1 y HITL (P2) y Steward forense con expedientes firmables (P3)."
    ),
    version="0.2.0",
)

_grafo = None
_obs: Observability | None = None


def get_graph():
    """Grafo unico para todo el proceso.

    Se construye una vez: compilar el grafo por peticion seria lento y, sobre todo, perderia el
    checkpointer compartido (la memoria por `thread_id` vive en el, no en la peticion).
    """
    global _grafo
    if _grafo is None:
        _grafo = build_graph(make_checkpointer())
    return _grafo


def get_obs() -> Observability:
    global _obs
    if _obs is None:
        _obs = Observability(langsmith=True, langfuse=True)
    return _obs


def _callbacks_for_request(obs: Observability, role: str = "agent") -> list:
    """Callbacks de traza + presupuesto de coste POR PETICION (F1_REQUEST_BUDGET_USD)."""
    callbacks = list(obs.callbacks())
    budget = make_budget_callback(
        GatewaySettings.from_env().request_budget_usd, default_model_for_role(role)
    )
    if budget is not None:
        callbacks.append(budget)
    return callbacks


class _RequestTimeout(RuntimeError):
    def __init__(self, seconds: float) -> None:
        self.seconds = seconds
        super().__init__(f"La peticion supero el timeout de {seconds:.1f} s")


def _invoke_graph(grafo, payload: Any, config: dict[str, Any]) -> dict:
    """Invoca el grafo con timeout total por peticion (F1_REQUEST_TIMEOUT_S) sin cambiar su topologia.

    El grafo corre en un hilo con su contextvar copiado (para que LangSmith mantenga la traza).
    Si vence el plazo se devuelve 504 al cliente; la ejecucion en segundo plano termina sola con
    los timeouts de LLM y el limite de recursion, que siguen puestos.
    """
    timeout = GatewaySettings.from_env().request_timeout_s
    if timeout <= 0:
        return grafo.invoke(payload, config=config)
    contexto = contextvars.copy_context()
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="f1-graph")
    future = executor.submit(contexto.run, grafo.invoke, payload, config)
    try:
        return future.result(timeout=timeout)
    except FuturesTimeoutError as exc:
        future.cancel()
        raise _RequestTimeout(timeout) from exc
    finally:
        executor.shutdown(wait=False)


def _graph_config(thread_id: str) -> dict[str, Any]:
    return {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": AGENT_RECURSION_LIMIT,
    }


# --------------------------------------------------------------------------- #
# Esquemas
# --------------------------------------------------------------------------- #

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, description="Pregunta del usuario.")
    thread_id: str = Field(default="default", description="Identificador de la conversacion (memoria).")
    user_id: str | None = Field(default=None, description="Usuario, para agrupar trazas en Langfuse.")

    @field_validator("message")
    @classmethod
    def _no_vacio(cls, valor: str) -> str:
        """Un mensaje vacio no es una pregunta: es un cliente mal formado.

        Sin esto, `""` llegaba al agente, gastaba una llamada al proveedor y dejaba una traza que no
        significa nada. Un `"   "` pasa cualquier comprobacion de longitud, asi que se mira el
        contenido, no el tamano.
        """
        if not valor.strip():
            raise ValueError("el mensaje no puede estar vacio")
        return valor.strip()


class CitationOut(BaseModel):
    """Cita de la respuesta final con su verificacion (P0.4)."""

    article: str
    status: Literal["valid", "invalid"]
    verified: bool
    source_index: int | None = None
    source: str | None = None
    page: int | None = None
    year: int | None = None
    section: str | None = None
    evidence: str | None = None
    support: float | None = None
    reason: str | None = None


class ChatResponse(BaseModel):
    answer: str
    intent: str
    plot_paths: list[str] = []
    sources: list[str] = []
    citations: list[CitationOut] = []
    strategy: dict | None = None
    # Si viene relleno, el grafo esta PARADO esperando aprobacion humana: hay que responder a
    # /approve para continuar.
    pending_approval: dict | None = None
    trace_id: str | None = None


class ApprovalRequest(BaseModel):
    thread_id: str
    # Valores CERRADOS, no una cadena libre: con `str`, una errata del cliente ("aprobe") dejaba el
    # grafo en un estado que nadie sabe interpretar, y se descubria despues. Aqui se rechaza en la
    # puerta.
    decision: Literal["approve", "reject", "edit"] = Field(description="approve, reject o edit.")
    comment: str | None = None


class FeedbackRequest(BaseModel):
    trace_id: str
    value: float = Field(description="1 para 👍, 0 para 👎.")
    comment: str | None = None
    thread_id: str | None = None

    @field_validator("value")
    @classmethod
    def _pulgar_arriba_o_abajo(cls, valor: float) -> float:
        """El endpoint es pulgar arriba / pulgar abajo. Un 7 o un -3 no es un matiz del contrato.

        Y no es cosmetico: ese numero acaba como `score` en el dashboard de Langfuse, donde un valor
        fuera de rango contamina cualquier media que se calcule despues.
        """
        if valor not in (0, 1):
            raise ValueError("el feedback es 1 (👍) o 0 (👎)")
        return valor


# --------------------------------------------------------------------------- #
# Endpoints
# --------------------------------------------------------------------------- #

@app.get("/health")
def health() -> dict:
    # Se informa del modelo REAL de cada rol: con varios proveedores configurados, "que modelo
    # estas usando" deja de ser obvio y no conviene adivinarlo.
    from src.common.llm import describe_roles

    return {
        "status": "ok",
        "langfuse": get_obs().langfuse_active,
        "langsmith": get_obs().langsmith_active,
        "models": {
            fila["role"]: f"{fila.get('provider')}/{fila.get('model')}"
            for fila in describe_roles()
            if "error" not in fila
        },
    }


@app.post("/chat", response_model=ChatResponse)
def chat(peticion: ChatRequest, request: Request) -> ChatResponse:
    grafo = get_graph()
    config = _graph_config(peticion.thread_id)
    obs = get_obs()
    config["callbacks"] = _callbacks_for_request(obs, "agent")

    try:
        with obs.trace(
            name="race-engineer.chat",
            user_id=peticion.user_id or "api",
            session_id=peticion.thread_id,
            tags=["project2", "race-engineer"],
            input_data={"message": peticion.message},
        ) as info:
            estado = _invoke_graph(
                grafo, {"messages": [HumanMessage(content=peticion.message)]}, config
            )
            trace_id = info.langfuse_trace_id
    except CostBudgetExceeded as exc:
        raise HTTPException(status_code=402, detail=str(exc)) from exc
    except _RequestTimeout as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except GraphRecursionError as exc:
        raise HTTPException(
            status_code=409, detail="La peticion supero el limite de pasos del agente"
        ) from exc
    except Exception as exc:
        logger.exception("Fallo en /chat (request_id=%s)", getattr(request.state, "request_id", None))
        raise HTTPException(status_code=500, detail="No se pudo procesar la peticion") from exc

    # El grafo se ha parado pidiendo aprobacion humana (HITL).
    interrupciones = estado.get("__interrupt__") or []
    pendiente = None
    if interrupciones:
        primera = interrupciones[0]
        pendiente = getattr(primera, "value", None) or {"type": "pit_approval"}

    respuesta = _ultimo_texto(estado)
    return ChatResponse(
        answer=respuesta,
        intent=estado.get("intent", ""),
        plot_paths=estado.get("plots_generated") or [],
        sources=estado.get("sources") or [],
        citations=estado.get("citations") or [],
        strategy=estado.get("strategy"),
        pending_approval=pendiente,
        trace_id=trace_id,
    )


@app.post("/approve", response_model=ChatResponse)
def approve(peticion: ApprovalRequest, request: Request) -> ChatResponse:
    """Reanuda una ejecucion parada en el HITL.

    `Command(resume=...)` reanuda el grafo desde el punto exacto donde se paro y entrega este valor
    como resultado de la llamada a `interrupt()` del nodo de estrategia.
    """
    grafo = get_graph()
    config = _graph_config(peticion.thread_id)
    obs = get_obs()
    config["callbacks"] = _callbacks_for_request(obs, "agent")

    try:
        with obs.trace(
            name="race-engineer.approve",
            session_id=peticion.thread_id,
            tags=["project2", "hitl"],
            input_data={"decision": peticion.decision},
        ) as info:
            estado = _invoke_graph(
                grafo,
                Command(resume={"decision": peticion.decision, "comment": peticion.comment}),
                config,
            )
            trace_id = info.langfuse_trace_id
    except CostBudgetExceeded as exc:
        raise HTTPException(status_code=402, detail=str(exc)) from exc
    except _RequestTimeout as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except GraphRecursionError as exc:
        raise HTTPException(
            status_code=409, detail="La peticion supero el limite de pasos del agente"
        ) from exc
    except Exception as exc:
        logger.exception("Fallo en /approve (request_id=%s)", getattr(request.state, "request_id", None))
        raise HTTPException(status_code=500, detail="No se pudo reanudar la aprobacion") from exc

    return ChatResponse(
        answer=_ultimo_texto(estado),
        intent=estado.get("intent", ""),
        plot_paths=estado.get("plots_generated") or [],
        sources=estado.get("sources") or [],
        citations=estado.get("citations") or [],
        strategy=estado.get("strategy"),
        trace_id=trace_id,
    )


@app.post("/feedback")
def feedback(peticion: FeedbackRequest) -> dict:
    """Registra 👍/👎 en Langfuse, colgado de la traza de la respuesta valorada."""
    obs = get_obs()
    ok = obs.score(
        name="user_feedback",
        value=peticion.value,
        comment=peticion.comment,
        trace_id=peticion.trace_id,
        data_type="NUMERIC",
    )
    if not ok:
        # Se responde 200 con ok=False en vez de reventar: que Langfuse no este disponible no debe
        # impedir que el usuario siga usando el agente.
        return {"ok": False, "reason": "Langfuse no esta activo o rechazo el score."}
    obs.flush()
    return {"ok": True, "trace_id": peticion.trace_id}


def _ultimo_texto(estado: dict) -> str:
    for mensaje in reversed(estado.get("messages") or []):
        if getattr(mensaje, "type", "") != "ai":
            continue
        # message_text y no str(): con la API de Responses el contenido es una LISTA de bloques, y
        # `str()` sobre ella devolveria la representacion de Python en vez del texto.
        texto = message_text(mensaje)
        if texto:
            return texto
    return ""


# Gateway de producto (P0.3): middlewares, errores, plots, reglamentos y steward forense. Se instala
# al final para no cambiar nada de los endpoints del Race Engineer que ya existian.
from src.api_gateway import configure_app  # noqa: E402

configure_app(app)
