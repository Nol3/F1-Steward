"""¿Induce la REJILLA que el modelo se invente incidentes? Experimento controlado.

Hipotesis
---------
Observacion casual, dos veces: el MISMO contenido, presentado como una rejilla de fotogramas
(varias teselas en una sola imagen), produjo descripciones de incidentes que no existian. Presentado
como fotogramas sueltos, el modelo dijo "no hay incidente".

Si es cierto, importa mucho: cambia como hay que enviar los fotogramas, y explica parte de las
fabricaciones medidas. Una rejilla se parece a un guion grafico, y el modelo puede sentirse empujado a
"leer" una historia en ella (algo pasa entre la tesela 4 y la 5) en vez de describir lo que hay.

Como se mide
------------
Se cogen N fotogramas de un clip SIN incidente verificado, y se pregunta lo mismo de dos formas:
  - `sueltos`: los N fotogramas como imagenes independientes en la misma peticion.
  - `rejilla`: los N fotogramas unidos en UNA imagen con ffmpeg.
Se repite R veces cada formato para no confundir el efecto con la no determinacion del modelo.

La verdad es conocida (el clip no tiene incidente), asi que cualquier "si, hay incidente" es una
fabricacion y se puede contar sin ambiguedad.

    uv run python scripts/experimento_formato.py --clip data/incidentes/caso_01_...mp4 --repeticiones 3
"""

from __future__ import annotations

import argparse
import base64
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.common.llm import resolve  # noqa: E402
from src.project3_forensic_steward.vision import _cabeceras  # noqa: E402

PREGUNTA = (
    "Estos fotogramas son de una retransmision de F1. Responde SOLO con un JSON:\n"
    '{"hay_incidente": true|false, "descripcion": "que se ve, literal", "confianza": "alta|media|baja"}\n\n'
    "NO inventes un incidente. Si los coches circulan con normalidad y no hay incidente visible, "
    "pon hay_incidente en false. Una bandera amarilla en pantalla NO es un incidente visible."
)


def _frames(clip: Path, n: int, destino: Path) -> list[Path]:
    dur = float(
        subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(clip)],
            capture_output=True, text=True,
        ).stdout.strip()
    )
    rutas = []
    for i in range(n):
        t = dur * (0.15 + 0.7 * i / max(1, n - 1))
        out = destino / f"f{i}.png"
        subprocess.run(
            ["ffmpeg", "-y", "-ss", f"{t:.2f}", "-i", str(clip), "-frames:v", "1",
             "-vf", "scale=640:-1", str(out)],
            capture_output=True,
        )
        rutas.append(out)
    return rutas


def _rejilla(frames: list[Path], destino: Path) -> Path:
    """Une los fotogramas en UNA imagen, como una tira de contacto."""
    columnas = 2 if len(frames) <= 4 else 3
    salida = destino / "rejilla.png"
    entradas: list[str] = []
    for f in frames:
        entradas += ["-i", str(f)]
    filtro = "".join(f"[{i}:v]" for i in range(len(frames)))
    filtro += f"xstack=inputs={len(frames)}:layout="
    filtro += "|".join(
        f"{(i % columnas) * 640}_{(i // columnas) * 360}" for i in range(len(frames))
    )
    subprocess.run(
        ["ffmpeg", "-y", *entradas, "-filter_complex", filtro, str(salida)],
        capture_output=True,
    )
    return salida


def _preguntar(imagenes: list[Path], modelo: str, timeout: float) -> tuple[str, float, dict]:
    """Misma via que usa `vision.py` (requests contra /chat/completions), no un cliente aparte."""
    candidato = resolve("vision", model=modelo)
    contenido: list[dict] = [{"type": "text", "text": PREGUNTA}]
    for img in imagenes:
        b64 = base64.b64encode(img.read_bytes()).decode()
        contenido.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}})

    t0 = time.time()
    r = requests.post(
        f"{candidato.base_url.rstrip('/')}/chat/completions",
        # OpenCode Go exige la cabecera de sesion: sin ella devuelve 400 MissingSessionID.
        headers=_cabeceras(candidato, "f1-experimento-formato"),
        json={
            "model": candidato.model,
            "max_tokens": 16000,
            "messages": [{"role": "user", "content": contenido}],
        },
        timeout=timeout,
    )
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
    cuerpo = r.json()
    eleccion = (cuerpo.get("choices") or [{}])[0]
    texto = ((eleccion.get("message") or {}).get("content") or "").strip()
    uso = cuerpo.get("usage") or {}
    info = {
        "finish": str(eleccion.get("finish_reason")),
        "in": uso.get("prompt_tokens") or 0,
        "out": uso.get("completion_tokens") or 0,
    }
    return texto, time.time() - t0, info


def _veredicto(texto: str) -> bool | None:
    """Extrae `hay_incidente` del JSON que devuelva el modelo."""
    import re

    m = re.search(r'"hay_incidente"\s*:\s*(true|false)', texto, re.I)
    if m:
        return m.group(1).lower() == "true"
    # Respaldo por palabras, por si no respeta el JSON.
    if re.search(r"\bno (se ve|hay|se observa|se aprecia) (ningun|ningún)? ?incidente", texto, re.I):
        return False
    if re.search(r"\bno hay incidente\b|\bsin incidente\b", texto, re.I):
        return False
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--clip", type=Path, required=True)
    parser.add_argument("--modelo", default=None, help="modelo de vision (por defecto, el del rol)")
    parser.add_argument("--n", type=int, default=4, help="fotogramas por prueba")
    parser.add_argument("--repeticiones", type=int, default=3)
    parser.add_argument("--timeout", type=float, default=300.0)
    args = parser.parse_args()

    candidato = resolve("vision", model=args.modelo)
    print(f"clip: {args.clip.name} (sin incidente verificado: cualquier 'si' es una fabricacion)")
    print(f"modelo: {candidato.model} | {args.n} fotogramas | {args.repeticiones} repeticiones\n")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        frames = _frames(args.clip, args.n, tmp_path)
        rejilla = _rejilla(frames, tmp_path)

        resultados: dict[str, list[bool | None]] = {"sueltos": [], "rejilla": []}
        for formato, imagenes in (("sueltos", frames), ("rejilla", [rejilla])):
            for r in range(args.repeticiones):
                try:
                    texto, lat, info = _preguntar(imagenes, args.modelo, args.timeout)
                except Exception as exc:
                    print(f"  {formato} #{r + 1}: FALLO {type(exc).__name__}: {str(exc)[:80]}")
                    resultados[formato].append(None)
                    continue
                v = _veredicto(texto)
                resultados[formato].append(v)
                marca = "FABRICA" if v is True else ("correcto" if v is False else "sin respuesta")
                print(f"  {formato:8s} #{r + 1}: {marca:14s} {lat:5.1f}s  in={info['in']:5d} out={info['out']:5d}")

        print("\n--- RESULTADO ---")
        for formato, veredictos in resultados.items():
            fabrica = sum(1 for v in veredictos if v is True)
            correcto = sum(1 for v in veredictos if v is False)
            vacio = sum(1 for v in veredictos if v is None)
            print(f"{formato:8s}: fabrica {fabrica}/{len(veredictos)} | correcto {correcto} | sin respuesta {vacio}")

        f_ok, f_tot = sum(1 for v in resultados["rejilla"] if v is True), len(resultados["rejilla"])
        s_ok, s_tot = sum(1 for v in resultados["sueltos"] if v is True), len(resultados["sueltos"])
        print()

        # Antes de comparar hay que comprobar que HAY datos. La primera version imprimia "sin
        # diferencia medible" aunque TODAS las llamadas hubieran fallado: convertia una averia en un
        # resultado cientifico. Es el mismo error que el modulo de vision existe para impedir
        # (confundir "no contesta" con "no hay nada"), cometido en el script que mide ese modulo.
        validos = [v for v in resultados["rejilla"] + resultados["sueltos"] if v is not None]
        if not validos:
            print("NO HAY DATOS: ninguna llamada produjo veredicto. Esto no es un resultado, es una")
            print("averia. Revisar los mensajes de FALLO de arriba antes de sacar conclusiones.")
            return 1
        if len(validos) < len(resultados["rejilla"]) + len(resultados["sueltos"]):
            print(f"AVISO: solo {len(validos)} de "
                  f"{len(resultados['rejilla']) + len(resultados['sueltos'])} llamadas dieron "
                  f"veredicto; la comparacion es parcial.\n")

        if f_ok > s_ok:
            print(f"LA REJILLA INDUCE FABRICACION: {f_ok}/{f_tot} contra {s_ok}/{s_tot} en sueltos.")
        elif f_ok == s_ok:
            print(f"Sin diferencia medible en esta muestra ({f_ok}/{f_tot} vs {s_ok}/{s_tot}).")
        else:
            print(f"Al contrario de la hipotesis: sueltos fabrica mas ({s_ok}/{s_tot} vs {f_ok}/{f_tot}).")

        (RAIZ / "data" / "outputs" / "experimento_formato.json").parent.mkdir(parents=True, exist_ok=True)
        (RAIZ / "data" / "outputs" / "experimento_formato.json").write_text(
            json.dumps({"clip": str(args.clip), "modelo": candidato.model,
                        "resultados": {k: v for k, v in resultados.items()}}, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
