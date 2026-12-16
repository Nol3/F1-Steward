"""Mejora nº 4 - Medir el pit loss POR CIRCUITO desde los datos, en vez del 22 s fijo.

Por que existe
--------------
`src/project2_race_engineer/strategy.py` usa `DEFAULT_PIT_LOSS_S = 22.0`: un valor por defecto
documentado, no medido, y descrito por el propio proyecto (README y roadmap) como "el parametro
que mas mueve el resultado de la estrategia". Si eso es cierto, tiene que poder medirse, no
afirmarse. Este script lo mide desde los datos que ya estan en la cache local de FastF1: es
determinista y no gasta LLM.

Metodo
------
Para cada GP se cargan las vueltas de la carrera y se localizan las paradas: una vuelta de
entrada (PitInTime) seguida inmediatamente (LapNumber + 1) de la vuelta de salida (PitOutTime),
del mismo piloto. La perdida de esa parada es

    perdida = (t_vuelta_entrada + t_vuelta_salida) - 2 * referencia

donde `referencia` es la MEDIANA de las vueltas limpias de ESE piloto en esa sesion (sin paso por
boxes, en pista verde, con tiempo valido). La idea: si no hubiera parado, esas dos vueltas habrian
costado 2*referencia; el exceso es exactamente el tiempo que se pierde por entrar, parar y salir.

Por que la mediana del piloto y no una vuelta rapida
----------------------------------------------------
Restar dos vueltas rapidas exageraria la perdida (la vuelta rapida es atipica). La mediana de las
vueltas limpias del propio piloto promedia combustible y evolucion de pista y quita el sesgo de
ritmo entre pilotos. Se exige un minimo de vueltas limpias para que la mediana signifique algo.

Descartes (si no, la "perdida" es un artefacto)
-----------------------------------------------
- Paradas bajo coche de seguridad / VSC / amarilla: el ritmo de las vueltas vecinas no es
  comparable (todos van lentos, la vuelta de salida parece barata). Se exige pista verde.
- Se reporta mediana + rango intercuartilico, robusto a paradas largas por reparacion.

Uso
---
    uv run python scripts/medir_pit_loss.py            # mide y escribe data/outputs/pit_loss.json
    uv run python scripts/medir_pit_loss.py --json     # solo el JSON por stdout
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.project2_race_engineer import telemetry  # noqa: E402

OUT = ROOT / "data" / "processed" / "pit_loss.json"

# Los GP que hay en la cache local (data/f1_cache). Anadir uno aqui solo mide si esta cacheado.
GPS: list[tuple[int, str]] = [
    (2024, "Japanese Grand Prix"),
    (2024, "Spanish Grand Prix"),
    (2024, "British Grand Prix"),
    (2024, "Italian Grand Prix"),
    (2024, "United States Grand Prix"),
    (2026, "Azerbaijan Grand Prix"),
    (2026, "Singapore Grand Prix"),
]

MIN_VUELTAS_LIMPIAS = 5  # por debajo de esto la mediana del piloto no es fiable
MAX_PARADAS_POR_GP = 40  # un GP no tiene mas de ~2 paradas/piloto * 20 pilotos
MIN_PARADAS_FIABLE = 5  # por debajo de esto el agregado del circuito es indicativo, no concluyente
UMBRAL_IQR_MIXTO_S = 4.0  # vueltas limpias con IQR mayor que esto = carrera mixta (seco+mojado)
UMBRAL_MIN_VUELTAS_IQR = 20  # para medir el IQR de la sesion hace falta una muestra minima


def _verde(status) -> bool:
    """True si la vuelta se corrio en pista verde (sin SC/VSC/amarilla).

    FastF1 codifica TrackStatus como cadena; '1' = Clear. Se sigue el mismo criterio que
    `telemetry.stint_degradation`.
    """
    return str(status) == "1"


def _condiciones_mixtas(session, laps) -> tuple[bool, float]:
    """True si la sesion mezcla seco y mojado (o dos ritmos muy distintos).

    El metodo asume condiciones estables: con lluvia, las vueltas "limpias" mezclan goma seca y
    mojada, la referencia deja de significar nada y la perdida sale inflada (Silverstone 2024 daba
    ~37 s por esto). Se detecta desde los PROPIOS tiempos de vuelta, sin depender del clima (que no
    esta en la cache y exigiria red): en una carrera estable las vueltas limpias de todos los
    pilotos caen en una banda estrecha (IQR ~2 s), y en una carrera mixta se abren (Silverstone:
    IQR 8,3 s). Se marca tambien la banda medida para poder auditarla.

    Devuelve (hay_condiciones_mixtas, iqr_s).
    """
    limpias = laps[
        laps["LapTime"].notna() & laps["PitInTime"].isna() & laps["PitOutTime"].isna()
    ]
    limpias = limpias[limpias["TrackStatus"].map(_verde)]
    t = limpias["LapTime"].dt.total_seconds().sort_values()
    if len(t) < UMBRAL_MIN_VUELTAS_IQR:
        return False, float("nan")
    q1 = float(t.quantile(0.25))
    q3 = float(t.quantile(0.75))
    iqr = q3 - q1
    return iqr > UMBRAL_IQR_MIXTO_S, iqr


def medir_gp(year: int, gp: str) -> dict:
    """Mide la perdida por parada de un GP. Devuelve el detalle y los agregados."""
    session = telemetry.load_session(year, gp, "R", telemetry=False)
    laps = session.laps
    if laps is None or laps.empty:
        return {"year": year, "gp": gp, "error": "sin vueltas", "paradas": []}

    evento = str(session.event["EventName"])
    mixto, iqr = _condiciones_mixtas(session, laps)
    paradas: list[dict] = []

    for code, dlaps in laps.groupby("Driver"):
        dlaps = dlaps.sort_values("LapNumber")

        limpias = dlaps[
            dlaps["LapTime"].notna()
            & dlaps["PitInTime"].isna()
            & dlaps["PitOutTime"].isna()
        ]
        limpias = limpias[limpias["TrackStatus"].map(_verde)]
        if len(limpias) < MIN_VUELTAS_LIMPIAS:
            continue
        referencia = float(limpias["LapTime"].dt.total_seconds().median())

        # Emparejar vuelta de entrada con la de salida inmediatamente siguiente.
        for _, entrada in dlaps[dlaps["PitInTime"].notna()].iterrows():
            if pd.isna(entrada["LapTime"]) or not _verde(entrada["TrackStatus"]):
                continue
            num = int(entrada["LapNumber"])
            salida = dlaps[dlaps["LapNumber"] == num + 1]
            if salida.empty:
                continue
            salida = salida.iloc[0]
            if pd.isna(salida["PitOutTime"]) or pd.isna(salida["LapTime"]):
                continue
            if not _verde(salida["TrackStatus"]):
                continue

            t_in = float(entrada["LapTime"].total_seconds())
            t_out = float(salida["LapTime"].total_seconds())
            perdida = (t_in + t_out) - 2 * referencia
            paradas.append(
                {
                    "driver": code,
                    "lap_in": num,
                    "t_in_s": round(t_in, 3),
                    "t_out_s": round(t_out, 3),
                    "referencia_s": round(referencia, 3),
                    "perdida_s": round(perdida, 3),
                }
            )
            if len(paradas) >= MAX_PARADAS_POR_GP:
                break

    valores = sorted(p["perdida_s"] for p in paradas)
    if not valores:
        return {
            "year": year,
            "gp": gp,
            "event": evento,
            "n_paradas": 0,
            "perdida_mediana_s": None,
            "paradas": [],
        }

    mediana = float(statistics.median(valores))
    return {
        "year": year,
        "gp": gp,
        "event": evento,
        "location": str(session.event.get("Location") or ""),
        "n_paradas": len(valores),
        "condiciones_mixtas": mixto,
        "iqr_vueltas_limpias_s": round(iqr, 2) if iqr == iqr else None,
        "fiable": (not mixto) and len(valores) >= MIN_PARADAS_FIABLE,
        "perdida_mediana_s": round(mediana, 2),
        "perdida_p25_s": round(float(statistics.quantiles(valores, n=4)[0]), 2),
        "perdida_p75_s": round(float(statistics.quantiles(valores, n=4)[2]), 2),
        "perdida_min_s": round(valores[0], 2),
        "perdida_max_s": round(valores[-1], 2),
        "paradas": paradas,
    }


def main() -> int:
    solo_json = "--json" in sys.argv
    resultados = []
    for year, gp in GPS:
        try:
            resultados.append(medir_gp(year, gp))
        except Exception as exc:  # un GP que no cargue no debe tumbar la medicion entera
            resultados.append({"year": year, "gp": gp, "error": f"{type(exc).__name__}: {exc}"})

    validos = [r for r in resultados if r.get("perdida_mediana_s") is not None]
    fiables = [r for r in validos if r.get("fiable")]
    todas = [p["perdida_s"] for r in validos for p in r["paradas"]]
    todas_fiables = [p["perdida_s"] for r in fiables for p in r["paradas"]]
    global_mediana = round(float(statistics.median(todas)), 2) if todas else None
    global_fiable = round(float(statistics.median(todas_fiables)), 2) if todas_fiables else None

    salida = {
        "definicion": "(t_entrada + t_salida) - 2 * mediana(vueltas limpias del piloto)",
        "valor_por_defecto_actual_s": 22.0,
        "global_mediana_s": global_mediana,
        "global_n_paradas": len(todas),
        "global_mediana_estables_fiables_s": global_fiable,
        "global_n_paradas_estables_fiables": len(todas_fiables),
        "circuitos": [
            {k: v for k, v in r.items() if k != "paradas"} for r in resultados
        ],
        "detalle_paradas": {f"{r['year']} {r['gp']}": r["paradas"] for r in validos},
    }

    OUT.write_text(json.dumps(salida, indent=2, ensure_ascii=False), encoding="utf-8")

    if not solo_json:
        print(f"{'Circuito':38} {'n':>4} {'mediana':>8} {'P25':>7} {'P75':>7}  notas")
        print("-" * 88)
        for r in salida["circuitos"]:
            if r.get("perdida_mediana_s") is None:
                print(f"{r['year']} {r['gp']:32}  -- {r.get('error', 'sin paradas')}")
                continue
            notas = []
            if r.get("condiciones_mixtas"):
                notas.append("CONDICIONES MIXTAS (referencia no comparable)")
            if r["n_paradas"] < MIN_PARADAS_FIABLE:
                notas.append(f"muestra insuficiente (n<{MIN_PARADAS_FIABLE})")
            marca = "  " + ", ".join(notas)
            print(
                f"{r['year']} {r['gp']:32} {r['n_paradas']:>4} "
                f"{r['perdida_mediana_s']:>8.2f} {r['perdida_p25_s']:>7.2f} "
                f"{r['perdida_p75_s']:>7.2f}{marca}"
            )
        print("-" * 88)
        print(f"{'GLOBAL (todas las paradas)':38} {salida['global_n_paradas']:>4} "
              f"{salida['global_mediana_s']:>8.2f}")
        print(f"{'GLOBAL (estables y fiables)':38} {salida['global_n_paradas_estables_fiables']:>4} "
              f"{salida['global_mediana_estables_fiables_s']:>8.2f}   (defecto actual: 22.0 s)")
        print(f"\nEscrito: {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
