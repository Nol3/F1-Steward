"""La taxonomia tiene que reconocer el espanol, no solo el ingles oficial (BUG-042).

Que se protege aqui
-------------------
La taxonomia declara en su propio codigo "vocabulario en los DOS idiomas: el modelo de vision responde
en espanol". Medido sobre 45 decisiones reales con la entrada que el sistema recibe de verdad, acertaba
**4 de 45 (9 %)**: solo `causing_a_collision` tenia alias en espanol, y las otras ocho categorias
reconocian unicamente el ingles de los documentos oficiales.

**Por que el ingles no basta como prueba.** El `fact` oficial contiene los terminos de la taxonomia
("Car 10 allegedly causing a collision"), asi que clasificarlo mide que las palabras coinciden, no que
el sistema reconozca un incidente. La entrada real es una descripcion fisica en espanol.

Este test fija una descripcion en espanol por categoria. No es exhaustivo: es la red que impide que una
categoria vuelva a quedarse solo con el ingles.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.project3_forensic_steward import taxonomy as T  # noqa: E402

# Una descripcion fisica por categoria, en espanol, SIN el termino legal. Es lo que escribe un modelo
# de vision: que se ve, no como se tipifica.
DESCRIPCIONES = {
    "causing_a_collision": "El coche 10 y el coche 27 se tocaron las ruedas en la curva 3.",
    "unsafe_release": "El coche 18 salio de boxes y se incorporo a la trayectoria del coche 14.",
    "pit_lane_speeding": "El coche circula por el carril de boxes a 96,3 km/h.",
    "leaving_track_gaining_advantage": "El coche 27 se salio de la pista y volvio a incorporarse.",
    "ignoring_blue_flags": "Se mostraron varias banderas azules al coche 14.",
    "impeding": "El coche 10 se interpuso en la trayectoria del coche 18 y dificulto su avance.",
    "red_flag_compliance": "El coche 3 no respeto la bandera roja.",
    "overtaking_under_yellow": "Un monoplaza adelanta a otro mientras se muestran banderas amarillas.",
    "pu_elements": "Se sustituyeron elementos de la unidad de potencia del coche.",
    "deleted_lap_times": "Le anularon los tiempos de vuelta por limites de pista.",
}


@pytest.mark.parametrize("categoria,descripcion", sorted(DESCRIPCIONES.items()))
def test_una_descripcion_en_espanol_clasifica_su_categoria(categoria, descripcion):
    """Cada categoria tiene que reconocerse desde su descripcion fisica en espanol.

    Antes del arreglo, ocho de las diez devolvian `[]`: la descripcion era correcta y el alias no
    casaba. Un `[]` aqui significa que esa infraccion **no se detectaria nunca** con la entrada real.
    """
    categorias = [c for c, _ in T.clasificar(descripcion)]
    assert categoria in categorias, (
        f"la descripcion en espanol de {categoria!r} no se reconoce: {categorias or '[]'}\n"
        f"  descripcion: {descripcion!r}"
    )


def test_la_inflexion_del_verbo_no_cambia_el_resultado():
    """BUG-042: el alias pedia `toc[oó] (las )?rueda` (singular) y la descripcion real decia
    "se TOCARON las ruedas". Una sola forma verbal no cubre el idioma."""
    for frase in ("se tocaron las ruedas", "se toco la rueda", "se tocan las ruedas"):
        assert "causing_a_collision" in [c for c, _ in T.clasificar(frase)], f"falla con {frase!r}"


def test_la_negacion_sigue_ganando_al_alias_positivo():
    """El motivo por el que `contacto` estaba excluido ya no aplica (`NEGACION` borra el tramo negado
    ANTES de clasificar). Pero el orden tiene que seguir siendo ese: si se rompe, una descripcion que
    dice que NO hubo contacto se clasificaria como colision — que es contradecirse."""
    for frase in ("sin que se aprecie contacto entre los coches",
                  "no se observa ninguna colision",
                  "no hay contacto"):
        assert T.clasificar(frase) == [], f"{frase!r} no deberia clasificar nada"


def test_el_ingles_oficial_sigue_funcionando():
    """Completar el espanol no puede romper el ingles, que es la entrada del corpus oficial."""
    assert "causing_a_collision" in [c for c, _ in T.clasificar("Causing a collision at Turn 1")]
    assert "unsafe_release" in [c for c, _ in T.clasificar("Unsafe release from the pit lane")]
    assert "pit_lane_speeding" in [c for c, _ in T.clasificar("Pit lane speeding")]
