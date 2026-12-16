"""Diagnostico: ¿donde esta el incidente en el clip y donde mira el sistema?

Por que existe
--------------
Medido con clips reales de incidentes (con ground truth de la FIA): el sistema dijo "no hay
contacto" en DOS casos donde SI lo hubo. Acierto 0/2.

Antes de tocar nada hay que saber si el fallo es del modelo (no ve el contacto) o de la SELECCION
(no le mandamos los fotogramas del momento). Este script separa las dos cosas: imprime la curva de
movimiento completa y marca donde cae la ventana que el sistema elige.

    uv run python scripts/diagnostico_ventana.py data/incidentes/caso_A_colapinto_43.mp4
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.project3_forensic_steward.frames import (  # noqa: E402
    PASO_FINO,
    RESOLUCION_GRUESA,
    extraer_en,
    movimiento_entre,
    ventana_incidente,
)


def _duracion(video: Path) -> float:
    import subprocess

    salida = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
        capture_output=True, text=True,
    ).stdout.strip()
    return float(salida)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video", type=Path)
    parser.add_argument("--n", type=int, default=48, help="fotogramas de la pasada gruesa")
    args = parser.parse_args()

    dur = _duracion(args.video)
    print(f"{args.video.name}: {dur:.2f}s\n")

    base = RAIZ / "data" / "outputs" / "diag"
    base.mkdir(parents=True, exist_ok=True)
    marcas = [0.02 + (dur - 0.1) * i / (args.n - 1) for i in range(args.n)]
    gruesos = extraer_en(args.video, marcas, RESOLUCION_GRUESA, base / args.video.stem)
    metricas = movimiento_entre([f.ruta for f in gruesos])

    print("curva de movimiento (cada barra = un fotograma de la pasada gruesa):")
    tope = max(metricas) or 1.0
    for f, m in zip(gruesos, metricas, strict=True):
        barra = "#" * max(0, int(40 * m / tope))
        print(f"  t={f.t:6.2f}s  {m:6.2f}  {barra}")

    ventana = ventana_incidente([f.t for f in gruesos], metricas, duracion=dur)
    print()
    if ventana is None:
        print("el sistema NO localizo ninguna ventana")
        return 0

    ini, fin = ventana
    pico = max(
        ((f.t, m) for f, m in zip(gruesos, metricas, strict=True) if ini <= f.t <= fin),
        key=lambda par: par[1],
    )
    centro = pico[0]
    marcas_finas = [centro - PASO_FINO / 2 + i * PASO_FINO for i in range(4)]
    print(f"ventana elegida: t={ini:.2f}-{fin:.2f}s")
    print(f"pico de movimiento: t={centro:.2f}s (valor {pico[1]:.2f})")
    print(f"fotogramas que se enviarian: {[round(m, 2) for m in marcas_finas]}")
    print()
    print("Si el incidente NO esta en ese rango, el fallo es de SELECCION, no del modelo.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
