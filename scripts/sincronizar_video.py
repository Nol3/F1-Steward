"""SUPERADO por `sincronizar_automatico.py`. Se conserva como registro de la medicion manual.

Este script sirvio para COMPROBAR que la sincronizacion era posible: extraia unos pocos recortes del
contador de vueltas para que una persona los leyera y calculara el desfase a mano. La calibracion que
salio de aqui (`OFFSET_VIDEO = 2890,7`) estuvo escrita en el codigo del cortador.

Hoy el desfase lo mide `sincronizar_automatico.py` solo, con su incertidumbre, y el cortador lo lee. Se
deja este fichero porque documenta COMO se valido la idea la primera vez, que es informacion util; pero
no debe usarse para calibrar.

--- (docstring original) ---
Comprueba si se puede SINCRONIZAR el video con los datos de la sesion (base del cortador).

El problema
-----------
FastF1 dice en que VUELTA ocurre cada incidente, pero no en que segundo del video. Para cortar un
clip hace falta la equivalencia `vuelta <-> segundo del video`.

La idea que se comprueba aqui
-----------------------------
La retransmision lleva el **numero de vuelta en pantalla** ("LAP 29 / 51"). Si se puede leer, ese es
el sincronizador: se muestrean fotogramas repartidos por el video, se lee la vuelta de cada uno y se
construye la tabla de equivalencia. Despues, cualquier incidente de FastF1 (que trae la vuelta) se
traduce a un segundo del video.

Se montan los fotogramas en una REJILLA con su marca de tiempo para leerlos todos de una vez, en vez
de una llamada por fotograma.

Uso:
    uv run python scripts/sincronizar_video.py
    uv run python scripts/sincronizar_video.py --muestras 12 --desde 1200 --hasta 7000
"""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

RAIZ = Path(__file__).resolve().parents[1]
SALIDA = RAIZ / "data" / "outputs" / "sincronizacion"
VIDEOS = RAIZ / "videos"

# La esquina superior izquierda es donde la retransmision pone "LAP n / N". Se recorta para que el
# modelo no tenga que leer toda la imagen: menos tokens y menos distraccion.
RECORTE_LAP = (0, 0, 460, 130)


def video() -> Path:
    ficheros = sorted(VIDEOS.glob("*.mp4")) + sorted(VIDEOS.glob("*.mkv")) + sorted(VIDEOS.glob("*.mov"))
    if not ficheros:
        raise SystemExit(f"no hay videos en {VIDEOS}")
    return ficheros[0]


def duracion(v: Path) -> float:
    salida = subprocess.run(["ffmpeg", "-i", str(v)], capture_output=True, text=True).stderr
    for linea in salida.splitlines():
        if "Duration:" in linea:
            reloj = linea.split("Duration:")[1].split(",")[0].strip()
            h, m, s = reloj.split(":")
            return int(h) * 3600 + int(m) * 60 + float(s)
    return 0.0


def fotograma(v: Path, t: float, destino: Path) -> Path | None:
    proceso = subprocess.run(
        ["ffmpeg", "-y", "-ss", f"{t:.2f}", "-i", str(v), "-frames:v", "1", str(destino), "-loglevel", "error"],
        capture_output=True, text=True,
    )
    return destino if proceso.returncode == 0 and destino.exists() else None


def rejilla(imagenes: list[tuple[float, Path]], destino: Path, columnas: int = 4) -> Path:
    """Monta los fotogramas en una rejilla con su marca de tiempo, recortados a la zona del contador.

    Se recorta a la esquina del contador de vueltas: leer 12 fotogramas completos costaria 12 veces
    mas tokens y el modelo se distraeria con la carrera.
    """
    if not imagenes:
        raise ValueError("sin imagenes")
    recortes = []
    for t, ruta in imagenes:
        with Image.open(ruta) as img:
            recorte = img.convert("RGB").crop(RECORTE_LAP)
        recortes.append((t, recorte))
    ancho, alto = recortes[0][1].size
    filas = (len(recortes) + columnas - 1) // columnas
    margen = 26
    lienzo = Image.new("RGB", (columnas * ancho, filas * (alto + margen)), (18, 18, 20))
    d = ImageDraw.Draw(lienzo)
    for i, (t, recorte) in enumerate(recortes):
        cx, cy = (i % columnas) * ancho, (i // columnas) * (alto + margen)
        d.text((cx + 6, cy + 6), f"t={t:.0f}s", fill=(240, 240, 120))
        lienzo.paste(recorte, (cx, cy + margen))
    lienzo.save(destino)
    return destino


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--muestras", type=int, default=12)
    parser.add_argument("--desde", type=float, default=None)
    parser.add_argument("--hasta", type=float, default=None)
    parser.add_argument("--columnas", type=int, default=4)
    args = parser.parse_args()

    v = video()
    dur = duracion(v)
    desde = args.desde if args.desde is not None else dur * 0.15
    hasta = args.hasta if args.hasta is not None else dur * 0.95
    print(f"video: {v.name} | duracion {dur:.0f} s ({dur / 60:.1f} min)")
    print(f"muestreando {args.muestras} fotogramas entre t={desde:.0f}s y t={hasta:.0f}s")

    SALIDA.mkdir(parents=True, exist_ok=True)
    marcas = [desde + (hasta - desde) * i / max(1, args.muestras - 1) for i in range(args.muestras)]
    imagenes = []
    for t in marcas:
        ruta = fotograma(v, t, SALIDA / f"f_{int(t)}.png")
        if ruta:
            imagenes.append((t, ruta))
    if not imagenes:
        print("no se pudo extraer ningun fotograma")
        return 1

    destino = rejilla(imagenes, SALIDA / "rejilla_contador.png", columnas=args.columnas)
    print(f"\nrejilla con {len(imagenes)} fotogramas: {destino.relative_to(RAIZ)}")
    print(f"  tamano: {Image.open(destino).size}")
    print("\nSiguiente paso: leer el contador de vueltas de cada recorte y construir la tabla")
    print("vuelta -> segundo del video. Con esa tabla, cualquier incidente de FastF1 (que trae la")
    print("vuelta) se traduce a un instante del video y se puede cortar el clip.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
