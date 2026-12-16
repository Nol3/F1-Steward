"""Prototipo de la cadena video -> fotogramas -> analisis (prueba de concepto del Proyecto 3).

Para que sirve
--------------
Antes de disenar el Hito 3.6 (analizar un video de incidente) habia que responder tres preguntas
que deciden todo el diseno y que no se pueden contestar leyendo documentacion:

  1. Se puede extraer fotogramas de un video con lo que ya hay?  (ffmpeg: si, no hace falta OpenCV)
  2. Acepta el modelo de vision VARIOS fotogramas en UNA peticion?  (si no, habria que ir uno a uno
     y perderia la nocion de secuencia, que es justo lo que define un incidente)
  3. Cuanto cuesta analizar un video?  (tokens y dinero reales, no estimaciones)

Este script genera un video sintetico (dos "coches" que convergen hasta el contacto), extrae los
fotogramas con ffmpeg y los manda al modelo de vision pidiendole que describa la secuencia.

Uso:
    uv run python scripts/prototipo_video_incidente.py
    uv run python scripts/prototipo_video_incidente.py --frames 6 --ancho 800
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import subprocess
import sys
from pathlib import Path

import requests
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.common.llm import PROVIDERS, api_flavor, estimate_cost_usd, load_env  # noqa: E402

OUT = ROOT / "data" / "outputs" / "video_prototipo"


def crear_video_sintetico(fps: int = 10, segundos: int = 2, ancho: int = 640, alto: int = 360) -> Path:
    """Dos coches que convergen hasta tocarse. Sustituye a un video real en la prueba de concepto.

    Se dibuja fotograma a fotograma con Pillow y se monta con ffmpeg: control total sobre lo que
    pasa y en que fotograma, para poder comprobar si el modelo lo describe bien.
    """
    OUT.mkdir(parents=True, exist_ok=True)
    fotogramas = OUT / "src_frames"
    fotogramas.mkdir(exist_ok=True)
    total = fps * segundos
    choque = int(total * 0.7)  # el contacto ocurre al 70 %

    for i in range(total):
        img = Image.new("RGB", (ancho, alto), (60, 110, 60))  # asfalto/césped
        d = ImageDraw.Draw(img)
        # trazado
        d.rectangle([0, alto // 2 - 8, ancho, alto // 2 + 8], fill=(210, 210, 210))
        # coche azul: avanza de izquierda a derecha, sin desviarse
        x_azul = int(40 + (ancho - 160) * i / total)
        d.rectangle([x_azul, alto // 2 - 34, x_azul + 70, alto // 2 - 6], fill=(40, 90, 200))
        # coche rojo: llega mas rapido y se cierra hacia el centro hasta el contacto
        if i < choque:
            x_rojo = int(ancho - 120 - (ancho - 220) * i / choque)
            desvio = int(60 * i / choque)
        else:
            x_rojo = int(ancho - 120 - (ancho - 220))
            desvio = 60
        d.rectangle([x_rojo, alto // 2 - 34 + desvio, x_rojo + 70, alto // 2 - 6 + desvio], fill=(200, 40, 40))
        d.text((10, 10), f"t={i / fps:.1f}s", fill=(255, 255, 255))
        img.save(fotogramas / f"f{i:03d}.png")

    video = OUT / "incidente_sintetico.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-framerate", str(fps), "-i", str(fotogramas / "f%03d.png"),
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video)],
        check=True, capture_output=True,
    )
    return video


def _duracion(video: Path) -> float:
    """Duracion del video en segundos, segun ffprobe/ffmpeg."""
    salida = subprocess.run(
        ["ffmpeg", "-i", str(video)], capture_output=True, text=True
    ).stderr
    for linea in salida.splitlines():
        if "Duration:" in linea:
            reloj = linea.split("Duration:")[1].split(",")[0].strip()
            h, m, s = reloj.split(":")
            return int(h) * 3600 + int(m) * 60 + float(s)
    return 0.0


def extraer_fotogramas(video: Path, n: int = 4) -> list[Path]:
    """Extrae `n` fotogramas repartidos por el video con ffmpeg.

    Repartidos a proposito: para un incidente importan los instantes clave (antes, aproximacion,
    contacto, despues), no todos los fotogramas. Mandar 60 fotogramas costaria 60x mas y no
    aportaria mas informacion.

    Se extrae por MARCA DE TIEMPO (`-ss`) y no con un filtro `select`: las comillas de un filtro son
    sintaxis de shell y, al pasar el argumento directamente, ffmpeg falla con un codigo de error
    opaco (paso de verdad).
    """
    destino = OUT / "frames_extraidos"
    destino.mkdir(exist_ok=True)
    for viejo in destino.glob("*.png"):
        viejo.unlink()

    duracion = _duracion(video)
    if duracion <= 0:
        duracion = 2.0
    # Se evita el ultimo instante exacto (suele salir negro) y se centra en el tramo util.
    marcas = [duracion * (0.10 + 0.75 * i / max(1, n - 1)) for i in range(n)]

    rutas: list[Path] = []
    for i, marca in enumerate(marcas):
        salida = destino / f"k{i:02d}.png"
        proceso = subprocess.run(
            ["ffmpeg", "-y", "-ss", f"{marca:.3f}", "-i", str(video), "-frames:v", "1", str(salida)],
            capture_output=True, text=True,
        )
        if proceso.returncode != 0 or not salida.exists():
            raise RuntimeError(
                f"ffmpeg no pudo extraer el fotograma en t={marca:.2f}s: "
                f"{proceso.stderr.strip().splitlines()[-1] if proceso.stderr else 'sin detalle'}"
            )
        rutas.append(salida)
    return rutas


def analizar(frames: list[Path], modelo: str, key: str, base: str) -> dict:
    """Manda los fotogramas en UNA peticion y pide una observacion estructurada."""
    contenido: list[dict] = [{
        "type": "text",
        "text": (
            "Estos son fotogramas consecutivos de un incidente de carrera, en orden. "
            "Describe QUE OCURRE en la secuencia: que coches hay, como se mueven, si hay contacto, "
            "en que instante y quien parece responsable. "
            "Responde en JSON con las claves: resumen, contacto (true/false), "
            "instante_contacto, coches_implicados, posible_responsable, y que NO puedes determinar "
            "con estas imagenes."
        ),
    }]
    for frame in frames:
        b64 = base64.b64encode(frame.read_bytes()).decode()
        contenido.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}})

    r = requests.post(
        f"{base.rstrip('/')}/chat/completions",
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "x-opencode-session": "f1-video-prototipo",
            "User-Agent": "f1-llm-lab/0.1 (Hermes; proyecto F1)",
        },
        json={"model": modelo, "max_tokens": 1500, "messages": [{"role": "user", "content": contenido}]},
        timeout=180,
    )
    if r.status_code != 200:
        return {"error": f"HTTP {r.status_code}: {r.text[:300]}"}
    datos = r.json()
    mensaje = datos["choices"][0]["message"]
    uso = datos.get("usage", {})
    return {
        "respuesta": mensaje.get("content"),
        "tokens_in": uso.get("prompt_tokens"),
        "tokens_out": uso.get("completion_tokens"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=4, help="fotogramas a enviar")
    parser.add_argument("--ancho", type=int, default=640)
    parser.add_argument("--modelo", default=None, help="modelo de vision (por defecto, el del rol)")
    args = parser.parse_args()

    load_env()
    key = os.environ.get("OPENCODE_API_KEY", "").strip()
    if not key:
        print("FALTA OPENCODE_API_KEY en .env")
        return 1
    base = PROVIDERS["opencode"].base_url

    modelo = args.modelo
    if not modelo:
        from src.common.llm import resolve

        modelo = resolve("vision").model
    print(f"modelo de vision: {modelo} (endpoint {api_flavor(modelo, 'opencode')})")

    print("\n1) generando video sintetico con Pillow + ffmpeg...")
    video = crear_video_sintetico(ancho=args.ancho)
    print(f"   {video.relative_to(ROOT)} ({video.stat().st_size // 1024} KB)")

    print(f"2) extrayendo {args.frames} fotogramas con ffmpeg...")
    frames = extraer_fotogramas(video, args.frames)
    for f in frames:
        print(f"   {f.name} ({f.stat().st_size // 1024} KB)")

    print(f"3) enviando los {len(frames)} fotogramas en UNA peticion...")
    resultado = analizar(frames, modelo, key, base)
    if "error" in resultado:
        print(f"   FALLO: {resultado['error']}")
        return 1

    print("\n=== OBSERVACION DEL MODELO ===")
    print(resultado["respuesta"])
    coste = estimate_cost_usd(modelo, resultado["tokens_in"] or 0, resultado["tokens_out"] or 0)
    print(f"\ntokens: {resultado['tokens_in']} in / {resultado['tokens_out']} out")
    print(f"coste del analisis: ${coste}")
    if resultado["tokens_in"]:
        print(f"coste por fotograma: ${coste / len(frames):.8f}")

    (OUT / "resultado.json").write_text(
        json.dumps({"modelo": modelo, "frames": len(frames), **resultado}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"\nInforme: {(OUT / 'resultado.json').relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
