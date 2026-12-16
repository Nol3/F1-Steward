"""Tests de los evals reproducibles de P2/P3 y del generador de clip sintético (P1.7/P1.9)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def test_router_heuristico_puntua_el_set_etiquetado():
    from scripts.qa.evaluar_p2_p3 import ROUTER_CASOS, evaluar_router

    resultado = evaluar_router()
    assert resultado["n"] == len(ROUTER_CASOS) == 12
    assert resultado["accuracy"] >= 0.9
    assert resultado["correct"] == 11  # una de estrategia se escapa al heurístico


def test_escenarios_guionizados_p2_pasan_todos_y_p3_resume_el_snapshot():
    from scripts.qa.evaluar_p2_p3 import ESCENARIOS, evaluar_p2, resumen_p3

    p2 = evaluar_p2()
    assert p2["n"] == len(ESCENARIOS) == 6
    assert p2["success"] == 6
    p3 = resumen_p3()
    assert p3 is not None
    assert p3["n"] == 9
    assert p3["deteccion"]["ok"] == 8 and p3["deteccion"]["n"] == 9
    assert p3["deteccion_estricta"]["ok"] == 1
    assert p3["categoria"]["ok"] == 1 and p3["categoria"]["n"] == 4


def test_generador_caso_sintetico_produce_un_mp4_real(tmp_path):
    import shutil

    import pytest

    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg no esta instalado")
    from scripts.generar_caso_sintetico import generar

    salida = generar(tmp_path / "clip.mp4")
    assert salida.is_file() and salida.stat().st_size > 1000
    assert salida.read_bytes()[:4] == b"\x00\x00\x00\x18" or salida.read_bytes()[4:8] == b"ftyp"
