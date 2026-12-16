"""Mide la FIRMA de un contacto en los datos de posicion, para los 6 incidentes reales del sprint.

El problema que resuelve
------------------------
El detector actual busca PROXIMIDAD SOSTENIDA, y un contacto es instantaneo: con una muestra cada
11,8 m, el instante del golpe cae entre dos muestras. Medido en el incidente de los McLaren: a 26,6 m
en t=7185 y a 221,7 m en t=7190 — el contacto (minimo 0,4 m en la ventana) no aparece como un tramo
largo de cercania, asi que el detector no lo ve.

Lo que se busca en su lugar
---------------------------
La **separacion subita**: dos coches que estaban cerca y de repente estan lejisimos. Es la huella de
que uno de los dos perdio velocidad de golpe (trompo, salida, dano). Se mide como la distancia entre
coches antes y despues, y se contrasta con la distancia tipica del par en toda la carrera: lo que
importa no es "estaban a 30 m" (eso pasa siempre), sino "se separaron 200 m en 5 s cuando su distancia
habitual es 400 m".

    uv run python scripts/medir_firma_contacto.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import fastf1  # noqa: E402
import numpy as np  # noqa: E402


def main() -> int:
    fastf1.Cache.enable_cache(str(RAIZ / "data" / "f1_cache"))
    s = fastf1.get_session(2026, 17, "Sprint")
    s.load()

    def serie(coche: str):
        d = s.pos_data.get(coche)
        if d is None or d.empty:
            return None
        return (d["SessionTime"].dt.total_seconds().to_numpy(dtype=float),
                d["X"].to_numpy(dtype=float) / 10, d["Y"].to_numpy(dtype=float) / 10)

    def distancia(a, b, t: float) -> float | None:
        ta, xa, ya = a
        tb, xb, yb = b
        if not (ta[0] <= t <= ta[-1] and tb[0] <= t <= tb[-1]):
            return None
        ia = int(np.argmin(np.abs(ta - t)))
        ib = int(np.argmin(np.abs(tb - t)))
        return float(np.hypot(xa[ia] - xb[ib], ya[ia] - yb[ib]))

    rc = s.race_control_messages
    avisos = rc[rc["Message"].str.contains("INCIDENT INVOLVING", case=False, na=False)
                & rc["Message"].str.contains("NOTED", na=False)]
    t_salida = float(s.laps["LapStartTime"].dropna().iloc[0].total_seconds())

    print(f"{'coches':<12} {'t aviso':>9} {'d antes':>9} {'d min':>8} {'d despues':>10} "
          f"{'salto':>8} {'d tipica':>9}")
    print("-" * 78)
    for _, m in avisos.iterrows():
        ts = (m["Time"] - s.t0_date).total_seconds()
        coches = sorted({int(c) for c in
                         re.findall(r"\bCAR[S]?\s+(\d+)", m["Message"])
                         + re.findall(r"AND\s+(\d+)\s*\(", m["Message"])})
        if ts < t_salida or len(coches) != 2:
            continue
        a, b = serie(str(coches[0])), serie(str(coches[1]))
        if a is None or b is None:
            continue

        # Perfil alrededor del aviso. El aviso LLEGA TARDE: el incidente esta antes, asi que se mira
        # una ventana hacia atras y otra hacia delante.
        perfil = []
        for t in np.arange(ts - 90, ts + 60, 1.0):
            d = distancia(a, b, t)
            if d is not None:
                perfil.append((t, d))
        if not perfil:
            continue
        d_min = min(d for _, d in perfil)
        t_min = min(perfil, key=lambda x: x[1])[0]
        d_antes = distancia(a, b, t_min - 5)
        d_despues = distancia(a, b, t_min + 5)
        # La distancia HABITUAL del par: si se separan 200 m cuando suelen ir a 400, no es nada.
        todas = [d for t in np.arange(t_salida, t_salida + 2400, 2.0)
                 if (d := distancia(a, b, t)) is not None]
        d_tipica = float(np.median(todas)) if todas else float("nan")
        salto = (d_despues - d_antes) if (d_antes is not None and d_despues is not None) else float("nan")

        print(f"{str(coches):<12} {ts:>9.1f} {d_antes if d_antes is not None else -1:>9.1f} "
              f"{d_min:>8.1f} {d_despues if d_despues is not None else -1:>10.1f} "
              f"{salto:>8.1f} {d_tipica:>9.1f}")

    print("\n'antes' y 'despues' son +-5 s del instante de maxima cercania.")
    print("'salto' = cuanto se separaron en esos 10 s. 'tipica' = mediana del par en la carrera.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
