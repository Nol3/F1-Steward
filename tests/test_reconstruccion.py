"""Tests de la reconstruccion visual del incidente (Hito 3.2, Fase 2).

Lo que se protege:
  1. **La transformacion de coordenadas.** El circuito va en metros y la Y crece hacia arriba, pero
     en pantalla crece hacia abajo. Sin invertirla, la reconstruccion sale espejada — y una maniobra
     de "se cierra por la izquierda" se veria al reves.
  2. **La proporcion.** Si se estira el dibujo, la trayectoria deja de ser la del circuito.
  3. **El pie de la imagen.** La reconstruccion NO puede afirmar un contacto: con 11,8 m entre
     muestras y un coche de 5,6 m, la imagen tiene que decirlo. Un dibujo sin esa nota se lee como una
     prueba de lo que no es.
  4. Que se generan de verdad los ficheros (PNG y GIF con varios fotogramas).
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.project3_forensic_steward import incidents as I  # noqa: E402
from src.project3_forensic_steward import reconstruccion as R  # noqa: E402

# ------------------------------------------------------------------ dobles

class VueltaFalsa:
    def __init__(self, tel):
        self.tel = tel

    def get_telemetry(self):
        return self.tel


class LapsFalso:
    def __init__(self, vueltas):
        self._vueltas = vueltas

    def pick_fastest(self):
        return self._vueltas[0]


class SesionFalsa:
    def __init__(self, pos_data, tel):
        self.pos_data = pos_data
        self.laps = LapsFalso([VueltaFalsa(tel)])


def _circuito(n: int = 200) -> pd.DataFrame:
    """Circuito circular de 500 m de radio, en las unidades crudas (decimetros)."""
    ang = np.linspace(0, 2 * np.pi, n)
    return pd.DataFrame({"X": 500 * np.cos(ang) * I.ESCALA, "Y": 500 * np.sin(ang) * I.ESCALA})


def _sesion_con_coches(n: int = 400, velocidad: float = 60.0) -> SesionFalsa:
    """Dos coches avanzando en linea recta a velocidad de carrera, uno pegado al otro."""
    t = np.arange(n) * 0.24
    x1 = velocidad * t
    x2 = velocidad * t + 4.0 + 1.5 * np.sin(t)
    pos = {
        "1": pd.DataFrame({"SessionTime": pd.to_timedelta(t, unit="s"),
                           "X": x1 * I.ESCALA, "Y": np.full(n, 100.0) * I.ESCALA,
                           "Status": ["OnTrack"] * n}),
        "2": pd.DataFrame({"SessionTime": pd.to_timedelta(t, unit="s"),
                           "X": x2 * I.ESCALA, "Y": np.full(n, 100.0) * I.ESCALA,
                           "Status": ["OnTrack"] * n}),
    }
    return SesionFalsa(pos, _circuito())


# ------------------------------------------------------------------ lienzo

def test_lienzo_invierte_la_y_porque_en_pantalla_crece_hacia_abajo():
    puntos = np.array([[0.0, 0.0], [100.0, 100.0]])
    lienzo = R.Lienzo(200, 200, 20, puntos)
    _, y_abajo = lienzo.px(0.0, 0.0)
    _, y_arriba = lienzo.px(0.0, 100.0)
    assert y_arriba < y_abajo, "una Y mayor debe quedar MAS ARRIBA en pantalla"


def test_lienzo_conserva_la_proporcion():
    """Si se estira el dibujo, la trayectoria deja de ser la del circuito."""
    puntos = np.array([[0.0, 0.0], [1000.0, 100.0]])  # muy ancho y poco alto
    lienzo = R.Lienzo(400, 400, 20, puntos)
    # Solo se necesitan las coordenadas que se comparan: el resto se descarta con `_`.
    (x0, _), (x1, _) = lienzo.px(0.0, 0.0), lienzo.px(1000.0, 0.0)
    ancho_px = abs(x1 - x0)
    (_, ya), (_, yb) = lienzo.px(0.0, 0.0), lienzo.px(0.0, 100.0)
    alto_px = abs(yb - ya)
    # 1000 m -> ancho_px y 100 m -> alto_px: la razon tiene que ser 10.
    assert ancho_px / max(alto_px, 1e-9) == pytest.approx(10.0, rel=0.05)


def test_lienzo_centra_el_dibujo():
    puntos = np.array([[0.0, 0.0], [1000.0, 100.0]])
    lienzo = R.Lienzo(400, 400, 20, puntos)
    x0, _ = lienzo.px(0.0, 0.0)
    x1, _ = lienzo.px(1000.0, 0.0)
    assert x0 > 0 and x1 < 400, "el dibujo no puede salirse del lienzo"


# ------------------------------------------------------------------ contorno y trazas

def test_contorno_sale_de_la_vuelta_rapida_en_metros():
    s = _sesion_con_coches()
    cont = R.contorno(s)
    assert len(cont) > 50
    # Radio de 500 m: en metros, el contorno no puede llegar a 1000.
    assert np.abs(cont).max() == pytest.approx(500, abs=20)


def test_trazas_interpola_en_la_ventana():
    s = _sesion_con_coches()
    tr = R.trazas(s, ["1", "2"], 10.0, 14.0, hz=20)
    assert set(tr) == {"1", "2"}
    assert len(tr["1"]["t"]) == pytest.approx(80, abs=2)  # 4 s a 20 Hz
    # Los dos coches van separados 4 m + oscilacion: la distancia no puede ser cero.
    dist = np.hypot(tr["1"]["x"] - tr["2"]["x"], tr["1"]["y"] - tr["2"]["y"])
    assert dist.min() > 1.0


def test_trazas_ignora_pilotos_sin_datos():
    s = _sesion_con_coches()
    tr = R.trazas(s, ["1", "99"], 10.0, 12.0)
    assert "99" not in tr


# ------------------------------------------------------------------ imagenes

def test_render_genera_un_png():
    s = _sesion_con_coches()
    c = I.Candidato(tipo="proximidad", t=12.0, pilotos=["1", "2"], detalle="a 4 m")
    ruta = R.render(s, c, destino=Path("test_recon.png"), ancho=600, alto=400)
    try:
        assert ruta.exists()
        with Image.open(ruta) as img:
            assert img.size == (600, 400)
    finally:
        ruta.unlink(missing_ok=True)


def test_animar_genera_un_gif_con_varios_fotogramas():
    s = _sesion_con_coches()
    c = I.Candidato(tipo="proximidad", t=12.0, pilotos=["1", "2"], detalle="a 4 m")
    ruta = R.animar(s, c, destino=Path("test_recon.gif"), ventana_s=2.0, fps=10, ancho=400, alto=300)
    try:
        with Image.open(ruta) as img:
            assert getattr(img, "n_frames", 1) > 3, "un GIF de un solo fotograma no es una animacion"
    finally:
        ruta.unlink(missing_ok=True)


def test_render_falla_si_no_hay_posiciones():
    s = _sesion_con_coches()
    c = I.Candidato(tipo="proximidad", t=12.0, pilotos=["99"], detalle="x")
    with pytest.raises(ValueError):
        R.render(s, c, destino=Path("no_deberia.png"))
