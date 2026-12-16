"""Triaje de un clip: encuentra las acciones que contiene y las corta por separado.

Para que sirve
--------------
Un clip de 90 segundos de repeticiones puede contener varias acciones distintas, separadas por cortes
de plano. Analizarlo entero con el modelo de vision no sirve: los fotogramas de momentos distintos se
mezclan en una sola secuencia y el modelo inventa una historia que no existe (medido: sobre un clip
donde los coches circulaban con normalidad, `minimax-m3` describio "un accidente multiple con restos y
humo").

Este script hace lo contrario: **primero separa el clip en planos**, y luego pregunta por cada plano
por separado. Asi el modelo solo ve una accion cada vez.

  1. **Segmentar**: el movimiento entre fotogramas delata los CORTES de plano (un corte produce un
     salto enorme de pixeles). Cada tramo entre cortes es un plano.
  2. **Filtrar**: los planos sin movimiento interno (graficos, publico, pista vacia) no pueden contener
     una accion: se descartan sin gastar una sola llamada.
  3. **Preguntar**: solo a los planos candidatos, con pocos fotogramas cada uno.
  4. **Cortar**: los que si contienen incidente, sin recodificar.

Uso:
    uv run python scripts/triaje_clip.py --clip ruta.mp4
    uv run python scripts/triaje_clip.py --clip ruta.mp4 --cortar
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import requests

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.common.llm import PROVIDERS, estimate_cost_usd, load_env, resolve  # noqa: E402
from src.project3_forensic_steward.frames import movimiento_entre  # noqa: E402

SALIDA = RAIZ / "data" / "outputs" / "triaje"

PROMPT = """Estos fotogramas son CONSECUTIVOS y pertenecen al MISMO plano de una carrera, en orden.

Responde SOLO con un objeto JSON:
{
  "hay_incidente": true o false,
  "tipo": "colision, salida de pista, toque leve, adelantamiento, ninguno...",
  "descripcion": "que se ve, en una frase",
  "no_puedo_determinar": "que NO puedes saber con estos fotogramas"
}

Describe UNICAMENTE lo que ves. Si los coches circulan con normalidad, pon `hay_incidente: false`.
NO supongas que ha pasado algo por el contexto: inventar un incidente es mucho peor que decir que no
se ve nada."""


@dataclass
class Plano:
    """Un tramo del clip entre dos cortes de plano."""

    indice: int
    t_ini: float
    t_fin: float
    movimiento_interno: float = 0.0
    veredicto: dict | None = None
    coste: float | None = None
    clip: str | None = None

    @property
    def duracion(self) -> float:
        return self.t_fin - self.t_ini

    def texto(self) -> str:
        return f"plano {self.indice:2d}  t={self.t_ini:6.1f}-{self.t_fin:6.1f}s ({self.duracion:4.1f}s)"


def duracion(v: Path) -> float:
    salida = subprocess.run(["ffmpeg", "-i", str(v)], capture_output=True, text=True).stderr
    for linea in salida.splitlines():
        if "Duration:" in linea:
            h, m, s = linea.split("Duration:")[1].split(",")[0].strip().split(":")
            return int(h) * 3600 + int(m) * 60 + float(s)
    return 0.0


def segmentar(clip: Path, fps: float = 4.0, factor_corte: float = 2.2) -> tuple[list[Plano], float]:
    """Divide el clip en planos usando los cortes de camara.

    Un corte de plano cambia la imagen entera de golpe, asi que el movimiento entre esos dos
    fotogramas es mucho mayor que el normal dentro del plano. El umbral se calcula sobre la propia
    distribucion, no a ojo.
    """
    carpeta = SALIDA / f"{clip.stem}_frames"
    carpeta.mkdir(parents=True, exist_ok=True)
    for viejo in carpeta.glob("*.png"):
        viejo.unlink()
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(clip), "-vf", f"fps={fps},scale=320:-1", "-q:v", "4",
         str(carpeta / "f_%05d.png"), "-loglevel", "error"], capture_output=True,
    )
    rutas = sorted(carpeta.glob("f_*.png"))
    if len(rutas) < 3:
        return [], 0.0

    m = np.array(movimiento_entre(rutas))
    # Un corte esta MUY por encima del movimiento normal del plano. La mediana es la referencia
    # robusta: la media la inflan los propios cortes.
    referencia = float(np.median(m[m > 0])) if (m > 0).any() else 1.0
    umbral = max(referencia * factor_corte, referencia + 8.0)
    cortes = [i for i in range(1, len(m)) if m[i] > umbral]

    planos: list[Plano] = []
    bordes = [0] + cortes + [len(rutas)]
    for k in range(len(bordes) - 1):
        ini, fin = bordes[k], bordes[k + 1] - 1
        if fin <= ini:
            continue
        interno = float(np.median(m[ini + 1 : fin + 1])) if fin > ini else 0.0
        planos.append(Plano(indice=k, t_ini=ini / fps, t_fin=fin / fps, movimiento_interno=interno))
    return planos, umbral


def fotogramas_de(clip: Path, t_ini: float, t_fin: float, n: int = 3) -> list[Path]:
    carpeta = SALIDA / f"{clip.stem}_shots"
    carpeta.mkdir(parents=True, exist_ok=True)
    rutas = []
    for i in range(n):
        t = t_ini + (t_fin - t_ini) * (i + 0.5) / n
        ruta = carpeta / f"s_{int(t * 10):06d}.png"
        subprocess.run(
            ["ffmpeg", "-y", "-ss", f"{t:.2f}", "-i", str(clip), "-frames:v", "1",
             "-vf", "scale=640:-1", str(ruta), "-loglevel", "error"], capture_output=True,
        )
        if ruta.exists():
            rutas.append(ruta)
    return rutas


def evaluar(frames: list[Path], modelo: str = "deepseek-v4-flash-vision-exp") -> dict:
    """Por defecto el modelo FIABLE, no el mas rapido.

    Estaba puesto `minimax-m3` (rapido y barato) y se midio que se INVENTA incidentes en 1 de cada 2
    ejecuciones. Comparar el triaje contra el pipeline usando modelos distintos invalida la
    comparacion: la diferencia que se atribuya a los fotogramas puede ser del modelo.
    """
    resuelto = resolve("vision", model=modelo)
    clave = os.getenv(resuelto.key_env, "").strip()
    if not clave:
        return {"error": f"falta {resuelto.key_env}"}
    contenido: list[dict] = [{"type": "text", "text": PROMPT}]
    for f in frames:
        contenido.append({
            "type": "image_url",
            "image_url": {"url": "data:image/png;base64," + base64.b64encode(f.read_bytes()).decode()},
        })
    cabeceras = {
        "Authorization": f"Bearer {clave}", "Content-Type": "application/json",
        **PROVIDERS[resuelto.provider].extra_headers,
    }
    if PROVIDERS[resuelto.provider].session_header:
        cabeceras[PROVIDERS[resuelto.provider].session_header] = "f1-triaje"
    t0 = time.time()
    try:
        r = requests.post(
            f"{resuelto.base_url.rstrip('/')}/chat/completions", headers=cabeceras,
            json={"model": modelo, "max_tokens": 4000, "messages": [{"role": "user", "content": contenido}]},
            timeout=240,
        )
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)[:120]}
    if r.status_code != 200:
        return {"error": f"HTTP {r.status_code}"}
    cuerpo = r.json()
    if not cuerpo.get("choices"):
        return {"error": "sin choices"}
    mensaje = cuerpo["choices"][0].get("message") or {}
    texto = mensaje.get("content") or ""
    if isinstance(texto, list):
        texto = " ".join(b.get("text", "") for b in texto if isinstance(b, dict))
    uso = cuerpo.get("usage") or {}
    if not texto.strip():
        return {"error": f"no contesto ({uso.get('completion_tokens')} tokens)",
                "coste": estimate_cost_usd(modelo, uso.get("prompt_tokens") or 0, uso.get("completion_tokens") or 0)}
    m = re.search(r"\{.*\}", texto, re.DOTALL)
    datos = None
    if m:
        try:
            datos = json.loads(m.group(0))
        except json.JSONDecodeError:
            datos = None
    return {
        "datos": datos,
        "texto": texto[:400],
        "latencia_s": round(time.time() - t0, 1),
        "coste": estimate_cost_usd(modelo, uso.get("prompt_tokens") or 0, uso.get("completion_tokens") or 0),
    }


def cortar(v: Path, t_ini: float, t_fin: float, destino: Path) -> Path | None:
    """Corte SIN recodificar (copia los streams), como LosslessCut."""
    proceso = subprocess.run(
        ["ffmpeg", "-y", "-ss", f"{t_ini:.2f}", "-i", str(v), "-t", f"{t_fin - t_ini:.2f}",
         "-c", "copy", "-avoid_negative_ts", "make_zero", str(destino), "-loglevel", "error"],
        capture_output=True, text=True,
    )
    if proceso.returncode != 0 or not destino.exists() or destino.stat().st_size == 0:
        return None
    return destino


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--clip", type=Path, required=True)
    parser.add_argument("--fps", type=float, default=4.0)
    parser.add_argument("--min-duracion", type=float, default=1.0, help="planos mas cortos se ignoran")
    parser.add_argument("--min-movimiento", type=float, default=2.0,
                        help="planos con menos movimiento interno no se preguntan (graficos, publico)")
    parser.add_argument("--modelo", default="minimax-m3")
    parser.add_argument("--cortar", action="store_true", help="cortar los planos con incidente")
    args = parser.parse_args()

    load_env()
    if not args.clip.exists():
        print(f"no existe: {args.clip}")
        return 1
    dur = duracion(args.clip)
    print(f"clip: {args.clip.name} | {dur:.1f}s")

    planos, umbral = segmentar(args.clip, args.fps)
    print(f"planos detectados: {len(planos)} (umbral de corte {umbral:.1f})")
    if not planos:
        print("no se pudo segmentar")
        return 1

    candidatos = [p for p in planos if p.duracion >= args.min_duracion and p.movimiento_interno >= args.min_movimiento]
    descartados = len(planos) - len(candidatos)
    print(f"candidatos: {len(candidatos)} | descartados sin movimiento suficiente: {descartados}")
    print("(los descartados no gastan ni una llamada: un plano sin movimiento no puede tener una accion)")
    print()

    gasto = 0.0
    for p in candidatos:
        frames = fotogramas_de(args.clip, p.t_ini, p.t_fin, n=3)
        if not frames:
            continue
        r = evaluar(frames, args.modelo)
        p.veredicto, p.coste = r.get("datos"), r.get("coste")
        if r.get("coste"):
            gasto += r["coste"]
        datos = p.veredicto or {}
        hay = datos.get("hay_incidente")
        if hay:
            marca = "INCIDENTE"
        elif hay is False:
            marca = "sin incidente"
        else:
            marca = f"sin respuesta ({r.get('error', '')[:40]})"
        print(f"  {p.texto()}  mov={p.movimiento_interno:5.1f}  {marca}")
        if datos.get("descripcion"):
            print(f"      -> {str(datos['descripcion'])[:120]}")

    print(f"\ngasto total: ${gasto:.4f} en {len(candidatos)} llamadas")

    if args.cortar:
        SALIDA.mkdir(parents=True, exist_ok=True)
        print("\ncortando los planos con incidente (sin recodificar)...")
        for p in candidatos:
            if not (p.veredicto or {}).get("hay_incidente"):
                continue
            destino = SALIDA / f"{args.clip.stem}_plano{p.indice:02d}.mp4"
            ruta = cortar(args.clip, p.t_ini, p.t_fin, destino)
            if ruta:
                p.clip = str(ruta.relative_to(RAIZ))
                print(f"  {ruta.relative_to(RAIZ)}  {ruta.stat().st_size // 1024} KB  {p.texto()}")

    informe = SALIDA / f"{args.clip.stem}_triaje.json"
    informe.parent.mkdir(parents=True, exist_ok=True)
    informe.write_text(
        json.dumps(
            {
                "clip": str(args.clip), "duracion_s": dur, "umbral_corte": umbral,
                "planos": [
                    {"indice": p.indice, "t_ini": round(p.t_ini, 2), "t_fin": round(p.t_fin, 2),
                     "movimiento": round(p.movimiento_interno, 2), "veredicto": p.veredicto,
                     "clip": p.clip, "coste": p.coste}
                    for p in planos
                ],
            },
            indent=2, ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(f"\ninforme: {informe.relative_to(RAIZ)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
