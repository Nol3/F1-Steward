"""Mide si un CORTE DE CAMARA se puede distinguir del movimiento real de la accion.

El problema
-----------
El sistema elige la ventana del incidente por el PICO de movimiento (diferencia media de pixeles entre
fotogramas consecutivos). Medido en el clip del incidente de los McLaren (sprint de Singapur 2026):

  pico de movimiento: t=127.66s (valor 77.07)  ->  la ventana elegida va de t=83.9 a t=184.3 s
  y en t=126 s el modelo dice: "Se ven 0 coches"

Es decir: **el pico no es la accion, es un corte**. Un corte de camara cambia TODA la imagen de golpe;
el movimiento real cambia una PARTE (los coches), sobre un fondo que se queda quieto.

La hipotesis
------------
No es la MAGNITUD de la diferencia lo que distingue, es su EXTENSION: que fraccion de la imagen cambio.
Un corte cambia casi todo; una accion, una franja.

    uv run python scripts/medir_corte_vs_movimiento.py data/incidentes/caso_D_singapur_mclaren_v20.mp4
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import numpy as np  # noqa: E402

# Por debajo de esta diferencia, el pixel se considera "igual" (ruido de compresion). Es el mismo
# criterio que usa `frames.movimiento_entre` para no contar el grano como movimiento.
UMBRAL_PIXEL = 12


def perfil(video: Path, fps: float = 2.0) -> list[tuple[float, float, float]]:
    """Devuelve (t, diferencia_media, fraccion_de_pixeles_cambiados) por fotograma."""
    ancho, alto = 320, 180
    cmd = [
        "ffmpeg", "-v", "error", "-i", str(video),
        "-vf", f"fps={fps},scale={ancho}:{alto},format=gray",
        "-f", "rawvideo", "-pix_fmt", "gray", "-",
    ]
    bruto = subprocess.run(cmd, capture_output=True, check=True).stdout
    n = len(bruto) // (ancho * alto)
    marcos = np.frombuffer(bruto[: n * ancho * alto], dtype=np.uint8).reshape(n, alto, ancho)
    salida = []
    for k in range(1, n):
        dif = np.abs(marcos[k].astype(np.int16) - marcos[k - 1].astype(np.int16))
        salida.append((k / fps, float(dif.mean()), float((dif > UMBRAL_PIXEL).mean())))
    return salida


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video", type=Path)
    parser.add_argument("--fps", type=float, default=2.0)
    args = parser.parse_args()

    p = perfil(args.video, args.fps)
    if not p:
        print("no se pudo leer el video")
        return 1

    # Los 12 momentos de mas diferencia MEDIA (lo que usa el sistema hoy).
    por_magnitud = sorted(p, key=lambda x: -x[1])[:12]
    # Los 12 de mas EXTENSION (la hipotesis: esto son cortes).
    por_extension = sorted(p, key=lambda x: -x[2])[:12]

    print(f"{len(p)} fotogramas analizados (a {args.fps} fps)\n")
    print(f"{'t':>8} {'dif media':>10} {'pixeles cambiados':>18}")
    print("-" * 40)
    print("--- los 12 de mas DIFERENCIA MEDIA (criterio actual) ---")
    for t, m, f in sorted(por_magnitud):
        print(f"{t:>8.1f} {m:>10.2f} {100 * f:>17.1f} %")
    print("\n--- los 12 de mas EXTENSION (candidatos a CORTE) ---")
    for t, m, f in sorted(por_extension):
        print(f"{t:>8.1f} {m:>10.2f} {100 * f:>17.1f} %")

    # Separacion: ¿son dos poblaciones distintas o la misma?
    ext = np.array([f for _, _, f in p])
    mag = np.array([m for _, m, _ in p])
    print(f"\nfraccion de pixeles cambiados: mediana {100 * np.median(ext):.1f} %  "
          f"p90 {100 * np.percentile(ext, 90):.1f} %  max {100 * ext.max():.1f} %")
    print(f"diferencia media            : mediana {np.median(mag):.1f}  "
          f"p90 {np.percentile(mag, 90):.1f}  max {mag.max():.1f}")
    # Correlacion: si fueran lo mismo, seria ~1.
    print(f"correlacion entre las dos medidas: {np.corrcoef(mag, ext)[0, 1]:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
