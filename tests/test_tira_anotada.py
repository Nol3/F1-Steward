"""Tests de la tira de fotogramas anotada (Hito 3.12, punto D-2).

Que se protege aqui
-------------------
Que la anotacion diga **solo lo que el sistema ha medido**. La tira es la prueba visual del informe,
y una prueba visual que afirma de mas es peor que ninguna: se lee como evidencia.

Por eso hay dos familias de test:
- que la **linea de movimiento** se dibuje a partir del dato medido (`Fotograma.movimiento`), con el
  pico donde toca;
- que **no se invente nada**: nada de recuadros por coche, porque las posiciones no existen.

Sin poder ver la imagen, se comprueba a nivel de pixel: los colores de la anotacion, en las
coordenadas que les corresponden.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.project3_forensic_steward import frames as F  # noqa: E402
from src.project3_forensic_steward.case_file import (  # noqa: E402
    ALTO_BARRA,
    ALTO_CABECERA,
    ALTO_TIRA,
    ANCHO_TIRA,
    tira_de_fotogramas,
)

AZUL = (120, 170, 255)   # barra de movimiento
AMBAR = (255, 200, 90)   # barra del pico
ROJO = (255, 80, 80)     # recuadro del contacto declarado
FONDO = (24, 24, 28)


def _fotos(tmp_path, movimientos: list[float]) -> list[F.Fotograma]:
    from PIL import Image

    fotos = []
    for i, mov in enumerate(movimientos):
        ruta = tmp_path / f"f{i}.png"
        Image.new("RGB", (640, 360), (i * 40, 60, 90)).save(ruta)
        fotos.append(F.Fotograma(ruta, i * 0.7, mov))
    return fotos


def _contar(imagen, color, desde_y: int | None = None) -> int:
    px = imagen.load()
    inicio = desde_y if desde_y is not None else 0
    return sum(
        1
        for y in range(inicio, imagen.size[1])
        for x in range(imagen.size[0])
        if px[x, y] == color
    )


# ---------------------------------------------------------------------------------------------
# La linea de movimiento sale del dato medido
# ---------------------------------------------------------------------------------------------

def test_la_tira_incluye_la_banda_de_movimiento(tmp_path):
    """Sin sitio para la linea, la anotacion se perderia sin que nada avisara."""
    fotos = _fotos(tmp_path, [0.5, 3.0, 42.0, 8.0])
    imagen = tira_de_fotogramas(fotos, contacto=1.4, destino=tmp_path / "t.png")
    from PIL import Image

    with Image.open(imagen) as im:
        assert im.size == (ANCHO_TIRA * 4, ALTO_CABECERA + ALTO_TIRA + ALTO_BARRA)


def test_se_dibujan_barras_de_movimiento(tmp_path):
    fotos = _fotos(tmp_path, [0.5, 3.0, 42.0, 8.0])
    ruta = tira_de_fotogramas(fotos, contacto=1.4, destino=tmp_path / "t.png")
    from PIL import Image

    with Image.open(ruta).convert("RGB") as im:
        barras = _contar(im, AZUL, desde_y=ALTO_CABECERA + ALTO_TIRA) + _contar(
            im, AMBAR, desde_y=ALTO_CABECERA + ALTO_TIRA
        )
    assert barras > 0, "la banda de movimiento esta vacia: no se dibujo ninguna barra"


def test_la_barra_mas_alta_es_la_del_pico_y_se_marca_en_ambar(tmp_path):
    """El pico tiene que ser el MAYOR movimiento de la tira, y estar marcado.

    Se comprueba por el color: la barra del pico se pinta en ambar y el resto en azul. Si el pico se
    calculara mal, la marca señalaria un fotograma que no es el de mas movimiento — y esa marca es
    justo lo que el revisor mira primero.
    """
    fotos = _fotos(tmp_path, [0.5, 3.0, 42.0, 8.0])
    ruta = tira_de_fotogramas(fotos, contacto=1.4, destino=tmp_path / "t.png")
    from PIL import Image

    with Image.open(ruta).convert("RGB") as im:
        banda = ALTO_CABECERA + ALTO_TIRA
        px = im.load()
        # La columna del fotograma #2 (el pico) tiene que tener ambar; la del #3, no.
        def tiene_ambar(indice: int) -> bool:
            for y in range(banda, im.size[1]):
                for x in range(indice * ANCHO_TIRA, (indice + 1) * ANCHO_TIRA):
                    if px[x, y] == AMBAR:
                        return True
            return False

        assert tiene_ambar(2), "el pico (fotograma #2) no esta marcado en ambar"
        assert not tiene_ambar(3), "se marco como pico un fotograma que no lo es"


def test_la_altura_de_la_barra_es_proporcional_al_movimiento(tmp_path):
    """Una barra que no sea proporcional al dato es un dibujo decorativo, no una medicion."""
    fotos = _fotos(tmp_path, [1.0, 40.0])
    ruta = tira_de_fotogramas(fotos, contacto=None, destino=tmp_path / "t.png")
    from PIL import Image

    with Image.open(ruta).convert("RGB") as im:
        banda = ALTO_CABECERA + ALTO_TIRA
        px = im.load()

        def altura(indice: int) -> int:
            alto = 0
            for y in range(banda, im.size[1]):
                if any(
                    px[x, y] in (AZUL, AMBAR)
                    for x in range(indice * ANCHO_TIRA, (indice + 1) * ANCHO_TIRA)
                ):
                    alto += 1
            return alto

        assert altura(1) > altura(0) * 3, (
            f"con movimientos 1.0 y 40.0 la barra alta ({altura(1)}px) tiene que ser muy superior "
            f"a la baja ({altura(0)}px)"
        )


def test_sin_movimiento_no_se_inventan_barras(tmp_path):
    """Si no se midio movimiento (todo a cero), no se dibuja una banda falsa."""
    fotos = _fotos(tmp_path, [0.0, 0.0, 0.0])
    ruta = tira_de_fotogramas(fotos, contacto=None, destino=tmp_path / "t.png")
    from PIL import Image

    with Image.open(ruta).convert("RGB") as im:
        assert _contar(im, AZUL, desde_y=ALTO_CABECERA + ALTO_TIRA) == 0
        assert _contar(im, AMBAR, desde_y=ALTO_CABECERA + ALTO_TIRA) == 0


# ---------------------------------------------------------------------------------------------
# Y lo que NO se anota
# ---------------------------------------------------------------------------------------------

def test_el_contacto_se_sigue_marcando(tmp_path):
    """La anotacion que ya existia no puede perderse al anadir la nueva."""
    fotos = _fotos(tmp_path, [0.5, 42.0, 3.0])
    ruta = tira_de_fotogramas(fotos, contacto=0.7, destino=tmp_path / "t.png")
    from PIL import Image

    with Image.open(ruta).convert("RGB") as im:
        assert _contar(im, ROJO) > 0, "el recuadro del contacto declarado desaparecio"


def test_no_hay_recuadros_por_coche_y_el_codigo_dice_por_que(tmp_path):
    """La decision de NO dibujar recuadros por coche es deliberada, y tiene que quedar escrita.

    Los `coches_implicados` son descripciones de texto, no coordenadas. Pedirselas a un modelo que se
    inventa incidentes daria recuadros fabricados que *parecen* prueba. Si alguien anade esa funcion
    sin leer esto, el test no lo impide — pero el comentario si se encuentra.
    """
    fuente = (ROOT / "src" / "project3_forensic_steward" / "case_file.py").read_text(encoding="utf-8")
    assert "NO se dibujan recuadros sobre los coches" in fuente
    assert "no puede inventarse nada" in fuente


# ---------------------------------------------------------------------------------------------
# Los fotogramas que señalan los indicios
# ---------------------------------------------------------------------------------------------

VERDE = (100, 220, 130)


def test_un_indicio_marca_su_fotograma_en_verde(tmp_path):
    """Es lo que hace visible "paso algo y no veo el golpe": sin la marca, el informe dice que hay
    indicios y obliga a revisar el clip entero para encontrar cuales."""
    fotos = _fotos(tmp_path, [1.0, 20.0, 3.0, 2.0])
    ruta = tira_de_fotogramas(fotos, contacto=None, senalados=[0.7], destino=tmp_path / "t.png")
    from PIL import Image

    with Image.open(ruta).convert("RGB") as im:
        assert _contar(im, VERDE) > 0, "el fotograma señalado por el indicio no se marco"


def test_sin_indicios_no_hay_marca_verde(tmp_path):
    """Una marca que sale siempre deja de significar nada."""
    fotos = _fotos(tmp_path, [1.0, 20.0, 3.0])
    ruta = tira_de_fotogramas(fotos, contacto=None, destino=tmp_path / "t.png")
    from PIL import Image

    with Image.open(ruta).convert("RGB") as im:
        assert _contar(im, VERDE) == 0


def test_el_contacto_manda_sobre_el_indicio(tmp_path):
    """Un fotograma no puede llevar dos recuadros: el contacto es la afirmacion mas fuerte y gana.

    Si ambos se dibujaran, el segundo taparia al primero y el revisor veria el color que quedara
    encima — que seria el verde, es decir, el informe perderia su marca principal.
    """
    fotos = _fotos(tmp_path, [1.0, 20.0, 3.0])
    # El indicio y el contacto apuntan al MISMO fotograma (t=0.7).
    ruta = tira_de_fotogramas(fotos, contacto=0.7, senalados=[0.7], destino=tmp_path / "t.png")
    from PIL import Image

    with Image.open(ruta).convert("RGB") as im:
        assert _contar(im, ROJO) > 0, "el contacto perdio su marca frente al indicio"
        assert _contar(im, VERDE) == 0, "no se puede marcar el mismo fotograma dos veces"


def test_solo_se_marcan_los_indicios_SUSTENTADOS(tmp_path):
    """`instantes_senalados()` solo devuelve los indicios con fotograma detras.

    Un indicio que cita un instante que no se envio no se puede señalar: marcar en la imagen algo que
    no se puede comprobar convertiria la anotacion en una afirmacion sin prueba — justo lo que el
    informe evita en el texto, y no puede permitirse en la imagen.
    """
    from src.project3_forensic_steward import vision as V
    from src.project3_forensic_steward.case_file import Expediente

    fotos = _fotos(tmp_path, [0.0, 0.7, 1.4])
    observacion = V.Observacion(
        datos=V.ObservacionEstructurada(
            resumen="prueba",
            contacto=False,
            indicios=["En t=0.70 hay un coche cruzado", "En t=99.0 algo imposible"],
        ),
        categoria=None, modelo="m", tokens_in=0, tokens_out=0, coste_usd=None,
        intentos=1, finish_reason="stop", latencia_s=0.0, estructurado=True,
    )
    analisis = F.Analisis(video=tmp_path / "v.mp4", duracion=2.0, ventana=(0.0, 1.4),
                          clave="k", finos=fotos)
    expediente = Expediente(video=tmp_path / "v.mp4", analisis=analisis, observacion=observacion)

    senalados = expediente.instantes_senalados()
    assert senalados == pytest.approx([0.70]), (
        f"solo el indicio sustentado (t=0.70) puede señalarse, y salio {senalados}"
    )


@pytest.mark.parametrize("n", [1, 2, 8])
def test_la_tira_aguanta_cualquier_numero_de_fotogramas(tmp_path, n):
    """Un clip largo manda mas fotogramas; la geometria no puede depender de que sean 5."""
    fotos = _fotos(tmp_path, [float(i) for i in range(n)])
    ruta = tira_de_fotogramas(fotos, contacto=0.0, destino=tmp_path / "t.png")
    from PIL import Image

    with Image.open(ruta) as im:
        assert im.size == (ANCHO_TIRA * n, ALTO_CABECERA + ALTO_TIRA + ALTO_BARRA)
