"""Tests del catalogo de figuras del reglamento (Hito D-5, fase 1).

Que se protege aqui
-------------------
Dos cosas que se dieron por ciertas sin comprobarlas y que ahora quedan fijadas:

1. **Que hay 13 figuras.** El roadmap lo afirmaba y la extraccion que lo respaldaba solo habia
   guardado 5, sin script que la reprodujera. El numero tiene que regenerarse, no citarse.
2. **Que el texto del reglamento SI cita los dibujos**, y que el fragmento guardado contiene la cita.
   Ese mapa es lo que sustituye a la descripcion por modelo: si el fragmento no contuviera la
   referencia, el indice devolveria contexto que no habla del dibujo.

Se saltan si no estan los PDFs: el reglamento son ficheros con derechos de autor que **no se
versionan** (`data/fia_regulations/**/*.pdf` esta en .gitignore). Un test que falla por un dato que no
se puede commitear acaba desactivado.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

REGLAMENTO = ROOT / "data" / "fia_regulations" / "2026"
SALIDA = ROOT / "data" / "outputs" / "pdf_images"

pytest.importorskip("pymupdf", reason="hace falta pymupdf para leer los PDFs")

if not REGLAMENTO.exists() or not list(REGLAMENTO.glob("*.pdf")):
    pytest.skip("sin los PDFs del reglamento (no versionados): no se puede catalogar", allow_module_level=True)

from extraer_figuras_reglamento import (  # noqa: E402
    MIN_ALTO,
    MIN_ANCHO,
    _catalogo,
    mapa_dibujo_articulo,
)


@pytest.fixture(scope="module")
def catalogo():
    candidatas, hashes = _catalogo()
    return candidatas, hashes


@pytest.fixture(scope="module")
def mapa():
    return mapa_dibujo_articulo()


# ---------------------------------------------------------------------------------------------
# El numero de figuras
# ---------------------------------------------------------------------------------------------

def test_hay_exactamente_trece_figuras(catalogo):
    """El numero que el roadmap afirmaba, ahora regenerable.

    Si el reglamento se actualiza de edicion y salen 14, este test falla y alguien tiene que mirarlo —
    que es justo lo que no paso la primera vez, cuando la extraccion dejo 5 y nadie lo noto.
    """
    candidatas, _ = catalogo
    grandes = [c for c in candidatas if c["ancho"] >= MIN_ANCHO and c["alto"] >= MIN_ALTO]
    distintas = {c["huella"] for c in grandes}
    assert len(distintas) == 13, (
        f"se esperaban 13 figuras y hay {len(distintas)}. Si el reglamento cambio de edicion, "
        f"hay que actualizar el numero; si no, algo se rompio en el catalogo."
    )


def test_la_inmensa_mayoria_de_imagenes_son_adornos_repetidos(catalogo):
    """Es lo que justifica el filtro por tamano: sin el, el catalogo serian miles de adornos."""
    candidatas, hashes = catalogo
    repetidas = sum(1 for c in candidatas if hashes[c["huella"]] > 1)
    assert repetidas > len(candidatas) * 0.9, (
        f"solo {repetidas} de {len(candidatas)} estan repetidas: si dejan de ser adornos, el filtro "
        f"por tamano deja de tener sentido"
    )


def test_todas_las_figuras_estan_en_la_seccion_tecnica(catalogo):
    """Los planos son del reglamento tecnico. Si aparecieran en otra seccion, el catalogo mezclaria
    documentos con propositos distintos."""
    candidatas, _ = catalogo
    grandes = [c for c in candidatas if c["ancho"] >= MIN_ANCHO and c["alto"] >= MIN_ALTO]
    secciones = {c["seccion"] for c in grandes}
    assert secciones == {"C"}, f"secciones con figuras: {secciones}"


# ---------------------------------------------------------------------------------------------
# El mapa dibujo -> texto que lo cita
# ---------------------------------------------------------------------------------------------

def test_el_texto_cita_diez_dibujos(mapa):
    """10 de los 13. Los otros 3 no se pueden vincular a ningun articulo y por eso NO se indexan."""
    assert sorted(mapa) == list(range(1, 11)), f"dibujos citados por el texto: {sorted(mapa)}"


def test_cada_fragmento_contiene_la_cita(mapa):
    """La invariante que hace util el mapa: el fragmento tiene que HABLAR del dibujo.

    Se guarda una ventana alrededor de la referencia y no el parrafo entero precisamente por esto: los
    parrafos del reglamento son largos y el de "Drawing 6" empezaba hablando de "Co-Processing", a
    cientos de caracteres de la cita. Un fragmento sin la cita seria contexto que no menciona el
    dibujo, y el indice devolveria ruido.
    """
    fallos = []
    for numero, fragmentos in mapa.items():
        for fragmento in fragmentos:
            if f"drawing {numero}" not in fragmento.lower():
                fallos.append(numero)
    assert not fallos, f"fragmentos guardados que NO contienen su cita: {sorted(set(fallos))}"


def test_el_reglamento_define_terminos_apuntando_al_dibujo(mapa):
    """La razon de que los planos sean normativos: el reglamento los usa para DEFINIR.

    `"Journal Bearing Diameter": (Appendix C3, Drawing 7) ...` no es una ilustracion de apoyo: es la
    definicion. Sin el dibujo, la definicion esta incompleta — y por eso el mapa tiene valor.
    """
    texto_d7 = " ".join(mapa[7])
    assert "Journal Bearing Diameter" in texto_d7, (
        "el texto que cita el Drawing 7 deberia contener la definicion de Journal Bearing Diameter"
    )
    texto_d6 = " ".join(mapa[6])
    assert "Deck Height" in texto_d6 or "Top Deck" in texto_d6


def test_el_mapa_esta_guardado_y_es_json_valido():
    """El artefacto que consumira el indice tiene que existir y poder leerse."""
    fichero = SALIDA / "mapa_dibujo_articulo.json"
    if not fichero.exists():
        pytest.skip("el mapa no esta generado: ejecuta `extraer_figuras_reglamento.py`")
    datos = json.loads(fichero.read_text(encoding="utf-8"))
    assert datos, "el mapa esta vacio"
    assert all(isinstance(k, str) for k in datos), "las claves tienen que ser serializables en JSON"
