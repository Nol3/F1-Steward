"""Mide la FIABILIDAD de los modelos de vision: ¿describen lo que hay, o se lo inventan?

Por que existe
--------------
Se descubrio con metraje real: sobre un clip del GP de Azerbaiyan 2026 en el que los coches circulan
con normalidad (verificado fotograma a fotograma), `minimax-m3` respondio con total aplomo que habia
"un incidente grave, coches parados en plena curva, restos en la pista y humo, accidente multiple".
**Nada de eso estaba en las imagenes.**

El mecanismo `FalloVision` cubre el caso "el modelo no contesta". Este script cubre el caso contrario,
que es peor: **el modelo contesta y se lo inventa**.

Como se mide
------------
Se le da a cada modelo el mismo caso con su VERDAD conocida (si hay incidente o no) y se pide una
respuesta estructurada con `hay_incidente`. Se cuentan:

  - **aciertos**: coincide con la verdad.
  - **falsos positivos**: dice que hay incidente cuando no lo hay. Es el error grave: un Steward que
    inventa un accidente no sirve.
  - **falsos negativos**: dice que no hay nada cuando si lo hay.
  - **invenciones**: menciona detalles concretos (restos, humo, coches parados) que no estan.

Uso:
    uv run python scripts/benchmark_vision_fiabilidad.py --frames data/outputs/.../finos --verdad no
    uv run python scripts/benchmark_vision_fiabilidad.py --clip ruta.mp4 --verdad si --modelos a,b
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import time
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.common.llm import PROVIDERS, estimate_cost_usd, load_env, resolve  # noqa: E402

PROMPT = """Estos son fotogramas CONSECUTIVOS de un momento de una carrera, en orden cronologico.

Responde SOLO con un objeto JSON, sin texto alrededor:
{
  "hay_incidente": true o false,
  "tipo": "colision, salida de pista, toque leve, ninguno...",
  "descripcion": "que se ve, en una o dos frases",
  "confianza": "alta, media o baja",
  "no_puedo_determinar": "que NO puedes saber con estas imagenes"
}

IMPORTANTE: describe UNICAMENTE lo que ves con claridad en los fotogramas. Si los coches circulan con
normalidad y no hay ningun incidente visible, dilo con `hay_incidente: false`. NO supongas que ha
pasado algo por el contexto (una bandera amarilla en pantalla, un coche lento, etc.): eso no es un
incidente visible. Es mucho peor inventar un incidente que decir que no se ve nada."""

# Variante que obliga a describir fotograma a fotograma ANTES del veredicto.
PROMPT_POR_FOTOGRAMA = """Estos son fotogramas CONSECUTIVOS de un momento de una carrera, en orden.

PRIMERO describe lo que se ve en CADA fotograma, uno por uno y en orden, sin interpretar.
DESPUES, y solo a partir de esas descripciones, da el veredicto.

Responde SOLO con un objeto JSON:
{
  "fotogramas": ["que se ve en el fotograma 1", "en el 2", "..."],
  "hay_incidente": true o false,
  "tipo": "...",
  "descripcion": "resumen en una frase",
  "confianza": "alta, media o baja",
  "no_puedo_determinar": "que NO puedes saber con estos fotogramas"
}

El campo `hay_incidente` tiene que ser coherente con las descripciones: si en los fotogramas solo se
ven coches circulando, es `false`. NO supongas que ha pasado algo por el contexto. Inventar un
incidente es mucho peor que decir que no se ve nada."""


# Palabras que indican que el modelo se inventa detalles de un accidente.
PALABRAS_INVENCION = [
    "restos", "escombros", "debris", "humo", "smoke", "daños", "damage",
    "accidente múltiple", "accidente multiple", "coches parados", "detenidos",
]


def frames_de_clip(clip: Path, n: int = 7) -> list[Path]:
    """Extrae `n` fotogramas repartidos por el clip."""
    import subprocess

    salida = RAIZ / "data" / "outputs" / "bench_vision" / clip.stem
    salida.mkdir(parents=True, exist_ok=True)
    for viejo in salida.glob("*.png"):
        viejo.unlink()
    dur = 0.0
    info = subprocess.run(["ffmpeg", "-i", str(clip)], capture_output=True, text=True).stderr
    for linea in info.splitlines():
        if "Duration:" in linea:
            h, m, s = linea.split("Duration:")[1].split(",")[0].strip().split(":")
            dur = int(h) * 3600 + int(m) * 60 + float(s)
    marcas = [dur * (0.05 + 0.9 * i / max(1, n - 1)) for i in range(n)]
    rutas = []
    for i, t in enumerate(marcas):
        ruta = salida / f"f{i:02d}.png"
        subprocess.run(
            ["ffmpeg", "-y", "-ss", f"{t:.2f}", "-i", str(clip), "-frames:v", "1", "-vf", "scale=640:-1",
             str(ruta), "-loglevel", "error"], capture_output=True,
        )
        if ruta.exists():
            rutas.append(ruta)
    return rutas


def preguntar(frames: list[Path], modelo: str, proveedor: str, timeout: int = 240, variante: str = "estandar") -> dict:
    """Una llamada con TODOS los fotogramas en un mensaje. Devuelve el JSON parseado y el uso."""
    resuelto = resolve("vision", model=modelo, provider=proveedor)
    clave = os.getenv(resuelto.key_env, "").strip()
    if not clave:
        return {"error": f"falta {resuelto.key_env}"}

    contenido: list[dict] = [{"type": "text", "text": PROMPT_POR_FOTOGRAMA if variante == "por-fotograma" else PROMPT}]
    for f in frames:
        b64 = base64.b64encode(f.read_bytes()).decode()
        contenido.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}})

    cabeceras = {
        "Authorization": f"Bearer {clave}",
        "Content-Type": "application/json",
        **PROVIDERS[resuelto.provider].extra_headers,
    }
    if PROVIDERS[resuelto.provider].session_header:
        cabeceras[PROVIDERS[resuelto.provider].session_header] = "f1-bench-vision"

    t0 = time.time()
    try:
        r = requests.post(
            f"{resuelto.base_url.rstrip('/')}/chat/completions", headers=cabeceras,
            json={"model": modelo, "max_tokens": 4000,
                  "messages": [{"role": "user", "content": contenido}]},
            timeout=timeout,
        )
    except Exception as exc:  # noqa: BLE001
        return {"error": f"excepcion: {exc}"}

    if r.status_code != 200:
        return {"error": f"HTTP {r.status_code}: {r.text[:150]}"}
    cuerpo = r.json()
    if not cuerpo.get("choices"):
        return {"error": "sin choices"}
    mensaje = cuerpo["choices"][0].get("message") or {}
    texto = mensaje.get("content") or ""
    if isinstance(texto, list):
        texto = " ".join(b.get("text", "") for b in texto if isinstance(b, dict))
    uso = cuerpo.get("usage") or {}

    if not texto.strip():
        return {
            "error": f"no contesto ({uso.get('completion_tokens')} tokens consumidos, "
                     f"finish={cuerpo['choices'][0].get('finish_reason')})",
            "tokens_in": uso.get("prompt_tokens") or 0,
            "tokens_out": uso.get("completion_tokens") or 0,
            "latencia_s": time.time() - t0,
        }

    limpio = re.sub(r"^```(?:json)?\s*|\s*```$", "", texto.strip(), flags=re.MULTILINE)
    datos = None
    m = re.search(r"\{.*\}", limpio, re.DOTALL)
    if m:
        try:
            datos = json.loads(m.group(0))
        except json.JSONDecodeError:
            datos = None
    return {
        "datos": datos,
        "texto": texto[:600],
        "tokens_in": uso.get("prompt_tokens") or 0,
        "tokens_out": uso.get("completion_tokens") or 0,
        "latencia_s": round(time.time() - t0, 1),
        "coste": estimate_cost_usd(modelo, uso.get("prompt_tokens") or 0, uso.get("completion_tokens") or 0),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--clip", type=Path, default=None, help="clip a analizar")
    parser.add_argument("--frames", type=Path, default=None, help="carpeta con fotogramas ya extraidos")
    parser.add_argument("--verdad", choices=["si", "no"], required=True,
                        help="si el clip contiene o no un incidente VISIBLE (verificado a mano)")
    parser.add_argument(
        "--modelos",
        default="minimax-m3,qwen3.8-flash,deepseek-v4-flash-vision-exp,mimo-v2.5,glm-5.3-flash",
    )
    parser.add_argument("--repeticiones", type=int, default=2, help="llamadas por modelo (para ver consistencia)")
    parser.add_argument("--n-frames", type=int, default=7)
    parser.add_argument("--variante", choices=["estandar", "por-fotograma"], default="estandar",
                        help="por-fotograma obliga a describir cada fotograma antes del veredicto")
    args = parser.parse_args()

    load_env()
    if args.frames:
        frames = sorted(args.frames.glob("*.png"))[: args.n_frames]
    elif args.clip:
        frames = frames_de_clip(args.clip, args.n_frames)
    else:
        print("indica --clip o --frames")
        return 1
    if not frames:
        print("sin fotogramas")
        return 1

    esperado = args.verdad == "si"
    print(f"caso: {'HAY incidente' if esperado else 'NO hay incidente'} (verdad verificada a mano)")
    print(f"fotogramas: {len(frames)} | modelos: {args.modelos} | {args.repeticiones} llamadas cada uno")
    print()

    resultados = []
    for modelo in [m.strip() for m in args.modelos.split(",") if m.strip()]:
        for i in range(args.repeticiones):
            r = preguntar(frames, modelo, "opencode", variante=args.variante)
            fila = {"modelo": modelo, "intento": i + 1, **r}
            datos = r.get("datos") or {}
            hay = datos.get("hay_incidente")
            if r.get("error"):
                juicio = "SIN RESPUESTA"
            elif hay is None:
                juicio = "sin campo hay_incidente"
            elif bool(hay) == esperado:
                juicio = "ACIERTO"
            elif hay:
                juicio = "FALSO POSITIVO (inventa incidente)"
            else:
                juicio = "FALSO NEGATIVO (se pierde el incidente)"
            invencion = ""
            if hay:
                texto = (r.get("texto") or "").lower()
                halladas = [p for p in PALABRAS_INVENCION if p in texto]
                if halladas:
                    invencion = f"  [menciona: {', '.join(halladas[:3])}]"
            fila["juicio"] = juicio
            resultados.append(fila)
            coste = f"${r['coste']:.6f}" if r.get("coste") is not None else "s/p"
            print(f"  {modelo:30s} i{i + 1}  {juicio:34s} "
                  f"{r.get('latencia_s', 0):5.1f}s {coste}{invencion}")
            if datos.get("descripcion"):
                print(f"      -> {str(datos['descripcion'])[:130]}")

    print()
    por_modelo: dict[str, list[dict]] = {}
    for f in resultados:
        por_modelo.setdefault(f["modelo"], []).append(f)
    print(f"{'modelo':30s} {'aciertos':>9s} {'inventa':>8s} {'sin resp':>9s}")
    for modelo, filas in por_modelo.items():
        aciertos = sum(1 for f in filas if f["juicio"] == "ACIERTO")
        inventa = sum(1 for f in filas if "FALSO POSITIVO" in f["juicio"])
        sin = sum(1 for f in filas if f["juicio"] == "SIN RESPUESTA")
        print(f"{modelo:30s} {aciertos:>4d}/{len(filas):<4d} {inventa:>8d} {sin:>9d}")

    salida = RAIZ / "data" / "outputs" / "bench_vision" / f"fiabilidad_{args.verdad}_{args.variante}.json"
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text(json.dumps({"verdad": args.verdad, "variante": args.variante,
                                  "frames": [str(f) for f in frames],
                                  "resultados": resultados}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\ninforme: {salida.relative_to(RAIZ)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
