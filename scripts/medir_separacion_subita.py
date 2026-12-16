"""Mide si la SEPARACION SUBITA tras un acercamiento separa los incidentes reales del trafico normal.

La hipotesis
------------
El detector actual busca cercania sostenida, y en carrera los coches van a menos de 25 m entre 15 y 25
veces por vuelta: la cercania NO es una anomalia. Un contacto tampoco se ve en los datos (la muestra
cae entre dos lecturas, 11,8 m). Lo que si se ve es la CONSECUENCIA: uno de los dos pierde velocidad
de golpe y el par se abre.

Medido en el incidente de los McLaren: 26,6 m -> 0,4 m -> 221,7 m en 5 s, cuando la distancia habitual
de ese par en toda la carrera es 31,7 m.

Lo que se calcula
-----------------
Para cada par de coches y cada instante: la distancia minima local y cuanto se abre el par en los 5 s
siguientes, **normalizado por la distancia habitual del par**. Normalizar es lo que hace la medida
util: dos coches que siempre van a 400 m y se separan 100 no es nada; dos que van a 30 y se separan 100
es un trompo.

    uv run python scripts/medir_separacion_subita.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import fastf1  # noqa: E402
import numpy as np  # noqa: E402

CAND = RAIZ / "data" / "outputs" / "sprint_singapur_candidatos.json"
FACTOR_ACERCAMIENTO = 0.35   # acercarse a menos del 35 % de la distancia habitual del par
SALTO_MINIMO = 0.5           # y abrirse mas de la mitad de esa distancia habitual
VENTANA_S = 5                # en 5 s


def _min_movil(a: np.ndarray, n: int) -> np.ndarray:
    """Minimo de los `n+1` valores que acaban en cada posicion (ventana hacia atras)."""
    out = np.full(a.shape, np.nan)
    for k in range(len(a)):
        v = a[max(0, k - n):k + 1]
        if np.any(np.isfinite(v)):
            out[k] = np.nanmin(v)
    return out


def _desplazar(a: np.ndarray, n: int) -> np.ndarray:
    """Valor `n` posiciones mas adelante (NaN al final, donde ya no hay)."""
    out = np.full(a.shape, np.nan)
    if n < len(a):
        out[: len(a) - n] = a[n:]
    return out


def main() -> int:
    fastf1.Cache.enable_cache(str(RAIZ / "data" / "f1_cache"))
    s = fastf1.get_session(2026, 17, "Sprint")
    s.load()

    t_salida = float(s.laps["LapStartTime"].dropna().iloc[0].total_seconds())
    t_fin = float(s.laps["LapStartTime"].dropna().iloc[-1].total_seconds()) + 150
    rejilla = np.arange(t_salida + 5, t_fin, 1.0)

    # Una interpolacion por coche a la rejilla comun. Fuera del rango del coche, NaN: un coche retirado
    # no debe inventar distancias con los que siguen en pista.
    xs: dict[str, np.ndarray] = {}
    ys: dict[str, np.ndarray] = {}
    for coche in s.drivers:
        d = s.pos_data.get(coche)
        if d is None or d.empty:
            continue
        t = d["SessionTime"].dt.total_seconds().to_numpy(dtype=float)
        x = d["X"].to_numpy(dtype=float) / 10
        y = d["Y"].to_numpy(dtype=float) / 10
        ok = np.isfinite(t) & np.isfinite(x) & np.isfinite(y)
        if ok.sum() < 10:
            continue
        dentro = (rejilla >= t[ok][0]) & (rejilla <= t[ok][-1])
        xi = np.full(rejilla.shape, np.nan)
        yi = np.full(rejilla.shape, np.nan)
        xi[dentro] = np.interp(rejilla[dentro], t[ok], x[ok])
        yi[dentro] = np.interp(rejilla[dentro], t[ok], y[ok])
        xs[coche], ys[coche] = xi, yi

    coches = sorted(xs)

    # --- Score de separacion subita para TODOS los pares ---
    eventos = []
    for i, a in enumerate(coches):
        for b in coches[i + 1:]:
            dist = np.hypot(xs[a] - xs[b], ys[a] - ys[b])
            tipica = float(np.nanmedian(dist))
            if not np.isfinite(tipica) or tipica < 1:
                continue
            d_min = _min_movil(dist, VENTANA_S)
            d_post = _desplazar(dist, VENTANA_S)
            salto = (d_post - d_min) / tipica
            # Las dos condiciones juntas: se acercaron mucho Y se abrieron de golpe. Solo la primera
            # es trafico normal (15-25 veces por vuelta); solo la segunda no significa nada sin haberse
            # acercado antes.
            senal = (d_min < FACTOR_ACERCAMIENTO * tipica) & (salto >= SALTO_MINIMO)
            for k in np.flatnonzero(senal):
                eventos.append({"t": float(rejilla[k]), "par": [a, b],
                                "d_min": float(d_min[k]), "d_post": float(d_post[k]),
                                "tipica": tipica, "score": float(salto[k])})

    # Agrupar eventos contiguos del mismo par en un solo episodio.
    episodios = []
    for e in sorted(eventos, key=lambda x: (tuple(x["par"]), x["t"])):
        if episodios and episodios[-1]["par"] == e["par"] and e["t"] - episodios[-1]["t_fin"] <= 6:
            episodios[-1]["t_fin"] = e["t"]
            episodios[-1]["score"] = max(episodios[-1]["score"], e["score"])
        else:
            episodios.append({**e, "t_fin": e["t"]})
    episodios.sort(key=lambda x: -x["score"])

    n_proxi = sum(1 for c in json.loads(CAND.read_text(encoding="utf-8"))["candidatos"]
                  if c.get("tipo") == "proximidad")
    print(f"candidatos por PROXIMIDAD del detector actual : {n_proxi}")
    print(f"episodios por SEPARACION SUBITA (esta medida) : {len(episodios)}")
    print()

    # --- Ground truth ---
    rc = s.race_control_messages
    avisos = rc[rc["Message"].str.contains("INCIDENT INVOLVING", case=False, na=False)
                & rc["Message"].str.contains("NOTED", na=False)]
    reales = []
    for _, m in avisos.iterrows():
        ts = (m["Time"] - s.t0_date).total_seconds()
        cs = sorted({int(c) for c in
                     re.findall(r"\bCAR[S]?\s+(\d+)", m["Message"])
                     + re.findall(r"AND\s+(\d+)\s*\(", m["Message"])})
        if ts >= t_salida:
            reales.append((ts, cs))

    print(f"{'t FIA':>9} {'coches':<12} {'mejor episodio':<26} {'score':>7} {'puesto':>7}")
    print("-" * 70)
    aciertos = 0
    for ts, cs in reales:
        if len(cs) != 2:
            continue
        par = tuple(str(c) for c in cs)
        # El aviso LLEGA TARDE: se busca el episodio en la ventana anterior al aviso.
        cands = [e for e in episodios if set(e["par"]) == set(par) and ts - 120 <= e["t"] <= ts + 30]
        if cands:
            aciertos += 1
            mejor = max(cands, key=lambda x: x["score"])
            puesto = episodios.index(mejor) + 1
            print(f"{ts:>9.1f} {str(cs):<12} t={mejor['t']:.1f}s {str(mejor['par']):<12} "
                  f"{mejor['score']:>7.2f} {puesto:>7}")
        else:
            print(f"{ts:>9.1f} {str(cs):<12} {'(ninguno)':<26} {'-':>7} {'-':>7}")

    print(f"\nRECALL (separacion subita): {aciertos}/{len(reales)} = "
          f"{100 * aciertos / max(len(reales), 1):.0f} %")
    print(f"PRECISION: {aciertos}/{len(episodios)} episodios = "
          f"{100 * aciertos / max(len(episodios), 1):.1f} %")
    print("\n--- los 10 episodios con mas score (los que revisaria un comisario primero) ---")
    for e in episodios[:10]:
        print(f"  t={e['t']:>7.1f}s  coches={str(e['par']):<12} d_min={e['d_min']:>6.1f}m "
              f"tipica={e['tipica']:>6.1f}m  score={e['score']:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
