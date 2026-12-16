"""Hito 3.14 - Aprobacion humana real del expediente del Steward visual.

Por que existe este modulo
--------------------------
El expediente (Hito 3.7) cierra con una seccion "Firma humana" que dice *"pendiente de
revision, no tiene validez sin la aprobacion de un comisario"*. Hasta este hito eso era
TEXTO: no habia nada que aprobara. La afirmacion *"no sustituye a los comisarios"* - el
argumento mas fuerte del proyecto - era una frase sin mecanismo.

Este modulo convierte esa afirmacion en mecanismo reutilizando el HITL del Proyecto 2
(`interrupt()` + `Command(resume=...)` + checkpointer SQLite por `thread_id`), que ya esta
construido y verificado. Asi:

    grafo de firmado -> interrupt(propuesta) -> [el humano decide] -> Command(resume)
                                              -> se computa QUE CAMBIO y se firma

El valor de que el humano pueda corregir al sistema no es cosmético: un humano que cambia
la sancion de "NO DECIDIBLE" a "no procede" (o al reves) es la mejor prueba de que el
sistema es una HERRAMIENTA, no un oraculo. Por eso se registra el delta, no solo el voto.

Por que un grafo y no una funcion
---------------------------------
Porque el patron del Proyecto 2 pide reanudar en un estado PERSISTIDO: el comisario puede
revisar el expediente, irse, y volver a firmarlo por su `thread_id`. Con `interrupt()` +
checkpointer eso existe; con una funcion que devuelve la propuesta no hay nada que reanudar.

IMPORTANTE - no hay LLM aqui
----------------------------
Decidir si se aprueba un expediente es una decision de criterio de una persona, no una
tarea de lenguaje. Este grafo no llama a ningun modelo: `interrupt()` solo pausa y
`Command(resume)` entrega la decision. Es $0 de tokens, y por eso este hito no esta
sujeto a los limites de credito que afectan a las partes que si usan LLM (vision, RAG).
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

# Representaciones/interrupciones: igual que el resto de P3, la raiz se deriva aqui y no de
# un config compartido (este paquete no tiene uno: cada modulo define su RAIZ).
RAIZ = Path(__file__).resolve().parents[2]
REVISIONES_DB = RAIZ / "data" / "outputs" / "revisiones" / "aprobaciones.sqlite"


class EstadoRevision(TypedDict):
    """Estado del grafo de firmado de un expediente.

    `expediente` es el DICT completo del expediente (lo que escribe `case_file.guardar`),
    no una copia ni un resumen: se quiere firmar el artefacto real que se lee.
    """

    expediente: dict
    clave: str
    # Salida del HITL
    decision: str | None  # approve / reject / edit
    firmado_por: str | None
    comentario: str | None
    sancion_corregida: str | None
    que_cambio: list[str]


def _seccion_revision(expediente: dict) -> dict:
    """El payload que se le muestra al comisario cuando se pide la firma.

    Lo que el humano necesita para decidir: que se vio, que se propuso y con que
    respaldo. NO se le pide opinion sobre el coste ni sobre la telemetria: eso no es
    criterio de comisario.
    """
    return {
        "type": "revision_expediente",
        "clave": expediente.get("clave", ""),
        "video": expediente.get("video", ""),
        "categoria": expediente.get("categoria"),
        "sancion_propuesta": expediente.get("sancion_propuesta"),
        "articulos": expediente.get("articulos", []),
        "opciones": ["approve", "reject", "edit"],
        "pregunta": (
            'Revisa el expediente y firma. Puedes "approve" (lo dejas como esta), '
            '"edit" (corriges la sancion propuesta) o "reject" (lo devuelves). '
            "Indica firmado_por."
        ),
    }


def revision_node(estado: EstadoRevision) -> dict:
    """Pausa el grafo pidiendo la firma y, al reanudar, registra la decision.

    `interrupt()` SIEMPRE va primero: todo el codigo que hay antes se re-ejecutaria en el
    resume y el "que cambio" se computaria dos veces. Aqui no hay nada antes, y el update
    entero ocurre despues del interrupt, asi que solo se ejecuta una vez por firma.
    """
    decision = interrupt(_seccion_revision(estado["expediente"]))

    # --- Codigo de resume: se ejecuta UNA sola vez por reanudacion. ---
    expediente = dict(estado["expediente"])
    decy = decision if isinstance(decision, dict) else {"decision": decision}

    decision_str = str(decy.get("decision") or "").strip().lower()
    firmado_por = str(decy.get("firmado_por") or "").strip()
    comentario = str(decy.get("comentario") or "").strip() or None
    sancion_corregida = str(decy.get("sancion_corregida") or "").strip() or None

    # El expediente original debe aceptar los campos de firma (los definen como_dict y la
    # seccion "Firma humana"). Se reescribe SIEMPRE el campo de decision y el de quien firma.
    expediente["decision_humana"] = decision_str
    expediente["aprobado_por"] = firmado_por or None

    que_cambio: list[str] = []
    if decision_str == "edit" and sancion_corregida:
        if sancion_corregida != expediente.get("sancion_propuesta"):
            # La sancion corregida MANDA: es la del humano, no la del sistema.
            expediente["sancion_propuesta"] = sancion_corregida
            expediente["sancion_corregida"] = sancion_corregida
            que_cambio.append("sancion corregida por el humano")
    if decision_str == "reject":
        que_cambio.append("expediente rechazado: requiere nueva revision")
    if comentario:
        expediente["comentario_comisario"] = comentario
    if que_cambio:
        expediente["que_cambio"] = que_cambio
    else:
        expediente["que_cambio"] = []

    expediente["firmado_en"] = datetime.now(UTC).isoformat(timespec="seconds")

    return {
        "expediente": expediente,
        "decision": decision_str,
        "firmado_por": firmado_por,
        "comentario": comentario,
        "sancion_corregida": sancion_corregida,
        "que_cambio": que_cambio,
    }


def construir_grafo(conexion=None):
    """Grafo de firmado con checkpointer SQLite (requisito del HITL).

    Sin checkpointer no hay `interrupt()`: no existiria el estado que reanudar.
    """
    estado_db = conexion or make_checkpointer()
    grafo = StateGraph(EstadoRevision)
    grafo.add_node("revision", revision_node)
    grafo.add_edge(START, "revision")
    grafo.add_edge("revision", END)
    return grafo.compile(checkpointer=estado_db)


def make_checkpointer(db_path: str | None = None):
    """Checkpointer SQLite (igual que el Proyecto 2). Da memoria por `thread_id`."""
    ruta = db_path or str(REVISIONES_DB)
    REVISIONES_DB.parent.mkdir(parents=True, exist_ok=True)
    conexion = sqlite3.connect(ruta, check_same_thread=False)
    return SqliteSaver(conexion)


def iniciar(expediente: dict, thread_id: str, graph=None) -> tuple[dict, dict | None]:
    """Arranca el firmado: devuelve (estado_pausado, payload_pendiente).

    El grafo invoca `revision_node` -> `interrupt()` y se para. `payload_pendiente` es
    exactamente lo que {__interrupt__[0].value} entrega y es lo que una API mostraria.
    """
    grafo = graph or construir_grafo()
    config = {"configurable": {"thread_id": thread_id}}
    pausado = grafo.invoke({"expediente": expediente, "clave": expediente.get("clave", "")}, config=config)
    interrupciones = pausado.get("__interrupt__") or []
    pendiente = interrupciones[0].value if interrupciones else None
    return pausado, pendiente


def firmar(
    thread_id: str,
    decision: str,
    *,
    firmado_por: str | None = None,
    comentario: str | None = None,
    sancion_corregida: str | None = None,
    graph=None,
) -> dict:
    """Reanuda el punt en el que `iniciar` se paro y firma. Devuelve el expediente firmado.

    `Command(resume=...)` es la UNICA forma correcta de reanudar: pasar un dict normal
    reiniciaria el grafo desde cero en vez de entregar el valor a `interrupt()`.
    """
    grafo = graph or construir_grafo()
    config = {"configurable": {"thread_id": thread_id}}
    resume = {
        "decision": decision,
        "firmado_por": firmado_por,
        "comentario": comentario,
        "sancion_corregida": sancion_corregida,
    }
    final = grafo.invoke(Command(resume=resume), config=config)
    return final["expediente"]