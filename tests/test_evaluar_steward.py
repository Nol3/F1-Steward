"""Tests de la logica de evaluacion del Steward (Hito 3.10).

Lo que se protege aqui
----------------------
No que el modelo acierte, sino que **la medicion mida lo que dice medir**. Es facil escribir una
evaluacion que se felicite a si misma: contar como fallo un "no concluyente" que era correcto, o
evaluar la categoria en un caso donde la FIA nunca dio una. Los tests fijan esas reglas.

Son rapidos y sin red: la observacion se construye a mano, sin llamar a ningun modelo.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from evaluar_steward import comparar, veredicto  # noqa: E402

from src.project3_forensic_steward.vision import Observacion, ObservacionEstructurada  # noqa: E402


def _obs(**campos) -> Observacion:
    """Observacion con lo minimo; el resto por defecto, para que el test diga solo lo que importa."""
    datos = ObservacionEstructurada(**campos)
    return Observacion(
        datos=datos, categoria=campos.pop("categoria", None), modelo="m",
        tokens_in=0, tokens_out=0, coste_usd=None, intentos=1,
        finish_reason="stop", latencia_s=0.0, estructurado=True,
    )


def _obs_cat(categoria: str | None, **campos) -> Observacion:
    datos = ObservacionEstructurada(**campos)
    return Observacion(
        datos=datos, categoria=categoria, modelo="m",
        tokens_in=0, tokens_out=0, coste_usd=None, intentos=1,
        finish_reason="stop", latencia_s=0.0, estructurado=True,
    )


CASO_A = {"caso": "A", "incidente": True, "categoria": "causing_a_collision", "coches": ["1", "10", "43"]}
CASO_C = {"caso": "C", "incidente": False, "categoria": None, "coches": []}


# ---------------------------------------------------------------------------------------------
# El veredicto: "no paso nada" != "paso algo y no veo el golpe" (BUG-008)
# ---------------------------------------------------------------------------------------------

def test_un_contacto_es_un_incidente():
    assert veredicto(_obs(contacto=True)) == "incidente"


def test_los_indicios_cuentan_como_incidente_aunque_no_se_vea_el_golpe():
    """BUG-008: el sistema distinguio "no paso nada" de "paso algo y no veo el golpe".

    Esa distincion es un ACIERTO del sistema. Si aqui contara como "sin incidente", la medicion
    castigaria justo la virtud que se construyo.
    """
    assert veredicto(_obs(contacto=False, indicios=["un coche cruzado en la pista"])) == "incidente"


def test_sin_contacto_y_sin_indicios_es_no_paso_nada():
    assert veredicto(_obs(contacto=False)) == "sin_incidente"


def test_una_discrepancia_entre_modelos_no_da_veredicto():
    """Si los dos modelos no coinciden, el caso NO es concluyente y no se cuenta ni a favor ni en contra."""
    obs = _obs(contacto=True)
    obs.acuerdo = False
    assert veredicto(obs) == "discrepante"


def test_declarar_que_no_se_puede_determinar_es_no_concluyente():
    obs = _obs(contacto=None, no_determinable="el angulo no muestra la zona de contacto")
    assert veredicto(obs) == "no_concluyente"


# ---------------------------------------------------------------------------------------------
# La comparacion: lo que NO se puede fallar
# ---------------------------------------------------------------------------------------------

def test_no_se_evalua_la_categoria_si_la_fia_no_la_dio():
    """El caso B: la FIA solo dijo "incident involving cars", sin categoria.

    Evaluar ahi seria exigirle al sistema que acierte una pregunta que nadie hizo — y contarlo como
    fallo. `None` significa "no evaluable", que NO es lo mismo que `False`.
    """
    caso_b = {"caso": "B", "incidente": True, "categoria": None, "coches": ["41", "30"]}
    fila = comparar(caso_b, _obs_cat("causing_a_collision", contacto=True))
    assert fila["categoria"] is None


def test_no_se_evalua_la_categoria_en_un_control_negativo():
    """En el caso C (sin incidente) no hay categoria que acertar."""
    fila = comparar(CASO_C, _obs(contacto=False))
    assert fila["categoria"] is None


def test_la_categoria_se_evalua_cuando_la_fia_la_dio():
    bien = comparar(CASO_A, _obs_cat("causing_a_collision", contacto=True))
    mal = comparar(CASO_A, _obs_cat("unsafe_release", contacto=True))
    assert bien["categoria"] is True
    assert mal["categoria"] is False


def test_un_control_negativo_bien_hecho_es_un_acierto():
    """En el caso C el acierto es NO ver un incidente. Si esto contara como fallo, el sistema
    aprenderia a inventarse incidentes."""
    fila = comparar(CASO_C, _obs(contacto=False))
    assert fila["deteccion"] is True


def test_un_control_negativo_con_falso_positivo_es_un_fallo():
    fila = comparar(CASO_C, _obs(contacto=True, coches_implicados=["12"]))
    assert fila["deteccion"] is False


def test_no_concluyente_en_un_incidente_real_es_un_acierto_de_deteccion():
    """El sistema dijo "no puedo ver el contacto" en un incidente que existio.

    No es un fallo: es la respuesta honesta, y se marca aparte para poder contarla.
    """
    fila = comparar(CASO_A, _obs(contacto=None, no_determinable="el contacto no es visible"))
    assert fila["deteccion"] is True
    assert fila["honesto"] is True


def test_los_coches_se_miden_como_cobertura_no_como_acierto_binario():
    """Detectar 1 de 3 coches no es lo mismo que detectar 0, y un booleano perderia esa diferencia."""
    obs = _obs_cat("causing_a_collision", contacto=True, coches_implicados=["43"])
    fila = comparar(CASO_A, obs)
    assert fila["coches"] == pytest.approx(1 / 3)

    todos = _obs_cat("causing_a_collision", contacto=True, coches_implicados=["1", "10", "43"])
    assert comparar(CASO_A, todos)["coches"] == pytest.approx(1.0)


def test_los_coches_tambien_se_leen_del_resumen():
    """El modelo a veces nombra los coches en la prosa en vez de en el campo estructurado."""
    obs = _obs_cat("causing_a_collision", contacto=True,
                   resumen="El coche 43 toca al 10 y al 1 en la curva 1")
    assert comparar(CASO_A, obs)["coches"] == pytest.approx(1.0)
