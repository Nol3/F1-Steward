"""Tests de la cache del analisis de vision (Hito 3.13).

Lo que se protege aqui
----------------------
Que la cache **no devuelva un resultado que no corresponde a la pregunta que se hizo**. Es un riesgo
con la misma forma que BUG-023 (una cache que guardaba los fallos y los devolvia como buenos), pero
con otra cara: una cache demasiado gruesa devuelve el analisis del MODELO ANTERIOR, y el informe
afirma cosas que ese modelo nunca dijo — con la misma apariencia de dato verificado que uno bueno.

Por eso el test central no es "guarda y lee", es **"cambiar el modelo invalida la entrada"**.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.project3_forensic_steward import cache_vision as CV  # noqa: E402
from src.project3_forensic_steward.vision import Observacion, ObservacionEstructurada  # noqa: E402


@pytest.fixture
def video(tmp_path):
    """Un video cualquiera: la clave depende del CONTENIDO (hash), no del nombre."""
    ruta = tmp_path / "clip.mp4"
    ruta.write_bytes(b"contenido-de-prueba" * 100)
    return ruta


def _observacion(resumen: str = "prueba") -> Observacion:
    return Observacion(
        datos=ObservacionEstructurada(resumen=resumen, contacto=True, instante_contacto=1.5),
        categoria="causing_a_collision", modelo="modelo-a",
        tokens_in=100, tokens_out=200, coste_usd=0.001, intentos=1,
        finish_reason="stop", latencia_s=37.5, estructurado=True,
    )


# ---------------------------------------------------------------------------------------------
# La propiedad que importa: la clave cubre todo lo que cambia la respuesta
# ---------------------------------------------------------------------------------------------

def test_cambiar_el_modelo_invalida_la_cache(video):
    """El fallo que esta cache existe para NO cometer.

    Si la clave no llevara el modelo, cambiar de modelo devolveria el analisis del anterior: el
    informe afirmaria cosas que ese modelo nunca dijo, y nada lo delataria.
    """
    a = CV.clave_de_analisis(video, modelo="modelo-a")
    b = CV.clave_de_analisis(video, modelo="modelo-b")
    assert a != b, "dos modelos distintos NO pueden compartir entrada de cache"


def test_cambiar_la_pregunta_invalida_la_cache(video):
    """Preguntar otra cosa es otro analisis, aunque el video sea el mismo."""
    a = CV.clave_de_analisis(video, pregunta="¿hubo contacto?")
    b = CV.clave_de_analisis(video, pregunta="¿quien tuvo la culpa?")
    assert a != b


def test_cambiar_los_fotogramas_o_la_verificacion_invalida_la_cache(video):
    base = CV.clave_de_analisis(video, n_finos=4)
    assert CV.clave_de_analisis(video, n_finos=8) != base
    assert CV.clave_de_analisis(video, n_finos=4, verificar="otro-modelo") != base
    assert CV.clave_de_analisis(video, n_finos=4, respaldo="un-respaldo") != base


def test_renombrar_el_video_no_invalida_la_cache(video, tmp_path):
    """La clave es el hash del CONTENIDO: el mismo video con otro nombre es el mismo analisis.

    Importa en la practica: los clips se copian y renombran (caso_A_colapinto_43.mp4 salio de
    onboard Colapinto.mp4) y volver a pagar por el mismo contenido seria absurdo.
    """
    copia = tmp_path / "otro-nombre.mp4"
    copia.write_bytes(video.read_bytes())
    assert CV.clave_de_analisis(video) == CV.clave_de_analisis(copia)


def test_un_video_distinto_no_comparte_entrada(video, tmp_path):
    """Y al reves: dos videos distintos no pueden compartir resultado."""
    otro = tmp_path / "distinto.mp4"
    otro.write_bytes(b"contenido-completamente-distinto" * 50)
    assert CV.clave_de_analisis(video) != CV.clave_de_analisis(otro)


# ---------------------------------------------------------------------------------------------
# Guardar y leer
# ---------------------------------------------------------------------------------------------

def test_round_trip_conserva_los_datos(monkeypatch, tmp_path, video):
    """Lo que se guarda tiene que volver identico: si un campo se pierde, el informe cambia."""
    monkeypatch.setattr(CV, "CACHE_ANALISIS", tmp_path / "cache")
    original = _observacion("un resumen con acentos y ñ")
    clave = CV.clave_de_analisis(video, modelo="modelo-a")

    CV.guardar(clave, original)
    recuperada = CV.leer(clave)

    assert recuperada is not None
    assert recuperada.datos.resumen == original.datos.resumen
    assert recuperada.datos.contacto is True
    assert recuperada.datos.instante_contacto == pytest.approx(1.5)
    assert recuperada.categoria == original.categoria
    assert recuperada.modelo == original.modelo
    assert recuperada.tokens_out == original.tokens_out
    assert recuperada.coste_usd == pytest.approx(original.coste_usd)


def test_sin_entrada_devuelve_none(monkeypatch, tmp_path, video):
    monkeypatch.setattr(CV, "CACHE_ANALISIS", tmp_path / "cache")
    assert CV.leer(CV.clave_de_analisis(video)) is None


def test_una_entrada_corrupta_se_trata_como_ausente(monkeypatch, tmp_path, video):
    """Un fichero ilegible NO puede tumbar el analisis.

    Preferimos volver a llamar al modelo (pagar otra vez) antes que devolver algo que no sabemos
    leer. Un `json.JSONDecodeError` que sube hasta arriba convierte una cache estropeada en una
    herramienta que no arranca.
    """
    monkeypatch.setattr(CV, "CACHE_ANALISIS", tmp_path / "cache")
    clave = CV.clave_de_analisis(video)
    CV.CACHE_ANALISIS.mkdir(parents=True, exist_ok=True)
    CV.ruta(clave).write_text("{esto no es json", encoding="utf-8")

    assert CV.leer(clave) is None


def test_una_entrada_incompleta_se_trata_como_ausente(monkeypatch, tmp_path, video):
    """Un JSON valido pero sin los campos esperados es igual de inutil que uno roto."""
    monkeypatch.setattr(CV, "CACHE_ANALISIS", tmp_path / "cache")
    clave = CV.clave_de_analisis(video)
    CV.CACHE_ANALISIS.mkdir(parents=True, exist_ok=True)
    CV.ruta(clave).write_text(json.dumps({"solo": "esto"}), encoding="utf-8")

    assert CV.leer(clave) is None


# ---------------------------------------------------------------------------------------------
# La cache de fotogramas: repetir tiene que costar 0 s, no 1m17s
# ---------------------------------------------------------------------------------------------

def _analisis_json(tmp_path, version=2, con_gruesos=True) -> Path:
    """Escribe un `analisis.json` como el que deja `preparar`, sin ejecutar ffmpeg."""
    base = tmp_path / "frames"
    base.mkdir(parents=True, exist_ok=True)
    fotograma = {"ruta": str(tmp_path / "f0.png"), "t": 0.5, "movimiento": 1.0, "es_clave": False}
    datos = {
        "video": str(tmp_path / "clip.mp4"),
        "duracion": 9.0,
        "ventana": [1.0, 3.0],
        "clave": "abc123",
        "finos": [fotograma],
        "notas": [],
    }
    if version is not None:
        datos["version"] = version
    if con_gruesos:
        datos["gruesos"] = [fotograma] * 24
    else:
        datos["n_gruesos"] = 24  # formato v1: solo la cuenta
    (base / "analisis.json").write_text(json.dumps(datos), encoding="utf-8")
    return base


def test_los_gruesos_se_restauran_de_la_cache(tmp_path, video):
    """`case_file` imprime "Localizacion del incidente: $0 (N fotogramas)" leyendo `gruesos`.

    Si la cache los devolviera vacios, el informe diria **"0 fotogramas"** — un numero falso con el
    mismo aspecto que uno bueno. Por eso la cache guarda los fotogramas enteros, no solo su cuenta.
    """
    from src.project3_forensic_steward.frames import leer_cache

    base = _analisis_json(tmp_path)
    analisis = leer_cache(video, destino=base)
    assert analisis is not None
    assert len(analisis.gruesos) == 24, "los 24 fotogramas de localizacion tienen que volver"
    assert len(analisis.finos) == 1


def test_una_cache_de_version_anterior_se_ignora(tmp_path, video):
    """El formato v1 guardaba `n_gruesos` en vez de los fotogramas.

    Leerlo como si fuera valido daria un analisis con `gruesos` vacio y el informe mentiria en un
    numero. Se ignora la entrada y se vuelve a generar: mas lento una vez, correcto siempre.
    """
    from src.project3_forensic_steward.frames import leer_cache

    base = _analisis_json(tmp_path, version=1, con_gruesos=False)
    assert leer_cache(video, destino=base) is None


def test_una_cache_sin_campo_de_version_se_ignora(tmp_path, video):
    """Las entradas escritas ANTES de que existiera el campo no pueden pasar por buenas."""
    from src.project3_forensic_steward.frames import leer_cache

    base = _analisis_json(tmp_path, version=None, con_gruesos=False)
    assert leer_cache(video, destino=base) is None


def test_la_version_actual_si_se_acepta(tmp_path, video):
    from src.project3_forensic_steward.frames import VERSION_CACHE, leer_cache

    base = _analisis_json(tmp_path, version=VERSION_CACHE)
    assert leer_cache(video, destino=base) is not None


# ---------------------------------------------------------------------------------------------
# La leccion de BUG-023, aplicada
# ---------------------------------------------------------------------------------------------

def test_un_fallo_no_se_cachea(monkeypatch, tmp_path, video):
    """BUG-023: la primera ejecucion guardo los FALLOS y la segunda los leyo como buenos.

    Aqui se fija el contrato por el lado del analizador: la unica forma de escribir en la cache es
    `guardar`, y solo se llama con una observacion real (tras un `FalloVision` se retorna antes).
    Este test comprueba la parte que si se puede afirmar: que no existe ninguna via para guardar un
    fallo, porque `guardar` exige una `Observacion` completa.
    """
    monkeypatch.setattr(CV, "CACHE_ANALISIS", tmp_path / "cache")
    clave = CV.clave_de_analisis(video)

    # No hay entrada: el fallo no dejo nada detras.
    assert CV.leer(clave) is None

    # Y `guardar` no acepta un fallo: pide la observacion entera.
    with pytest.raises((TypeError, AttributeError)):
        CV.guardar(clave, "el modelo no contesto")  # type: ignore[arg-type]
