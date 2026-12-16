"""Spike: ¿da la posicion de FastF1 para reconstruir y detectar un incidente? (Hitos 3.1 y 3.2)

Antes de construir nada hay que responder, con datos:
  1. ¿Hay datos de POSICION de los coches, y a que resolucion temporal y espacial? Sin saber los
     metros entre muestras no se puede decir si un contacto es detectable.
  2. ¿Se puede deducir la "trayectoria normal" de la pista a partir de las vueltas? Si si, una
     desviacion respecto a ella es una salida de pista DETECTABLE sin mapa del circuito.
  3. ¿Aparecen los incidentes como eventos en esos datos (proximidad, desviacion, frenada brusca)?

Se mide antes de disenar porque el resultado decide el diseno: si la resolucion es de 2 metros, un
contacto es detectable; si es de 20, no lo es y habria que cambiar de enfoque.

Uso:
    uv run python scripts/spike_3_1_posiciones.py
    uv run python scripts/spike_3_1_posiciones.py --gp Monza --year 2024 --vueltas 12
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.project2_race_engineer import telemetry as T  # noqa: E402

SALIDA = RAIZ / "data" / "outputs" / "spike_3_1"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gp", default="Monza")
    parser.add_argument("--year", type=int, default=2024)
    parser.add_argument("--sesion", default="R")
    parser.add_argument("--vueltas", type=int, default=12, help="vueltas para construir la linea normal")
    args = parser.parse_args()

    SALIDA.mkdir(parents=True, exist_ok=True)
    print(f"Cargando {args.year} {args.gp} {args.sesion} con datos de posicion...")
    sesion = T.load_session(args.year, args.gp, args.sesion, telemetry=True)

    # --- 1. ¿Que hay en pos_data? ---
    pos = getattr(sesion, "pos_data", None)
    if not pos:
        print("NO hay pos_data en la sesion. Sin posiciones no se puede reconstruir.")
        return 1

    pilotos = list(pos.keys())
    print(f"\n1) pos_data disponible para {len(pilotos)} pilotos")
    ejemplo = pos[pilotos[0]]
    print(f"   columnas: {list(ejemplo.columns)}")
    print(f"   muestras por piloto: {len(ejemplo)}")
    if "SessionTime" in ejemplo:
        dt = ejemplo["SessionTime"].diff().dt.total_seconds().dropna()
        print(f"   intervalo entre muestras: mediana {dt.median() * 1000:.1f} ms "
              f"(min {dt.min() * 1000:.1f}, max {dt.max() * 1000:.1f})")

    # --- 2. ¿A cuantos METROS esta una muestra de la siguiente? Es lo que decide si un contacto
    #        (dos coches a menos de ~5 m) es detectable. ---
    paso = []
    for piloto in pilotos[:8]:
        d = pos[piloto]
        dx = np.diff(d["X"].to_numpy(dtype=float))
        dy = np.diff(d["Y"].to_numpy(dtype=float))
        paso.extend(np.hypot(dx, dy).tolist())
    paso = np.array([p for p in paso if 0 < p < 500])
    if paso.size:
        print("\n2) separacion espacial entre muestras consecutivas:")
        print(f"   mediana {np.median(paso):.2f} m | percentil 90 {np.percentile(paso, 90):.2f} m "
              f"| max {paso.max():.2f} m")
        print(f"   -> un coche mide ~5,6 m: {'DETECTABLE' if np.median(paso) < 3 else 'AL LIMITE'}"
              f" con resolucion mediana de {np.median(paso):.2f} m")

    # --- 3. Linea normal de la pista a partir de las vueltas: si las desviaciones son medibles,
    #        una salida de pista es detectable SIN mapa del circuito. ---
    print(f"\n3) construyendo la 'trayectoria normal' con las primeras {args.vueltas} vueltas...")
    puntos: list[tuple[float, float, float]] = []  # (X, Y, distancia recorrida)
    for _, vuelta in sesion.laps.iloc[: args.vueltas * 20].iterrows():
        try:
            tel = vuelta.get_telemetry()
        except Exception:  # noqa: BLE001 - una vuelta sin telemetria no debe cortar el spike
            continue
        if tel is None or tel.empty or "Distance" not in tel:
            continue
        for x, y, dist in zip(tel["X"], tel["Y"], tel["Distance"], strict=True):
            if np.isfinite(x) and np.isfinite(y) and np.isfinite(dist):
                puntos.append((float(x), float(y), float(dist)))
    if not puntos:
        print("   sin telemetria de vueltas: no se puede construir la linea normal")
        return 1

    arr = np.array(puntos)
    largo = arr[:, 2].max()
    print(f"   {len(arr)} puntos de telemetria | vuelta de {largo:.0f} m")

    # Linea normal: mediana de X e Y en cada tramo de 10 m de la vuelta.
    tramo = 10.0
    n_tramos = int(largo / tramo) + 1
    linea_x = np.full(n_tramos, np.nan)
    linea_y = np.full(n_tramos, np.nan)
    idx = np.clip((arr[:, 2] / tramo).astype(int), 0, n_tramos - 1)
    for t in range(n_tramos):
        sel = arr[idx == t]
        if len(sel) >= 5:
            linea_x[t] = np.median(sel[:, 0])
            linea_y[t] = np.median(sel[:, 1])

    validos = np.isfinite(linea_x)
    print(f"   tramos con linea normal definida: {validos.sum()}/{n_tramos}")
    if validos.sum() < n_tramos * 0.5:
        print("   AVISO: pocos tramos; la linea normal seria poco fiable")

    # Dispersión normal de los coches alrededor de esa linea: marca el umbral de "desviado".
    desvios = []
    for x, y, dist in puntos[:20000]:
        t = min(int(dist / tramo), n_tramos - 1)
        if np.isfinite(linea_x[t]):
            desvios.append(np.hypot(x - linea_x[t], y - linea_y[t]))
    desvios = np.array(desvios)
    print(f"   dispersion normal respecto a la linea: mediana {np.median(desvios):.2f} m | "
          f"p95 {np.percentile(desvios, 95):.2f} m | max {desvios.max():.2f} m")
    print(f"   -> un coche a mas de ~{np.percentile(desvios, 99):.1f} m de la linea normal esta FUERA "
          f"de lo habitual: es un criterio de 'salida de pista' sin mapa")

    # --- 4. ¿Aparecen incidentes? Se busca la maxima PROXIMIDAD entre coches. ---
    print("\n4) buscando acercamientos entre coches (contacto = menos de ~5 m)...")

    rejilla = {}
    for piloto, d in pos.items():
        if "SessionTime" not in d or d.empty:
            continue
        t = d["SessionTime"].dt.total_seconds().to_numpy(dtype=float)
        rejilla[piloto] = (t, d["X"].to_numpy(dtype=float), d["Y"].to_numpy(dtype=float))

    nombres = sorted(rejilla)
    eventos: list[tuple[float, str, str, float]] = []
    t_max = min(v[0].max() for v in rejilla.values())
    for i, a in enumerate(nombres):
        ta, xa, ya = rejilla[a]
        for b in nombres[i + 1 :]:
            tb, xb, yb = rejilla[b]
            t_ini = max(ta.min(), tb.min())
            t_fin = min(ta.max(), tb.max(), t_ini + t_max)
            if t_fin <= t_ini:
                continue
            # Se compara en una rejilla temporal comun de 0,1 s.
            rejilla_t = np.arange(t_ini, t_fin, 0.1)
            xa_i = np.interp(rejilla_t, ta, xa)
            ya_i = np.interp(rejilla_t, ta, ya)
            xb_i = np.interp(rejilla_t, tb, xb)
            yb_i = np.interp(rejilla_t, tb, yb)
            dist = np.hypot(xa_i - xb_i, ya_i - yb_i)
            k = int(np.argmin(dist))
            eventos.append((float(dist[k]), a, b, float(rejilla_t[k])))

    eventos.sort()
    print(f"   {len(eventos)} parejas comparadas. Las 6 mas cercanas:")
    for dist, a, b, t in eventos[:6]:
        marca = "  <-- CONTACTO" if dist < 5 else ""
        print(f"     {a} vs {b}: {dist:6.2f} m a t={t:7.1f} s{marca}")

    print("\nCONCLUSION DEL SPIKE")
    print(f"  - pos_data: {'SI' if pos else 'NO'} | muestras/piloto: {len(ejemplo)}")
    print(f"  - resolucion espacial mediana: {np.median(paso):.2f} m por muestra")
    print(f"  - linea normal deducible de las vueltas: {'SI' if validos.sum() > n_tramos * 0.5 else 'NO'}")
    print(f"  - acercamientos por debajo de 5 m encontrados: "
          f"{sum(1 for d, _, _, _ in eventos if d < 5)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
