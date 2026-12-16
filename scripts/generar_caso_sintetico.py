"""Genera un clip de incidente 100% sintetico (P1.9) sin metraje de TV ni copyright.

Dos coches (azul y naranja) convergen; a partir del 60 % el naranja cruza la trazada del azul y
hay solapamiento visible (contacto). Se dibuja con Pillow y se monta con ffmpeg.

Uso:
    uv run python scripts/generar_caso_sintetico.py --destino data/incidentes/demo_sintetico_incidente.mp4
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

RAIZ = Path(__file__).resolve().parents[1]
ANCHO, ALTO, FPS, SEGUNDOS = 640, 360, 10, 4


def generar(destino: Path) -> Path:
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg no esta instalado")
    frames = Path(tempfile.mkdtemp(prefix="caso_sintetico_"))
    total = FPS * SEGUNDOS
    choque = int(total * 0.6)
    try:
        for i in range(total):
            img = Image.new("RGB", (ANCHO, ALTO), (24, 84, 48))
            d = ImageDraw.Draw(img)
            # pista y bordes
            d.rectangle([0, 120, ANCHO, 290], fill=(45, 52, 60))
            d.rectangle([0, 112, ANCHO, 120], fill=(230, 230, 230))
            d.rectangle([0, 290, ANCHO, 298], fill=(230, 230, 230))
            d.rectangle([ANCHO // 2 - 4, 130, ANCHO // 2 + 4, 280], fill=(120, 120, 120))
            # coche azul: avanza por la izquierda
            x_azul = int(40 + (ANCHO - 160) * i / max(1, total - 1))
            y_azul = 165
            # coche naranja: viene por la derecha y se desvia hacia el azul hasta solaparse
            if i < choque:
                x_naranja = int(ANCHO - 120 - (ANCHO - 200) * i / max(1, choque))
                y_naranja = 225
            else:
                x_naranja = int(ANCHO - 120 - (ANCHO - 200))
                avance = i - choque
                x_naranja -= avance * 4
                y_naranja = 225 - min(60, avance * 6)
            d.rounded_rectangle([x_azul, y_azul, x_azul + 84, y_azul + 34], radius=8, fill=(38, 110, 220))
            d.rounded_rectangle([x_naranja, y_naranja, x_naranja + 84, y_naranja + 34], radius=8, fill=(235, 125, 35))
            d.text((x_azul + 10, y_azul + 10), "AZUL 27", fill=(255, 255, 255))
            d.text((x_naranja + 8, y_naranja + 10), "NAR 14", fill=(20, 20, 20))
            d.text((10, 10), f"t={i / FPS:.1f}s  CASO SINTETICO", fill=(235, 235, 235))
            img.save(frames / f"f{i:03d}.png")
        destino.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "ffmpeg", "-y", "-framerate", str(FPS), "-i", str(frames / "f%03d.png"),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(destino),
            ],
            check=True,
            capture_output=True,
        )
    finally:
        shutil.rmtree(frames, ignore_errors=True)
    return destino


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destino", type=Path, default=RAIZ / "data" / "incidentes" / "demo_sintetico_incidente.mp4")
    args = parser.parse_args()
    ruta = generar(args.destino if args.destino.is_absolute() else RAIZ / args.destino)
    print(ruta)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
