"""El expediente en PDF: el artefacto que se enseña (Hito 3.12).

Por que renderiza el MARKDOWN y no reconstruye el informe
---------------------------------------------------------
La tentacion es construir el PDF desde el dataclass, campo a campo. Seria un error: el markdown y el
PDF pasarian a ser dos descripciones del mismo informe, y la primera vez que alguien anadiera una
seccion a una sola de las dos, dejarian de coincidir sin que nada avisara. Aqui el markdown es la
unica fuente y el PDF es su render: **no pueden divergir porque el PDF se genera leyendolo**.

Un PDF tampoco es un capricho. Un `.md` se lee en un editor; un expediente se ensena, se firma y se
adjunta a un correo. Y lleva la tira de fotogramas dentro, que es la prueba del informe: si el PDF no
la incluye, el informe pierde su evidencia al compartirse.

    from src.project3_forensic_steward.informe_pdf import expediente_a_pdf
    expediente_a_pdf(expediente, destino=Path("data/outputs/expedientes/<clave>"))
"""

from __future__ import annotations

import re
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image,
    ListFlowable,
    ListItem,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ANCHO_UTIL = A4[0] - 4 * cm  # margenes de 2 cm por lado

# Las fuentes estandar de reportlab usan WinAnsiEncoding, que cubre los acentos del espanol, la
# raya (—) y las comillas tipograficas. Se comprueba en los tests con el texto real del expediente:
# si algun caracter se saliera, el PDF saldria con cuadros en vez de letras.
_HOJA = getSampleStyleSheet()
ESTILOS = {
    "h1": ParagraphStyle("h1", parent=_HOJA["Title"], fontSize=17, spaceAfter=10, textColor=colors.HexColor("#111111")),
    "h2": ParagraphStyle("h2", parent=_HOJA["Heading2"], fontSize=12.5, spaceBefore=14, spaceAfter=6,
                         textColor=colors.HexColor("#1a1a1a")),
    "p": ParagraphStyle("p", parent=_HOJA["BodyText"], fontSize=9.5, leading=13, spaceAfter=6),
    "bullet": ParagraphStyle("bullet", parent=_HOJA["BodyText"], fontSize=9.5, leading=13),
    "celda": ParagraphStyle("celda", parent=_HOJA["BodyText"], fontSize=8.5, leading=11),
    "pie": ParagraphStyle("pie", parent=_HOJA["BodyText"], fontSize=7.5, leading=10,
                          textColor=colors.HexColor("#666666")),
}


def _escapar(texto: str) -> str:
    """El marcado de reportlab es XML: un `&` o un `<` sueltos rompen el documento entero.

    Importa de verdad aqui: los resumenes del modelo llevan a veces "<" o "&", y sin escapar el
    expediente no se generaria — justo cuando el caso es mas raro.
    """
    return texto.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _inline(texto: str) -> str:
    """Convierte el marcado en linea del markdown a marcado de reportlab."""
    salida = _escapar(texto)
    salida = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", salida)
    salida = re.sub(r"`([^`]+)`", r'<font face="Courier" size="8.5">\1</font>', salida)
    # Los enlaces se quedan con su texto: en un PDF el destino no es clicable de forma fiable.
    salida = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", salida)
    return salida


def _tabla(filas: list[list[str]]) -> Table:
    datos = [[Paragraph(_inline(c), ESTILOS["celda"]) for c in fila] for fila in filas]
    tabla = Table(datos, hAlign="LEFT", repeatRows=1)
    tabla.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eceff3")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c8ccd2")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return tabla


def _imagen(ruta: Path, alt: str, alternativas: list[Path] | None = None) -> list:
    """La tira de fotogramas, escalada al ancho util. El `alt` va como pie: sin el, la prueba del
    informe se queda sin descripcion en un PDF (WCAG 1.1.1).

    `alternativas` existe por un fallo real: la ruta del markdown es relativa a la carpeta del
    expediente, pero la tira puede estar todavia en su ubicacion original. Sin esta salida, el PDF
    sustituia la prueba por un "[falta la imagen]" EN SILENCIO — el informe seguia generandose, con
    menos evidencia y el mismo aspecto.
    """
    if not ruta.exists() and alternativas:
        for candidata in alternativas:
            if candidata.exists():
                ruta = candidata
                break
    if not ruta.exists():
        return [Paragraph(f"<i>[falta la imagen: {_escapar(alt)}]</i>", ESTILOS["p"])]
    from PIL import Image as PILImage

    with PILImage.open(ruta) as im:
        ancho, alto = im.size
    escala = min(1.0, ANCHO_UTIL / ancho)
    return [
        Image(str(ruta), width=ancho * escala, height=alto * escala),
        Spacer(1, 3),
        Paragraph(_escapar(alt), ESTILOS["pie"]),
    ]


def markdown_a_flowables(texto: str, base: Path, alternativas: list[Path] | None = None) -> list:
    """Renderiza el markdown del expediente. Cubre exactamente lo que `Expediente.markdown()` emite.

    `base` es la carpeta del expediente (a donde apuntan las rutas relativas del markdown) y
    `alternativas` son rutas donde buscar una imagen que no este ahi todavia.
    """
    flujo: list = []
    lineas = texto.replace("\r\n", "\n").split("\n")
    i = 0
    while i < len(lineas):
        linea = lineas[i]
        desnuda = linea.strip()

        if not desnuda:
            i += 1
            continue

        if desnuda.startswith("# "):
            flujo.append(Paragraph(_inline(desnuda[2:]), ESTILOS["h1"]))
            i += 1
            continue

        if desnuda.startswith("## "):
            flujo.append(Paragraph(_inline(desnuda[3:]), ESTILOS["h2"]))
            i += 1
            continue

        # Imagen: `![alt](ruta)`
        m = re.match(r"!\[(.*?)\]\(([^)]+)\)", desnuda)
        if m:
            flujo.extend(_imagen(base / m.group(2), m.group(1), alternativas))
            i += 1
            continue

        # Tabla: filas consecutivas que empiezan por `|`
        if desnuda.startswith("|"):
            filas: list[list[str]] = []
            while i < len(lineas) and lineas[i].strip().startswith("|"):
                crudas = [c.strip() for c in lineas[i].strip().strip("|").split("|")]
                # La fila de separacion `|---|---|` no es una fila de datos.
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in crudas):
                    filas.append(crudas)
                i += 1
            if filas:
                flujo.append(Spacer(1, 4))
                flujo.append(_tabla(filas))
                flujo.append(Spacer(1, 8))
            continue

        # Lista de vinetas
        if desnuda.startswith("- "):
            items = []
            while i < len(lineas) and lineas[i].strip().startswith("- "):
                items.append(ListItem(Paragraph(_inline(lineas[i].strip()[2:]), ESTILOS["bullet"])))
                i += 1
            flujo.append(ListFlowable(items, bulletType="bullet", start="•", leftIndent=12))
            flujo.append(Spacer(1, 6))
            continue

        # Parrafo normal
        flujo.append(Paragraph(_inline(desnuda), ESTILOS["p"]))
        i += 1

    return flujo


def expediente_a_pdf(expediente, destino: Path | None = None) -> Path:
    """Genera el PDF leyendo el MISMO markdown que el informe. Devuelve la ruta del PDF."""
    from src.project3_forensic_steward.case_file import EXPEDIENTES

    carpeta = Path(destino) if destino else (EXPEDIENTES / expediente.analisis.clave)
    carpeta.mkdir(parents=True, exist_ok=True)
    salida = carpeta / "expediente.pdf"

    doc = SimpleDocTemplate(
        str(salida),
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
        title=f"Expediente {expediente.analisis.clave}",
        author="F1 LLM Lab — Steward forense (apoyo al triaje, no sustituye a los comisarios)",
        subject="Analisis de incidente con evidencia visual y limites declarados",
        lang="es",
        displayDocTitle=True,
    )

    def _pie(pdf, _doc):
        # En cada pagina: que esto es apoyo y quien lo genera. Un expediente que se separa de su
        # contexto se convierte en una acusacion sin autor.
        pdf.saveState()
        pdf.setFont("Helvetica", 7)
        pdf.setFillColor(colors.HexColor("#777777"))
        pdf.drawString(
            2 * cm, 1.2 * cm,
            "Expediente generado por F1 LLM Lab — apoyo al triaje. No sustituye a los comisarios.",
        )
        pdf.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"pagina {pdf.getPageNumber()}")
        pdf.restoreState()

    # La tira se copia a la carpeta del expediente (con la misma guarda de BUG-033: si ya esta ahi,
    # copiarla lanzaria SameFileError). Asi el PDF y su imagen viajan juntos y el informe se puede
    # compartir sin que la evidencia se quede por el camino.
    alternativas: list[Path] = []
    if expediente.tira:
        origen = Path(expediente.tira).resolve()
        alternativas.append(origen)
        final = (carpeta / origen.name).resolve()
        if origen != final:
            import shutil

            shutil.copy2(origen, final)

    flujo = markdown_a_flowables(expediente.markdown(), carpeta, alternativas)
    doc.build(flujo, onFirstPage=_pie, onLaterPages=_pie)
    return salida
