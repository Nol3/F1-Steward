"""Mide de que se compone el coste de analizar un video (Hito 3.8, Fase 2).

Para que sirve
--------------
El prototipo costo $0,00034 con 4 fotogramas, pero ese numero no dice DONDE se va el dinero. Sin
saberlo, "optimizar costes" es adivinar. Este script mide por separado:

  1. La curva RESOLUCION -> tokens de entrada. Los tokens de una imagen dependen de su area, asi que
     bajar la resolucion es la palanca mas obvia... hasta que el modelo deja de ver el contacto.
  2. El peso de la SALIDA frente a la entrada. En este modelo la salida cuesta el DOBLE por token, y
     en el prototipo la salida (776) era casi tanta como la entrada (900): puede ser el mayor gasto.
  3. El efecto de un esquema de salida MAS CORTO (menos campos, valores acotados).

Uso:
    uv run python scripts/benchmark_video_cost.py
    uv run python scripts/benchmark_video_cost.py --resoluciones 1280x720,640x360 --frames 4
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
from pathlib import Path

import requests
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from prototipo_video_incidente import OUT, crear_video_sintetico, extraer_fotogramas  # noqa: E402

from src.common.llm import PROVIDERS, estimate_cost_usd, load_env, resolve  # noqa: E402

# Esquema largo (el del prototipo) frente a uno corto: valores acotados y sin prosa.
PROMPT_LARGO = (
    "Estos son fotogramas consecutivos de un incidente de carrera, en orden. "
    "Describe QUE OCURRE en la secuencia: que coches hay, como se mueven, si hay contacto, "
    "en que instante y quien parece responsable. "
    "Responde en JSON con las claves: resumen, contacto (true/false), "
    "instante_contacto, coches_implicados, posible_responsable, y que NO puedes determinar "
    "con estas imagenes."
)

PROMPT_CORTO = (
    "Fotogramas consecutivos de un incidente, en orden. Responde SOLO con JSON, sin texto extra: "
    '{"que":"<=12 palabras","contacto":bool,"t":"segundos o null","coches":["rojo","azul"],'
    '"culpable":"color|null","duda":"<=8 palabras"}'
)


def _preparar(frames: list[Path], resolucion: tuple[int, int] | None) -> list[Path]:
    """Reescala los fotogramas si hace falta, para medir el efecto de la resolucion."""
    if not resolucion:
        return frames
    destino = OUT / f"frames_{resolucion[0]}x{resolucion[1]}"
    destino.mkdir(exist_ok=True)
    salidas = []
    for f in frames:
        ruta = destino / f.name
        Image.open(f).convert("RGB").resize(resolucion, Image.LANCZOS).save(ruta, optimize=True)
        salidas.append(ruta)
    return salidas


def medir(frames: list[Path], prompt: str, modelo: str, key: str, base: str) -> dict:
    contenido: list[dict] = [{"type": "text", "text": prompt}]
    for f in frames:
        b64 = base64.b64encode(f.read_bytes()).decode()
        contenido.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}})

    r = requests.post(
        f"{base.rstrip('/')}/chat/completions",
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "x-opencode-session": "f1-bench-coste",
            "User-Agent": "f1-llm-lab/0.1 (Hermes; proyecto F1)",
        },
        json={"model": modelo, "max_tokens": 1500, "messages": [{"role": "user", "content": contenido}]},
        timeout=180,
    )
    if r.status_code != 200:
        return {"error": f"HTTP {r.status_code}: {r.text[:200]}"}
    datos = r.json()
    uso = datos.get("usage", {})
    entrada, salida = uso.get("prompt_tokens", 0), uso.get("completion_tokens", 0)
    kb = sum(f.stat().st_size for f in frames) // 1024
    return {
        "tokens_in": entrada,
        "tokens_out": salida,
        "kb_enviados": kb,
        "coste_usd": round(estimate_cost_usd(modelo, entrada, salida), 8),
        "respuesta": (datos["choices"][0]["message"].get("content") or "")[:400],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=4)
    parser.add_argument(
        "--resoluciones",
        default="1280x720,640x360,320x180",
        help="lista ancho x alto; vacio para usar los fotogramas tal cual",
    )
    parser.add_argument("--modelo", default=None)
    args = parser.parse_args()

    load_env()
    key = os.environ.get("OPENCODE_API_KEY", "").strip()
    if not key:
        print("FALTA OPENCODE_API_KEY en .env")
        return 1
    base = PROVIDERS["opencode"].base_url
    modelo = args.modelo or resolve("vision").model

    video = OUT / "incidente_sintetico.mp4"
    if not video.exists():
        video = crear_video_sintetico()
    frames = extraer_fotogramas(video, args.frames)
    original = Image.open(frames[0]).size

    print(f"modelo: {modelo}")
    print(f"video: {video.name} | fotogramas: {len(frames)} | resolucion original: {original[0]}x{original[1]}")
    print(f"precio del modelo: entrada ${estimate_cost_usd(modelo, 1_000_000, 0)}/M tok, "
          f"salida ${estimate_cost_usd(modelo, 0, 1_000_000)}/M tok\n")

    resultados: list[dict] = []
    resoluciones: list[tuple[int, int] | None] = [None]
    if args.resoluciones:
        for par in args.resoluciones.split(","):
            ancho, alto = par.lower().split("x")
            resoluciones.append((int(ancho), int(alto)))

    for resolucion in resoluciones:
        etiqueta = f"{resolucion[0]}x{resolucion[1]}" if resolucion else f"{original[0]}x{original[1]} (original)"
        preparados = _preparar(frames, resolucion)
        for nombre, prompt in (("largo", PROMPT_LARGO), ("corto", PROMPT_CORTO)):
            r = medir(preparados, prompt, modelo, key, base)
            if "error" in r:
                print(f"{etiqueta:20s} {nombre:6s} FALLO: {r['error']}")
                continue
            coste_ent = estimate_cost_usd(modelo, r["tokens_in"], 0)
            coste_sal = estimate_cost_usd(modelo, 0, r["tokens_out"])
            r.update({"resolucion": etiqueta, "prompt": nombre, "coste_in": coste_ent, "coste_out": coste_sal})
            resultados.append(r)
            print(
                f"{etiqueta:20s} {nombre:6s} in={r['tokens_in']:5d} out={r['tokens_out']:4d} "
                f"${r['coste_usd']:.6f}  (entrada {coste_ent / r['coste_usd'] * 100:4.1f}% "
                f"| salida {coste_sal / r['coste_usd'] * 100:4.1f}%)  {r['kb_enviados']} KB"
            )

    if resultados:
        base_ref = next((r for r in resultados if r["prompt"] == "largo" and "original" in r["resolucion"]), None)
        barato = min(resultados, key=lambda r: r["coste_usd"])
        print(f"\nreferencia (original + prompt largo): ${base_ref['coste_usd']:.6f}" if base_ref else "")
        print(f"mas barato ({barato['resolucion']}, prompt {barato['prompt']}): ${barato['coste_usd']:.6f}")
        if base_ref:
            # Ojo con la direccion del porcentaje: antes decia "ahorro: 99 %" cuando el ahorro real
            # era del 1 % (confundia "cuesta el 99 % del original" con "ahorra el 99 %").
            proporcion = barato["coste_usd"] / base_ref["coste_usd"] * 100
            print(
                f"el mas barato cuesta el {proporcion:.0f}% del original "
                f"(ahorro del {100 - proporcion:.0f}%)"
            )

    (OUT / "benchmark_coste.json").write_text(
        json.dumps({"modelo": modelo, "frames": len(frames), "mediciones": resultados}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"\nInforme: {(OUT / 'benchmark_coste.json').relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
