"""Hitos 2.2-2.4 - El agente F1 Race Engineer como grafo de estado (LangGraph).

Que hace este grafo
-------------------
    START -> router -+-> telemetry  -> (herramientas) -> synthesizer -> END
                     +-> regulations -> synthesizer
                     +-> strategy   -> [aprobacion humana] -> synthesizer
                     +-> chat       -> synthesizer

Donde esta (y donde NO esta) el LLM
-----------------------------------
El reparto es deliberado y es la decision de diseno mas importante del Proyecto 2:

| Tarea                                        | Quien la hace        | Por que |
|----------------------------------------------|----------------------|---------|
| Clasificar la intencion                      | LLM (con respaldo)   | El lenguaje natural es ambiguo |
| Calcular telemetria y agregados              | pandas               | Aritmetica reproducible y testeable |
| Decidir si merece la pena parar              | Python (`strategy`)  | Es comparar dos numeros |
| Redactar la explicacion                      | LLM                  | Es lo que el LLM hace bien |
| Aprobar una orden de parada                  | Persona (HITL)       | Decision con consecuencias reales |

**La telemetria cruda nunca entra en el contexto del LLM.** Las herramientas devuelven ~10 numeros
y la ruta de un PNG.

Memoria (Hito 2.3)
------------------
El estado se persiste con `SqliteSaver` por `thread_id`. Eso da dos cosas: continuidad entre turnos
(preguntar "y en el segundo sector?" sin repetir GP y piloto, porque `current_session` sigue en el
estado) y reanudacion tras una interrupcion HITL.

Human-In-The-Loop (Hito 2.4)
----------------------------
Antes de emitir una orden de parada, si la confianza del calculo es baja o los datos son pobres, el
grafo se PARA con `interrupt()` y espera la aprobacion del jefe de equipo. No es un adorno: una
parada mal calculada cuesta la carrera.
"""

from __future__ import annotations

import json
import re
import sqlite3
from typing import Annotated, Any, Literal, TypedDict

from langchain_core.messages import (
    AIMessage,
    AnyMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.types import interrupt
from pydantic import BaseModel, Field

from src.common.llm import chat_model, message_text
from src.project2_race_engineer import telemetry
from src.project2_race_engineer.citations import build_citations
from src.project2_race_engineer.config import (
    AGENT_HISTORY_MAX_CHARS,
    AGENT_HISTORY_MAX_TURNS,
    AGENT_LLM_TIMEOUT_S,
    AGENT_RECURSION_LIMIT,
    DEFAULT_AGENT_TEMPERATURE,
    THREADS_DB,
)
from src.project2_race_engineer.strategy import pit_strategy
from src.project2_race_engineer.telemetry import SessionError
from src.project2_race_engineer.tools import TELEMETRY_TOOLS

# --------------------------------------------------------------------------- #
# Estado compartido
# --------------------------------------------------------------------------- #

class RaceEngineerState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    intent: str
    # Contexto de la conversacion: esto es lo que hace posible el multi-turno sin repetirse.
    current_session: dict | None  # {"year": 2024, "gp": "Monza", "session": "R"}
    active_drivers: list[str]
    last_driver: str | None  # el ultimo piloto del que se hablo
    plots_generated: list[str]
    sources: list[str]  # articulos citados por el RAG de reglamentos
    sources_detail: list[dict]
    # P0.4: respuesta ya verificada del Virtual Steward (se conserva tal cual para no reescribir
    # sus citas en el synthesizer) y lista estructurada de citas de la respuesta final.
    regulation_answer: str | None
    citations: list[dict]
    strategy: dict | None
    approval: dict | None  # respuesta del humano en el HITL


# --------------------------------------------------------------------------- #
# Modelo
# --------------------------------------------------------------------------- #

def _llm(role: str = "agent", **kwargs: Any) -> ChatOpenAI:
    """Modelo para un rol del grafo.

    `router` y `agent` son roles distintos a proposito: clasificar una intencion es una tarea
    facil que no necesita un modelo caro, mientras que el agente con herramientas necesita
    *function calling* fiable. Ver `src/common/llm.py`.
    """
    return chat_model(role, temperature=DEFAULT_AGENT_TEMPERATURE, max_retries=1,
                      timeout=AGENT_LLM_TIMEOUT_S, **kwargs)


# --------------------------------------------------------------------------- #
# Nodo 1: router
# --------------------------------------------------------------------------- #

class Route(BaseModel):
    """Clasificacion de la consulta del usuario."""

    intent: Literal["telemetry", "regulations", "strategy", "chat"] = Field(
        description=(
            "telemetry: comparar pilotos, vueltas, velocidad, degradacion, resultados. "
            "regulations: reglamento de la FIA, articulos, sanciones, legalidad. "
            "strategy: cuando parar, que compuesto poner, estrategia de carrera. "
            "chat: saludos o preguntas que no necesitan datos."
        )
    )
    reason: str = Field(description="Motivo breve de la clasificacion.")


ROUTER_PROMPT = """You route questions for a Formula 1 race engineer assistant.

Pick exactly one intent:
- telemetry: comparing drivers or laps, speed, throttle, braking, tyre degradation, results, standings.
- regulations: FIA regulations, articles, penalties, rules, legality, stewards.
- strategy: when to pit, which compound, race strategy, undercut/overcut.
- chat: greetings or questions that need no data.

Answer with the intent only."""

# Palabras clave para cuando el LLM no esta disponible (limite de tokens, error de red). El router
# nunca debe ser el motivo por el que el agente entero se cae.
#
# Se usan RAICES ("compar", "degrad") en vez de palabras completas: el mismo concepto aparece como
# comparar/compara/comparativa y con formas completas se escapaban casos evidentes.
# El orden importa: reglamentos antes que estrategia antes que telemetria, para que una pregunta de
# "cuando parar en la vuelta 30" se clasifique como estrategia y no como telemetria por decir
# "vuelta".
_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("regulations", ("reglamento", "regulation", "articul", "articulo", "penal", "sanction", "sancion",
                     "legal", "fia", "rule", "norma", "steward", "comisario", "infringement", "ilegal")),
    ("strategy", ("strateg", "estrategia", "pit stop", "parada", "parad", "parar", "paro",
                  "undercut", "overcut", "compound", "compuesto", "neumatic", "tyre", "tire",
                  "pit", "stint", "boxes", "goma", "blando", "duro", "medio")),
    ("telemetry", ("telemetr", "compar", "laptime", "lap time", "lap", "vuelta", "fastest", "rapida",
                   "velocidad", "speed", "throttle", "acelerad", "brake", "freno", "degrad", "result",
                   "clasificacion", "sector", "drs", "ritmo", "tiempo por vuelta")),
]


def heuristic_intent(texto: str) -> str:
    """Respaldo deterministico del router. Se usa si el LLM falla."""
    bajo = texto.lower()
    for intencion, palabras in _KEYWORDS:
        if any(p in bajo for p in palabras):
            return intencion
    return "chat"


def router_node(state: RaceEngineerState) -> dict:
    pregunta = _last_human_text(state)
    try:
        decision = _llm("router").with_structured_output(Route).invoke(
            [SystemMessage(ROUTER_PROMPT), HumanMessage(pregunta)]
        )
        return {"intent": decision.intent}
    except Exception:
        return {"intent": heuristic_intent(pregunta)}


# --------------------------------------------------------------------------- #
# Nodo 2: telemetria (agente con herramientas)
# --------------------------------------------------------------------------- #

TELEMETRY_PROMPT = """You are a Formula 1 race engineer with access to FastF1 telemetry tools.

Rules:
- Use the tools to get data. Never invent numbers, lap times or results.
- If a driver name fails, call list_drivers to get the valid 3-letter codes and retry.
- If a session does not exist, say so plainly instead of guessing.
- The tools return compact aggregates and the path of a chart. Raw telemetry is not available and
  is not needed.
- When you have the data, give a short technical answer. A synthesizer will write the final reply,
  so be precise rather than chatty.
"""

_telemetry_tool_node = ToolNode(TELEMETRY_TOOLS)


def _history_window(
    messages: list[AnyMessage],
    max_turns: int = AGENT_HISTORY_MAX_TURNS,
    max_chars: int = AGENT_HISTORY_MAX_CHARS,
) -> list[AnyMessage]:
    """Ultimos `max_turns` turnos (desde cada HumanMessage) sin pasar de `max_chars`.

    Se corta por turnos COMPLETOS, nunca a mitad de un intercambio: un ToolMessage sin el
    AIMessage con `tool_calls` que lo precede hace que el proveedor rechace la peticion. El estado
    persistido no se toca; esto solo decide que ve el LLM en esta llamada.
    """
    if not messages:
        return []
    inicios = [i for i, mensaje in enumerate(messages) if isinstance(mensaje, HumanMessage)]
    if not inicios:
        return list(messages)[-(max(1, max_turns) * 2):]
    segmentos: list[list[AnyMessage]] = []
    for pos, inicio in enumerate(inicios):
        fin = inicios[pos + 1] if pos + 1 < len(inicios) else len(messages)
        segmentos.append(list(messages[inicio:fin]))
    if max_turns > 0:
        segmentos = segmentos[-max_turns:]
    def _caracteres(segmento: list[AnyMessage]) -> int:
        return sum(len(str(getattr(mensaje, "content", ""))) for mensaje in segmento)
    while len(segmentos) > 1 and sum(_caracteres(s) for s in segmentos) > max_chars:
        segmentos.pop(0)
    return [mensaje for segmento in segmentos for mensaje in segmento]


def telemetry_agent_node(state: RaceEngineerState) -> dict:
    llm = _llm().bind_tools(TELEMETRY_TOOLS)
    mensajes: list[AnyMessage] = [SystemMessage(TELEMETRY_PROMPT)]
    contexto = _session_context_text(state)
    if contexto:
        # El contexto va al modelo en cada vuelta del bucle: es lo que permite "y en el segundo
        # sector?" sin volver a decir GP ni piloto.
        mensajes.append(SystemMessage(contexto))
    mensajes.extend(_history_window(state["messages"]))
    return {"messages": [llm.invoke(mensajes)]}


def telemetry_tools_node(state: RaceEngineerState) -> dict:
    """Ejecuta las herramientas y RECOGE el contexto que devuelven.

    Este nodo es el que convierte la salida de las herramientas en estado de la conversacion: de
    que sesion se hablo, con que pilotos, y que graficas se generaron. Sin esto, el agente no
    tendria memoria de lo que acaba de consultar.
    """
    resultado = _telemetry_tool_node.invoke(state)
    actualizacion: dict = {"messages": resultado["messages"]}
    sesion: dict | None = None
    pilotos: list[str] = []
    graficas: list[str] = []

    for mensaje in resultado["messages"]:
        if not isinstance(mensaje, ToolMessage):
            continue
        try:
            datos = json.loads(mensaje.content)
        except (json.JSONDecodeError, TypeError):
            continue
        if not isinstance(datos, dict) or "error" in datos:
            continue
        if "year" in datos and ("gp" in datos or "event" in datos):
            # Ojo: no todas las herramientas devuelven la misma clave. `list_drivers` devuelve "gp"
            # (lo que pidio el usuario) y las demas "event" (lo que FastF1 cargo de verdad).
            sesion = {
                "year": datos["year"],
                "gp": datos.get("gp") or datos.get("event"),
                "session": datos.get("session"),
            }
        for code in ((datos.get("laps") or {}).keys()):
            pilotos.append(code)
        if datos.get("driver"):
            pilotos.append(datos["driver"])
        if datos.get("plot_path"):
            graficas.append(datos["plot_path"])

    if sesion:
        actualizacion["current_session"] = sesion
    if pilotos:
        actualizacion["active_drivers"] = sorted(set(state.get("active_drivers") or []) | set(pilotos))
        # `active_drivers` es un conjunto ordenado alfabeticamente, asi que no dice cual se uso
        # ULTIMO. Para elegir el piloto por defecto hace falta saberlo.
        actualizacion["last_driver"] = pilotos[-1]
    if graficas:
        actualizacion["plots_generated"] = (state.get("plots_generated") or []) + graficas
    return actualizacion


# --------------------------------------------------------------------------- #
# Nodo 3: reglamentos (reutiliza el Proyecto 1)
# --------------------------------------------------------------------------- #

_steward = None


def _get_steward():
    """Instancia unica del Virtual Steward. Cargar el indice cuesta, no se hace por consulta."""
    global _steward
    if _steward is None:
        from src.project1_virtual_steward.rag_chain import VirtualSteward

        _steward = VirtualSteward()
    return _steward


def regulations_node(state: RaceEngineerState) -> dict:
    """Consulta el reglamento con el RAG del Proyecto 1.

    La integracion entre los dos proyectos es real: el agente de telemetria no sabe de reglamentos
    y delega en el Virtual Steward (Qdrant + BM25 + reranking + citas verificadas).
    """
    pregunta = _last_human_text(state)
    try:
        respuesta = _get_steward().ask(
            pregunta,
            user_id="race-engineer",
            session_id=state.get("current_session", {}).get("gp") if state.get("current_session") else None,
            trace_tags=["project2", "regulations"],
        )
    except Exception as exc:
        return {
            "sources": [],
            "sources_detail": [],
            "regulation_answer": None,
            "messages": [
                AIMessage(content=f"No se pudo consultar el reglamento: {type(exc).__name__}: {exc}")
            ],
        }

    detalle = []
    for fuente in respuesta.sources:
        detalle.append(
            {
                "article": fuente.sub_article or fuente.article,
                "sub_article": fuente.sub_article,
                "parent_article": fuente.article,
                "citation": fuente.citation,
                "title": fuente.article_title,
                "section": fuente.section,
                "page": fuente.page,
                "year": fuente.year,
                "score": fuente.score,
                "text": str(fuente.text)[:2000],
                "doc_id": fuente.doc_id,
            }
        )
    etiquetas = [d["article"] for d in detalle if d["article"]]
    return {
        "sources": etiquetas,
        "sources_detail": detalle,
        "regulation_answer": respuesta.text,
        "messages": [
            AIMessage(
                content=respuesta.text,
                additional_kwargs={"invalid_citations": respuesta.invalid_citations},
            )
        ],
    }


# --------------------------------------------------------------------------- #
# Nodo 4: estrategia (determinista) + aprobacion humana
# --------------------------------------------------------------------------- #

LAP_RE = re.compile(r"(?:vuelta|lap)\s*#?\s*(\d{1,3})", re.IGNORECASE)


def extract_lap(texto: str) -> int | None:
    """Numero de vuelta mencionado ('en la vuelta 40', 'lap 30'). None si no se menciona."""
    coincidencia = LAP_RE.search(texto)
    return int(coincidencia.group(1)) if coincidencia else None


def pick_driver(state: RaceEngineerState, texto: str) -> str | None:
    """Decide de que piloto se habla, por este orden:

    1. El que se menciona AHORA, sea por codigo ('VER') o por nombre ('Verstappen').
    2. El ultimo del que se hablo en la conversacion.

    El orden importa: la primera version tomaba directamente `active_drivers[0]` (alfabetico), asi
    que preguntar por Verstappen en una conversacion donde antes se comparo con Norris respondia
    sobre NOR.
    """
    activos = list(state.get("active_drivers") or [])
    sesion = state.get("current_session") or {}

    # 1) El piloto mencionado AHORA en la pregunta, resuelto contra la sesion (codigo o nombre).
    if sesion.get("gp"):
        try:
            session = telemetry.load_session(
                sesion["year"], sesion["gp"], sesion.get("session", "R"), telemetry=False
            )
            mencionado = telemetry.find_driver_in_text(session, texto)
            if mencionado:
                return mencionado
        except Exception:
            pass

    # 2) Si no se menciona ninguno, el ultimo del que se hablo.
    return state.get("last_driver") or (activos[0] if activos else None)


def strategy_node(state: RaceEngineerState) -> dict:
    """Calcula la estrategia y, si no es concluyente, pide aprobacion humana."""
    sesion = state.get("current_session") or {}
    pregunta = _last_human_text(state)
    piloto = pick_driver(state, pregunta)
    if not sesion.get("gp") or not piloto:
        faltan = "circuito" if not sesion.get("gp") else "piloto"
        return {
            "strategy": None,
            "messages": [
                AIMessage(content=f"Para calcular la estrategia me falta el {faltan} (GP y piloto).")
            ],
        }

    # Si la pregunta se refiere a un momento concreto de la carrera, se analiza desde ahi. Es
    # imprescindible para carreras ya terminadas: al final, "vueltas restantes" es 0 y no hay nada
    # que decidir.
    vuelta = extract_lap(pregunta)
    try:
        calculo = pit_strategy(
            sesion["year"], sesion["gp"], piloto, sesion.get("session", "R"), at_lap=vuelta
        )
    except SessionError as exc:
        return {"strategy": None, "messages": [AIMessage(content=f"Sin datos para la estrategia: {exc}")]}

    resultado: dict = {"strategy": calculo}
    if not calculo.get("requires_approval"):
        return resultado

    # HITL: `interrupt()` pausa el grafo y devuelve el control. La ejecucion se reanuda con
    # Command(resume={...}) y el valor que se pasa es lo que devuelve esta llamada.
    # Necesita checkpointer: sin estado persistido no hay nada que reanudar.
    decision_humana = interrupt(
        {
            "type": "pit_approval",
            "question": (
                f"Propuesta de parada para {calculo['driver']} ({calculo['compound']}): "
                f"parar ahora o esperar?"
            ),
            "recommendation": calculo["recommend_pit"],
            "confidence": calculo["confidence"],
            "reasoning": calculo["reasoning"],
            "options": ["approve", "reject", "edit"],
        }
    )
    resultado["approval"] = decision_humana if isinstance(decision_humana, dict) else {"decision": decision_humana}
    # Si el humano decide otra cosa, su decision manda sobre la del calculo.
    if isinstance(decision_humana, dict) and "decision" in decision_humana:
        calculo = dict(calculo)
        calculo["recommend_pit"] = decision_humana["decision"] == "approve"
        calculo["human_override"] = True
        resultado["strategy"] = calculo
    return resultado


# --------------------------------------------------------------------------- #
# Nodo 5: sintetizador
# --------------------------------------------------------------------------- #

SYNTHESIZER_PROMPT = """You are the race engineer talking to the user.

Write the final answer using ONLY the data gathered above (tool results, regulation extracts,
strategy calculation).

Rules:
- Answer in the SAME language the user wrote in.
- Be concrete: numbers, lap times, articles. No filler.
- If results include a chart path (`plot_path`), mention that the chart was generated.
- If a tool returned an error or a warning, say so clearly instead of hiding it.
- If there is not enough data to answer, say exactly what is missing. Never invent.
- Keep it short: this is a radio call, not a report."""


def synthesizer_node(state: RaceEngineerState) -> dict:
    # P0.4: en reglamentos la respuesta del Virtual Steward ya viene con citas verificadas. El
    # synthesizer NO la pasa por otro LLM (que podria reescribir o perder un articulo): la devuelve
    # tal cual y solo construye la lista estructurada de citas con evidencia. Un test comprueba que
    # esta rama no llama al modelo.
    if state.get("intent") == "regulations" and state.get("regulation_answer"):
        texto = str(state["regulation_answer"] or "")
        return {
            "messages": [AIMessage(content=texto)],
            "citations": build_citations(texto, state.get("sources_detail") or []),
        }

    piezas: list[str] = []
    if state.get("current_session"):
        piezas.append(f"Session: {json.dumps(state['current_session'], ensure_ascii=False)}")
    if state.get("active_drivers"):
        piezas.append(f"Drivers: {', '.join(state['active_drivers'])}")
    if state.get("plots_generated"):
        piezas.append(f"Charts generated: {', '.join(state['plots_generated'])}")
    if state.get("sources"):
        piezas.append(f"Regulation articles retrieved: {', '.join(state['sources'])}")
    if state.get("strategy"):
        piezas.append(f"Strategy calculation: {json.dumps(state['strategy'], ensure_ascii=False)}")
    if state.get("approval"):
        piezas.append(f"Human decision: {json.dumps(state['approval'], ensure_ascii=False)}")

    mensajes: list[AnyMessage] = [SystemMessage(SYNTHESIZER_PROMPT)]
    if piezas:
        mensajes.append(SystemMessage("Collected context:\n" + "\n".join(piezas)))
    mensajes.extend(_history_window(state["messages"]))
    respuesta = _llm().invoke(mensajes)
    texto = message_text(respuesta)
    return {
        "messages": [respuesta],
        "citations": build_citations(texto, state.get("sources_detail") or []),
    }


# --------------------------------------------------------------------------- #
# Utilidades
# --------------------------------------------------------------------------- #

def _last_human_text(state: RaceEngineerState) -> str:
    for mensaje in reversed(state["messages"]):
        if isinstance(mensaje, HumanMessage):
            return mensaje.content if isinstance(mensaje.content, str) else str(mensaje.content)
    return ""


def _session_context_text(state: RaceEngineerState) -> str:
    """Resumen del contexto vivo de la conversacion (memoria de trabajo del Hito 2.3)."""
    partes = []
    sesion = state.get("current_session")
    if sesion and sesion.get("gp"):
        partes.append(
            f"Session in play: {sesion.get('year')} {sesion.get('gp')} "
            f"{sesion.get('session', 'R')} (use it if the user does not repeat it)"
        )
    if state.get("active_drivers"):
        partes.append(f"Drivers in play: {', '.join(state['active_drivers'])}")
    return "\n".join(partes)


def route_after_router(state: RaceEngineerState) -> str:
    intencion = state.get("intent", "chat")
    return intencion if intencion in ("telemetry", "regulations", "strategy") else "synthesizer"


def build_graph(checkpointer: Any | None = None):
    """Construye el grafo. Sin checkpointer no hay memoria ni HITL (no habria donde reanudar)."""
    grafo = StateGraph(RaceEngineerState)

    grafo.add_node("router", router_node)
    grafo.add_node("telemetry", telemetry_agent_node)
    grafo.add_node("telemetry_tools", telemetry_tools_node)
    grafo.add_node("regulations", regulations_node)
    grafo.add_node("strategy", strategy_node)
    grafo.add_node("synthesizer", synthesizer_node)

    grafo.add_edge(START, "router")
    grafo.add_conditional_edges(
        "router",
        route_after_router,
        {"telemetry": "telemetry", "regulations": "regulations", "strategy": "strategy",
         "synthesizer": "synthesizer"},
    )
    # Bucle ReAct: el agente pide herramientas hasta que deja de pedirlas y pasa al sintetizador.
    grafo.add_conditional_edges(
        "telemetry", tools_condition, {"tools": "telemetry_tools", END: "synthesizer"}
    )
    grafo.add_edge("telemetry_tools", "telemetry")
    grafo.add_edge("regulations", "synthesizer")
    grafo.add_edge("strategy", "synthesizer")
    grafo.add_edge("synthesizer", END)

    return grafo.compile(checkpointer=checkpointer)


def make_checkpointer(db_path: str | None = None):
    """Checkpointer SQLite (Hito 2.3). Es lo que da memoria por `thread_id`."""
    ruta = db_path or str(THREADS_DB)
    THREADS_DB.parent.mkdir(parents=True, exist_ok=True)
    conexion = sqlite3.connect(ruta, check_same_thread=False)
    from langgraph.checkpoint.sqlite import SqliteSaver

    return SqliteSaver(conexion)


def ask(pregunta: str, thread_id: str = "default", graph=None) -> dict:
    """Atajo para una pregunta. Devuelve el estado final (respuesta + trazas + graficas)."""
    grafo = graph or build_graph(make_checkpointer())
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": AGENT_RECURSION_LIMIT}
    estado = grafo.invoke({"messages": [HumanMessage(content=pregunta)]}, config=config)
    return estado
