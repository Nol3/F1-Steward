"""Tests del techo de gasto del analisis (Hito 3.8).

El defecto que este fichero existe para que no vuelva
-----------------------------------------------------
El presupuesto se llamaba "techo de gasto" y se comprobaba antes de cada llamada, pero **solo miraba
lo ya gastado**. Una llamada puede producir hasta `max_tokens_salida` tokens de salida, y con un
modelo caro eso solo ya supera el techo. Medido sobre la tabla de precios real: el techo por defecto
($0,05) lo superaba **una sola llamada** con **13 de los 31 modelos**, y con `kimi-k3` lo superaba
**4,8 veces** ($0,24).

Un control que se comprueba antes de la llamada pero no cuenta lo que esa llamada PUEDE costar no
acota nada: es un registro de lo gastado con nombre de techo. Es la misma familia que BUG-001 (una
respuesta vacia leida como "no hay nada") — **un mecanismo que parece hacer lo que dice y no lo hace**.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.common.llm import PRICING_PER_MTOK, estimate_cost_usd  # noqa: E402
from src.project3_forensic_steward.vision import (  # noqa: E402
    TOKENS_ENTRADA_ESTIMADOS,
    Presupuesto,
)

TECHO = 0.05


# ---------------------------------------------------------------------------------------------
# El test de regresion: ningun modelo puede superar el techo en una sola llamada
# ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("modelo", sorted(PRICING_PER_MTOK))
def test_ninguna_llamada_puede_superar_el_techo(modelo):
    """Recorre TODA la tabla de precios, no un modelo de ejemplo.

    Parametrizado a proposito: si manana se anade un modelo mas caro, aparece como un caso nuevo que
    falla, en vez de colarse por no estar en la lista de ejemplos.
    """
    presupuesto = Presupuesto(max_usd=TECHO)
    limite = min(presupuesto.max_tokens_salida, presupuesto.tokens_asequibles(modelo))
    peor = estimate_cost_usd(modelo, TOKENS_ENTRADA_ESTIMADOS, limite) or 0.0
    assert peor <= TECHO, (
        f"{modelo}: una sola llamada costaria ${peor:.4f}, por encima del techo de ${TECHO}"
    )


def test_el_techo_lo_superaba_una_sola_llamada_antes_del_arreglo():
    """El defecto, escrito como test para que quede claro QUE se arreglo.

    Sin recortar el limite de tokens, `kimi-k3` gastaba en una llamada mas de lo que el techo
    permitia en total.
    """
    caro = max(PRICING_PER_MTOK, key=lambda m: PRICING_PER_MTOK[m]["output"])
    sin_recorte = estimate_cost_usd(caro, TOKENS_ENTRADA_ESTIMADOS, Presupuesto().max_tokens_salida)
    assert sin_recorte is not None and sin_recorte > TECHO, (
        "si esto deja de cumplirse, el modelo mas caro ya no supera el techo y este test sobra"
    )


# ---------------------------------------------------------------------------------------------
# Las dos piezas del arreglo
# ---------------------------------------------------------------------------------------------

def test_el_limite_de_tokens_se_deriva_del_dinero_que_queda():
    """El presupuesto de tokens y el de dinero no pueden ser numeros independientes.

    Sin esta ligadura, subir `max_tokens_salida` (o cambiar a un modelo mas caro) dispara el coste
    sin que el techo se entere.
    """
    barato = Presupuesto(max_usd=TECHO)
    caro = Presupuesto(max_usd=TECHO)
    modelo_barato = min(PRICING_PER_MTOK, key=lambda m: PRICING_PER_MTOK[m]["output"])
    modelo_caro = max(PRICING_PER_MTOK, key=lambda m: PRICING_PER_MTOK[m]["output"])

    assert caro.tokens_asequibles(modelo_caro) < barato.tokens_asequibles(modelo_barato), (
        "con el mismo dinero, un modelo mas caro tiene que permitir menos tokens"
    )


def test_el_limite_tambien_cuenta_la_entrada():
    """Los fotogramas se envian igual: contar solo la salida dejaria el total por encima del techo.

    Es el mismo error que esta funcion corrige, asi que no puede cometerlo ella.
    """
    modelo = max(PRICING_PER_MTOK, key=lambda m: PRICING_PER_MTOK[m]["output"])
    presupuesto = Presupuesto(max_usd=TECHO)
    limite = presupuesto.tokens_asequibles(modelo)

    # Con ese limite, la ENTRADA mas la salida tienen que caber en el techo.
    assert estimate_cost_usd(modelo, TOKENS_ENTRADA_ESTIMADOS, limite) <= TECHO


def test_sin_dinero_no_hay_tokens():
    presupuesto = Presupuesto(max_usd=TECHO, gastado_usd=TECHO)
    assert presupuesto.tokens_asequibles("kimi-k3") == 0


def test_un_modelo_sin_precio_no_se_acota_por_dinero_pero_se_dice():
    """Sin precio no se puede calcular el peor caso: se deja el presupuesto de tokens y el coste
    queda como DESCONOCIDO, no como cero (mismo criterio que `estimate_cost_usd`)."""
    presupuesto = Presupuesto()
    assert presupuesto.tokens_asequibles("modelo-que-no-existe") == presupuesto.max_tokens_salida
    assert estimate_cost_usd("modelo-que-no-existe", 100, 100) is None


# ---------------------------------------------------------------------------------------------
# `agotado()`: el peor caso tiene que entrar en la cuenta
# ---------------------------------------------------------------------------------------------

def test_agotado_tiene_en_cuenta_el_peor_caso_de_la_siguiente_llamada():
    presupuesto = Presupuesto(max_usd=TECHO)
    assert presupuesto.agotado() is None, "sin peor caso declarado, hay margen"
    motivo = presupuesto.agotado(coste_peor_caso=0.10)
    assert motivo is not None
    assert "por encima del techo" in motivo


def test_agotado_avisa_del_motivo_y_no_solo_que_no_se_puede():
    """Un presupuesto que dice "no" sin decir cuanto hace imposible entender por que."""
    motivo = Presupuesto(max_usd=TECHO).agotado(coste_peor_caso=0.09)
    assert motivo is not None
    assert "0.09" in motivo or "0.0900" in motivo, "el motivo tiene que traer la cifra"


def test_se_respeta_el_maximo_de_llamadas():
    presupuesto = Presupuesto(max_llamadas=2, llamadas=2)
    motivo = presupuesto.agotado()
    assert motivo is not None and "2 llamadas" in motivo


def test_lo_ya_gastado_cuenta():
    presupuesto = Presupuesto(max_usd=TECHO, gastado_usd=0.04)
    assert presupuesto.agotado(coste_peor_caso=0.02) is not None, "0.04 + 0.02 pasa el techo"
    assert presupuesto.agotado(coste_peor_caso=0.001) is None, "0.04 + 0.001 cabe"
