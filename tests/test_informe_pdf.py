"""Tests del expediente en PDF (Hito 3.12).

Lo que se protege aqui
----------------------
Que el PDF sea **el mismo informe** que el markdown, no una version parecida. Es el riesgo real de
tener dos formatos: el primero que se olvide de una seccion deja el PDF afirmando algo distinto, y
nadie lo nota porque los dos "se generan solos".

Por eso los tests no comprueban que el PDF existe: comprueban que **dice lo que dice el markdown**.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.project3_forensic_steward import frames as F  # noqa: E402
from src.project3_forensic_steward import vision as V  # noqa: E402
from src.project3_forensic_steward.case_file import (  # noqa: E402
    Expediente,
    tira_de_fotogramas,
)
from src.project3_forensic_steward.informe_pdf import (  # noqa: E402
    expediente_a_pdf,
    markdown_a_flowables,
)


def _expediente(tmp_path, **campos) -> Expediente:
    from PIL import Image

    fotos = []
    for i in range(3):
        ruta = tmp_path / f"f{i}.png"
        Image.new("RGB", (320, 180), (i * 60, 40, 90)).save(ruta)
        fotos.append(F.Fotograma(ruta, i * 0.5, 0.2))

    datos = {
        "resumen": "Choque en la curva 1 entre el 43 y el 10, con restos en pista",
        "contacto": True,
        "instante_contacto": 0.5,
        "coches_implicados": ["43", "10"],
        "indicios": ["restos en pista"],
        "no_determinable": "El angulo de la camara no muestra la zona de contacto",
    }
    datos.update(campos)
    observacion = V.Observacion(
        datos=V.ObservacionEstructurada(**datos),
        categoria="causing_a_collision", modelo="modelo-de-prueba",
        tokens_in=10, tokens_out=20, coste_usd=0.001, intentos=1,
        finish_reason="stop", latencia_s=1.0, estructurado=True,
    )
    analisis = F.Analisis(
        video=tmp_path / "v.mp4", duracion=9.0, ventana=(0.0, 1.0), clave="prueba_pdf", finos=fotos
    )
    tira = tira_de_fotogramas(fotos, destino=tmp_path / "tira.png", contacto=0.5)
    return Expediente(video=tmp_path / "v.mp4", analisis=analisis, observacion=observacion, tira=tira)


def _texto(pdf: Path) -> str:
    pypdf = pytest.importorskip("pypdf")
    lector = pypdf.PdfReader(str(pdf))
    return "\n".join(pagina.extract_text() or "" for pagina in lector.pages)


# ---------------------------------------------------------------------------------------------
# El PDF existe, es valido y trae la prueba
# ---------------------------------------------------------------------------------------------

def test_el_pdf_se_genera_y_es_un_pdf_valido(tmp_path):
    pdf = expediente_a_pdf(_expediente(tmp_path), destino=tmp_path / "exp")
    assert pdf.exists()
    assert pdf.read_bytes()[:5] == b"%PDF-", "la cabecera tiene que ser la de un PDF"


def test_el_pdf_incluye_la_tira_de_fotogramas(tmp_path):
    """Sin la imagen, el PDF pierde la evidencia justo al compartirse: es lo unico que no se puede
    recuperar de un texto.

    Se usa `page.images` y NO un recorrido propio de `/XObject`: reportlab envuelve la imagen en un
    Form XObject, asi que mirar solo el primer nivel de los recursos daria cero imagenes en un PDF que
    si las lleva. (Comprobado: el recorrido manual decia 0 y `page.images` dice 1.)
    """
    expediente = _expediente(tmp_path)
    pdf = expediente_a_pdf(expediente, destino=tmp_path / "exp")

    pypdf = pytest.importorskip("pypdf")
    lector = pypdf.PdfReader(str(pdf))
    imagenes = sum(len(list(pagina.images)) for pagina in lector.pages)
    assert imagenes >= 1, "el expediente en PDF tiene que llevar dentro la tira de fotogramas"


# ---------------------------------------------------------------------------------------------
# El PDF dice lo mismo que el markdown
# ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize(
    "seccion",
    [
        "Qué ha pasado",
        "Categoría",
        "Pruebas",
        "Lo que NO se ha podido determinar",
        "Firma humana",
        "Trazabilidad",
    ],
)
def test_el_pdf_lleva_las_mismas_secciones_que_el_markdown(tmp_path, seccion):
    """La comprobacion que importa: si una seccion falta en el PDF, el PDF afirma menos que el informe
    — y el que lo lea no lo sabra."""
    expediente = _expediente(tmp_path)
    texto_md = expediente.markdown()
    pdf = expediente_a_pdf(expediente, destino=tmp_path / "exp")

    assert seccion in texto_md, f"la seccion {seccion!r} deberia estar en el markdown"
    assert seccion in _texto(pdf), f"la seccion {seccion!r} se ha perdido en el PDF"


def test_los_acentos_sobreviven_al_pdf(tmp_path):
    """Las fuentes estandar de reportlab usan WinAnsi: si un caracter se saliera, el PDF mostraria
    cuadros en vez de letras y el informe seria ilegible en espanol."""
    pdf = expediente_a_pdf(_expediente(tmp_path), destino=tmp_path / "exp")
    texto = _texto(pdf)
    assert "Categoría" in texto
    assert "Duración" in texto or "Qué ha pasado" in texto


def test_el_texto_alternativo_va_como_pie_de_la_imagen(tmp_path):
    """WCAG 1.1.1: en un PDF la imagen tampoco puede quedarse sin descripcion."""
    pdf = expediente_a_pdf(_expediente(tmp_path), destino=tmp_path / "exp")
    texto = _texto(pdf)
    assert "fotogramas" in texto.lower()


# ---------------------------------------------------------------------------------------------
# Robustez del renderizador
# ---------------------------------------------------------------------------------------------

def test_un_caracter_de_marcado_no_rompe_el_pdf(tmp_path):
    """El resumen lo escribe un modelo: puede llevar `&`, `<` o `>`, y el marcado de reportlab es XML.

    Sin escapar, el documento entero falla — justo en el caso mas raro, que es cuando el informe mas
    falta hace.
    """
    expediente = _expediente(tmp_path, resumen="Coche <43> & <10> en la curva: 1 < 2")
    pdf = expediente_a_pdf(expediente, destino=tmp_path / "exp")
    assert pdf.exists()
    texto = _texto(pdf)
    assert "43" in texto and "10" in texto, "el texto tiene que llegar al PDF, escapado pero entero"


def test_el_renderizador_cubre_lo_que_emite_el_markdown(tmp_path):
    """Los elementos que `Expediente.markdown()` produce tienen que tener traduccion.

    Si el markdown empezara a emitir algo nuevo (una cita, una lista numerada) y el renderizador no lo
    supiera, esa parte desapareceria del PDF en silencio.
    """
    md = _expediente(tmp_path).markdown()
    flujo = markdown_a_flowables(md, tmp_path)
    assert flujo, "el markdown tiene que producir contenido"

    tipos = {type(f).__name__ for f in flujo}
    # El expediente emite encabezados, parrafos, listas, tablas e imagen.
    assert "Paragraph" in tipos
    assert "ListFlowable" in tipos, "las vinetas del encabezado (video, duracion...) tienen que salir"
    assert "Table" in tipos, "la tabla de fotogramas tiene que salir"
    assert "Image" in tipos, "la tira de fotogramas tiene que salir"
