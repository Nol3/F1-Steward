"""Sonda: como es de verdad la metrica de movimiento, a resolucion temporal suficiente.

Por que existe
--------------
La pasada de localizacion usa **24 fotogramas sobre el clip entero**. En el clip de los McLaren
(150 s) eso es **uno cada 6,25 s**, y con esa separacion es imposible distinguir un corte de camara
(que dura 1/25 s) de una accion (que dura varios segundos): el "pico" es simplemente la muestra que
cayo cerca.

La hipotesis escrita en `docs/hallazgos_deteccion_singapur.md` y sin probar es que el discriminador
tiene que ser **temporal**: un corte es un pico AISLADO (las muestras vecinas son bajas, porque antes y
despues son dos planos estables), mientras que una accion deja varias muestras seguidas altas.

Esto lo mide. Extrae a 1 fps en UNA llamada de ffmpeg (no una por fotograma) y saca el perfil.

    uv run python scripts/sonda_perfil_movimiento.py data/incidentes/caso_D_singapur_mclaren_v20.mp4
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.project3_forensic_steward.frames import movimiento_entre  # noqa: E402


def extraer_a_fps(video: Path, fps: float, destino: Path, ancho: int = 160) -> list[Path]:
    """Extrae TODO el video a `fps` en una sola llamada de ffmpeg.

    Una llamada por fotograma (como hace `frames._extraer_uno`) tarda muchisimo en un clip largo; con
    `-vf fps=N` ffmpeg saca todos de una pasada.
    """
    destino.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(video),
         "-vf", f"fps={fps},scale={ancho}:-1", str(destino / "f%05d.png")],
        check=True, capture_output=True,
    )
    return sorted(destino.glob("f*.png"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video", type=Path)
    parser.add_argument("--fps", type=float, default=1.0)
    parser.add_argument("--top", type=int, default=15, help="cuantos picos listar")
    parser.add_argument("--centro", type=float, default=None,
                        help="instante esperado del incidente (el centro del corte). Si se da, se "
                             "compara el pico global con el pico DENTRO de la ventana")
    parser.add_argument("--margen", type=float, default=20.0,
                        help="segundos a cada lado del centro esperado")
    args = parser.parse_args()

    if not args.video.exists():
        print(f"no existe: {args.video}")
        return 1

    with tempfile.TemporaryDirectory() as tmp:
        rutas = extraer_a_fps(args.video, args.fps, Path(tmp))
        if len(rutas) < 3:
            print(f"solo {len(rutas)} fotogramas extraidos: no hay perfil que medir")
            return 1
        metricas = movimiento_entre(rutas)

    # La metrica i-esima es la diferencia entre el fotograma i-1 y el i: se le asigna el instante i.
    tiempos = [i / args.fps for i in range(1, len(rutas))]
    metricas = metricas[: len(tiempos)]

    print(f"{args.video.name}: {len(rutas)} fotogramas a {args.fps} fps "
          f"({len(rutas) / args.fps:.1f} s de perfil)")
    print(f"movimiento  min={min(metricas):.4f}  mediana={float(np.median(metricas)):.4f}  "
          f"max={max(metricas):.4f}")
    print()

    # --- El discriminador temporal: ¿el pico esta AISLADO? ---
    # Para cada muestra, se compara con sus vecinas. Un corte tiene vecinas bajas; una accion no.
    filas = []
    for i, (t, m) in enumerate(zip(tiempos, metricas, strict=True)):
        vecinos = [metricas[j] for j in (i - 1, i + 1) if 0 <= j < len(metricas)]
        med_vec = float(np.median(vecinos)) if vecinos else 0.0
        # `soporte` = cuanto de alto sigue estando alrededor, en fraccion del propio pico.
        soporte = med_vec / m if m > 0 else 0.0
        filas.append((t, m, med_vec, soporte, 1 if med_vec >= 0.5 * m else 0))
    filas.sort(key=lambda f: -f[1])

    print(f"{'t (s)':>8} {'movim.':>8} {'vecinas':>8} {'soporte':>8}  ¿acompanado?")
    print("-" * 52)
    for t, m, med_vec, soporte, acompanado in filas[: args.top]:
        marca = "ACCION (varias seguidas)" if acompanado else "AISLADO (corte?)"
        print(f"{t:>8.1f} {m:>8.4f} {med_vec:>8.4f} {soporte:>8.2f}  {marca}")

    print()
    aislados = sum(1 for f in filas[: args.top] if not f[4])
    print(f"De los {args.top} picos mayores, {aislados} estan AISLADOS y {args.top - aislados} acompanados.")
    print()

    # --- Lo que de verdad decide: ¿se usa el dato que ya se tiene? ---
    # El clip se corta ALREDEDOR de la hora que da la FIA, asi que el incidente esta a una distancia
    # conocida del inicio. Buscar el pico en todo el clip tira ese dato, y entonces gana un corte de
    # camara o un plano sin coches.
    if args.centro is not None:
        ini, fin = args.centro - args.margen, args.centro + args.margen
        dentro = [(t, m) for t, m in zip(tiempos, metricas, strict=True) if ini <= t <= fin]
        t_global = tiempos[int(np.argmax(metricas))]
        print("=" * 60)
        print(f"El incidente se espera en t={args.centro:.1f} s (+/- {args.margen:.0f} s).")
        print(f"  pico en TODO el clip ....... t={t_global:.1f} s")
        if dentro:
            t_local = max(dentro, key=lambda par: par[1])[0]
            print(f"  pico DENTRO de la ventana .. t={t_local:.1f} s")
            dg, dl = abs(t_global - args.centro), abs(t_local - args.centro)
            print(f"  distancia al esperado: global {dg:.1f} s | local {dl:.1f} s")
            print()
            if dl < dg:
                print(f"USAR EL PRIOR MEJORA: {dg:.1f} s -> {dl:.1f} s de error. El pico global estaba")
                print("en un sitio sin coches; restringir al entorno del aviso de la FIA lo arregla.")
            else:
                print("USAR EL PRIOR NO MEJORA en este caso.")
        else:
            print("  NO HAY MUESTRAS en esa ventana: el prior no se puede usar.")
    print()
    print("VEREDICTO sobre el discriminador temporal: mirar la tabla. Si los picos grandes estan")
    print("acompanados y aislados mezclados sin orden, la forma del pico NO distingue un corte de")
    print("una accion, y el discriminador tiene que ser otro (el prior temporal, o el contenido).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
