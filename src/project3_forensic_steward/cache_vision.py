"""Cache del analisis de vision: reanalizar el mismo clip debe costar $0 y 0 s.

Por que existe
--------------
El analisis de un clip tarda ~100 s (el modelo razona varios miles de tokens antes de responder) y
cuesta dinero. En una demo en directo, eso es la diferencia entre enseñar el sistema y enseñar una
barra de progreso. Y en una evaluacion sobre varios casos, es la diferencia entre poder re-medir y no
poder.

Por que la clave NO es solo el hash del video
---------------------------------------------
Este proyecto ya se mordio con una cache envenenada (BUG-023: guardaba los FALLOS y los devolvia como
buenos, asi que un error transitorio se volvia permanente). Aqui el riesgo tiene otra cara: si la
clave solo lleva el video, cambiar de MODELO devuelve el resultado del modelo anterior — y el informe
afirmaria cosas que ese modelo nunca dijo, con la misma apariencia de dato verificado.

Por eso la clave lleva **todo lo que cambia la respuesta**: el contenido del video, el modelo, la
pregunta, cuantos fotogramas van y si hay verificacion o respaldo. Cambiar cualquiera de esas cosas
invalida la entrada, y eso es correcto: es un analisis distinto.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from src.project3_forensic_steward.frames import clave_de_cache
from src.project3_forensic_steward.vision import Observacion

# Igual que el resto de modulos del paquete: no hay `config.py`, cada uno resuelve la raiz.
RAIZ = Path(__file__).resolve().parents[2]
CACHE_ANALISIS = RAIZ / "data" / "outputs" / "cache_analisis"


def clave_de_analisis(
    video: Path,
    *,
    modelo: str | None = None,
    pregunta: str | None = None,
    n_finos: int = 0,
    verificar: str | None = None,
    respaldo: str | None = None,
) -> str:
    """Hash de todo lo que afecta al resultado. Ver el docstring del modulo para el porque."""
    firma = "|".join(
        [
            clave_de_cache(video),  # hash del CONTENIDO: renombrar el fichero no invalida la cache
            f"modelo={modelo or ''}",
            f"pregunta={pregunta or ''}",
            f"finos={n_finos}",
            f"verificar={verificar or ''}",
            f"respaldo={respaldo or ''}",
        ]
    )
    return hashlib.sha256(firma.encode("utf-8")).hexdigest()[:16]


def ruta(clave: str) -> Path:
    return CACHE_ANALISIS / f"{clave}.json"


def leer(clave: str) -> Observacion | None:
    """Devuelve la observacion cacheada, o None. Una entrada ilegible se trata como ausente."""
    fichero = ruta(clave)
    if not fichero.exists():
        return None
    try:
        return Observacion.desde_dict(json.loads(fichero.read_text(encoding="utf-8")))
    except (json.JSONDecodeError, KeyError, TypeError):
        # Una entrada corrupta NO puede tumbar el analisis: se ignora y se vuelve a llamar al modelo.
        # Preferimos pagar otra vez antes que devolver algo que no sabemos leer.
        return None


def guardar(clave: str, observacion: Observacion) -> Path:
    """Guarda la observacion. Solo se cachea lo que el modelo respondio de verdad.

    Es la leccion de BUG-023: si se cacheara un fallo, la segunda ejecucion lo leeria como bueno.
    Quien llama a esta funcion solo debe hacerlo con una observacion real.
    """
    CACHE_ANALISIS.mkdir(parents=True, exist_ok=True)
    destino = ruta(clave)
    destino.write_text(
        json.dumps(observacion.como_dict(), indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return destino
