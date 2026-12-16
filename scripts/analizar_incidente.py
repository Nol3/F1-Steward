"""Analiza un video de incidente y emite el expediente (Hitos 3.6 y 3.7).

    uv run python scripts/analizar_incidente.py ruta/al/incidente.mp4
    uv run python scripts/analizar_incidente.py incidente.mp4 --respaldo mimo-v2.5 --finos 8

Flujo (y por que cada paso esta donde esta):
  1. **Fotogramas** (`frames.preparar`): una pasada gruesa a 160x90 con Pillow localiza la ventana
     del incidente. Cuesta **$0**: los fotogramas que no se envian cuestan exactamente cero.
  2. **Observacion** (`vision.analizar`): los fotogramas de la ventana van al modelo de vision, TODOS
     en una peticion. Un contenido vacio se trata como error, no como "no hay nada".
  3. **Categoria y precedentes** (`taxonomy`): clasificacion determinista por palabras clave y
     busqueda en el corpus real de que articulos se citaron y que sanciones se aplicaron.
  4. **Expediente** (`case_file`): tira de fotogramas + informe markdown + trazabilidad de coste.

La sancion propuesta NO la inventa el modelo: sale de la sancion mas frecuente en los precedentes
reales de esa categoria. El modelo de vision solo describe lo que ve.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

# Se importa el MODULO y no sus funciones: `guardar` a secas ya es el que escribe el expediente
# (case_file), y dos funciones distintas con el mismo nombre en el mismo fichero se pisan.
from src.project3_forensic_steward import cache_vision  # noqa: E402
from src.project3_forensic_steward.case_file import (  # noqa: E402
    Expediente,
    guardar,
    tira_de_fotogramas,
)
from src.project3_forensic_steward.frames import preparar, t_esperado_del_clip  # noqa: E402
from src.project3_forensic_steward.informe_pdf import expediente_a_pdf  # noqa: E402
from src.project3_forensic_steward.taxonomy import etiqueta, precedentes  # noqa: E402
from src.project3_forensic_steward.vision import FalloVision, Presupuesto, analizar  # noqa: E402

# Como se traduce la sancion normalizada a una propuesta legible.
SANCIONES_LEGIBLES = {
    "sin_sancion": "No procede sanción (incidente de carrera)",
    "5s": "Penalización de 5 segundos",
    "10s": "Penalización de 10 segundos",
    "drive_through": "Drive-through",
    "stop_and_go": "Stop & go",
    "amonestacion": "Amonestación",
    "multa": "Multa",
    "penalizacion_parrilla": "Penalización en parrilla",
    "descalificacion": "Descalificación",
}


def proponer_sancion(observacion, pr) -> str:
    """Sancion propuesta a partir de los precedentes REALES, no de la opinion del modelo.

    Si el modelo no ve contacto y no hay categoria, la propuesta es "no procede" — que es ademas el
    resultado mas frecuente en el corpus real (15 de 45 decisiones).
    """
    # INDICIOS sin contacto: no se puede descartar. Medido con el clip real de Colapinto: el modelo
    # describio "un coche oscuro cruzado/parado" (la consecuencia) y el sistema propuso "no procede
    # sancion" en un incidente que la FIA sanciono con 10 s. Descartar por no haber visto el golpe es
    # exactamente lo que no debe hacer un comisario.
    if observacion.datos.indicios and not observacion.categoria:
        return ("No concluyente: hay indicios de incidente pero el contacto no es visible. "
                "Requiere revisión humana con otra cámara")
    if observacion.datos.contacto is False and not observacion.categoria:
        return "No procede sanción (no se observa infracción)"
    if pr is None or not pr.n_decisiones:
        return "Sin precedentes en el corpus para esta categoría: no se propone sanción"

    # NO se afirma la sancion mas frecuente como si fuera la de este caso.
    #
    # Medido con el incidente real de Colapinto: la FIA sanciono con 5 puestos de parrilla, y el
    # sistema propuso "no procede sancion". No fue un fallo del modelo de vision: es que el sistema
    # devolvia la MODA del corpus, y en "causing_a_collision" la moda es "sin sancion" (9 de 11, 82%).
    # Un sistema que siempre responde la moda NUNCA puede acertar una penalizacion en una colision:
    # predice la tasa base, no el caso. La decision real depende de factores que no estan en el video
    # (danos, si el piloto pudo continuar, reincidencia), asi que lo honesto es dar el reparto y decir
    # que no es decidible con lo que hay.
    total = sum(n for _, n in pr.sanciones)
    reparto = "; ".join(
        f"{SANCIONES_LEGIBLES.get(s, s).lower()} en {n} de {total}" for s, n in pr.sanciones
    )
    return (
        f"NO DECIDIBLE con el vídeo. En {total} casos similares del corpus: {reparto}. "
        f"Es una tasa base, no una predicción de este caso."
    )


def _consultar_reglamento(observacion) -> dict | None:
    """Pregunta a la cadena RAG del Proyecto 1 que articulo aplica, y VERIFICA sus citas.

    El valor no esta en la respuesta del modelo, esta en la comprobacion: la cadena separa los
    articulos que existen en las fuentes recuperadas de los que se ha inventado. Un expediente
    forense que cita un articulo inexistente es peor que uno que no cita nada.
    """
    try:
        from src.project1_virtual_steward.rag_chain import VirtualSteward
    except ImportError as exc:  # pragma: no cover
        print(f"   no se pudo cargar la cadena RAG: {exc}")
        return None

    datos = observacion.datos
    caso = " ".join(p for p in (datos.resumen, datos.maniobra) if p)[:600]
    pregunta = (
        "En un incidente de carrera descrito asi: "
        f"{caso}\n\n"
        "Que articulo del reglamento deportivo de la FIA se aplica y que sancion corresponde? "
        "Cita el articulo concreto."
    )

    try:
        resultado = VirtualSteward().ask(pregunta, k=4)
    except Exception as exc:  # pragma: no cover
        print(f"   la cadena RAG fallo: {type(exc).__name__}: {exc}")
        return None

    return {
        "respuesta": resultado.text,
        "citas_validas": resultado.cited_articles,
        "citas_invalidas": resultado.invalid_citations,
        "fuentes": [
            {
                # `article` es el articulo PADRE ("B1"); lo especifico esta en `sub_article`. Poner
                # "B1" en la tabla cuando la cita real es "B1.9.1" es perder el dato que importa.
                "cita": ch.citation,
                "articulo": ch.sub_article or ch.article or ch.citation,
                "titulo": ch.article_title,
                "ano": ch.year,
            }
            for ch in resultado.sources
        ],
        "coste_usd": resultado.cost_usd,
    }


def _datos_de_carrera(vuelta: int, gp: str, year: int, sesion_tipo: str) -> dict | None:
    """Los hechos que FastF1 SABE del incidente: que coches, en que curva, con que bandera.

    Por que esto va aparte de la observacion
    ---------------------------------------
    Se midio que el modelo de vision INVENTA identidades: dijo "Verstappen" cuando el coche 1 en 2026
    es NOR. No es un fallo del modelo, es pedirle algo que no se puede leer en la imagen. La identidad
    esta en los datos de la FIA, asi que la pone el dato y el modelo se limita a describir colores y
    posiciones. Es la misma regla que ya se aplica a la telemetria: el LLM no ve los datos crudos.
    """
    try:
        import fastf1

        from scripts.cortar_incidentes import (
            enlazar_banderas,
            incidentes_de_mensajes,
            ventanas_de_bandera,
        )
    except ImportError as exc:  # pragma: no cover
        print(f"   no se pudo cargar FastF1: {exc}")
        return None

    try:
        sesion = fastf1.get_session(year, gp, sesion_tipo)
        sesion.load(laps=True, telemetry=False, weather=False, messages=True)
    except Exception as exc:  # pragma: no cover
        print(f"   no se pudo cargar la sesion: {type(exc).__name__}: {exc}")
        return None

    incidentes = incidentes_de_mensajes(sesion)
    banderas = ventanas_de_bandera(sesion)
    enlazar_banderas(incidentes, banderas)

    # La columna `Lap` de los mensajes es la vuelta en que se EMITIO el mensaje, no la del incidente
    # (medido: el incidente del Turn 1 salio en la 38 y ocurrio en la 36). Por eso se busca con
    # tolerancia y se informa de la que trae el mensaje, en vez de fingir precision.
    candidatos = [i for i in incidentes if i.vuelta is not None and abs(i.vuelta - vuelta) <= 3]
    if not candidatos:
        print(f"   ningun incidente registrado cerca de la vuelta {vuelta}")
        return None
    cerca = min(candidatos, key=lambda i: abs((i.vuelta or 0) - vuelta))

    return {
        "vuelta_pedida": vuelta,
        "vuelta_mensaje": cerca.vuelta,
        "hora_local": cerca.hora_local,
        "coches": cerca.coches,
        "lugar": cerca.lugar,
        "mensajes": cerca.mensajes,
        "decision": cerca.decision,
        "bandera": cerca.bandera,
        "fuente": f"FastF1 (mensajes de direccion de carrera, {gp} {year})",
        "candidatos": [
            {"vuelta": i.vuelta, "coches": i.coches, "lugar": i.lugar, "mensajes": i.mensajes[:2]}
            for i in incidentes if i.vuelta is not None and abs(i.vuelta - vuelta) <= 6
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video", type=Path, help="video del incidente (corto: 1-10 s)")
    parser.add_argument(
        "--finos", type=int, default=4,
        help="fotogramas que se envian al modelo. Se concentran en el pico de movimiento con paso "
             "fijo (0,7 s), asi que este numero decide cuanto CONTEXTO se coge alrededor, no la "
             "resolucion temporal. Medido: 2 fotogramas = $0,00065 y 58 s; 7 = $0,0028 y 113 s.",
    )
    parser.add_argument("--gruesos", type=int, default=24, help="fotogramas de la pasada de localizacion")
    parser.add_argument(
        "--t-esperado", type=float, default=None,
        help="instante del incidente DENTRO del clip, si se conoce (el clip se corta alrededor de la "
             "hora que da la FIA, asi que suele saberse). Sin esto, el pico de movimiento cae en un "
             "corte de camara: medido, 57s de error frente a 1s con el dato",
    )
    parser.add_argument("--modelo", default=None, help="modelo de vision (por defecto, el del rol)")
    parser.add_argument(
        "--respaldo", default="",
        help="modelo si el principal no contesta. VACIO por defecto a proposito: un respaldo que se "
             "inventa incidentes es mas peligroso que no tener respaldo (medido: qwen3.8-flash se lo "
             "inventa 4 de 4 veces). Si se pone, elegirlo por FIABILIDAD, no por disponibilidad.",
    )
    parser.add_argument("--pregunta", default=None, help="instruccion alternativa al modelo")
    parser.add_argument("--max-usd", type=float, default=0.05, help="techo de gasto del analisis")
    parser.add_argument(
        "--sin-pdf", action="store_true",
        help="no genera el PDF del expediente (por defecto SI: es el artefacto que se ensena y se firma)",
    )
    parser.add_argument(
        "--forzar", action="store_true",
        help="ignora la cache y vuelve a llamar al modelo (por defecto, el mismo video+modelo es $0 y 0 s)",
    )
    parser.add_argument(
        "--vuelta", type=int, default=None,
        help="vuelta del incidente: trae de FastF1 QUE COCHES y que bandera, para que la identidad la "
             "ponga el DATO y no el modelo (que la inventa: dijo Verstappen cuando el coche 1 es NOR)",
    )
    parser.add_argument("--gp", default="Azerbaiyan", help="nombre del GP para FastF1")
    parser.add_argument("--year", type=int, default=2026, help="ano de la temporada")
    parser.add_argument("--sesion-carrera", default="R", help="tipo de sesion de FastF1 (R = carrera)")
    parser.add_argument(
        "--reglamento", action="store_true",
        help="consulta la cadena RAG del Proyecto 1 para citar el articulo aplicable. Tarda ~30 s en "
             "cargar el indice, por eso es opcional.",
    )
    parser.add_argument(
        "--verificar", default="mismo",
        help="'mismo' repite la pregunta con el mismo modelo (autocoherencia, mide su inestabilidad); "
             "un nombre de modelo usa ESE modelo como segunda opinion; vacio no verifica. "
             "Ojo: un verificador poco fiable marca discrepancias constantes, porque es el quien falla.",
    )
    args = parser.parse_args()

    if not args.video.exists():
        print(f"No existe el video: {args.video}")
        return 1

    print(f"1) fotogramas: {args.video.name}")
    # `preparar` ya lee por su cuenta el `t_esperado` que el clip trae escrito al lado (lo escribe
    # `cortar_incidentes.py`). Aqui solo se dice si se va a usar, para que se vea en el informe.
    t_del_clip = t_esperado_del_clip(args.video)
    if args.t_esperado is None and t_del_clip is not None:
        print(f"   el clip trae t_esperado={t_del_clip:.1f}s (escrito al cortarlo)")
    analisis = preparar(args.video, n_gruesos=args.gruesos, n_finos=args.finos, forzar=args.forzar,
                        t_esperado=args.t_esperado)
    for nota in analisis.notas:
        print(f"   - {nota}")
    print(f"   {len(analisis.gruesos)} fotogramas de localizacion, {len(analisis.finos)} para el modelo")

    print("\n2) observacion con el modelo de vision (todos los fotogramas en una peticion)")
    # La cache lleva el video Y el modelo Y la pregunta: cambiar cualquiera de los tres es un analisis
    # distinto. Cachear solo por el video devolveria el resultado del modelo anterior (BUG-023 tiene
    # la version grave de este error: una cache que convirtio un fallo transitorio en permanente).
    clave = cache_vision.clave_de_analisis(
        args.video,
        modelo=args.modelo,
        pregunta=args.pregunta,
        n_finos=len(analisis.finos),
        verificar=args.verificar,
        respaldo=args.respaldo,
    )
    observacion = None if args.forzar else cache_vision.leer(clave)
    if observacion is not None:
        print(f"   REUTILIZADO DE CACHE ({clave}): $0 y 0 s")
        print("   mismo video, mismo modelo y misma pregunta; `--forzar` para repetir la llamada")
    else:
        if not args.respaldo:
            print("   sin modelo de respaldo: si el principal no contesta, se informa del fallo en vez de")
            print("   dejar responder a un modelo que podria inventarse el incidente")
        presupuesto = Presupuesto(max_usd=args.max_usd)
        try:
            observacion = analizar(
                analisis.finos,
                pregunta=args.pregunta,
                modelo=args.modelo,
                modelo_respaldo=args.respaldo or None,
                presupuesto=presupuesto,
                sesion=analisis.clave,
                verificar_con=args.verificar or None,
            )
        except FalloVision as exc:
            # NO se cachea el fallo: la segunda ejecucion lo leeria como bueno (BUG-023).
            print("\n   FALLO DE VISION (no es 'no se encontro nada': el modelo no contesto)")
            print(f"   {exc}")
            return 2
        cache_vision.guardar(clave, observacion)
        print(f"   guardado en cache: {clave}")

    for aviso in observacion.avisos:
        print(f"   aviso: {aviso}")
    print(f"   modelo: {observacion.modelo} | intentos: {observacion.intentos} | {observacion.latencia_s:.1f}s")
    print(f"   tokens: {observacion.tokens_in} in / {observacion.tokens_out} out")
    coste = f"${observacion.coste_usd:.6f}" if observacion.coste_usd is not None else "desconocido (sin precio)"
    print(f"   coste: {coste}")
    print(f"   resumen: {observacion.datos.resumen}")
    if observacion.verificacion:
        v = observacion.verificacion
        estado = {True: "COINCIDEN", False: "DISCREPAN", None: "no comparable"}[observacion.acuerdo]
        print(f"   segunda opinion ({v['modelo']}): contacto={v['contacto']} -> {estado}")
        if observacion.acuerdo is False:
            print("      OJO: los dos modelos no coinciden. El caso NO es concluyente; hay que mirarlo.")
            print(f"      el verificador dice: {v['resumen'][:150]}")

    print("\n3) categoria y precedentes")
    pr = precedentes(observacion.categoria) if observacion.categoria else None
    print(f"   categoria: {etiqueta(observacion.categoria) if observacion.categoria else 'NO DETERMINADA'}")
    if pr and pr.n_decisiones:
        print(f"   {pr.n_decisiones} precedentes reales; articulos: "
              f"{', '.join(a for a, _ in pr.articulos[:3])}")
        print(f"   sanciones aplicadas: {', '.join(f'{s} ({n})' for s, n in pr.sanciones)}")
    sancion = proponer_sancion(observacion, pr)

    print("\n4) expediente")
    datos_carrera = None
    if args.vuelta is not None:
        print(f"\n3-ter) datos de carrera para la vuelta {args.vuelta} (fuente: FastF1, NO el modelo)")
        datos_carrera = _datos_de_carrera(args.vuelta, args.gp, args.year, args.sesion_carrera)
        if datos_carrera:
            print(f"   coches segun la FIA: {', '.join(datos_carrera['coches']) or '?'} "
                  f"({datos_carrera['lugar'] or 'incidente'}, mensaje de la vuelta {datos_carrera['vuelta_mensaje']})")
            if datos_carrera["decision"]:
                print(f"   decision: {datos_carrera['decision'][:90]}")

    reglamento = None
    if args.reglamento:
        print("\n3-bis) reglamento aplicable (cadena RAG del Proyecto 1)")
        reglamento = _consultar_reglamento(observacion)
        if reglamento:
            print(f"   articulos verificados: {reglamento['citas_validas']}")
            if reglamento["citas_invalidas"]:
                print(f"   OJO citas inventadas: {reglamento['citas_invalidas']}")

    expediente = Expediente(
        video=args.video,
        analisis=analisis,
        observacion=observacion,
        precedentes=pr,
        articulos=[a for a, _ in (pr.articulos[:5] if pr else [])],
        sancion_propuesta=sancion,
        reglamento=reglamento,
        datos_carrera=datos_carrera,
        avisos=analisis.notas,
    )
    # Sin `destino`: la tira se escribe en la carpeta de expedientes y `guardar` la copia junto al
    # informe. Con una ruta relativa acababa en la RAIZ del repositorio (paso de verdad).
    expediente.tira = tira_de_fotogramas(
        analisis.finos,
        contacto=observacion.datos.instante_contacto,
        # Los fotogramas que señalan los indicios, en verde: hace visible la diferencia entre
        # "no paso nada" y "paso algo y no veo el golpe". Solo los SUSTENTADOS por un fotograma real.
        senalados=expediente.instantes_senalados(),
    )
    md, js = guardar(expediente)
    print(f"   {md.relative_to(RAIZ)}")
    print(f"   {js.relative_to(RAIZ)}")
    print(f"   {expediente.tira.name} (tira de fotogramas)")
    if not args.sin_pdf:
        # El PDF es el artefacto que se ensena y se firma, asi que sale por defecto. Se genera
        # leyendo el MISMO markdown, para que no puedan divergir.
        pdf = expediente_a_pdf(expediente, destino=md.parent)
        print(f"   {pdf.relative_to(RAIZ)} (PDF, con la tira de fotogramas dentro)")
    print(f"\n   sancion propuesta: {sancion}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
