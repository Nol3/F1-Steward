"""P1.6 - El Steward forense como subgrafo LangGraph (frames -> vision -> taxonomia ->
expediente -> firma).

Reutiliza el pipeline CLI existente (`scripts/analizar_incidente.py`) y el nodo HITL de
`aprobacion.py` sin tocar el grafo del Proyecto 2. El estado que se persiste en el checkpointer
es JSON-serializable: se guardan los dicts de `Analisis`/`Observacion`/`Precedentes` y se
reconstruyen en cada nodo. Un mismo `thread_id` sigue el expediente desde el video hasta la
firma humana.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

# El CLI existente es la fuente de las reglas de sancion / datos de carrera / reglamento.
# Se importa como modulo para no duplicar decisiones ya testeadas.
from scripts import analizar_incidente as _pipeline
from src.project3_forensic_steward import cache_vision, case_file, frames, informe_pdf, taxonomy, vision
from src.project3_forensic_steward.aprobacion import make_checkpointer, revision_node


class EstadoSteward(TypedDict, total=False):
    """Estado del subgrafo forense. Todo lo que viaja por el checkpointer es primitivo/dict."""

    # Entrada
    video: str
    finos: int
    gruesos: int
    t_esperado: float | None
    modelo: str | None
    pregunta: str | None
    respaldo: str
    max_usd: float
    forzar: bool
    verificar: str
    vuelta: int | None
    gp: str
    year: int
    sesion_carrera: str
    consultar_reglamento: bool
    sin_pdf: bool

    # Salidas intermedias
    clave: str
    analisis: dict[str, Any]
    observacion: dict[str, Any]
    vision_cacheada: bool
    categoria: str | None
    precedentes: dict[str, Any] | None
    sancion_propuesta: str | None
    reglamento: dict[str, Any] | None
    datos_carrera: dict[str, Any] | None
    case_id: str | None
    md_path: str | None
    json_path: str | None
    pdf_path: str | None
    firmado: bool

    # Firma (mismos campos que `aprobacion.EstadoRevision`)
    expediente: dict[str, Any]
    decision: str | None
    firmado_por: str | None
    comentario: str | None
    sancion_corregida: str | None
    que_cambio: list[str]


def _serializar_analisis(analisis: frames.Analisis) -> dict[str, Any]:
    return {
        "video": str(analisis.video),
        "duracion": analisis.duracion,
        "ventana": list(analisis.ventana) if analisis.ventana else None,
        "clave": analisis.clave,
        "finos": [f.como_dict() for f in analisis.finos],
        "gruesos": [f.como_dict() for f in analisis.gruesos],
        "notas": list(analisis.notas),
    }


def _desde_dict_analisis(datos: dict[str, Any]) -> frames.Analisis:
    def _fotograma(item: dict[str, Any]) -> frames.Fotograma:
        return frames.Fotograma(
            ruta=Path(str(item["ruta"])),
            t=float(item["t"]),
            movimiento=float(item.get("movimiento", 0.0)),
            es_clave=bool(item.get("es_clave", False)),
        )

    ventana = datos.get("ventana")
    return frames.Analisis(
        video=Path(str(datos["video"])),
        duracion=float(datos["duracion"]),
        ventana=(float(ventana[0]), float(ventana[1])) if ventana else None,
        clave=str(datos["clave"]),
        finos=[_fotograma(f) for f in datos.get("finos", [])],
        gruesos=[_fotograma(f) for f in datos.get("gruesos", [])],
        notas=list(datos.get("notas", [])),
    )


def _desde_dict_observacion(datos: dict[str, Any]) -> vision.Observacion:
    return vision.Observacion.desde_dict(datos)


def _serializar_precedentes(pr: taxonomy.Precedentes | None) -> dict[str, Any] | None:
    if pr is None:
        return None
    return {
        "categoria": pr.categoria,
        "n_decisiones": pr.n_decisiones,
        "articulos": [list(x) for x in pr.articulos],
        "sanciones": [list(x) for x in pr.sanciones],
        "ejemplos": pr.ejemplos,
    }


def _desde_dict_precedentes(datos: dict[str, Any] | None) -> taxonomy.Precedentes | None:
    if not datos:
        return None
    return taxonomy.Precedentes(
        categoria=str(datos.get("categoria", "")),
        n_decisiones=int(datos.get("n_decisiones", 0)),
        articulos=[(str(a), int(n)) for a, n in datos.get("articulos", [])],
        sanciones=[(str(s), int(n)) for s, n in datos.get("sanciones", [])],
        ejemplos=list(datos.get("ejemplos", [])),
    )


# --------------------------------------------------------------------------- #
# Nodos
# --------------------------------------------------------------------------- #

def fotogramas_node(estado: EstadoSteward) -> dict[str, Any]:
    video = Path(estado["video"])
    if not video.is_file():
        raise FileNotFoundError(f"No existe el video: {video}")
    t_esperado = estado.get("t_esperado")
    if t_esperado is None:
        t_esperado = frames.t_esperado_del_clip(video)
    analisis = frames.preparar(
        video,
        n_gruesos=int(estado.get("gruesos", 24)),
        n_finos=int(estado.get("finos", 4)),
        forzar=bool(estado.get("forzar", False)),
        t_esperado=t_esperado,
    )
    return {"clave": analisis.clave, "analisis": _serializar_analisis(analisis)}


def vision_node(estado: EstadoSteward) -> dict[str, Any]:
    analisis = _desde_dict_analisis(estado["analisis"])
    clave = cache_vision.clave_de_analisis(
        Path(estado["video"]),
        modelo=estado.get("modelo"),
        pregunta=estado.get("pregunta"),
        n_finos=len(analisis.finos),
        verificar=estado.get("verificar"),
        respaldo=estado.get("respaldo"),
    )
    observacion = None if estado.get("forzar") else cache_vision.leer(clave)
    cacheada = observacion is not None
    if observacion is None:
        presupuesto = vision.Presupuesto(max_usd=float(estado.get("max_usd", 0.05)))
        try:
            observacion = vision.analizar(
                analisis.finos,
                pregunta=estado.get("pregunta"),
                modelo=estado.get("modelo"),
                modelo_respaldo=estado.get("respaldo") or None,
                presupuesto=presupuesto,
                sesion=analisis.clave,
                verificar_con=estado.get("verificar") or None,
            )
        except vision.FalloVision:
            raise
        cache_vision.guardar(clave, observacion)
    return {"observacion": observacion.como_dict(), "vision_cacheada": cacheada}


def taxonomia_node(estado: EstadoSteward) -> dict[str, Any]:
    observacion = _desde_dict_observacion(estado["observacion"])
    pr = taxonomy.precedentes(observacion.categoria) if observacion.categoria else None
    sancion = _pipeline.proponer_sancion(observacion, pr)
    return {
        "categoria": observacion.categoria,
        "precedentes": _serializar_precedentes(pr),
        "sancion_propuesta": sancion,
    }


def expediente_node(estado: EstadoSteward) -> dict[str, Any]:
    analisis = _desde_dict_analisis(estado["analisis"])
    observacion = _desde_dict_observacion(estado["observacion"])
    pr = _desde_dict_precedentes(estado.get("precedentes"))

    datos_carrera = None
    vuelta = estado.get("vuelta")
    if vuelta is not None:
        datos_carrera = _pipeline._datos_de_carrera(
            int(vuelta),
            str(estado.get("gp", "Azerbaiyan")),
            int(estado.get("year", 2026)),
            str(estado.get("sesion_carrera", "R")),
        )
    reglamento = None
    if estado.get("consultar_reglamento"):
        reglamento = _pipeline._consultar_reglamento(observacion)

    expediente = case_file.Expediente(
        video=Path(estado["video"]),
        analisis=analisis,
        observacion=observacion,
        precedentes=pr,
        articulos=[a for a, _ in (pr.articulos[:5] if pr else [])],
        sancion_propuesta=estado.get("sancion_propuesta"),
        reglamento=reglamento,
        datos_carrera=datos_carrera,
        avisos=list(analisis.notas),
    )
    expediente.tira = case_file.tira_de_fotogramas(
        analisis.finos,
        contacto=observacion.datos.instante_contacto,
        senalados=expediente.instantes_senalados(),
    )
    md, js = case_file.guardar(expediente)
    pdf = None
    if not estado.get("sin_pdf", False):
        pdf = informe_pdf.expediente_a_pdf(expediente, destino=md.parent)
    return {
        "expediente": expediente.como_dict(),
        "case_id": analisis.clave,
        "md_path": str(md),
        "json_path": str(js),
        "pdf_path": str(pdf) if pdf else None,
        "datos_carrera": datos_carrera,
        "reglamento": reglamento,
    }


def _reemplazar_firma_en_markdown(texto: str, expediente: dict[str, Any]) -> str:
    """Sustituye la seccion Firma humana por `render_firma(expediente)` (mismo criterio que la API)."""
    import re

    cabecera = re.search(r"^## \d+\. Firma humana.*$", texto, re.MULTILINE)
    if not cabecera:
        return texto
    siguiente = texto[cabecera.end():].find("\n## ")
    fin = cabecera.end() + siguiente if siguiente != -1 else len(texto)
    bloque = "\n".join(case_file.render_firma(expediente))
    return texto[: cabecera.start()] + cabecera.group(0) + "\n" + bloque + texto[fin:]


def persistir_firma_node(estado: EstadoSteward) -> dict[str, Any]:
    expediente = dict(estado.get("expediente") or {})
    case_id = estado.get("case_id") or expediente.get("clave")
    carpeta = case_file.EXPEDIENTES / str(case_id)
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "expediente.json").write_text(
        json.dumps(expediente, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    ruta_md = carpeta / "expediente.md"
    md = ruta_md.read_text(encoding="utf-8") if ruta_md.exists() else ""
    if md:
        md = _reemplazar_firma_en_markdown(md, expediente)
        ruta_md.write_text(md, encoding="utf-8")
    pdf_path = estado.get("pdf_path")
    if md and pdf_path and not estado.get("sin_pdf", False):
        tira = expediente.get("tira")
        firmado = SimpleNamespace(
            analisis=SimpleNamespace(clave=str(case_id)),
            tira=Path(str(tira)) if tira else None,
            markdown=lambda: md,
        )
        informe_pdf.expediente_a_pdf(firmado, destino=carpeta)
    return {"expediente": expediente, "firmado": True}


# --------------------------------------------------------------------------- #
# Grafo y helpers
# --------------------------------------------------------------------------- #

def construir_grafo(conexion=None):
    """Compila el subgrafo P3 con checkpointer SQLite (mismo patron que `aprobacion`)."""
    checkpointer = conexion or make_checkpointer()
    grafo = StateGraph(EstadoSteward)
    grafo.add_node("fotogramas", fotogramas_node)
    grafo.add_node("vision", vision_node)
    grafo.add_node("taxonomia", taxonomia_node)
    grafo.add_node("expediente", expediente_node)
    grafo.add_node("firma", revision_node)
    grafo.add_node("persistir_firma", persistir_firma_node)
    grafo.add_edge(START, "fotogramas")
    grafo.add_edge("fotogramas", "vision")
    grafo.add_edge("vision", "taxonomia")
    grafo.add_edge("taxonomia", "expediente")
    grafo.add_edge("expediente", "firma")
    grafo.add_edge("firma", "persistir_firma")
    grafo.add_edge("persistir_firma", END)
    return grafo.compile(checkpointer=checkpointer)


def _entrada_analisis(
    video: str,
    *,
    finos: int = 4,
    gruesos: int = 24,
    t_esperado: float | None = None,
    modelo: str | None = None,
    pregunta: str | None = None,
    respaldo: str = "",
    max_usd: float = 0.05,
    forzar: bool = False,
    verificar: str = "mismo",
    vuelta: int | None = None,
    gp: str = "Azerbaiyan",
    year: int = 2026,
    sesion_carrera: str = "R",
    consultar_reglamento: bool = False,
    sin_pdf: bool = False,
) -> dict[str, Any]:
    return {
        "video": video,
        "finos": finos,
        "gruesos": gruesos,
        "t_esperado": t_esperado,
        "modelo": modelo,
        "pregunta": pregunta,
        "respaldo": respaldo,
        "max_usd": max_usd,
        "forzar": forzar,
        "verificar": verificar,
        "vuelta": vuelta,
        "gp": gp,
        "year": year,
        "sesion_carrera": sesion_carrera,
        "consultar_reglamento": consultar_reglamento,
        "sin_pdf": sin_pdf,
        "clave": "",
    }


def iniciar(video: str, thread_id: str, graph=None, **opciones) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Arranca el subgrafo desde el video y lo deja pausado en la firma humana."""
    grafo = graph or construir_grafo()
    config = {"configurable": {"thread_id": thread_id}}
    pausado = grafo.invoke(_entrada_analisis(str(video), **opciones), config=config)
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
) -> dict[str, Any]:
    """Reanuda el punto de firma y devuelve el expediente firmado ya persistido."""
    grafo = graph or construir_grafo()
    config = {"configurable": {"thread_id": thread_id}}
    resume = {
        "decision": decision,
        "firmado_por": firmado_por,
        "comentario": comentario,
        "sancion_corregida": sancion_corregida,
    }
    final = grafo.invoke(Command(resume=resume), config=config)
    return final


def estado(thread_id: str, graph=None) -> dict[str, Any] | None:
    """Lee el estado persistido de un thread_id; None si no existe."""
    grafo = graph or construir_grafo()
    config = {"configurable": {"thread_id": thread_id}}
    snapshot = grafo.get_state(config)
    if not snapshot or not snapshot.values:
        return None
    valores = dict(snapshot.values)
    interrupciones = getattr(snapshot, "interrupts", ()) or ()
    if interrupciones:
        valores["pendiente"] = getattr(interrupciones[0], "value", None)
    valores["_siguiente"] = tuple(getattr(snapshot, "next", ()) or ())
    return valores


def estado_publico(thread_id: str, graph=None) -> dict[str, Any] | None:
    """Resumen sanitizado para una API: sin rutas ni detalles internos de vision."""
    datos = estado(thread_id, graph=graph)
    if datos is None:
        return None
    expediente = datos.get("expediente") or None
    if datos.get("pendiente") is not None:
        status = "pending_approval"
    elif datos.get("decision"):
        status = "done"
    else:
        status = "running"
    return {
        "thread_id": thread_id,
        "status": status,
        "case_id": datos.get("case_id"),
        "pending_approval": datos.get("pendiente"),
        "expediente": expediente,
    }
