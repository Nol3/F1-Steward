"""El prior temporal: si se sabe CUANDO ocurrio el incidente, no se busca a ciegas.

Que se protege aqui
-------------------
El clip se corta alrededor de la hora que da la FIA, asi que el incidente esta a una distancia
conocida del inicio. Buscar el pico de movimiento en todo el clip tira ese dato, y lo que gana
entonces no es el incidente.

Medido en el clip real de los McLaren (150 s): el pico global caia en **t=127 s**, un plano **sin
coches**, a **57 s** del incidente; el pico dentro de +/-20 s caia en **t=69 s**, a **1 s**. La ventana
que el sistema elegia **excluia el incidente que el clip contenia**.

Los tests usan series sinteticas para que el caso sea inequivoco: el maximo global esta lejos a
proposito.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.project3_forensic_steward import frames as F  # noqa: E402

# Un pico fuerte LEJOS (un corte de camara) y uno mas flojo donde esta el incidente. Es la forma real
# medida: el corte gana si se busca en todo el clip.
TIEMPOS = [float(t) for t in range(0, 151, 5)]
METRICAS = [10.0] * len(TIEMPOS)
METRICAS[TIEMPOS.index(130.0)] = 90.0  # el corte
METRICAS[TIEMPOS.index(70.0)] = 60.0  # el incidente


def test_sin_prior_gana_el_maximo_global():
    """El comportamiento de siempre: sin dato, se coge el pico mas alto — que aqui es el corte."""
    pico = F._pico_de_movimiento(TIEMPOS, METRICAS, (0.0, 150.0))
    assert pico == 130.0


def test_con_prior_gana_el_pico_de_la_ventana_esperada():
    """Con el instante esperado, el pico se busca ALREDEDOR, y gana el incidente."""
    pico = F._pico_de_movimiento(TIEMPOS, METRICAS, (0.0, 150.0), centro=70.0, margen=20.0)
    assert pico == 70.0, f"con prior deberia elegir 70.0, eligio {pico}"


def test_la_ventana_usa_el_prior():
    """El prior tambien decide el episodio, no solo el pico."""
    sin = F.ventana_incidente(TIEMPOS, METRICAS, duracion=150.0)
    con = F.ventana_incidente(TIEMPOS, METRICAS, duracion=150.0, centro=70.0, margen=20.0)
    assert sin is not None and con is not None
    # El episodio arranca en el pico y se expande: sin prior arranca cerca de 130, con prior cerca de 70.
    assert sin[0] > 100, f"sin prior el episodio deberia empezar cerca del corte, empieza en {sin[0]}"
    assert con[0] < 80, f"con prior deberia empezar cerca del incidente, empieza en {con[0]}"


def test_un_prior_imposible_no_deja_al_sistema_sin_ventana():
    """Si el prior no cae dentro del clip, se busca en todo y se sigue. Quedarse sin ventana es peor
    que buscar a ciegas: el informe se quedaria sin localizacion y sin decir por que."""
    pico = F._pico_de_movimiento(TIEMPOS, METRICAS, (0.0, 150.0), centro=9999.0, margen=15.0)
    assert pico == 130.0, "un prior fuera del clip debe caer al comportamiento sin prior"

    ventana = F.ventana_incidente(TIEMPOS, METRICAS, duracion=150.0, centro=9999.0, margen=15.0)
    assert ventana is not None, "un prior imposible no puede anular la localizacion"


def test_la_clave_de_cache_distingue_el_prior():
    """La regla de siempre: la clave lleva TODO lo que cambia la respuesta.

    Analizar el mismo clip sabiendo cuando ocurrio el incidente y sin saberlo da ventanas distintas.
    Si compartieran entrada de cache, la segunda ejecucion devolveria el resultado de la primera — y
    una de las dos seria falsa con el mismo aspecto de dato verificado.
    """
    video = ROOT / "data" / "incidentes" / "caso_D_singapur_mclaren_v20.mp4"
    if not video.exists():
        import pytest

        pytest.skip("falta el clip de Singapur (no se versiona)")
    sin = F.clave_de_cache(video)
    con = F.clave_de_cache(video, "prior:70.0:15.0")
    assert sin != con, "el prior tiene que cambiar la clave de cache"
    assert F.clave_de_cache(video, "prior:70.0:15.0") == con, "la clave tiene que ser estable"
