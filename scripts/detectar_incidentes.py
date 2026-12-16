"""Encuentra incidentes candidatos en una sesion y dibuja su reconstruccion (Hitos 3.1 y 3.2).

    uv run python scripts/detectar_incidentes.py --year 2024 --gp Monza
    uv run python scripts/detectar_incidentes.py --year 2024 --gp Monza --dibujar 3

Por que existe
--------------
Los hitos 3.1 y 3.2 son la parte del proyecto que **no depende de metraje externo**: con los datos
publicos de posicion se pueden (a) encontrar los momentos que merecen mirarse y (b) DIBUJARLOS. El
video de F1 esta protegido y las decisiones de la FIA no traen imagenes del incidente, asi que esta es
la via limpia de tener "fotogramas de un incidente" — y ademas son originales del proyecto.

Lo que NO hace, y lo dice en cada salida: **no confirma contactos**. Los datos avanzan en saltos de
11,8 m y un coche mide 5,6 m. El detector propone; el video confirma.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.project2_race_engineer import telemetry as T  # noqa: E402
from src.project3_forensic_steward.incidents import RESOLUCION_M, detectar  # noqa: E402
from src.project3_forensic_steward.reconstruccion import animar, render  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--year", type=int, default=2024)
    parser.add_argument("--gp", default="Monza")
    parser.add_argument("--sesion", default="R")
    parser.add_argument("--umbral", type=float, default=25.0, help="umbral de proximidad en metros")
    parser.add_argument("--dibujar", type=int, default=0, help="cuantos candidatos dibujar (PNG + GIF)")
    parser.add_argument("--tipo", choices=["proximidad", "salida_de_pista"], default="proximidad")
    parser.add_argument("--salida", type=Path, default=None, help="JSON con los candidatos")
    args = parser.parse_args()

    print(f"Cargando {args.year} {args.gp} {args.sesion}...")
    sesion = T.load_session(args.year, args.gp, args.sesion, telemetry=True)

    print("Buscando incidentes candidatos (sin LLM, coste $0)...")
    resultado = detectar(sesion, umbral_proximidad_m=args.umbral)

    por_tipo = Counter(c.tipo for c in resultado["candidatos"])
    print(f"\npilotos con posicion valida: {resultado['pilotos']}")
    print(f"candidatos: {len(resultado['candidatos'])}  ({dict(por_tipo)})")
    print(f"artefactos descartados: {len(resultado['descartes'])}")
    print(f"umbrales: proximidad {resultado['umbral_proximidad_m']:.0f} m | "
          f"desviacion {resultado['umbral_desviacion_m']:.0f} m")
    print()
    for aviso in resultado["avisos"]:
        print(f"  · {aviso}")

    print(f"\n=== {args.tipo.upper()}: los 12 mas relevantes ===")
    candidatos = [c for c in resultado["candidatos"] if c.tipo == args.tipo]
    if args.tipo == "proximidad":
        candidatos.sort(key=lambda c: c.distancia_m)
    else:
        candidatos.sort(key=lambda c: -(c.desviacion_m or 0))
    for c in candidatos[:12]:
        print(f"  {c.texto()}")

    if args.dibujar:
        print(f"\n=== reconstruccion de los {args.dibujar} primeros ===")
        for c in candidatos[: args.dibujar]:
            try:
                png = render(sesion, c)
                gif = animar(sesion, c)
            except Exception as exc:  # noqa: BLE001 - un candidato sin datos no debe cortar el resto
                print(f"  no se pudo dibujar {c.texto()}: {exc}")
                continue
            print(f"  {c.texto()}")
            print(f"    {png.relative_to(RAIZ)}  {png.stat().st_size // 1024} KB")
            print(f"    {gif.relative_to(RAIZ)}  {gif.stat().st_size // 1024} KB")

    # Se resuelve SIEMPRE a absoluta: `--salida` relativa hacia que `relative_to(RAIZ)` comparase una
    # ruta relativa con una absoluta y lanzase ValueError al imprimir, DESPUES de escribir el fichero.
    # El resultado era un traceback con el informe ya en disco: quien lo lee cree que no produjo nada.
    destino = Path(args.salida).resolve() if args.salida else (
        RAIZ / "data" / "outputs" / f"candidatos_{args.year}_{args.gp}.json"
    )
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(
        json.dumps(
            {
                "sesion": f"{args.year} {args.gp} {args.sesion}",
                "pilotos": resultado["pilotos"],
                "umbral_proximidad_m": resultado["umbral_proximidad_m"],
                "umbral_desviacion_m": resultado["umbral_desviacion_m"],
                "resolucion_m": RESOLUCION_M,
                "avisos": resultado["avisos"],
                "candidatos": [c.como_dict() for c in resultado["candidatos"]],
                "descartes": resultado["descartes"],
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    # `relative_to` solo si de verdad esta dentro del repo: una ruta de fuera es legitima y no debe
    # tumbar el script por un mensaje.
    try:
        etiqueta = destino.relative_to(RAIZ)
    except ValueError:
        etiqueta = destino
    print(f"\nInforme: {etiqueta}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
