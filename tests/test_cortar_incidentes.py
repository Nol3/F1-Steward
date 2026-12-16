"""Tests del cortador de clips (Hito 3.6).

Protegen dos bugs reales encontrados con datos de carrera de verdad:
  - `_coches` solo capturaba el PRIMER coche de una lista, asi que el expediente del incidente del
    Turn 1 decia "coches 1 y 43" cuando la FIA registro 1, 10 y 43.
  - La vuelta de los mensajes llega como float desde pandas y se descartaba al comprobarla con
    `str(x).isdigit()`.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from scripts.cortar_incidentes import (  # noqa: E402
    OFFSET_LOCAL,
    OFFSET_VIDEO,
    _coches,
    _lugar,
    calibracion_automatica,
    local_a_video,
)


@pytest.mark.parametrize(
    "mensaje, esperado",
    [
        # El caso que destapo el bug: tres coches, y solo el primero va detras de la palabra "CARS".
        (
            "UPDATE: TURN 1 INCIDENT INVOLVING CARS 1 (NOR), 10 (GAS) AND 43 (COL) NOTED "
            "- CAUSING A COLLISION (16:11:31)",
            ["1", "10", "43"],
        ),
        (
            "FIA STEWARDS: TURN 1 INCIDENT INVOLVING CARS 41 (LIN) AND 30 (LAW) UNDER INVESTIGATION",
            ["30", "41"],
        ),
        ("FIA STEWARDS: 10 SECOND TIME PENALTY FOR CAR 43 (COL) - CAUSING A COLLISION", ["43"]),
        ("INCIDENT INVOLVING CAR 3 (VER) NOTED - FAILING TO FOLLOW RACE DIRECTORS INSTRUCTIONS", ["3"]),
        ("TURN 15 INCIDENT INVOLVING CAR 77 (BOT) NOTED", ["77"]),
        # La hora entre parentesis no puede colarse como si fueran coches.
        ("TURN 7 INCIDENT INVOLVING CAR 5 (BOR) NOTED (16:12:10)", ["5"]),
        ("SAFETY CAR IN THIS LAP", []),
    ],
)
def test_coches_incluye_toda_la_lista(mensaje, esperado):
    assert _coches(mensaje) == esperado


def test_la_hora_no_se_confunde_con_coches():
    """Sin quitar la marca de tiempo, "16:12:10" daria coches 16, 12 y 10."""
    coches = _coches("INCIDENT INVOLVING CAR 5 (BOR) NOTED (16:12:10)")
    assert coches == ["5"]
    assert "16" not in coches and "12" not in coches


def test_sin_sincronizacion_automatica_se_usa_el_valor_manual(monkeypatch, tmp_path):
    """Si no hay JSON de sincronizacion, la calibracion cae al valor medido a mano, y lo DICE."""
    monkeypatch.setattr("scripts.cortar_incidentes.RAIZ", tmp_path)
    cal = calibracion_automatica()
    assert cal["origen"].startswith("manual")
    assert cal["offset_video"] == OFFSET_VIDEO
    # Sin veredicto: el cortador lo usa para avisar de que solo vale para esa grabacion.
    assert cal["veredicto"] == ""


def test_la_calibracion_se_lee_del_json_de_sincronizacion(monkeypatch, tmp_path):
    """El desfase deja de estar escrito en el codigo: se lee de la sincronizacion automatica."""
    carpeta = tmp_path / "data" / "outputs" / "sincronizacion"
    carpeta.mkdir(parents=True)
    (carpeta / "sincronizacion_carrera.json").write_text(
        '{"ajuste": {"offset": 2896.9, "pendiente": 1.0002, "dispersion": 4.2, "max_residuo": 9.1},'
        ' "veredicto": "FIABLE: incertidumbre de 4.2s."}',
        encoding="utf-8",
    )
    monkeypatch.setattr("scripts.cortar_incidentes.RAIZ", tmp_path)
    cal = calibracion_automatica()
    assert cal["offset_video"] == pytest.approx(2896.9)
    assert cal["pendiente"] == pytest.approx(1.0002)
    assert cal["incertidumbre"] == pytest.approx(4.2)
    assert cal["veredicto"].startswith("FIABLE")


def test_se_acepta_el_formato_antiguo_del_json(monkeypatch, tmp_path):
    """Los ficheros escritos antes de cambiar el metodo de ajuste usaban `a`/`b`, no `offset`.

    El cortador se quedo leyendo `b` y dejo de encontrar la sincronizacion SIN DECIR NADA: seguia
    usando el valor escrito a mano y los clips salian del momento equivocado. Aceptar los dos formatos
    evita ese fallo silencioso al reanalizar una grabacion antigua.
    """
    carpeta = tmp_path / "data" / "outputs" / "sincronizacion"
    carpeta.mkdir(parents=True)
    (carpeta / "sincronizacion_vieja.json").write_text(
        '{"ajuste": {"a": 1.000016, "b": 2896.9}, "veredicto": "FIABLE: sirve"}', encoding="utf-8"
    )
    monkeypatch.setattr("scripts.cortar_incidentes.RAIZ", tmp_path)
    cal = calibracion_automatica()
    assert cal["offset_video"] == pytest.approx(2896.9)
    assert cal["pendiente"] == pytest.approx(1.000016)


def test_la_pendiente_corrige_la_deriva():
    """Un video no tiempo real tiene pendiente != 1. Ignorarla desplaza los cortes.

    Con la pendiente 1,094 que salio antes de arreglar el calculo de instantes, a la altura de este
    incidente (t=4582 s) el corte se iba ~394 s. Al final de la grabacion serian ~670 s. Cualquiera de
    las dos cifras es mayor que un incidente entero, asi que ignorar la pendiente no es una imprecision
    pequena: es cortar otro momento de la carrera.
    """
    hora = "16:11:31"
    con_pendiente = local_a_video(hora, pendiente=1.094)
    sin_pendiente = local_a_video(hora, pendiente=1.0)
    assert con_pendiente < sin_pendiente
    assert 350 < sin_pendiente - con_pendiente < 450


def test_la_hora_local_se_convierte_con_los_dos_desfases():
    """La conversion encadena las dos horas: la de parentesis es LOCAL y la de sesion no."""
    t = local_a_video("16:11:31")
    esperado = (16 * 3600 + 11 * 60 + 31 + OFFSET_LOCAL - OFFSET_VIDEO)
    assert t == pytest.approx(esperado)


@pytest.mark.parametrize(
    "mensaje, esperado",
    [
        ("TURN 1 INCIDENT INVOLVING CARS 1 (NOR) AND 43 (COL) NOTED", "Turn 1"),
        ("TURN 15 INCIDENT INVOLVING CAR 77 (BOT) NOTED", "Turn 15"),
        ("INCIDENT INVOLVING CAR 3 (VER) NOTED", ""),
    ],
)
def test_lugar(mensaje, esperado):
    assert _lugar(mensaje) == esperado
